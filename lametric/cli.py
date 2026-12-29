"""The `lametric` command (design section 6.1).

Offline: statusline-record, event, usage refresh, snapshot, frames, icon build, stats refresh,
stats show.
On the LAN (need LAMETRIC_HOST and the device key, see lametric/device.py): push, stats push,
notify, device, apps, next.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

from . import activity, art, device, frames, history, pusher, snapshot, state, stats


def _stdin_json() -> dict:
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}


def cmd_statusline_record(args) -> int:
    """Called from the status line script with its JSON on stdin. Writes a file, prints nothing."""
    try:
        wrote = state.record_statusline(_stdin_json())
    except (ValueError, json.JSONDecodeError) as e:
        state.log("statusline_record_failed", err=type(e).__name__)
        print(f"lametric statusline-record: {e}", file=sys.stderr)
        return 1
    if not wrote:
        state.log("statusline_no_limits")
    return 0


def cmd_event(args) -> int:
    """Called by an async hook with the hook JSON on stdin."""
    try:
        if args.name == "artifact":  # PostToolUse on the artifact tools: count a creation
            created = activity.record_artifact(_stdin_json())
            state.log("event", name=args.name, created="yes" if created else "no")
            return 0
        payload = _stdin_json()
        state.record_event(args.name, payload)
        if args.name == "start":  # an append-only log, so sessions started per day can be counted
            history.record_start(payload)
    except (ValueError, json.JSONDecodeError) as e:
        state.log("event_failed", name=args.name, err=type(e).__name__)
        print(f"lametric event: {e}", file=sys.stderr)
        return 1
    state.log("event", name=args.name)
    return 0


def cmd_stats_artifacts(args) -> int:
    if args.total is not None:
        activity.set_artifact_total(args.total)
        state.log("artifacts_total_set", count=args.total)
    print(json.dumps(activity.artifacts()))
    return 0


def cmd_stats_comments(args) -> int:
    print(json.dumps(activity.comments(now=time.time() + activity.COMMENTS_MAX_AGE_SECONDS + 1)))
    return 0


def _keep_usage(data: dict) -> None:
    """Keep ccusage's output as the usage file the snapshot reads today's tokens from."""
    path = state.state_dir() / "usage" / "today.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def cmd_usage_refresh(args) -> int:
    """Run ccusage once for today and keep its JSON (design 5.1: every 5 minutes, --offline)."""
    try:
        _keep_usage(history.run_ccusage(dt.date.today()))
    except history.SourceError as e:
        print(f"lametric usage refresh: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_stats_refresh(args) -> int:
    """Bring the day-by-day history up to date; ccusage's run also keeps today's tokens.
    Called with args None by the pusher, which prints nothing."""
    try:
        out = history.refresh()
    except history.SourceError as e:  # the history file itself is unreadable
        state.log("history_refresh_failed", err=type(e).__name__)
        print(f"lametric stats refresh: {e}", file=sys.stderr)
        return 1
    if out["usage"] is not None:
        _keep_usage(out["usage"])
    for err in out["errors"]:
        print(f"lametric stats refresh: {err}", file=sys.stderr)
    if args is not None:
        print(f"{out['days']} days in the history ({history.days_file()}); commits read from "
              f"{out['repos']} repos, {out['repos_failed']} failed (see ev=commits_repo_* in the log)")
    return 1 if out["errors"] else 0


def cmd_stats_show(args) -> int:
    try:
        rows = history.load()
    except history.SourceError as e:
        print(f"lametric stats show: {e}", file=sys.stderr)
        return 1
    if not rows:
        print("lametric stats show: no history yet; run `lametric stats refresh` first", file=sys.stderr)
        return 1
    s = stats.summary(rows, dt.date.today())
    print(json.dumps(s, indent=1) if args.json else "\n".join(stats.lines(s)))
    return 0


def cmd_snapshot(args) -> int:
    print(json.dumps(snapshot.build(), indent=1))
    return 0


def cmd_frames(args) -> int:
    fr = pusher.build_frames()
    print(frames.preview(fr) if args.preview else json.dumps({"frames": fr}, indent=1))
    return 0


def cmd_icon_build(args) -> int:
    src = Path(args.file)
    gif, uri = art.build(src)
    out = Path(args.out) if args.out else src.with_suffix(".gif")
    out.write_bytes(gif)
    print(f"wrote {out} ({len(gif)} bytes); data URI is {len(uri)} characters")
    if args.uri:
        print(uri)
    return 0


def _device_call(fn, *a, **kw):
    """Run one device call; turn a config or device error into a one-line message and exit 1."""
    try:
        return fn(*a, **kw)
    except (device.ConfigError, device.DeviceError, ValueError) as e:
        print(f"lametric: {e}", file=sys.stderr)
        return None


def cmd_push(args) -> int:
    if args.to == "worker":
        from . import cloud
        try:  # check the settings once, up front, as for the clock
            cloud.worker_url()
            cloud.mac_secret()
        except device.ConfigError as e:
            state.log("push_config_missing", to="worker", msg=f'"{e}"')
            print(f"lametric: {e}", file=sys.stderr)
            return 2
        if args.dry_run:  # build and log what would go out; send nothing
            snap = {**cloud.snapshot.build(time.time()), "host": cloud.device_id()}
            state.log("cloud_dry_run", keys=",".join(sorted(snap)))
            print(json.dumps(snap, indent=2))
            return 0
        if args.loop:
            pusher.run_loop(None, interval=args.interval, cycle_fn=cloud.cycle)
            return 0
        result = cloud.cycle()
        print(result)
        return 0 if result in ("sent", "unchanged") else 1
    return push_clock(dry_run=args.dry_run, loop=args.loop, interval=args.interval)


def push_clock(*, dry_run: bool = False, loop: bool = False, interval: float = 60,
               force: bool = False) -> int:
    """Send the frames to the clock: one cycle, or `loop` every `interval` seconds. Shared by
    `lametric push` and `lametric stats push`. A dry run prints the frames and leaves the
    last-sent mark alone (it still refreshes stale stats, which sends nothing)."""
    if dry_run:
        def send(fr):
            pusher.dry_run_send(fr)
            print(frames.preview(fr))
    else:
        # Check the settings once, up front: a missing setting must stop with its fix named,
        # not show as "failed" every minute under launchd.
        cfg = device.Config.from_env()
        try:
            cfg.require_push_target()
        except device.ConfigError as e:
            state.log("push_config_missing", msg=f'"{e}"')
            print(f"lametric: {e}", file=sys.stderr)
            return 2

        def send(fr):
            device.push_frames(fr, cfg=cfg)
    if loop:
        pusher.run_loop(send, interval=interval, record=not dry_run)
        return 0
    # One shot: bring the numbers up to date first (when stale), then send.
    pusher._refresh_if_stale(pusher.refresh_usage, time.time())
    result = pusher.cycle(send, force=force, record=not dry_run)
    if dry_run and result == "unchanged":  # still show what is on the clock
        print(frames.preview(pusher.build_frames()))
    print(f"{result} (dry run: nothing sent; the last-sent mark is untouched)" if dry_run else result)
    return 0 if result in ("sent", "unchanged") else 1


def cmd_stats_push(args) -> int:
    return push_clock(dry_run=args.dry_run, force=args.force)


def cmd_notify(args) -> int:
    sound = args.sound if args.sound != "default" else "notification"
    out = _device_call(device.notify, args.text, icon=args.icon, sound=sound if args.sound else None,
                       priority=args.priority)
    return 0 if out is not None else 1


def cmd_device(args) -> int:
    if args.sub == "find":
        found = device.find() or device.scan()  # Bonjour first; a certificate scan when it is filtered
        if not found:
            print("no LaMetric found on this network (is it on, and on the same Wi-Fi?)", file=sys.stderr)
            return 1
        for name, host, port in found:
            print(f"{name}\t{host}:{port}")
        if len(found) == 1:
            device.save_host(found[0][1])
            print(f"saved {found[0][1]} as the clock (used when LAMETRIC_HOST is not set)")
        return 0
    if args.sub in ("save-key", "save-push"):
        try:
            copied = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError) as e:
            print(f"lametric: could not read the clipboard ({type(e).__name__})", file=sys.stderr)
            return 1
        if args.sub == "save-key":
            if _device_call(device.save_key, copied) is None:
                return 1
            _clear_clipboard()
            print("device key checked against the clock and saved (Keychain, plus your backup command if set); not shown")
            return 0
        if _device_call(device.save_push, copied) is None:
            return 1
        _clear_clipboard()
        print("push URL and token checked (the clock showed \"Claude\") and saved: token in "
              "Keychain (plus your backup command if set), not shown; widget path in the state folder")
        return 0
    info = _device_call(device.api_info)
    if info is None:
        return 1
    print(json.dumps(info, indent=1))
    return 0


def _clear_clipboard() -> None:
    """Empty the clipboard once a copied key or token is saved, so it does not linger there."""
    try:
        subprocess.run(["pbcopy"], input="", text=True, timeout=5, check=True)
        print("clipboard cleared")
    except (OSError, subprocess.SubprocessError) as e:
        print(f"lametric: saved, but could not clear the clipboard ({type(e).__name__}): copy "
              "something else over it", file=sys.stderr)


def cmd_apps(args) -> int:
    out = _device_call(device.apps if args.cmd == "apps" else device.next_app)
    if out is None:
        return 1
    if args.cmd == "apps":
        for pkg, app in sorted(out.items()):
            print(f"{pkg}\t{len(app.get('widgets', {}))} widget(s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lametric", description="Claude Code usage on a LaMetric TIME")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("statusline-record", help="keep the rate-limit windows from status line JSON on stdin").set_defaults(fn=cmd_statusline_record)
    e = sub.add_parser("event", help="record a hook event (hook JSON on stdin)")
    e.add_argument("name", choices=(*state.EVENTS, "artifact"))
    e.set_defaults(fn=cmd_event)
    u = sub.add_parser("usage", help="today's tokens and cost from ccusage")
    u.add_subparsers(dest="sub", required=True).add_parser("refresh").set_defaults(fn=cmd_usage_refresh)
    sub.add_parser("snapshot", help="print the snapshot this Mac would send").set_defaults(fn=cmd_snapshot)
    f = sub.add_parser("frames", help="print the clock frames (JSON, or --preview as text)")
    f.add_argument("--preview", action="store_true")
    f.set_defaults(fn=cmd_frames)
    i = sub.add_parser("icon", help="8x8 art")
    ib = i.add_subparsers(dest="sub", required=True).add_parser("build", help="render an art/ file to GIF")
    ib.add_argument("file")
    ib.add_argument("--out")
    ib.add_argument("--uri", action="store_true", help="also print the data URI")
    ib.set_defaults(fn=cmd_icon_build)
    pu = sub.add_parser("push", help="send the frames to the clock now (or --loop every 60 s)")
    pu.add_argument("--loop", action="store_true", help="keep running; used by the launchd job")
    pu.add_argument("--interval", type=float, default=60)
    pu.add_argument("--dry-run", action="store_true", help="log the frames instead of sending them")
    pu.add_argument("--to", choices=("clock", "worker"), default="clock",
                    help="clock: frames straight to the clock on the LAN (default); worker: this "
                         "Mac's snapshot to the Worker, which the clock polls")
    pu.set_defaults(fn=cmd_push)
    n = sub.add_parser("notify", help="show a notification on the clock (LAN)")
    n.add_argument("text")
    n.add_argument("--icon")
    n.add_argument("--sound", nargs="?", const="default", help="a LaMetric sound id; bare --sound uses a default")
    n.add_argument("--priority", choices=("info", "warning", "critical"), default="info")
    n.set_defaults(fn=cmd_notify)
    d = sub.add_parser("device", help="the clock on the LAN")
    ds = d.add_subparsers(dest="sub", required=True)
    ds.add_parser("find", help="Bonjour search for the clock").set_defaults(fn=cmd_device)
    ds.add_parser("info", help="the clock's API info (checks the key)").set_defaults(fn=cmd_device)
    ds.add_parser("save-key", help="check the device key on the clipboard, then save it "
                  "(Keychain, plus a backup command if set; never shown)").set_defaults(fn=cmd_device)
    ds.add_parser("save-push", help="check the indicator app's push URL and token on the clipboard "
                  "(the helper's copy) by showing one frame, then save them").set_defaults(fn=cmd_device)
    sts = sub.add_parser("stats", help="the work done: history, stats and the clock push").add_subparsers(
        dest="sub", required=True)
    sa = sts.add_parser("artifacts", help="show the artifact count, or --set the total from a "
                        "session that listed them")
    sa.add_argument("--set", type=int, dest="total")
    sa.set_defaults(fn=cmd_stats_artifacts)
    sts.add_parser("comments", help="rescan and show the hub comment counts").set_defaults(
        fn=cmd_stats_comments)
    sts.add_parser("refresh", help="bring the day-by-day history up to date (ccusage, comments, "
                   "artifacts, session starts, commits)").set_defaults(fn=cmd_stats_refresh)
    ss = sts.add_parser("show", help="every stat with its time window, from the history")
    ss.add_argument("--json", action="store_true", help="for scripts")
    ss.set_defaults(fn=cmd_stats_show)
    sp = sts.add_parser("push", help="send the frames to the clock when they changed, or the last "
                        "send is over 10 minutes old")
    sp.add_argument("--force", action="store_true", help="send even if nothing changed")
    sp.add_argument("--dry-run", action="store_true", help="print the frames; send nothing")
    sp.set_defaults(fn=cmd_stats_push)
    sub.add_parser("apps", help="list the clock's apps").set_defaults(fn=cmd_apps)
    sub.add_parser("next", help="switch the clock to its next app").set_defaults(fn=cmd_apps)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
