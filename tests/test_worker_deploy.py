"""Tests for the deploy script's decisions. No network, no wrangler."""
import hashlib
import json

import pytest

from lametric import worker_deploy as wd

OURS = json.loads(wd.RULE_FILE.read_text())


def test_free_when_no_workers_subscription():
    assert wd.workers_plan([]) == "free"
    assert wd.workers_plan([{"rate_plan": {"id": "free"}, "product": {"name": "zone"}}]) == "free"


def test_paid_when_a_workers_subscription_exists():
    plan = wd.workers_plan([{"rate_plan": {"id": "workers_paid"}, "product": {"name": "workers"}}])
    assert plan == "paid:workers_paid"


def test_firewall_adds_to_an_empty_zone():
    assert wd.firewall_change([], OURS)["action"] == "add"


def test_firewall_leaves_our_rule_alone_when_unchanged():
    assert wd.firewall_change([{**OURS, "id": "x", "version": "2"}], OURS)["action"] == "none"


def test_firewall_replaces_our_changed_rule():
    old = {**OURS, "expression": "(http.host eq \"x\")"}
    assert wd.firewall_change([old], OURS)["action"] == "replace"


def test_firewall_refuses_to_drop_someone_elses_rule():
    with pytest.raises(wd.Stop, match="did not make"):
        wd.firewall_change([{"id": "a", "description": "block bad bots"}], OURS)


def test_rule_is_scoped_to_the_clock_host_and_blocks():
    assert OURS["action"] == "block" and OURS["expression"].startswith('(http.host eq "clock.bytesofpurpose.com"')


def test_access_exact_wildcard_and_none():
    assert wd.access_lets_host_through([{"domain": "clock.bytesofpurpose.com"}]) is True
    assert wd.access_lets_host_through([{"domain": "*.bytesofpurpose.com"}]) is False
    assert wd.access_lets_host_through([{"domain": "other.example.com"}]) is None


def test_deploy_config_fills_the_id_and_is_marked_generated():
    out = wd.deploy_config('database_id = "__D1_DATABASE_ID__"\n', "12345678-1234-1234-1234-123456789abc")
    assert out.startswith("# GENERATED") and "12345678-1234" in out and "__D1" not in out
    with pytest.raises(wd.Stop):
        wd.deploy_config('database_id = "__D1_DATABASE_ID__"\n', "not-an-id")


def test_mac_hashes_hold_only_hashes():
    out = wd.mac_hashes_update({"old": "f" * 64, "junk": "plain"}, "mac", "s3cret")
    assert out == {"old": "f" * 64, "mac": hashlib.sha256(b"s3cret").hexdigest()}
    assert "s3cret" not in json.dumps(out)


def test_api_keeps_the_token_out_of_the_url():
    seen = {}

    class Resp:
        status = 200
        def read(self): return b'{"result": []}'
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class Opener:
        def open(self, req, timeout):
            seen.update(url=req.full_url, auth=req.get_header("Authorization"))
            return Resp()

    assert wd.api("tok-value", "GET", "/zones?name=x", opener=Opener()) == (200, {"result": []})
    assert "tok-value" not in seen["url"] and seen["auth"] == "Bearer tok-value"
