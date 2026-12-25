"""Names on the on-air cards (Design Direction 07: one- and multi-contributor layouts that never imply an incorrect
collaboration; 24 Dec, after its review). A name too long for one line goes on two, word for word: before an
unambiguous joiner (b2b, vs) so each act stays whole, else at the most even point; shrunk only past that. "&", "x",
"and", "with" are not joiners: they are often part of one act's name. Widths here are the real fonts'."""
import numpy as np
import pytest

pytest.importorskip("PIL")
from club66_engine import cards  # noqa: E402
from club66_engine.cards import (CANVAS_H, CANVAS_H_ONE_LINE, CANVAS_W, RED_LINE_W, TOP_LAYER_H, name_lines,  # noqa: E402
                                 render_camera_caption, render_card, render_credit_refined, render_upnext)

RED = lambda t, px: cards._tight_width(t, cards._display("ExtraBold", px), -0.035 * px) / cards.S      # red / white
LINE = lambda t, px: cards._tracked_width(t, cards._font("Regular", px), 0.0) / cards.S                # line, up next
LOGO = "engine/assets/logo.png"


def red(name):
    return name_lines(name, RED, 96, RED_LINE_W)


def test_a_name_that_fits_stays_on_one_line_at_full_size():
    assert red("KERRI CHANDLER") == (["KERRI CHANDLER"], 96)


def test_acts_stay_whole_and_the_line_after_starts_with_their_joiner():
    for name, want in (("KERRI CHANDLER B2B AÏSHA DEVI", ["KERRI CHANDLER", "B2B AÏSHA DEVI"]),
                       ("PLANET X B2B AÏSHA DEVI", ["PLANET X", "B2B AÏSHA DEVI"]),         # "X" is part of a name
                       ("MR. X B2B SOMEONE ELSE", ["MR. X", "B2B SOMEONE ELSE"]),
                       ("ABOVE & BEYOND B2B KERRI CHANDLER", ["ABOVE & BEYOND", "B2B KERRI CHANDLER"]),
                       ("NOCTURNE VS KAMENNAYA REKA", ["NOCTURNE", "VS KAMENNAYA REKA"])):
        lines, px = red(name)
        assert lines == want and " ".join(lines) == name, (name, lines)
        assert max(RED(x, px) for x in lines) <= RED_LINE_W


def test_three_acts_break_only_at_a_joiner_however_small_that_makes_them():
    name = "KERRI CHANDLER B2B AÏSHA DEVI B2B STUDIO OJO DE AGUA"
    lines, px = red(name)
    assert lines[1].startswith("B2B ") and " ".join(lines) == name and lines[0] in ("KERRI CHANDLER", "KERRI CHANDLER B2B AÏSHA DEVI")
    assert max(RED(x, px) for x in lines) <= RED_LINE_W


def test_without_a_joiner_it_is_a_plain_even_wrap():
    lines, _ = red("ENSEMBLE NOCTURNE FÜR ELEKTRONISCHE KLANGFORSCHUNG UND RAUMKLANG")
    assert len(lines) == 2 and " ".join(lines) == "ENSEMBLE NOCTURNE FÜR ELEKTRONISCHE KLANGFORSCHUNG UND RAUMKLANG"
    a, b = (RED(x, 96) for x in lines)
    assert abs(a - b) < 0.35 * max(a, b)                       # balanced
    assert red("HURRICANE RICHARD")[0] == ["HURRICANE", "RICHARD"]   # 955 px: past the red look's 860 (contrast, 24 Dec)
    assert name_lines("HURRICANE RICHARD", LINE, 76, 1150)[0] == ["HURRICANE RICHARD"]   # the Line look keeps one line


def test_a_line_never_ends_on_a_joiner():
    # The only break would leave "B2B" alone on the first line: the name stays on one line and shrinks instead.
    lines, px = name_lines("B2B SUPERCALIFRAGILISTICEXPIALIDOCIOUS", RED, 96, RED_LINE_W)
    assert lines == ["B2B SUPERCALIFRAGILISTICEXPIALIDOCIOUS"] and px < 96


def test_no_line_is_wider_than_its_limit_after_rounding():
    for n in (40, 60, 80):
        name = " ".join(["ABCDEFGHIJ"[: 3 + i % 7] for i in range(n // 5)])
        for w, size, lim in ((RED, 96, RED_LINE_W), (LINE, 76, 1150), (LINE, 52, 900)):
            lines, px = name_lines(name, w, size, lim)
            assert max(w(x, px) for x in lines) <= lim, (name, lim)


def _bands(img, red_only=False):
    a = np.asarray(img)
    m = (a[..., 3] > 200) & ((a[..., 0] > 150) & (a[..., 1] < 120) if red_only else (a[..., :3].min(axis=2) > 200))
    on, bands, run = m.any(axis=1), [], 0
    for v in on:
        if v:
            run += 1
        elif run:
            bands.append(run); run = 0
    return [b for b in bands + ([run] if run else []) if b > 30]


@pytest.mark.parametrize("style", ["red", "white", "line", "glass", "type"])
def test_the_cards_draw_two_lines_inside_the_canvas_with_no_cut_at_its_top(style):
    img = render_card("Kerri Chandler b2b Aïsha Devi b2b Studio Ojo", "TWO YEARS · 18.12", LOGO, style=style, visual="Lumen")
    a = np.asarray(img)
    assert img.size == (CANVAS_W, CANVAS_H) and a[:6, :, 3].max() <= 2      # the scrim fades out: no straight cut
    assert len(_bands(img, red_only=style == "red")) == 2
    one = np.asarray(render_card("Kerri Chandler", "TWO YEARS · 18.12", LOGO, style=style, visual="Lumen"))
    assert one[: CANVAS_H - CANVAS_H_ONE_LINE, :, 3].max() == 0               # a one-line card stays in the old 420 px


@pytest.mark.parametrize("style", ["classic", "dark", "light", "grid"])
def test_the_original_looks_wrap_too(style):
    # Their names are small (23-40 px) in a wide box, so only a very long one needs a second line.
    long = ("Kerri Chandler b2b Aïsha Devi b2b Studio Ojo de Agua" if style == "grid"          # its cell is 432 px wide
            else "Kerri Chandler b2b Aïsha Devi b2b Studio Ojo de Agua y Amigos del Norte b2b Ensemble Nocturne für Raumklang")
    a = np.asarray(render_card(long, "TWO YEARS", LOGO, style=style))
    b = np.asarray(render_card("Kerri Chandler", "TWO YEARS", LOGO, style=style))
    if style == "grid":                     # a fixed 480 x 360 cell: count the rows of (white) text in it instead
        rows = lambda x: int((((x[..., 3] > 200) & (x[..., :3].min(axis=2) > 200)).any(axis=1)).sum())
    else:                                   # a box that grows by a line, anchored at the bottom
        rows = lambda x: int(((x[..., 3] > 200).any(axis=1)).sum())
    assert rows(a) > rows(b), style
    assert a[:6, :, 3].max() == 0                                      # and still inside the canvas


def test_up_next_breaks_before_the_joiner():
    lines, _ = name_lines("KERRI CHANDLER B2B AÏSHA DEVI WITH STUDIO OJO DE AGUA", LINE, 52, 900)
    assert lines == ["KERRI CHANDLER", "B2B AÏSHA DEVI WITH STUDIO OJO DE AGUA"]
    for st in ("", "red", "white"):
        assert len(_bands(render_upnext("Kerri Chandler b2b Aïsha Devi with Studio Ojo de Agua", "9 PM PT", st),
                          red_only=st == "red")) == 2, st


def test_top_layers_stay_420_and_wrong_sizes_never_reach_the_compositor():
    assert TOP_LAYER_H == 420
    assert render_credit_refined("Paid partnership", "Brand", "", "red").size == (CANVAS_W, TOP_LAYER_H)
    assert render_camera_caption("PCH, Malibu", "Caltrans", "").size == (CANVAS_W, TOP_LAYER_H)
    gi = pytest.importorskip("gi")
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    from club66_engine.playout import Graphic, Programme
    pushed = []
    g = Graphic("sponsor", None, kind="card", h=TOP_LAYER_H)
    g.appsrc = type("A", (), {"emit": lambda self, *a: pushed.append(a)})()
    Programme.set_card(None, g, bytes(CANVAS_W * CANVAS_H * 4))               # a 540 image on a 420 layer: dropped
    assert pushed == []
    Programme.set_card(None, g, bytes(CANVAS_W * TOP_LAYER_H * 4))
    assert len(pushed) == 1
