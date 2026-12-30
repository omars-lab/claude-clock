"""Glyph tables, drawing text into the dot grid, and reading text back (design sections 2.6, 3.1).

A glyph table is one JSON file per font (`camera/fonts/<name>.json`): each glyph is a list of rows
of "0"/"1", all `height` rows tall and any width, drawn with its top row on grid row `top`, with
`spacing` blank columns between glyphs. The stand-in font and a learned font use the same format,
so swapping fonts changes data, not code.

Two ways to read text from a read grid (`on` is a bool array, `conf` how sure each cell is, 0 to 1):
- `open_read`: the best string the glyph table can explain the text area with. It is a dynamic
  programme over the font's own grammar (glyph, `spacing` blank columns, glyph ...), so one wrong
  cell in a spacing column does not merge two glyphs the way cutting at blank columns would.
- `compare`: the expected text drawn at every horizontal offset; a match needs few disagreeing
  cells, weighed by how sure each cell is, and a clear lead over the next sent frame.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

ROWS = 8
ICON_W = 8
FONTS = Path(__file__).parent / "fonts"

# Compare mode. A cell that disagrees costs its confidence (0 to 1), so one confident wrong cell
# costs about 1. The stand-in font has glyph pairs one cell apart ("8" and "9"), so a match must
# cost well under one confident cell.
MATCH_LIMIT = 0.5
MATCH_MARGIN = 0.5
MIN_CELL_COST = 0.02  # even a cell read at the threshold counts a little


@dataclass(frozen=True)
class Font:
    name: str
    height: int
    top: int
    spacing: int
    glyphs: dict  # char -> bool array (height, width)
    assumed: bool

    def width(self, text: str) -> int:
        if not text:
            return 0
        return sum(self.glyphs[c].shape[1] for c in text) + self.spacing * (len(text) - 1)

    def strip(self, text: str) -> np.ndarray:
        """The text as a bool array (ROWS, width), glyphs on rows top..top+height-1."""
        missing = sorted({c for c in text if c not in self.glyphs})
        if missing:
            raise ValueError(f"font {self.name!r} has no glyph for {''.join(missing)!r}; "
                             f"add it to camera/fonts/{self.name}.json")
        out = np.zeros((ROWS, self.width(text)), bool)
        x = 0
        for c in text:
            g = self.glyphs[c]
            out[self.top:self.top + self.height, x:x + g.shape[1]] = g
            x += g.shape[1] + self.spacing
        return out


@lru_cache(maxsize=None)
def load(name: str = "standin") -> Font:
    """Load and check a glyph table. Fails loud on a malformed glyph."""
    path = FONTS / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"no glyph table {path}; the fonts are {', '.join(p.stem for p in FONTS.glob('*.json'))}")
    data = json.loads(path.read_text())
    h, top = int(data["height"]), int(data["top"])
    if top < 0 or top + h > ROWS:
        raise ValueError(f"{path.name}: rows {top}..{top + h - 1} do not fit in {ROWS} rows")
    glyphs = {}
    for ch, rows in data["glyphs"].items():
        if len(ch) != 1:
            raise ValueError(f"{path.name}: glyph key {ch!r} is not one character")
        if len(rows) != h or len({len(r) for r in rows}) != 1 or set("".join(rows)) - set("01"):
            raise ValueError(f"{path.name}: glyph {ch!r} must be {h} rows of equal width, of 0 and 1")
        g = np.array([[c == "1" for c in r] for r in rows], bool)
        if ch != " " and not g.any(axis=0).all():
            raise ValueError(f"{path.name}: glyph {ch!r} has a blank column; only the space may")
        glyphs[ch] = g
    return Font(data["name"], h, top, int(data["spacing"]), glyphs, bool(data.get("assumed")))


def min_glyph_distance(font: Font) -> tuple[int, str, str]:
    """The fewest cells by which two same-width glyphs differ, and one such pair."""
    best = (10**9, "", "")
    items = [(c, g) for c, g in font.glyphs.items() if c != " "]
    for i, (a, ga) in enumerate(items):
        for b, gb in items[i + 1:]:
            if ga.shape == gb.shape:
                d = int((ga != gb).sum())
                if d < best[0]:
                    best = (d, a, b)
    return best


def place(strip: np.ndarray, area_w: int, offset: int) -> np.ndarray:
    """The strip drawn into an area `area_w` wide with its column 0 at `offset` (may be < 0)."""
    out = np.zeros((ROWS, area_w), bool)
    lo, hi = max(0, offset), min(area_w, offset + strip.shape[1])
    if hi > lo:
        out[:, lo:hi] = strip[:, lo - offset:hi - offset]
    return out


def placement_offset(font: Font, text: str, area_w: int, placement) -> int:
    """`placement` is "centre", "left", or a whole-number offset (a scroll position)."""
    if placement == "centre":
        return (area_w - font.width(text)) // 2
    if placement == "left":
        return 0
    if isinstance(placement, (int, np.integer)):
        return int(placement)
    raise ValueError(f"placement {placement!r}: use 'centre', 'left' or a column offset")


def _cell_costs(on: np.ndarray, conf: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Cost of expecting each cell off, and of expecting it on."""
    w = np.maximum(conf, MIN_CELL_COST)
    return np.where(on, w, 0.0), np.where(on, 0.0, w)


def open_read(on: np.ndarray, conf: np.ndarray, font: Font | None = None) -> dict:
    """The string the font best explains the area with: {text, cost, cut_left, cut_right}.

    `cost` is the summed confidence of the cells the best string gets wrong. A glyph may be cut by
    either edge of the area (scrolled text); those come back as cut_left / cut_right, and the cut
    glyph is left out of `text`, because a cut glyph is not one character for sure.
    """
    font = font or load()
    A = on.shape[1]
    c_off, c_on = _cell_costs(on, conf)
    blank = c_off.sum(axis=0)  # cost of a blank column
    blank_cum = np.concatenate([[0.0], np.cumsum(blank)])
    chars = [c for c in font.glyphs if c != " "]
    # cost of glyph column j drawn at area column x: off cost everywhere minus where the glyph is lit
    gcols = {}
    for c in list(chars) + [" "]:
        g = np.zeros((ROWS, font.glyphs[c].shape[1]), bool)
        g[font.top:font.top + font.height] = font.glyphs[c]
        gcols[c] = g

    def col_cost(c: str, j: int, x: int) -> float:
        g = gcols[c][:, j]
        return float(np.where(g, c_on[:, x], c_off[:, x]).sum())

    def glyph_cost(c: str, x: int, j0: int = 0, j1: int | None = None) -> float:
        w = gcols[c].shape[1]
        j1 = w if j1 is None else j1
        return sum(col_cost(c, j, x + j - j0) for j in range(j0, j1))

    INF = float("inf")
    s = font.spacing
    # E[x]: best cost explaining columns [0, x) with the last glyph ending at x.
    E = [INF] * (A + 1)
    back: list = [None] * (A + 1)
    for x in range(A):  # a whole first glyph at x, after blank columns
        lead = blank_cum[x]
        for c in chars:
            w = gcols[c].shape[1]
            if x + w <= A:
                v = lead + glyph_cost(c, x)
                if v < E[x + w]:
                    E[x + w], back[x + w] = v, ("first", c, x, None)
    for c in chars:  # a glyph cut by the left edge: its columns j.. land at 0..
        w = gcols[c].shape[1]
        for j in range(1, w):
            end = w - j
            if end <= A:
                v = sum(col_cost(c, jj, jj - j) for jj in range(j, w))
                if v < E[end]:
                    E[end], back[end] = v, ("cutleft", c, 0, None)
    for x in range(1, A + 1):  # in order, so E[x] is final when used
        if E[x] == INF:
            continue
        gap_end = x + s
        if gap_end > A:
            continue
        gap = blank_cum[gap_end] - blank_cum[x]
        for c in chars + [" "]:
            w = gcols[c].shape[1]
            if gap_end + w <= A:
                v = E[x] + gap + glyph_cost(c, gap_end)
                if v < E[gap_end + w]:
                    E[gap_end + w], back[gap_end + w] = v, ("next", c, gap_end, x)
    # endings: trailing blanks, or a glyph cut by the right edge
    best, how = blank_cum[A], ("empty", None, None, None)  # nothing lit at all
    for x in range(1, A + 1):
        if E[x] == INF:
            continue
        if back[x][1] != " ":  # text does not end in a space
            v = E[x] + blank_cum[A] - blank_cum[x]
            if v < best:
                best, how = v, ("end", None, x, None)
        gap_end = x + s
        if gap_end < A:
            gap = blank_cum[gap_end] - blank_cum[x]
            for c in chars:
                w = gcols[c].shape[1]
                if gap_end + w > A:  # cut by the right edge
                    v = E[x] + gap + glyph_cost(c, gap_end, 0, A - gap_end)
                    if v < best:
                        best, how = v, ("cutright", c, x, None)
    if how[0] == "empty":
        return {"text": "", "cost": float(best), "cut_left": False, "cut_right": False}
    out, cut_left, cut_right = [], False, how[0] == "cutright"
    x = how[2]
    while x is not None and x > 0:
        kind, c, _, prev = back[x]
        if kind == "cutleft":
            cut_left = True
            break
        out.append(c)
        if kind == "first":
            break
        x = prev
    text = "".join(reversed(out))
    return {"text": text, "cost": float(best), "cut_left": cut_left, "cut_right": cut_right}


def expected_areas(strip: np.ndarray, area_w: int) -> tuple[np.ndarray, np.ndarray]:
    """The strip at every offset that leaves at least one of its columns in the area.

    Returns (offsets, areas) with areas shaped (n, ROWS, area_w)."""
    offsets = np.arange(-(strip.shape[1] - 1), area_w)
    return offsets, np.stack([place(strip, area_w, int(o)) for o in offsets])


def compare(on: np.ndarray, conf: np.ndarray, candidates: list[np.ndarray]) -> dict:
    """Match the read text area against the expected areas of each sent frame.

    `candidates[i]` is an array (n_i, ROWS, A) of the ways frame i can look in the area (one per
    offset). Returns {result: match|mismatch, index, cost, offset_index, second_cost}: a match when
    the best frame's cost is under MATCH_LIMIT and at least MATCH_MARGIN under the next frame's."""
    if not candidates:
        raise ValueError("compare needs at least one sent frame")
    c_off, c_on = _cell_costs(on, conf)
    costs, where = [], []
    for areas in candidates:
        per = np.where(areas, c_on[None], c_off[None]).sum(axis=(1, 2))
        k = int(per.argmin())
        costs.append(float(per[k]))
        where.append(k)
    order = np.argsort(costs)
    best = int(order[0])
    second = float(costs[order[1]]) if len(costs) > 1 else float("inf")
    ok = costs[best] < MATCH_LIMIT and second - costs[best] >= MATCH_MARGIN
    return {"result": "match" if ok else "mismatch", "index": best, "cost": costs[best],
            "offset_index": where[best], "second_cost": second}
