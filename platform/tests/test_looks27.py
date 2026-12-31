"""The 2027 looks (Fog, Window, Spectrum; Director, 29 Dec: "add all 3") on air: the cards, Up next, the partner credit
and the camera credit drawn in tabs on the design system's grid (station/sets), and station screens of their own.

- Tabs bleed off the edge they are anchored to; the type's ink sits on the title-safe line (96 px; 1824 px right).
- A name on two lines keeps clear space between the lines, accents included.
- Up next stands clear of the corner bug; long names stay inside the canvas.
- The older looks' partner credits land on the same frame pixels after the sponsor layer moved to the right edge.
- Each look names its own version of every station screen; the screens follow the look, and a restart opens them in it.
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "engine" / "assets"
LOOKS = ("fog", "window", "spectrum")
PAPER, INK, BLUE = (247, 247, 244), (11, 11, 12), (28, 43, 230)


def _np(img):
    np = pytest.importorskip("numpy")
    return np, np.asarray(img).astype(int)


def _ink_cols(a, np, rows, colour=INK, tol=40):
    """Columns holding the colour's solid pixels within the given rows."""
    band = a[rows[0]:rows[1]]
    m = (band[..., 3] > 200) & (np.abs(band[..., :3] - np.array(colour)).max(axis=2) < tol)
    return np.where(m.any(axis=0))[0]


def test_the_2027_looks_are_on_air_looks():
    pytest.importorskip("PIL")
    from club66_engine.cards import LOOKS27, STYLES
    assert set(LOOKS27) == set(LOOKS) and all(k in STYLES for k in LOOKS)


@pytest.mark.parametrize("style", LOOKS)
def test_the_card_is_a_stack_of_tabs_with_its_type_on_the_title_safe_line(style):
    pytest.importorskip("PIL")
    from club66_engine.cards import CANVAS_H, CANVAS_W, render_card
    img = render_card("Hurricane Richard", "Two Years · Live from Los Angeles", ASSETS / "logo.png", style=style, visual="Lumen")
    assert img.size == (CANVAS_W, CANVAS_H) and img.mode == "RGBA"
    np, a = _np(img)
    # The name's tab: paper, from the frame's left edge (the canvas's x 0) to 24 px past the name's ink.
    paper = (a[..., 3] == 255) & (np.abs(a[..., :3] - np.array(PAPER)).max(axis=2) < 3)
    rows = np.where(paper[:, 0])[0]
    assert len(rows) > 80, "no paper tab bleeding from the left edge"
    name_rows = (rows.min(), rows.max() + 1) if style == "fog" else None
    # The name's ink starts on the title-safe line (96), within a pixel of antialiasing.
    ink = _ink_cols(a, np, name_rows or (rows.min(), rows.max() + 1))
    assert 95 <= ink.min() <= 97, ink.min()
    # Nothing at the top of the canvas (the engine fades the layer in; no straight cut shows).
    assert a[0, :, 3].max() <= 3
    if style == "window":                       # Window's label and meta tabs are the #024 blue with white type
        blue = (a[..., 3] == 255) & (np.abs(a[..., :3] - np.array(BLUE)).max(axis=2) < 3)
        assert blue[:, 0].sum() > 40


@pytest.mark.parametrize("style", LOOKS)
def test_a_name_on_two_lines_keeps_clear_space_between_its_lines(style):
    pytest.importorskip("PIL")
    from club66_engine.cards import render_card
    img = render_card("Kerri Chandler B2B Aïsha Devi", "", ASSETS / "logo.png", style=style)
    np, a = _np(img)
    dark = (a[..., 3] > 200) & (a[..., :3].max(axis=2) < 90)
    rows = dark[:, 96:1300].any(axis=1)
    runs, inside = [], False                         # runs of rows holding ink: label (window: white), name lines
    for y, v in enumerate(rows):
        if v and not inside:
            start, inside = y, True
        elif not v and inside:
            runs.append((start, y)); inside = False
    tall = [r for r in runs if r[1] - r[0] > 40]
    assert len(tall) == 2, runs                     # two name lines, each its own run: Ï's dots never touch the line above
    assert tall[1][0] - tall[0][1] >= 3


@pytest.mark.parametrize("style", LOOKS)
def test_up_next_mirrors_the_card_at_the_right_edge_on_its_baseline(style):
    pytest.importorskip("PIL")
    from club66_engine.cards import CANVAS_W, CANVAS_Y, render_upnext
    from club66_engine.cards27 import UPNEXT_BOTTOM
    img = render_upnext("Jackie C", "21:40 PT  ·  in 12 min", style)
    np, a = _np(img)
    opaque = a[..., 3] > 200
    assert opaque[:, CANVAS_W - 1].any()                                   # bleeds off the right edge
    # its foot on the artist card's line (984): the engine hides the corner bug while Up next is on (playout)
    assert UPNEXT_BOTTOM == 984 and np.where(opaque.any(axis=1))[0].max() == UPNEXT_BOTTOM - CANVAS_Y - 1
    paper = (a[..., 3] == 255) & (np.abs(a[..., :3] - np.array(PAPER)).max(axis=2) < 3)
    rows = np.where(paper[:, CANVAS_W - 1])[0]
    band = a[rows.min():rows.max() + 1]
    ink = np.where(((band[..., 3] > 200) & (band[..., :3].max(axis=2) < 160)).any(axis=0))[0]   # dark ink, edges included
    assert 1822 <= (1920 - CANVAS_W) + ink.max() <= 1825                  # the name's ink ends on the title-safe line


@pytest.mark.parametrize("style", LOOKS)
def test_long_names_stay_inside_the_canvas(style):
    pytest.importorskip("PIL")
    from club66_engine.cards import CANVAS_W, render_card, render_upnext
    long = "The Extraordinarily Long Collective Name Featuring Everyone"
    for img, side in ((render_card(long, "Live", ASSETS / "logo.png", style=style), "left"), (render_upnext(long, "21:40 PT", style), "right")):
        np, a = _np(img)
        dark = np.where(((a[..., 3] > 200) & (a[..., :3].max(axis=2) < 90)).any(axis=0))[0]
        assert dark.min() >= 20 and dark.max() < CANVAS_W - 20


@pytest.mark.parametrize("style", LOOKS)
def test_the_credits_are_tabs_from_their_edges(style):
    pytest.importorskip("PIL")
    from club66_engine.cards import CANVAS_W, TOP_LAYER_H, render_camera_caption, render_credit_refined
    credit = render_credit_refined("In partnership with", "+s", "surdam.us", style)
    camera = render_camera_caption("Hollywood Sign, Griffith Park", "Recorded 24 Dec, 14:05 PST", style)
    for img, edge in ((credit, CANVAS_W - 1), (camera, 0)):
        assert img.size == (CANVAS_W, TOP_LAYER_H)
        np, a = _np(img)
        assert (a[:, edge, 3] > 200).any()
    np, a = _np(camera)
    assert np.where(a[:, 0, 3] > 200)[0].min() == 96                       # the camera credit's top on the title-safe line
    np, a = _np(credit)
    assert np.where(a[:, CANVAS_W - 1, 3] > 200)[0].min() == 96 - 48       # the credit's too (its layer is at y 48)


def test_the_older_credits_keep_their_place_on_the_frame():
    """The sponsor layer reaches the frame's right edge now (x 1920 - CANVAS_W); the older looks' credits are drawn
    80 px further left in it, so they land where they were: the refined credit's type ends 16 px inside 1840, the
    original panel at 1840."""
    pytest.importorskip("PIL")
    from club66_engine.cards import CANVAS_W, render_credit, render_credit_refined
    x0 = 1920 - CANVAS_W
    for style in ("line", "red", "white"):
        np, a = _np(render_credit_refined("In partnership with", "+s", "surdam.us", style))
        cols = np.where((a[..., 3] > 240).any(axis=0))[0]
        assert 1815 <= x0 + cols.max() <= 1825, (style, x0 + cols.max())
    np, a = _np(render_credit("In partnership with", "+s"))
    assert x0 + np.where((a[..., 3] > 240).any(axis=0))[0].max() == 1839


def test_each_look_names_its_own_version_of_every_station_screen():
    manifest = json.loads((ASSETS / "manifest.json").read_text())
    for look in LOOKS:
        files = manifest["looks"][look]["station"]
        assert set(files) == set(manifest["station"])
        for sid, name in files.items():
            assert (ASSETS / name).exists() and name != manifest["station"][sid]["file"] and name.endswith(f"-{look}.mp4")
        assert "photosafe max" in manifest["looks"][look]["source"]


def _playout():
    gi = pytest.importorskip("gi")
    try:
        gi.require_version("Gst", "1.0")
    except ValueError:
        pytest.skip("GStreamer bindings missing")
    from gi.repository import Gst
    Gst.init(None)
    from club66_engine import playout
    return playout


def _worker(playout, tmp_path, look=None):
    _, stations, _ = playout.load_assets(ASSETS, None)
    state_dir = tmp_path / "state"
    state_dir.mkdir(exist_ok=True)
    if look:
        (state_dir / "card-style").write_text(look)
    return playout.Worker(stations, str(tmp_path / "out.flv"), [], "token", state_dir=state_dir)


@pytest.mark.parametrize("look", LOOKS)
def test_the_station_screens_follow_the_2027_looks(tmp_path, look, monkeypatch):
    playout = _playout()
    monkeypatch.setattr(playout.Worker, "_night", staticmethod(lambda now=None: False))   # by day (Fog has a night ground)
    w = _worker(playout, tmp_path, look)                       # a restart opens the screens in the remembered look
    screens = [s for s in w.sources.values() if getattr(s, "look_paths", None)]
    assert w.card_style == look and screens and all(s.file_path.endswith(f"-{look}.mp4") for s in screens)
    assert w.set_card_style("line")[0]                          # a look without files of its own: the standard ones
    w._station_look_tick(1e9)
    assert all(s.file_path == s.look_paths[None] for s in screens)
    assert w.set_card_style(look)[0]
    w._station_look_tick(2e9)
    assert all(s.file_path.endswith(f"-{look}.mp4") for s in screens)


def test_the_partner_layer_reaches_the_right_edge(tmp_path):
    playout = _playout()
    pytest.importorskip("PIL")
    _, stations, _ = playout.load_assets(ASSETS, None)
    (tmp_path / "state").mkdir()
    w = playout.Worker(stations, str(tmp_path / "out.flv"), [], "token", state_dir=tmp_path / "state", assets=ASSETS)
    from club66_engine.cards import CANVAS_W
    assert w.graphics["sponsor"].x + CANVAS_W == 1920 and w.graphics["sponsor"].y == 48


def test_master_control_offers_the_2027_looks():
    html = (ROOT / "engine" / "club66_engine" / "console.html").read_text()
    for look in LOOKS:
        assert f'data-style="{look}"' in html


@pytest.mark.parametrize("style", LOOKS)
def test_next_set_reads_on_a_phone_and_keeps_its_corner(style):
    """Next set airs over the Intermission screen only, where viewers wait for it: its label 30 px and its time 52 px
    (the screens' own line); its stack stands from y 637 at most (a name on two lines), under the screens' NEXT_TOP
    (560) by one 72 px row, and never reaches Spectrum's foot step (x 1118)."""
    pytest.importorskip("PIL")
    from club66_engine.cards import render_card
    from club66_engine import cards27
    img = render_card("Kerri Chandler B2B Aïsha Devi", "23:10 PT · in 4:32", ASSETS / "logo.png", label="Next set", style=style)
    np, a = _np(img)
    rows = np.where((a[..., 3] > 200).any(axis=1))[0]
    cols = np.where((a[..., 3] > 200).any(axis=0))[0]
    assert 540 + rows.min() >= 560 + 72 and cols.max() < 1118
    small = cards27._small("Next set", cards27.META)[0]
    assert small.size == 30 and cards27.LINE[1] == 52


def test_the_2027_cards_slide_in_from_their_edge_at_full_opacity():
    """Fog, Window, Spectrum: the card travels its full width in from the edge its tabs bleed off, opaque, on the design's
    ease, and back out the same way; every other look keeps the 450 ms fade with a 40 px slide."""
    playout = _playout()
    from club66_engine.cards import CANVAS_W
    alpha, xs = playout.card_motion_points(True, 0, "card:file:a", "slide", 450)
    assert alpha == [(0, 1.0)] and xs[0] == (0, -CANVAS_W) and xs[-1] == (playout.SLIDE_IN_MS, 0)
    assert all(b[1] >= a[1] for a, b in zip(xs, xs[1:]))                       # it only travels in
    assert xs[1][1] - xs[0][1] < 0.05 * CANVAS_W                              # slow away: under 5% in the first eighth
    assert xs[-1][1] - xs[-2][1] < 0.02 * CANVAS_W                            # a long settle into place
    alpha, xs = playout.card_motion_points(True, 520, "upnext", "slide", 450)
    assert xs[0] == (0, 520 + CANVAS_W) and xs[-1][1] == 520                   # Up next: in from the right
    alpha, xs = playout.card_motion_points(False, 0, "next", "slide", 450)
    assert xs[-1][1] == -CANVAS_W and alpha[-1][1] == 0.0 and alpha[1] == (playout.SLIDE_OUT_MS, 1.0)
    assert playout.card_motion_points(True, 0, "card:x", "fade", 450) == ([(0, 0.0), (450, 1.0)], [(0, -40), (450, 0)])


def test_the_card_motion_follows_the_look(tmp_path):
    playout = _playout()
    pytest.importorskip("PIL")
    _, stations, _ = playout.load_assets(ASSETS, None)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "card-style").write_text("fog")
    w = playout.Worker(stations, str(tmp_path / "out.flv"), [], "token", state_dir=tmp_path / "state", assets=ASSETS)
    assert w.programme.card_motion == "slide"                                 # the remembered look, from the start
    w.set_card_style("line")
    assert w.programme.card_motion == "fade"
    w.set_card_style("spectrum")
    assert w.programme.card_motion == "slide"


def _lufs(path) -> float:
    import subprocess
    out = subprocess.run(["ffmpeg", "-nostdin", "-i", str(path), "-vn", "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    tail = out[out.rindex("Summary:"):]
    return float(tail.split("I:")[1].split("LUFS")[0])


def test_the_2027_station_screens_carry_the_bed_alone():
    """No TWO YEARS voice under #024: the bed alone, mastered to -41 LUFS (about -32 LUFS on air after the leveller's
    +9 dB maximum, as under the voice). A voiced track measures about -24."""
    import shutil
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg missing")
    manifest = json.loads((ASSETS / "manifest.json").read_text())
    for look in LOOKS:
        assert "no voice" in manifest["looks"][look]["source"]
        for name in manifest["looks"][look]["station"].values():
            assert abs(_lufs(ASSETS / name) + 41) <= 1.0, name


# ---------------------------------------------------------------- the ident and the night ground (Director, 30 Dec)
def _cmd(op, **kw):
    import uuid
    from club66_engine.state import Command, Origin
    return Command(op=op, origin=Origin.OPERATOR, actor="test", idempotency_key=f"k{uuid.uuid4()}", authorized=True, **kw)


def test_the_idents_are_transparent_overlays_without_sound():
    """Director, 31 Dec: "the idents won't have sound during broadcast when music is playing". Each look's ident is a
    VP9 file with alpha and no sound track at all."""
    import shutil, subprocess
    if not shutil.which("ffprobe"):
        pytest.skip("ffprobe missing")
    ident = json.loads((ASSETS / "manifest.json").read_text())["ident"]
    assert ident["overlay"] is True and ident["sound"] is False and set(ident["looks"]) == set(LOOKS)
    for name in ident["looks"].values():
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name:stream_tags=alpha_mode",
                              "-of", "compact", str(ASSETS / name)], capture_output=True, text=True).stdout
        assert "codec_type=video" in out and "alpha_mode=1" in out and "codec_type=audio" not in out, (name, out)


def test_the_ident_layer_is_over_a_sets_picture_only():
    playout = _playout()
    from dataclasses import replace
    from club66_engine.state import EngineState, Output
    s = replace(EngineState(), output=Output.ON, graphics=frozenset({playout.IDENT}))
    assert playout.layer_shown(playout.IDENT, False, replace(s, video_bus="live:artist-a"))
    for bus in ("station:loop", "station:starting", playout.SAFE_VIDEO):        # the screens carry the brand themselves
        assert not playout.layer_shown(playout.IDENT, False, replace(s, video_bus=bus))
    assert not playout.layer_shown(playout.IDENT, False, replace(s, output=Output.STOPPED_LATCHED, video_bus="live:artist-a"))


def test_the_ident_plays_once_over_the_music_and_never_touches_the_sound(tmp_path):
    playout = _playout()
    from dataclasses import replace
    from gi.repository import GLib
    from club66_engine.state import Op, Output
    _, stations, _ = playout.load_assets(ASSETS, None)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "card-style").write_text("fog")
    _, _, graphics = playout.load_assets(ASSETS, None)
    w = playout.Worker(stations, str(tmp_path / "out.flv"), graphics, "token", state_dir=tmp_path / "state", assets=ASSETS)
    g = w.graphics[playout.IDENT]
    assert (g.w, g.h) == (1920, 1080) and g.kind == "card" and set(g.ident_files) == set(LOOKS)
    w.engine.state = replace(w.engine.state, output=Output.ON, video_bus="station:loop", audio_bus="station:loop")   # any bus: it never changes them
    try:
        w.programme.pipeline.set_state(__import__("gi.repository.Gst", fromlist=["Gst"]).State.PLAYING)
        assert w.submit(_cmd(Op.GRAPHIC_ON, value=playout.IDENT)).accepted
        loop = GLib.MainLoop(); GLib.timeout_add(1500, loop.quit); loop.run()
        assert w._ident_pipe is not None and w._ident_frames > 10           # decoding into the layer, in step
        assert (w.engine.state.video_bus, w.engine.state.audio_bus) == ("station:loop", "station:loop")   # sound untouched
        assert w.submit(_cmd(Op.GRAPHIC_OFF, value=playout.IDENT)).accepted
        loop = GLib.MainLoop(); GLib.timeout_add(300, loop.quit); loop.run()
        assert w._ident_pipe is None
        w.set_card_style("red")                                     # a look without its own ident: refused
        assert w.submit(_cmd(Op.GRAPHIC_ON, value=playout.IDENT)).reason == "no ident in this look"
    finally:
        w._ident_stop()
        w.programme.pipeline.set_state(__import__("gi.repository.Gst", fromlist=["Gst"]).State.NULL)


def test_fog_turns_to_its_night_ground_after_midnight(tmp_path, monkeypatch):
    playout = _playout()
    from datetime import datetime
    from zoneinfo import ZoneInfo
    la = ZoneInfo("America/Los_Angeles")
    assert playout.Worker._night(datetime(2027, 1, 23, 1, 30, tzinfo=la).timestamp())
    assert not playout.Worker._night(datetime(2027, 1, 22, 23, 30, tzinfo=la).timestamp())
    w = _worker(playout, tmp_path, "fog")
    monkeypatch.setattr(playout.Worker, "_night", staticmethod(lambda now=None: True))
    assert w._station_look() == "fog-night"
    w._station_look_tick(1e9)
    assert w.sources["station:loop"].file_path.endswith("loop-fog-night.mp4")
    w.set_card_style("window")                                   # only Fog has a night ground
    assert w._station_look() == "window"


def test_the_cards_are_set_in_helvetica_one_weight(monkeypatch):
    """The TWO YEARS face, Helvetica (Neue) Bold, one weight: a licensed copy where CLUB66 installs one
    (CLUB66_HELVETICA_BOLD), else TeX Gyre Heros Bold (URW's Helvetica), never Inter where either is there."""
    pytest.importorskip("PIL")
    import importlib
    from club66_engine import cards27
    path, _ = cards27.FACE
    if path is None:
        pytest.skip("no Helvetica on this machine (fonts-texgyre)")
    assert "heros" in path.lower() or "helvetica" in path.lower()
    labels = {cards27.Line("NOW PLAYING", cards27.LABEL).font.path, cards27.Line("NAME", cards27.NAME, display=True).font.path}
    assert labels == {path}                                              # one face for every line
    monkeypatch.setenv("CLUB66_HELVETICA_BOLD", path + ":0")             # a licensed file wins when it is given
    assert cards27._face_path() == (path, 0)
    monkeypatch.setenv("CLUB66_HELVETICA_BOLD", "/nonexistent/HelveticaNeue.ttc:3")
    assert cards27._face_path()[0] == path                              # a missing one is ignored
