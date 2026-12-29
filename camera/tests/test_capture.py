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
