"""Day-by-day history of the work done, for the clock's highlight reel (`lametric stats`).

One row per local calendar day, with facts only:
  date, work_tokens, est_cost_usd, comments_left, artifacts_made, sessions_started, commits
Totals, streaks, records, 30-day sums and the chart are worked out from the rows when read
(lametric/stats.py), never stored (save the inputs, work out the rest).

A field missing from a row means "not counted that day" (before counting began), not 0. Each
source starts counting at its own time: tokens from the oldest day ccusage knows, commits from 30
days before the first refresh, session starts from when the hook began logging them, artifacts
from when the artifact count was first set or noted, comments from the oldest comment.

Each refresh rewrites, field by field, the days from the last day that field was counted (and at
least from yesterday) through today. The first refresh of a field backfills all its source has.
A source that fails leaves its stored values alone; the others still go on.

File: <state folder>/history/days.json, written only by `refresh`.

Settings: CLAUDE_CLOCK_COMMIT_ROOTS, folders separated by ":" whose direct subfolders are git repos
(default: the same as CLAUDE_CLOCK_COMMENT_ROOTS).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import activity, state

CCUSAGE_VERSION = "20.1.4"  # pinned (design 5.1); needs node 20 or later
CCUSAGE_TIMEOUT_SECONDS = 180       # a few days; today-only runs have taken up to 32 s
CCUSAGE_BACKFILL_TIMEOUT_SECONDS = 600  # every day ccusage knows, once
COMMIT_BACKFILL_DAYS = 30
GIT_TIMEOUT_SECONDS = 30
GIT_WORKERS = 8
GITHUB_WEB_COMMITTER = "noreply@github.com"  # merges and squashes made on github.com
STARTED_SOURCES = {"startup", "clear", None}  # SessionStart also fires on resume and compact
FIELDS = ("work_tokens", "est_cost_usd", "comments_left", "artifacts_made", "sessions_started", "commits")


class SourceError(RuntimeError):
    """One source could not be read. The message names the fix."""


# ---- storage ----------------------------------------------------------------------------------

def _dir() -> Path:
    return state.state_dir() / "history"


def days_file() -> Path:
    return _dir() / "days.json"


def starts_file() -> Path:
    return _dir() / "session_starts.jsonl"


def load() -> dict[str, dict]:
    """{date: row} from the history file; {} before the first refresh."""
    try:
        rows = json.loads(days_file().read_text())["days"]
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SourceError(f"the history file {days_file()} is unreadable ({type(e).__name__}); "
                          "move it aside and run `lametric stats refresh` to rebuild it") from e
    return {r["date"]: r for r in rows}


def save(rows: dict[str, dict]) -> None:
    state._write_atomic(days_file(), {"days": [rows[d] for d in sorted(rows)]})


def merge(rows: dict[str, dict], field: str, values: dict[str, int | float]) -> None:
    """Set one field on each given day, adding a row for a day not seen yet."""
    for day, v in values.items():
        rows.setdefault(day, {"date": day})[field] = v


def last_counted(rows: dict[str, dict], field: str) -> str | None:
    have = [d for d, r in rows.items() if r.get(field) is not None]
    return max(have) if have else None


def window_start(rows: dict[str, dict], field: str, today: dt.date) -> dt.date | None:
    """First day to rewrite for a field: the last counted day, at the latest yesterday.
    None when the field was never counted (backfill everything the source has)."""
    last = last_counted(rows, field)
    if last is None:
        return None
    return min(dt.date.fromisoformat(last), today - dt.timedelta(days=1))


def day_range(start: dt.date, end: dt.date) -> list[str]:
    return [(start + dt.timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]


def _fill(counts: dict[str, int], start: dt.date, today: dt.date) -> dict[str, int]:
    """Every day from start to today, 0 where the source had nothing."""
    return {d: counts.get(d, 0) for d in day_range(start, today)}


def local_day(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))


# ---- session starts (written by the SessionStart hook) -----------------------------------------

def record_start(payload: dict, now: float | None = None) -> None:
    """Append one SessionStart: time, session id and the hook's `source`. Nothing else."""
    starts_file().parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": now if now is not None else time.time(), "session_id": payload.get("session_id", ""),
           "source": payload.get("source")}
    with open(starts_file(), "a") as f:
        f.write(json.dumps(row) + "\n")


def _jsonl(path: Path) -> list[dict]:
    try:
        text = path.read_text()
    except FileNotFoundError:
        return []
    try:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    except ValueError as e:
        raise SourceError(f"{path} has a line that is not JSON; fix or remove that line") from e


def sessions_by_day(starts: list[dict]) -> dict[str, int]:
    """New sessions per day: unique session ids started fresh (startup or /clear), not resumes
    or compactions."""
    ids: dict[str, set] = {}
    for s in starts:
        if s.get("source") in STARTED_SOURCES:
            ids.setdefault(local_day(s["ts"]), set()).add(s.get("session_id") or f"?{s['ts']}")
    return {d: len(v) for d, v in ids.items()}


# ---- artifacts --------------------------------------------------------------------------------

def artifacts_by_day() -> tuple[dict[str, int], str | None]:
    """({day: artifacts made}, the day counting began) from the creations the hook noted.
    Counting begins when the total was first set or the first creation was noted."""
    d = state.state_dir() / "artifacts"
    created = [r["ts"] for r in _jsonl(d / "created.jsonl")]
    began = list(created)
    try:
        began.append(json.loads((d / "total.json").read_text())["ts"])
    except (OSError, ValueError, KeyError):
        pass
    counts = Counter(local_day(t) for t in created)
    return dict(counts), (local_day(min(began)) if began else None)


# ---- tokens (ccusage) -------------------------------------------------------------------------

def run_ccusage(since: dt.date | None, timeout: float | None = None) -> dict:
    """`ccusage daily --json --offline`, from `since` (None: every day it knows). Raises SourceError."""
    cmd = ["npx", "-y", f"ccusage@{CCUSAGE_VERSION}", "daily", "--json", "--offline"]
    if since is not None:
        cmd += ["--since", since.strftime("%Y%m%d")]
    timeout = timeout or (CCUSAGE_TIMEOUT_SECONDS if since else CCUSAGE_BACKFILL_TIMEOUT_SECONDS)
    state.log("ccusage_begin", since=since.isoformat() if since else "all", timeout=timeout)
    t0 = time.time()
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=timeout,
                             env={**os.environ, "DO_NOT_TRACK": "1"})
    except subprocess.TimeoutExpired:
        state.log("ccusage_timeout", seconds=timeout)
        raise SourceError(f"ccusage took over {timeout} s; try again when the Mac is less busy")
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        state.log("ccusage_failed", err=type(e).__name__)
        raise SourceError(f"ccusage failed ({type(e).__name__}); put node 20 or later on PATH") from e
    try:
        data = json.loads(out.stdout)
    except ValueError as e:
        state.log("ccusage_failed", err="bad_json")
        raise SourceError("ccusage printed something that is not JSON; run it by hand to see why") from e
    state.log("ccusage_end", seconds=round(time.time() - t0, 1), days=len(data.get("daily", [])))
    return data


def tokens_by_day(ccusage: dict) -> tuple[dict[str, int], dict[str, float]]:
    """({day: work tokens}, {day: est. cost}). Work tokens are input + output + cache creation,
    no cache reads, as snapshot.today_usage counts them."""
    work, cost = {}, {}
    for row in ccusage.get("daily", []):
        day = row["period"]
        work[day] = sum(int(row.get(k, 0)) for k in ("inputTokens", "outputTokens", "cacheCreationTokens"))
        cost[day] = round(float(row.get("totalCost", 0)), 2)
    return work, cost


# ---- commits ----------------------------------------------------------------------------------

def commit_roots() -> list[Path]:
    raw = os.environ.get("CLAUDE_CLOCK_COMMIT_ROOTS")
    if not raw:
        return activity.comment_roots()
    return [Path(p).expanduser() for p in raw.split(":") if p]


def repos(roots: list[Path]) -> list[Path]:
    """Git repos directly under the roots (a worktree's `.git` is a file; both count)."""
    return sorted(d for root in roots for d in activity.repo_dirs(root) if (d / ".git").exists())


def author_email() -> str:
    try:
        out = subprocess.run(["git", "config", "--global", "user.email"], capture_output=True,
                             text=True, timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as e:
        raise SourceError(f"could not run git ({type(e).__name__}); is git on PATH?") from e
    email = out.stdout.strip()
    if not email:
        raise SourceError("git has no user.email; set it with `git config --global user.email <you>`")
    return email


GitLog = Callable[[Path, dt.date, str], str]


def git_log(repo: Path, since: dt.date, email: str) -> str:
    """One repo's commits by `email` since local midnight of `since`, on every branch, remote
    branch and HEAD (a worktree on a detached HEAD): hash, author time, committer email, subject
    (tab separated). `--ignore-missing` lets a repo with no commits yet read as empty. Raises on
    failure."""
    cmd = ["git", "-C", str(repo), "log", "--branches", "--remotes", "--ignore-missing", "HEAD",
           "--fixed-strings",
           f"--author={email}", f"--since={since.isoformat()} 00:00", "--format=%H%x09%at%x09%ce%x09%s"]
    return subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=GIT_TIMEOUT_SECONDS).stdout


def commits_by_day(roots: list[Path], since: dt.date, email: str,
                   run: GitLog | None = None) -> tuple[dict[str, int], int, int]:
    """({day: commits}, repos read, repos failed). One git log per repo for the whole window.

    A commit counts once: worktrees and clones of one repo give the same hash, and a rebased or
    cherry-picked copy keeps its author time and subject. Merges and squashes made on github.com
    (committer noreply@github.com) are left out; the commits behind them already counted.
    A repo whose git log fails is logged and skipped; the others go on."""
    run = run or git_log
    found = repos(roots)
    state.log("commits_begin", repos=len(found), since=since.isoformat())
    t0 = time.monotonic()

    def one(repo: Path) -> str | None:
        try:
            return run(repo, since, email)
        except subprocess.TimeoutExpired:
            state.log("commits_repo_timeout", repo=repo.name, seconds=GIT_TIMEOUT_SECONDS)
        except (subprocess.CalledProcessError, OSError) as e:
            state.log("commits_repo_failed", repo=repo.name, err=type(e).__name__,
                      code=getattr(e, "returncode", "none"))
        return None

    with ThreadPoolExecutor(max_workers=GIT_WORKERS) as pool:
        outputs = list(pool.map(one, found))
    seen_hash, seen_copy = set(), set()
    counts: Counter = Counter()
    first = since.isoformat()
    for out in outputs:
        for line in (out or "").splitlines():
            parts = line.split("\t", 3)
            if len(parts) < 3:
                continue
            h, at, ce = parts[0], parts[1], parts[2]
            subject = parts[3] if len(parts) > 3 else ""
            if h in seen_hash or ce == GITHUB_WEB_COMMITTER or (at, subject) in seen_copy:
                continue
            seen_hash.add(h)
            seen_copy.add((at, subject))
            day = local_day(int(at))
            if day >= first:  # git filters by committer time; bucket by author time
                counts[day] += 1
    failed = sum(1 for o in outputs if o is None)
    state.log("commits_end", ms=int((time.monotonic() - t0) * 1000), repos=len(found), failed=failed,
              commits=sum(counts.values()))
    return dict(counts), len(found), failed


# ---- refresh ----------------------------------------------------------------------------------

def refresh(now: float | None = None, *, ccusage: Callable[[dt.date | None], dict] | None = None,
            git: GitLog | None = None, email: str | None = None,
            comment_roots: list[Path] | None = None, roots: list[Path] | None = None) -> dict:
    """Bring the history up to date. Returns {days, errors, repos, repos_failed, usage}.

    `usage` is ccusage's raw output (or None), so the caller can keep today's tokens from the
    same run instead of running ccusage twice. The runners are looked up at call time, so tests
    can swap them."""
    ccusage = ccusage or run_ccusage
    git = git or git_log
    now = now if now is not None else time.time()
    today = dt.date.fromisoformat(local_day(now))
    rows = load()
    errors: list[str] = []
    out = {"repos": 0, "repos_failed": 0, "usage": None}
    state.log("history_refresh_begin", days=len(rows))
    t0 = time.monotonic()

    # tokens and cost
    since = window_start(rows, "work_tokens", today)
    try:
        data = ccusage(since)
    except SourceError as e:
        errors.append(f"tokens: {e}")
    else:
        out["usage"] = data
        work, cost = tokens_by_day(data)
        start = since or (dt.date.fromisoformat(min(work)) if work else today)
        merge(rows, "work_tokens", _fill(work, start, today))
        merge(rows, "est_cost_usd", _fill(cost, start, today))

    # comments: one scan feeds the clock's counts (its cache) and the per-day buckets
    try:
        t1 = time.monotonic()
        threads = activity.load_threads(comment_roots or activity.comment_roots())
        counts = activity.count_comments(threads, now)
        activity.save_comment_counts(now, counts)
        state.log("comments_scanned", ms=int((time.monotonic() - t1) * 1000), **counts)
        by_day = activity.comments_by_day(threads)
        since = window_start(rows, "comments_left", today)
        start = since or (dt.date.fromisoformat(min(by_day)) if by_day else today)
        merge(rows, "comments_left", _fill(by_day, start, today))
    except OSError as e:
        errors.append(f"comments: could not read the comment roots ({type(e).__name__}); "
                      "check CLAUDE_CLOCK_COMMENT_ROOTS")

    # artifacts and session starts: their own logs, counted from when they began
    for field, read in (("artifacts_made", artifacts_by_day),
                        ("sessions_started", lambda: _sessions())):
        try:
            counts, began = read()
        except SourceError as e:
            errors.append(f"{field}: {e}")
            continue
        if began is None:
            continue
        began_day = dt.date.fromisoformat(began)
        since = max(window_start(rows, field, today) or began_day, began_day)  # never before it began
        merge(rows, field, _fill(counts, since, today))

    # commits
    since = window_start(rows, "commits", today) or today - dt.timedelta(days=COMMIT_BACKFILL_DAYS - 1)
    try:
        counts, out["repos"], out["repos_failed"] = commits_by_day(
            roots or commit_roots(), since, email or author_email(), run=git)
    except SourceError as e:
        errors.append(f"commits: {e}")
    else:
        merge(rows, "commits", _fill(counts, since, today))

    save(rows)
    state.log("history_refresh_end", ms=int((time.monotonic() - t0) * 1000), days=len(rows),
              errors=len(errors))
    return {**out, "days": len(rows), "errors": errors}


def _sessions() -> tuple[dict[str, int], str | None]:
    starts = _jsonl(starts_file())
    return sessions_by_day(starts), (local_day(min(s["ts"] for s in starts)) if starts else None)
