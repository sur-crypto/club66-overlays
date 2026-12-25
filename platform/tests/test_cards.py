"""On-air looks: every style draws on the same fixed canvas (the compositor's caps never change), long names fit."""
from pathlib import Path

import pytest

pytest.importorskip("PIL")
from club66_engine.cards import CANVAS_H, CANVAS_W, STYLES, render_card  # noqa: E402

LOGO = Path(__file__).resolve().parents[1] / "engine" / "assets" / "logo.png"


@pytest.mark.parametrize("style", sorted(STYLES))
def test_every_style_same_canvas_and_draws_something(style):
    img = render_card("Aïsha Devi", "Live audio set", LOGO, "Now playing", style=style, visual="Lumen", date="18.12.2026")
    assert img.size == (CANVAS_W, CANVAS_H) and img.mode == "RGBA"
    assert img.getbbox() is not None                       # not empty


@pytest.mark.parametrize("style", ["dark", "light", "grid"])
def test_long_names_stay_on_the_canvas(style):
    img = render_card("A" * 60, "x", LOGO, style=style)
    box = img.getbbox()
    assert box[2] < CANVAS_W - 20                         # never runs off the right edge


# ---- refined on-air looks (design pass, 11 December)
def test_refined_styles_are_registered():
    from club66_engine.cards import STYLES, REFINED
    for k in ("line", "glass", "type"):
        assert k in REFINED and k in STYLES


def test_refined_cards_keep_the_fixed_canvas_and_fade_at_its_edges():
    from club66_engine.cards import render_card, CANVAS_W, CANVAS_H
    logo = Path(__file__).resolve().parents[1] / "engine" / "assets" / "logo.png"
    for st in ("line", "glass", "type"):
        im = render_card("DJ Dan", "Live from Los Angeles", logo, style=st, kind="live", date="18.12.26")
        assert im.size == (CANVAS_W, CANVAS_H)
        a = im.getchannel("A")
        top = max(a.getpixel((x, 0)) for x in range(0, CANVAS_W, 7))
        right = max(a.getpixel((CANVAS_W - 1, y)) for y in range(0, CANVAS_H, 7))
        assert top <= 3 and right <= 3, (st, top, right)      # no straight cut where the compositor places it


def test_refined_long_names_stay_inside_the_canvas():
    from club66_engine.cards import render_card, CANVAS_W
    logo = Path(__file__).resolve().parents[1] / "engine" / "assets" / "logo.png"
    im = render_card("The Extraordinarily Long Collective Name Featuring Everyone", "Live", logo, style="type")
    bbox = im.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
    assert bbox and bbox[2] < CANVAS_W - 20


def test_refined_partner_credit_keeps_the_brand_lettering_and_canvas():
    from club66_engine.cards import TOP_LAYER_H, render_credit_refined
    img = render_credit_refined("In partnership with", "+s", "surdam.us")
    assert img.size == (CANVAS_W, TOP_LAYER_H)              # its own 420 px layer (top-anchored; 24 Dec)
    bbox = img.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
    assert bbox and bbox[0] > CANVAS_W // 2                 # right-aligned in the top-right layer


def test_partner_credit_follows_the_look(monkeypatch):
    pytest.importorskip("gi")
    import types
    from club66_engine import playout
    drawn = []
    w = types.SimpleNamespace(sponsor_auth={"id": "p1", "disclosure": "In partnership with", "name": "+s", "display_url": ""},
                              graphics={"sponsor": object()}, cards_ok=True, card_style="line",
                              programme=types.SimpleNamespace(set_card=lambda g, b: drawn.append(b)))
    playout.Worker._draw_credit(w)
    w.card_style = "dark"
    playout.Worker._draw_credit(w)
    assert len(drawn) == 2 and drawn[0] != drawn[1]


@pytest.mark.parametrize("style", ["line", "glass", "type"])
def test_refined_cards_keep_the_visual_contributor_credit(style):
    """Design Direction 07: music and visual contributor credits. A credited VJ's name must reach the card."""
    without = render_card("DJ Dan", "TWO YEARS · club66.tv", LOGO, style=style, visual=None)
    with_vj = render_card("DJ Dan", "TWO YEARS · club66.tv", LOGO, style=style, visual="Lumen")
    assert with_vj.tobytes() != without.tobytes()
    a0, a1 = without.getchannel("A").getbbox(), with_vj.getchannel("A").getbbox()
    assert a1[1] < a0[1] or a1[3] > a0[3] or a1[2] != a0[2]      # an extra line, not a silent no-op
