"""Unit tests for the offline Phase 1 pieces. No network, no clock, a throwaway state folder."""
import json

import pytest

from lametric import art, frames, snapshot, state

NOW = 1_800_000_000


@pytest.fixture(autouse=True)
def tmp_state(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CLOCK_STATE", str(tmp_path))
    return tmp_path


def statusline(session, five, seven=None, resets=NOW + 3600):
    rl = {"five_hour": {"used_percentage": five, "resets_at": resets}}
    if seven is not None:
        rl["seven_day"] = {"used_percentage": seven, "resets_at": NOW + 86400}
    return {"session_id": session, "rate_limits": rl}


def test_statusline_without_limits_writes_nothing(tmp_state):
    assert state.record_statusline({"session_id": "a"}) is False
    assert not (tmp_state / "limits").exists()


def test_newest_report_wins_not_the_max():
    state.record_statusline(statusline("old", 90), now=NOW - 600)
    state.record_statusline(statusline("new", 5), now=NOW - 60)
    assert snapshot.merge_windows(state.read_dir("limits"), NOW)["five_hour"]["pct"] == 5


def test_window_dropped_after_its_reset():
    state.record_statusline(statusline("a", 70, resets=NOW - 1), now=NOW - 60)
    assert "five_hour" not in snapshot.merge_windows(state.read_dir("limits"), NOW)


def test_session_states():
    state.record_event("start", {"session_id": "a"}, now=NOW - 30)
    assert snapshot.session_state(state.read_dir("sessions"), NOW) == ("idle", 1, 0)
    state.record_event("prompt", {"session_id": "a"}, now=NOW - 10)
    assert snapshot.session_state(state.read_dir("sessions"), NOW)[0] == "working"
    state.record_event("notification", {"session_id": "b"}, now=NOW - 5)
    assert snapshot.session_state(state.read_dir("sessions"), NOW) == ("waiting", 2, 1)
    state.record_event("end", {"session_id": "b"}, now=NOW)
    assert snapshot.session_state(state.read_dir("sessions"), NOW) == ("working", 1, 0)


def test_a_question_left_for_30_minutes_is_not_waiting():
    state.record_event("notification", {"session_id": "a"}, now=NOW - 31 * 60)
    assert snapshot.session_state(state.read_dir("sessions"), NOW) == ("idle", 1, 0)


def test_unknown_event_and_missing_session_fail_loud():
    with pytest.raises(ValueError):
        state.record_event("bogus", {"session_id": "a"})
    with pytest.raises(ValueError):
        state.record_event("stop", {})


def test_session_id_cannot_escape_the_folder(tmp_state):
    state.record_event("stop", {"session_id": "../../evil"}, now=NOW)
    assert [p.name for p in (tmp_state / "sessions").iterdir()] == [".._.._evil.json"]


def test_today_from_ccusage_shape():
    d = {"daily": [{"period": "2026-12-24", "totalTokens": 3_100_000, "totalCost": 12.345}], "totals": {}}
    assert snapshot.today_usage(d) == {"tokens": 3_100_000, "work_tokens": 0, "est_cost_usd": 12.35}
    d["daily"][0].update(inputTokens=10, outputTokens=5, cacheCreationTokens=100, cacheReadTokens=9000)
    assert snapshot.today_usage(d)["work_tokens"] == 115  # cache reads left out
    assert snapshot.today_usage({"daily": []}) is None


def snap(**kw):
    base = {"host": "mac", "ts": NOW, "state": "working", "sessions": {"active": 1, "waiting": 0},
            "five_hour": {"pct": 42.4, "resets_at": NOW + 80 * 60}, "seven_day": {"pct": 61, "resets_at": NOW + 86400},
            "today": {"tokens": 3_100_000, "work_tokens": 210_000, "est_cost_usd": 12.3},
            "comments": {"mine_today": 7, "mine_total": 900, "open": 3},
            "artifacts": {"total": 141, "today": 1}}
    base.update(kw)
    return base


def summary(**kw):
    """A stats.summary with sample numbers."""
    base = {"today": "2026-12-24",
            "work_tokens_30d": {"value": 1_200_000_000, "days": 30, "counted_since": None, "known": True},
            "est_cost_usd_30d": {"value": 5432.1, "days": 30, "counted_since": None, "known": True},
            "top_day": {"value": 90_000_000, "date": "2026-12-02", "since": "2025-08-01"},
            "streak_days": 12, "new_record_today": False, "work_tokens_today": 210_000,
            "chart": {"field": "work_tokens", "days": 12, "values": [5, 0, 7, 9, 3, 1, 2, 8, 6, 4, 2, 1]},
            "comments_30d": {"value": 80, "days": 30, "counted_since": "2026-12-20", "known": True},
            "artifacts_30d": {"value": 0, "days": 30, "counted_since": None, "known": False},
            "sessions_today": {"value": 0, "known": False},
            "commits_today": {"value": 1, "known": True}}
    base.update(kw)
    return base


def texts(fr):
    return [f.get("text") for f in fr if "text" in f]


def test_reel_names_each_window():
    t = texts(frames.build(snap(), now=NOW, summary=summary()))
    for want in ["210,000 TOKENS TODAY", "~$12 OF WORK TODAY AT API PRICES", "7 COMMENTS LEFT TODAY",
                 "* 900 COMMENTS ALL TIME *", "1 ARTIFACT MADE TODAY", "* 141 ARTIFACTS ALL TIME *",
                 "~1.2 BILLION TOKENS IN THE PAST 30 DAYS", "TOP DAY EVER: 90.0M TOKENS ON DEC 2",
                 "* 12 DAYS IN A ROW WITH CLAUDE *", "80 COMMENTS SINCE DEC 20", "1 COMMIT TODAY",
                 "WORK TOKENS PER DAY, PAST 12 DAYS"]:
        assert want in t, (want, t)


def test_plan_used_always_shows_with_its_bar():
    # Owner, 2026-12-28: what share of the plan is used, not only near the end.
    fr = frames.build(snap(), now=NOW)
    for label, pct in (("7-DAY PLAN", 61), ("5-HOUR WINDOW", 42)):
        i = texts(fr).index(f"{pct}% OF THE {label} USED")
        text_frames = [f for f in fr if "text" in f]
        at = fr.index(text_frames[i])
        assert fr[at + 1]["goalData"] == {"start": 0, "current": pct, "end": 100, "unit": "%"}


def test_a_stats_frames_stay_together_in_any_order():
    for block in range(20):
        fr = frames.build(snap(), now=NOW + block * frames.ORDER_BLOCK_SECONDS, summary=summary())
        for i, f in enumerate(fr):
            if "goalData" in f or "chartData" in f:
                assert "text" in fr[i - 1], fr[i - 1]


def test_order_holds_within_a_block_and_changes_between_blocks():
    start = NOW - NOW % frames.ORDER_BLOCK_SECONDS
    a = texts(frames.build(snap(ts=start + 5), now=start + 5, summary=summary()))
    b = texts(frames.build(snap(ts=start + 5), now=start + 599, summary=summary()))
    assert a == b
    orders = {tuple(texts(frames.build(snap(ts=start + k * 600), now=start + k * 600, summary=summary())))
              for k in range(5)}
    assert len(orders) > 1


def test_a_stat_never_counted_is_left_out():
    t = texts(frames.build(None, now=NOW, summary=summary()))
    assert not any("ARTIFACTS IN" in x or "SESSION" in x for x in t), t


def test_a_new_record_replaces_the_top_day():
    t = texts(frames.build(None, now=NOW, summary=summary(new_record_today=True, work_tokens_today=95_000_000)))
    assert "* NEW RECORD: 95.0M TOKENS TODAY *" in t and not any(x.startswith("TOP DAY") for x in t)


def test_top_day_from_an_earlier_year_names_the_year():
    t = texts(frames.build(None, now=NOW, summary=summary(top_day={"value": 9, "date": "2025-11-17", "since": "x"})))
    assert "TOP DAY EVER: 9 TOKENS ON NOV 17 2025" in t


def test_stale_snapshot_keeps_the_history_never_idle():
    t = texts(frames.build(snap(ts=NOW - 16 * 60), now=NOW, summary=summary()))
    assert "210,000 TOKENS TODAY" not in t and "~1.2 BILLION TOKENS IN THE PAST 30 DAYS" in t
    assert not any(x.lower() in ("idle", "working", "done") for x in t)


def test_nothing_counted_says_so():
    assert texts(frames.build(None, now=NOW)) == ["NO STATS YET"]


def test_every_icon_is_drawn_art():
    for f in frames.build(snap(), now=NOW, summary=summary()):
        if "icon" in f:
            assert f["icon"].startswith("data:image/gif;base64,")


def test_waiting_sessions_never_show_on_the_clock():
    # The clock is a highlight reel of work done, not a to-do (CLAUDE.md, "Mental model").
    fr = frames.build(snap(sessions={"active": 2, "waiting": 2}), now=NOW)
    assert not any("WAIT" in x for x in texts(fr)), fr


def test_preview_names_icons_and_draws_the_chart():
    out = frames.preview(frames.build(None, now=NOW, summary=summary()))
    assert "(claude-trophy) TOP DAY EVER" in out and "(chart) " in out


def test_preview_draws_a_goal_bar():
    fr = [{"icon": "x", "goalData": {"start": 0, "current": 42, "end": 100, "unit": "%"}}]
    assert "[########............] 42%" in frames.preview(fr)


def test_art_files_parse_and_build(tmp_path):
    from pathlib import Path
    for p in sorted(Path(__file__).parent.parent.joinpath("art").glob("*.txt")):
        fr, ms = art.parse(p.read_text())
        assert all(len(f) == 8 for f in fr) and ms > 0
        gif, uri = art.build(p)
        assert gif[:6] == b"GIF89a" and uri.startswith("data:image/gif;base64,")


def test_art_rejects_bad_grids():
    with pytest.raises(ValueError, match="pixels"):
        art.parse("....\n")
    with pytest.raises(ValueError, match="unknown"):
        art.parse("\n".join(["...X...."] + ["........"] * 7))
    with pytest.raises(ValueError, match="rows"):
        art.parse("\n".join(["........"] * 7))


def test_push_without_clock_settings_names_the_fix(monkeypatch, capsys):
    from lametric import cli, device
    for var in ("LAMETRIC_PUSH_URL", "LAMETRIC_HOST", "LAMETRIC_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(device, "_keychain", lambda service: None)
    monkeypatch.setattr(device, "saved_host", lambda: None)
    assert cli.main(["push"]) == 2
    assert "LAMETRIC_HOST" in capsys.readouterr().err


def test_window_log_only_when_the_set_changes():
    def count():
        f = state.state_dir() / "claude-clock.log"
        return f.read_text().count("ev=statusline_windows") if f.exists() else 0
    seven = {"session_id": "s1", "rate_limits": {"seven_day": {"used_percentage": 80, "resets_at": 9}}}
    state.record_statusline(seven, now=1)
    state.record_statusline(seven, now=2)
    assert count() == 1
    both = {"session_id": "s1", "rate_limits": {**seven["rate_limits"],
            "five_hour": {"used_percentage": 10, "resets_at": 5}}}
    state.record_statusline(both, now=3)
    assert count() == 2
