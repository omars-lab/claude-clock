"""Generator, finder, grid read, scoring gate and speed (design section 7). Synthetic images only."""
import math
import time

import cv2
import numpy as np
import pytest

from camera import find, grid, score, synth

W = 37


def decode(jpg: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)


def clean(**changes) -> dict:
    v = {k: (list(x) if isinstance(x, list) else x) for k, x in synth.CLEAN.items()}
    v.update(changes)
    return v


def corner_error(found: dict, truth: dict) -> float:
    H = np.array(truth["H"])
    return max(math.hypot(x - tx, y - ty) / synth.local_pitch(H, uv)
               for (x, y), (tx, ty), uv in zip(found["corners"], truth["corners"], synth.corners_uv(W)))


def truth_on(truth: dict) -> np.ndarray:
    return np.array([[ch == "#" for ch in row] for row in truth["grid"]])


# ---------------------------------------------------------------- generator

def test_same_seed_same_image_and_truth():
    a = synth.make_one(5, "t", 3, "read", False)
    b = synth.make_one(5, "t", 3, "read", False)
    assert a[0] == b[0]
    assert a[1] == b[1]
    c = synth.make_one(5, "t", 4, "read", False)
    assert c[0] != a[0]


def test_variations_stay_in_range():
    rng = np.random.default_rng(11)
    for _ in range(300):
        v = synth.draw_variations(rng, stress=False)
        assert v["stressed"] == []
        for name, (band, _) in synth.RANGES.items():
            if name == "image_size":
                assert v[name] in [list(s) for s in band]
            elif name == "cast":
                assert all(band[0] <= c <= band[1] for c in v[name])
            else:
                assert band[0] <= v[name] <= band[1], name


def test_stress_variations_stay_in_their_band():
    rng = np.random.default_rng(12)
    for _ in range(300):
        v = synth.draw_variations(rng, stress=True)
        assert 1 <= len(v["stressed"]) <= 2
        for name, (band, sband) in synth.RANGES.items():
            if name == "image_size":
                assert v[name] in [list(s) for s in (sband if name in v["stressed"] else band)]
            elif name == "cast":
                if name in v["stressed"]:
                    assert any(sband[0] <= abs(c) <= sband[1] for c in v[name])
            elif name in v["stressed"]:
                x = abs(v[name]) if name.endswith("_deg") else v[name]
                assert sband[0] <= x <= sband[1], name
            else:
                assert band[0] <= v[name] <= band[1], name


@pytest.mark.parametrize("cut", [0.1, 0.3])
def test_cut_off_image_flags_its_share_in_view(cut):
    _, t = synth.make_one(5, "t", 0, "find", False, variations=clean(cut_share=cut))
    assert t["state"] == "partly_visible"
    assert abs(t["share_in_view"] - (1 - cut)) < 0.03


def test_unknown_override_fails_loud():
    with pytest.raises(ValueError, match="unknown variation"):
        synth.make_one(5, "t", 0, "find", False, variations={"blurr": 1})


# ---------------------------------------------------------------- finder

EDGES = [  # one variation at the edge of its in-range band (design section 6), the rest clean
    {}, {"screen_frac": 0.15}, {"screen_frac": 0.80}, {"image_size": [1920, 1080]},
    {"roll_deg": 15.0}, {"roll_deg": -15.0}, {"turn_deg": 35.0}, {"turn_deg": -35.0},
    {"tip_deg": 25.0}, {"tip_deg": -25.0}, {"focus_blur": 0.35}, {"motion_blur": 0.25},
    {"lit_level": 0.3}, {"gain": 0.5}, {"gain": 2.0}, {"cast": [0.15, -0.15, 0.15]},
    {"glare_strength": 0.5, "glare_area": 0.4}, {"noise_sigma": 8.0}, {"jpeg_quality": 50},
]


@pytest.mark.parametrize("change", EDGES, ids=lambda c: ",".join(c) or "clean")
def test_finder_lands_corners_within_half_a_pitch(change):
    jpg, t = synth.make_one(21, "finder", 0, "find", False, variations=clean(**change))
    f = find.find_screen(decode(jpg), W)
    assert f["state"] == "found", f.get("reason")
    assert corner_error(f, t) < 0.5  # within 0.5 pitch: row 0 and column 0 are in the right place


@pytest.mark.parametrize("dc,dr", [(0.3, 0.0), (0.0, -0.3), (1.0, 0.0), (1.2, 0.2)])
def test_refine_pulls_a_slipped_or_shifted_fit_back_onto_the_screen(dc, dr):
    jpg, t = synth.make_one(21, "finder", 1, "find", False, variations=clean())
    H = np.array(t["H"])
    pitch = synth.local_pitch(H, (W / 2, 4))
    Hn, info = find.refine(decode(jpg), find._shift(H, dc, dr), W, pitch)
    assert info["kept"] == "refined", info
    box = np.array([[[0, 0]], [[W, 0]], [[W, 8]], [[0, 8]]], float)
    err = np.linalg.norm(cv2.perspectiveTransform(box, Hn) - cv2.perspectiveTransform(box, H), axis=2).max() / pitch
    assert err < 0.2, info


def test_refine_keeps_the_lattice_fit_when_the_match_gets_worse():
    jpg, t = synth.make_one(21, "finder", 1, "find", False, variations=clean())
    img = decode(jpg)
    img[:] = 0  # nothing to match: the refined fit cannot beat the lattice's
    H = np.array(t["H"])
    Hn, info = find.refine(img, H, W, synth.local_pitch(H, (W / 2, 4)))
    assert info["kept"] == "lattice", info
    assert np.allclose(Hn, H)


def test_finder_without_the_solid_icon_asks_for_the_calibration_frame():
    jpg, _ = synth.make_one(21, "finder", 0, "find", False, variations=clean(), icon=False)
    f = find.find_screen(decode(jpg), W)
    assert f["state"] == "no_calibration"
    assert "show the calibration frame" in f["reason"]


# ---------------------------------------------------------------- grid read

def test_blur_model_gives_back_a_run_cell_and_keeps_glare_off():
    # Lit cells (contrast 1 over the opened background): isolated dots, and a 3x3 solid block.
    # Blur lifts a lit cell's own corners by 0.115 for each lit neighbour, so the block's centre
    # (8 lit neighbours) barely stands over its corners and the plain dot test drops it.
    on = np.zeros((8, W), bool)
    on[1:8:2, 10:W:2] = True
    on[2:5, 1:4] = True
    v = on.astype(float)
    lift = 0.115 * (grid._n4(v) + grid._n8diag(v)) * on
    # glare: one bright cell alone, and one beside a dot, whose corners rise with it
    for r, c in [(6, 5), (0, 12)]:
        v[r, c], lift[r, c] = 1.0, 0.9
    bg = np.zeros_like(v)
    cls = grid.classify_cells(v, bg, bg + lift)
    assert cls["lit"]
    assert cls["on"][3, 2], cls["gate"]  # the block's centre is back
    assert not cls["on"][6, 5] and not cls["on"][0, 12]  # the glare cells stay off
    assert (cls["on"] == on).all()


@pytest.mark.parametrize("state", ["text", "goal", "other"])
def test_clean_read_gets_every_cell_right(state):
    for i in range(3):
        jpg, t = synth.make_one(31, "grid", i, "read", False, variations=clean(), state=state)
        r = grid.read(decode(jpg), t["corners"], W)
        assert r["state"] == "read"
        assert (r["on"] == truth_on(t)).all(), f"image {i}"
        if state == "text" and t["text_whole"]:
            assert r["text"] == t["text"]
        if state == "goal":
            assert r["kind"] == "goal" and abs(r["fill"] - t["fill"]) <= 1


@pytest.mark.parametrize("state", ["blank", "off"])
def test_blank_and_off_read_blank_at_the_top_of_glare_and_noise(state):
    worst = clean(glare_strength=0.5, glare_area=0.4, noise_sigma=8.0, gain=2.0)
    for i in range(6):
        jpg, t = synth.make_one(32, "grid", i, "read", False, variations=worst, state=state)
        r = grid.read(decode(jpg), t["corners"], W)
        assert r["state"] == "blank", f"image {i}: {r['state']} {r['kind']} gate {r.get('gate')}"


# ---------------------------------------------------------------- scoring gate and speed

def test_gate_message_names_the_target_and_its_number():
    summary = {"targets": {
        "T1": {"value": 0.9545, "n": 176, "need": ">= 0.99", "pass": False},
        "T4": {"value": 0, "n": 26, "need": "== 0", "pass": True},
    }}
    lines = score.failed(summary)
    assert len(lines) == 1
    assert lines[0].startswith("T1 missed: 0.9545 (needed >= 0.99, n=176)")


def test_one_read_takes_under_200_ms():
    jpg, t = synth.make_one(33, "speed", 0, "read", False, variations=clean(), state="text")
    img = decode(jpg)
    grid.read(img, t["corners"], W)  # the first read loads the font
    times = []
    for _ in range(5):
        t0 = time.perf_counter()
        grid.read(img, t["corners"], W)
        times.append((time.perf_counter() - t0) * 1000)
    assert sorted(times)[2] < 200, times  # the median of 5: other work on the machine adds noise


def test_a_stress_screen_that_cannot_fit_shrinks_and_keeps_its_drawn_width():
    v = {"stressed": ["roll_deg", "turn_deg"], "image_size": [1280, 720], "screen_frac": 0.77,
         "roll_deg": 20.9, "turn_deg": 48.6, "tip_deg": 19.5, "cut_share": 0.0, "cut_side": "bottom"}
    _, share = synth.camera_homography(v, W, np.random.default_rng(0))
    assert share == 1.0
    assert v["screen_frac_drawn"] == 0.77 and v["screen_frac"] < 0.77
    in_range = {**v, "stressed": [], "screen_frac": 0.77}
    in_range.pop("screen_frac_drawn")
    with pytest.raises(ValueError, match="does not fit"):
        synth.camera_homography(in_range, W, np.random.default_rng(0))
