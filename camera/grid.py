"""Warp the screen to a straight grid and read each cell (design section 2, steps 3 to 6).

`read(image, corners)` is the whole read: warp, line up with the dots, the contrast gate, on or off
with a confidence per cell, colour, the icon split, the goal bar and the open text read. The
corners are the grid's outer corners (0, 0), (W, 0), (W, 8), (0, 8) in image pixels, as a saved
calibration holds them.

One step is added to the design's pipeline: after the first warp, the read measures where the lit
dots really are and shifts the sample points by up to `MAX_SHIFT` of a cell (an affine fit). A
saved calibration that has drifted by a fraction of a dot would otherwise sample the dots' edges.
The shift is used for this read only; the saved corners never move (design section 5).
"""
from __future__ import annotations

import math
import time

import cv2
import numpy as np

from camera import glyphs

PX = 10  # warped pixels per cell
SAMPLE_SIGMA = 0.18  # the cell sample: a Gaussian weight this many cells wide, cut at 0.4 cell
MAX_SHIFT = 0.45  # the most the per-read alignment may move a sample point, in cells
ALIGN_ROUNDS = 3

# The contrast gate (design 2.4). Values are on the 0..1 scale of the max colour channel.
GATE_FLOOR = 0.035  # on cells must be this much over the background
GATE_SPREAD = 7.0  # ... and this many times the spread of the off cells
GATE_RATIO = 0.08  # ... and this share of the "on" level saved at calibration, when there is one
GATE_MIN_ON = 3

# On or off (design 2.5), in two backgrounds. The "opened" background takes a lower envelope of
# the gap points, so glow and blur from lit dots do not lift it; but it also shaves the top off a
# small glare spot, which then reads as lit. The "raw" background is each cell's own 4 corners: it
# follows glare, which lights the gaps as much as the dots, but glow lifts it inside solid runs.
GLARE_RATIO = 0.65  # raw separation under this share of the opened one: the contrast is glare
DOT_MIN = 0.25  # a lit cell must also stand over its own corners by this share of the raw separation
SECOND_GROUP = 0.2  # a dimmer lit group (a colour, a flicker band) under the first threshold is
# taken as lit when it passes the gate on its own and is at least this share of the separation
# The blur model (see blur_model), measured on each read.
BLUR_SHARE = 0.65  # a cell comes back when it stands over its corners by this share of what a kept
#                    cell with as many lit neighbours does
BLUR_FLOOR = 0.1  # ... where that is taken as at least this share of the cell's contrast
RESCUE_SHARE = 0.25  # a cell under the threshold must also reach this share of a kept cell's contrast

OTHER_COST = 1.5  # an open read that costs more than this is another app's look, not our text

NAMED = {"W": (1, 1, 1), "R": (1, 0.15, 0.15), "O": (1, 0.5, 0.2), "Y": (1, 0.9, 0.2),
         "G": (0.2, 0.8, 0.3), "C": (0.1, 0.8, 0.9), "B": (0.15, 0.4, 1), "P": (0.6, 0.2, 0.8)}


def grid_h(corners: np.ndarray, W: int) -> np.ndarray:
    """The homography from grid units to image pixels, from the 4 outer corners."""
    src = np.array([[0, 0], [W, 0], [W, 8], [0, 8]], np.float32)
    return cv2.getPerspectiveTransform(src, np.asarray(corners, np.float32))


def _affine_h(A: np.ndarray) -> np.ndarray:
    return np.vstack([A, [0, 0, 1]])


def warp(img: np.ndarray, H: np.ndarray, W: int, px: int = PX, rows: int = 8) -> np.ndarray:
    """The screen as a straight (rows px, W px) float image, 0..1, RGB order.

    A screen bigger than `px` image pixels per cell is blurred first, so the shrink does not alias."""
    h, w = img.shape[:2]
    q = cv2.perspectiveTransform(np.array([[[0, 0]], [[W, 0]], [[W, rows]], [[0, rows]]], np.float32), H).reshape(-1, 2)
    pitch = max(np.linalg.norm(q[1] - q[0]) / W, np.linalg.norm(q[3] - q[0]) / rows)
    m = int(2 + 2 * pitch)
    x0, y0 = max(0, int(q[:, 0].min()) - m), max(0, int(q[:, 1].min()) - m)
    x1, y1 = min(w, int(q[:, 0].max()) + m + 1), min(h, int(q[:, 1].max()) + m + 1)
    crop = img[y0:y1, x0:x1]
    if pitch > px:
        crop = cv2.GaussianBlur(crop, (0, 0), 0.5 * pitch / px)
    # warped pixel j is grid unit j / px, so cell c's centre (c + 0.5) is the whole pixel c*px + px/2
    to_grid = np.array([[1 / px, 0, 0], [0, 1 / px, 0], [0, 0, 1]])
    shift = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], float)
    M = shift @ H @ to_grid  # warped pixel -> crop pixel
    out = cv2.warpPerspective(crop, M, (W * px + 1, rows * px + 1), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REPLICATE)
    return out[..., ::-1].astype(np.float32) / 255.0


def _kernel(px: int = PX) -> np.ndarray:
    r = int(math.ceil(0.4 * px))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    k = np.exp(-(xx ** 2 + yy ** 2) / (2 * (SAMPLE_SIGMA * px) ** 2))
    k[(xx ** 2 + yy ** 2) > (0.4 * px) ** 2] = 0
    return k / k.sum()


def sample(warped: np.ndarray, px: int = PX) -> np.ndarray:
    """Each cell's weighted sample at its centre: (rows, W, channels)."""
    sm = cv2.filter2D(warped, -1, _kernel(px), borderType=cv2.BORDER_REPLICATE)
    c = px // 2  # the cell centre (see warp)
    return sm[c::px, c::px][:(warped.shape[0] - 1) // px, :(warped.shape[1] - 1) // px]


def _gap_kernel(px: int = PX) -> np.ndarray:
    r = int(math.ceil(0.25 * px))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    k = np.exp(-(xx ** 2 + yy ** 2) / (2 * (0.12 * px) ** 2))
    k[(xx ** 2 + yy ** 2) > (0.25 * px) ** 2] = 0
    return k / k.sum()


def gap_background(warped: np.ndarray, W: int, px: int = PX, opened: bool = True) -> np.ndarray:
    """The background under each cell, from the dark gaps between dots (the grid's corner points).

    opened: a gap next to a lit dot is lifted by its glow and blur, so the gap values get a lower
    envelope (a 3x3 grey opening over the gap points) before each cell takes the mean of its 4
    corners. Not opened: the mean of the cell's own 4 corners, which follows small glare spots."""
    sm = cv2.filter2D(warped, -1, _gap_kernel(px), borderType=cv2.BORDER_REPLICATE)
    G = sm[0::px, 0::px][:(warped.shape[0] - 1) // px + 1, :W + 1]
    if opened:
        k = np.ones((3, 3), np.uint8)
        G = cv2.dilate(cv2.erode(G, k, borderType=cv2.BORDER_REPLICATE), k, borderType=cv2.BORDER_REPLICATE)
    if G.ndim == 2 and warped.ndim == 3:
        G = G[..., None]
    return (G[:-1, :-1] + G[1:, :-1] + G[:-1, 1:] + G[1:, 1:]) / 4


def otsu(values: np.ndarray) -> float:
    """Otsu's threshold on a small set of floats."""
    v = np.sort(values.ravel())
    n = len(v)
    if n < 2 or v[-1] - v[0] < 1e-9:
        return float(v[-1]) if n else 0.0
    cs = np.cumsum(v)
    k = np.arange(1, n)
    w0, w1 = k / n, (n - k) / n
    m0 = cs[:-1] / k
    m1 = (cs[-1] - cs[:-1]) / (n - k)
    between = w0 * w1 * (m0 - m1) ** 2
    i = int(np.argmax(between))
    return float((v[i] + v[i + 1]) / 2)


def _split(d: np.ndarray) -> float:
    """Otsu's threshold, moved down while the cells under it hold a dimmer group of their own: a
    second colour, or a row in a flicker band. Otsu splits the brightest group from the rest, so a
    green icon beside white text would read as off."""
    thr = otsu(d)
    hi, lo = d[d > thr], d[d <= thr]
    if not hi.size or not lo.size:
        return thr
    sep1 = float(np.median(hi) - np.median(lo))
    for _ in range(3):
        lo = d[d <= thr]
        if lo.size < 6:
            break
        t2 = otsu(lo)
        h2, l2 = lo[lo > t2], lo[lo <= t2]
        if not h2.size or l2.size < GATE_MIN_ON:  # one dim cell is enough: the gap below it is the test
            break
        sep2 = float(np.median(h2) - np.median(l2))
        spread2 = float(1.4826 * np.median(np.abs(l2 - np.median(l2))))
        if sep2 >= GATE_FLOOR and sep2 >= GATE_SPREAD * max(spread2, 1e-3) and sep2 >= SECOND_GROUP * sep1:
            thr = t2
        else:
            break
    return thr


def _raw_sep(d_raw: np.ndarray) -> float:
    thr = otsu(d_raw)
    on = d_raw > thr
    if not on.any() or on.all():
        return 0.0
    return float(np.median(d_raw[on]) - np.median(d_raw[~on]))


def _n4(x: np.ndarray) -> np.ndarray:
    p = np.pad(x, 1)
    return p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]


def _n8diag(x: np.ndarray) -> np.ndarray:
    p = np.pad(x, 1)
    return p[:-2, :-2] + p[:-2, 2:] + p[2:, :-2] + p[2:, 2:]


def _fit_line(n: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Slope and value at 0 of y against n, by least squares; flat at the median when n does not vary."""
    if n.size >= 6 and np.ptp(n) > 0:
        slope, at0 = np.polyfit(n, y, 1)
        return float(slope), float(at0)
    return 0.0, float(np.median(y)) if y.size else 0.0


def blur_model(d: np.ndarray, d_raw: np.ndarray, on_open: np.ndarray, kept: np.ndarray) -> tuple[np.ndarray, dict]:
    """The cells the dot test dropped, or the threshold missed, that this image's blur explains.

    Under blur a lit cell lifts its neighbours' corners with its glow. A cell inside a solid run then
    barely stands over its own corners, so the dot test drops it; and a lit cell beside a dark area
    is dimmer than one inside a run, so the one threshold misses it. The model is measured on this
    read, on the cells the dot test kept (`kept`): how a lit cell's standing over its corners
    (d_raw / d) and its contrast d fall or rise with each lit neighbour, as two straight lines.
    A dropped or missed cell with a lit neighbour comes back when it stands over its corners by
    BLUR_SHARE of what a kept cell with as many lit neighbours does; a missed one must also reach
    RESCUE_SHARE of such a cell's contrast. A cell with no lit neighbour gets nothing back: a glare
    spot is one bright cell whose corners rise with it, and the dot test's word on it stands."""
    x = kept.astype(float)
    n = _n4(x) + _n8diag(x)
    k = kept & (d > 0)
    ratio = d_raw / np.maximum(d, 1e-6)
    slope, r0 = _fit_line(n[k], ratio[k])
    slope = min(slope, 0.0)
    a1, a0 = _fit_line(n[k], d[k])
    # the line is fitted mostly on few neighbours and can run below 0 by 8
    stand = ratio >= BLUR_SHARE * np.maximum(r0 + slope * n, BLUR_FLOOR)
    level = a0 + max(a1, 0.0) * n
    back = (n > 0) & stand & ((on_open & ~kept) | (~on_open & (d >= RESCUE_SHARE * level)))
    return kept | back, {"r0": round(r0, 3), "per_neighbour": round(slope, 4), "back": int(back.sum())}


def classify_cells(v: np.ndarray, bg: np.ndarray, bg_raw: np.ndarray, on_ref: float | None = None) -> dict:
    """On or off from both backgrounds (see GLARE_RATIO and DOT_MIN) and the blur model, contrast gate first."""
    cls = classify(v, bg, on_ref, split=True)
    d_raw = v - bg_raw
    sep_raw = _raw_sep(d_raw)
    cls["gate"]["sep_raw"] = round(sep_raw, 4)
    if not cls["lit"]:
        return cls
    if sep_raw < GLARE_RATIO * cls["sep"]:
        # the opened background made the contrast: it is glare; read against the raw one alone
        raw = classify(v, bg_raw, on_ref, split=True)
        raw["gate"] = {**raw["gate"], "glare": True, "sep_open": cls["gate"]["sep"]}
        return raw
    on = cls["on"] & (d_raw > DOT_MIN * sep_raw)
    on, cls["gate"]["blur"] = blur_model(cls["d"], d_raw, cls["on"], on)
    if on.sum() < GATE_MIN_ON:
        return {**cls, "lit": False, "on": np.zeros_like(on), "conf": np.ones(on.shape)}
    cls["on"] = on
    return cls


def classify(v: np.ndarray, bg: np.ndarray, on_ref: float | None = None, split: bool = False) -> dict:
    """On or off for each cell from its value (8, W) over its background, contrast gate first."""
    d = v - bg
    thr = _split(d) if split else otsu(d)
    on = d > thr
    off_vals = d[~on]
    on_vals = d[on]
    off_med = float(np.median(off_vals)) if off_vals.size else 0.0
    spread = float(1.4826 * np.median(np.abs(off_vals - off_med))) if off_vals.size else 1.0
    on_level = float(np.median(on_vals)) if on_vals.size else 0.0
    sep = on_level - off_med
    gate = {"sep": round(sep, 4), "spread": round(spread, 4), "n_on": int(on.sum())}
    lit = (sep >= GATE_FLOOR and sep >= GATE_SPREAD * max(spread, 1e-3) and on.sum() >= GATE_MIN_ON
           and (on_ref is None or sep >= GATE_RATIO * on_ref))
    if not lit:
        return {"lit": False, "on": np.zeros_like(on), "conf": np.ones(on.shape), "gate": gate, "d": d}
    conf = np.clip(np.abs(d - thr) / max(1e-6, 0.5 * sep), 0, 1)
    return {"lit": True, "on": on, "conf": conf, "gate": gate, "d": d, "thr": thr, "sep": sep}


def align(img, H, W, rounds: int = ALIGN_ROUNDS):
    """Shift the sample points onto the lit dots: an affine fit of the dots' centroid offsets."""
    A = np.eye(3)
    info = {"shift": 0.0, "resid": None, "n": 0}
    for _ in range(rounds):
        Hc = H @ A
        wp = warp(img, Hc, W)
        g = wp.max(axis=2)
        v = sample(g)
        cls = classify(v, gap_background(g, W))
        if not cls["lit"]:
            break
        on = cls["on"]
        rr, cc = np.nonzero(on)
        if len(rr) < 3:
            break
        offs, pts, wts = [], [], []
        h = PX // 2
        for r, c in zip(rr, cc):
            cy, cx = r * PX + h, c * PX + h
            ya, yb = max(0, cy - h), min(g.shape[0], cy + h + 1)
            xa, xb = max(0, cx - h), min(g.shape[1], cx + h + 1)
            win = g[ya:yb, xa:xb]
            win = np.clip(win - win.min(), 0, None) ** 2
            s = win.sum()
            if s <= 0:
                continue
            ys, xs = np.mgrid[ya:yb, xa:xb]
            offs.append(((xs * win).sum() / s - cx, (ys * win).sum() / s - cy))
            pts.append((c + 0.5, r + 0.5))
            wts.append(cls["conf"][r, c])
        if len(offs) < 3:
            break
        offs = np.array(offs) / PX  # in cells
        pts = np.array(pts)
        wts = np.array(wts) + 1e-3
        spread_c = np.ptp(pts[:, 0])
        spread_r = np.ptp(pts[:, 1])
        X = np.c_[np.ones(len(pts)), pts[:, 0] if spread_c >= 4 else np.zeros(len(pts)),
                  pts[:, 1] if spread_r >= 3 else np.zeros(len(pts))]
        sw = np.sqrt(wts)[:, None]
        coef_x = np.linalg.lstsq(X * sw, offs[:, 0] * sw[:, 0], rcond=None)[0]
        coef_y = np.linalg.lstsq(X * sw, offs[:, 1] * sw[:, 0], rcond=None)[0]
        # the correction maps grid units u to u + d(u)
        D = np.array([[1 + coef_x[1], coef_x[2], coef_x[0]], [coef_y[1], 1 + coef_y[2], coef_y[0]], [0, 0, 1]])
        A2 = A @ D
        # bound: no sample point moves more than MAX_SHIFT cells from where the corners put it
        corners = np.array([[0.5, 0.5, 1], [W - 0.5, 0.5, 1], [W - 0.5, 7.5, 1], [0.5, 7.5, 1]]).T
        moved = np.abs((A2 @ corners)[:2] - corners[:2]).max()
        if moved > MAX_SHIFT:
            A2 = A + (A2 - A) * (MAX_SHIFT / moved) * 0.999
        step = np.abs((A2 @ corners)[:2] - (A @ corners)[:2]).max()
        A = A2
        resid = offs - (X @ np.c_[coef_x, coef_y])
        info = {"shift": float(np.abs((A @ corners)[:2] - corners[:2]).max()),
                "resid": float(np.sqrt((resid ** 2).sum(axis=1)).mean()), "n": len(offs)}
        if step < 0.02:
            break
    return H @ A, info


def colours(rgb_d: np.ndarray, on: np.ndarray, text_mask: np.ndarray) -> np.ndarray:
    """White-balanced cell colours, scaled so each cell's brightest channel is 1.

    The text dots are white (design 2.4), so their mean colour is the camera's cast."""
    ref = rgb_d[on & text_mask]
    gains = np.ones(3)
    if len(ref) >= 3:
        m = np.clip(ref.mean(axis=0), 1e-4, None)
        gains = m.mean() / m
    c = np.clip(rgb_d * gains, 0, None)
    return c / np.clip(c.max(axis=2, keepdims=True), 1e-6, None)


def name_colour(c) -> str:
    return min(NAMED, key=lambda k: float(np.sum((np.array(NAMED[k]) - c) ** 2)))


def grid_text(on: np.ndarray, names: np.ndarray | None = None, icon: bool = True) -> list[str]:
    """The text picture (design 4): '#' on, '.' off, a bar after the icon area, the icon's colour letter."""
    rows = []
    for r in range(on.shape[0]):
        cells = ["#" if x else "." for x in on[r]]
        if names is not None:
            for c in range(min(glyphs.ICON_W, on.shape[1])):
                if on[r, c] and icon:
                    cells[c] = names[r][c]
        if icon:
            rows.append("".join(cells[:glyphs.ICON_W]) + " | " + "".join(cells[glyphs.ICON_W:]))
        else:
            rows.append("".join(cells))
    return rows


READ_INSET = 0.1  # a read needs the grid inside the image only this far in from its outer corners:
# the outer dots' centres are 0.5 cell in, and their sample reaches 0.4 cell out from the centre


def in_view(corners, shape, W: int | None = None, inset: float = 0.0) -> bool:
    """Whether the grid's outer corners (inset=0) or the grid shrunk by `inset` cells is in the image."""
    h, w = shape[:2]
    c = np.asarray(corners, float)
    if inset:
        q = np.array([[inset, inset], [W - inset, inset], [W - inset, 8 - inset], [inset, 8 - inset]], float)
        c = cv2.perspectiveTransform(q.reshape(-1, 1, 2), grid_h(c, W)).reshape(-1, 2)
    return bool((c[:, 0] >= -0.5).all() and (c[:, 0] <= w - 0.5).all() and (c[:, 1] >= -0.5).all() and (c[:, 1] <= h - 0.5).all())


def read(img: np.ndarray, corners, W: int = 37, on_ref: float | None = None,
         font: glyphs.Font | None = None) -> dict:
    """One read of one image (BGR uint8) from saved corners. See the module docstring."""
    t0 = time.perf_counter()
    font = font or glyphs.load()
    corners = np.asarray(corners, float)
    out = {"state": None, "kind": None, "text": None, "fill": None}
    if not in_view(corners, img.shape, W, READ_INSET):
        out.update(state="partly_visible", ms=(time.perf_counter() - t0) * 1000)
        return out
    H0 = grid_h(corners, W)
    H, al = align(img, H0, W)
    wp = warp(img, H, W)
    rgb = sample(wp)  # (8, W, 3)
    v = rgb.max(axis=2)
    gw = wp.max(axis=2)
    cls = classify_cells(v, gap_background(gw, W), gap_background(gw, W, opened=False), on_ref)
    out["gate"] = cls["gate"]
    out["align"] = al
    if not cls["lit"]:
        out.update(state="blank", on=cls["on"], conf=cls["conf"], grid=grid_text(cls["on"], icon=False),
                   cells_on=0, ms=(time.perf_counter() - t0) * 1000)
        return out
    on, conf = cls["on"], cls["conf"]
    bg_rgb = gap_background(wp, W)
    rgb_d = np.clip(rgb - bg_rgb, 0, None)
    # the icon split: compare reading the text from column 8 against from column 0
    text_full = open_text(on, conf, 0, font)
    text_icon = open_text(on, conf, glyphs.ICON_W, font)
    icon_cells = on[:, :glyphs.ICON_W]
    mask_icon = np.zeros_like(on)
    mask_icon[:, glyphs.ICON_W:] = True
    col = colours(rgb_d, on, mask_icon)
    sat = 1 - col.min(axis=2)
    coloured = icon_cells.any() and float(np.median(sat[:, :glyphs.ICON_W][icon_cells])) > 0.45
    has_icon = bool(icon_cells.any() and (coloured or text_icon["cost"] + 0.5 < text_full["cost"]))
    t = text_icon if has_icon else text_full
    names = np.array([[name_colour(col[r, c]) for c in range(W)] for r in range(8)])
    main = []
    if has_icon:
        letters = [names[r][c] for r in range(8) for c in range(glyphs.ICON_W) if on[r, c]]
        main = sorted(set(letters), key=lambda k: -letters.count(k))[:3]
    kind = t["kind"]
    out.update(state="read", kind=kind, text=t["text"] if kind in ("text", "goal") else None,
               text_cost=round(t["cost"], 3), cut_left=t["cut_left"], cut_right=t["cut_right"],
               fill=t["fill"], area_x0=t["x0"], on=on, conf=conf,
               icon={"present": has_icon, "colours": main},
               grid=grid_text(on, names, has_icon), cells_on=int(on.sum()),
               ms=(time.perf_counter() - t0) * 1000)
    return out


def open_text(on, conf, x0, font) -> dict:
    """The text area from column x0: the goal bar first (assumed look, design 3.1), then the text."""
    a_on, a_conf = on[:, x0:].copy(), conf[:, x0:]
    bottom = a_on[glyphs.ROWS - 1]
    fill = None
    run = int(np.argmin(bottom)) if not bottom.all() else len(bottom)
    if run > 0 and not bottom[run:].any() and not a_on[glyphs.ROWS - 2].any():
        fill = run
        a_on[glyphs.ROWS - 1] = False
    r = glyphs.open_read(a_on, a_conf, font)
    kind = "goal" if fill is not None else "text"
    if r["cost"] > OTHER_COST or not r["text"].strip():
        # no whole glyph read: a sliver at an edge, or a bar alone, is as likely glare (T4); a goal shows its number
        kind = "other"
    return {**r, "fill": fill, "kind": kind, "x0": x0}
