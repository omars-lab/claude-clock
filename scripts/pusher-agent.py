#!/usr/bin/env python3
"""Install, check or remove the clock pusher as a macOS launch agent.

Why: the pusher (`lametric push --loop`) must keep running after the terminal closes and come
back after a log-in, so it runs under launchd. The launchd file is written here, from code, with
this Mac's paths, instead of being committed (cron-manager's manage-background-items rule).
Its first program is scripts/claude-clock-pusher, so macOS shows "claude-clock-pusher" in Login
Items, not "uv".

  scripts/pusher-agent.py            dry run: print the launchd file it would write
  scripts/pusher-agent.py --apply    write it to ~/Library/LaunchAgents and start the agent
  scripts/pusher-agent.py --status   loaded or not, pid, last exit code
  scripts/pusher-agent.py --remove   stop the agent and delete its launchd file

The pusher keeps its own ev= log in the state folder (~/.local/state/claude-clock). launchd's
stderr file catches only what the pusher could not log (a crash at start). Prints no secrets:
the pusher reads the clock's key from the repo's .env or the Keychain itself.
"""
from __future__ import annotations

import argparse
import os
import plistlib
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

LABEL = "com.omars-lab.claude-clock.pusher"
REPO = Path(__file__).resolve().parent.parent
LAUNCHER = REPO / "scripts" / "claude-clock-pusher"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
STATE = Path(os.environ.get("CLAUDE_CLOCK_STATE", Path.home() / ".local/state/claude-clock"))
TARGET = f"gui/{os.getuid()}"


def log(ev: str, **kv) -> None:
    t = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(" ".join([t, f"pid={os.getpid()}", f"ev={ev}"] + [f"{k}={v}" for k, v in kv.items()]),
          file=sys.stderr)


def plist_bytes() -> bytes:
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [str(LAUNCHER)],
        "WorkingDirectory": str(REPO),
        # The launcher adds uv and node to PATH itself; this is launchd's bare PATH plus Homebrew.
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 30,
        "ProcessType": "Background",
        "StandardOutPath": "/dev/null",
        "StandardErrorPath": str(STATE / "pusher-launchd.err"),
    })


def launchctl(*args: str, check: bool = False) -> subprocess.CompletedProcess:
    log("launchctl_start", args=" ".join(args[:1]))
    r = subprocess.run(["launchctl", *args], capture_output=True, text=True, timeout=30)
    log("launchctl_done", args=" ".join(args[:1]), rc=r.returncode)
    if check and r.returncode != 0:
        sys.exit(f"launchctl {' '.join(args)} failed ({r.returncode}): {r.stderr.strip()}")
    return r


def loaded() -> bool:
    return launchctl("print", f"{TARGET}/{LABEL}").returncode == 0


def unload() -> None:
    if not loaded():
        return
    launchctl("bootout", f"{TARGET}/{LABEL}")
    for _ in range(40):  # bootout returns before launchd lets go; bootstrap too soon fails with 5
        if not loaded():
            return
        time.sleep(0.25)
    sys.exit(f"{LABEL} is still loaded 10 s after bootout; check `launchctl print {TARGET}/{LABEL}`")


def status() -> int:
    r = launchctl("print", f"{TARGET}/{LABEL}")
    if r.returncode != 0:
        print(f"{LABEL}: not loaded" + (" (launchd file present)" if PLIST.exists() else ""))
        return 1
    keep = [ln.strip() for ln in r.stdout.splitlines()
            if ln.strip().startswith(("state =", "pid =", "last exit code =", "program ="))]
    print(f"{LABEL}: loaded\n  " + "\n  ".join(keep))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--apply", action="store_true", help="write the launchd file and start the agent")
    g.add_argument("--status", action="store_true", help="show whether the agent runs")
    g.add_argument("--remove", action="store_true", help="stop the agent and delete its launchd file")
    a = ap.parse_args()

    if a.status:
        return status()
    if a.remove:
        unload()
        if PLIST.exists():
            PLIST.unlink()
        log("pusher_agent_removed", label=LABEL)
        return 0
    if not os.access(LAUNCHER, os.X_OK):
        sys.exit(f"{LAUNCHER} is missing or not executable; run `chmod +x` on it")
    body = plist_bytes()
    if not a.apply:
        print(f"# dry run: would write {PLIST} and start it with launchctl bootstrap {TARGET}")
        print(body.decode())
        return 0
    STATE.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    unload()
    tmp = PLIST.with_suffix(".plist.tmp")
    tmp.write_bytes(body)
    tmp.replace(PLIST)
    launchctl("bootstrap", TARGET, str(PLIST), check=True)
    log("pusher_agent_installed", label=LABEL)
    return status()


if __name__ == "__main__":
    sys.exit(main())
