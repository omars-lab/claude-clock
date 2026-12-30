"""LAN client for the LaMetric TIME device API (design sections 6.1 and 5.4).

Talks to the clock on the local network only: notifications, the app list, stepping to the next
app, and pushing frames to the My Data (DIY) app (or a legacy indicator app's local push URL).
Stdlib only.

Settings come from the environment (the IP and URLs from the repo's dotenvx `.env`):
  LAMETRIC_HOST        the clock's IP or name                      (needed for device calls)
  LAMETRIC_API_KEY     the device API key        (Keychain fallback: claude-clock-lametric-device)
  LAMETRIC_PUSH_URL    local push URL of the indicator app  (fallback: the path `device save-push`
                       saved in the state folder, on the clock's saved or set address)
  LAMETRIC_PUSH_TOKEN  the app's access token    (Keychain fallback: claude-clock-lametric-push)

The launchd pusher runs without the .env, so it relies on the fallbacks.

The device serves HTTPS on port 4343 with a self-signed certificate, so certificates are not
verified for these calls. Keys and tokens are never printed or logged; ev= lines carry the method,
the path and the status only.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import os
import re
import signal
import socket
from concurrent.futures import ThreadPoolExecutor
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from . import backup, state

DEVICE_PORT = 4343
DEVICE_USER = "dev"
KEYCHAIN_DEVICE = "claude-clock-lametric-device"
KEYCHAIN_PUSH = "claude-clock-lametric-push"
PRIORITIES = ("info", "warning", "critical")
NOTIFY_TIMEOUT = 2.0  # hooks call notify; it must never hold up a session
DEFAULT_TIMEOUT = 10.0
BONJOUR_TYPE = "_lametric-api._tcp"
_EXCERPT = 200


class ConfigError(RuntimeError):
    """A required setting is missing. The message names the variable and how to set it."""


class DeviceError(RuntimeError):
    """The clock answered with an HTTP error, or could not be reached. Never holds a secret."""

    def __init__(self, status: int | None, message: str):
        self.status = status
        super().__init__(message)


def _keychain(service: str) -> str | None:
    """Read a generic password from the macOS Keychain; None when absent or unreadable."""
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                           capture_output=True, text=True, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        state.log("keychain_lookup", service=service, found="no", err=type(e).__name__)
        return None
    value = r.stdout.strip() if r.returncode == 0 else ""
    state.log("keychain_lookup", service=service, found="yes" if value else "no", rc=r.returncode)
    return value or None


@dataclass
class Config:
    host: str | None = None
    api_key: str | None = field(default=None, repr=False)
    push_url: str | None = None
    push_token: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Config":
        env = os.environ if env is None else env
        push_url = env.get("LAMETRIC_PUSH_URL") or None
        api_key = env.get("LAMETRIC_API_KEY") or _keychain(KEYCHAIN_DEVICE)
        push_token = env.get("LAMETRIC_PUSH_TOKEN") or None
        host = env.get("LAMETRIC_HOST") or saved_host()
        if push_url is None and host:  # launchd runs without the .env: use what save-push kept
            path = saved_push_path()
            push_url = f"https://{host}:{DEVICE_PORT}{path}" if path else None
        if push_token is None and push_url:  # the token is only of use with a push URL
            push_token = _keychain(KEYCHAIN_PUSH)
        return cls(host=host, api_key=api_key,
                   push_url=push_url, push_token=push_token)

    def require_key(self) -> str:
        if not self.api_key:
            raise ConfigError(
                "LAMETRIC_API_KEY is not set and the Keychain has no "
                f"'{KEYCHAIN_DEVICE}' entry. Set LAMETRIC_API_KEY, run `lametric device save-key`, "
                f"or add it with: security add-generic-password -s {KEYCHAIN_DEVICE} -a lametric -w")
        return self.api_key

    def require_host(self) -> str:
        if not self.host:
            raise ConfigError("LAMETRIC_HOST is not set. Put the clock's IP or name in the "
                              "repo's .env, or find it with `lametric device find`.")
        return self.host

    def require_push_url(self) -> str:
        if not self.push_url:
            raise ConfigError("no push URL: LAMETRIC_PUSH_URL is not set and nothing was saved. "
                              "On developer.lametric.com open the indicator app, press the "
                              "helper's copy button, then run `lametric device save-push`.")
        return self.push_url

    def require_push_target(self) -> None:
        """What push_frames needs: a legacy push URL, or else the clock's address and device key
        for the My Data (DIY) app."""
        if not self.push_url:
            self.require_host()
            self.require_key()


def _unverified_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # the clock's certificate is self-signed
    return ctx


def is_lan_host(host: str | None) -> bool:
    """True for a private, link-local or loopback IP, or a .local Bonjour name: the only hosts
    whose certificate is not checked (the clock's is self-signed)."""
    if not host:
        return False
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return host.lower().rstrip(".").endswith(".local")
    return ip.is_private or ip.is_link_local or ip.is_loopback


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect: urllib would copy the Authorization and X-Access-Token headers
    to the new host. A 3xx then surfaces as an HTTPError, and so as a DeviceError."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def default_opener(url: str | None = None, clock_host: str | None = None) -> urllib.request.OpenerDirector:
    """An opener with no proxies and no redirects. The certificate check is skipped only when the
    URL's host is on the LAN (the clock's self-signed certificate); every other host is verified,
    so a key or token never goes to the internet over unchecked TLS."""
    host = urllib.parse.urlsplit(url).hostname if url else None
    trusted = is_lan_host(host) or (host is not None and clock_host is not None
                                    and host.lower() == clock_host.lower().strip("[]"))
    ctx = _unverified_context() if trusted else ssl.create_default_context()
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect(),
                                       urllib.request.HTTPSHandler(context=ctx))


def _scrub(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


def _request(method: str, url: str, *, headers: dict, body: dict | None, timeout: float,
             opener, secrets: list[str], clock_host: str | None = None) -> dict:
    """Send one request, log it before and after, and return the parsed JSON answer ({} if empty)."""
    path = urllib.parse.urlsplit(url).path  # the host stays out of the log
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers = {**headers, "Content-Type": "application/json"}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = opener or default_opener(url, clock_host)
    state.log("device_call", method=method, path=path, status="start")
    t0 = time.monotonic()
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read()
            status = resp.status
    except urllib.error.HTTPError as e:
        excerpt = _scrub(e.read(_EXCERPT * 4).decode("utf-8", "replace"), secrets)[:_EXCERPT]
        state.log("device_call", method=method, path=path, status=e.code,
                  ms=int((time.monotonic() - t0) * 1000))
        raise DeviceError(e.code, f"{method} {path} failed: HTTP {e.code}: {excerpt.strip()}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        reason = getattr(e, "reason", e)
        state.log("device_call", method=method, path=path, status="error",
                  err=type(reason).__name__, ms=int((time.monotonic() - t0) * 1000))
        raise DeviceError(None, f"{method} {path} failed: clock not reachable "
                                f"({_scrub(str(reason), secrets)[:_EXCERPT]})") from None
    state.log("device_call", method=method, path=path, status=status,
              ms=int((time.monotonic() - t0) * 1000))
    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"raw": raw.decode("utf-8", "replace")[:_EXCERPT]}


def _device_call(method: str, path: str, body: dict | None = None, *, cfg: Config | None,
                 base_url: str | None, opener, timeout: float) -> dict:
    cfg = cfg or Config.from_env()
    key = cfg.require_key()
    base = base_url or f"https://{cfg.require_host()}:{DEVICE_PORT}"
    auth = "Basic " + base64.b64encode(f"{DEVICE_USER}:{key}".encode()).decode()
    return _request(method, base.rstrip("/") + path, headers={"Authorization": auth,
                    "Accept": "application/json"}, body=body, timeout=timeout, opener=opener,
                    secrets=[key, auth.split(" ", 1)[1]], clock_host=cfg.host)


def api_info(*, cfg: Config | None = None, base_url: str | None = None, opener=None,
             timeout: float = DEFAULT_TIMEOUT) -> dict:
    """GET /api/v2: the API version and endpoint list. Also proves the key works."""
    return _device_call("GET", "/api/v2", cfg=cfg, base_url=base_url, opener=opener, timeout=timeout)


def notification_body(text: str, icon: str | None = None, sound: str | None = None,
                      priority: str = "info", lifetime_ms: int | None = None) -> dict:
    """The JSON body of a device notification (design 5.4). Raises ValueError on bad input."""
    if priority not in PRIORITIES:
        raise ValueError(f"priority {priority!r} is not one of {', '.join(PRIORITIES)}")
    if not text:
        raise ValueError("notification text is empty")
    frame = {"text": text}
    if icon:
        frame = {"icon": icon, **frame}
    model: dict = {"frames": [frame]}
    if sound:
        model["sound"] = {"category": "notifications", "id": sound}
    body: dict = {"priority": priority, "model": model}
    if lifetime_ms is not None:
        if lifetime_ms <= 0:
            raise ValueError("lifetime_ms must be above 0")
        body["lifetime"] = int(lifetime_ms)
    return body


def notify(text: str, icon: str | None = None, sound: str | None = None, priority: str = "info",
           lifetime_ms: int | None = None, *, cfg: Config | None = None,
           base_url: str | None = None, opener=None, timeout: float = NOTIFY_TIMEOUT) -> dict:
    """POST /api/v2/device/notifications. Short timeout: hooks call this."""
    body = notification_body(text, icon=icon, sound=sound, priority=priority, lifetime_ms=lifetime_ms)
    return _device_call("POST", "/api/v2/device/notifications", body, cfg=cfg, base_url=base_url,
                        opener=opener, timeout=timeout)


def apps(*, cfg: Config | None = None, base_url: str | None = None, opener=None,
         timeout: float = DEFAULT_TIMEOUT) -> dict:
    """GET /api/v2/device/apps: the installed apps, keyed by package."""
    return _device_call("GET", "/api/v2/device/apps", cfg=cfg, base_url=base_url, opener=opener,
                        timeout=timeout)


def next_app(*, cfg: Config | None = None, base_url: str | None = None, opener=None,
             timeout: float = DEFAULT_TIMEOUT) -> dict:
    """PUT /api/v2/device/apps/next: step the clock to the next app."""
    return _device_call("PUT", "/api/v2/device/apps/next", cfg=cfg, base_url=base_url,
                        opener=opener, timeout=timeout)


def display(*, cfg: Config | None = None, base_url: str | None = None, opener=None,
            timeout: float = DEFAULT_TIMEOUT) -> dict:
    """GET /api/v2/device/display: brightness, its mode (auto or manual), limits and screensaver."""
    return _device_call("GET", "/api/v2/device/display", cfg=cfg, base_url=base_url, opener=opener,
                        timeout=timeout)


def set_display(brightness: int | None = None, mode: str | None = None, *, cfg: Config | None = None,
                base_url: str | None = None, opener=None, timeout: float = DEFAULT_TIMEOUT) -> dict:
    """PUT /api/v2/device/display: set the brightness (0 to 100) and/or its mode ("auto" or "manual")."""
    body: dict = {}
    if brightness is not None:
        if not 0 <= brightness <= 100:
            raise ValueError(f"brightness must be 0 to 100, got {brightness}")
        body["brightness"] = int(brightness)
    if mode is not None:
        if mode not in ("auto", "manual"):
            raise ValueError(f'mode must be "auto" or "manual", got {mode!r}')
        body["brightness_mode"] = mode
    if not body:
        raise ValueError("set_display needs a brightness or a mode")
    return _device_call("PUT", "/api/v2/device/display", body, cfg=cfg, base_url=base_url,
                        opener=opener, timeout=timeout)


DIY_PACKAGE = "com.lametric.diy.devwidget"  # LaMetric's own My Data (DIY) app


def _indexed(frames: list[dict]) -> list[dict]:
    """Every frame gets its place: without "index" the DIY app shows only the first frame."""
    return [{**f, "index": i} for i, f in enumerate(frames)]


def activate_diy(*, cfg: Config | None = None, base_url: str | None = None, opener=None,
                 timeout: float = DEFAULT_TIMEOUT) -> dict:
    """PUT /api/v2/device/apps/<DIY>/widgets/<id>/activate: bring the My Data (DIY) app to the
    front now. The clock goes on rotating its apps afterwards, so call it again before each look."""
    widget = diy_widget(cfg=cfg, base_url=base_url, opener=opener, timeout=timeout)
    return _device_call("PUT", f"/api/v2/device/apps/{DIY_PACKAGE}/widgets/{widget}/activate",
                        cfg=cfg, base_url=base_url, opener=opener, timeout=timeout)


def diy_widget(*, cfg: Config | None = None, base_url: str | None = None, opener=None,
               timeout: float = DEFAULT_TIMEOUT) -> str:
    """The widget id of the My Data (DIY) app on the clock, read from GET /api/v2/device/apps each
    time: the clock answers "ok" to an update for a wrong id and draws nothing, so a kept id that
    went stale would fail in silence. Raises ConfigError naming the fix when it is not exactly one."""
    widgets = list((apps(cfg=cfg, base_url=base_url, opener=opener, timeout=timeout)
                    .get(DIY_PACKAGE) or {}).get("widgets", {}))
    if len(widgets) != 1:
        raise ConfigError(
            "My Data (DIY) is not on the clock. In the LaMetric phone app, add 'My Data (DIY)' "
            "from the Market, set it to Local Push, then rerun." if not widgets else
            f"the clock has {len(widgets)} My Data (DIY) widgets, not 1; remove the extra ones "
            "in the LaMetric phone app, then rerun.")
    return widgets[0]


def push_frames(frames: list[dict], *, cfg: Config | None = None, base_url: str | None = None,
                opener=None, timeout: float = DEFAULT_TIMEOUT) -> dict:
    """Send {"frames": frames} to the clock. With a legacy indicator push URL set (LAMETRIC_PUSH_URL
    or save-push), POST there with its X-Access-Token; otherwise POST to the My Data (DIY) app,
    /api/v2/widget/update/com.lametric.diy.devwidget/<widget id>, with the device key (Basic dev:key),
    which never leaves the LAN. The DIY app must be in Local Push mode, or the clock answers "ok"
    and ignores the data: look at the clock after the first push."""
    cfg = cfg or Config.from_env()
    body = {"frames": _indexed(frames)}
    if cfg.push_url:
        headers = {"Accept": "application/json", "Cache-Control": "no-cache"}
        if cfg.push_token:
            headers["X-Access-Token"] = cfg.push_token
        return _request("POST", cfg.push_url, headers=headers, body=body, timeout=timeout,
                        opener=opener, secrets=[cfg.push_token or ""], clock_host=cfg.host)
    widget = diy_widget(cfg=cfg, base_url=base_url, opener=opener, timeout=timeout)
    return _device_call("POST", f"/api/v2/widget/update/{DIY_PACKAGE}/{widget}", body, cfg=cfg,
                        base_url=base_url, opener=opener, timeout=timeout)


# ---- Bonjour discovery (macOS dns-sd) -------------------------------------------------------

_REACHED = re.compile(r"can be reached at (\S+?)\.?:(\d+)")


def parse_browse(output: str) -> list[str]:
    """Instance names from `dns-sd -B` output ("Add" rows only, names may hold spaces)."""
    names = []
    for line in output.splitlines():
        parts = line.split(None, 6)
        if len(parts) == 7 and parts[1] == "Add" and parts[5].startswith(BONJOUR_TYPE):
            if parts[6] not in names:
                names.append(parts[6])
    return names


def parse_lookup(output: str) -> tuple[str, int] | None:
    """(host, port) from `dns-sd -L` output, or None if it never resolved."""
    m = _REACHED.search(output)
    return (m.group(1), int(m.group(2))) if m else None


def _start(args: list[str]) -> subprocess.Popen:
    try:
        return subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except FileNotFoundError:
        state.log("device_find", status="error", err="dns_sd_missing")
        raise RuntimeError("dns-sd not found: `lametric device find` needs macOS Bonjour") from None


def _stop(p: subprocess.Popen, seconds: float) -> str:
    """Let a dns-sd run for `seconds`, then SIGINT it so it flushes, and return its output."""
    try:
        out, _ = p.communicate(timeout=max(0.0, seconds))
        return out or ""
    except subprocess.TimeoutExpired:
        p.send_signal(signal.SIGINT)
    try:
        out, _ = p.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        p.kill()
        out, _ = p.communicate()
    return out or ""


# The clock's self-signed certificate names its maker; LaMetric is made by Smart Atoms Inc.
CERT_MARK = b"Smart Atoms"


KEY_RE = re.compile(r"[0-9a-f]{64}")
BACKUP_KEY_ITEM = "claude-clock/lametric-device-key"


def save_key(key: str, *, check=None, keychain=None, backup_save=None) -> str:
    """Check a device key against the clock, then keep it in the Keychain (read first by
    Config.from_env) and, if the person set one, a backup command. Never prints or logs the key. Returns "saved"; raises
    ConfigError or DeviceError naming the fix."""
    key = key.strip()
    if not KEY_RE.fullmatch(key):
        raise ConfigError("that is not a LaMetric device key (64 hex characters). Copy the API key "
                          "from developer.lametric.com > Devices, then rerun.")
    cfg = Config.from_env()
    cfg = Config(host=cfg.require_host(), api_key=key, push_url=cfg.push_url, push_token=cfg.push_token)
    (check or (lambda c: api_info(cfg=c)))(cfg)  # a wrong key raises DeviceError (HTTP 401)
    (keychain or _keychain_save)(KEYCHAIN_DEVICE, key)
    backed = (backup_save or _backup_save)(BACKUP_KEY_ITEM, key)
    state.log("device_key_saved", keychain="yes", backup="yes" if backed else "off")
    return "saved"


def _keychain_save(service: str, value: str) -> None:
    r = subprocess.run(["security", "add-generic-password", "-U", "-s", service, "-a", "lametric",
                        "-w", value], capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        raise ConfigError(f"could not save to the Keychain (security exit {r.returncode})")


def _backup_save(item: str, value: str) -> bool:
    """A second copy through the person's own backup command (lametric/backup.py), if they set one."""
    try:
        return backup.save(item, value)
    except backup.BackupError as e:
        raise ConfigError(str(e)) from None


PUSH_PATH_RE = re.compile(r"/api/v1/dev/widget/update/com\.lametric\.[0-9a-f]{8,64}(?:/\d{1,4})?")
PUSH_TOKEN_RE = re.compile(r"[A-Za-z0-9+/=_-]{20,200}")
BACKUP_PUSH_ITEM = "claude-clock/lametric-push-token"
TEST_FRAMES = [{"text": "Claude"}]


def parse_push(text: str) -> tuple[str, str]:
    """(widget path, token) from the helper's clipboard JSON {"url": ..., "token": ...}. The URL's
    host is dropped: the page may show a placeholder, and the saved clock address is used instead.
    Raises ConfigError naming the fix; the message never holds the token."""
    try:
        got = json.loads(text)
        url, token = str(got["url"]).strip(), str(got["token"]).strip()
    except (ValueError, TypeError, KeyError):
        raise ConfigError("the clipboard does not hold the helper's push copy "
                          '({"url": ..., "token": ...}). Press the copy button on the indicator '
                          "app's page, then rerun.") from None
    m = PUSH_PATH_RE.search(url)
    if not m:
        raise ConfigError("the copied URL is not a LaMetric local push URL "
                          "(.../api/v1/dev/widget/update/com.lametric.<id>/<version>)")
    if not PUSH_TOKEN_RE.fullmatch(token):
        raise ConfigError("the copied token does not look like a LaMetric access token")
    return m.group(0), token


def save_push(text: str, *, check=None, keychain=None, backup_save=None) -> str:
    """Check the indicator app's push path and token by sending one frame to the clock, then keep
    the token in the Keychain (read by Config.from_env, so launchd needs no .env) and the backup command if set, and
    the path in the state folder. Never prints or logs the token. Returns "saved"."""
    path, token = parse_push(text)
    cfg = Config.from_env()
    host = cfg.require_host()
    cfg = Config(host=host, api_key=cfg.api_key, push_url=f"https://{host}:{DEVICE_PORT}{path}",
                 push_token=token)
    (check or (lambda c: push_frames(TEST_FRAMES, cfg=c)))(cfg)  # a wrong token raises DeviceError
    (keychain or _keychain_save)(KEYCHAIN_PUSH, token)
    backed = (backup_save or _backup_save)(BACKUP_PUSH_ITEM, token)
    state._write_atomic(state.state_dir() / "push.json", {"path": path, "ts": time.time()})
    state.log("push_token_saved", keychain="yes", backup="yes" if backed else "off")
    return "saved"


def saved_push_path() -> str | None:
    """The indicator app's push path saved by `lametric device save-push` (not secret)."""
    try:
        path = json.loads((state.state_dir() / "push.json").read_text()).get("path") or ""
    except (OSError, ValueError):
        return None
    return path if PUSH_PATH_RE.fullmatch(path) else None


def saved_host() -> str | None:
    """The clock's address saved by `lametric device find` (state dir, machine-local, not secret)."""
    try:
        return json.loads((state.state_dir() / "device.json").read_text()).get("host") or None
    except (OSError, ValueError):
        return None


def save_host(host: str) -> None:
    state._write_atomic(state.state_dir() / "device.json", {"host": host, "ts": time.time()})
    state.log("device_host_saved")


def is_lametric(host: str, port: int = DEVICE_PORT, timeout: float = 1.0) -> bool:
    """True when host:port serves a certificate from LaMetric's maker. Sends no key and no request:
    only a TLS handshake, then reads the certificate's raw bytes."""
    try:
        with socket.create_connection((host, port), timeout=timeout) as raw:
            with _unverified_context().wrap_socket(raw, server_hostname=None) as tls:
                der = tls.getpeercert(binary_form=True) or b""
    except (OSError, ssl.SSLError):
        return False
    return CERT_MARK in der


def _own_subnets() -> list[ipaddress.IPv4Network]:
    """This Mac's private /24 networks (from ifconfig), widest scan kept to /24 on purpose."""
    try:
        out = subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    nets = set()
    for ip in re.findall(r"inet (\d+\.\d+\.\d+\.\d+) netmask", out):
        a = ipaddress.ip_address(ip)
        if a.is_private and not a.is_loopback and not a.is_link_local:
            nets.add(ipaddress.ip_network(f"{ip}/24", strict=False))
    return sorted(nets)


def scan(subnets: list | None = None, workers: int = 64) -> list[tuple[str, str, int]]:
    """Find clocks by certificate on this Mac's own /24 networks, for when Bonjour is filtered."""
    subnets = _own_subnets() if subnets is None else subnets
    hosts = [str(h) for net in subnets for h in net.hosts()]
    state.log("device_scan", status="start", hosts=len(hosts))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        hits = [h for h, ok in zip(hosts, pool.map(is_lametric, hosts)) if ok]
    state.log("device_scan", status="done", found=len(hits))
    return [("LaMetric (certificate)", h, DEVICE_PORT) for h in hits]


def find(timeout: float = 6) -> list[tuple[str, str, int]]:
    """Browse the LAN for clocks: [(name, host, port)], or [] when none answered in time."""
    state.log("device_find", status="start", timeout=timeout)
    names = parse_browse(_stop(_start(["dns-sd", "-B", BONJOUR_TYPE, "local."]), timeout / 2))
    procs = [(n, _start(["dns-sd", "-L", n, BONJOUR_TYPE, "local."])) for n in names]
    deadline = time.monotonic() + timeout / 2
    found = []
    for name, p in procs:
        hit = parse_lookup(_stop(p, deadline - time.monotonic()))
        if hit:
            found.append((name, *hit))
    state.log("device_find", status="done", browsed=len(names), resolved=len(found))
    return found
