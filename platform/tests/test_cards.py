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
