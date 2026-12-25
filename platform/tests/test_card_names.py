"""Names on the on-air cards (Design Direction 07: one- and multi-contributor layouts that never imply an incorrect
collaboration; 24 Dec). A name too long for one line goes on two, as entered, broken before a joiner it already has
(b2b, &, vs, x, with, feat.); it shrinks only past that. A one-line card is drawn as before."""
import numpy as np
import pytest

pytest.importorskip("PIL")
from club66_engine.cards import (CANVAS_H, CANVAS_H_ONE_LINE, CANVAS_W, RED_LINE_W, name_lines,  # noqa: E402
                                 render_card, render_upnext)

W = lambda t, px: len(t) * px * 0.6          # a stand-in measure: 0.6 em a character


def test_a_name_that_fits_stays_on_one_line_at_full_size():
    assert name_lines("KERRI CHANDLER", W, 96, 1150) == (["KERRI CHANDLER"], 96)


def test_two_artists_break_before_their_joiner_and_read_as_entered():
    for name, line2 in (("KERRI CHANDLER B2B AÏSHA DEVI", "B2B AÏSHA DEVI"), ("MIRA OKAFOR & THEO BRANDT", "& THEO BRANDT"),
                        ("NOCTURNE VS KAMENNAYA REKA", "VS KAMENNAYA REKA")):
        lines, px = name_lines(name, W, 96, 1150)
        assert lines[1] == line2 and " ".join(lines) == name and px == 96, (name, lines, px)
    # Each act stays whole on its line, shrunk a little, rather than "LUMEN WITH STUDIO / OJO DE AGUA".
    lines, px = name_lines("LUMEN WITH STUDIO OJO DE AGUA", W, 96, 1150)
    assert lines == ["LUMEN", "WITH STUDIO OJO DE AGUA"] and 0.8 * 96 <= px < 96 and W(lines[1], px) <= 1150


def test_a_line_never_ends_on_a_joiner_and_no_joiner_means_the_even_break():
    lines, _ = name_lines("A & B C D E F G H", W, 96, 600)
    assert not lines[0].endswith("&")
    lines, px = name_lines("ENSEMBLE NOCTURNE FÜR ELEKTRONISCHE KLANGFORSCHUNG UND RAUMKLANG", W, 96, 1150)
    assert lines == ["ENSEMBLE NOCTURNE FÜR ELEKTRONISCHE", "KLANGFORSCHUNG UND RAUMKLANG"]
    assert px < 96 and max(W(x, px) for x in lines) <= 1150     # two lines, and only then shrunk to fit


def test_a_joiner_break_that_would_shrink_the_name_past_80_percent_gives_way_to_the_even_break():
    lines, px = name_lines("NOCTURNE VS KAMENNAYA REKA AND THE RIVER CHOIR", W, 96, 900)     # past 80%: even break
    assert lines == ["NOCTURNE VS KAMENNAYA", "REKA AND THE RIVER CHOIR"] and W(lines[1], px) <= 900


def test_one_long_word_shrinks_and_never_breaks_inside_a_word():
    lines, px = name_lines("SUPERCALIFRAGILISTICEXPIALIDOCIOUSLY", W, 96, 900)
    assert lines == ["SUPERCALIFRAGILISTICEXPIALIDOCIOUSLY"] and W(lines[0], px) <= 900


def _name_rows(img, red_only=False):
    a = np.asarray(img)
    m = (a[..., 3] > 200) & ((a[..., 0] > 150) & (a[..., 1] < 120) if red_only else (a[..., :3].min(axis=2) > 200))
    on = m.any(axis=1)
    bands, run = [], 0
    for v in on:
        run = run + 1 if v else (bands.append(run) or 0) if run else 0
    return [b for b in bands + ([run] if run else []) if b > 30]   # glyph bands taller than the small lines (≤ 26 px type)


@pytest.mark.parametrize("style", ["red", "white", "line", "glass", "type"])
def test_the_cards_draw_two_lines_inside_the_canvas_with_no_cut_at_its_top(style):
    img = render_card("Kerri Chandler b2b Aïsha Devi with Studio Ojo", "TWO YEARS · 18.12", "engine/assets/logo.png", style=style, visual="Lumen")
    assert img.size == (CANVAS_W, CANVAS_H)
    a = np.asarray(img)
    assert a[:6, :, 3].max() <= 2                  # the scrim has faded out before the canvas edge: no straight cut
    assert len(_name_rows(img, red_only=style == "red")) == 2
    one = np.asarray(render_card("Kerri Chandler", "TWO YEARS · 18.12", "engine/assets/logo.png", style=style, visual="Lumen"))
    assert one[: CANVAS_H - CANVAS_H_ONE_LINE, :, 3].max() == 0      # a one-line card stays in the old 420 px


def test_poster_looks_keep_lines_where_the_scrim_holds():
    a = np.asarray(render_card("Studio Ojo de Agua y Amigos del Norte", "", "engine/assets/logo.png", style="red"))
    cols = np.where(((a[..., 3] > 200) & (a[..., 0] > 150) & (a[..., 1] < 120)).any(axis=0))[0]
    assert cols.max() - cols.min() <= RED_LINE_W + 2


def test_up_next_wraps_the_same_way():
    for st in ("", "red", "white"):
        img = render_upnext("Kerri Chandler b2b Aïsha Devi with Studio Ojo de Agua", "9 PM PT", st)
        assert len(_name_rows(img, red_only=st == "red")) == 2, st
