"""The camera check's command line: `python -m camera.cli <command>`.

  synth  --n N --seed S   make the synthetic set in the state folder, score it, fail on a missed target
  diagnose --n N --seed S  which finder step missed, on a set synth already made and scored
  read   IMAGE --corners x1,y1,...,x4,y4   one read of one image, as JSON and a text picture
  find   IMAGE            find the screen in one image of the calibration frame
  devices                 the cameras macOS lists, with the name and id to pick one by
  snap   [--camera C] [--n 3]          a burst of pictures, into the state folder
  record --seconds S [--camera C]      a video, into the state folder
  split  VIDEO [--every-s 0.2]         one frame every so many seconds of a video
  clean                   delete every picture and video the camera commands kept
  dip    IMAGE --corners ...           the dip between lit neighbours on a real picture
"""
from __future__ import annotations

import argparse
import json
import sys

from lametric import state


def _synth(a) -> int:
    from camera import score
    summary, text = score.run(a.seed, a.n, a.workers)
    print(text)
    print(f"\nsummary: {score.set_dir(a.seed, a.n) / 'summary.json'}")
    bad = score.failed(summary)
    if bad:
        for line in bad:
            print(line, file=sys.stderr)
        print("A target is missed: see the breakdown above for which range is weak. Do not loosen the "
              "target or narrow the range to pass (docs/design/camera-check.md, section 1).", file=sys.stderr)
        return 1
    return 0


def _image(path):
    import cv2
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f"cannot read the image {path}: is it a PNG or JPEG file?")
    return img


def _read(a) -> int:
    import numpy as np
    from camera import grid
    vals = [float(x) for x in a.corners.split(",")]
    if len(vals) != 8:
        raise SystemExit("--corners needs 8 numbers: x1,y1,x2,y2,x3,y3,x4,y4 (top-left, top-right, bottom-right, bottom-left)")
    r = grid.read(_image(a.image), np.array(vals).reshape(4, 2), a.width)
    for line in r.get("grid") or []:
        print(line, file=sys.stderr)
    out = {k: r.get(k) for k in ("state", "kind", "text", "fill", "icon", "grid", "cells_on", "ms")}
    print(json.dumps(out, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))
    state.log("camera_read", state=r["state"], kind=r.get("kind"), cells_on=r.get("cells_on"), ms=round(r["ms"]))
    return 0


def _find(a) -> int:
    from camera import find
    f = find.find_screen(_image(a.image), a.width)
    print(json.dumps({k: f.get(k) for k in ("state", "reason", "corners", "pitch")}))
    return 0 if f["state"] == "found" else 1


def _diagnose(a) -> int:
    from camera import diagnose
    print(diagnose.run(a.seed, a.n, a.workers))
    return 0


def _devices(a) -> int:
    from camera import capture
    for c in capture.devices():
        print(f'{c["index"]}  {c["name"]}  id {c["uid"]}')
    return 0


def _snap(a) -> int:
    from pathlib import Path
    from camera import capture
    cam = capture.resolve(capture.devices(), a.camera)
    for p in capture.snap(cam, a.n, Path(a.out) if a.out else None):
        print(p)
    return 0


def _record(a) -> int:
    from pathlib import Path
    from camera import capture
    cam = capture.resolve(capture.devices(), a.camera)
    path, n, fps = capture.record(cam, a.seconds, Path(a.out) if a.out else None)
    print(f"{path}  {n} frames at {fps:.1f} a second")
    return 0


def _split(a) -> int:
    from pathlib import Path
    from camera import capture
    paths = capture.split(Path(a.video), a.every_s, Path(a.out) if a.out else None)
    print(f"{len(paths)} frames in {paths[0].parent if paths else '-'}")
    return 0 if paths else 1


def _dip(a) -> int:
    import numpy as np
    from camera import diagnose
    vals = [float(x) for x in a.corners.split(",")]
    if len(vals) != 8:
        raise SystemExit("--corners needs 8 numbers: x1,y1,x2,y2,x3,y3,x4,y4 (top-left, top-right, bottom-right, bottom-left)")
    out = diagnose.real_dip(_image(a.image), np.array(vals).reshape(4, 2), a.width)
    print(json.dumps(out))
    state.log("camera_dip", dip=None if out["dip"] is None else round(out["dip"], 3), clipped=out["clipped"], pairs=out["pairs"])
    return 0


def _clean(a) -> int:
    from camera import capture
    gone = capture.clean()
    print("removed: " + (", ".join(map(str, gone)) or "nothing was kept"))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m camera.cli", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("synth", help="make and score the synthetic set")
    s.add_argument("--n", type=int, default=2000, help="images per mode (find and read); the stress set is n/5 each")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--workers", type=int, default=None, help="processes (default: every core)")
    r = sub.add_parser("read", help="read one image from saved corners")
    r.add_argument("image")
    r.add_argument("--corners", required=True)
    r.add_argument("--width", type=int, default=37)
    f = sub.add_parser("find", help="find the screen in an image of the calibration frame")
    f.add_argument("image")
    f.add_argument("--width", type=int, default=37)
    d = sub.add_parser("diagnose", help="which finder step missed, on a set already made and scored by synth")
    d.add_argument("--n", type=int, required=True)
    d.add_argument("--seed", type=int, required=True)
    d.add_argument("--workers", type=int, default=None)
    sub.add_parser("devices", help="the cameras macOS lists, with the name and id to pick one by")
    sn = sub.add_parser("snap", help="a burst of pictures from a camera, into the state folder")
    sn.add_argument("--camera", help="a piece of the camera's name, or its id (see devices); needed when there is more than one")
    sn.add_argument("--n", type=int, default=3)
    sn.add_argument("--out", help="folder (default: camera/captures/snap-<time> in the state folder)")
    rc = sub.add_parser("record", help="a video from a camera, into the state folder")
    rc.add_argument("--seconds", type=float, required=True)
    rc.add_argument("--camera")
    rc.add_argument("--out", help="file (default: camera/captures/video-<time>.mp4 in the state folder)")
    sp = sub.add_parser("split", help="one frame every so many seconds of a video")
    sp.add_argument("video")
    sp.add_argument("--every-s", type=float, default=0.2, help="seconds between kept frames; 0 keeps every frame")
    sp.add_argument("--out", help="folder (default: <video>-frames beside the video)")
    sub.add_parser("clean", help="delete every picture and video the camera commands kept")
    dp = sub.add_parser("dip", help="the dip between lit neighbours on a real picture, from its corners")
    dp.add_argument("image")
    dp.add_argument("--corners", required=True)
    dp.add_argument("--width", type=int, default=37)
    a = ap.parse_args(argv)
    return {"clean": _clean, "dip": _dip, "synth": _synth, "read": _read, "find": _find, "diagnose": _diagnose, "devices": _devices,
            "snap": _snap, "record": _record, "split": _split}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
