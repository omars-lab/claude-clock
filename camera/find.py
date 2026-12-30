"""Find the screen afresh in one image of the calibration frame (design section 2, step 2).

The calibration frame is a solid, fully lit 8x8 icon with text after it. The steps:

1. Dots. At each of a range of dot pitches, smooth the image a little and keep the local peaks
   that stand clear of their surroundings. Peaks, not thresholded blobs: under blur and glow the
   dots of a solid block merge into one blob, but each dot still has its own small peak.
2. The lattice. Join peaks about one pitch apart along the two main directions. The pitch whose
   peaks form the biggest joined group wins. Number that group's dots by walking the joins, and fit
   a homography from (column, row) to image position with RANSAC, so stray bright spots drop out.
3. Grow. Add every peak that lands on a whole cell under the fit, a few columns at a time, and
   refit. The fit then reaches the dark columns too, because it follows the dot spacing.
4. The origin. Read the cells around the lattice and look for 8 neighbouring columns lit over 8
   rows: only the calibration icon fills all 8 rows (text uses 5). Its top-left dot is (0, 0).
5. The corners are where the grid's (0, 0), (W, 0), (W, 8) and (0, 8) land.

This replaces the design's coarse blob step (blur, threshold, close, minAreaRect): the peaks and
their spacing find the screen and its pitch at once; why is in docs/issues/camera-finder-peaks.md.
"""
from __future__ import annotations

import math
from collections import deque
from functools import lru_cache

import cv2
import numpy as np

from camera import glyphs, grid

PITCH_RATIO = 1.22  # between the pitches tried
MIN_PITCH = 3.5  # image pixels per dot
PEAK_SIGMA = 0.18  # smoothing before peaks, in pitches
PEAK_K = 5.0  # a peak must stand this many noise levels over its surroundings
MAX_PEAKS = 3000
EDGE_LO, EDGE_HI = 0.72, 1.32  # a join is this many pitches long
ANGLE_TOL = 22.0  # degrees off the lattice's directions a join may be
GROW_SNAP = 0.35  # a peak at the growing edge may land this far from a cell centre while growing
GROW_STEP = 2  # columns added per growth step
SNAP = 0.25  # a peak joins the grid when it lands this close to a cell centre, in cells
MIN_GROUP = 12
BLOCK_MIN = 0.1  # the block's dimmest cells over the ring, as a share of its median contrast


def _peaks(g: np.ndarray, p: float) -> tuple[np.ndarray, np.ndarray]:
    """Local peaks for dot pitch p: (positions (n, 2) in image pixels, prominence (n,))."""
    d = max(1.0, p / 6.0)
    if d > 1:
        small = cv2.resize(g, (max(8, int(round(g.shape[1] / d))), max(8, int(round(g.shape[0] / d)))),
                           interpolation=cv2.INTER_AREA)
        dx, dy = g.shape[1] / small.shape[1], g.shape[0] / small.shape[0]
    else:
        small, dx, dy = g, 1.0, 1.0
    pd = p / dx
    gs = cv2.GaussianBlur(small, (0, 0), max(0.6, PEAK_SIGMA * pd))
    k = max(3, int(round(0.7 * pd)) | 1)
    ker = np.ones((k, k), np.uint8)
    mx = cv2.dilate(gs, ker)
    kb = max(3, int(round(1.3 * pd)) | 1)
    mn = cv2.erode(gs, np.ones((kb, kb), np.uint8))
    prom = gs - mn
    hp = small - cv2.GaussianBlur(small, (0, 0), 1.0)
    noise = 1.4826 * float(np.median(np.abs(hp - np.median(hp)))) + 1e-4
    noise_s = noise / max(1.0, 2 * math.sqrt(math.pi) * max(0.6, PEAK_SIGMA * pd))
    thr = max(PEAK_K * noise_s, 0.012)
    m = (gs >= mx) & (prom > thr)
    m[:1] = m[-1:] = False
    m[:, :1] = m[:, -1:] = False
    ys, xs = np.nonzero(m)
    pr = prom[ys, xs]
    if len(pr) > MAX_PEAKS:
        keep = np.argsort(-pr)[:MAX_PEAKS]
        ys, xs, pr = ys[keep], xs[keep], pr[keep]
    # sub-pixel: a parabola through each peak and its neighbours
    c = gs[ys, xs]
    l, r = gs[ys, xs - 1], gs[ys, xs + 1]
    u, dn = gs[ys - 1, xs], gs[ys + 1, xs]
    ox = np.clip(0.5 * (l - r) / np.where(np.abs(l - 2 * c + r) > 1e-9, l - 2 * c + r, 1e-9), -0.5, 0.5)
    oy = np.clip(0.5 * (u - dn) / np.where(np.abs(u - 2 * c + dn) > 1e-9, u - 2 * c + dn, 1e-9), -0.5, 0.5)
    px = (xs + ox + 0.5) * dx - 0.5
    py = (ys + oy + 0.5) * dy - 0.5
    return np.c_[px, py], pr


def _neighbours(pts: np.ndarray, p: float, near: float = None, far: float = None) -> list[tuple[int, int]]:
    """Pairs of peaks between near and far pitches apart (default EDGE_LO, EDGE_HI; a spatial hash, cell = far p)."""
    near = EDGE_LO if near is None else near
    far = EDGE_HI if far is None else far
    if len(pts) < 2:
        return []
    cell = far * p
    k = np.floor(pts / cell).astype(np.int64)
    k -= k.min(axis=0)
    K = int(k[:, 1].max()) + 3
    key = (k[:, 0] + 1) * K + (k[:, 1] + 1)
    order = np.argsort(key, kind="stable")
    sk = key[order]
    I, J = [], []
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
            t = key + ox * K + oy
            lo = np.searchsorted(sk, t, "left")
            hi = np.searchsorted(sk, t, "right")
            cnt = hi - lo
            if cnt.sum() == 0:
                continue
            ii = np.repeat(np.arange(len(pts)), cnt)
            start = np.repeat(lo - np.concatenate([[0], np.cumsum(cnt)[:-1]]), cnt)
            jj = order[np.arange(cnt.sum()) + start]
            I.append(ii)
            J.append(jj)
    I, J = np.concatenate(I), np.concatenate(J)
    keep = J > I
    I, J = I[keep], J[keep]
    d2 = ((pts[I] - pts[J]) ** 2).sum(axis=1)
    m = (d2 >= (near * p) ** 2) & (d2 <= (far * p) ** 2)
    return list(zip(I[m].tolist(), J[m].tolist()))


def _lattice_dirs(pts, pairs) -> float | None:
    """The lattice's main direction (degrees, -45..45) from the join angles mod 90."""
    if len(pairs) < 8:
        return None
    a = np.array(pairs)
    v = pts[a[:, 1]] - pts[a[:, 0]]
    ang = np.degrees(np.arctan2(v[:, 1], v[:, 0]))
    # mean of the angle mod 90 on a circle
    t = np.radians(ang * 4)
    return float(np.degrees(math.atan2(np.sin(t).sum(), np.cos(t).sum())) / 4)


def _group(pts, pairs, theta, pairs2=()):
    """Keep joins along the lattice directions; return the biggest joined group, numbered.

    `pairs` are one-pitch joins. `pairs2` are candidate two-pitch joins: dots with one blank cell
    between them, as between two glyphs. A two-pitch join counts as a step of 2 when its length is
    close to twice the local pitch (the median one-pitch join at its two ends), so one group can
    span the icon and every glyph and be numbered by whole steps, not by extrapolating a fit."""
    if theta is None:
        return None

    def along(a):
        if len(a) == 0:
            return np.zeros((0, 2), int), np.zeros((0, 2))
        a = np.asarray(a)
        v = pts[a[:, 1]] - pts[a[:, 0]]
        ang = np.degrees(np.arctan2(v[:, 1], v[:, 0]))
        off = (ang - theta + 45) % 90 - 45
        keep = np.abs(off) < ANGLE_TOL
        return a[keep], v[keep]

    a1, v1 = along(pairs)
    adj: dict = {}
    for (i, j), e in zip(a1, v1):
        adj.setdefault(int(i), []).append((int(j), e, 1))
        adj.setdefault(int(j), []).append((int(i), -e, 1))
    local = {i: float(np.median([np.linalg.norm(e) for _, e, _ in nb])) for i, nb in adj.items()}
    a2, v2 = along(pairs2)
    for (i, j), e in zip(a2, v2):
        i, j = int(i), int(j)
        if i in local and j in local:
            ratio = np.linalg.norm(e) / ((local[i] + local[j]) / 2)
            if 1.75 <= ratio <= 2.25:
                adj[i].append((j, e, 2))
                adj[j].append((i, -e, 2))
    ux = np.array([math.cos(math.radians(theta)), math.sin(math.radians(theta))])
    uy = np.array([-ux[1], ux[0]])
    if uy[1] < 0:
        uy = -uy
    seen: dict = {}
    best = None
    for s0 in adj:
        if s0 in seen:
            continue
        coords = {s0: (0, 0)}
        q = deque([s0])
        seen[s0] = True
        while q:
            i = q.popleft()
            ci, cj = coords[i]
            for j, e, k in sorted(adj[i], key=lambda t: t[2]):  # one-pitch joins first
                if j in coords:
                    continue
                if abs(e @ ux) >= abs(e @ uy):
                    step = (k if e @ ux > 0 else -k, 0)
                else:
                    step = (0, k if e @ uy > 0 else -k)
                coords[j] = (ci + step[0], cj + step[1])
                seen[j] = True
                q.append(j)
        if best is None or len(coords) > len(best):
            best = coords
    return best


def _fit(uv: np.ndarray, xy: np.ndarray, thr: float):
    if len(uv) < 6:
        return None, None
    H, mask = cv2.findHomography(uv.astype(np.float32), xy.astype(np.float32), cv2.RANSAC, thr)
    if H is None:
        return None, None
    return H, mask.ravel().astype(bool)


def _snap(H, pts, thr=SNAP):
    """Grid coordinates (whole cells) of the peaks that land within thr of a cell centre."""
    Hi = np.linalg.inv(H)
    uv = cv2.perspectiveTransform(pts.reshape(-1, 1, 2).astype(np.float64), Hi).reshape(-1, 2) - 0.5
    r = np.round(uv)
    ok = (np.abs(uv - r) < thr).all(axis=1)
    return r.astype(int), ok


def lattice(g: np.ndarray, W: int = 37) -> dict | None:
    """Steps 1 to 3: the dot lattice in relative coordinates, or None when there is none."""
    h, w = g.shape
    best = None
    p = MIN_PITCH
    levels = []
    while p < w / 12:
        levels.append(p)
        p *= PITCH_RATIO
    cache = {}
    for p in levels:
        pts, pr = _peaks(g, p)
        cache[p] = (pts, pr)
        if len(pts) < MIN_GROUP:
            continue
        pairs = _neighbours(pts, p)
        theta = _lattice_dirs(pts, pairs)
        grp = _group(pts, pairs, theta, _neighbours(pts, p, 1.4, 2.6))
        if not grp or len(grp) < MIN_GROUP:
            continue
        # The pitch whose group a homography explains best wins: a group joined at the wrong
        # pitch (every second dot, or texture in the room) numbers its dots inconsistently.
        idx = np.array(list(grp))
        uv = np.array([grp[i] for i in idx], float) + 0.5
        H, inl = _fit(uv, pts[idx], 0.2 * p)
        if H is None:
            continue
        n_in = int(inl.sum())
        score = n_in * n_in / len(idx)  # inliers, weighed by the share of the group they are
        if n_in >= MIN_GROUP and (best is None or score > best[0]):
            best = (score, p, theta, idx, uv, H, inl)
    if best is None:
        return None
    _, p, theta, idx, uv, H, inl = best
    pts, pr = cache[p]
    # Grow over the peaks of this pitch and its neighbours: only peaks about as strong as the
    # group's, and only while the whole stays within W columns and 8 rows (one screen).
    k = levels.index(p)
    allp = np.vstack([cache[q][0] for q in levels[max(0, k - 1):k + 2]])
    allpr = np.concatenate([cache[q][1] for q in levels[max(0, k - 1):k + 2]])
    strong = allpr >= 0.25 * float(np.median(pr[idx]))
    lo, hi = uv[inl].min(axis=0), uv[inl].max(axis=0)
    span = np.array([W, 8], float)
    for _ in range(60):
        cells, ok = _snap(H, allp, GROW_SNAP)
        c = cells + 0.5
        near = ok & strong & (c >= np.maximum(lo - [GROW_STEP, 1], hi - span + 1)).all(axis=1) & \
            (c <= np.minimum(hi + [GROW_STEP, 1], lo + span - 1)).all(axis=1)
        H2, inl2 = _fit(c[near], allp[near], 0.25 * p)
        if H2 is None:
            break
        H = H2
        nlo, nhi = c[near][inl2].min(axis=0), c[near][inl2].max(axis=0)
        if (nlo >= lo).all() and (nhi <= hi).all():
            break
        lo, hi = np.minimum(lo, nlo), np.maximum(hi, nhi)
    cells, ok = _snap(H, allp)
    c = cells + 0.5
    ok &= strong & (c >= lo).all(axis=1) & (c <= hi).all(axis=1)
    # one peak per cell: keep the one nearest its cell centre
    used = {}
    pred = cv2.perspectiveTransform(c.reshape(-1, 1, 2).astype(np.float64), H).reshape(-1, 2)
    err = np.linalg.norm(pred - allp, axis=1)
    for i in np.nonzero(ok)[0]:
        key = tuple(cells[i])
        if key not in used or err[i] < err[used[key]]:
            used[key] = i
    sel = np.array(list(used.values()))
    return {"H": H, "pitch": p, "theta": theta, "cells": cells[sel], "pts": allp[sel], "lo": lo, "hi": hi,
            "all_pts": allp[strong]}


RING_OUT = 0.3  # the ring is sampled this far outside the grid's edge, in pitches: inside the body
RING_MIN = 10  # ring points that must be in the image
BLOCK_LIT = 0.1  # the block's dimmest cells must reach this share of the dots' level over the ring:
# the face between dots is a little brighter than the body, so standing clear of the ring is not enough


def _sample_at(gs: np.ndarray, H: np.ndarray, uv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Values of the smoothed image at grid points uv (..., 2), and whether each is in the image."""
    shp = uv.shape[:-1]
    xy = cv2.perspectiveTransform(uv.reshape(-1, 1, 2).astype(np.float64), H).reshape(-1, 2).astype(np.float32)
    h, w = gs.shape
    ok = (xy[:, 0] >= 0) & (xy[:, 0] <= w - 1) & (xy[:, 1] >= 0) & (xy[:, 1] <= h - 1)
    val = cv2.remap(gs, xy[:, 0].reshape(-1, 1), xy[:, 1].reshape(-1, 1), cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REPLICATE).ravel()
    return val.reshape(shp), ok.reshape(shp)


def _block_origin(img, lat, W) -> tuple[int, int] | None:
    """Step 4: the top-left cell of the solid 8x8 icon, or None.

    For each place the icon could be, compare its 64 cells with a ring of points just outside
    it: RING_OUT of a pitch above its top row, below its bottom row and left of its left column.
    Those lie on the clock's body, which is dark, so the ring is dark; a plane through the ring
    takes out smooth glare. The icon's place is where even its dimmest cells stand clear of the
    ring. No cell-by-cell on or off is needed, which blur, glow and a clipped exposure make unsure
    inside a solid block (a saturated block has no dot peaks inside at all)."""
    g = img.max(axis=2).astype(np.float32) / 255.0
    gs = cv2.GaussianBlur(g, (0, 0), max(0.5, 0.1 * lat["pitch"]))
    c0, r0 = lat["cells"].min(axis=0)
    c1, r1 = lat["cells"].max(axis=0)
    # every place the icon could start: stray peaks may stretch the lattice past the screen
    cl, cr = int(c0) - 9, int(c1) + 1
    rt, rb = int(r0) - 8, int(r1) + 1
    cols = np.arange(cl, cr + 1)
    rows = np.arange(rt, rb + 8 + 1)
    U, V = np.meshgrid(cols.astype(float), rows.astype(float))
    S, S_ok = _sample_at(gs, lat["H"], np.dstack([U + 0.5, V + 0.5]))  # cell centres
    # the lit dots: a high share, since a clean image also shows the unlit dots as peaks
    dot_level = float(np.percentile(_sample_at(gs, lat["H"], lat["cells"][None] + 0.5)[0], 90))
    T, T_ok = _sample_at(gs, lat["H"], np.dstack([U + 0.5, V - RING_OUT]))  # just above each cell
    B, B_ok = _sample_at(gs, lat["H"], np.dstack([U + 0.5, V + 1 + RING_OUT]))  # just below
    L, L_ok = _sample_at(gs, lat["H"], np.dstack([U - RING_OUT, V + 0.5]))  # just left
    TL, TL_ok = _sample_at(gs, lat["H"], np.dstack([U - RING_OUT, V - RING_OUT]))  # the corners
    BL, BL_ok = _sample_at(gs, lat["H"], np.dstack([U - RING_OUT, V + 1 + RING_OUT]))
    # ring point offsets (row, col, which) relative to the block's top-left cell, and their (u, v)
    ring = [(0, i, "T") for i in range(8)] + [(7, i, "B") for i in range(8)] + [(j, 0, "L") for j in range(8)] + \
        [(0, 0, "TL"), (7, 0, "BL")]
    src = {"T": (T, T_ok), "B": (B, B_ok), "L": (L, L_ok), "TL": (TL, TL_ok), "BL": (BL, BL_ok)}
    ruv = np.array([(i + 0.5 if k in "TB" else -RING_OUT,
                     -RING_OUT if k in ("T", "TL") else 8 + RING_OUT if k in ("B", "BL") else j + 0.5)
                    for j, i, k in ring])
    br, bc = np.mgrid[0:8, 0:8]
    Xb = np.c_[np.ones(64), bc.ravel() + 0.5, br.ravel() + 0.5]
    best = None
    for r in range(0, len(rows) - 8):
        for c in range(0, len(cols) - 8):
            if not S_ok[r:r + 8, c:c + 8].all():
                continue
            vals, oks = [], []
            for j, i, k in ring:
                arr, ok = src[k]
                vals.append(arr[r + j, c + i])
                oks.append(ok[r + j, c + i])
            oks = np.array(oks)
            if oks.sum() < RING_MIN:
                continue
            rv = np.array(vals)[oks]
            X = np.c_[np.ones(oks.sum()), ruv[oks]]
            coef = np.linalg.lstsq(X, rv, rcond=None)[0]
            resid = rv - X @ coef
            blk = S[r:r + 8, c:c + 8].ravel() - Xb @ coef
            med = float(np.median(blk))
            if med <= 0.02:
                continue
            low = float(np.percentile(blk, 5))
            if low < BLOCK_LIT * (dot_level - float(np.median(rv))):
                continue  # some of the block's cells are not lit: not the solid icon
            score = (low - float(np.percentile(np.abs(resid), 90))) / med
            if best is None or score > best[0]:
                best = (score, cols[c], rows[r])
    if best is None or best[0] < BLOCK_MIN:
        return None
    return int(best[1]), int(best[2])


def _can_fit(lat, W, w, h) -> bool:
    """Whether some W x 8 place that holds every lattice cell lies wholly inside the image. If none
    does, the screen runs off the image, even when no lit dot is near the edge (a cut through dark
    rows or columns)."""
    c0, r0 = lat["cells"].min(axis=0).astype(int)
    c1, r1 = lat["cells"].max(axis=0).astype(int)
    box = np.array([[0, 0], [W, 0], [W, 8], [0, 8]], float)
    for r in range(r1 - 7, r0 + 1):
        for c in range(c1 - W + 1, c0 + 1):
            q = cv2.perspectiveTransform((box + [c, r]).reshape(-1, 1, 2), lat["H"]).reshape(-1, 2)
            if (q[:, 0] >= -0.5).all() and (q[:, 0] <= w - 0.5).all() and (q[:, 1] >= -0.5).all() and (q[:, 1] <= h - 0.5).all():
                return True
    return False


ECC_PX = 8  # template pixels per cell
ECC_MARGIN = 1  # cells around the screen in the template
ECC_MASK_OUT = 0.35  # cells outside the grid's edge that the match uses: the edge dots' glow, not the
#                      body's rim, which can catch the light and pull the fit outwards
ECC_SIGMAS = (0.25, 0.35, 0.5, 0.7)  # a template dot's spread, in cells: the one that matches the image's blur is used
ECC_ITERS = 60
ECC_EPS = 1e-5
ECC_GAUSS = 5  # ECC's own smoothing of both images, in template pixels
ECC_MAX_MOVE = 5.0  # pitches a corner may move in the refinement: an extrapolated lattice can be off by 4; more is a wrong match
ECC_HIGHPASS = 1.5  # cells: smooth light this wide or wider (glare, the face's glow) is taken out of both
ECC_SHIFTS = (-1, 0, 1)  # whole-cell slips of the origin tried before the fine fit


@lru_cache(maxsize=16)
def _cal_template(W: int, placement: str, sigma: float, px: int = ECC_PX, m: int = ECC_MARGIN) -> np.ndarray:
    """The calibration frame as the camera would see it, rectified: a dot of light on each lit cell
    (the solid 8x8 icon, then the row of 8s at `placement`), on dark, with `m` cells of the dark
    body around it. Pixel x is grid unit x / px - m, as in grid.warp."""
    from camera import synth  # the frame's layout has one home: the generator draws it the same way
    font = glyphs.load()
    text = synth.calibration_text(font, W - glyphs.ICON_W)
    on = synth.frame_grid({"icon": "calibration", "text": text}, W, font, placement, ["#" * 8] * 8)["on"]
    t = np.zeros(((8 + 2 * m) * px, (W + 2 * m) * px), np.float32)
    rr, cc = np.nonzero(on)
    t[(rr + m) * px + px // 2, (cc + m) * px + px // 2] = 1.0
    t = cv2.GaussianBlur(t, (0, 0), sigma * px)
    return _highpass(t / t.max(), px)


def _highpass(x: np.ndarray, px: int = ECC_PX) -> np.ndarray:
    return x - cv2.GaussianBlur(x, (0, 0), ECC_HIGHPASS * px, borderType=cv2.BORDER_REPLICATE)


@lru_cache(maxsize=4)
def _cal_mask(W: int, px: int = ECC_PX, m: int = ECC_MARGIN, out: float = ECC_MASK_OUT) -> np.ndarray:
    """The template pixels the match uses: the grid and ECC_MASK_OUT cells around it."""
    mask = np.zeros(((8 + 2 * m) * px, (W + 2 * m) * px), np.uint8)
    a, b = int(round((m - out) * px)), int(round(out * px))
    mask[a:(8 + m) * px + b, a:(W + m) * px + b] = 1
    return mask


def _to_grid(px: int = ECC_PX, m: int = ECC_MARGIN) -> np.ndarray:
    """Template pixel -> grid unit."""
    return np.array([[1 / px, 0, -m], [0, 1 / px, -m], [0, 0, 1]], float)


def _rectify(gs: np.ndarray, H: np.ndarray, shape) -> np.ndarray:
    """The image seen through H (grid unit -> image pixel) at the template's size."""
    Hs = H @ _to_grid()
    return _highpass(cv2.warpPerspective(gs, Hs, (shape[1], shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                         borderMode=cv2.BORDER_REPLICATE))


def _corr(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    """Zero-mean normalised correlation over the mask, as ECC scores a match."""
    k = mask > 0
    a, b = a[k], b[k]
    a = a - a.mean()
    b = b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else 0.0


def _shift(H: np.ndarray, dc: float, dr: float) -> np.ndarray:
    return H @ np.array([[1, 0, dc], [0, 1, dr], [0, 0, 1]], float)


def refine(img: np.ndarray, H: np.ndarray, W: int, pitch: float) -> tuple[np.ndarray, dict]:
    """Step 6: fit the whole calibration frame to the image, not just its dot peaks.

    The lattice fit follows the peaks it found; under heavy blur those cover only part of the
    screen, and the corners past them are extrapolated. Here the image is rectified through H and
    matched to a drawing of the calibration frame: first by whole-cell slips of the origin (the dot
    pattern repeats every pitch, so a fine fit cannot undo a slip), then by cv2.findTransformECC, a
    homography fit that uses every pixel. The new H is kept only when it matches the drawing
    better and no corner moved more than ECC_MAX_MOVE pitches; `info` says which happened."""
    g = img.max(axis=2).astype(np.float32) / 255.0
    if pitch > ECC_PX:
        g = cv2.GaussianBlur(g, (0, 0), 0.5 * pitch / ECC_PX)
    shape = _cal_template(W, "centre", ECC_SIGMAS[0]).shape
    r0 = _rectify(g, H, shape)
    mask = _cal_mask(W)
    # the drawing that matches best at the lattice's place: the text's placement and the blur
    c0, placement, sigma = max((_corr(_cal_template(W, pl, sg), r0, mask), pl, sg) for pl in ("centre", "left") for sg in ECC_SIGMAS)
    best = None
    for pl in ("centre", "left"):
        tp = _cal_template(W, pl, sigma)
        for dc in ECC_SHIFTS:
            for dr in ECC_SHIFTS:
                Hc = _shift(H, dc, dr)
                c = _corr(tp, _rectify(g, Hc, shape), mask)
                if best is None or c > best[0]:
                    best = (c, pl, dc, dr, Hc)
    c_start, placement, dc, dr, Hc = best
    t = _cal_template(W, placement, sigma)
    info = {"placement": placement, "sigma": sigma, "slip": [dc, dr], "corr_lattice": round(c0, 4), "corr_slip": round(c_start, 4)}
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, ECC_ITERS, ECC_EPS)
    try:
        cc, M = cv2.findTransformECC(t, _rectify(g, Hc, t.shape), np.eye(3, dtype=np.float32),
                                     cv2.MOTION_HOMOGRAPHY, crit, mask, ECC_GAUSS)
    except cv2.error as e:  # no convergence: keep the best whole-cell place
        M, cc = None, None
        info["ecc"] = f"no fit: {str(e).strip().splitlines()[-1][:80]}"
    Hn = Hc
    if M is not None:
        M = M.astype(float) / M[2, 2]
        Hn = Hc @ _to_grid() @ M @ np.linalg.inv(_to_grid())
        info["ecc"] = round(float(cc), 4)
    box = np.array([[[0, 0]], [[W, 0]], [[W, 8]], [[0, 8]]], np.float64)
    q0 = cv2.perspectiveTransform(box, H).reshape(-1, 2)
    q1 = cv2.perspectiveTransform(box, Hn).reshape(-1, 2)
    move = float(np.linalg.norm(q1 - q0, axis=1).max() / pitch)
    c1 = _corr(t, _rectify(g, Hn, t.shape), mask)
    info.update(corr=round(c1, 4), move=round(move, 3))
    if c1 <= c0 or move > ECC_MAX_MOVE:
        info["kept"] = "lattice"
        return H, info
    info["kept"] = "refined"
    return Hn, info


def find_screen(img: np.ndarray, W: int = 37) -> dict:
    """The screen's corners in an image of the calibration frame.

    state: found (corners in view), partly_visible (the grid runs off the image), no_screen (no
    dot lattice), or no_calibration (a lattice but no solid icon: show the calibration frame)."""
    g = img.max(axis=2).astype(np.float32) / 255.0
    h, w = g.shape
    lat = lattice(g, W)
    if lat is None:
        return {"state": "no_screen", "reason": "no dot grid in the image: is the clock in view and lit?"}
    p = lat["pitch"]
    near_edge = bool(((lat["pts"][:, 0] < 1.0 * p) | (lat["pts"][:, 0] > w - 1 - 1.0 * p) |
                      (lat["pts"][:, 1] < 1.0 * p) | (lat["pts"][:, 1] > h - 1 - 1.0 * p)).any())
    org = _block_origin(img, lat, W)
    if org is None:
        if near_edge or not _can_fit(lat, W, w, h):
            return {"state": "partly_visible", "reason": "the dot grid runs off the image"}
        return {"state": "no_calibration",
                "reason": "no solid 8x8 icon found: show the calibration frame (a solid 8x8 icon, then a row of 8s)"}
    c0, r0 = org
    H = lat["H"] @ np.array([[1, 0, c0], [0, 1, r0], [0, 0, 1]], float)
    # The box is known now: refit on the strong peaks on cells inside it, one per cell (the
    # nearest), and keep a refit only while it explains more of them.
    pts = lat["all_pts"]

    def box_fit(Hc):
        cells, ok = _snap(Hc, pts)
        ok &= (cells[:, 0] >= 0) & (cells[:, 0] < W) & (cells[:, 1] >= 0) & (cells[:, 1] < 8)
        pred = cv2.perspectiveTransform((cells + 0.5).reshape(-1, 1, 2).astype(np.float64), Hc).reshape(-1, 2)
        err = np.linalg.norm(pred - pts, axis=1)
        best_i = {}
        for i in np.nonzero(ok)[0]:
            key = (cells[i, 0], cells[i, 1])
            if key not in best_i or err[i] < err[best_i[key]]:
                best_i[key] = i
        idx = np.array(list(best_i.values()), int)
        return cells[idx], pts[idx]

    cells, cp = box_fit(H)
    n_best = len(cells)
    for _ in range(4):
        H2, inl = _fit(cells + 0.5, cp, 0.25 * p)
        if H2 is None:
            break
        c2, p2 = box_fit(H2)
        if len(c2) < n_best:
            break
        H, cells, cp, n_best = H2, c2, p2, len(c2)
    H, ref = refine(img, H, W, p)
    corners = cv2.perspectiveTransform(np.array([[[0, 0]], [[W, 0]], [[W, 8]], [[0, 8]]], np.float64), H).reshape(-1, 2)
    out = {"corners": corners.tolist(), "H": H.tolist(), "pitch": p, "dots": int(len(cells)),
           "stray": int(len(lat["pts"]) - len(cells)), "refine": ref}
    if not grid.in_view(corners, img.shape):
        return {**out, "state": "partly_visible", "reason": "the screen's corners are outside the image"}
    return {**out, "state": "found"}
