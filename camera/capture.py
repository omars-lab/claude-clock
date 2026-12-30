"""Take pictures and video from a Mac camera, and split a video into frames.

Cameras are named by `system_profiler SPCameraDataType`, which gives each one's name and unique
id but no OpenCV number. OpenCV numbers cameras by sorting them by unique id (its AVFoundation
backend), so the number is worked out the same way here, every run, and a camera is chosen by its
name or unique id, never by a number that can shift when an iPhone joins (design section 8).

Privacy: a picture or video shows the room. Everything is written under the state folder
(camera/captures/), outside the repo, and `make camera-clean` deletes it.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from lametric import state

WARMUP_FRAMES = 15  # frames thrown away first, while the camera settles its exposure
OPEN_FIX = ("If this is the first run, macOS has just asked for camera access: allow it for the app "
            "that runs this command (System Settings > Privacy & Security > Camera), then run again; "
            "the first run always fails. If access was refused, turn it on there, or run "
            "`tccutil reset Camera` and run again. Otherwise another app may hold the camera.")


def captures_dir() -> Path:
    return state.state_dir() / "camera" / "captures"


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def parse_devices(profiler_json: str) -> list[dict]:
    """The cameras in OpenCV's order: sorted by unique id, numbered from 0."""
    rows = json.loads(profiler_json).get("SPCameraDataType", [])
    cams = [{"name": r.get("_name", "?"), "uid": r.get("spcamera_unique-id", "")} for r in rows]
    cams.sort(key=lambda c: c["uid"])
    return [dict(c, index=i) for i, c in enumerate(cams)]


def devices() -> list[dict]:
    out = subprocess.run(["system_profiler", "SPCameraDataType", "-json"],
                         capture_output=True, text=True, timeout=30, check=True).stdout
    return parse_devices(out)


def resolve(cams: list[dict], want: str | None) -> dict:
    """Pick a camera by unique id, or by a piece of its name (case ignored). With none named,
    the only camera there is. Anything unclear stops with the list of cameras."""
    names = "; ".join(f'"{c["name"]}" (id {c["uid"]})' for c in cams) or "none"
    if not cams:
        raise SystemExit("ev=camera_none_found: macOS lists no camera (system_profiler SPCameraDataType). "
                         "Connect one, or for an iPhone check Continuity Camera is on.")
    if want is None:
        if len(cams) == 1:
            return cams[0]
        raise SystemExit(f"ev=camera_choose: more than one camera; pick one with --camera NAME or ID. Cameras: {names}")
    hit = [c for c in cams if c["uid"] == want] or [c for c in cams if want.lower() in c["name"].lower()]
    if len(hit) != 1:
        raise SystemExit(f'ev=camera_not_found: --camera "{want}" matches {len(hit)} cameras. Cameras: {names}')
    return hit[0]


def _open(cam: dict):
    import cv2
    state.log("camera_open_start", name=cam["name"], index=cam["index"])
    cap = cv2.VideoCapture(cam["index"], cv2.CAP_AVFOUNDATION)
    if not cap.isOpened():
        state.log("camera_open_failed", name=cam["name"], index=cam["index"])
        raise SystemExit(f'ev=camera_open_failed: could not open the camera "{cam["name"]}". {OPEN_FIX}')
    state.log("camera_open_ok", name=cam["name"], index=cam["index"])
    return cap


def _frame(cap, cam: dict):
    ok, img = cap.read()
    if not ok or img is None:
        state.log("camera_no_frames", name=cam["name"])
        raise SystemExit(f'ev=camera_no_frames: the camera "{cam["name"]}" opened but gave no picture. {OPEN_FIX}')
    return img


READY_S = 1.5  # seconds of frames dropped after ready(), for the clock to draw what it was sent


def snap(cam: dict, n: int = 3, out_dir: Path | None = None, ready=None) -> list[Path]:
    """A burst of n pictures, after the camera settles. ready(), if given, runs once the camera is
    open and warm, just before the pictures: opening and warming take many seconds, and the clock
    rotates to its next app meanwhile (2026-12-30), so what the pictures must show is sent then.
    Returns the JPEG paths."""
    import cv2
    out = out_dir or captures_dir() / f"snap-{_stamp()}"
    out.mkdir(parents=True, exist_ok=True)
    cap = _open(cam)
    try:
        for _ in range(WARMUP_FRAMES):
            _frame(cap, cam)
        if ready is not None:
            ready()
            t_end = time.monotonic() + READY_S
            while time.monotonic() < t_end:  # keep reading so the pictures are fresh, not buffered
                _frame(cap, cam)
        paths = []
        for i in range(n):
            p = out / f"{i:03d}.jpg"
            cv2.imwrite(str(p), _frame(cap, cam), [cv2.IMWRITE_JPEG_QUALITY, 95])
            paths.append(p)
    finally:
        cap.release()
    state.log("camera_snap_done", name=cam["name"], n=n, dir=str(out))
    return paths


RATE_FRAMES = 20  # frames timed after warm-up to learn the camera's real rate


def record(cam: dict, seconds: float, out: Path | None = None) -> tuple[Path, int, float]:
    """Record for `seconds` of wall time, writing each frame as it comes (a minute of 1080p held in
    memory would be gigabytes). The file's frame rate is the one measured over the first frames,
    since a camera's stated rate is often wrong. Returns the path, frames written and that rate."""
    import cv2
    if seconds <= 0 or seconds > 600:
        raise SystemExit("--seconds must be more than 0 and at most 600")
    path = out or captures_dir() / f"video-{_stamp()}.mp4"
    path.parent.mkdir(parents=True, exist_ok=True)
    cap = _open(cam)
    vw, n = None, 0
    try:
        for _ in range(WARMUP_FRAMES):
            _frame(cap, cam)
        t_rate = time.monotonic()
        first = [_frame(cap, cam) for _ in range(RATE_FRAMES)]
        took = time.monotonic() - t_rate
        fps = RATE_FRAMES / took if took > 0 else 30.0
        h, w = first[0].shape[:2]
        # mpeg4 takes a frame rate only as a fraction with a small denominator (at most 65535): round
        # the measured rate to hundredths, and keep it between 1 and 240 a second
        vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), min(240.0, max(1.0, round(fps, 2))), (w, h))
        if not vw.isOpened():
            raise SystemExit(f"ev=camera_write_failed: OpenCV cannot write {path} (mp4v)")
        state.log("camera_record_start", name=cam["name"], seconds=seconds, fps=round(fps, 1))
        for f in first:
            vw.write(f)
        n = len(first)
        del first
        t0 = t_rate
        while time.monotonic() - t0 < seconds:
            vw.write(_frame(cap, cam))
            n += 1
    finally:
        cap.release()
        if vw is not None:
            vw.release()
    state.log("camera_record_done", name=cam["name"], frames=n, fps=round(fps, 1), path=str(path))
    return path, n, fps


def split(video: Path, every_s: float = 0.2, out_dir: Path | None = None) -> list[Path]:
    """Write one frame every `every_s` seconds of the video, by its own frame times.
    every_s 0 keeps every frame."""
    import cv2
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise SystemExit(f"ev=camera_split_unreadable: cannot read the video {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    if fps <= 0:
        cap.release()
        raise SystemExit(f"ev=camera_split_no_rate: the video {video} gives no frame rate")
    out = out_dir or video.with_name(video.stem + "-frames")
    out.mkdir(parents=True, exist_ok=True)
    paths, k, next_t = [], 0, 0.0
    try:
        while True:
            ok, img = cap.read()
            if not ok:
                break
            t = k / fps
            if t + 1e-9 >= next_t:
                p = out / f"{len(paths):05d}-{t:08.3f}s.jpg"
                cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
                paths.append(p)
                next_t = t + every_s
            k += 1
    finally:
        cap.release()
    state.log("camera_split_done", video=str(video), frames_read=k, kept=len(paths), every_s=every_s)
    return paths


def clean() -> list[Path]:
    """Delete what the camera commands kept: camera/captures and camera/debug in the state folder,
    and nothing else. Returns the folders it removed."""
    root = state.state_dir().resolve()
    gone = []
    for name in ("captures", "debug"):
        d = (root / "camera" / name).resolve()
        if d.parent != root / "camera" or d.is_symlink():
            raise SystemExit(f"ev=camera_clean_refused: {d} is not the camera's own {name} folder")
        if d.is_dir():
            shutil.rmtree(d)
            gone.append(d)
    state.log("camera_clean", removed=len(gone))
    return gone


SETTLE_S = 2.0  # seconds after a brightness change, for the clock and the camera's exposure to settle


@contextmanager
def clock_brightness(device=None, settle_s: float = SETTLE_S):
    """Yields set(level): the clock's brightness to manual at that level. On the way out, always,
    even after an error, the clock goes back to the brightness and mode it had before, and that is
    read back from the clock, not assumed."""
    if device is None:
        from lametric import device
    before = device.display()
    mode, level = before.get("brightness_mode"), before.get("brightness")
    if mode not in ("auto", "manual") or not isinstance(level, int):
        raise SystemExit(f"ev=clock_display_unreadable: the clock reported mode={mode!r} brightness={level!r}")
    state.log("clock_display_saved", mode=mode, brightness=level)
    fix = f"python -c 'from lametric import device; device.set_display({level}, \"{mode}\")'"

    def set_level(n: int) -> None:
        device.set_display(n, "manual")
        state.log("clock_display_set", brightness=n)
        time.sleep(settle_s)
    try:
        yield set_level
    finally:
        try:
            # In auto mode the clock still keeps a brightness (the one manual mode would start from),
            # so both go back: setting only the mode left it at the last level set (2026-12-30).
            device.set_display(level, mode)
            after = device.display()
        except Exception as e:  # the clock must not stay dim without anyone knowing
            state.log("clock_display_restore_failed", err=type(e).__name__)
            raise SystemExit(f"ev=clock_display_restore_failed: the clock may be left at manual brightness. "
                             f"Put it back with: {fix}") from e
        if after.get("brightness_mode") != mode or after.get("brightness") != level:
            state.log("clock_display_restore_unconfirmed", mode=after.get("brightness_mode"),
                      brightness=after.get("brightness"))
            raise SystemExit(f"ev=clock_display_restore_unconfirmed: the clock reads mode="
                             f"{after.get('brightness_mode')!r} brightness={after.get('brightness')!r}, not "
                             f"{mode}/{level}. Put it back with: {fix}")
        state.log("clock_display_restored", mode=mode, brightness=level)


@contextmanager
def _no_calibration():
    yield lambda: None


def calibration_frames(W: int = 37) -> list[dict]:
    """The calibration frame (design section 2, step 2): a solid 8x8 icon, which tells the finder
    where row 0 and column 0 are, then the text area filled with dots out to its last columns. The
    icon goes as a base64 GIF, as the usage frames' icons do. The My Data (DIY) app answers "ok"
    to a base64 PNG and then drops the frame: the clock kept showing the usage frames
    (2026-12-30). The text width comes from the stand-in font; on the real clock it reached the
    last column."""
    import base64
    import io

    from PIL import Image

    from camera import glyphs, synth
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (255, 255, 255)).save(buf, "GIF")
    icon = "data:image/gif;base64," + base64.b64encode(buf.getvalue()).decode()
    return [{"icon": icon, "text": synth.calibration_text(glyphs.load(), W - glyphs.ICON_W)}]


@contextmanager
def calibration_shown(device=None, usage_frames=None, settle_s: float = SETTLE_S):
    """Shows the calibration frame on the clock and yields show(), which sends it again: call it
    before each burst, since the background pusher may have sent the usage frames meanwhile. On
    the way out, always, the usage frames go back (the pusher's own build of them)."""
    if device is None:
        from lametric import device
    if usage_frames is None:
        from lametric import pusher
        usage_frames = pusher.build_frames
    # The calibration frame goes at every index the usage frames hold. Five tries on 2026-12-30
    # photographed usage frames after a one-frame push; if the clock updates frames by index, a
    # one-frame push replaces only the first of the 20.
    frames_ = calibration_frames() * max(1, len(usage_frames()))

    def show() -> None:
        device.push_frames(frames_)
        # The clock rotates through its apps; bring My Data to the front before each look.
        device.activate_diy()
        state.log("clock_calibration_shown")
    try:
        show()
        time.sleep(settle_s)
        yield show
    finally:
        try:
            usage = usage_frames()
            device.push_frames(usage)
            state.log("clock_usage_frames_back", frames=len(usage))
        except Exception as e:
            state.log("clock_usage_frames_back_failed", err=type(e).__name__)
            raise SystemExit("ev=clock_usage_frames_back_failed: the clock may still show the calibration "
                             "frame. The pusher puts the usage frames back within 10 minutes, or now with: "
                             "uv run lametric stats push --force") from e


def _found_corners(pics, W):
    """The median of the corners the finder found across a burst, or None if it found none."""
    import cv2
    import numpy as np
    from camera import find
    got = []
    for p in pics:
        f = find.find_screen(cv2.imread(str(p)), W)
        state.log("camera_sweep_find", pic=Path(p).name, state=f["state"])
        if f["state"] == "found":
            got.append(np.asarray(f["corners"], float))
    return np.median(np.stack(got), axis=0) if got else None


def sweep(cam: dict, levels: list[int], corners=None, n: int = 3, W: int = 37, device=None,
          settle_s: float = SETTLE_S, calibrate: bool = False, usage_frames=None) -> list[dict]:
    """The dip between lit neighbours at each clock brightness, all on one set of corners.

    The finder needs a visible gap, so it runs only at the dimmest level: once before the levels
    and once after. If the two disagree by more than half a pixel step, the view moved and the run
    is void. Without a find, the corners given are used and the view is not checked. The clock's
    brightness (and with calibrate, its frames) is put back at the end."""
    import cv2
    import numpy as np
    from camera import diagnose
    root = captures_dir() / f"sweep-{_stamp()}"
    lo = min(levels)
    rows = []
    shown = calibration_shown(device, usage_frames, settle_s) if calibrate else _no_calibration()
    with shown as show, clock_brightness(device, settle_s) as set_level:
        def burst(lvl, name):
            set_level(lvl)
            return snap(cam, n, root / name, ready=show)

        start = _found_corners(burst(lo, "find-before"), W)
        if start is None and corners is None:
            raise SystemExit("ev=sweep_no_corners: the finder did not place the screen at brightness "
                             f"{lo}; pass --corners, or --calibrate so the clock shows the calibration frame")
        use, how = (start, "found") if start is not None else (np.asarray(corners, float), "given")
        state.log("camera_sweep_corners", how=how)
        for lvl in levels:
            name = f"brightness-{lvl:03d}"
            pics = burst(lvl, name)
            dips, notes = [], set()
            for p in pics:
                try:
                    dips.append(diagnose.real_dip(cv2.imread(str(p)), use, W))
                except SystemExit as e:
                    notes.add(str(e).split(":", 1)[0])
            ok = [d for d in dips if d["dip"] is not None]
            row = {"brightness": lvl, "pictures": len(pics), "corners": ",".join([how, *sorted(notes)]),
                   "dip": float(np.median([d["dip"] for d in ok])) if ok else None,
                   "clipped": sum(d["clipped"] for d in ok), "dir": str(root / name)}
            state.log("camera_sweep_level", brightness=lvl, dip=None if row["dip"] is None else round(row["dip"], 3),
                      clipped=row["clipped"], corners=row["corners"])
            rows.append(row)
        if start is not None:
            end = _found_corners(burst(lo, "find-after"), W)
            pitch = float(np.linalg.norm(start[1] - start[0])) / W
            moved = None if end is None else float(np.max(np.linalg.norm(end - start, axis=1)))
            state.log("camera_sweep_moved", px=None if moved is None else round(moved, 1), pitch=round(pitch, 1))
            if moved is None or moved > 0.5 * pitch:
                raise SystemExit(f"ev=sweep_view_moved: the screen's corners {'were not found again' if moved is None else f'moved {moved:.1f} px (pitch {pitch:.1f})'} "
                                 f"after the levels, so the numbers are void. Hold the camera still (and turn "
                                 f"off any auto-framing) and run again. Pictures: {root}")
    return rows
