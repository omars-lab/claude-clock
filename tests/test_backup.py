"""The optional backup command: off by default, values only on stdin and stdout."""
import os
import stat

import pytest

from lametric import backup


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CLOCK_BACKUP", raising=False)
    monkeypatch.setenv("CLAUDE_CLOCK_STATE", str(tmp_path / "state"))
    return tmp_path


def fake_backup(path, store):
    """A backup command that keeps each item as a file in store."""
    path.write_text(f"""#!/bin/sh
set -eu
case "$1" in
  save) cat > "{store}/$(echo "$2" | tr / _)" ;;
  read) f="{store}/$(echo "$2" | tr / _)"; [ -f "$f" ] && cat "$f" || exit 1 ;;
esac
""")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_no_backup_command_skips_saves_and_finds_nothing(home):
    assert backup.command() is None
    assert backup.save("claude-clock/x", "value") is False
    assert backup.read("claude-clock/x") is None


def test_a_backup_at_the_default_path_saves_and_reads(home):
    store = home / "store"
    store.mkdir()
    (home / ".config" / "claude-clock").mkdir(parents=True)
    fake_backup(home / ".config" / "claude-clock" / "backup", store)
    assert backup.save("claude-clock/x", "s3cret") is True
    assert backup.read("claude-clock/x") == "s3cret"
    assert backup.read("claude-clock/missing") is None


def test_the_env_names_the_command_and_a_bad_path_fails_loud(home, monkeypatch):
    store = home / "store"
    store.mkdir()
    cmd = fake_backup(home / "my-backup", store)
    monkeypatch.setenv("CLAUDE_CLOCK_BACKUP", str(cmd))
    assert backup.save("claude-clock/y", "v") is True
    monkeypatch.setenv("CLAUDE_CLOCK_BACKUP", str(home / "nope"))
    with pytest.raises(backup.BackupError, match="not an executable"):
        backup.save("claude-clock/y", "v")


def test_a_failing_backup_says_the_keychain_copy_is_safe(home, monkeypatch):
    cmd = home / "broken"
    cmd.write_text("#!/bin/sh\nexit 3\n")
    cmd.chmod(0o755)
    monkeypatch.setenv("CLAUDE_CLOCK_BACKUP", str(cmd))
    with pytest.raises(backup.BackupError, match="exit 3.*Keychain"):
        backup.save("claude-clock/z", "v")


def test_the_value_never_reaches_the_arguments(home, monkeypatch):
    seen = home / "args"
    cmd = home / "spy"
    cmd.write_text(f'#!/bin/sh\necho "$@" >> "{seen}"\ncat > /dev/null\n')
    cmd.chmod(0o755)
    monkeypatch.setenv("CLAUDE_CLOCK_BACKUP", str(cmd))
    backup.save("claude-clock/k", "do-not-leak")
    assert "do-not-leak" not in seen.read_text()
    assert os.path.exists(seen)
