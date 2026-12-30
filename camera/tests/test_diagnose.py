"""The finder diagnosis reads one picture's truth and measures what the finder had to work with."""
import json

import pytest

from camera import diagnose, synth


def _picture(tmp_path, name, **changes):
    v = {k: (list(x) if isinstance(x, list) else x) for k, x in synth.CLEAN.items()}
    v.update(changes)
    jpg, truth = synth.make_one(31, "diagnose", 0, "find", False, variations=v)
    stem = tmp_path / name
    stem.with_suffix(".jpg").write_bytes(jpg)
    stem.with_suffix(".json").write_text(json.dumps(truth))
    return str(stem), truth


def test_a_clean_picture_shows_a_real_dip_and_a_peak_on_most_lit_cells(tmp_path):
    path, truth = _picture(tmp_path, "clean")
    r = diagnose._one((path,))
    lit = sum(row.count("#") for row in truth["grid"])
    assert len(r["counts"]) == lit
    assert sum(c >= 1 for c in r["counts"]) > 0.8 * lit
    assert r["dip"] > 0.2  # the real clock showed 20 to 30% between lit neighbours
    assert r["stage"] == "late_step"  # nothing went wrong before the late steps


def test_heavy_blur_on_a_thin_gap_takes_the_dip_away(tmp_path):
    sharp, _ = _picture(tmp_path, "sharp", dot_half=0.46)
    blurred, _ = _picture(tmp_path, "blurred", dot_half=0.46, focus_blur=0.35)
    d_sharp = diagnose._one((sharp,))["dip"]
    d_blur = diagnose._one((blurred,))["dip"]
    assert d_blur < d_sharp
    assert d_blur < 0.2


def test_a_real_picture_dip_from_its_corners_matches_the_made_up_measure(tmp_path):
    import cv2
    import numpy as np
    path, truth = _picture(tmp_path, "real")
    img = cv2.imread(path + ".jpg")
    W = truth["W"]
    corners = synth.apply_h(np.array(truth["H"]), np.array([[0, 0], [W, 0], [W, 8], [0, 8]], float))
    r = diagnose.real_dip(img, corners, W)
    assert r["pairs"] > 0
    assert abs(r["dip"] - diagnose._one((path,))["dip"]) < 0.05


def test_corners_off_the_screen_are_refused_not_measured(tmp_path):
    import cv2
    import numpy as np
    path, truth = _picture(tmp_path, "clean")
    img = cv2.imread(path + ".jpg")
    W = truth["W"]
    corners = synth.apply_h(np.array(truth["H"]), np.array([[0, 0], [W, 0], [W, 8], [0, 8]], float))
    off = corners + [0, 3 * float(np.ptp(corners[:, 1]))]  # the same shape, well below the screen
    with pytest.raises(SystemExit, match="dip_no_lit_cells"):
        diagnose.real_dip(img, off, W)


def test_a_missing_summary_names_the_command_that_makes_it(tmp_state):
    with pytest.raises(SystemExit, match="camera.cli synth --n 7 --seed 3"):
        diagnose.run(3, 7)
