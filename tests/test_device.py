"""Tests for the LaMetric device client. A local HTTP server stands in for the clock; no network
beyond localhost, no real Keychain reads."""
import base64
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from lametric import device

KEY = "test-device-key"
TOKEN = "test-push-token"
REAL_KEYCHAIN = device._keychain


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CLOCK_STATE", str(tmp_path))
    for var in ("LAMETRIC_HOST", "LAMETRIC_API_KEY", "LAMETRIC_PUSH_URL", "LAMETRIC_PUSH_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(device, "_keychain", lambda service: None)  # never the real Keychain
    return tmp_path


class FakeClock:
    """Records each request; answers with self.status and self.reply."""

    def __init__(self):
        self.requests = []
        self.status, self.reply = 200, {"success": {"id": "1"}}
        clock = self

        class Handler(BaseHTTPRequestHandler):
            def _handle(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                clock.requests.append({"method": self.command, "path": self.path,
                                       "headers": dict(self.headers),
                                       "body": json.loads(body) if body else None})
                out = json.dumps(clock.reply).encode()
                self.send_response(clock.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            do_GET = do_POST = do_PUT = _handle

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def clock():
    c = FakeClock()
    yield c
    c.server.shutdown()
    c.server.server_close()


def cfg(**kw):
    base = {"host": "clock.invalid", "api_key": KEY}
    base.update(kw)
    return device.Config(**base)


def test_basic_auth_is_dev_and_key(clock):
    device.api_info(cfg=cfg(), base_url=clock.url)
    req = clock.requests[0]
    assert (req["method"], req["path"]) == ("GET", "/api/v2")
    scheme, encoded = req["headers"]["Authorization"].split(" ")
    assert scheme == "Basic" and base64.b64decode(encoded).decode() == f"dev:{KEY}"


def test_notification_body_shape(clock):
    device.notify("tests done", icon="a76391", sound="positive1", priority="warning",
                  lifetime_ms=60000, cfg=cfg(), base_url=clock.url)
    req = clock.requests[0]
    assert (req["method"], req["path"]) == ("POST", "/api/v2/device/notifications")
    assert req["body"] == {
        "priority": "warning",
        "model": {"frames": [{"icon": "a76391", "text": "tests done"}],
                  "sound": {"category": "notifications", "id": "positive1"}},
        "lifetime": 60000,
    }
    assert device.notification_body("hi") == {"priority": "info", "model": {"frames": [{"text": "hi"}]}}


def test_priority_is_validated(clock):
    with pytest.raises(ValueError, match="info, warning, critical"):
        device.notify("x", priority="urgent", cfg=cfg(), base_url=clock.url)
    assert clock.requests == []  # nothing sent


def test_apps_and_next(clock):
    device.apps(cfg=cfg(), base_url=clock.url)
    device.next_app(cfg=cfg(), base_url=clock.url)
    assert [(r["method"], r["path"]) for r in clock.requests] == [
        ("GET", "/api/v2/device/apps"), ("PUT", "/api/v2/device/apps/next")]


def test_display_read_and_set(clock):
    device.display(cfg=cfg(), base_url=clock.url)
    device.set_display(20, "manual", cfg=cfg(), base_url=clock.url)
    device.set_display(mode="auto", cfg=cfg(), base_url=clock.url)
    assert [(r["method"], r["path"], r["body"]) for r in clock.requests] == [
        ("GET", "/api/v2/device/display", None),
        ("PUT", "/api/v2/device/display", {"brightness": 20, "brightness_mode": "manual"}),
        ("PUT", "/api/v2/device/display", {"brightness_mode": "auto"})]
    with pytest.raises(ValueError):
        device.set_display(120, cfg=cfg(), base_url=clock.url)
    with pytest.raises(ValueError):
        device.set_display(cfg=cfg(), base_url=clock.url)


def test_push_sends_token_and_frames(clock):
    frames = [{"icon": "a76391", "text": "5h 42%"},
              {"icon": "a76391", "goalData": {"start": 0, "current": 42, "end": 100, "unit": "%"}}]
    device.push_frames(frames, cfg=cfg(api_key=None, push_url=clock.url + "/api/v1/dev/widget/update/x/1",
                                       push_token=TOKEN))
    req = clock.requests[0]
    assert (req["method"], req["path"]) == ("POST", "/api/v1/dev/widget/update/x/1")
    assert req["headers"]["X-Access-Token"] == TOKEN
    assert req["headers"]["Accept"] == "application/json"
    assert req["headers"]["Cache-Control"] == "no-cache"
    assert req["body"] == {"frames": [{**f, "index": i} for i, f in enumerate(frames)]}


def test_push_without_a_push_url_goes_to_the_diy_app(clock):
    clock.reply = {"com.lametric.diy.devwidget": {"widgets": {"w123": {}}}}
    device.push_frames([{"text": "a"}, {"text": "b"}], cfg=cfg(), base_url=clock.url)
    get, post = clock.requests
    assert (get["method"], get["path"]) == ("GET", "/api/v2/device/apps")
    assert (post["method"], post["path"]) == (
        "POST", "/api/v2/widget/update/com.lametric.diy.devwidget/w123")
    assert post["headers"]["Authorization"] == "Basic " + base64.b64encode(f"dev:{KEY}".encode()).decode()
    assert post["body"] == {"frames": [{"text": "a", "index": 0}, {"text": "b", "index": 1}]}


@pytest.mark.parametrize("widgets, words", [({}, "not on the clock"), ({"a": {}, "b": {}}, "2 My Data")])
def test_diy_app_missing_or_doubled_names_the_fix(clock, widgets, words):
    clock.reply = {"com.lametric.diy.devwidget": {"widgets": widgets}} if widgets else {}
    with pytest.raises(device.ConfigError, match=words):
        device.push_frames([{"text": "a"}], cfg=cfg(), base_url=clock.url)
    assert len(clock.requests) == 1  # nothing was pushed


def test_push_target_needs_a_push_url_or_the_clock_and_key():
    device.Config(push_url="https://10.0.0.9:4343/x").require_push_target()
    device.Config(host="10.0.0.9", api_key=KEY).require_push_target()
    with pytest.raises(device.ConfigError, match="LAMETRIC_HOST"):
        device.Config(api_key=KEY).require_push_target()
    with pytest.raises(device.ConfigError, match="LAMETRIC_API_KEY"):
        device.Config(host="10.0.0.9").require_push_target()


def test_401_raises_without_the_key(clock, isolate):
    clock.status, clock.reply = 401, {"errors": [{"message": f"bad key {KEY}"}]}
    with pytest.raises(device.DeviceError) as e:
        device.api_info(cfg=cfg(), base_url=clock.url)
    assert e.value.status == 401 and "401" in str(e.value)
    assert KEY not in str(e.value)
    log = (isolate / "claude-clock.log").read_text()
    assert "ev=device_call" in log and "status=401" in log and KEY not in log


def test_missing_key_names_the_variable(monkeypatch):
    monkeypatch.setattr(device, "_keychain", REAL_KEYCHAIN)  # real lookup, mocked `security`
    calls = []

    def fake_run(args, **kw):
        calls.append(args)
        return subprocess.CompletedProcess(args, 44, stdout="", stderr="not found")

    monkeypatch.setattr(device.subprocess, "run", fake_run)
    c = device.Config.from_env({"LAMETRIC_HOST": "clock.invalid"})
    assert calls == [["security", "find-generic-password", "-s", "claude-clock-lametric-device", "-w"]]
    with pytest.raises(device.ConfigError, match="LAMETRIC_API_KEY"):
        device.api_info(cfg=c, base_url="http://127.0.0.1:9")


def test_keychain_fallback_fills_key_and_token(monkeypatch):
    found = {"claude-clock-lametric-device": KEY, "claude-clock-lametric-push": TOKEN}
    monkeypatch.setattr(device, "_keychain", found.get)
    c = device.Config.from_env({"LAMETRIC_PUSH_URL": "http://127.0.0.1:9/p"})
    assert (c.api_key, c.push_token) == (KEY, TOKEN)
    assert KEY not in repr(c) and TOKEN not in repr(c)


def test_unreachable_clock_raises_device_error():
    with pytest.raises(device.DeviceError, match="not reachable"):
        device.api_info(cfg=cfg(), base_url="http://127.0.0.1:9", timeout=1)


def test_bonjour_parsers():
    browse = (
        "Browsing for _lametric-api._tcp.local.\n"
        "DATE: ---Wed 24 Dec 2026---\n"
        "12:00:00.000  ...STARTING...\n"
        "Timestamp     A/R    Flags  if Domain               Service Type         Instance Name\n"
        "12:00:00.120  Add        2   6 local.               _lametric-api._tcp.  LaMetric Kitchen\n"
        "12:00:00.130  Rmv        0   6 local.               _lametric-api._tcp.  Old Clock\n"
    )
    assert device.parse_browse(browse) == ["LaMetric Kitchen"]
    lookup = ("12:00:00.200  LaMetric\\032Kitchen._lametric-api._tcp.local. can be reached at "
              "LaMetric-Kitchen.local.:8080 (interface 6)\n path=/api/v2\n")
    assert device.parse_lookup(lookup) == ("LaMetric-Kitchen.local", 8080)
    assert device.parse_lookup("nothing here") is None


def test_only_lan_hosts_skip_the_certificate_check():
    import ssl as _ssl
    from lametric import device as d
    assert d.is_lan_host("192.168.1.40") and d.is_lan_host("169.254.3.4") and d.is_lan_host("clock.local")
    assert not d.is_lan_host("developer.lametric.com") and not d.is_lan_host("8.8.8.8") and not d.is_lan_host(None)

    def ctx_of(url):
        h = [x for x in d.default_opener(url).handlers if isinstance(x, d.urllib.request.HTTPSHandler)][0]
        return h._context.verify_mode
    assert ctx_of("https://192.168.1.40:4343/api/v2") == _ssl.CERT_NONE
    assert ctx_of("https://developer.lametric.com/api/v1/dev/widget/update/x") == _ssl.CERT_REQUIRED
    # the configured clock, set by a DNS name that is not .local, is trusted by name only
    h = [x for x in d.default_opener("https://clock.lan:4343/api/v2", "clock.lan").handlers
         if isinstance(x, d.urllib.request.HTTPSHandler)][0]
    assert h._context.verify_mode == _ssl.CERT_NONE
    h = [x for x in d.default_opener("https://evil.example:4343/x", "clock.lan").handlers
         if isinstance(x, d.urllib.request.HTTPSHandler)][0]
    assert h._context.verify_mode == _ssl.CERT_REQUIRED


def test_a_redirect_is_refused_and_the_key_stays_home():
    import http.server, threading
    from lametric import device as d
    seen = []

    class B(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers.get("Authorization"))
            self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
        def log_message(self, *a): pass

    b = http.server.HTTPServer(("127.0.0.1", 0), B)

    class A(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302); self.send_header("Location", f"http://127.0.0.1:{b.server_port}/x"); self.end_headers()
        def log_message(self, *a): pass

    a = http.server.HTTPServer(("127.0.0.1", 0), A)
    for s in (a, b):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        cfg = d.Config(host="127.0.0.1", api_key="SECRETKEY")
        with pytest.raises(d.DeviceError):
            d.api_info(cfg=cfg, base_url=f"http://127.0.0.1:{a.server_port}")
        assert seen == []
    finally:
        a.shutdown(); b.shutdown()


def test_saved_host_is_used_when_lametric_host_is_unset(monkeypatch):
    from lametric import device as d
    monkeypatch.setattr(d, "_keychain", lambda service: None)
    assert d.Config.from_env({}).host is None
    d.save_host("192.168.1.40")
    assert d.Config.from_env({}).host == "192.168.1.40"
    assert d.Config.from_env({"LAMETRIC_HOST": "10.0.0.9"}).host == "10.0.0.9"


def test_scan_reports_only_hosts_with_the_makers_certificate(monkeypatch):
    import ipaddress
    from lametric import device as d
    monkeypatch.setattr(d, "is_lametric", lambda host, *a, **k: host == "192.168.7.5")
    hits = d.scan([ipaddress.ip_network("192.168.7.0/29")], workers=4)
    assert hits == [("LaMetric (certificate)", "192.168.7.5", 4343)]


def test_is_lametric_is_false_for_a_closed_port():
    from lametric import device as d
    assert d.is_lametric("127.0.0.1", 1, timeout=0.2) is False


def test_save_key_checks_then_saves_and_never_echoes(monkeypatch):
    from lametric import device as d
    monkeypatch.setattr(d, "_keychain", lambda service: None)
    d.save_host("192.168.1.40")
    key = "ab" * 32
    saved = {}
    out = d.save_key(key + "\n", check=lambda c: saved.setdefault("checked_host", c.host),
                     keychain=lambda s, v: saved.setdefault("kc", (s, v)),
                     backup_save=lambda i, v: saved.setdefault("lp", (i, v)))
    assert out == "saved" and saved["checked_host"] == "192.168.1.40"
    assert saved["kc"] == ("claude-clock-lametric-device", key) and saved["lp"][1] == key
    assert key not in (d.state.state_dir() / "claude-clock.log").read_text()


def test_save_key_refuses_a_wrong_key_before_saving(monkeypatch):
    from lametric import device as d
    monkeypatch.setattr(d, "_keychain", lambda service: None)
    d.save_host("192.168.1.40")
    def wrong(c):
        raise d.DeviceError(401, "GET /api/v2 failed: HTTP 401")
    saved = []
    with pytest.raises(d.DeviceError):
        d.save_key("cd" * 32, check=wrong, keychain=lambda *a: saved.append(a), backup_save=lambda *a: saved.append(a))
    with pytest.raises(d.ConfigError):
        d.save_key("not-a-key", check=lambda c: None, keychain=lambda *a: saved.append(a), backup_save=lambda *a: saved.append(a))
    assert saved == []


FAKE_PATH = "/api/v1/dev/widget/update/com.lametric.0000aaaa1111bbbb/1"
FAKE_TOKEN = "made-up-push-token-for-tests"


def _copy(url=f"https://<ip>:4343{FAKE_PATH}", token=FAKE_TOKEN):
    return json.dumps({"url": url, "token": token})


def test_save_push_checks_then_saves_and_launchd_finds_it(monkeypatch):
    from lametric import device as d
    d.save_host("192.168.1.40")
    saved = {}
    out = d.save_push(_copy(), check=lambda c: saved.setdefault("url", (c.push_url, c.push_token)),
                      keychain=lambda s, v: saved.setdefault("kc", (s, v)),
                      backup_save=lambda i, v: saved.setdefault("lp", (i, v)))
    assert out == "saved"
    # The page's placeholder host is dropped; the saved clock address is used.
    assert saved["url"] == (f"https://192.168.1.40:4343{FAKE_PATH}", FAKE_TOKEN)
    assert saved["kc"] == ("claude-clock-lametric-push", FAKE_TOKEN)
    assert saved["lp"] == ("claude-clock/lametric-push-token", FAKE_TOKEN)
    assert FAKE_TOKEN not in (d.state.state_dir() / "claude-clock.log").read_text()
    assert FAKE_TOKEN not in (d.state.state_dir() / "push.json").read_text()
    # Under launchd there is no .env: the push URL is built from the saved path and host,
    # and the token comes from the Keychain.
    monkeypatch.setattr(d, "_keychain", {"claude-clock-lametric-push": FAKE_TOKEN}.get)
    cfg = d.Config.from_env({})
    assert cfg.push_url == f"https://192.168.1.40:4343{FAKE_PATH}" and cfg.push_token == FAKE_TOKEN
    assert d.Config.from_env({"LAMETRIC_PUSH_URL": "https://10.0.0.9:4343/x"}).push_url.endswith("/x")


def test_save_push_refuses_bad_copies_and_a_wrong_token_before_saving():
    from lametric import device as d
    d.save_host("192.168.1.40")
    saved = []
    keep = dict(keychain=lambda *a: saved.append(a), backup_save=lambda *a: saved.append(a))
    for bad in ("not json", json.dumps({"url": "x"}), _copy(url="https://example.com/other"),
                _copy(token="short")):
        with pytest.raises(d.ConfigError) as e:
            d.save_push(bad, check=lambda c: None, **keep)
        assert FAKE_TOKEN not in str(e.value)
    def wrong(c):
        raise d.DeviceError(401, "POST failed: HTTP 401")
    with pytest.raises(d.DeviceError):
        d.save_push(_copy(), check=wrong, **keep)
    assert saved == [] and d.saved_push_path() is None


def test_no_push_url_names_the_helper_and_save_push():
    from lametric import device as d
    d.save_host("192.168.1.40")
    with pytest.raises(d.ConfigError, match="save-push"):
        d.Config.from_env({}).require_push_url()


def test_save_push_clears_the_clipboard_only_once_saved(monkeypatch, capsys):
    from lametric import cli
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd[0])
        return subprocess.CompletedProcess(cmd, 0, stdout="copied" if cmd[0] == "pbpaste" else "")
    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    monkeypatch.setattr(device, "save_push", lambda copied: {"path": "/x"})
    assert cli.main(["device", "save-push"]) == 0
    assert calls == ["pbpaste", "pbcopy"]
    assert "clipboard cleared" in capsys.readouterr().out

    calls.clear()

    def refuse(copied):
        raise device.ConfigError("the copied token does not look like a LaMetric access token")
    monkeypatch.setattr(device, "save_push", refuse)
    assert cli.main(["device", "save-push"]) == 1
    assert calls == ["pbpaste"], "a refused copy stays on the clipboard so it can be fixed"


def test_activate_diy_brings_the_my_data_app_to_the_front(clock):
    clock.reply = {"com.lametric.diy.devwidget": {"widgets": {"w1": {}}}}
    device.activate_diy(cfg=cfg(), base_url=clock.url)
    assert [(r["method"], r["path"]) for r in clock.requests] == [
        ("GET", "/api/v2/device/apps"),
        ("PUT", "/api/v2/device/apps/com.lametric.diy.devwidget/widgets/w1/activate")]
