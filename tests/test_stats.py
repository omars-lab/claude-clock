"""Tests for the day-by-day history (lametric/history.py) and the stats worked out from it
(lametric/stats.py). Made-up numbers, throwaway folders, fake ccusage and git runners."""
import datetime as dt
import io
import json
import subprocess
import time

import pytest

from lametric import activity, cli, history, pusher, stats

NOW = time.mktime((2026, 12, 28, 12, 0, 0, 0, 0, -1))  # noon, local time
TODAY = dt.date(2026, 12, 28)


def d(offset: int) -> str:
    """The date `offset` days from TODAY."""
    return (TODAY + dt.timedelta(days=offset)).isoformat()


def ts(offset: int, hour: int = 12) -> float:
    day = TODAY + dt.timedelta(days=offset)
    return time.mktime((day.year, day.month, day.day, hour, 0, 0, 0, 0, -1))


@pytest.fixture(autouse=True)
def tmp_state(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CLOCK_STATE", str(tmp_path / "state"))
    return tmp_path / "state"


def rows_of(**by_offset):
    """{date: row} from work tokens by day offset, e.g. rows_of(m1=10, m2=0)."""
    out = {}
    for k, v in by_offset.items():
        off = -int(k[1:]) if k.startswith("m") else int(k[1:])
        out[d(off)] = {"date": d(off), "work_tokens": v}
    return out


# ---- stats: pure ------------------------------------------------------------------------------

def test_total_fills_missing_days_with_zero():
    rows = rows_of(t0=5, m1=10, m29=1, m30=1000)  # m30 is outside the 30 days
    assert stats.total(rows, "work_tokens", TODAY) == 16
    assert stats.total(rows, "commits", TODAY) == 0


def test_top_day_is_the_best_day_and_the_earlier_wins_a_tie():
    assert stats.top_day({}) is None
    assert stats.top_day(rows_of(m1=0)) is None
    assert stats.top_day(rows_of(m5=40, m3=40, m1=7)) == (40, d(-5))


def test_streak_ends_today_or_yesterday():
    assert stats.streak(rows_of(t0=1, m1=1, m2=1, m4=1), TODAY) == 3
    assert stats.streak(rows_of(t0=0, m1=1, m2=1), TODAY) == 2  # today not started yet
    assert stats.streak(rows_of(m2=1), TODAY) == 0  # yesterday had none: no streak
    assert stats.streak({}, TODAY) == 0


def test_streak_walks_calendar_days_across_a_month_end():
    rows = {"2026-12-01": {"work_tokens": 1}, "2026-11-30": {"work_tokens": 1}, "2026-11-29": {"work_tokens": 1}}
    assert stats.streak(rows, dt.date(2026, 12, 1)) == 3


def test_new_record_needs_an_earlier_day_to_beat():
    assert stats.is_new_record(rows_of(t0=50), TODAY) is False  # nothing to beat
    assert stats.is_new_record(rows_of(t0=50, m3=49), TODAY) is True
    assert stats.is_new_record(rows_of(t0=50, m3=50), TODAY) is False  # a tie is no record
    assert stats.is_new_record(rows_of(t0=0, m3=0), TODAY) is False


def test_chart_is_the_last_12_days_oldest_first():
    c = stats.chart(rows_of(t0=3, m11=2, m12=99), TODAY)
    assert len(c) == 12 and c[0] == 2 and c[-1] == 3 and sum(c) == 5


def test_summary_names_each_window_and_when_counting_began():
    rows = rows_of(t0=2_000_000, m1=1_000_000)
    rows[d(0)].update(comments_left=4, commits=3)
    rows[d(-1)]["comments_left"] = 1
    s = stats.summary(rows, TODAY)
    assert s["work_tokens_30d"]["value"] == 3_000_000
    assert s["work_tokens_30d"]["counted_since"] == d(-1)
    assert s["new_record_today"] is True and s["streak_days"] == 2
    assert s["commits_today"] == {"value": 3, "known": True}
    assert s["sessions_today"]["known"] is False
    text = "\n".join(stats.lines(s))
    assert "3.0M work tokens, past 30 days (counted since " + d(-1) + ")" in text
    assert "5 comments left, past 30 days" in text
    assert "NEW RECORD today: 2.0M work tokens" in text
    assert "3 commits today" in text
    assert "sessions started today: not counted yet" in text
    assert "artifacts made: not counted yet" in text


# ---- history: sources --------------------------------------------------------------------------

def ccusage_out(**work_by_offset):
    """A made-up `ccusage daily --json` output: input 1, output 1, cache creation n-2 per day."""
    daily = []
    for k, n in work_by_offset.items():
        off = -int(k[1:]) if k.startswith("m") else int(k[1:])
        daily.append({"period": d(off), "inputTokens": 1, "outputTokens": 1, "cacheCreationTokens": n - 2,
                      "cacheReadTokens": 10 * n, "totalTokens": 11 * n, "totalCost": n / 1000})
    return {"daily": sorted(daily, key=lambda r: r["period"]), "totals": {}}


def test_work_tokens_leave_out_cache_reads():
    work, cost = history.tokens_by_day(ccusage_out(t0=500))
    assert work == {d(0): 500} and cost == {d(0): 0.5}


class FakeCcusage:
    def __init__(self, out=None, fail=False):
        self.out, self.fail, self.since = out, fail, []

    def __call__(self, since):
        self.since.append(since)
        if self.fail:
            raise history.SourceError("ccusage failed (made up); put node 20 or later on PATH")
        return self.out


def no_git(repo, since, email):
    raise AssertionError("no repos here")


def refresh(cc, now=NOW, git=no_git, **kw):
    return history.refresh(now, ccusage=cc, git=git, email="someone@example.com", **kw)


def test_first_refresh_backfills_and_later_ones_start_yesterday():
    cc = FakeCcusage(ccusage_out(m3=100, t0=300))
    out = refresh(cc)
    assert out["errors"] == [] and cc.since == [None]  # None: every day ccusage knows
    rows = history.load()
    assert [rows[d(o)]["work_tokens"] for o in (-3, -2, -1, 0)] == [100, 0, 0, 300]
    cc.out = ccusage_out(m1=50, t0=400)
    refresh(cc)
    assert cc.since[-1] == TODAY - dt.timedelta(days=1)
    rows = history.load()
    assert rows[d(-3)]["work_tokens"] == 100  # outside the window: left alone
    assert [rows[d(o)]["work_tokens"] for o in (-1, 0)] == [50, 400]


def test_a_gap_is_refilled_from_the_last_counted_day():
    cc = FakeCcusage(ccusage_out(m5=100))
    refresh(cc, now=ts(-5))
    refresh(cc, now=NOW)
    assert cc.since[-1] == TODAY - dt.timedelta(days=5)


def test_a_failed_source_keeps_its_old_values_and_names_the_fix():
    refresh(FakeCcusage(ccusage_out(t0=300)))
    out = refresh(FakeCcusage(fail=True))
    assert out["usage"] is None
    assert out["errors"] and "node 20" in out["errors"][0]
    assert history.load()[d(0)]["work_tokens"] == 300


def test_rows_hold_facts_only():
    refresh(FakeCcusage(ccusage_out(t0=300)))
    for row in history.load().values():
        assert set(row) <= {"date", *history.FIELDS}, row


def thread(root, repo, tid, rows):
    p = root / repo / ".page-comments" / "threads"
    p.mkdir(parents=True, exist_ok=True)
    (p / f"{tid}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def utc(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def test_comments_by_day_and_one_scan_feeds_the_clock_cache(tmp_path, tmp_state):
    root = tmp_path / "git"
    thread(root, "hub", "t_1", [{"ev": "thread", "author": "owner", "ts": utc(ts(0, 9))},
                                {"ev": "reply", "author": "claude", "ts": utc(ts(0, 10))},
                                {"ev": "reply", "author": "owner", "ts": utc(ts(-2, 23))}])
    assert activity.comments_by_day(activity.load_threads([root])) == {d(0): 1, d(-2): 1}
    refresh(FakeCcusage(ccusage_out(t0=3)), comment_roots=[root])
    rows = history.load()
    assert [rows[d(o)]["comments_left"] for o in (-2, -1, 0)] == [1, 0, 1]
    cache = json.loads((tmp_state / "activity" / "comments.json").read_text())
    assert cache["counts"] == {"mine_today": 1, "mine_total": 2, "open": 1}


def test_artifacts_count_from_when_counting_began():
    activity.set_artifact_total(9, now=ts(-2))
    new = {"tool_name": "mcp__claude-artifacts__publish_version", "tool_input": {}}
    activity.record_artifact(new, now=ts(0, 9))
    activity.record_artifact(new, now=ts(0, 10))
    refresh(FakeCcusage(ccusage_out(t0=3)))
    rows = history.load()
    assert [rows[d(o)].get("artifacts_made") for o in (-3, -2, -1, 0)] == [None, 0, 0, 2]


def test_a_later_refresh_never_counts_before_counting_began():
    activity.set_artifact_total(9, now=ts(0, 9))
    refresh(FakeCcusage(ccusage_out(t0=3)))
    refresh(FakeCcusage(ccusage_out(t0=3)), now=NOW + 3600)  # its window starts yesterday
    rows = history.load()
    assert rows[d(0)]["artifacts_made"] == 0 and "artifacts_made" not in rows[d(-1)]


def test_sessions_started_counts_fresh_sessions_once():
    starts = [{"ts": ts(0, 9), "session_id": "a", "source": "startup"},
              {"ts": ts(0, 9), "session_id": "a", "source": "startup"},  # a repeated hook
              {"ts": ts(0, 10), "session_id": "a", "source": "compact"},
              {"ts": ts(0, 11), "session_id": "b", "source": "resume"},
              {"ts": ts(0, 12), "session_id": "c", "source": "clear"},
              {"ts": ts(-1), "session_id": "d", "source": None}]  # a hook that sent no source
    assert history.sessions_by_day(starts) == {d(0): 2, d(-1): 1}


def test_the_start_hook_appends_to_the_session_log(monkeypatch, tmp_state):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"session_id": "s1", "source": "startup",
                                                             "cwd": "/somewhere"})))
    assert cli.main(["event", "start"]) == 0
    [row] = [json.loads(x) for x in history.starts_file().read_text().splitlines()]
    assert row["session_id"] == "s1" and row["source"] == "startup" and "cwd" not in row
    assert (tmp_state / "sessions" / "s1.json").exists()  # the session state is still kept


def repo_dirs(root, *names):
    for n in names:
        (root / n).mkdir(parents=True)
        (root / n / ".git").write_text("gitdir: elsewhere\n")  # a worktree's .git is a file


def line(h, offset, hour=12, ce="someone@example.com", subject="a change"):
    return f"{h}\t{int(ts(offset, hour))}\t{ce}\t{subject}\n"


def test_commits_count_once_across_worktrees_and_copies(tmp_path, tmp_state):
    root = tmp_path / "repos"
    repo_dirs(root, "app", "app-worktree", "other", "broken", "slow", "not-a-repo")
    (root / "not-a-repo" / ".git").unlink()
    logs = {
        "app": line("h1", 0) + line("h2", 0, 9, subject="rebased") + line("h3", -1),
        "app-worktree": line("h1", 0) + line("h3", -1),  # the same commits: one repo
        "other": line("h4", 0, 9, subject="rebased")  # a rebased copy: same author time and subject
                 + line("h5", 0, ce=history.GITHUB_WEB_COMMITTER, subject="squash")  # a web merge
                 + line("h6", -40),  # authored before the window
    }

    def fake_git(repo, since, email):
        assert email == "someone@example.com"
        if repo.name == "broken":
            raise subprocess.CalledProcessError(128, "git")
        if repo.name == "slow":
            raise subprocess.TimeoutExpired("git", 30)
        return logs[repo.name]

    counts, read, failed = history.commits_by_day([root], TODAY - dt.timedelta(days=29), "someone@example.com",
                                                  run=fake_git)
    assert counts == {d(0): 2, d(-1): 1}
    assert (read, failed) == (5, 2)
    log = (tmp_state / "claude-clock.log").read_text()
    assert "ev=commits_repo_failed repo=broken" in log and "ev=commits_repo_timeout repo=slow" in log


def test_commits_backfill_30_days_then_start_yesterday(tmp_path):
    root = tmp_path / "repos"
    repo_dirs(root, "app")
    seen = []

    def fake_git(repo, since, email):
        seen.append(since)
        return line("h1", -10)

    out = refresh(FakeCcusage(ccusage_out(t0=3)), git=fake_git, roots=[root])
    assert out["repos"] == 1 and seen == [TODAY - dt.timedelta(days=29)]
    rows = history.load()
    assert rows[d(-10)]["commits"] == 1 and rows[d(-29)]["commits"] == 0
    assert "commits" not in rows.get(d(-30), {})
    refresh(FakeCcusage(ccusage_out(t0=3)), git=fake_git, roots=[root])
    assert seen[-1] == TODAY - dt.timedelta(days=1)
    assert history.load()[d(-10)]["commits"] == 1  # outside the new window: left alone


def test_no_git_identity_is_an_error_that_names_the_fix(monkeypatch, tmp_path):
    root = tmp_path / "repos"
    repo_dirs(root, "app")

    def no_email():
        raise history.SourceError("git has no user.email; set it with `git config --global user.email <you>`")
    monkeypatch.setattr(history, "author_email", no_email)
    out = history.refresh(NOW, ccusage=FakeCcusage(ccusage_out(t0=3)), git=no_git, roots=[root])
    assert any("git config --global user.email" in e for e in out["errors"])
    assert history.load()[d(0)]["work_tokens"] == 3  # the other sources still went in


def test_an_unreadable_history_file_names_the_fix(tmp_state):
    history.days_file().parent.mkdir(parents=True)
    history.days_file().write_text("{not json")
    with pytest.raises(history.SourceError, match="stats refresh"):
        history.load()


# ---- the commands ------------------------------------------------------------------------------

def test_stats_show_prints_plain_lines_and_json(capsys):
    refresh(FakeCcusage(ccusage_out(m1=1_000_000, t0=2_000_000)))
    assert cli.main(["stats", "show"]) == 0
    out = capsys.readouterr().out
    assert "work tokens, past 30 days" in out and "Streak:" in out
    assert cli.main(["stats", "show", "--json"]) == 0
    s = json.loads(capsys.readouterr().out)
    assert s["chart"]["days"] == 12 and len(s["chart"]["values"]) == 12


def test_stats_show_with_no_history_says_what_to_run(capsys):
    assert cli.main(["stats", "show"]) == 1
    assert "lametric stats refresh" in capsys.readouterr().err


def test_stats_refresh_keeps_todays_usage_from_the_same_ccusage_run(monkeypatch, tmp_state, capsys):
    cc = FakeCcusage(ccusage_out(m1=10, t0=20))
    monkeypatch.setattr(history, "run_ccusage", cc)
    assert cli.main(["stats", "refresh"]) == 0
    assert len(cc.since) == 1
    usage = json.loads((tmp_state / "usage" / "today.json").read_text())
    from lametric import snapshot
    assert snapshot.today_usage(usage, d(0))["work_tokens"] == 20
    assert snapshot.today_usage(usage, d(-2)) is None  # a day with no row is not today
    assert "days in the history" in capsys.readouterr().out


def test_stats_push_dry_run_prints_frames_and_records_nothing(monkeypatch, tmp_state, capsys):
    monkeypatch.setattr(pusher, "refresh_usage", lambda: True)
    assert cli.main(["stats", "push", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "1. (" in out and "last-sent mark is untouched" in out
    assert not (tmp_state / "pusher" / "last_sent.json").exists()


def test_repo_scans_never_follow_a_symlinked_folder(tmp_path, monkeypatch):
    """A symlink under the repos folder can point into another app's container; opening it from
    the background job waits on a macOS privacy prompt, which hung the sender. Neither scan follows one."""
    root = tmp_path / "git"
    thread(root, "hub", "t_1", [{"ev": "thread", "author": "owner", "ts": utc(ts(0, 9))}])
    (root / "hub" / ".git").mkdir()
    outside = tmp_path / "app-container"
    thread(outside.parent, outside.name, "t_2", [{"ev": "thread", "author": "owner", "ts": utc(ts(0, 9))}])
    (outside / ".git").mkdir()
    (root / "app").symlink_to(outside)
    (root / "hub-alias").symlink_to(root / "hub")
    real_iterdir = type(root).iterdir

    def guarded(self):
        if self.resolve() == outside.resolve():
            raise AssertionError("opened the symlinked folder")
        return real_iterdir(self)

    monkeypatch.setattr(type(root), "iterdir", guarded)
    assert list(activity.load_threads([root])) == ["t_1.jsonl"]
    assert history.repos([root]) == [root / "hub"]
