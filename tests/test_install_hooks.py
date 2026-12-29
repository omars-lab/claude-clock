"""Tests for scripts/install-claude-hooks.py. Every run works on temp copies, with HOME pointed at
a temp folder and --settings and --statusline always given, so nothing under ~/.claude is read or
written."""
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "install-claude-hooks.py"

# Same shape as a real status line script (shebang, colour setup, a case block, one top-level
# `input=$(cat)`, then everything reads "$input"), none of its content. Uses only sh tools.
STATUSLINE = r"""#!/bin/bash
# A status line script for tests.

COLOR="blue"
C_RESET='\033[0m'
case "$COLOR" in
    blue) C_ACCENT='\033[38;5;74m' ;;
    *)    C_ACCENT='' ;;
esac

input=$(cat)

# Pull one field out of the JSON without jq
model=$(printf '%s' "$input" | sed -n 's/.*"display_name": *"\([^"]*\)".*/\1/p')
if [[ -n "$model" ]]; then
    printf '%b\n' "${C_ACCENT}${model}${C_RESET}"
else
    echo "?"
fi
"""

USER_HOOKS = {
    "Notification": [{"matcher": "permission_prompt",
                      "hooks": [{"type": "command", "command": "~/bin/log-perm.sh", "timeout": 5}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "~/bin/on-stop.sh"}]}],
    "PostToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "~/bin/post.sh"}]}],
}


@pytest.fixture
def env(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    sl = tmp_path / "statusline.sh"
    sl.write_text(STATUSLINE)
    sl.chmod(0o755)
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({
        "statusLine": {"type": "command", "command": str(sl)},
        "hooks": USER_HOOKS,
        "theme": "dark",
    }, indent=2) + "\n")
    return {"tmp": tmp_path, "home": home, "settings": settings, "sl": sl}


def run(env, *extra, statusline=True):
    args = [sys.executable, str(SCRIPT), "--settings", str(env["settings"]), "--repo", str(REPO),
            *([] if "--via" in extra else ["--via", "path"])]
    if statusline:
        args += ["--statusline", str(env["sl"])]
    e = {"PATH": os.environ["PATH"], "HOME": str(env["home"])}
    return subprocess.run(args + list(extra), capture_output=True, text=True, env=e, timeout=30)


def hooks_of(env):
    return json.loads(env["settings"].read_text())["hooks"]


def ours(hooks):
    return [h["command"] for groups in hooks.values() for g in groups for h in g["hooks"]
            if "lametric event" in h["command"]]


def test_dry_run_changes_nothing_and_prints_a_diff(env):
    before = (env["settings"].read_text(), env["sl"].read_text())
    r = run(env)
    assert r.returncode == 0, r.stderr
    assert (env["settings"].read_text(), env["sl"].read_text()) == before
    assert "+++" in r.stdout and "lametric event prompt" in r.stdout
    assert "lametric statusline-record" in r.stdout and "# claude-clock" in r.stdout
    assert not list(env["tmp"].glob("*.bak-*"))


def test_apply_keeps_user_hooks_and_adds_ours(env):
    r = run(env, "--apply")
    assert r.returncode == 0, r.stderr
    hooks = hooks_of(env)
    for event, groups in USER_HOOKS.items():  # the user's groups are untouched, still first
        assert hooks[event][: len(groups)] == groups
    assert hooks["PostToolUse"][0] == USER_HOOKS["PostToolUse"][0]  # ours goes after it
    names = {c.rsplit(" ", 1)[1] for c in ours(hooks)}
    assert names == {"start", "prompt", "notification", "stop", "end", "artifact"}
    note = hooks["Notification"][-1]
    assert note["matcher"] == "permission_prompt|idle_prompt|agent_needs_input"
    h = note["hooks"][0]
    assert h["type"] == "command" and h["async"] is True and h["timeout"] == 5
    assert h["command"].startswith("uv run --project ") and str(REPO) in h["command"]
    assert "matcher" not in hooks["UserPromptSubmit"][0]
    assert json.loads(env["settings"].read_text())["theme"] == "dark"
    assert len(list(env["tmp"].glob("settings.json.bak-*"))) == 1


def test_apply_twice_changes_nothing(env):
    assert run(env, "--apply").returncode == 0
    after = (env["settings"].read_text(), env["sl"].read_text())
    time.sleep(1.1)  # a second backup would get a new name
    r = run(env, "--apply")
    assert r.returncode == 0, r.stderr
    assert "ev=nothing_to_do" in r.stderr
    assert (env["settings"].read_text(), env["sl"].read_text()) == after
    assert len(list(env["tmp"].glob("*.bak-*"))) == 2  # one per file, from the first run only


def test_uninstall_restores_the_original_exactly(env):
    original = (env["settings"].read_text(), env["sl"].read_text())
    assert run(env, "--apply").returncode == 0
    r = run(env, "--apply", "--uninstall")
    assert r.returncode == 0, r.stderr
    assert (env["settings"].read_text(), env["sl"].read_text()) == original


def test_uninstall_drops_hooks_key_it_created(env):
    env["settings"].write_text(json.dumps({"statusLine": {"command": str(env["sl"])}}, indent=2) + "\n")
    original = env["settings"].read_text()
    assert run(env, "--apply").returncode == 0
    assert len(ours(hooks_of(env))) == 6
    assert run(env, "--apply", "--uninstall").returncode == 0
    assert env["settings"].read_text() == original


def test_moved_repo_updates_in_place(env, tmp_path):
    assert run(env, "--apply").returncode == 0
    other = tmp_path / "clone with space"
    other.mkdir()
    (other / "pyproject.toml").write_text("")
    args = [sys.executable, str(SCRIPT), "--settings", str(env["settings"]),
            "--statusline", str(env["sl"]), "--repo", str(other), "--via", "path", "--apply"]
    r = subprocess.run(args, capture_output=True, text=True,
                       env={"PATH": os.environ["PATH"], "HOME": str(env["home"])})
    assert r.returncode == 0, r.stderr
    cmds = ours(hooks_of(env))
    assert len(cmds) == 6 and all("'" + str(other) + "'" in c for c in cmds)
    assert env["sl"].read_text().count("# claude-clock") == 1


def test_statusline_gets_one_marked_line_that_parses(env):
    assert run(env, "--apply").returncode == 0
    lines = env["sl"].read_text().splitlines()
    marked = [i for i, ln in enumerate(lines) if ln.endswith("# claude-clock")]
    assert len(marked) == 1
    assert lines[marked[0] - 1] == "input=$(cat)"
    assert subprocess.run(["sh", "-n", str(env["sl"])]).returncode == 0
    assert stat.S_IMODE(env["sl"].stat().st_mode) == 0o755  # still executable


def test_statusline_pipes_its_json_and_output_is_unchanged(env):
    """Runs the edited script with a stub `uv` that saves what it reads on stdin."""
    payload = '{"model": {"display_name": "Opus"}, "session_id": "s1"}'
    original_out = subprocess.run(["bash", str(env["sl"])], input=payload,
                                  capture_output=True, text=True).stdout
    assert run(env, "--apply").returncode == 0
    bindir = env["tmp"] / "bin"
    bindir.mkdir()
    got = env["tmp"] / "uv-stdin.txt"
    stub = bindir / "uv"
    stub.write_text(f"#!/bin/sh\necho \"$@\" > '{got}.args'\ncat > '{got}.part'\nmv '{got}.part' '{got}'\n")
    stub.chmod(0o755)
    r = subprocess.run(["bash", str(env["sl"])], input=payload, capture_output=True, text=True,
                       env={"PATH": f"{bindir}:{os.environ['PATH']}", "HOME": str(env["home"])})
    assert r.returncode == 0 and r.stdout == original_out
    for _ in range(50):
        if got.exists():
            break
        time.sleep(0.1)
    assert got.read_text() == payload
    assert "-q lametric statusline-record" in Path(f"{got}.args").read_text()


def test_statusline_without_input_line_exits_3_and_writes_nothing(env):
    env["sl"].write_text("#!/bin/bash\nmodel=$(jq -r .model.id)\necho \"$model\"\n")
    before = (env["settings"].read_text(), env["sl"].read_text())
    r = run(env, "--apply")
    assert r.returncode == 3
    assert "lametric statusline-record" in r.stderr and "# claude-clock" in r.stderr
    assert "no top-level `input=$(cat)`" in r.stderr
    assert (env["settings"].read_text(), env["sl"].read_text()) == before


def test_statusline_defaults_from_settings(env):
    r = run(env, statusline=False)
    assert r.returncode == 0, r.stderr
    assert f"{env['sl']} (after)" in r.stdout


def test_symlinked_settings_stay_a_link(env):
    real = env["tmp"] / "real-settings.json"
    env["settings"].rename(real)
    env["settings"].symlink_to(real)
    assert run(env, "--apply").returncode == 0
    assert env["settings"].is_symlink()
    assert len(ours(json.loads(real.read_text())["hooks"])) == 6


def test_uninstall_removes_our_hook_from_a_shared_group(env):
    assert run(env, "--apply").returncode == 0
    data = json.loads(env["settings"].read_text())
    stop = data["hooks"]["Stop"]
    mine = [h for g in stop for h in g["hooks"] if "lametric event" in h["command"]]
    stop[0]["hooks"].extend(mine)  # put our hook into the user's own group
    data["hooks"]["Stop"] = [stop[0]]
    env["settings"].write_text(json.dumps(data, indent=2) + "\n")
    r = run(env, "--uninstall", "--apply")
    assert r.returncode == 0, r.stderr
    assert ours(hooks_of(env)) == []
    assert hooks_of(env)["Stop"] == USER_HOOKS["Stop"]


def test_a_broken_statusline_writes_neither_file(env):
    env["sl"].write_text(STATUSLINE.replace("fi\n", ""))  # an unclosed if: fails the syntax check
    before = env["settings"].read_text()
    r = run(env, "--apply")
    assert r.returncode == 2, r.stderr
    assert "nothing was written" in r.stderr and "Traceback" not in r.stderr
    assert env["settings"].read_text() == before
    assert not list(env["tmp"].glob("*.bak-*")) and not list(env["tmp"].glob(".*.tmp"))


def test_input_line_without_a_newline_is_not_glued(env):
    env["sl"].write_text("#!/bin/bash\necho hi\ninput=$(cat)")
    assert run(env, "--apply").returncode == 0
    lines = env["sl"].read_text().splitlines()
    assert lines[2] == "input=$(cat)" and lines[3].endswith("# claude-clock")


def test_uninstall_works_with_the_statusline_gone(env):
    assert run(env, "--apply").returncode == 0
    data = json.loads(env["settings"].read_text())
    del data["statusLine"]
    env["settings"].write_text(json.dumps(data, indent=2) + "\n")
    r = run(env, "--uninstall", "--apply", statusline=False)
    assert r.returncode == 0, r.stderr
    assert ours(hooks_of(env)) == []


def test_via_cli_puts_no_path_in_the_settings(env):
    bin_dir = env["tmp"] / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "lametric"
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(0o755)
    args = [sys.executable, str(SCRIPT), "--settings", str(env["settings"]), "--repo", str(REPO),
            "--statusline", str(env["sl"]), "--via", "cli", "--apply"]
    e = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(env["home"])}
    r = subprocess.run(args, capture_output=True, text=True, env=e, timeout=30)
    assert r.returncode == 0, r.stderr
    assert sorted(ours(hooks_of(env))) == sorted(f"lametric event {n}" for n in ("start", "prompt", "notification", "stop", "end", "artifact"))
    assert str(REPO) not in env["settings"].read_text()
    # switching form updates in place: back to --via path gives 5 entries, not 10
    assert run(env, "--apply").returncode == 0
    assert len(ours(hooks_of(env))) == 6


def test_via_cli_without_the_cli_on_path_names_the_fix(env):
    e = {"PATH": "/usr/bin:/bin", "HOME": str(env["home"])}
    args = [sys.executable, str(SCRIPT), "--settings", str(env["settings"]), "--repo", str(REPO),
            "--statusline", str(env["sl"]), "--via", "cli"]
    r = subprocess.run(args, capture_output=True, text=True, env=e, timeout=30)
    assert r.returncode == 2 and "uv tool install --editable" in r.stderr


def test_uninstall_keeps_a_users_own_empty_hooks(env):
    data = json.loads(env["settings"].read_text())
    data["hooks"] = {}
    env["settings"].write_text(json.dumps(data, indent=2) + "\n")
    r = run(env, "--uninstall", "--apply")
    assert r.returncode == 0, r.stderr
    assert json.loads(env["settings"].read_text())["hooks"] == {}
