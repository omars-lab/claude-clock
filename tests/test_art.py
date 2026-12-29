"""Every icon in art/ decodes from its GIF to exactly the pixels its text grid says."""
import io
from pathlib import Path

import pytest
from PIL import Image

from lametric import art

ART_DIR = Path(__file__).resolve().parent.parent / "art"
FILES = sorted(ART_DIR.glob("*.txt"))


def test_art_files_found():
    assert FILES, f"no art files in {ART_DIR}"


@pytest.mark.parametrize("path", FILES, ids=[p.stem for p in FILES])
def test_gif_matches_grid(path):
    frames, ms = art.parse(path.read_text())
    im = Image.open(io.BytesIO(art.to_gif(frames, ms)))
    assert im.n_frames == len(frames)
    for i, rows in enumerate(frames):
        im.seek(i)
        rgba = im.convert("RGBA")
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                got, want = rgba.getpixel((x, y)), art.PALETTE[ch]
                if want is None:
                    assert got[3] == 0, f"{path.name} frame {i + 1} ({x},{y}) should be off, is {got}"
                else:
                    assert got == (*want, 255), f"{path.name} frame {i + 1} ({x},{y}) {ch}: {got}"


@pytest.mark.parametrize("path", FILES, ids=[p.stem for p in FILES])
def test_gif_is_small(path):
    # A data URI rides in every frame of every push; a full 256-colour table made each ~3 KB.
    frames, ms = art.parse(path.read_text())
    assert len(art.to_gif(frames, ms)) < 1200, path.name
