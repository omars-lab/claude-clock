"""The glyph table, drawing text, the open read and compare mode (design 7: renderer, text match)."""
import json

import numpy as np
import pytest

from camera import glyphs, synth

FONT = glyphs.load()
A = 37 - glyphs.ICON_W


def test_the_standin_font_has_every_character_the_corpus_needs():
    needed = set("".join(synth.CORPUS)) | set("0123456789hdRMKBWAIT%:$. ") | set("idleworkingwaitingdone")
    assert needed <= set(FONT.glyphs)
    assert FONT.assumed  # marked as a guess until the real font is learned


def test_seven_d_39_draws_the_expected_cells():
    rows = ["".join("#" if x else "." for x in r) for r in FONT.strip("7d 39%")]
    assert rows == [
        "......................",
        "###...#....###.###.#.#",
        "..#...#......#.#.#...#",
        ".#...##....###.###..#.",
        ".#..#.#......#...#.#..",
        ".#...##....###.###.#.#",
        "......................",
        "......................",
    ]


def test_the_glyph_table_round_trips(tmp_path):
    path = glyphs.FONTS / "standin.json"
    data = json.loads(path.read_text())
    back = {c: ["".join("1" if x else "0" for x in r) for r in g] for c, g in FONT.glyphs.items()}
    assert back == data["glyphs"]


def test_a_missing_glyph_fails_and_names_the_file():
    with pytest.raises(ValueError, match="standin.json"):
        FONT.strip("7d ?")


def test_a_scroll_offset_moves_the_grid_by_exactly_that_many_columns():
    strip = FONT.strip("working")
    base = glyphs.place(strip, A, 0)
    for k in (1, 3, -2):
        moved = glyphs.place(strip, A, k)
        if k > 0:
            assert (moved[:, k:] == base[:, :A - k]).all() and not moved[:, :k].any()
        else:
            assert (moved[:, :A + k] == base[:, -k:]).all()


@pytest.mark.parametrize("text", synth.CORPUS)
@pytest.mark.parametrize("placement", ["centre", "left"])
def test_the_open_read_gets_the_corpus_right(text, placement):
    area = glyphs.place(FONT.strip(text), A, glyphs.placement_offset(FONT, text, A, placement))
    r = glyphs.open_read(area, np.ones(area.shape))
    assert r["text"] == text and r["cost"] == 0


@pytest.mark.parametrize("text", synth.CORPUS)
def test_compare_confirms_the_shown_text_and_rejects_every_near_miss(text):
    area = glyphs.place(FONT.strip(text), A, glyphs.placement_offset(FONT, text, A, "centre"))
    conf = np.ones(area.shape)
    _, cands = glyphs.expected_areas(FONT.strip(text), A)
    assert glyphs.compare(area, conf, [cands])["result"] == "match"
    for k, c in enumerate(text):
        for d in FONT.glyphs:
            if d in (c, " ") or c == " " or FONT.glyphs[d].shape != FONT.glyphs[c].shape:
                continue
            near = text[:k] + d + text[k + 1:]
            _, nc = glyphs.expected_areas(FONT.strip(near), A)
            assert glyphs.compare(area, conf, [nc])["result"] == "mismatch", near


def test_the_closest_glyph_pair_is_one_cell_apart_so_the_match_limit_is_under_one_cell():
    d, a, b = glyphs.min_glyph_distance(FONT)
    assert d == 1
    assert glyphs.MATCH_LIMIT < d


def test_compare_needs_a_clear_lead_over_the_next_sent_frame():
    text = "7d 39%"
    area = glyphs.place(FONT.strip(text), A, 3)
    conf = np.ones(area.shape)
    _, same = glyphs.expected_areas(FONT.strip(text), A)
    r = glyphs.compare(area, conf, [same, same])
    assert r["result"] == "mismatch"  # two identical sent frames: no clear lead


def test_scrolled_text_cut_by_the_edge_reads_the_whole_glyphs_and_flags_the_cut():
    area = glyphs.place(FONT.strip("working waiting"), A, -5)
    r = glyphs.open_read(area, np.ones(area.shape))
    assert r["text"].startswith("orking") and r["cut_right"]
