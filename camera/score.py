"""Make a synthetic set, run the pipeline on it, and check the targets (design sections 1 and 3.5).

A set lives in the state folder: `camera/synth/seed<S>-n<N>/` with four parts, each holding one
JPEG and one truth JSON per image:
  find/         N images of the calibration frame (find mode: T1, T7)
  read/         N images of the screen-state mix (read mode: T2 to T6, T8)
  stress-find/  N/5 images with one or two variations past their range (reported, no target)
  stress-read/  N/5 likewise
So N is per mode, and the stress set never enters a target's count.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from lametric import state

PARTS = (("find", "find", False), ("read", "read", False), ("stress-find", "find", True), ("stress-read", "read", True))
DEFAULT_WORKERS = min(8, os.cpu_count() or 1)  # more only contend when the Mac is busy
DRIFT = 0.3  # read mode: each true corner is moved by up to this share of the local dot pitch

TARGETS = {
    "T1": "screen found, every corner within 0.5 pitch (calibration frame, fully in view)",
    "T2": "grid read: cells right, and images with every cell right",
    "T3": "exact text (text frames, whole text in view)",
    "T4": "blank or off screen reported as text or goal",
    "T5": "compare mode false matches: blank/off, and one-character near misses",
    "T6": "goal fill within 1 column",
    "T7": "cut-off screen reported partly_visible; none read with a wrong grid",
    "T8": "one read of a 1280x720 image, in ms",
}


def set_dir(seed: int, n: int) -> Path:
    return state.state_dir() / "camera" / "synth" / f"seed{seed}-n{n}"


def part_sizes(n: int) -> dict:
    return {"find": n, "read": n, "stress-find": max(1, n // 5), "stress-read": max(1, n // 5)}


def _init_worker():
    import cv2
    cv2.setNumThreads(1)


def _gen(args):
    from camera import synth
    out, seed, part, i, mode, stress = args
    return synth.write_one(Path(out), seed, part, i, mode, stress, synth.W_DEFAULT)


def generate(seed: int, n: int, workers: int | None = None) -> Path:
    """Draw the set into the state folder. Images already there (same seed and index) are kept."""
    root = set_dir(seed, n)
    jobs = []
    for part, mode, stress in PARTS:
        d = root / part
        d.mkdir(parents=True, exist_ok=True)
        for i in range(part_sizes(n)[part]):
            if not (d / f"{i:05d}.json").exists():
                jobs.append((str(d), seed, part, i, mode, stress))
    state.log("camera_synth_start", seed=seed, n=n, todo=len(jobs), dir=f"camera/synth/{root.name}")
    t = time.time()
    if jobs:
        with ProcessPoolExecutor(max_workers=workers or DEFAULT_WORKERS, initializer=_init_worker) as ex:
            for k, _ in enumerate(ex.map(_gen, jobs, chunksize=4), 1):
                if k % 500 == 0:
                    state.log("camera_synth_progress", done=k, todo=len(jobs))
    state.log("camera_synth_done", seed=seed, n=n, made=len(jobs), s=round(time.time() - t, 1))
    return root


# ---------------------------------------------------------------- per image

def _drift(truth: dict) -> np.ndarray:
    """The true corners as a saved calibration that has drifted: no point of the grid (corner or
    cell centre) moves more than DRIFT local pitches, the same way for the same image.

    Each corner gets its own random move, then all four moves are scaled down together until the
    largest move of any grid point is within DRIFT. Scaling the corners alone is not enough: a
    homography through four corners jittered on their own bends the middle of a long, thin grid,
    and 0.3 pitch at the corners was up to 0.8 pitch in the middle (docs/issues/camera-read-drift.md)."""
    import cv2
    from camera import synth
    seed, part, i = truth["seed"]
    rng = np.random.default_rng(synth.image_seed(seed, part + "-drift", i))
    H = np.array(truth["H"])
    W = truth["W"]
    true_c = np.array(truth["corners"], float)
    move = []
    for uv in synth.corners_uv(W):
        p = synth.local_pitch(H, uv)
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(0, DRIFT) * p
        move.append((r * math.cos(a), r * math.sin(a)))
    move = np.array(move)
    cu, cv_ = np.meshgrid(np.arange(W + 1, dtype=float), np.arange(9, dtype=float))
    pts = np.c_[cu.ravel(), cv_.ravel()]  # the grid's corner points: every cell's 4 corners
    true_xy = synth.apply_h(H, pts)
    du = np.where(pts[:, :1] < 1, 1.0, -1.0) * [1, 0]
    dv = np.where(pts[:, 1:] < 1, 1.0, -1.0) * [0, 1]
    pitch = (np.linalg.norm(synth.apply_h(H, pts + du) - true_xy, axis=1) +
             np.linalg.norm(synth.apply_h(H, pts + dv) - true_xy, axis=1)) / 2  # as synth.local_pitch
    src = np.array(synth.corners_uv(W), np.float32)

    def worst(k: float) -> float:
        Hd = cv2.getPerspectiveTransform(src, (true_c + k * move).astype(np.float32))
        return float((np.linalg.norm(synth.apply_h(Hd, pts) - true_xy, axis=1) / pitch).max())

    k = 1.0
    if worst(k) > DRIFT:
        lo, hi = 0.0, 1.0
        for _ in range(30):
            k = (lo + hi) / 2
            lo, hi = (k, hi) if worst(k) <= DRIFT else (lo, k)
        k = lo
    return true_c + k * move


def near_miss(text: str, visible: list[int], rng) -> str | None:
    """`text` with one fully visible character swapped for another of the same width that looks different."""
    from camera import glyphs
    font = glyphs.load()
    for k in rng.permutation(visible):
        c = text[k]
        if c == " ":
            continue
        same = [d for d in font.glyphs if d not in (c, " ") and font.glyphs[d].shape == font.glyphs[c].shape]
        if same:
            return text[:k] + str(rng.choice(same)) + text[k + 1:]
    return None


def visible_chars(text: str, offset: int, area_w: int) -> list[int]:
    from camera import glyphs
    font = glyphs.load()
    out, x = [], offset
    for k, c in enumerate(text):
        w = font.glyphs[c].shape[1]
        if x >= 0 and x + w <= area_w:
            out.append(k)
        x += w + font.spacing
    return out


def frame_candidates(frame: dict, W: int) -> np.ndarray:
    """Every way a sent frame can look in its text area: (n, 8, area width)."""
    from camera import glyphs
    font = glyphs.load()
    A = W - (glyphs.ICON_W if "icon" in frame else 0)
    if "goalData" in frame:
        g = frame["goalData"]
        text = f"{g['current']}{g.get('unit', '')}"
        fill = int(round(A * min(1, max(0, (g["current"] - g["start"]) / max(1e-9, g["end"] - g["start"])))))
    else:
        text, fill = frame["text"], None
    _, areas = glyphs.expected_areas(font.strip(text), A)
    if fill is not None:
        areas = areas.copy()
        areas[:, glyphs.ROWS - 1, :fill] = True
    return areas


def compare_read(r: dict, frames: list[dict], W: int) -> dict:
    """Compare mode on one read: is the read screen one of the sent frames?"""
    from camera import glyphs
    if r["state"] != "read":
        return {"result": "missing", "index": None}
    costs = []
    for f in frames:  # every sent frame is compared over its own text area
        x0 = glyphs.ICON_W if "icon" in f else 0
        costs.append(glyphs.compare(r["on"][:, x0:], r["conf"][:, x0:], [frame_candidates(f, W)])["cost"])
    order = np.argsort(costs)
    best = int(order[0])
    second = costs[order[1]] if len(costs) > 1 else float("inf")
    ok = costs[best] < glyphs.MATCH_LIMIT and second - costs[best] >= glyphs.MATCH_MARGIN
    return {"result": "match" if ok else "mismatch", "index": best, "cost": costs[best], "second_cost": second}


def score_one(args) -> dict:
    import cv2
    from camera import glyphs, grid, synth
    path, = args
    truth = json.loads(Path(path).with_suffix(".json").read_text())
    img = cv2.imdecode(np.fromfile(str(Path(path).with_suffix(".jpg")), np.uint8), cv2.IMREAD_COLOR)
    W = truth["W"]
    v = truth["variations"]
    rec = {"id": f"{truth['seed'][1]}/{truth['seed'][2]:05d}", "mode": truth["mode"], "stress": truth["stress"],
           "kind_true": truth["kind"], "state_true": truth["state"], "share": truth["share_in_view"],
           "stressed": v["stressed"], "vars": _flat_vars(v, truth)}
    truth_on = np.array([[ch == "#" for ch in row] for row in truth["grid"]])
    if truth["mode"] == "find":
        from camera import find
        t = time.perf_counter()
        f = find.find_screen(img, W)
        rec["find_ms"] = (time.perf_counter() - t) * 1000
        rec["find_state"] = f["state"]
        rec["find_reason"] = f.get("reason")
        if f["state"] == "found":
            H = np.array(truth["H"])
            errs = []
            for (x, y), (tx, ty), uv in zip(f["corners"], truth["corners"], synth.corners_uv(W)):
                errs.append(math.hypot(x - tx, y - ty) / synth.local_pitch(H, uv))
            rec["corner_err"] = max(errs)
            rr = grid.read(img, f["corners"], W)
            rec["grid_wrong"] = int((rr["on"] != truth_on).sum()) if "on" in rr else None
        return rec
    corners = _drift(truth)
    r = grid.read(img, corners, W)
    rec.update(state=r["state"], kind=r["kind"], text=r.get("text"), fill=r.get("fill"), ms=r["ms"],
               gate=r.get("gate"))
    if "on" in r and truth["share_in_view"] >= 0.999:
        rec["grid_wrong"] = int((r["on"] != truth_on).sum())
    rng = np.random.default_rng(synth.image_seed(truth["seed"][0], truth["seed"][1] + "-cmp", truth["seed"][2]))
    full = truth["share_in_view"] >= 0.999
    if full and truth["kind"] in ("blank", "off"):
        sent = {"icon": "a76391", "text": str(rng.choice(synth.CORPUS))}
        rec["cmp_blank"] = compare_read(r, [sent], W)["result"]
    if full and truth["kind"] == "text":
        frame = truth["frame"]
        A = W - (glyphs.ICON_W if "icon" in frame else 0)
        rec["cmp_true"] = compare_read(r, [frame], W)["result"]
        nm = near_miss(frame["text"], visible_chars(frame["text"], truth["offset"], A), rng)
        if nm is not None:
            rec["near_miss"] = nm
            rec["cmp_near"] = compare_read(r, [{**frame, "text": nm}], W)["result"]
            rec["cmp_pair"] = compare_read(r, [frame, {**frame, "text": nm}], W)
            rec["cmp_pair"] = {"result": rec["cmp_pair"]["result"], "index": rec["cmp_pair"]["index"]}
    return rec


def _flat_vars(v: dict, truth: dict) -> dict:
    out = {k: v[k] for k in ("screen_frac", "roll_deg", "turn_deg", "tip_deg", "focus_blur", "motion_blur",
                              "lit_level", "gain", "glare_strength", "glare_area", "noise_sigma", "jpeg_quality",
                              "dot_radius", "glow_strength", "glow_sigma", "off_level")}
    out["image_w"] = v["image_size"][0]
    out["cast"] = max(abs(c) for c in v["cast"])
    out["flicker"] = max([fb["darker"] for fb in v["flicker"]], default=0.0)
    out["ppd"] = truth["variations"]["screen_frac"] * v["image_size"][0] / truth["W"]
    return out


# ---------------------------------------------------------------- targets

def _rate(k, n):
    return k / n if n else float("nan")


def targets(recs: list[dict], t8_ms: list[float]) -> dict:
    """The value of each target on the in-range records, with its count and pass or fail."""
    find = [r for r in recs if r["mode"] == "find" and not r["stress"]]
    read = [r for r in recs if r["mode"] == "read" and not r["stress"]]
    out = {}
    full = [r for r in find if r["share"] >= 0.999]
    ok = [r for r in full if r["find_state"] == "found" and r.get("corner_err", 9) < 0.5]
    out["T1"] = {"value": _rate(len(ok), len(full)), "n": len(full), "need": ">= 0.99",
                 "pass": _rate(len(ok), len(full)) >= 0.99}
    g = [r for r in read if "grid_wrong" in r]
    cells = 8 * 37 * len(g)
    wrong = sum(r["grid_wrong"] for r in g)
    allright = sum(r["grid_wrong"] == 0 for r in g)
    out["T2"] = {"value": [_rate(cells - wrong, cells), _rate(allright, len(g))], "n": len(g),
                 "need": "cells >= 0.98 and images >= 0.90",
                 "pass": _rate(cells - wrong, cells) >= 0.98 and _rate(allright, len(g)) >= 0.90}
    t3 = [r for r in read if r["kind_true"] == "text" and r["share"] >= 0.999 and r.get("text_whole_true")]
    t3ok = sum(r.get("text") == r.get("text_true") for r in t3)
    out["T3"] = {"value": _rate(t3ok, len(t3)), "n": len(t3), "need": ">= 0.95", "pass": _rate(t3ok, len(t3)) >= 0.95}
    t4 = [r for r in read if r["kind_true"] in ("blank", "off") and r["share"] >= 0.999]
    bad4 = sum(r["state"] == "read" and r["kind"] in ("text", "goal") for r in t4)
    out["T4"] = {"value": bad4, "n": len(t4), "need": "== 0", "pass": bad4 == 0}
    blank_fm = sum(r.get("cmp_blank") == "match" for r in t4)
    nm = [r for r in read if "cmp_near" in r]
    near_fm = sum(r["cmp_near"] == "match" for r in nm)
    pair = [r for r in nm if r.get("cmp_pair")]
    pair_fm = sum(r["cmp_pair"]["result"] == "match" and r["cmp_pair"]["index"] != 0 for r in pair)
    tm = [r for r in read if "cmp_true" in r]
    true_m = sum(r["cmp_true"] == "match" for r in tm)
    out["T5"] = {"value": [blank_fm, _rate(near_fm, len(nm))], "n": [len(t4), len(nm)],
                 "need": "blank/off 0, near miss <= 0.01",
                 "pass": blank_fm == 0 and _rate(near_fm, len(nm)) <= 0.01,
                 "also": {"true_match_rate": _rate(true_m, len(tm)), "n_true": len(tm),
                          "pair_wrong_pick": pair_fm, "n_pair": len(pair)}}
    t6 = [r for r in read if r["kind_true"] == "goal" and r["share"] >= 0.999]
    # a goal image not read as a goal is a miss, whatever its true fill
    t6ok = sum(r.get("kind") == "goal" and r.get("fill") is not None and abs(r["fill"] - r["fill_true"]) <= 1
               for r in t6)
    out["T6"] = {"value": _rate(t6ok, len(t6)), "n": len(t6), "need": ">= 0.95", "pass": _rate(t6ok, len(t6)) >= 0.95}
    cut = [r for r in find if r["share"] < 0.999]
    pv = sum(r["find_state"] == "partly_visible" for r in cut)
    wrong_read = sum(r["find_state"] == "found" and r.get("grid_wrong", 0) > 0 for r in cut)
    out["T7"] = {"value": [_rate(pv, len(cut)), wrong_read], "n": len(cut),
                 "need": "partly_visible >= 0.95, wrong reads 0",
                 "pass": _rate(pv, len(cut)) >= 0.95 and wrong_read == 0}
    t8 = sorted(t8_ms)
    worst = t8[-1] if t8 else float("nan")
    out["T8"] = {"value": worst, "n": len(t8), "need": "< 200 (the slowest)",
                 "median": t8[len(t8) // 2] if t8 else None, "pass": bool(t8) and worst < 200}
    return out


BREAK_VARS = ["ppd", "image_w", "roll_deg", "turn_deg", "tip_deg", "focus_blur", "motion_blur", "lit_level",
              "gain", "cast", "glare_strength", "glare_area", "noise_sigma", "jpeg_quality", "flicker",
              "dot_radius", "glow_strength", "off_level"]


def breakdown(recs: list[dict], bins: int = 4) -> dict:
    """Per variation, the main rates in equal bins of its values: where is the pipeline weak."""
    out = {}
    for var in BREAK_VARS:
        vals = [r["vars"][var] for r in recs]
        if not vals:
            continue
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            continue
        edges = np.linspace(lo, hi, bins + 1)
        rows = []
        for b in range(bins):
            sel = [r for r in recs if edges[b] <= r["vars"][var] <= edges[b + 1] and (b == bins - 1 or r["vars"][var] < edges[b + 1])]
            fr = [r for r in sel if r["mode"] == "find" and r["share"] >= 0.999]
            rd = [r for r in sel if "grid_wrong" in r and r["mode"] == "read"]
            tx = [r for r in sel if r["mode"] == "read" and r["kind_true"] == "text" and r["share"] >= 0.999 and r.get("text_whole_true")]
            rows.append({"bin": [round(edges[b], 3), round(edges[b + 1], 3)],
                         "find_ok": _rate(sum(r["find_state"] == "found" and r.get("corner_err", 9) < 0.5 for r in fr), len(fr)), "n_find": len(fr),
                         "all_right": _rate(sum(r["grid_wrong"] == 0 for r in rd), len(rd)), "n_read": len(rd),
                         "text_ok": _rate(sum(r.get("text") == r.get("text_true") for r in tx), len(tx)), "n_text": len(tx)})
        out[var] = rows
    return out


def _fmt(x):
    if isinstance(x, float):
        return "nan" if math.isnan(x) else f"{x:.4f}" if x < 10 else f"{x:.1f}"
    if isinstance(x, list):
        return ", ".join(_fmt(y) for y in x)
    return str(x)


def report(t: dict, br: dict, stress: dict) -> str:
    lines = ["Target  Result                   Count     Needed                                  Pass",
             "------  -----------------------  --------  --------------------------------------  ----"]
    for k in sorted(t):
        r = t[k]
        lines.append(f"{k:<6}  {_fmt(r['value']):<23}  {_fmt(r['n']):<8}  {r['need']:<38}  {'yes' if r['pass'] else 'NO'}")
    t5 = t["T5"]["also"]
    lines.append(f"        T5 also: true frame confirmed {_fmt(t5['true_match_rate'])} of {t5['n_true']}; "
                 f"with both frames sent, the wrong one picked {t5['pair_wrong_pick']} of {t5['n_pair']}")
    lines.append(f"        T8 median {_fmt(t['T8']['median'])} ms")
    lines.append("")
    lines.append("Stress set (no target): " + ", ".join(f"{k} {_fmt(v['value'])} (n={_fmt(v['n'])})" for k, v in sorted(stress.items())
                                                       if k in ("T1", "T2", "T3", "T4", "T6", "T7")))
    lines.append("")
    lines.append("Breakdown by variation (find_ok = T1 rate, all_right = images with every cell right, text_ok = T3 rate):")
    for var, rows in br.items():
        cells = "  ".join(f"[{r['bin'][0]:g}..{r['bin'][1]:g}] {_fmt(r['find_ok'])}/{_fmt(r['all_right'])}/{_fmt(r['text_ok'])}" for r in rows)
        lines.append(f"  {var:<15} {cells}")
    return "\n".join(lines)


def run(seed: int, n: int, workers: int | None = None, t8_count: int = 50) -> tuple[dict, str]:
    """Make (or reuse) the set, score it, write summary.json beside it. Returns (summary, report)."""
    root = generate(seed, n, workers)
    paths = sorted(str(p.with_suffix("")) for part, _, _ in PARTS for p in (root / part).glob("*.json"))
    state.log("camera_score_start", seed=seed, n=n, images=len(paths))
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=workers or DEFAULT_WORKERS, initializer=_init_worker) as ex:
        recs = list(ex.map(score_one, [(p,) for p in paths], chunksize=4))
    for r, p in zip(recs, paths):
        truth = json.loads(Path(p).with_suffix(".json").read_text())
        r["text_true"], r["fill_true"], r["text_whole_true"] = truth["text"], truth["fill"], truth["text_whole"]
    state.log("camera_score_reads_done", images=len(recs), s=round(time.time() - t0, 1))
    t8 = time_reads(root, t8_count)
    tg = targets(recs, t8)
    stress = targets([{**r, "stress": False} for r in recs if r["stress"]], [])
    br = breakdown([r for r in recs if not r["stress"]])
    summary = {"seed": seed, "n": n, "targets": tg, "stress": stress, "breakdown": br,
               "records": recs}
    (root / "summary.json").write_text(json.dumps(summary, default=_json_default))
    passed = all(v["pass"] for v in tg.values())
    state.log("camera_score_done", seed=seed, n=n, passed=passed,
              failed=",".join(k for k, v in sorted(tg.items()) if not v["pass"]) or "none",
              s=round(time.time() - t0, 1))
    return summary, report(tg, br, stress)


def time_reads(root: Path, count: int) -> list[float]:
    """T8: reads of 1280x720 in-range images, one at a time in this process."""
    import cv2
    from camera import grid
    out = []
    for p in sorted((root / "read").glob("*.json")):
        truth = json.loads(p.read_text())
        if truth["variations"]["image_size"] != [1280, 720] or truth["share_in_view"] < 0.999:
            continue
        img = cv2.imdecode(np.fromfile(str(p.with_suffix(".jpg")), np.uint8), cv2.IMREAD_COLOR)
        t = time.perf_counter()
        grid.read(img, _drift(truth), truth["W"])
        out.append((time.perf_counter() - t) * 1000)
        if len(out) >= count:
            break
    return out


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o).__name__)


def failed(summary: dict) -> list[str]:
    """One line per missed target, naming it and its number, for the gate's error."""
    out = []
    for k, v in sorted(summary["targets"].items()):
        if not v["pass"]:
            out.append(f"{k} missed: {_fmt(v['value'])} (needed {v['need']}, n={_fmt(v['n'])}): {TARGETS[k]}")
    return out
