"""Unit tests for the pusher cycle and loop. No network, no real ccusage, a throwaway state folder."""
import json
import os
import signal

import pytest

from lametric import cli, pusher, state

NOW = 1_800_000_000


@pytest.fixture(autouse=True)
def tmp_state(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CLOCK_STATE", str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def no_real_ccusage(monkeypatch):
    def boom(args):
        raise AssertionError("a test ran the real ccusage refresh")
    monkeypatch.setattr(cli, "cmd_usage_refresh", boom)
    monkeypatch.setattr(cli, "cmd_stats_refresh", boom)


class FakeSend:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, frames):
        self.calls.append(frames)
        if self.fail:
            raise ConnectionError("clock away")


class FakeRefresh:
    def __init__(self, ok=True):
        self.calls = 0
        self.ok = ok

    def __call__(self):
        self.calls += 1
        return self.ok


def write_usage(tmp_state, mtime):
    p = tmp_state / "usage" / "today.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"daily": [{"totalTokens": 1000, "totalCost": 1.0}]}))
    os.utime(p, (mtime, mtime))
    return p


# A plan reading the sender passes on: plan used shows as a sentence and a bar at any percent.
def limits(pct):
    state.record_statusline({"session_id": "a", "rate_limits": {
        "five_hour": {"used_percentage": pct, "resets_at": NOW + 3600}}}, now=NOW - 30)


def log_text(tmp_state):
    return (tmp_state / "claude-clock.log").read_text()


def sent_texts(frames_):
    return [f.get("text") for f in frames_]


@pytest.fixture
def fresh(tmp_state):
    write_usage(tmp_state, NOW - 10)


def test_first_cycle_sends(fresh, tmp_state):
    send = FakeSend()
    limits(85)
    assert pusher.cycle(send, now=NOW, refresh=FakeRefresh()) == "sent"
    assert len(send.calls) == 1 and "85% OF THE 5-HOUR WINDOW USED" in sent_texts(send.calls[0])
    assert json.loads((tmp_state / "pusher" / "last_sent.json").read_text())["ts"] == NOW


def test_unchanged_second_cycle_skips(fresh, tmp_state):
    send = FakeSend()
    limits(85)
    pusher.cycle(send, now=NOW, refresh=FakeRefresh())
    assert pusher.cycle(send, now=NOW, refresh=FakeRefresh()) == "unchanged"
    assert len(send.calls) == 1
    assert "ev=push_skip reason=unchanged" in log_text(tmp_state)


def test_changed_snapshot_sends_again(fresh):
    send = FakeSend()
    limits(85)
    pusher.cycle(send, now=NOW, refresh=FakeRefresh())
    limits(90)
    assert pusher.cycle(send, now=NOW, refresh=FakeRefresh()) == "sent"
    assert ["85% OF THE 5-HOUR WINDOW USED" in sent_texts(send.calls[0]),
            "90% OF THE 5-HOUR WINDOW USED" in sent_texts(send.calls[1])] == [True, True]


def test_failed_send_retries_next_cycle(fresh, tmp_state):
    limits(85)
    bad = FakeSend(fail=True)
    assert pusher.cycle(bad, now=NOW, refresh=FakeRefresh()) == "failed"
    assert "ev=push_failed err=ConnectionError" in log_text(tmp_state)
    assert not (tmp_state / "pusher" / "last_sent.json").exists()
    good = FakeSend()
    assert pusher.cycle(good, now=NOW, refresh=FakeRefresh()) == "sent"
    assert len(good.calls) == 1


def test_refresh_runs_at_most_every_5_minutes(tmp_state):
    r = FakeRefresh()
    pusher.cycle(FakeSend(), now=NOW, refresh=r)  # never refreshed yet
    assert r.calls == 1
    pusher.cycle(FakeSend(), now=NOW + 60, refresh=r)
    assert r.calls == 1
    pusher.cycle(FakeSend(), now=NOW + pusher.REFRESH_SECONDS + 1, refresh=r)
    assert r.calls == 2


def test_a_failing_refresh_is_not_retried_every_cycle(tmp_state):
    r = FakeRefresh(ok=False)
    pusher.cycle(FakeSend(), now=NOW, refresh=r)
    pusher.cycle(FakeSend(), now=NOW + 60, refresh=r)
    assert r.calls == 1
    assert "ev=pusher_refresh_failed err=nonzero" in log_text(tmp_state)


def test_frames_go_out_before_the_refresh(fresh):
    order = []
    pusher.cycle(lambda fr: order.append("send"), now=NOW, refresh=lambda: order.append("refresh") or True)
    assert order == ["send", "refresh"]


def test_failed_refresh_goes_on_with_old_file(tmp_state):
    write_usage(tmp_state, NOW - 600)
    send = FakeSend()
    assert pusher.cycle(send, now=NOW, refresh=FakeRefresh(ok=False)) == "sent"
    assert "ev=pusher_refresh_failed" in log_text(tmp_state)

    def raises():
        raise ValueError("bad ccusage json")
    limits(95)
    assert pusher.cycle(send, now=NOW + pusher.REFRESH_SECONDS + 1, refresh=raises) == "sent"
    assert "err=ValueError" in log_text(tmp_state)


def test_unchanged_frames_are_resent_after_10_minutes(fresh, tmp_state):
    send = FakeSend()
    limits(85)
    pusher.cycle(send, now=NOW, refresh=FakeRefresh())
    assert pusher.cycle(send, now=NOW + pusher.RESEND_SECONDS - 1, refresh=FakeRefresh()) == "unchanged"
    assert pusher.cycle(send, now=NOW + pusher.RESEND_SECONDS, refresh=FakeRefresh()) == "sent"
    assert len(send.calls) == 2
    assert "reason=resend" in log_text(tmp_state)


def test_force_sends_unchanged_frames(fresh):
    send = FakeSend()
    pusher.cycle(send, now=NOW, refresh=FakeRefresh())
    assert pusher.cycle(send, now=NOW + 1, refresh=FakeRefresh(), force=True) == "sent"
    assert len(send.calls) == 2


def test_a_dry_run_records_nothing(fresh, tmp_state):
    # else the real pusher would take the dry run's frames as already sent
    assert pusher.cycle(FakeSend(), now=NOW, refresh=FakeRefresh(), record=False) == "sent"
    assert not (tmp_state / "pusher" / "last_sent.json").exists()
    real = FakeSend()
    assert pusher.cycle(real, now=NOW, refresh=FakeRefresh()) == "sent"
    assert len(real.calls) == 1


def test_default_refresh_maps_nonzero_to_failure(monkeypatch):
    monkeypatch.setattr(cli, "cmd_stats_refresh", lambda args: 1)
    assert pusher.refresh_usage() is False
    monkeypatch.setattr(cli, "cmd_stats_refresh", lambda args: 0)
    assert pusher.refresh_usage() is True


def test_dry_run_send_logs_count(tmp_state):
    pusher.dry_run_send([{"text": "a"}, {"text": "b"}])
    assert "ev=push_dry_run frames=2" in log_text(tmp_state)


def test_run_loop_runs_max_cycles(fresh, tmp_state):
    send = FakeSend()
    assert pusher.run_loop(send, interval=0, max_cycles=2, refresh=FakeRefresh()) == 2
    log = log_text(tmp_state)
    assert log.count("ev=cycle_begin") == 2 and log.count("ev=cycle_end") == 2
    assert "ev=pusher_stop" in log


def test_sigterm_ends_loop_cleanly(fresh, tmp_state):
    before = signal.getsignal(signal.SIGTERM)

    def send(frames):
        os.kill(os.getpid(), signal.SIGTERM)

    assert pusher.run_loop(send, interval=60, max_cycles=5, refresh=FakeRefresh()) == 1
    assert "ev=pusher_stop cycles=1 reason=sigterm" in log_text(tmp_state)
    assert signal.getsignal(signal.SIGTERM) is before
