"""Camera capture: choosing a camera, a burst, a video and splitting it, with a stand-in camera
(the real one is never opened here)."""
import json
import time

import cv2
import numpy as np
import pytest

from camera import capture

PROFILER = json.dumps({"SPCameraDataType": [
    {"_name": "iPhone Camera", "spcamera_unique-id": "ZZ-PHONE"},
    {"_name": "MacBook Pro Camera", "spcamera_unique-id": "AA-BUILTIN"},
]})


def test_cameras_are_numbered_the_way_opencv_numbers_them():
    cams = capture.parse_devices(PROFILER)
    assert [(c["index"], c["uid"]) for c in cams] == [(0, "AA-BUILTIN"), (1, "ZZ-PHONE")]


def test_a_camera_is_picked_by_id_or_name_and_unclear_picks_stop():
    cams = capture.parse_devices(PROFILER)
    assert capture.resolve(cams, "ZZ-PHONE")["index"] == 1
    assert capture.resolve(cams, "macbook")["index"] == 0
    with pytest.raises(SystemExit, match="camera_choose"):
        capture.resolve(cams, None)
    with pytest.raises(SystemExit, match="camera_not_found"):
        capture.resolve(cams, "camera")  # both names hold it
    with pytest.raises(SystemExit, match="camera_none_found"):
        capture.resolve([], None)
    assert capture.resolve(cams[:1], None)["uid"] == "AA-BUILTIN"


REAL_CAPTURE = cv2.VideoCapture
EVENTS = []  # "r" for each frame read, "w" for each frame written, in order


class FakeCam:
    """Frames whose brightness counts up, so a test can tell which ones were kept."""
    opened = True

    def __init__(self, *a, **k):
        self.k = 0

    def isOpened(self):
        return FakeCam.opened

    def read(self):
        time.sleep(1 / 30)  # a real camera's pace, so a recording holds a real number of frames
        EVENTS.append("r")
        self.k += 1
        return True, np.full((48, 64, 3), self.k % 256, np.uint8)

    def release(self):
        pass


@pytest.fixture
def fake_cam(monkeypatch):
    FakeCam.opened = True
    monkeypatch.setattr(cv2, "VideoCapture", FakeCam)
    return {"name": "Stand-in", "uid": "X", "index": 0}


def test_snap_skips_the_settling_frames_and_saves_the_burst(tmp_state, fake_cam, tmp_path):
    paths = capture.snap(fake_cam, 3, tmp_path / "s")
    assert [p.name for p in paths] == ["000.jpg", "001.jpg", "002.jpg"]
    first = cv2.imread(str(paths[0]))
    assert abs(int(first.mean()) - (capture.WARMUP_FRAMES + 1)) <= 2


def test_ready_runs_once_the_camera_is_warm_and_the_pictures_come_after_it(tmp_state, fake_cam, tmp_path, monkeypatch):
    monkeypatch.setattr(capture, "READY_S", 0.2)
    EVENTS.clear()
    seen = []
    paths = capture.snap(fake_cam, 1, tmp_path / "s", ready=lambda: seen.append(EVENTS.count("r")))
    assert seen == [capture.WARMUP_FRAMES]  # after the warm-up, before any picture
    assert int(cv2.imread(str(paths[0])).mean()) > capture.WARMUP_FRAMES + 2  # frames after ready()


def test_a_camera_that_will_not_open_names_the_fix(tmp_state, fake_cam, tmp_path):
    FakeCam.opened = False
    with pytest.raises(SystemExit, match="Privacy & Security > Camera"):
        capture.snap(fake_cam, 1, tmp_path / "s")


def test_split_keeps_one_frame_per_step_of_video_time(tmp_state, tmp_path):
    video = tmp_path / "v.mp4"
    vw = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (64, 48))
    for i in range(30):  # 3 seconds at 10 a second
        vw.write(np.full((48, 64, 3), i * 8, np.uint8))
    vw.release()
    every = capture.split(video, 0.5, tmp_path / "f")
    assert len(every) == 6  # 0.0, 0.5, ... 2.5 s
    assert every[1].name.startswith("00001-0000.500s")
    assert len(capture.split(video, 0, tmp_path / "all")) == 30


def test_record_writes_a_video_that_split_can_read(tmp_state, fake_cam, tmp_path, monkeypatch):
    path, n, fps = capture.record(fake_cam, 0.3, tmp_path / "r.mp4")
    assert n > 0 and fps > 0
    monkeypatch.setattr(cv2, "VideoCapture", REAL_CAPTURE)  # read the file back with the real reader
    assert len(capture.split(path, 0, tmp_path / "rf")) == n


def test_clean_removes_only_the_camera_captures(tmp_state):
    keep = tmp_state / "camera" / "synth" / "a.json"
    keep.parent.mkdir(parents=True)
    keep.write_text("{}")
    (capture.captures_dir() / "snap-x").mkdir(parents=True)
    (capture.captures_dir() / "snap-x" / "000.jpg").write_bytes(b"x")
    assert [p.name for p in capture.clean()] == ["captures"]
    assert not capture.captures_dir().exists() and keep.exists()
    assert capture.clean() == []


def test_record_writes_each_frame_as_it_comes_not_all_at_the_end(tmp_state, fake_cam, tmp_path, monkeypatch):
    real_writer = cv2.VideoWriter

    class CountingWriter:
        def __init__(self, *a):
            self.w = real_writer(*a)

        def isOpened(self):
            return self.w.isOpened()

        def write(self, f):
            EVENTS.append("w")
            self.w.write(f)

        def release(self):
            self.w.release()
    monkeypatch.setattr(cv2, "VideoWriter", CountingWriter)
    EVENTS.clear()
    _, n, _ = capture.record(fake_cam, 1.5, tmp_path / "s.mp4")
    assert n > capture.RATE_FRAMES
    last_read = len(EVENTS) - 1 - EVENTS[::-1].index("r")
    assert EVENTS.count("w") - EVENTS[:last_read].count("w") <= 1  # nothing waits for the end


class FakeDevice:
    """A clock that keeps its brightness and mode, so a restore can be read back."""
    def __init__(self, mode="auto", level=75, fail_restore=False, ignore_restore=False):
        self.calls, self.mode, self.level = [], mode, level
        self.fail_restore, self.ignore_restore = fail_restore, ignore_restore

    def display(self):
        return {"brightness_mode": self.mode, "brightness": self.level}

    def set_display(self, brightness=None, mode=None):
        restoring = len(self.calls) > 0
        if self.fail_restore and restoring:
            raise OSError("clock went away")
        self.calls.append((brightness, mode))
        if self.ignore_restore and restoring:
            return
        self.mode = mode or self.mode
        self.level = brightness if brightness is not None else self.level


def test_the_clock_goes_back_to_auto_even_when_the_work_fails(tmp_state):
    dev = FakeDevice()
    with pytest.raises(RuntimeError):
        with capture.clock_brightness(dev, settle_s=0) as set_level:
            set_level(20)
            raise RuntimeError("camera fell over")
    assert dev.calls == [(20, "manual"), (75, "auto")]


def test_a_manual_clock_goes_back_to_its_own_level(tmp_state):
    dev = FakeDevice(mode="manual", level=40)
    with capture.clock_brightness(dev, settle_s=0) as set_level:
        set_level(10)
    assert dev.calls == [(10, "manual"), (40, "manual")]


def test_a_failed_restore_says_how_to_put_the_clock_back(tmp_state):
    dev = FakeDevice(fail_restore=True)
    with pytest.raises(SystemExit, match='restore_failed.*set_display\\(75, "auto"\\)'):
        with capture.clock_brightness(dev, settle_s=0) as set_level:
            set_level(20)


def test_auto_mode_gets_its_old_brightness_back_too(tmp_state):
    dev = FakeDevice(mode="auto", level=75)
    with capture.clock_brightness(dev, settle_s=0) as set_level:
        set_level(5)
    assert (dev.mode, dev.level) == ("auto", 75)


def test_a_restore_the_clock_did_not_take_is_caught_by_reading_it_back(tmp_state):
    dev = FakeDevice(ignore_restore=True)
    with pytest.raises(SystemExit, match="restore_unconfirmed.*mode='manual'"):
        with capture.clock_brightness(dev, settle_s=0) as set_level:
            set_level(20)



def test_the_calibration_frame_is_a_solid_icon_and_a_full_text_area():
    import base64
    (f,) = capture.calibration_frames()
    import io

    from PIL import Image
    assert f["icon"].startswith("data:image/gif;base64,")  # the clock drops a PNG icon
    icon = np.asarray(Image.open(io.BytesIO(base64.b64decode(f["icon"].split(",", 1)[1]))).convert("RGB"))
    assert icon.shape == (8, 8, 3) and icon.min() == 255
    assert set(f["text"]) == {"8"}


class PushDevice(FakeDevice):
    def __init__(self, fail_back=False):
        super().__init__()
        self.pushed, self.fail_back = [], fail_back

    def activate_diy(self):
        self.activated = getattr(self, "activated", 0) + 1

    def push_frames(self, frames):
        if self.fail_back and self.pushed:
            raise OSError("clock went away")
        self.pushed.append(frames)


def test_the_calibration_frame_fills_every_place_the_usage_frames_hold(tmp_state):
    dev = PushDevice()
    with capture.calibration_shown(dev, lambda: ["u"] * 20, settle_s=0):
        pass
    assert len(dev.pushed[0]) == 20 and len({f["icon"] for f in dev.pushed[0]}) == 1


def test_the_usage_frames_go_back_even_when_the_work_fails(tmp_state):
    dev = PushDevice()
    usage = [{"icon": "a1", "text": "70%"}]
    with pytest.raises(RuntimeError):
        with capture.calibration_shown(dev, lambda: usage, settle_s=0):
            raise RuntimeError("camera fell over")
    assert dev.pushed[0][0]["icon"].startswith("data:image/gif;base64,") and dev.pushed[1] == usage


def test_failing_to_put_the_usage_frames_back_says_so(tmp_state):
    dev = PushDevice(fail_back=True)
    with pytest.raises(SystemExit, match="may still show the calibration frame"):
        with capture.calibration_shown(dev, lambda: [], settle_s=0):
            pass



def _sweep_setup(monkeypatch, tmp_path, found):
    """A sweep with a fake camera and finder: found is the list of corner sets the finder returns,
    one per find burst, in order (None for not found)."""
    from camera import diagnose
    shots = iter(range(1000))

    def fake_snap(cam, n, out_dir, ready=None):
        if ready is not None:
            ready()
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = []
        for _ in range(n):
            p = out_dir / f"{next(shots):03d}.jpg"
            cv2.imwrite(str(p), np.zeros((4, 4, 3), np.uint8))
            paths.append(p)
        return paths
    finds = iter(found)

    def fake_found(pics, W):
        c = next(finds)
        return None if c is None else np.asarray(c, float)
    monkeypatch.setattr(capture, "snap", fake_snap)
    monkeypatch.setattr(capture, "_found_corners", fake_found)
    monkeypatch.setattr(diagnose, "real_dip", lambda img, c, W: {"dip": 0.3, "clipped": False, "pairs": 5, "cells_on": 9})
    monkeypatch.setattr(capture, "captures_dir", lambda: tmp_path)


C = [[0, 0], [370, 0], [370, 80], [0, 80]]  # pitch 10 px


def test_a_sweep_measures_every_level_on_corners_found_at_the_dimmest(monkeypatch, tmp_path, tmp_state):
    _sweep_setup(monkeypatch, tmp_path, [C, [[2, 1], [372, 1], [372, 81], [2, 81]]])
    dev = PushDevice()
    rows = capture.sweep({"index": 0}, [40, 5], device=dev, settle_s=0, calibrate=True, usage_frames=lambda: ["u"])
    assert [r["brightness"] for r in rows] == [40, 5]
    assert all(r["corners"] == "found" and r["dip"] == 0.3 for r in rows)
    assert dev.calls[0] == (5, "manual") and dev.mode == "auto"
    assert len(dev.pushed) == 6 and dev.pushed[-1] == ["u"]  # shown first, again before each of 4 bursts, then usage back
    assert dev.activated == 5  # My Data brought to the front each time


def test_a_view_that_moved_voids_the_sweep_and_still_restores_the_clock(monkeypatch, tmp_path, tmp_state):
    _sweep_setup(monkeypatch, tmp_path, [C, [[40, 0], [410, 0], [410, 80], [40, 80]]])
    dev = PushDevice()
    with pytest.raises(SystemExit, match="sweep_view_moved.*moved 40.0 px"):
        capture.sweep({"index": 0}, [5, 40], device=dev, settle_s=0, calibrate=True, usage_frames=lambda: ["u"])
    assert dev.mode == "auto" and dev.pushed[-1] == ["u"]


def test_a_sweep_with_no_corners_found_or_given_stops_before_the_levels(monkeypatch, tmp_path, tmp_state):
    _sweep_setup(monkeypatch, tmp_path, [None])
    dev = FakeDevice()
    with pytest.raises(SystemExit, match="sweep_no_corners"):
        capture.sweep({"index": 0}, [5, 40], device=dev, settle_s=0)
    assert dev.calls == [(5, "manual"), (75, "auto")]
