"""Red look ("Independent Transmission", the event's red poster set) on air: the cards, the station screens, and the
switch that turns it on by itself for the last sets of the night.

- The red cards draw #FF1717 type on the same fixed canvas as every look, with no straight cut at the canvas edges.
- The station screens have red versions beside the standard ones; each follows the look, but only once it has been
  off the programme for a moment, so a picture never changes under the viewers.
- "Red for the last N sets" turns the look red once, at the start of the first of those sets in the running order;
  an operator who then picks another look keeps it, across a restart too. Off (0) unless set.
"""
import json
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "engine" / "assets"
RED = (255, 23, 23)


# ---------------------------------------------------------------- cards
def _red_share(img) -> float:
    """Of the card's solid, bright text pixels, the share that is red (anti-aliased edges over the dark halo included)."""
    px = [p for p in img.getdata() if p[3] > 240 and max(p[:3]) > 150]
    red = [p for p in px if p[1] < 0.25 * p[0] and p[2] < 0.25 * p[0]]
    return len(red) / max(1, len(px))


def test_red_cards_are_poster_red_on_the_fixed_canvas():
    pytest.importorskip("PIL")
    from club66_engine.cards import CANVAS_H, CANVAS_W, TOP_LAYER_H, RED as CARD_RED, STYLES, render_card, render_credit_refined, render_upnext
    assert "red" in STYLES and CARD_RED == RED
    cards = (render_card("Hurricane Richard", "Two Years · Live from Los Angeles", ASSETS / "logo.png", style="red", visual="Lumen"),
             render_card("Jackie C", "21:40 PT", ASSETS / "logo.png", label="Next set", style="red"))
    others = (render_upnext("Jackie C", "21:40 PT · in 12 min", "red"),
              render_credit_refined("In partnership with", "+s", "surdam.us", "red"))
    # Every red-look graphic: the name in the poster red, the small lines in white (Director, 11 Dec: legibility;
    # the up next and partner credit followed on 11 Dec evening, found while checking the real lineup).
    for img, share in zip(cards + others, (0.5, 0.5, 0.5, 0.1)):    # the credit's name is the short mark "+s"
        white = [p for p in img.getdata() if p[3] > 240 and min(p[:3]) > 230]
        assert white, "the small lines are not white"
        assert _red_share(img) > share, "the name is not red"
    for img in cards + others:
        # Cards are drawn on the card canvas; the partner credit (top-anchored) on its own 420 px layer (24 Dec).
        assert img.size in ((CANVAS_W, CANVAS_H), (CANVAS_W, TOP_LAYER_H)) and img.mode == "RGBA"
        top = Counter(p[:3] for p in img.getdata()                  # the red that is used is the poster's own red
                      if p[3] == 255 and p[0] > 150 and p[1] < 0.25 * p[0]).most_common(1)[0][0]
        assert all(abs(c - r) <= 2 for c, r in zip(top, RED)), top                           # the poster's own red
        a = img.getchannel("A")
        assert max(a.getpixel((x, 0)) for x in range(0, CANVAS_W, 7)) <= 3        # no straight cut at the top
    card = render_card("Hurricane Richard", "x", ASSETS / "logo.png", style="red")
    right = max(card.getchannel("A").getpixel((CANVAS_W - 1, y)) for y in range(0, CANVAS_H, 7))
    assert right <= 3                                                             # ...or at the right edge
    # Every other look keeps its own colours: up next and the credit stay white without the red look.
    assert _red_share(render_upnext("Jackie C", "21:40 PT")) < 0.05


def test_red_long_names_stay_inside_the_canvas():
    pytest.importorskip("PIL")
    from club66_engine.cards import CANVAS_W, render_card, render_upnext
    for img in (render_card("The Extraordinarily Long Collective Name Featuring Everyone", "Live", ASSETS / "logo.png", style="red"),
                render_upnext("The Extraordinarily Long Collective Name Featuring Everyone", "21:40 PT", "red")):
        bbox = img.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
        assert bbox and bbox[0] >= 0 and bbox[2] < CANVAS_W - 20


# ---------------------------------------------------------------- engine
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


def _worker(playout, tmp_path, state="state", **kw):
    _, stations, _ = playout.load_assets(ASSETS, None)
    state_dir = tmp_path / state
    state_dir.mkdir(exist_ok=True)
    return playout.Worker(stations, str(tmp_path / "out.flv"), [], "token", state_dir=state_dir, **kw)


def _run(seconds: float) -> None:
    from gi.repository import GLib
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


def test_the_manifest_names_a_red_version_of_every_station_screen():
    manifest = json.loads((ASSETS / "manifest.json").read_text())
    red = manifest["looks"]["red"]["station"]
    assert set(red) == set(manifest["station"])
    for sid, name in red.items():
        assert (ASSETS / name).exists() and name != manifest["station"][sid]["file"]


def test_station_screens_follow_the_look_only_while_off_air(tmp_path):
    playout = _playout()
    w = _worker(playout, tmp_path)
    loop_, starting = w.sources["station:loop"], w.sources["station:starting"]
    assert loop_.look_paths["red"].endswith("loop-red.mp4") and loop_.file_path.endswith("/loop.mp4")
    try:
        for src in w.sources.values():
            if getattr(src, "look_paths", None):
                src.start()
        _run(1.0)
        # The intermission is on air when the look turns red: the other screens change at once, it waits.
        w.engine.state = replace(w.engine.state, video_bus="station:loop", audio_bus="station:loop")
        t = time.monotonic()
        w._station_look_tick(t)
        assert w.set_card_style("red")[0]
        assert starting.file_path.endswith("starting-red.mp4")
        assert loop_.file_path.endswith("/loop.mp4") and w.station_look_pending == ["station:loop"]
        assert _state(w)["look"]["pending"] == ["station:loop"]
        # Still on air a minute later: still waiting.
        w._station_look_tick(t + 60)
        assert loop_.file_path.endswith("/loop.mp4")
        # Off air (the next set taken): it changes only after the hold, so a fade-out never shows the switch.
        w.engine.state = replace(w.engine.state, video_bus="safe:slate", audio_bus="safe:silence")
        w._station_look_tick(t + 60.5)
        assert loop_.file_path.endswith("/loop.mp4")
        w._station_look_tick(t + 60 + w.STATION_HOLD_S + 0.1)
        assert loop_.file_path.endswith("loop-red.mp4") and w.station_look_pending == []
        uri = loop_.pipeline.get_by_name("d").get_property("uri")
        assert uri.endswith("loop-red.mp4")
        # The re-pointed screen keeps playing: fresh pictures from the red file.
        before = loop_.last_video
        _run(1.0)
        assert loop_.last_video > before and time.monotonic() - loop_.last_video < 0.5
        # Back to another look: the standard screens again (all off air now).
        w.set_card_style("line")
        w._station_look_tick(t + 70)
        assert all(s.file_path == s.look_paths[None] for s in w.sources.values() if getattr(s, "look_paths", None))
    finally:
        for src in w.sources.values():
            if src.pipeline is not None:
                src.stop()


def test_a_restart_opens_the_station_screens_in_the_remembered_look(tmp_path):
    playout = _playout()
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "card-style").write_text("red")
    w = _worker(playout, tmp_path)
    assert w.card_style == "red"
    # every station screen (the 2027 looks' ident is not one of the red look's: it is refused there)
    assert all(s.file_path.endswith("-red.mp4") for s in w.sources.values()
               if getattr(s, "look_paths", None) and s.sid != playout.IDENT)


def _state(w) -> dict:
    return json.loads(json.dumps(w.status()))


def _show(w, n_sets=8, start=None, length=3600):
    start = time.time() + 3600 if start is None else start
    w.timeline.slots = [{"id": f"s{i}", "lane": "music", "start": start + i * length, "end": start + (i + 1) * length,
                         "source": f"file:set{i}", "name": f"Artist {i + 1}"} for i in range(n_sets)]
    return start


def test_red_for_the_last_sets_turns_red_once_when_the_first_of_them_starts(tmp_path):
    playout = _playout()
    w = _worker(playout, tmp_path)
    assert w.peak_red_last == 0                            # off unless set
    start = _show(w)
    w._peak_tick(start + 7 * 3600)                         # inside the last set, but the switch is off
    assert w.card_style == "dark"

    assert w.set_peak(3) == (True, "")
    peak_from = start + 5 * 3600                           # the 6th of 8 sets
    assert _state(w)["look"]["peak"] == {"last_sets": 3, "from": peak_from, "name": "Artist 6", "applied": False}
    w._peak_tick(peak_from - 1)
    assert w.card_style == "dark"
    w._peak_tick(peak_from)
    assert w.card_style == "red"
    assert w.audit[-1]["op"] == "card_style" and w.audit[-1]["origin"] == "supervisor" and w.audit[-1]["value"] == "red"
    assert _state(w)["look"]["peak"]["applied"] is True

    # The operator picks another look: it stays, tick after tick, and after a restart.
    w.set_card_style("line")
    w._peak_tick(peak_from + 60)
    assert w.card_style == "line"
    w2 = _worker(playout, tmp_path)
    w2.timeline.slots = w.timeline.slots
    assert w2.peak_red_last == 3
    w2._peak_tick(peak_from + 120)
    assert w2.card_style == "line"

    # A new setting (or a new running order) applies again, at once if the show is already inside it.
    w2.set_peak(4)
    w2._peak_tick(peak_from + 180)
    assert w2.card_style == "red"
    # Not on another night: long after the last set ends, nothing changes by itself.
    w2.set_card_style("line")
    w2.set_peak(2)
    w2._peak_tick(start + 8 * 3600 + w2.PEAK_AFTER_S + 1)
    assert w2.card_style == "line"


def test_red_for_the_last_sets_with_a_short_running_order_and_bad_values(tmp_path):
    playout = _playout()
    w = _worker(playout, tmp_path, peak_red_last=4)
    assert w.peak_red_last == 4                            # from --red-last-sets
    start = _show(w, n_sets=2)
    assert _state(w)["look"]["peak"]["from"] == start      # fewer sets than N: from the first
    for bad in (-1, 9, "x", None):
        assert w.set_peak(bad)[0] is False
    assert w.peak_red_last == 4
    w.set_peak(0)
    w._peak_tick(start + 10)
    assert w.card_style == "dark" and _state(w)["look"]["peak"]["from"] is None


def test_two_years_lineup_stays_title_safe_in_the_red_look():
    """The real TWO YEARS names (poster, 11 Dec), including the two-artist entry, inside the 90% title-safe area of
    the 1920x1080 frame: now playing at the bottom left, up next at the bottom right (the engine's placements)."""
    pytest.importorskip("PIL")
    from club66_engine.cards import CANVAS_H, CANVAS_W, TOP_LAYER_H, render_card, render_upnext
    names = ["PRINCIPLEASURE", "RUBNOISE", "PXCLB", "SMPL. + ELMASAN", "MTHD", "JACKIE C", "IF U MOUSTACHE",
             "HURRICANE RICHARD"]
    for n in names:
        for img, (ox, oy) in ((render_card(n, "TWO YEARS · club66.tv", ASSETS / "logo.png", style="red"), (0, 1080 - CANVAS_H)),
                              (render_upnext(n, "21:30 PT", "red"), (1920 - CANVAS_W, 1080 - CANVAS_H))):
            px = img.load()
            xs = [x for x in range(0, CANVAS_W, 2) for y in range(0, CANVAS_H, 3)
                  if px[x, y][3] > 200 and max(px[x, y][:3]) > 150]             # the type, not the halo
            ys = [y for x in range(0, CANVAS_W, 2) for y in range(0, CANVAS_H, 3)
                  if px[x, y][3] > 200 and max(px[x, y][:3]) > 150]
            assert xs, n
            assert 96 <= min(xs) + ox and max(xs) + ox <= 1824, (n, min(xs) + ox, max(xs) + ox)
            assert 54 <= min(ys) + oy and max(ys) + oy <= 1026, (n, min(ys) + oy, max(ys) + oy)


# ---------------------------------------------------------------- white look (Director, 24 Dec)
def test_white_look_is_the_poster_look_in_white():
    """The red poster look in white: the same heavy type, layout and canvas for the artist card, Next set, Up next,
    the partner credit and the camera credit; no poster red anywhere in it."""
    pytest.importorskip("PIL")
    from club66_engine.cards import (CANVAS_H, CANVAS_W, STYLES, TOP_LAYER_H, render_camera_caption, render_card,
                                     render_credit_refined, render_upnext)
    assert STYLES["white"] == "White"
    imgs = (render_card("Hurricane Richard", "Two Years · Live from Los Angeles", ASSETS / "logo.png", style="white", visual="Lumen"),
            render_card("Jackie C", "21:40 PT", ASSETS / "logo.png", label="Next set", style="white"),
            render_upnext("Jackie C", "21:40 PT · in 12 min", "white"),
            render_credit_refined("In partnership with", "+s", "surdam.us", "white"),
            render_camera_caption("Hollywood Sign, Los Angeles", "Caltrans · Recorded 24 Dec, 14:05 PST", "white"))
    for img in imgs:
        assert img.size in ((CANVAS_W, CANVAS_H), (CANVAS_W, TOP_LAYER_H)) and img.mode == "RGBA"
        assert _red_share(img) < 0.01, "red in the white look"
        assert [p for p in img.getdata() if p[3] > 240 and min(p[:3]) > 230], "no white type"
        a = img.getchannel("A")
        assert max(a.getpixel((x, 0)) for x in range(0, CANVAS_W, 7)) <= 3        # no straight cut at the top
    # The same type and layout as the red look: the name's glyphs sit in the same place, only the ink changes.
    red = render_card("Hurricane Richard", "Two Years", ASSETS / "logo.png", style="red")
    white = render_card("Hurricane Richard", "Two Years", ASSETS / "logo.png", style="white")
    assert red.getchannel("A").getbbox() == white.getchannel("A").getbbox()


def test_white_look_uses_the_standard_station_screens_and_red_for_the_last_sets_still_means_red(tmp_path):
    playout = _playout()
    w = _worker(playout, tmp_path)
    assert w.set_card_style("white")[0]
    assert w._station_look() == "white"
    w._station_look_tick(time.monotonic())
    # The standard screens are already the poster layout in white on black: the white look plays them.
    assert all(s.file_path == s.look_paths[None] for s in w.sources.values() if getattr(s, "look_paths", None))
    start = _show(w, n_sets=4, start=time.time() - 10)
    w.set_peak(4)
    w._peak_tick(start + 5)
    assert w.card_style == "red"                           # the automatic switch goes to red from the white look too
