"""Small JSON state files written by the status line and by hooks, read by the snapshot.

Design section 5.3: the status line and the hooks only write files (no network), so they stay
instant. One file per session, so two sessions never write the same file.

Layout under the state folder (default ~/.local/state/claude-clock, or $CLAUDE_CLOCK_STATE):
  limits/<session_id>.json    the rate-limit windows from the last status line update
  sessions/<session_id>.json  the last hook event of the session
  usage/today.json            the last `ccusage daily --json --offline` output
  history/days.json           one row of facts per local day (lametric/history.py)
  history/session_starts.jsonl  one line per SessionStart: time, session id, source
  pusher/last_sent.json, pusher/last_refresh.json  when the pusher last sent and refreshed
  claude-clock.log            ev= lines (UTC), never a secret value
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

EVENTS = ("start", "prompt", "notification", "stop", "end")
_SAFE_ID = re.compile(r"[^A-Za-z0-9_.-]")


def state_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CLOCK_STATE", Path.home() / ".local/state/claude-clock"))


def log(ev: str, **kv) -> None:
    """Append one ev= line. Values are ids, counts and states only, never secrets."""
    d = state_dir()
    d.mkdir(parents=True, exist_ok=True)
    parts = " ".join(f"{k}={v}" for k, v in kv.items())
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(d / "claude-clock.log", "a") as f:
        f.write(f"{stamp} pid={os.getpid()} ev={ev} {parts}\n".rstrip() + "\n")


def _write_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(data, separators=(",", ":")))
    os.replace(tmp, path)


def _session_file(kind: str, session_id: str) -> Path:
    if not session_id:
        raise ValueError("input has no session_id")
    return state_dir() / kind / f"{_SAFE_ID.sub('_', session_id)}.json"


def record_statusline(payload: dict, now: float | None = None) -> bool:
    """Keep only the rate-limit windows from a status line JSON payload.

    Returns False (and writes nothing) when the payload has no rate_limits yet: Claude Code adds
    them only for claude.ai plans, and only after the first API answer of a session.
    """
    limits = payload.get("rate_limits") or {}
    windows = {}
    for name in ("five_hour", "seven_day"):
        w = limits.get(name)
        if isinstance(w, dict) and "used_percentage" in w:
            windows[name] = {"pct": float(w["used_percentage"]), "resets_at": int(w.get("resets_at") or 0)}
    dropped = [n for n in limits if n not in windows]
    path = _session_file("limits", payload.get("session_id", ""))
    try:
        before = sorted(k for k in json.loads(path.read_text()) if k != "ts")
    except (OSError, ValueError):
        before = None
    if before != sorted(windows) or dropped:  # log only when the set of windows changes
        # field names only (never values), so a renamed field shows up as a drop with its reason
        fields = {f"{n}_fields": ",".join(sorted(limits[n])) if isinstance(limits[n], dict)
                  else type(limits[n]).__name__ for n in dropped}
        log("statusline_windows", seen=",".join(sorted(limits)) or "none",
            kept=",".join(sorted(windows)) or "none", **fields)
    if not windows:
        return False
    _write_atomic(path,
                  {"ts": now if now is not None else time.time(), **windows})
    return True


def record_event(event: str, payload: dict, now: float | None = None) -> None:
    """Record a hook event (design section 5.2) as the session's latest state."""
    if event not in EVENTS:
        raise ValueError(f"unknown event {event!r}; expected one of {', '.join(EVENTS)}")
    _write_atomic(_session_file("sessions", payload.get("session_id", "")),
                  {"ts": now if now is not None else time.time(), "event": event})


def read_dir(kind: str) -> list[dict]:
    out = []
    for p in sorted((state_dir() / kind).glob("*.json")):
        try:
            out.append(json.loads(p.read_text()))
        except (OSError, json.JSONDecodeError) as e:
            log("state_unreadable", file=p.name, err=type(e).__name__)
    return out
