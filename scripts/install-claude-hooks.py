#!/usr/bin/env python3
"""Wire Claude Code into claude-clock: the async hooks and the status line pipe.

Why: the design (cdk docs/design/lametric/design.md, sections 6.3 and 5.3 step 1) has Claude Code
feed claude-clock two ways. Async hooks in ~/.claude/settings.json call `lametric event <name>`.
The status line script hands its JSON to `lametric statusline-record`, in the background, so the
status line is never slowed.

What it changes, and only with --apply (the default is a dry run that prints a diff):
  - the settings file: adds one hook group per event (UserPromptSubmit, Notification, Stop,
    SessionStart, SessionEnd) at the end of each event's list. The user's own hooks are never
    removed or reordered. Running it again adds nothing.
  - the status line script: adds one line, marked `# claude-clock`, straight after the script's
    own `input=$(cat)`. If the script has no such line (or more than one), it prints the line to
    add and why, and exits 3 without touching either file.
--uninstall removes only what this tool added. --apply writes a timestamped backup next to each
file first, writes atomically (following a symlink to the real file), and checks the result.

Logs `ev=` lines to stderr. Never prints environment values.
Exit codes: 0 done (or nothing to do), 2 bad input, 3 the status line needs a hand edit.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MARK = "# claude-clock"
NOTIFICATION_MATCHER = "permission_prompt|idle_prompt|agent_needs_input"
# (settings event key, `lametric event` name, matcher or None). Design 5.2 and 6.3.
HOOKS = (
    ("UserPromptSubmit", "prompt", None),
    ("Notification", "notification", NOTIFICATION_MATCHER),
    ("Stop", "stop", None),
    ("SessionStart", "start", None),
    ("SessionEnd", "end", None),
    # counts artifacts a session creates (lametric/activity.py); never reads their content
    ("PostToolUse", "artifact", "mcp__claude-artifacts__publish_version|mcp__claude-artifacts__publish_files|mcp__claude-artifacts__create_from_type"),
)
HOOK_TIMEOUT = 5  # seconds; async hooks return at once, this only caps a stuck run
# One of ours, in either form: `lametric event <name>` (the CLI on PATH, the default) or
# `uv run --project <path> -q lametric event <name>` (any project path). Both match, so switching
# form or moving the clone updates our entries in place rather than adding them twice.
OUR_HOOK_RE = re.compile(r"^(uv run --project \S.* -q )?lametric event (start|prompt|notification|stop|end|artifact)$")
INPUT_LINE_RE = re.compile(r"^input=\$\(cat\)\s*(#.*)?$")  # top level only: no indent


class NeedsHandEdit(Exception):
    """The status line script has a shape this tool will not guess about."""

    def __init__(self, reason: str, line: str):
        super().__init__(reason)
        self.reason, self.line = reason, line


def log(ev: str, **kv) -> None:
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    parts = [f"{ts} pid={os.getpid()} ev={ev}"] + [f"{k}={v}" for k, v in kv.items()]
    print(" ".join(parts), file=sys.stderr)


# ---------- settings.json ----------

def _cli(repo: Path | None) -> str:
    """How a hook calls the CLI: bare `lametric` when installed on PATH (repo None), so the
    settings file carries no path; else `uv run --project <repo> -q lametric`."""
    return "lametric" if repo is None else f"uv run --project {shlex.quote(str(repo))} -q lametric"


def hook_command(repo: Path | None, name: str) -> str:
    return f"{_cli(repo)} event {name}"


def is_ours(hook: dict) -> bool:
    return isinstance(hook, dict) and bool(OUR_HOOK_RE.match(str(hook.get("command", ""))))


def our_group(repo: Path, name: str, matcher: str | None) -> dict:
    group: dict = {"matcher": matcher} if matcher else {}
    group["hooks"] = [{"type": "command", "command": hook_command(repo, name),
                       "async": True, "timeout": HOOK_TIMEOUT}]
    return group


def uninstall_settings(data: dict) -> dict:
    """Remove our hook entries; drop groups, event lists and `hooks` that only we left empty."""
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return data
    removed_any = False
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        kept, changed = [], False
        for g in groups:
            inner = g.get("hooks") if isinstance(g, dict) else None
            if isinstance(inner, list) and any(is_ours(h) for h in inner):
                changed = True  # a group we trimmed counts too, not only one we dropped
                rest = [h for h in inner if not is_ours(h)]
                if not rest:
                    continue  # the whole group was ours
                g = {**g, "hooks": rest}
            kept.append(g)
        if changed:
            removed_any = True
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
    if not hooks and removed_any:  # only a "hooks" we emptied goes; a user's own {} stays
        del data["hooks"]
    return data


def install_settings(data: dict, repo: Path) -> dict:
    """Add our groups. One already right is left alone; one that differs is replaced in place."""
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("settings `hooks` is not an object")
    for event, name, matcher in HOOKS:
        want = our_group(repo, name, matcher)
        groups = hooks.setdefault(event, [])
        if not isinstance(groups, list):
            raise ValueError(f"settings hooks.{event} is not a list")
        mine = [i for i, g in enumerate(groups)
                if isinstance(g, dict) and any(is_ours(h) for h in g.get("hooks") or [])]
        if len(mine) == 1 and groups[mine[0]] == want:
            continue
        if len(mine) == 1 and len(groups[mine[0]].get("hooks") or []) == 1:
            groups[mine[0]] = want  # same place, new path or fields
            continue
        # none yet, or a shape we did not write: take ours out, then add one group at the end
        for i in reversed(mine):
            rest = [h for h in groups[i]["hooks"] if not is_ours(h)]
            if rest:
                groups[i] = {**groups[i], "hooks": rest}
            else:
                del groups[i]
        groups.append(want)
    return data


def dump_settings(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# ---------- status line script ----------

def statusline_line(repo: Path) -> str:
    # The whole pipeline goes in the background. `printf | (uv ... &)` would not work: a command
    # put in the background inside a subshell gets /dev/null as its stdin, so uv would read nothing.
    return (f"(printf '%s' \"$input\" | {_cli(repo)} statusline-record >/dev/null 2>&1 &)  {MARK}")


def is_our_line(line: str) -> bool:
    return line.rstrip().endswith(MARK) and "lametric statusline-record" in line


def uninstall_statusline(text: str) -> str:
    return "".join(ln for ln in text.splitlines(keepends=True) if not is_our_line(ln))


def install_statusline(text: str, repo: Path) -> str:
    want = statusline_line(repo)
    lines = text.splitlines(keepends=True)
    ours = [i for i, ln in enumerate(lines) if is_our_line(ln)]
    if len(ours) == 1 and lines[ours[0]].rstrip("\n") == want:
        return text
    base = [ln for ln in lines if not is_our_line(ln)]
    hits = [i for i, ln in enumerate(base) if INPUT_LINE_RE.match(ln.rstrip("\n"))]
    if len(hits) != 1:
        why = ("it has no top-level `input=$(cat)` line" if not hits else
               f"it has {len(hits)} top-level `input=$(cat)` lines")
        raise NeedsHandEdit(
            f"{why}. Add `input=$(cat)` near the top, make the rest of the script read "
            f"\"$input\" instead of stdin, then add the line below straight after it (or rerun).",
            want)
    i = hits[0]
    if not base[i].endswith("\n"):
        base[i] += "\n"
    base.insert(i + 1, want + "\n")
    return "".join(base)


def syntax_ok(path: Path) -> bool:
    first = (path.read_text().splitlines() or [""])[0]
    words = first[2:].split() if first.startswith("#!") else []
    if words and Path(words[0]).name == "env":
        words = words[1:]
    shell = Path(words[0]).name if words else "bash"
    shell = shell if shell in ("sh", "bash", "zsh") else "bash"
    return subprocess.run([shell, "-n", str(path)], capture_output=True).returncode == 0


# ---------- files ----------

def default_statusline(settings: dict) -> Path | None:
    cmd = (settings.get("statusLine") or {}).get("command")
    if not cmd:
        return None
    words = shlex.split(cmd)
    if len(words) > 1 and Path(words[0]).name in ("sh", "bash", "zsh"):
        words = words[1:]  # `bash ~/x.sh`: the script is the next word
    return Path(os.path.expanduser(words[0]))


def utc_stamp() -> str:
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


class CheckFailed(RuntimeError):
    pass


def stage(path: Path, new: str, check) -> Path:
    """Write `new` to a temp file next to the real file (same mode) and run its check.
    Nothing real is touched; the caller replaces or discards the temp file."""
    real = path.resolve()
    fd, tmp = tempfile.mkstemp(dir=real.parent, prefix=f".{real.name}.", suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        f.write(new)
    os.chmod(tmp, real.stat().st_mode & 0o7777)
    if not check(Path(tmp)):
        Path(tmp).unlink(missing_ok=True)
        raise CheckFailed(f"the new {path.name} failed its check")
    return Path(tmp)


def commit(path: Path, tmp: Path, check) -> None:
    """Back up next to `path`, then move the checked temp file over the real file
    (a symlink is followed, not replaced)."""
    real = path.resolve()
    backup = path.with_name(f"{path.name}.bak-{utc_stamp()}")
    shutil.copy2(real, backup)
    log("backup_written", file=path, backup=backup)
    os.replace(tmp, real)
    if not check(real):
        raise RuntimeError(f"{real} failed its check after writing; restore it from {backup}")
    log("file_written", file=path, real=real if real != path else "same")


def json_ok(path: Path) -> bool:
    try:
        json.loads(path.read_text())
        return True
    except (OSError, json.JSONDecodeError):
        return False


def show_diff(path: Path, old: str, new: str) -> None:
    sys.stdout.writelines(difflib.unified_diff(
        old.splitlines(keepends=True), new.splitlines(keepends=True),
        fromfile=f"{path} (now)", tofile=f"{path} (after)"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Add (or with --uninstall remove) claude-clock's Claude "
                                "Code hooks and status line pipe. Dry run unless --apply.")
    p.add_argument("--settings", default="~/.claude/settings.json")
    p.add_argument("--statusline", help="default: the script in the settings' statusLine.command")
    p.add_argument("--repo", default=str(Path(__file__).resolve().parent.parent),
                   help="the claude-clock checkout the hooks run (default: this one)")
    p.add_argument("--via", choices=("cli", "path"), default="cli",
                   help="cli (default): hooks call `lametric` on PATH, so the settings hold no path "
                        "(install it with `uv tool install --editable <repo>`); path: `uv run --project <repo>`")
    p.add_argument("--apply", action="store_true", help="write the changes (default: print a diff)")
    p.add_argument("--uninstall", action="store_true", help="remove only what this tool added")
    a = p.parse_args(argv)

    settings_path = Path(os.path.expanduser(a.settings))
    repo = Path(os.path.expanduser(a.repo)).resolve()
    mode = "uninstall" if a.uninstall else "install"
    log("begin", mode=mode, apply=a.apply, settings=settings_path, repo=repo)
    if not settings_path.is_file():
        log("settings_missing", file=settings_path)
        print(f"no settings file at {settings_path}; pass --settings PATH", file=sys.stderr)
        return 2
    if not a.uninstall and not (repo / "pyproject.toml").is_file():
        log("repo_not_found", repo=repo)
        print(f"{repo} has no pyproject.toml; pass --repo with the claude-clock checkout", file=sys.stderr)
        return 2
    if not a.uninstall and a.via == "cli" and not shutil.which("lametric"):
        log("cli_not_on_path")
        print(f"`lametric` is not on PATH. Install it: uv tool install --editable {repo}\n"
              f"(or pass --via path)", file=sys.stderr)
        return 2
    target = None if a.via == "cli" else repo
    old_settings = settings_path.read_text()
    try:
        data = json.loads(old_settings)
    except json.JSONDecodeError as e:
        log("settings_bad_json", file=settings_path, line=e.lineno)
        print(f"{settings_path} is not valid JSON (line {e.lineno}); fix it first", file=sys.stderr)
        return 2

    sl_path = Path(os.path.expanduser(a.statusline)) if a.statusline else default_statusline(data)
    if a.uninstall and (sl_path is None or not sl_path.is_file()):
        sl_path = None  # nothing to take out of a status line that is gone; still remove the hooks
    elif sl_path is None:
        log("statusline_not_set", file=settings_path)
        print("the settings have no statusLine.command; pass --statusline PATH", file=sys.stderr)
        return 2
    if sl_path is not None and not sl_path.is_file():
        log("statusline_missing", file=sl_path)
        print(f"no status line script at {sl_path}; pass --statusline PATH", file=sys.stderr)
        return 2

    # Plan both files before writing either, so a refusal never leaves half an install.
    try:
        new_settings = dump_settings(uninstall_settings(data) if a.uninstall else install_settings(data, target))
    except ValueError as e:
        log("settings_unexpected_shape", err=str(e))
        print(f"{settings_path}: {e}; fix it by hand first", file=sys.stderr)
        return 2
    old_sl = sl_path.read_text() if sl_path else ""
    try:
        new_sl = "" if sl_path is None else (
            uninstall_statusline(old_sl) if a.uninstall else install_statusline(old_sl, target))
    except NeedsHandEdit as e:
        log("statusline_needs_hand_edit", file=sl_path)
        print(f"Cannot edit {sl_path} safely: {e.reason}\n\nThe line to add:\n{e.line}", file=sys.stderr)
        return 3

    changes = [(settings_path, old_settings, new_settings, json_ok)]
    if sl_path is not None:
        changes.append((sl_path, old_sl, new_sl, syntax_ok))
    changes = [c for c in changes if c[1] != c[2]]
    if not changes:
        log("nothing_to_do", mode=mode)
        return 0
    # Write and check every new file first (dry run too); replace the real files only if all pass.
    staged = []
    try:
        for path, old, new, check in changes:
            staged.append((path, stage(path, new, check), check))
    except CheckFailed as e:
        for _, tmp, _ in staged:
            tmp.unlink(missing_ok=True)
        log("check_failed", err=str(e))
        print(f"{e}; nothing was written. Fix the file by hand, then rerun.", file=sys.stderr)
        return 2
    for (path, old, new, _), (_, tmp, check) in zip(changes, staged):
        if a.apply:
            commit(path, tmp, check)
        else:
            tmp.unlink(missing_ok=True)
            show_diff(path, old, new)
    log("end", mode=mode, apply=a.apply, files_changed=len(changes))
    if not a.apply:
        print("\nDry run: nothing was written. Rerun with --apply to make these changes.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
