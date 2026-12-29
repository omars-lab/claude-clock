"""Tests for the Worker sender. A fake post stands in for the Worker; no network."""
import pytest

from lametric import cloud, device

NOW = 1_800_000_000


@pytest.fixture(autouse=True)
def tmp_state(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CLOCK_STATE", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CLOCK_MAC_SECRET", raising=False)
    monkeypatch.delenv("CLAUDE_CLOCK_WORKER_URL", raising=False)
    monkeypatch.setattr(device, "_keychain", lambda service: None)
    return tmp_path


def run(now, snap, posts, fail=False):
    def post(s):
        if fail:
            raise device.DeviceError(503, "down")
        posts.append(s)
    return cloud.cycle(now, build=lambda n: {**snap, "ts": int(n)}, post=post, refresh=lambda: True)


def test_sends_on_change_and_on_the_heartbeat_only():
    posts = []
    snap = {"host": "mac", "state": "idle", "sessions": {"active": 0, "waiting": 0}}
    assert run(NOW, snap, posts) == "sent"
    assert run(NOW + 60, snap, posts) == "unchanged"  # only the time moved
    assert run(NOW + 120, {**snap, "state": "working"}, posts) == "sent"
    assert run(NOW + 120 + cloud.HEARTBEAT_SECONDS, {**snap, "state": "working"}, posts) == "sent"
    assert len(posts) == 3


def test_a_failed_send_is_retried_next_cycle():
    posts = []
    snap = {"host": "mac", "state": "idle", "sessions": {"active": 0, "waiting": 0}}
    assert run(NOW, snap, posts, fail=True) == "failed"
    assert run(NOW + 60, snap, posts) == "sent"


def test_missing_secret_names_the_setup_script():
    with pytest.raises(device.ConfigError, match="worker-setup.sh"):
        cloud.mac_secret()


def test_only_https_worker_urls(monkeypatch):
    monkeypatch.setenv("CLAUDE_CLOCK_WORKER_URL", "http://example.invalid")
    with pytest.raises(device.ConfigError, match="https://"):
        cloud.worker_url()


def test_send_uses_the_bearer_secret_and_keeps_it_out_of_errors():
    seen = {}

    class Opener:
        def open(self, req, timeout):
            seen.update(url=req.full_url, auth=req.get_header("Authorization"))
            raise OSError("no route for s3cret-value")

    with pytest.raises(device.DeviceError) as e:
        cloud.send_snapshot({"host": "mac"}, secret="s3cret-value", url="https://w.invalid", opener=Opener())
    assert seen == {"url": "https://w.invalid/v1/ingest", "auth": "Bearer s3cret-value"}
    assert "s3cret-value" not in str(e.value)


def test_the_real_opener_checks_the_workers_certificate():
    import ssl
    import urllib.request
    opener = device.default_opener(cloud.DEFAULT_WORKER_URL + "/v1/ingest")
    https = [h for h in opener.handlers if isinstance(h, urllib.request.HTTPSHandler)]
    assert https and https[0]._context.verify_mode == ssl.CERT_REQUIRED
    assert https[0]._context.check_hostname


def test_push_to_worker_dry_run_sends_nothing(monkeypatch, capsys):
    from lametric import cli
    monkeypatch.setenv("CLAUDE_CLOCK_MAC_SECRET", "x" * 64)
    monkeypatch.setattr(cloud.snapshot, "build", lambda now: {"host": "mac", "state": "idle"})
    monkeypatch.setattr(cloud, "send_snapshot", lambda *a, **k: pytest.fail("dry run sent"))
    assert cli.main(["push", "--to", "worker", "--dry-run"]) == 0
    assert '"host": "mac-' in capsys.readouterr().out


def test_the_worker_sees_a_random_device_id_never_the_hostname():
    posts = []
    run(NOW, {"host": "someones-macbook", "state": "idle"}, posts)
    assert posts[0]["host"].startswith("mac-") and posts[0]["host"] == cloud.device_id()
