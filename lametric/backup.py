"""A second copy of each secret, kept by a backup command the person chooses.

The Keychain holds the copy the clock uses. A backup is optional: a password manager, a vault,
anything with a command line. The repo names none. Point CLAUDE_CLOCK_BACKUP at an executable,
or put one at ~/.config/claude-clock/backup. It is called as:

    <backup> save <item>   the value on stdin; exit 0 when saved
    <backup> read <item>   the value on stdout; exit 0 when found, non-zero when not

Values only ever travel on stdin and stdout, never as arguments, and are never logged.
With no backup command, saves are skipped (ev=backup_off) and reads find nothing.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from . import state


class BackupError(RuntimeError):
    pass


def command() -> str | None:
    """The backup command, or None when the person has not set one."""
    env = os.environ.get("CLAUDE_CLOCK_BACKUP", "").strip()
    path = Path(env).expanduser() if env else Path.home() / ".config" / "claude-clock" / "backup"
    if path.is_file() and os.access(path, os.X_OK):
        return str(path)
    if env:
        raise BackupError(f"CLAUDE_CLOCK_BACKUP points at {path}, which is not an executable file; "
                          "fix the path or unset it")
    return None


def save(item: str, value: str) -> bool:
    """Keep a copy of value under item. True when saved, False when no backup is set."""
    cmd = command()
    if not cmd:
        state.log("backup_off", item=item, msg="no backup command; the Keychain copy is the only one")
        return False
    state.log("backup_save_start", item=item)
    r = subprocess.run([cmd, "save", item], input=value + "\n", capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        state.log("backup_save_failed", item=item, rc=r.returncode)
        raise BackupError(f"the backup command could not save {item} (exit {r.returncode}); the "
                          "Keychain copy is saved, so the clock works meanwhile")
    state.log("backup_saved", item=item)
    return True


def read(item: str) -> str | None:
    """The backed-up value of item, or None when there is no backup command or no such item."""
    cmd = command()
    if not cmd:
        return None
    r = subprocess.run([cmd, "read", item], capture_output=True, text=True, timeout=30)
    value = r.stdout.strip()
    return value if r.returncode == 0 and value else None
