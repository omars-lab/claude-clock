"""The background pusher (design section 5.3, step 3): one cycle every 60 s.

Each cycle builds the snapshot and the clock frames and sends them when they differ from the last
frames sent, or when the last send is over RESEND_SECONDS old (so frames something else put up,
such as a test frame, never stay). Then, at most every REFRESH_SECONDS, it refreshes the history
(`lametric stats refresh`: ccusage, comments, artifacts, session starts, commits), whose ccusage
run also keeps today's tokens. Sending comes first so a slow refresh never delays the clock.

The send function is passed in, so this module never talks to the network itself; `dry_run_send`
only logs. All lines go to the shared ev= log (state.log), with UTC time and pid.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import signal
import threading
import time
from collections.abc import Callable

from . import frames, history, snapshot, state, stats

REFRESH_SECONDS = 300  # ccusage and the history every 5 minutes (design 5.1)
USAGE_MAX_AGE_SECONDS = REFRESH_SECONDS  # the old name
RESEND_SECONDS = 600   # resend unchanged frames every 10 minutes
DEFAULT_INTERVAL_SECONDS = 60

Send = Callable[[list[dict]], object]


def _usage_file():
    return state.state_dir() / "usage" / "today.json"


def _last_sent_file():
    return state.state_dir() / "pusher" / "last_sent.json"


def _last_refresh_file():
    return state.state_dir() / "pusher" / "last_refresh.json"


def refresh_usage() -> bool:
    """Refresh the history and today's tokens once (the same code as `lametric stats refresh`).
    True when every source worked."""
    from . import cli  # imported here: cli imports this module to add `push --loop`

    return cli.cmd_stats_refresh(None) == 0


def dry_run_send(frames_: list[dict]) -> None:
    """A send that only logs, for trying the loop without a clock."""
    state.log("push_dry_run", frames=len(frames_))


def build_frames(now: float | None = None) -> list[dict]:
    """The reel as it would go out now: the snapshot plus the day-by-day history's summary.
    An unreadable or empty history leaves only the snapshot's stats (logged, not fatal)."""
    now = now if now is not None else time.time()
    summary = None
    try:
        rows = history.load()
    except history.SourceError as e:
        state.log("frames_history_unreadable", err=type(e).__name__)
    else:
        if rows:
            summary = stats.summary(rows, dt.date.fromtimestamp(now))
        else:
            state.log("frames_history_empty", msg='"run lametric stats refresh"')
    return frames.build(snapshot.build(now), now, summary)


def frames_hash(frames_: list[dict]) -> str:
    return hashlib.sha256(json.dumps(frames_, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _read(path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as e:
        state.log("state_unreadable", file=path.name, err=type(e).__name__)
        return {}


def _refresh_if_stale(refresh: Callable[[], object], now: float) -> None:
    """Run `refresh` when the last attempt is over REFRESH_SECONDS old. The attempt is noted
    first, so a failing refresh is retried in 5 minutes, not every cycle."""
    last = _read(_last_refresh_file()).get("ts")
    if last is not None and now - last <= REFRESH_SECONDS:
        return
    state._write_atomic(_last_refresh_file(), {"ts": now})
    try:
        ok = refresh()
    except Exception as e:  # a bad refresh must not stop the clock updating
        ok = False
        state.log("pusher_refresh_failed", err=type(e).__name__)
    else:
        if not ok:
            state.log("pusher_refresh_failed", err="nonzero")
    if not ok:
        state.log("pusher_refresh_skipped", msg='"going on with the old files"',
                  last=("never" if last is None else int(now - last)))


def send_frames(send: Send, now: float | None = None, *, force: bool = False,
                record: bool = True) -> str:
    """Build the frames and send them when they changed, or the last send is over
    RESEND_SECONDS old, or `force`. Returns "sent", "unchanged" or "failed".
    `record=False` (a dry run) leaves the last-sent file alone, so the real pusher still sends."""
    now = now if now is not None else time.time()
    fr = build_frames(now)
    h = frames_hash(fr)
    last = _read(_last_sent_file())
    if force:
        reason = "force"
    elif last.get("hash") != h:
        reason = "changed"
    elif now - last.get("ts", 0) >= RESEND_SECONDS:
        reason = "resend"
    else:
        state.log("push_skip", reason="unchanged")
        return "unchanged"
    try:
        send(fr)
    except Exception as e:  # not saving the hash means the next cycle retries
        state.log("push_failed", err=type(e).__name__)
        return "failed"
    if record:
        state._write_atomic(_last_sent_file(), {"hash": h, "ts": now})
    state.log("push_sent", frames=len(fr), reason=reason, recorded="yes" if record else "no")
    return "sent"


def cycle(send: Send, now: float | None = None, refresh: Callable[[], object] | None = None,
          *, force: bool = False, record: bool = True) -> str:
    """One pusher cycle: send (when due), then refresh (when stale). Returns the send's result."""
    now = now if now is not None else time.time()
    result = send_frames(send, now, force=force, record=record)
    _refresh_if_stale(refresh or refresh_usage, now)
    return result


def run_loop(send: Send | None, interval: float = DEFAULT_INTERVAL_SECONDS, max_cycles: int | None = None,
             refresh: Callable[[], object] | None = None,
             cycle_fn: Callable[[], str] | None = None, record: bool = True) -> int:
    """Run `cycle` every `interval` seconds until SIGTERM (or `max_cycles`, for tests).

    `cycle_fn`, when given, runs instead of the clock cycle (the Worker sender uses it).
    `record=False` (a dry run) never writes the last-sent file.
    Returns the number of cycles run. An error inside a cycle is logged and the loop goes on, so
    one bad state file does not make launchd restart the job over and over.
    """
    stop = threading.Event()

    def on_term(signum, frame):
        stop.set()

    previous = signal.signal(signal.SIGTERM, on_term)
    count = 0
    state.log("pusher_start", interval=interval)
    try:
        while not stop.is_set():
            state.log("cycle_begin", n=count + 1)
            try:
                result = cycle_fn() if cycle_fn else cycle(send, refresh=refresh, record=record)
                state.log("cycle_end", result=result)
            except Exception as e:
                state.log("cycle_end", result="error", err=type(e).__name__)
            count += 1
            if max_cycles is not None and count >= max_cycles:
                break
            stop.wait(interval)
    finally:
        signal.signal(signal.SIGTERM, previous)
    state.log("pusher_stop", cycles=count, reason=("sigterm" if stop.is_set() else "max_cycles"))
    return count
