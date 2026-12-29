"""Send this Mac's snapshot to the claude-clock Worker (POST /v1/ingest), for the clock to poll.

Sent when the snapshot changes (its time left out), and at least every HEARTBEAT_SECONDS, so the
Worker can tell a quiet Mac from a gone one: a Mac silent for 15 minutes shows as "idle".

Settings:
  CLAUDE_CLOCK_WORKER_URL   the Worker's base URL (default DEFAULT_WORKER_URL)
  CLAUDE_CLOCK_MAC_SECRET   this Mac's bearer secret (Keychain fallback: KEYCHAIN_MAC_SECRET,
                            written by scripts/worker-setup.sh)

The secret is never printed or logged. The call checks the Worker's certificate (it is not a
LAN host), refuses redirects, and logs only the path and status.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time

from . import device, snapshot, state

DEFAULT_WORKER_URL = "https://clock.bytesofpurpose.com"
KEYCHAIN_MAC_SECRET = "claude-clock-worker-mac"
HEARTBEAT_SECONDS = 5 * 60
TIMEOUT = 10.0


def worker_url() -> str:
    url = (os.environ.get("CLAUDE_CLOCK_WORKER_URL") or DEFAULT_WORKER_URL).rstrip("/")
    if not url.startswith("https://"):
        raise device.ConfigError(f"CLAUDE_CLOCK_WORKER_URL must start with https:// (got {url.split(':')[0]}:)")
    return url


def mac_secret() -> str:
    secret = os.environ.get("CLAUDE_CLOCK_MAC_SECRET") or device._keychain(KEYCHAIN_MAC_SECRET)
    if not secret:
        raise device.ConfigError(
            f"no Mac secret for the Worker: the Keychain has no '{KEYCHAIN_MAC_SECRET}' entry and "
            "CLAUDE_CLOCK_MAC_SECRET is not set. Run scripts/worker-setup.sh, which makes one.")
    return secret


def send_snapshot(snap: dict, *, secret: str | None = None, url: str | None = None, opener=None) -> dict:
    """POST one snapshot to /v1/ingest. Raises device.DeviceError on an HTTP error."""
    secret = secret or mac_secret()
    return device._request("POST", (url or worker_url()) + "/v1/ingest",
                           headers={"Authorization": f"Bearer {secret}", "Accept": "application/json"},
                           body=snap, timeout=TIMEOUT, opener=opener, secrets=[secret])


def device_id() -> str:
    """A random, stable name for this Mac at the Worker, made once. The Worker never sees the
    hostname, which often holds a person's first name (design constraint C4)."""
    path = state.state_dir() / "cloud" / "device_id.json"
    try:
        return json.loads(path.read_text())["id"]
    except (OSError, ValueError, KeyError):
        pass
    new = "mac-" + secrets.token_hex(4)
    state._write_atomic(path, {"id": new})
    return new


def _content_hash(snap: dict) -> str:
    rest = {k: v for k, v in snap.items() if k != "ts"}
    return hashlib.sha256(json.dumps(rest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _last_file():
    return state.state_dir() / "cloud" / "last_sent.json"


def cycle(now: float | None = None, *, build=None, post=None, refresh=None) -> str:
    """One sender cycle: "sent", "unchanged" or "failed". Never raises for a send error."""
    from . import pusher  # the same ccusage refresh as the LAN pusher

    now = now if now is not None else time.time()
    pusher._refresh_if_stale(refresh or pusher.refresh_usage, now)
    snap = {**(build or snapshot.build)(now), "host": device_id()}
    h = _content_hash(snap)
    try:
        last = json.loads(_last_file().read_text())
    except (OSError, ValueError):
        last = {}
    if last.get("hash") == h and now - last.get("ts", 0) < HEARTBEAT_SECONDS:
        state.log("cloud_skip", reason="unchanged")
        return "unchanged"
    try:
        (post or send_snapshot)(snap)
    except (device.DeviceError, device.ConfigError) as e:
        state.log("cloud_send_failed", status=getattr(e, "status", None) or "none", err=type(e).__name__)
        return "failed"
    state._write_atomic(_last_file(), {"hash": h, "ts": now})
    state.log("cloud_sent", heartbeat="yes" if last.get("hash") == h else "no")
    return "sent"
