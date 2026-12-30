"""The synthetic generator (design section 3): known frames drawn as the clock's dot screen, put
into made-up rooms, with the right answer saved beside each image.

Every image is decided by one seed, worked out from (set seed, set name, index), so a set can be
drawn on many cores and still be the same images. Nothing here reads a real photo.

Coordinates: the grid's own units are columns and rows, with the screen's outer corners at (0, 0),
(W, 0), (W, 8) and (0, 8) and the dot of cell (c, r) centred on (c + 0.5, r + 0.5). The truth
homography maps those units to image pixels.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import numpy as np

from camera import glyphs

W_DEFAULT = 37
ART = Path(__file__).resolve().parent.parent / "art"
HFOV_DEG = 65.0  # the made-up camera's horizontal field of view (a fixed setting, not a variation)

# Every text frames.build can make (design 3.1), plus the comment and artifact counts it also makes.
CORPUS = ["5h 39%", "7d 100%", "R 2:05", "930.5M", "$12", "WAIT 10", "idle", "working",
          "waiting", "done", "12 cmt", "3 art", "7d 38%", "5h 80%", "1.2B", "45.0K"]
STATE_MIX = (("text", 0.70), ("goal", 0.10), ("blank", 0.10), ("off", 0.05), ("other", 0.05))
CUT_SHARE = 0.15
ICON_SHARE = 0.8
PALETTE = [(0xD9, 0x77, 0x57), (0xE5, 0x39, 0x35), (0x43, 0xA0, 0x47), (0x1E, 0x88, 0xE5),
           (0xFD, 0xD8, 0x35), (0x8E, 0x24, 0xAA), (0x00, 0xAC, 0xC1), (0xFF, 0x70, 0x43)]

# (in range, stress band) for each variation the design's table gives a stress band for.
RANGES = {
    "image_size": ([(1280, 720), (1920, 1080)], [(640, 480)]),
    "screen_frac": ((0.15, 0.80), (0.08, 0.15)),
    "roll_deg": ((-15, 15), (15, 30)),
    "turn_deg": ((-35, 35), (35, 50)),
    "tip_deg": ((-25, 25), (25, 50)),
    "focus_blur": ((0.0, 0.35), (0.35, 0.6)),
    "motion_blur": ((0.0, 0.25), (0.25, 0.5)),
    "lit_level": ((0.3, 1.0), (0.15, 0.3)),
    "gain": ((0.5, 2.0), (2.0, 3.0)),
    "cast": ((-0.15, 0.15), (0.15, 0.30)),
    "glare_strength": ((0.0, 0.5), (0.5, 0.8)),
    "noise_sigma": ((0.0, 8.0), (8.0, 16.0)),
}
STRESSABLE = [k for k in RANGES]


def image_seed(set_seed: int, set_name: str, index: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([set_seed, sum(ord(c) * 131 ** i for i, c in enumerate(set_name)) % 2**31, index])


# ---------------------------------------------------------------- frame to grid (design 3.1)

def load_icons() -> list[list[str]]:
    """Every 8x8 frame in art/, as rows of characters."""
    from lametric import art  # the repo's own parser, so the icons stay in one format
    out = []
    for p in sorted(ART.glob("*.txt")):
        frames, _ = art.parse(p.read_text())
        out.extend(frames)
    if not out:
        raise FileNotFoundError(f"no icon frames in {ART}")
    return out


CAL_UNIT = "8"  # the calibration text repeats this to fill the text area


def calibration_text(font: glyphs.Font, area_w: int, unit: str | None = None) -> str:
    """The longest repeat of CAL_UNIT that fits the text area: dots out to the last columns."""
    unit = unit or CAL_UNIT
    n = 1
    while font.width(unit * (n + 1)) <= area_w:
        n += 1
    return (unit * n).strip()


def frame_grid(frame: dict, W: int = W_DEFAULT, font: glyphs.Font | None = None,
               placement="centre", icon_rows: list[str] | None = None,
               icon_colours: dict | None = None) -> dict:
    """Draw a frame as lametric/frames.py builds it into a W x 8 grid.

    Returns on (8, W) bool, rgb (8, W, 3) floats 0..1, and what was drawn: text, offset (where the
    text strip's column 0 lands in the text area), area_x0, fill (goal frames). `icon_rows` is a
    stand-in 8x8 icon (the real icon's pixels are not in this repo); None draws no icon, and then
    the text may use the full width."""
    font = font or glyphs.load()
    on = np.zeros((glyphs.ROWS, W), bool)
    rgb = np.zeros((glyphs.ROWS, W, 3), float)
    x0 = 0
    if icon_rows is not None:
        x0 = glyphs.ICON_W
        cols = icon_colours or {}
        for r, row in enumerate(icon_rows):
            for c, ch in enumerate(row):
                if ch != ".":
                    on[r, c] = True
                    rgb[r, c] = np.array(cols.get(ch, (255, 255, 255))) / 255.0
    A = W - x0
    if "goalData" in frame:
        g = frame["goalData"]
        text = f"{g['current']}{g.get('unit', '')}"
        span = max(1e-9, g["end"] - g["start"])
        fill = int(round(A * min(1.0, max(0.0, (g["current"] - g["start"]) / span))))
    elif "text" in frame:
        text, fill = frame["text"], None
    else:
        raise ValueError(f"frame has neither text nor goalData: {sorted(frame)}")
    strip = font.strip(text)
    offset = glyphs.placement_offset(font, text, A, placement)
    area = glyphs.place(strip, A, offset)
    if fill is not None:  # assumed look (design 3.1): a one-row bar on the bottom row
        area[glyphs.ROWS - 1, :fill] = True
    on[:, x0:] |= area
    rgb[:, x0:][area] = 1.0  # text dots are white
    whole = offset >= 0 and offset + strip.shape[1] <= A
    return {"on": on, "rgb": rgb, "text": text, "offset": offset, "area_x0": x0, "fill": fill,
            "text_whole": bool(whole)}


def other_grid(rng: np.random.Generator, W: int) -> tuple[np.ndarray, np.ndarray, str]:
    """Another app's look: not the stand-in font, so no text should be read from it."""
    on = np.zeros((glyphs.ROWS, W), bool)
    rgb = np.zeros((glyphs.ROWS, W, 3), float)
    kind = str(rng.choice(["bars", "sprite"]))
    col = np.array(PALETTE[rng.integers(len(PALETTE))]) / 255.0
    if kind == "bars":  # a bar chart over the whole width
        for c in range(0, W, 2):
            h = int(rng.integers(1, glyphs.ROWS + 1))
            on[glyphs.ROWS - h:, c] = True
    else:  # a random 8-row sprite with lit cells on every row
        on = rng.random((glyphs.ROWS, W)) < 0.35
        on[[0, 6, 7], :] |= rng.random((3, W)) < 0.3
    rgb[on] = col
    return on, rgb, kind


# ---------------------------------------------------------------- variations

def _u(rng, lo_hi):
    return float(rng.uniform(*lo_hi))


def draw_variations(rng: np.random.Generator, stress: bool = False) -> dict:
    """Draw every variation on its own from its range. In the stress set, one or two variations
    are drawn from their stress band instead; `stressed` names them."""
    stressed = sorted(rng.choice(STRESSABLE, size=int(rng.integers(1, 3)), replace=False).tolist()) if stress else []

    def pick(name):
        lo, hi = RANGES[name]
        return hi if name in stressed else lo

    sizes = pick("image_size")
    v = {"stressed": stressed}
    v["image_size"] = list(sizes[int(rng.integers(len(sizes)))])
    v["screen_frac"] = _u(rng, pick("screen_frac"))
    for name in ("roll_deg", "turn_deg", "tip_deg"):
        band = pick(name)
        v[name] = _u(rng, band) * (float(rng.choice([-1, 1])) if name in stressed else 1.0)
    v["focus_blur"] = _u(rng, pick("focus_blur"))
    v["motion_blur"] = _u(rng, pick("motion_blur"))
    v["motion_angle_deg"] = _u(rng, (0, 180))
    v["lit_level"] = _u(rng, pick("lit_level"))
    g = pick("gain")
    v["gain"] = float(math.exp(rng.uniform(math.log(g[0]), math.log(g[1]))))
    cast = rng.uniform(*RANGES["cast"][0], size=3)
    if "cast" in stressed:
        k = int(rng.integers(3))
        cast[k] = _u(rng, RANGES["cast"][1]) * float(rng.choice([-1, 1]))
    v["cast"] = [float(c) for c in cast]
    v["glare_area"] = _u(rng, (0.0, 0.4))
    v["glare_strength"] = _u(rng, pick("glare_strength"))
    v["noise_sigma"] = _u(rng, pick("noise_sigma"))
    v["jpeg_quality"] = int(rng.integers(50, 96))
    n = int(rng.integers(0, 4))
    v["flicker"] = [{"y": _u(rng, (0, 1)), "half_height": _u(rng, (0.05, 0.2)),
                     "darker": _u(rng, (0, 0.5))} for _ in range(n)]
    # Half the side of a lit square, in cells. The real clock's pixels are squares with a thin gap:
    # in the first camera pictures, lit neighbours dimmed only 20 to 30% between them.
    v["dot_half"] = _u(rng, (0.38, 0.46))
    v["glow_sigma"] = _u(rng, (0.2, 0.6))
    v["glow_strength"] = _u(rng, (0.0, 0.4))
    v["off_level"] = _u(rng, (0.0, 0.08))
    v["border"] = _u(rng, (0.5, 2.0))
    v["face_level"] = _u(rng, (0.01, 0.04))
    v["border_lift"] = _u(rng, (0.01, 0.05))
    v["cut_share"] = _u(rng, (0.05, 0.40)) if rng.random() < CUT_SHARE else 0.0
    v["cut_side"] = str(rng.choice(["left", "right", "top", "bottom", "corner"]))
    return v


# ---------------------------------------------------------------- the camera

def _rot(roll, tip, turn):
    a, b, c = (math.radians(x) for x in (roll, tip, turn))
    Rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    Ry = np.array([[math.cos(c), 0, math.sin(c)], [0, 1, 0], [-math.sin(c), 0, math.cos(c)]])
    return Rz @ Rx @ Ry


def project(pts_uv: np.ndarray, R, dist, f, W) -> np.ndarray:
    """Grid units to image pixels about the image centre (0, 0)."""
    X = np.c_[pts_uv[:, 0] - W / 2, pts_uv[:, 1] - glyphs.ROWS / 2, np.zeros(len(pts_uv))] @ R.T
    Z = X[:, 2] + dist
    if (Z <= 0.1 * dist).any():
        raise ValueError("the screen passes behind the camera; tilt too large for this distance")
    return np.c_[f * X[:, 0] / Z, f * X[:, 1] / Z]


def corners_uv(W, margin=0.0):
    return np.array([[-margin, -margin], [W + margin, -margin], [W + margin, 8 + margin], [-margin, 8 + margin]], float)


def quad_area(q):
    x, y = q[:, 0], q[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def share_in_view(quad, w, h) -> float:
    rect = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)
    area, _ = cv2.intersectConvexConvex(quad.astype(np.float32), rect)
    return float(min(1.0, area / quad_area(quad)))


def camera_homography(v: dict, W: int, rng: np.random.Generator) -> tuple[np.ndarray, float]:
    """The truth homography (grid units to image pixels) and the share of the screen in view."""
    w, h = v["image_size"]
    f = (w / 2) / math.tan(math.radians(HFOV_DEG) / 2)
    R = _rot(v["roll_deg"], v["tip_deg"], v["turn_deg"])

    def solve(target):
        lo, hi = 0.5 * W, 400.0 * W  # distance in grid units, solved so the screen is target px wide
        for _ in range(60):
            mid = math.sqrt(lo * hi)
            q = project(corners_uv(W), R, mid, f, W)
            width = q[:, 0].max() - q[:, 0].min()
            lo, hi = (mid, hi) if width > target else (lo, mid)
        return project(corners_uv(W), R, math.sqrt(lo * hi), f, W)

    screen = solve(v["screen_frac"] * w)
    # A stress set may join a wide screen with a stress-band tilt that cannot fit in the image. There
    # only, the screen shrinks until it fits, and the truth keeps the drawn width beside the used one.
    # In range it fails: the in-range set is never narrowed quietly.
    for _ in range(8):
        span = screen.max(axis=0) - screen.min(axis=0)
        if span[0] <= w - 1 and span[1] <= h - 1:
            break
        if not v["stressed"]:
            raise ValueError(f"the screen does not fit in a {w}x{h} image at this size and tilt: {v}")
        v.setdefault("screen_frac_drawn", v["screen_frac"])
        v["screen_frac"] *= 0.98 * min((w - 1) / span[0], (h - 1) / span[1])
        screen = solve(v["screen_frac"] * w)
    # place: the whole screen in view (design 3.3; the body may run off), then for cut-off images
    # move toward one side until the drawn share is out of view
    bx0, by0 = screen.min(axis=0)
    bx1, by1 = screen.max(axis=0)
    room_x = w - 1 - (bx1 - bx0)
    room_y = h - 1 - (by1 - by0)
    if room_x < 0 or room_y < 0:
        raise ValueError(f"the screen does not fit in a {w}x{h} image at this size and tilt: {v}")
    tx = -bx0 + rng.uniform(0, room_x)
    ty = -by0 + rng.uniform(0, room_y)
    share = 1.0
    if v["cut_share"] > 0:
        side = v["cut_side"]
        d = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1), "corner": (
            float(rng.choice([-1, 1])), float(rng.choice([-1, 1])))}[side]
        d = np.array(d) / np.linalg.norm(d)
        cx, cy = w / 2 - (screen[:, 0].mean()), h / 2 - (screen[:, 1].mean())
        want = 1.0 - v["cut_share"]
        lo_s, hi_s = 0.0, float(w + h)
        for _ in range(50):
            mid = (lo_s + hi_s) / 2
            s = share_in_view(screen + [cx + d[0] * mid, cy + d[1] * mid], w, h)
            lo_s, hi_s = (mid, hi_s) if s > want else (lo_s, mid)
        tx, ty = cx + d[0] * lo_s, cy + d[1] * lo_s
        share = share_in_view(screen + [tx, ty], w, h)
    H = cv2.getPerspectiveTransform(corners_uv(W).astype(np.float32), (screen + [tx, ty]).astype(np.float32))
    return H, share


def apply_h(H, pts) -> np.ndarray:
    pts = np.asarray(pts, float).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(pts, H).reshape(-1, 2)


def local_pitch(H, uv) -> float:
    """Image pixels per grid unit at grid point uv (mean of the column and the row step)."""
    u, v = uv
    du = 1.0 if u < 1 else -1.0
    dv = 1.0 if v < 1 else -1.0
    p0, pu, pv = apply_h(H, [(u, v), (u + du, v), (u, v + dv)])
    return float((np.linalg.norm(pu - p0) + np.linalg.norm(pv - p0)) / 2)


# ---------------------------------------------------------------- drawing

def flat_screen(on, rgb, v: dict, P: int, state: str) -> tuple[np.ndarray, np.ndarray]:
    """The clock face seen straight on at P pixels per dot: (RGB light, body alpha).

    Lit dots are squares of the cell colour times the lit level, with a soft glow (energy kept,
    spread by a Gaussian). Unlit dots show at `off_level` of the lit level, or not at all when the
    clock is off. The body is a border slightly lighter than the face, with a soft edge."""
    W = on.shape[1]
    b = v["border"]
    mpx = int(math.ceil(b * P))
    Hh, Ww = 8 * P + 2 * mpx, W * P + 2 * mpx
    ys = ((np.arange(Hh) + 0.5 - mpx) / P).astype(np.float32)
    xs = ((np.arange(Ww) + 0.5 - mpx) / P).astype(np.float32)
    cy = np.clip(np.floor(ys).astype(int), 0, 7)
    cx = np.clip(np.floor(xs).astype(int), 0, W - 1)
    dy = ys - (cy + 0.5)
    dx = xs - (cx + 0.5)
    half = v["dot_half"]  # a square with a soft one-pixel edge, not a round dot
    disc = (np.clip((half - np.abs(dy)) * P + 0.5, 0, 1)[:, None]
            * np.clip((half - np.abs(dx)) * P + 0.5, 0, 1)[None, :]).astype(np.float32)
    inside = ((ys >= 0) & (ys < 8))[:, None] & ((xs >= 0) & (xs < W))[None, :]
    disc *= inside
    L = 0.0 if state == "off" else v["lit_level"]
    cell_on = on[cy][:, cx]
    light = (disc * cell_on)[..., None] * rgb.astype(np.float32)[cy][:, cx]
    light *= np.float32(L)
    off_dots = (disc * ~cell_on) * np.float32(v["off_level"] * L)
    if state != "off" and v["glow_strength"] > 0:
        glow = cv2.GaussianBlur(light, (0, 0), v["glow_sigma"] * P)
        light = light + v["glow_strength"] * glow
    face = np.zeros((Hh, Ww), np.float32)
    face[:] = v["face_level"] + v["border_lift"]
    face[inside] = v["face_level"]
    face = cv2.GaussianBlur(face, (0, 0), 0.1 * P)
    img = light + (off_dots + face)[..., None]
    alpha = np.ones((Hh, Ww), np.float32)
    edge = max(1, int(0.1 * P))
    alpha[:edge, :] = alpha[-edge:, :] = 0
    alpha[:, :edge] = alpha[:, -edge:] = 0
    alpha = cv2.GaussianBlur(alpha, (0, 0), 0.1 * P)
    return img * alpha[..., None], alpha  # premultiplied, so the edge blends into the room


def room(rng: np.random.Generator, w: int, h: int) -> np.ndarray:
    """A made-up room: a gradient, soft blotches, furniture-like boxes and a few bright spots."""
    yy = np.arange(h, dtype=np.float32)[:, None]
    xx = np.arange(w, dtype=np.float32)[None, :]
    ang = rng.uniform(0, 2 * math.pi)
    t = (xx * math.cos(ang) + yy * math.sin(ang)) / (w + h)
    a, b = rng.uniform(0.03, 0.3, size=2)
    base = (a + (b - a) * (t - t.min()) / max(1e-6, np.ptp(t)))
    tint = rng.uniform(0.85, 1.15, size=3).astype(np.float32)
    img = base[..., None] * tint
    small = rng.normal(0, 1, (max(2, h // 40), max(2, w // 40), 3)).astype(np.float32)
    img += 0.04 * cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
    for _ in range(int(rng.integers(3, 11))):
        x0, y0 = int(rng.integers(0, w)), int(rng.integers(0, h))
        x1, y1 = x0 + int(rng.integers(w // 20, w // 3)), y0 + int(rng.integers(h // 20, h // 2))
        col = rng.uniform(0.02, 0.4) * rng.uniform(0.8, 1.2, size=3)
        img[y0:y1, x0:x1] = col
    for _ in range(int(rng.integers(0, 4))):
        if rng.random() < 0.5:  # a lamp: a bright disc with a halo
            cx_, cy_ = rng.uniform(0, w), rng.uniform(0, h)
            rad = rng.uniform(0.01, 0.05) * w
            level, tint = rng.uniform(0.6, 1.5), rng.uniform(0.9, 1.1, size=3).astype(np.float32)
            x0, x1 = max(0, int(cx_ - 4 * rad)), min(w, int(cx_ + 4 * rad) + 1)
            y0, y1 = max(0, int(cy_ - 4 * rad)), min(h, int(cy_ + 4 * rad) + 1)
            if x1 > x0 and y1 > y0:
                d2 = (xx[:, x0:x1] - cx_) ** 2 + (yy[y0:y1] - cy_) ** 2
                img[y0:y1, x0:x1] += (level * np.exp(-d2 / rad ** 2))[..., None] * tint
        else:  # a window: a bright box
            x0, y0 = int(rng.integers(0, w)), int(rng.integers(0, h))
            x1, y1 = x0 + int(rng.integers(w // 15, w // 4)), y0 + int(rng.integers(h // 10, h // 2))
            img[y0:y1, x0:x1] = rng.uniform(0.5, 1.2) * rng.uniform(0.9, 1.1, size=3)
    return np.clip(img, 0, None).astype(np.float32)


def render(on, rgb, v: dict, state: str, rng: np.random.Generator, H: np.ndarray) -> np.ndarray:
    """The scene as a camera would give it: uint8 BGR, before the JPEG step."""
    w, h = v["image_size"]
    W = on.shape[1]
    scene = room(rng, w, h)
    body_q = apply_h(H, corners_uv(W, v["border"]))
    pitch = float(np.mean([local_pitch(H, c) for c in corners_uv(W)]))
    pmax = max(local_pitch(H, c) for c in corners_uv(W))
    pad = 4
    x0, y0 = np.floor(body_q.min(axis=0)).astype(int) - pad
    x1, y1 = np.ceil(body_q.max(axis=0)).astype(int) + pad
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    if x1 > x0 and y1 > y0:
        bw, bh = x1 - x0, y1 - y0
        s = 8 if bw * bh * 64 <= 16e6 else max(2, int(math.sqrt(16e6 / (bw * bh))))
        P = int(min(64, max(12, math.ceil(s * pmax))))
        img, alpha = flat_screen(on, rgb, v, P, state)
        mpx = (img.shape[0] - 8 * P) // 2
        # Pixel centres sit on whole numbers (OpenCV's convention): flat pixel i is grid unit
        # (i + 0.5 - mpx) / P, and image x is supersampled pixel s * (x - x0 + 0.5) - 0.5.
        flat_to_uv = np.array([[1 / P, 0, (0.5 - mpx) / P], [0, 1 / P, (0.5 - mpx) / P], [0, 0, 1]])
        to_box = np.array([[s, 0, s * (0.5 - x0) - 0.5], [0, s, s * (0.5 - y0) - 0.5], [0, 0, 1]], float)
        M = to_box @ H @ flat_to_uv
        big = cv2.warpPerspective(np.dstack([img, alpha]), M, (bw * s, bh * s), flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        small = cv2.resize(big, (bw, bh), interpolation=cv2.INTER_AREA)
        light, a = small[..., :3], small[..., 3:4]
        if v["flicker"]:  # dimmer bands across image rows (LED drive and a rolling shutter)
            sy0, sy1 = apply_h(H, corners_uv(W))[:, 1].min(), apply_h(H, corners_uv(W))[:, 1].max()
            rows = np.arange(y0, y1, dtype=np.float32)
            band = np.ones_like(rows)
            for fb in v["flicker"]:
                cyb = sy0 + fb["y"] * (sy1 - sy0)
                hh = max(1.0, fb["half_height"] * (sy1 - sy0))
                prof = np.clip(1 - np.abs(rows - cyb) / hh, 0, 1)
                band *= 1 - fb["darker"] * (0.5 - 0.5 * np.cos(np.pi * prof))
            light = light * band[:, None, None]
        scene[y0:y1, x0:x1] = scene[y0:y1, x0:x1] * (1 - a) + light
    # glare: a soft elliptical patch over part of the screen
    if v["glare_strength"] > 0 and v["glare_area"] > 0:
        sq = apply_h(H, corners_uv(W))
        area = v["glare_area"] * quad_area(sq)
        aspect = rng.uniform(1, 3)
        ax = math.sqrt(area * aspect / math.pi)
        ay = ax / aspect
        t = rng.random(2)
        c = (1 - t[1]) * ((1 - t[0]) * sq[0] + t[0] * sq[1]) + t[1] * ((1 - t[0]) * sq[3] + t[0] * sq[2])
        ang = rng.uniform(0, math.pi)
        tint = rng.uniform(0.95, 1.05, size=3).astype(np.float32)
        R = 3.5 * ax  # the patch is below 1e-5 of its peak past this
        gx0, gx1 = max(0, int(c[0] - R)), min(w, int(c[0] + R) + 1)
        gy0, gy1 = max(0, int(c[1] - R)), min(h, int(c[1] + R) + 1)
        if gx1 > gx0 and gy1 > gy0:
            dx = np.arange(gx0, gx1, dtype=np.float32)[None, :] - c[0]
            dy = np.arange(gy0, gy1, dtype=np.float32)[:, None] - c[1]
            u = (dx * math.cos(ang) + dy * math.sin(ang)) / ax
            q = (-dx * math.sin(ang) + dy * math.cos(ang)) / ay
            patch = v["glare_strength"] * np.exp(-(u * u + q * q))
            scene[gy0:gy1, gx0:gx1] += patch[..., None] * tint
    if v["focus_blur"] > 0:
        scene = cv2.GaussianBlur(scene, (0, 0), max(0.05, v["focus_blur"] * pitch))
    L = v["motion_blur"] * pitch
    if L >= 1.0:
        k = int(math.ceil(L)) | 1
        ker = np.zeros((k + 2, k + 2), np.float32)
        a = math.radians(v["motion_angle_deg"])
        c0 = (k + 1) / 2
        for t in np.linspace(-L / 2, L / 2, 4 * k):
            ker[int(round(c0 + t * math.sin(a))), int(round(c0 + t * math.cos(a)))] += 1
        scene = cv2.filter2D(scene, -1, ker / ker.sum())
    scene *= (1 + np.array(v["cast"], np.float32))[None, None, :] * np.float32(v["gain"])
    np.clip(scene, 0, 1, out=scene)  # exposure clips at white
    scene *= 255
    if v["noise_sigma"] > 0:
        noise = rng.standard_normal(scene.shape, dtype=np.float32)
        noise *= np.float32(v["noise_sigma"])
        scene += noise
    scene += 0.5
    np.clip(scene, 0, 255, out=scene)
    return cv2.cvtColor(scene.astype(np.uint8), cv2.COLOR_RGB2BGR)


# ---------------------------------------------------------------- one image and its truth

CLEAN = {"image_size": [1280, 720], "screen_frac": 0.5, "roll_deg": 0.0, "turn_deg": 0.0, "tip_deg": 0.0,
         "focus_blur": 0.0, "motion_blur": 0.0, "lit_level": 0.8, "gain": 1.0, "cast": [0.0, 0.0, 0.0],
         "glare_area": 0.0, "glare_strength": 0.0, "noise_sigma": 0.0, "jpeg_quality": 95, "flicker": [],
         "cut_share": 0.0}  # a clean camera: the tests start from this and set one variation at a time


def make_one(set_seed: int, set_name: str, index: int, mode: str, stress: bool, W: int = W_DEFAULT,
             variations: dict | None = None, state: str | None = None,
             icon: bool | None = None) -> tuple[bytes, dict]:
    """One image (JPEG bytes at the drawn quality: that is the JPEG step) and its truth.

    variations, state and icon are for tests: they replace drawn values (a variation, the read
    state, whether a text frame has an icon). In find mode, icon=False draws the calibration text
    without the solid icon. The set itself never passes them."""
    rng = np.random.default_rng(image_seed(set_seed, set_name, index))
    font = glyphs.load()
    icons = load_icons()
    v = draw_variations(rng, stress)
    if variations:
        unknown = set(variations) - set(v)
        if unknown:
            raise ValueError(f"unknown variation(s) {sorted(unknown)}: use the names in synth.draw_variations")
        v.update(variations)
    forced_state = state
    frame, info, state = None, {}, None
    if mode == "find" and icon is False:
        state = "text"
        text = calibration_text(font, W - glyphs.ICON_W)
        frame = {"text": text}
        placement = str(rng.choice(["centre", "left"]))
        info = frame_grid(frame, W, font, placement, None, {"#": (255, 255, 255)})
    elif mode == "find":
        state = "text"
        rows = ["#" * 8] * 8  # the calibration frame: a solid, fully lit 8x8 icon, then text
        text = calibration_text(font, W - glyphs.ICON_W)
        frame = {"icon": "calibration", "text": text}
        placement = str(rng.choice(["centre", "left"]))
        info = frame_grid(frame, W, font, placement, rows, {"#": (255, 255, 255)})
    else:
        state = str(rng.choice([s for s, _ in STATE_MIX], p=[p for _, p in STATE_MIX]))
        if forced_state is not None:
            if forced_state not in dict(STATE_MIX):
                raise ValueError(f"unknown state {forced_state!r}: use one of {[k for k, _ in STATE_MIX]}")
            state = forced_state
        if state in ("text", "goal"):
            with_icon = rng.random() < ICON_SHARE
            if icon is not None:
                with_icon = icon
            rows = icons[int(rng.integers(len(icons)))] if with_icon else None
            chars = sorted({c for c in font.glyphs if c != " "})
            cols = {ch: PALETTE[int(rng.integers(len(PALETTE)))] for ch in "#RW"}
            if state == "goal":
                end = int(rng.choice([100, 200, 1000]))
                cur = int(rng.integers(0, end + 1))
                frame = {"icon": "a76391", "goalData": {"start": 0, "current": cur, "end": end, "unit": "%" if end == 100 else ""}}
                rows = rows or icons[0]
            elif rng.random() < 0.6:
                frame = {"icon": "a76391", "text": str(rng.choice(CORPUS))}
            else:
                n = int(rng.integers(2, 9))
                t = "".join(rng.choice(chars, size=n))
                frame = {"icon": "a76391", "text": t}
            A = W - (glyphs.ICON_W if rows is not None else 0)
            text = frame.get("text") or f"{frame['goalData']['current']}{frame['goalData']['unit']}"
            tw = font.width(text)
            mode_p = rng.random()
            if tw > A or mode_p < 0.3:
                placement = int(rng.integers(-(tw - 1), A))  # a scroll position, some text in view
            elif mode_p < 0.65:
                placement = "centre"
            else:
                placement = "left"
            info = frame_grid(frame, W, font, placement, rows, cols)
            if rows is None:
                frame = {k: frame[k] for k in frame if k != "icon"}
        elif state == "other":
            on, rgb, look = other_grid(rng, W)
            info = {"on": on, "rgb": rgb, "look": look}
            placement = None
        else:
            info = {"on": np.zeros((8, W), bool), "rgb": np.zeros((8, W, 3))}
            placement = None
    H, share = camera_homography(v, W, rng)
    img = render(info["on"], info["rgb"], v, state, rng, H)
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, v["jpeg_quality"]])
    if not ok:
        raise RuntimeError("JPEG encode failed")
    on = info["on"]
    truth = {
        "seed": [set_seed, set_name, index], "mode": mode, "stress": stress, "W": W,
        "variations": v,
        "frame": frame, "placement": placement, "offset": info.get("offset"),
        "text": info.get("text"), "text_whole": info.get("text_whole"), "fill": info.get("fill"),
        "has_icon": bool(info.get("area_x0", 0)) if state in ("text", "goal") or mode == "find" else False,
        "grid": ["".join("#" if x else "." for x in row) for row in on],
        "colours": [[[int(round(c * 255)) for c in on_rgb] for on_rgb in row] for row in info["rgb"]],
        "corners": apply_h(H, corners_uv(W)).round(3).tolist(),
        "H": H.tolist(),
        "share_in_view": round(share, 4),
        "kind": state,
        "state": "partly_visible" if share < 0.999 else state,
        "assumed": {"font": font.assumed, "text_placement": True,
                    "goal_bar": state == "goal", "calibration_icon_edge_to_edge": mode == "find"},
    }
    return jpg.tobytes(), truth


def write_one(out_dir: Path, set_seed: int, set_name: str, index: int, mode: str, stress: bool, W: int) -> str:
    jpg, truth = make_one(set_seed, set_name, index, mode, stress, W)
    stem = out_dir / f"{index:05d}"
    stem.with_suffix(".jpg").write_bytes(jpg)
    stem.with_suffix(".json").write_text(json.dumps(truth, separators=(",", ":")))
    return stem.name
