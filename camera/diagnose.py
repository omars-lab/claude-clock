"""Why the finder missed: which step lost the screen, on a scored made-up set.

`python -m camera.cli diagnose --seed S --n N` reads the set's summary.json (made by `synth`) and,
for each in-range find picture whose screen was not found with corners close, works out the first
step that went wrong, using the picture maker's truth:

  no_lattice      lattice() found no dot grid at all
  wrong_pitch     the fitted grid's cell size is off the true pitch by more than 15%
  missed_cells    the pitch is right, but fewer than half the lit cells got a peak at it
  late_step       the peaks were fine; the miss came after (the icon search, the box fit, refine)

For every lit cell it also counts the peaks _peaks() finds at the true pitch (0, 1, or more within
half a cell) and how far the nearest one sits from the cell's centre, in pitches. Each count is
split by the pixel's half-side (dot_half), so flat tops (peaks off centre, or two per cell) and
shallow valleys (cells with no peak) can be told apart.

This only reads; it changes nothing. Use a seed other than the held-out one while tuning.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HALF_BINS = [(0.38, 0.40), (0.40, 0.42), (0.42, 0.44), (0.44, 0.47)]


def _bin(x: float) -> str:
    for lo, hi in HALF_BINS:
        if lo <= x < hi:
            return f"{lo:.2f}-{min(hi, 0.46):.2f}"
    return "other"


def measure_dip(g: np.ndarray, H: np.ndarray, on: np.ndarray) -> tuple[float | None, bool, int]:
    """The dip: how much dimmer the gap between two lit side-by-side neighbours is than their
    centres, on the raw picture (g: brightest channel, 0 to 1; H: grid units to pixels; on: the
    lit cells). Returns the dip (None with no lit pair), whether the lit centres are clipped to
    white, and how many lit pairs it used. The same sampler serves made-up and real pictures."""
    from camera import synth
    W = on.shape[1]
    rr, cc = np.nonzero(on)
    pairs = [(r, c) for r, c in zip(rr, cc) if c + 1 < W and on[r, c + 1]]
    if not pairs:
        return None, False, 0
    cen = synth.apply_h(H, np.array([[c + 0.5, r + 0.5] for r, c in pairs] + [[c + 1.5, r + 0.5] for r, c in pairs]))

    def at(xy):
        xs = np.clip(np.round(xy[:, 0]).astype(int), 0, g.shape[1] - 1)
        ys = np.clip(np.round(xy[:, 1]).astype(int), 0, g.shape[0] - 1)
        return g[ys, xs]
    # The gap is only a few pixels wide on a real picture, so a single sample at its expected place
    # misses it when the corners are a little off: take the darkest point on a line across it,
    # from 0.3 to 0.7 of the way between the two centres, and the median of those over all pairs.
    steps = np.linspace(0.8, 1.2, 9)
    gap_min = np.min(np.stack([at(synth.apply_h(H, np.array([[c + t, r + 0.5] for r, c in pairs])))
                               for t in steps]), axis=0)
    c_lvl = float(np.median(at(cen)))
    clipped = c_lvl >= 0.98  # the lit centres sit at white: the camera clipped them
    dip = 1.0 - float(np.median(gap_min)) / c_lvl if c_lvl > 1e-3 else None
    return dip, clipped, len(pairs)


def real_dip(img: np.ndarray, corners: np.ndarray, W: int = 37) -> dict:
    """The dip on a real picture, from its saved corners. Which cells are lit is decided here, not by
    the grid reader (whose blank and glare checks are for reading, not measuring): the brightness at
    each cell centre, split into lit and dark by Otsu's threshold."""
    import cv2
    from camera import grid, synth
    g = img.max(axis=2).astype(np.float32) / 255.0
    H = grid.grid_h(np.asarray(corners, np.float32), W)
    rr, cc = np.mgrid[0:8, 0:W]
    xy = synth.apply_h(H, np.c_[cc.ravel() + 0.5, rr.ravel() + 0.5])
    xs = np.clip(np.round(xy[:, 0]).astype(int), 0, g.shape[1] - 1)
    ys = np.clip(np.round(xy[:, 1]).astype(int), 0, g.shape[0] - 1)
    v = (g[ys, xs] * 255).astype(np.uint8)
    thr, _ = cv2.threshold(v.reshape(1, -1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    on = (v > thr).reshape(8, W)
    lit, dark = v[on.ravel()], v[~on.ravel()]
    if not on.any() or not len(dark) or float(np.median(lit)) < 2 * float(np.median(dark)) + 10:
        raise SystemExit(f"ev=dip_no_lit_cells: no clear lit cells at those corners (lit median "
                         f"{float(np.median(lit)) if len(lit) else 0:.0f}, dark median "
                         f"{float(np.median(dark)) if len(dark) else 0:.0f}); check the corners")
    dip, clipped, n = measure_dip(g, H, on)
    return {"dip": dip, "clipped": clipped, "pairs": n, "cells_on": int(on.sum())}


def _med(xs) -> float:
    xs = [x for x in xs if x is not None]
    return float(np.median(xs)) if xs else math.nan


def _share_below(xs, t) -> float:
    xs = [x for x in xs if x is not None]
    return sum(x < t for x in xs) / len(xs) if xs else math.nan


def _one(args) -> dict:
    import cv2
    from camera import find, synth
    path, = args
    truth = json.loads(Path(path).with_suffix(".json").read_text())
    img = cv2.imdecode(np.fromfile(str(Path(path).with_suffix(".jpg")), np.uint8), cv2.IMREAD_COLOR)
    g = img.max(axis=2).astype(np.float32) / 255.0
    H = np.array(truth["H"])
    W = truth["W"]
    p_true = synth.local_pitch(H, (W / 2, 4))
    on = np.array([[ch == "#" for ch in row] for row in truth["grid"]])
    rr, cc = np.nonzero(on)
    centres = synth.apply_h(H, np.c_[cc + 0.5, rr + 0.5]) if len(rr) else np.zeros((0, 2))
    pts, _ = find._peaks(g, p_true)
    counts, offs = [], []
    for c in centres:
        d = np.linalg.norm(pts - c, axis=1) / p_true if len(pts) else np.array([])
        counts.append(int((d < 0.5).sum()))
        if len(d) and d.min() < 0.5:
            offs.append(float(d.min()))
    dip, clipped, _ = measure_dip(g, H, on)
    lat = find.lattice(g, W)
    # the fitted grid's own cell size, not lat["pitch"], which is only the search scale's rung
    p_fit = None if lat is None else synth.local_pitch(lat["H"], tuple((lat["lo"] + lat["hi"]) / 2))
    if lat is None:
        stage = "no_lattice"
    elif abs(p_fit / p_true - 1) > 0.15:
        stage = "wrong_pitch"
    elif len(counts) and sum(c >= 1 for c in counts) < 0.5 * len(counts):
        stage = "missed_cells"
    else:
        stage = "late_step"
    return {"path": path, "stage": stage, "counts": counts, "offs": offs, "dip": dip, "clipped": clipped,
            "dot_half": truth["variations"]["dot_half"], "pitch_true": p_true,
            "pitch_found": p_fit}


def run(seed: int, n: int, workers: int | None = None) -> str:
    from camera import score
    root = score.set_dir(seed, n)
    summary_path = root / "summary.json"
    if not summary_path.exists():
        raise SystemExit(f"ev=diagnose_no_summary path={summary_path} msg=\"run: python -m camera.cli synth --n {n} --seed {seed}\"")
    recs = json.loads(summary_path.read_text())["records"]
    full = [r for r in recs if r["mode"] == "find" and not r["stress"] and r["share"] >= 0.999]
    missed = [r for r in full if not (r["find_state"] == "found" and r.get("corner_err", 9) < 0.5)]
    # every in-range find picture, so the per-cell counts compare missed against found
    paths = [str(root / r["id"]) for r in full]  # an id is "<part>/<index>", the file's place in the set
    gone = [q for q in paths if not Path(q).with_suffix(".json").exists()]
    if gone:
        raise SystemExit(f"ev=diagnose_paths_missing missing={len(gone)} first={gone[0]}")
    with ProcessPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(_one, [(p,) for p in paths], chunksize=4))
    missed_ids = {r["id"] for r in missed}
    by_id = {r["id"]: x for r, x in zip(full, res)}
    lines = [f"seed {seed} n {n}: {len(full)} in-range find pictures, {len(missed)} missed "
             f"(found with corners close: {1 - len(missed) / max(1, len(full)):.3f})", ""]
    st = Counter(by_id[i]["stage"] for i in missed_ids)
    lines.append("First step that went wrong, on the missed pictures:")
    for k in ("no_lattice", "wrong_pitch", "missed_cells", "late_step"):
        dips = [by_id[i]["dip"] for i in missed_ids if by_id[i]["stage"] == k]
        lines.append(f"  {k:13s} {st.get(k, 0):3d}   median dip {_med(dips):.3f}")
    ratios = sorted(by_id[i]["pitch_found"] / by_id[i]["pitch_true"] for i in missed_ids
                    if by_id[i]["stage"] == "wrong_pitch")
    if ratios:
        lines.append("  wrong pitch, found / true: " + " ".join(f"{x:.2f}" for x in ratios))
    lines += ["", "Found with corners close, by dip between lit neighbours (all in-range pictures):"]
    for lo, hi in ((0.0, 0.05), (0.05, 0.1), (0.1, 0.2), (0.2, 9.0)):
        ids = [i for i, x in by_id.items() if x["dip"] is not None and lo <= x["dip"] < hi]
        ok = sum(i not in missed_ids for i in ids)
        lines.append(f"  dip {lo:.2f} to {'up' if hi > 1 else f'{hi:.2f}'}: {ok}/{len(ids)} found"
                     f" ({ok / max(1, len(ids)):.2f}), lit centres clipped to white in {sum(by_id[i]['clipped'] for i in ids)}")
    turn = {r["id"]: r["vars"]["turn_deg"] for r in full}
    for name, keep in (("turned right (turn > 0)", lambda t: t > 0), ("turned left (turn <= 0)", lambda t: t <= 0)):
        ids = [i for i in by_id if keep(turn[i])]
        miss = [i for i in ids if i in missed_ids]
        lines.append(f"  {name}: {len(miss)}/{len(ids)} missed, median dip of the misses {_med([by_id[i]['dip'] for i in miss]):.3f}")
        for lo, hi in ((0.0, 0.05), (0.05, 0.2), (0.2, 9.0)):
            band = [i for i in ids if by_id[i]["dip"] is not None and lo <= by_id[i]["dip"] < hi]
            lines.append(f"    dip {lo:.2f} to {'up' if hi > 1 else f'{hi:.2f}'}: "
                         f"{sum(i in missed_ids for i in band)}/{len(band)} missed")
    lines += ["", "Peaks at the true pitch, per lit cell, by pixel half-side (missed / found pictures):",
              "  half-side    pictures  no peak  one peak  two or more  median offset (pitches)  median dip  dip < 0.2"]
    for which, keep in (("missed", True), ("found", False)):
        groups = defaultdict(list)
        for i, x in by_id.items():
            if (i in missed_ids) == keep:
                groups[_bin(x["dot_half"])].append(x)
        for b in sorted(groups):
            xs = groups[b]
            cnt = [c for x in xs for c in x["counts"]]
            offs = [o for x in xs for o in x["offs"]]
            tot = max(1, len(cnt))
            lines.append(f"  {b} {which:6s} {len(xs):4d}   {sum(c == 0 for c in cnt) / tot:6.3f}   "
                         f"{sum(c == 1 for c in cnt) / tot:6.3f}    {sum(c >= 2 for c in cnt) / tot:6.3f}       "
                         f"{(float(np.median(offs)) if offs else math.nan):.3f}                   "
                         f"{_med([x['dip'] for x in xs]):.3f}       {_share_below([x['dip'] for x in xs], 0.2):.3f}")
    return "\n".join(lines)
