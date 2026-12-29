"""Build the one snapshot a Mac sends (design section 5.3).

{host, ts, five_hour:{pct, resets_at}, seven_day:{pct, resets_at},
 today:{tokens, work_tokens, est_cost_usd}, sessions:{active, waiting}, state,
 comments:{mine_today, mine_total, open}, artifacts:{total, today}}
"""
from __future__ import annotations

import json
import socket
import time

from . import activity, state

WORKING_SECONDS = 60          # a prompt in the last minute means "working"
LONG_TURN_SECONDS = 120       # "done" only after a long turn (design 5.2)
DONE_SHOWN_SECONDS = 300      # how long "done" stays up
SESSION_GONE_SECONDS = 6 * 3600  # a session with no event for 6 h is not active
WAITING_SECONDS = 30 * 60        # a question unanswered for 30 min was walked away from


def merge_windows(reports: list[dict], now: float) -> dict:
    """Limit windows belong to the account, not the Mac or the session.

    Take each window from the NEWEST report that has it, and drop it once its reset time has
    passed. (A max would let a stale 90% beat a fresh 5% after a reset.)
    """
    out = {}
    for name in ("five_hour", "seven_day"):
        have = [r for r in reports if name in r]
        if not have:
            continue
        w = max(have, key=lambda r: r["ts"])[name]
        if w["resets_at"] and w["resets_at"] <= now:
            continue
        out[name] = w
    return out


def session_state(sessions: list[dict], now: float) -> tuple[str, int, int]:
    """Return (state, active, waiting) from each session's last hook event."""
    live = [s for s in sessions if s["event"] != "end" and now - s["ts"] < SESSION_GONE_SECONDS]
    waiting = sum(1 for s in live if s["event"] == "notification" and now - s["ts"] < WAITING_SECONDS)
    if waiting:
        return "waiting", len(live), waiting
    if any(s["event"] == "prompt" and now - s["ts"] < WORKING_SECONDS for s in live):
        return "working", len(live), 0
    if any(s["event"] == "stop" and now - s["ts"] < DONE_SHOWN_SECONDS for s in live):
        return "done", len(live), 0
    return "idle", len(live), 0


def today_usage(ccusage_daily: dict | None, day: str | None = None) -> dict | None:
    """Today's tokens and estimated cost from `ccusage daily --json --offline`.

    The file can hold several days (the history refresh runs ccusage from yesterday or earlier),
    so with `day` ("YYYY-MM-DD") only that day's row counts; without it, the last row.
    `work_tokens` leaves out cache reads (context Claude re-reads), which are most of the total and
    say little about how much was done; it is the number the clock shows."""
    if not ccusage_daily or not ccusage_daily.get("daily"):
        return None
    rows = ccusage_daily["daily"]
    if day is not None:
        rows = [r for r in rows if r.get("period") == day]
        if not rows:
            return None
    day = rows[-1]
    work = sum(int(day.get(k, 0)) for k in ("inputTokens", "outputTokens", "cacheCreationTokens"))
    return {"tokens": int(day.get("totalTokens", 0)), "work_tokens": work,
            "est_cost_usd": round(float(day.get("totalCost", 0)), 2)}


def build(now: float | None = None, host: str | None = None, with_activity: bool = True) -> dict:
    now = now if now is not None else time.time()
    usage_file = state.state_dir() / "usage" / "today.json"
    usage = None
    if usage_file.exists():
        usage = json.loads(usage_file.read_text())
    st, active, waiting = session_state(state.read_dir("sessions"), now)
    snap = {
        "host": host or socket.gethostname().split(".")[0],
        "ts": int(now),
        **merge_windows(state.read_dir("limits"), now),
        "sessions": {"active": active, "waiting": waiting},
        "state": st,
    }
    t = today_usage(usage, time.strftime("%Y-%m-%d", time.localtime(now)))
    if t:
        snap["today"] = t
    if with_activity:
        snap["comments"] = activity.comments(now)
        arts = activity.artifacts(now)
        if arts:
            snap["artifacts"] = arts
    return snap
