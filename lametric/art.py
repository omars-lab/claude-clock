"""8x8 pixel art kept as text (design section 5.5), rendered to an animated GIF and a data URI.

A file in art/ holds one or more 8x8 frames separated by a blank line. One character per pixel:
  .  transparent      #  Claude orange (the first spark icons)
  C  mascot orange, as the clock shows it      W  white      R  red      Y  gold
  D  dark gold      B  blue      G  green      g  grey
  r y b  red, gold and blue at part brightness (a fading spark)
An optional first line `ms: <n>` sets the delay per frame (default 200).

The reel icons (art/claude-*.txt) are drawn in the hub preview, preview/art.js, which builds
them from layers; they are copied here as grids with
`node scripts/export-art.cjs <path to preview/art.js> art <icon name>...`. The two palettes must match.
"""
from __future__ import annotations

import base64
import io
from pathlib import Path

PALETTE = {
    ".": None, "#": (0xD9, 0x77, 0x57),
    "C": (0xFF, 0x77, 0x37), "W": (0xFF, 0xFF, 0xFF), "R": (0xE5, 0x39, 0x35),
    "Y": (0xFF, 0xC4, 0x2E), "D": (0xA8, 0x6D, 0x10), "B": (0x42, 0xA5, 0xF5),
    "G": (0x66, 0xBB, 0x6A), "g": (0x78, 0x7C, 0x86),
    "r": (0x73, 0x1C, 0x1A), "y": (0x80, 0x62, 0x17), "b": (0x21, 0x52, 0x7A),
}
SIZE = 8


def parse(text: str) -> tuple[list[list[str]], int]:
    """Return (frames, ms per frame). Fails loud on a wrong size or an unknown character."""
    lines = text.strip("\n").splitlines()
    ms = 200
    if lines and lines[0].startswith("ms:"):
        ms = int(lines[0].split(":", 1)[1])
        lines = lines[1:]
    frames, cur = [], []
    for n, line in enumerate(lines + [""], 1):
        line = line.rstrip()
        if not line:
            if cur:
                if len(cur) != SIZE:
                    raise ValueError(f"frame {len(frames) + 1} has {len(cur)} rows, needs {SIZE}")
                frames.append(cur)
                cur = []
            continue
        if len(line) != SIZE:
            raise ValueError(f"line {n}: {len(line)} pixels, needs {SIZE}")
        bad = set(line) - set(PALETTE)
        if bad:
            raise ValueError(f"line {n}: unknown pixel characters {''.join(sorted(bad))}")
        cur.append(line)
    if not frames:
        raise ValueError("no frames")
    return frames, ms


def to_gif(frames: list[list[str]], ms: int) -> bytes:
    """An animated GIF on a fixed palette: index 0 is transparent, then only the colours the
    frames use. (Saving RGBA frames let Pillow pick the palette, which wrote a full 256-colour
    table into every frame, about 3 KB an icon, and sometimes made a real colour index 0, the
    transparent one, so pixels swapped places with the background.)"""
    from PIL import Image  # only this command needs Pillow

    used = sorted({ch for rows in frames for row in rows for ch in row if PALETTE[ch]})
    index = {ch: i + 1 for i, ch in enumerate(used)}
    flat = [0, 0, 0]
    for ch in used:
        flat += list(PALETTE[ch])
    images = []
    for rows in frames:
        img = Image.new("P", (SIZE, SIZE), 0)
        img.putpalette(flat)
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if PALETTE[ch]:
                    img.putpixel((x, y), index[ch])
        images.append(img)
    buf = io.BytesIO()
    images[0].save(buf, format="GIF", save_all=True, append_images=images[1:], duration=ms,
                   loop=0, disposal=2, transparency=0, optimize=False)
    return buf.getvalue()


def build(path: Path) -> tuple[bytes, str]:
    """Return (gif bytes, data URI) for one art file."""
    frames, ms = parse(path.read_text())
    gif = to_gif(frames, ms)
    return gif, "data:image/gif;base64," + base64.b64encode(gif).decode()


ART_DIR = Path(__file__).resolve().parent.parent / "art"  # the repo's art/ (editable install)
_URIS: dict[str, str] = {}


def icon_uri(name: str) -> str:
    """The data URI of art/<name>.txt, built once per process. Fails loud when the file is
    missing (the package must be installed editable, from the checkout that holds art/)."""
    if name not in _URIS:
        path = ART_DIR / f"{name}.txt"
        if not path.exists():
            raise FileNotFoundError(f"no icon art at {path}; install lametric editable from the checkout")
        _URIS[name] = build(path)[1]
    return _URIS[name]


def icon_name(uri: str) -> str | None:
    """The art name behind a data URI built here, for previews; None for a gallery icon id."""
    return next((n for n, u in _URIS.items() if u == uri), None)
