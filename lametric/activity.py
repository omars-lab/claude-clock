"""Counts of the owner's work for the clock, besides tokens: comments left on local hub pages, and
claude.ai artifacts created.

Hub comments: every repo under the comment roots that uses page comments keeps its threads in
`.page-comments/threads/<id>.jsonl`. A thread can sit in several worktrees of one repo, so threads
are keyed by id and the longest copy wins. The scan is cached for COMMENTS_MAX_AGE_SECONDS.

Artifacts: the background pusher can't ask claude.ai, and must not use Claude's sign-in to try.
Instead a PostToolUse hook (`lametric event artifact`) notes each artifact a session creates, and
`lametric stats artifacts --set N` records the total once, from a session that can list them.
The total shown is that number plus the creations noted since it was set.

Settings: CLAUDE_CLOCK_COMMENT_ROOTS, folders separated by ":" (default ~/Workspace/git).
"""
from __future__ import annotations

import calendar
import json
import os
import time
from pathlib import Path

from . import state

COMMENTS_MAX_AGE_SECONDS = 600
# Authors that are not the owner: Claude and the hubs' own agents.
NOT_OWNER = {"claude", "hub-agent", "reviewer", "stand-in", "decisions"}
CLOSED = {"resolved", "dismissed"}
ARTIFACT_TOOLS = {"mcp__claude-artifacts__publish_version", "mcp__claude-artifacts__publish_files",
                  "mcp__claude-artifacts__create_from_type"}


def comment_roots() -> list[Path]:
    raw = os.environ.get("CLAUDE_CLOCK_COMMENT_ROOTS") or str(Path.home() / "Workspace/git")
    return [Path(p).expanduser() for p in raw.split(":") if p]


def repo_dirs(root: Path) -> list[Path]:
    """The folders right under `root`, without following symlinks. A symlink there can point into
    another app's container (NotePlan's, say); opening it from the background job makes macOS ask
    for "data from other apps", and the open waits for that answer, which hung the sender. A symlink
    to a repo under the same root is already counted as itself."""
    if not root.is_dir():
        return []
    return sorted(e for e in root.iterdir() if not e.is_symlink() and e.is_dir())


def _local_day(ts: str | float) -> str:
    """The owner's calendar day (local time, as ccusage counts) of an ISO-8601 UTC stamp or epoch."""
    if isinstance(ts, str):
        ts = calendar.timegm(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S"))
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def load_threads(roots: list[Path]) -> dict[str, list[dict]]:
    """{thread id: rows} over every repo under the roots; of several copies, the longest wins."""
    threads: dict[str, list[dict]] = {}
    for root in roots:
        for f in (t for repo in repo_dirs(root) for t in (repo / ".page-comments" / "threads").glob("*.jsonl")):
            try:
                rows = [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
            except (OSError, ValueError) as e:
                state.log("comments_unreadable", file=f.name, err=type(e).__name__)
                continue
            if len(rows) > len(threads.get(f.name, [])):
                threads[f.name] = rows
    return threads


def _is_mine(r: dict) -> bool:
    return r.get("ev") in ("thread", "reply") and r.get("author") not in NOT_OWNER


def count_comments(threads: dict[str, list[dict]], now: float) -> dict:
    """{mine_today, mine_total, open}."""
    today = _local_day(now)
    mine_today = mine_total = open_ = 0
    for rows in threads.values():
        status = "open"
        for r in rows:
            if _is_mine(r):
                mine_total += 1
                if r.get("ts") and _local_day(r["ts"]) == today:
                    mine_today += 1
            elif r.get("ev") == "status" and r.get("status"):
                status = r["status"]
        open_ += status not in CLOSED
    return {"mine_today": mine_today, "mine_total": mine_total, "open": open_}


def comments_by_day(threads: dict[str, list[dict]]) -> dict[str, int]:
    """{day: comments the owner left that day}, by the same rules as count_comments."""
    days: dict[str, int] = {}
    for rows in threads.values():
        for r in rows:
            if _is_mine(r) and r.get("ts"):
                d = _local_day(r["ts"])
                days[d] = days.get(d, 0) + 1
    return days


def scan_comments(roots: list[Path], now: float) -> dict:
    """{mine_today, mine_total, open} over every thread under the roots."""
    return count_comments(load_threads(roots), now)


def _comments_cache() -> Path:
    return state.state_dir() / "activity" / "comments.json"


def save_comment_counts(now: float, counts: dict) -> None:
    """Keep a scan's counts as the cache `comments` reads (so a history refresh's scan serves both)."""
    state._write_atomic(_comments_cache(), {"ts": now, "day": _local_day(now), "counts": counts})


def comments(now: float | None = None, roots: list[Path] | None = None) -> dict:
    """The cached comment counts, rescanned once they are older than COMMENTS_MAX_AGE_SECONDS."""
    now = now if now is not None else time.time()
    try:
        cached = json.loads(_comments_cache().read_text())
        if now - cached["ts"] <= COMMENTS_MAX_AGE_SECONDS and cached.get("day") == _local_day(now):
            return cached["counts"]
    except (OSError, ValueError, KeyError):
        pass
    t0 = time.monotonic()
    counts = scan_comments(roots or comment_roots(), now)
    save_comment_counts(now, counts)
    state.log("comments_scanned", ms=int((time.monotonic() - t0) * 1000), **counts)
    return counts


# ---- artifacts ---------------------------------------------------------------------------------

def _artifacts_dir() -> Path:
    return state.state_dir() / "artifacts"


def is_creation(payload: dict) -> bool:
    """A PostToolUse payload that made a new artifact: create_from_type, or a publish with no slug."""
    tool = payload.get("tool_name", "")
    if tool not in ARTIFACT_TOOLS:
        return False
    return tool.endswith("create_from_type") or not (payload.get("tool_input") or {}).get("slug")


def record_artifact(payload: dict, now: float | None = None) -> bool:
    """Note one artifact creation (the time only; never its title or content)."""
    if not is_creation(payload):
        return False
    d = _artifacts_dir()
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "created.jsonl", "a") as f:
        f.write(json.dumps({"ts": now if now is not None else time.time()}) + "\n")
    return True


def set_artifact_total(count: int, now: float | None = None) -> None:
    if count < 0:
        raise ValueError("the artifact count can't be below 0")
    state._write_atomic(_artifacts_dir() / "total.json",
                        {"count": int(count), "ts": now if now is not None else time.time()})


def artifacts(now: float | None = None) -> dict | None:
    """{total, today}, or None before a total was ever set."""
    now = now if now is not None else time.time()
    try:
        base = json.loads((_artifacts_dir() / "total.json").read_text())
    except (OSError, ValueError):
        return None
    created = []
    try:
        created = [json.loads(line)["ts"] for line in
                   (_artifacts_dir() / "created.jsonl").read_text().splitlines() if line.strip()]
    except (OSError, ValueError, KeyError):
        pass
    today = _local_day(now)
    return {"total": base["count"] + sum(1 for t in created if t > base["ts"]),
            "today": sum(1 for t in created if _local_day(t) == today)}
