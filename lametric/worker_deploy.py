"""Deploy the claude-clock Worker for one person, with the firewall rule that keeps strangers off it.

Three commands (scripts/worker-deploy.py, or the make targets worker-plan, worker-apply,
worker-secrets):

  plan     the dry run. Changes nothing: checks the token, the Workers plan, the Access app and
           the zone's firewall rules, and builds the Worker without uploading it.
  apply    makes the D1 database if it is missing, puts the firewall rule on the zone, applies
           the database schema and deploys. Then it checks the live host from outside.
  secrets  makes this Mac's bearer secret and the clock's poll token, saves them to the Keychain
           and the backup command if one is set, and sends only their SHA-256 hashes to the Worker. The person runs it.

Where the settings come from (names only; values never appear in the repo, a log or the output):
  the repo's .env         CF_TOKENS_ENV: the path of private-site's infra/tokens/.env
  that tokens .env        CF_ACCOUNT_ID, CF_CLOCK_DEPLOY_TOKEN, CF_READ_TOKEN (dotenvx-encrypted)

Why it stops instead of guessing (each stop names the fix):
  - The account's Workers plan is unknown: on Workers Free, going over the daily limit fails and
    costs nothing; on Workers Paid it is billed. A Workers subscription stops the deploy unless
    --allow-paid is given.
  - The zone already has firewall rules this script did not make: writing the zone's custom
    rules replaces all of them, so it refuses rather than drop someone else's rule.
  - No Access app lets the host through: the zone's wildcard Access app would answer the clock
    with a login redirect.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets as secretlib
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import backup, cloud, device, state

REPO = Path(__file__).resolve().parent.parent
WORKER_DIR = REPO / "worker"
ZONE = "bytesofpurpose.com"
HOST = "clock.bytesofpurpose.com"
D1_NAME = "claude-clock"
WRANGLER = [str(REPO / "scripts" / "node22"), "npx", "-y", "wrangler@4.131.0"]
API = "https://api.cloudflare.com/client/v4"
RULE_FILE = WORKER_DIR / "firewall-rule.json"
DEPLOY_CONFIG = WORKER_DIR / "wrangler.deploy.toml"  # gitignored: holds the real D1 id
CUSTOM_PHASE = "http_request_firewall_custom"
FREE_CUSTOM_RULES = 5

KEYCHAIN_POLL = "claude-clock-worker-poll"
BACKUP_MAC = "claude-clock/worker-mac-{host}"
BACKUP_POLL = "claude-clock/worker-poll-token"
BACKUP_HASHES = "claude-clock/worker-mac-hashes"  # host -> hash map; hashes, not secrets
HASHES_FILE = "worker-mac-hashes.json"  # the same map in the state folder, when no backup is set


class Stop(Exception):
    """A reason to stop, with the fix. Never holds a secret."""


# ── settings ──────────────────────────────────────────────────────────────────────────────

def _dotenvx_get(key: str, env_file: Path) -> str:
    r = subprocess.run(["dotenvx", "get", key, "-f", str(env_file)], capture_output=True, text=True,
                       timeout=30)
    value = r.stdout.strip()
    if r.returncode != 0 or not value:
        raise Stop(f"{key} is not set in {env_file.name} (dotenvx exit {r.returncode}). Fix: see the "
                   "deploy section of worker/README.md")
    return value


def settings() -> dict:
    env = REPO / ".env"
    if not env.exists():
        raise Stop("the repo has no .env. Fix: dotenvx set CF_TOKENS_ENV <path of private-site's "
                   "infra/tokens/.env>")
    tokens_env = Path(os.path.expanduser(_dotenvx_get("CF_TOKENS_ENV", env)))
    if not tokens_env.exists():
        raise Stop("CF_TOKENS_ENV names a file that does not exist. Fix: point it at private-site's "
                   "infra/tokens/.env")
    deploy = _dotenvx_get("CF_CLOCK_DEPLOY_TOKEN", tokens_env)
    try:
        read = _dotenvx_get("CF_READ_TOKEN", tokens_env)
    except Stop:
        read = None
    return {"account": _dotenvx_get("CF_ACCOUNT_ID", tokens_env), "deploy": deploy, "read": read}


# ── Cloudflare API ────────────────────────────────────────────────────────────────────────

def api(token: str, method: str, path: str, body=None, *, opener=None) -> tuple[int, dict]:
    """One API call. Returns (status, json). The token goes only in the header."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}",
                                          "Content-Type": "application/json"})
    opener = opener or device.default_opener(API)
    state.log("cf_api_begin", method=method, path=re.sub(r"[0-9a-f]{32}", "<id>", path))
    try:
        with opener.open(req, timeout=30) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except OSError as e:
        state.log("cf_api_end", result="no_answer", err=type(e).__name__)
        raise Stop(f"no answer from the Cloudflare API ({type(e).__name__})") from None
    state.log("cf_api_end", status=status)
    try:
        return status, json.loads(raw or b"{}")
    except ValueError:
        return status, {}


def _errors(answer: dict) -> str:
    return "; ".join(f"{e.get('code')}: {e.get('message')}" for e in answer.get("errors") or []) or "no detail"


# ── pure decisions (tested without the network) ───────────────────────────────────────────

def workers_plan(subscriptions: list[dict]) -> str:
    """'free' when the account has no Workers subscription, else 'paid:<plan ids>'."""
    paid = [s for s in subscriptions if "worker" in json.dumps(s.get("rate_plan") or {}).lower()
            or "worker" in json.dumps(s.get("product") or {}).lower()]
    if not paid:
        return "free"
    return "paid:" + ",".join(str((s.get("rate_plan") or {}).get("id", "?")) for s in paid)


def firewall_change(current: list[dict], ours: dict) -> dict:
    """What writing our rule would do to the zone's custom rules. Raises Stop on a rule not ours."""
    others = [r for r in current if r.get("ref") != ours["ref"]]
    if others:
        names = "; ".join(r.get("description") or r.get("ref") or r.get("id", "?") for r in others)
        raise Stop(f"the zone has {len(others)} custom firewall rule(s) this script did not make "
                   f"({names}). Writing the zone's rules replaces all of them, so nothing was "
                   "changed. Fix: move those rules into this repo's firewall file, or add ours by "
                   "hand in the dashboard")
    mine = [r for r in current if r.get("ref") == ours["ref"]]
    same = bool(mine) and all(mine[0].get(k) == ours[k] for k in ("expression", "action", "enabled"))
    return {"action": "none" if same else ("replace" if mine else "add"), "rules": [ours]}


def access_lets_host_through(apps: list[dict], host: str = HOST) -> bool | None:
    """True if an Access app for exactly this host exists (it must hold a Bypass policy); False if
    only a wildcard app covers it; None if no Access app covers it at all."""
    def domains(app):
        return [app.get("domain") or ""] + [d.get("uri", "") if isinstance(d, dict) else str(d)
                                            for d in app.get("destinations") or []]
    exact = [a for a in apps if any(d.split("/")[0] == host for d in domains(a))]
    if exact:
        return True
    wild = [a for a in apps if any(d.startswith("*.") and host.endswith(d.split("/")[0][1:])
                                   for d in domains(a))]
    return False if wild else None


def deploy_config(template: str, d1_id: str) -> str:
    if "__D1_DATABASE_ID__" not in template:
        raise Stop("worker/wrangler.toml has no __D1_DATABASE_ID__ placeholder")
    if not re.fullmatch(r"[0-9a-f-]{36}", d1_id):
        raise Stop("the D1 id is not a UUID")
    head = "# GENERATED by scripts/worker-deploy.py from wrangler.toml; holds the real D1 id. Gitignored.\n"
    return head + template.replace("__D1_DATABASE_ID__", d1_id)


def mac_hashes_update(current: dict, host: str, secret: str) -> dict:
    out = {k: v for k, v in current.items() if re.fullmatch(r"[0-9a-f]{64}", str(v))}
    out[host] = hashlib.sha256(secret.encode()).hexdigest()
    return out


# ── wrangler ──────────────────────────────────────────────────────────────────────────────

def wrangler(cfg: dict, *args: str, stdin: str | None = None, quiet=False) -> str:
    env = {**os.environ, "CLOUDFLARE_API_TOKEN": cfg["deploy"], "CLOUDFLARE_ACCOUNT_ID": cfg["account"],
           "WRANGLER_SEND_METRICS": "false"}
    state.log("wrangler_begin", cmd=args[0] + ("_" + args[1] if len(args) > 1 and not args[1].startswith("-") else ""))
    r = subprocess.run(WRANGLER + list(args), cwd=WORKER_DIR, env=env, input=stdin,
                       capture_output=True, text=True, timeout=600)
    state.log("wrangler_end", code=r.returncode)
    out = (r.stdout + r.stderr).replace(cfg["deploy"], "***")
    if r.returncode != 0:
        raise Stop(f"wrangler {' '.join(args[:2])} failed (exit {r.returncode}):\n{out[-1500:]}")
    if not quiet:
        print(out.strip()[-1500:])
    return r.stdout


def d1_id(cfg: dict) -> str | None:
    out = wrangler(cfg, "d1", "list", "--json", quiet=True)
    try:
        rows = json.loads(out[out.index("["):])
    except ValueError:
        raise Stop("could not read `wrangler d1 list --json`") from None
    match = [r for r in rows if r.get("name") == D1_NAME]
    return match[0].get("uuid") if match else None


# ── steps ─────────────────────────────────────────────────────────────────────────────────

def say(step: str, text: str) -> None:
    print(f"  {step:<10} {text}")


def check_token_and_plan(cfg: dict, allow_paid: bool) -> None:
    status, ans = api(cfg["deploy"], "GET", "/user/tokens/verify")
    if status != 200 or (ans.get("result") or {}).get("status") != "active":
        raise Stop(f"the deploy token is not active ({status}: {_errors(ans)}). Fix: in private-site, "
                   "make tokens-apply")
    say("token", "active")
    status, ans = api(cfg["deploy"], "GET", f"/accounts/{cfg['account']}/subscriptions")
    if status != 200:
        raise Stop(f"could not read the account's subscriptions ({status}: {_errors(ans)}), so the "
                   "Workers plan is unknown. Fix: give CF_CLOCK_DEPLOY_TOKEN 'Billing Read' in "
                   "private-site's tokens.tf, then make tokens-apply")
    plan = workers_plan(ans.get("result") or [])
    if plan != "free" and not allow_paid:
        raise Stop(f"the account is on a Workers subscription ({plan[5:]}): traffic past the "
                   "included amount is billed. Fix: add a billing notification first, then rerun "
                   "with --allow-paid")
    say("plan", "Workers Free: past 100,000 requests a day, requests fail; nothing is billed"
        if plan == "free" else f"Workers Paid ({plan[5:]}), allowed by --allow-paid")


def zone_id(cfg: dict) -> str:
    status, ans = api(cfg["deploy"], "GET", f"/zones?name={ZONE}")
    rows = ans.get("result") or []
    if status != 200 or len(rows) != 1:
        raise Stop(f"the deploy token cannot see the zone {ZONE} ({status}: {_errors(ans)})")
    return rows[0]["id"]


def check_access(cfg: dict) -> None:
    if not cfg["read"]:
        say("access", "NOT CHECKED: no CF_READ_TOKEN; the live check after deploy catches a redirect")
        return
    status, ans = api(cfg["read"], "GET", f"/accounts/{cfg['account']}/access/apps")
    if status != 200:
        raise Stop(f"could not list Access apps ({status}: {_errors(ans)})")
    verdict = access_lets_host_through(ans.get("result") or [])
    if verdict is False:
        raise Stop(f"a wildcard Access app covers {HOST} and no app of its own lets it through, so the "
                   "clock would get a login redirect. Fix: Zero Trust > Access > Applications > add a "
                   f"self-hosted app for {HOST} with one policy: action Bypass, include Everyone")
    say("access", "an Access app for the host exists" if verdict else "no Access app covers the host")


def firewall(cfg: dict, zone: str, apply: bool) -> None:
    ours = json.loads(RULE_FILE.read_text())
    status, ans = api(cfg["deploy"], "GET", f"/zones/{zone}/rulesets/phases/{CUSTOM_PHASE}/entrypoint")
    if status == 404:
        current = []
    elif status == 200:
        current = (ans.get("result") or {}).get("rules") or []
    else:
        raise Stop(f"could not read the zone's firewall rules ({status}: {_errors(ans)}). Fix: the "
                   "deploy token needs Zone WAF Write in private-site's tokens.tf")
    change = firewall_change(current, ours)
    if len(change["rules"]) > FREE_CUSTOM_RULES:
        raise Stop("more custom rules than the Free plan's 5")
    if change["action"] == "none":
        say("firewall", "our rule is already in place")
        return
    if not apply:
        say("firewall", f"would {change['action']} our rule (no other rules on the zone)")
        return
    status, ans = api(cfg["deploy"], "PUT", f"/zones/{zone}/rulesets/phases/{CUSTOM_PHASE}/entrypoint",
                      {"rules": change["rules"]})
    if status != 200:
        raise Stop(f"Cloudflare refused the firewall rule ({status}: {_errors(ans)})")
    say("firewall", f"{change['action']}ed our rule")


def write_deploy_config(d1: str) -> None:
    DEPLOY_CONFIG.write_text(deploy_config((WORKER_DIR / "wrangler.toml").read_text(), d1))


def live_check() -> None:
    def get(path):
        req = urllib.request.Request(f"https://{HOST}{path}", method="GET")
        try:
            with device.default_opener(f"https://{HOST}").open(req, timeout=15) as r:
                return r.status, r.read(200)
        except urllib.error.HTTPError as e:
            return e.code, b""
    status, body = get("/v1/health")
    if status in (301, 302, 303, 307):
        raise Stop(f"{HOST} answers with a redirect: an Access app is in front of it. Fix: add the "
                   "Bypass Access app (see `plan`)")
    if status != 200 or json.loads(body or b"{}") != {"ok": True}:
        raise Stop(f"/v1/health answered {status}, not {{\"ok\": true}}")
    blocked, _ = get("/v1/frames/claude")
    say("live", f"health ok; frames without a token answered {blocked} (403 = stopped by the firewall)")


def cmd_plan(allow_paid=False) -> None:
    cfg = settings()
    print("Plan (dry run; nothing changes):")
    check_token_and_plan(cfg, allow_paid)
    zone = zone_id(cfg)
    check_access(cfg)
    firewall(cfg, zone, apply=False)
    d1 = d1_id(cfg)
    say("database", f"{D1_NAME} exists" if d1 else f"would create {D1_NAME} (EU jurisdiction), then apply the schema")
    write_deploy_config(d1 or "00000000-0000-0000-0000-000000000000")
    with tempfile.TemporaryDirectory() as out:
        wrangler(cfg, "deploy", "--dry-run", "-c", DEPLOY_CONFIG.name, "--outdir", out, quiet=True)
    say("worker", "builds; would deploy to " + HOST)


def cmd_apply(allow_paid=False) -> None:
    cfg = settings()
    print("Apply:")
    check_token_and_plan(cfg, allow_paid)
    zone = zone_id(cfg)
    check_access(cfg)
    firewall(cfg, zone, apply=True)  # the lock goes on before the Worker answers anything
    d1 = d1_id(cfg)
    if not d1:
        # EU jurisdiction: it can only be set at creation (design: "Deploy on Workers Free").
        wrangler(cfg, "d1", "create", D1_NAME, "--jurisdiction", "eu", quiet=True)
        d1 = d1_id(cfg)
        if not d1:
            raise Stop("made the database but cannot find it in `wrangler d1 list`")
        say("database", f"created {D1_NAME}")
    write_deploy_config(d1)
    wrangler(cfg, "d1", "migrations", "apply", D1_NAME, "--remote", "-c", DEPLOY_CONFIG.name)
    wrangler(cfg, "deploy", "-c", DEPLOY_CONFIG.name)
    names = {s.get("name") for s in json.loads(wrangler(cfg, "secret", "list", "--format", "json",
                                                        "-c", DEPLOY_CONFIG.name, quiet=True) or "[]")}
    missing = {"MAC_SECRETS", "POLL_TOKEN_SHA256"} - names
    if missing:
        say("secrets", f"MISSING {', '.join(sorted(missing))}: every call is refused until you run "
            "make worker-secrets")
    live_check()


def _hashes_read() -> str | None:
    """The host -> hash map: from the backup (shared by every Mac that uses it), else the state folder."""
    try:
        got = backup.read(BACKUP_HASHES)
    except backup.BackupError as e:
        raise Stop(str(e)) from None
    if got:
        return got
    f = state.state_dir() / HASHES_FILE
    return f.read_text() if f.exists() else None


def _hashes_save(text: str) -> None:
    state._write_atomic(state.state_dir() / HASHES_FILE, json.loads(text))
    _backup(BACKUP_HASHES, text)


def _backup(item: str, value: str) -> str:
    """Save a copy through the backup command; returns where the value now lives, for say()."""
    try:
        return "the Keychain and the backup" if backup.save(item, value) else "the Keychain"
    except backup.BackupError as e:
        raise Stop(str(e)) from None


def cmd_secrets(new_mac=False, new_poll=False) -> None:
    """The person runs this. Values go to the Keychain (and the backup, if set); only hashes leave the Mac."""
    cfg = settings()
    host = cloud.device_id()  # the name the Worker knows this Mac by; never the hostname
    mac = None if new_mac else device._keychain(cloud.KEYCHAIN_MAC_SECRET)
    if not mac:
        mac = secretlib.token_hex(32)
        device._keychain_save(cloud.KEYCHAIN_MAC_SECRET, mac)
        where = _backup(BACKUP_MAC.format(host=host), mac)
        say("mac", f"made a new secret for {host}; saved to {where}")
    try:
        hashes = json.loads(_hashes_read() or "{}")
    except ValueError:
        raise Stop(f"the saved Mac hashes ({BACKUP_HASHES}) are not JSON") from None
    hashes = mac_hashes_update(hashes, host, mac)
    _hashes_save(json.dumps(hashes, sort_keys=True))
    write_deploy_config(d1_id(cfg) or "00000000-0000-0000-0000-000000000000")
    wrangler(cfg, "secret", "put", "MAC_SECRETS", "-c", DEPLOY_CONFIG.name,
             stdin=json.dumps(hashes, sort_keys=True), quiet=True)
    say("mac", f"MAC_SECRETS now holds {len(hashes)} Mac(s): {', '.join(sorted(hashes))}")
    poll = None if new_poll else device._keychain(KEYCHAIN_POLL)
    if not poll:
        poll = secretlib.token_urlsafe(32)
        device._keychain_save(KEYCHAIN_POLL, poll)
        where = _backup(BACKUP_POLL, poll)
        say("poll", f"made a new poll token; saved to {where}")
    wrangler(cfg, "secret", "put", "POLL_TOKEN_SHA256", "-c", DEPLOY_CONFIG.name,
             stdin=hashlib.sha256(poll.encode()).hexdigest(), quiet=True)
    url = f"https://{HOST}/v1/frames/claude?token={urllib.parse.quote(poll)}"
    subprocess.run(["pbcopy"], input=url, text=True, check=True, timeout=10)
    say("clock", "the poll URL (with its token) is on the clipboard: paste it into the My Data "
        "app's URL in the LaMetric phone app; it is not shown here")


def main(argv: list[str] | None = None) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="worker-deploy", description=__doc__.split("\n\n")[0])
    p.add_argument("command", choices=("plan", "apply", "secrets"))
    p.add_argument("--allow-paid", action="store_true", help="deploy even on Workers Paid")
    p.add_argument("--new-mac-secret", action="store_true", help="secrets: replace this Mac's secret")
    p.add_argument("--new-poll-token", action="store_true", help="secrets: replace the clock's poll token")
    a = p.parse_args(argv)
    state.log("worker_deploy_begin", command=a.command)
    try:
        if a.command == "plan":
            cmd_plan(a.allow_paid)
        elif a.command == "apply":
            cmd_apply(a.allow_paid)
        else:
            cmd_secrets(a.new_mac_secret, a.new_poll_token)
    except (Stop, device.ConfigError) as e:
        state.log("worker_deploy_stop", command=a.command)
        print(f"STOPPED: {e}", file=sys.stderr)
        return 1
    state.log("worker_deploy_end", command=a.command)
    return 0
