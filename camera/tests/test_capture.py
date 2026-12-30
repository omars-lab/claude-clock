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
    def __init__(self, mode="auto", level=75, fail_restore=False):
        self.calls, self.mode, self.level, self.fail_restore = [], mode, level, fail_restore

    def display(self):
        return {"brightness_mode": self.mode, "brightness": self.level}

    def set_display(self, brightness=None, mode=None):
        if self.fail_restore and (mode == "auto" or len(self.calls) > 0):
            raise OSError("clock went away")
        self.calls.append((brightness, mode))


def test_the_clock_goes_back_to_auto_even_when_the_work_fails(tmp_state):
    dev = FakeDevice()
    with pytest.raises(RuntimeError):
        with capture.clock_brightness(dev, settle_s=0) as set_level:
            set_level(20)
            raise RuntimeError("camera fell over")
    assert dev.calls == [(20, "manual"), (None, "auto")]


def test_a_manual_clock_goes_back_to_its_own_level(tmp_state):
    dev = FakeDevice(mode="manual", level=40)
    with capture.clock_brightness(dev, settle_s=0) as set_level:
        set_level(10)
    assert dev.calls == [(10, "manual"), (40, "manual")]


def test_a_failed_restore_says_how_to_put_the_clock_back(tmp_state):
    dev = FakeDevice(fail_restore=True)
    with pytest.raises(SystemExit, match='restore_failed.*mode="auto"'):
        with capture.clock_brightness(dev, settle_s=0) as set_level:
            set_level(20)



def test_the_calibration_frame_is_a_solid_icon_and_a_full_text_area():
    import base64
    (f,) = capture.calibration_frames()
    png = base64.b64decode(f["icon"].split(",", 1)[1])
    icon = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    assert icon.shape == (8, 8, 3) and icon.min() == 255
    assert set(f["text"]) == {"8"}


class PushDevice(FakeDevice):
    def __init__(self, fail_back=False):
        super().__init__()
        self.pushed, self.fail_back = [], fail_back

    def push_frames(self, frames):
        if self.fail_back and self.pushed:
            raise OSError("clock went away")
        self.pushed.append(frames)


def test_the_usage_frames_go_back_even_when_the_work_fails(tmp_state):
    dev = PushDevice()
    usage = [{"icon": "a1", "text": "70%"}]
    with pytest.raises(RuntimeError):
        with capture.calibration_shown(dev, lambda: usage, settle_s=0):
            raise RuntimeError("camera fell over")
    assert dev.pushed[0][0]["icon"].startswith("data:image/png;base64,") and dev.pushed[1] == usage


def test_failing_to_put_the_usage_frames_back_says_so(tmp_state):
    dev = PushDevice(fail_back=True)
    with pytest.raises(SystemExit, match="still shows the calibration frame"):
        with capture.calibration_shown(dev, lambda: [], settle_s=0):
            pass
