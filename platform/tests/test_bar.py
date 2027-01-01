"""The bar (Director, 31 Dec 2026): the 2027 looks' bottom crawl. It carries the picture's credit when the picture
needs one (a camera's, a stock clip's required credit, our archive's label), then the edition and now playing, with
the CLUB66 logo turning between. The camera credit layer gives way to it only while it carries that same credit."""
import json
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from club66_engine import acquire, bar27, visuals

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "engine" / "assets"
LOGO = ASSETS / "logo.png"
NOW = datetime(2026, 12, 31, 7, 5, tzinfo=timezone.utc)


def test_a_cut_puts_the_lead_whole_at_the_left_edge_and_then_it_crawls():
    b = bar27.Bar(LOGO)
    b.set_content("Southern California from space · NOAA/NESDIS STAR · Still · 15 min ago", ["CLUB66 #024 · club66.tv"], 100.0, cut=True)
    assert len(b.frame(100.0)) == bar27.W * bar27.H * 4
    first = next(p for p in b.pieces if p[0] == "text")
    assert first[1] == b._offset(100.0)                                   # the lead starts at the band's left edge
    assert b.visible_text(100.0)[0].startswith("SOUTHERN CALIFORNIA FROM SPACE")
    # it crawls: SPEED px a second, right to left
    assert b._offset(101.0) - b._offset(100.0) == pytest.approx(bar27.SPEED)
    # a new picture cuts: the new lead at the left edge at once
    b.set_content("Visuals · Beeple", ["CLUB66 #024 · club66.tv"], 130.0, cut=True)
    assert b.visible_text(130.0)[0] == "VISUALS · BEEPLE"
    # minutes ticking on (no cut): the screen does not jump; the new words come with the next pass
    shown = b.visible_text(131.0)
    b.set_content("Visuals · Beeple (2)", ["CLUB66 #024 · club66.tv"], 131.0, cut=False)
    assert b.visible_text(131.0)[0] == shown[0]


def test_the_slots_take_turns_and_the_logo_turns_once_a_bar():
    b = bar27.Bar(LOGO)
    b.set_content(None, ["Edition", "Now playing  Maya"], 0.0, cut=True)
    keys = {id(v): k for k, v in b._text.items()}
    texts = [p for p in b.pieces if p[0] == "text" and keys.get(id(p[2])) != "·"]
    order = [keys[id(p[2])] for p in texts][:4]
    assert order == ["EDITION", "NOW PLAYING MAYA", "EDITION", "NOW PLAYING MAYA"]
    # one CLUB66 logo on screen at a time (Director, 1 Jan 2027), with a lead or without, all the way along
    for lead in (None, "Southern California from space · NOAA/NESDIS STAR · Time-lapse · 29 Dec 22:46 – 30 Dec 22:46 PST"):
        b.set_content(lead, ["CLUB66 #024 · 22.01.2027 · club66.tv", "Now playing  Maya Rose B2B DJ Kaito"], 0.0, cut=True)
        seen = []
        for k in range(0, 2400):                                  # 80 s, every 1/30 s
            t = k / 30
            off = b._offset(t); b._fill(off)
            on = [p for p in b.pieces if p[0] == "logo" and p[1] < off + bar27.W and p[1] + b.logo_w > off]
            assert len(on) <= 1, (lead, t, len(on))
            seen += [p[1] for p in on]
        assert len(set(seen)) >= 2                                 # and it does come round
    widths = [rgb.shape[1] for rgb, _ in b._turn]
    assert len(widths) == round(bar27.TURN_S * 30) and max(widths) == b.logo_w and min(widths) <= 2   # edge on, once a turn
    # the logo is black, front and back
    import numpy as np
    rgb, al = b._turn[0]
    assert np.allclose(rgb[al[..., 0] > 0.9], bar27.INK, atol=2)
    assert len(b.pieces) and all(p[0] in ("text", "logo") for p in b.pieces)


def _lib(tmp_path, assets: dict) -> visuals.Library:
    clips = tmp_path / "clips"
    clips.mkdir(exist_ok=True)
    doc = {"assets": {}, "collections": {}, "programme": {}}
    for aid, extra in assets.items():
        f = clips / f"{aid}.mp4"
        f.write_bytes(aid.encode())
        doc["assets"][aid] = {"file": f"clips/{aid}.mp4", "sha256": acquire.sha256(f), "approved": True,
                              "photosensitive_safe": True, "flashes_per_s": 0.1, "credit": "CLUB66",
                              "rights": {"uses": ["live"], "destinations": ["twitch"], "expires": "2027-12-31T00:00:00Z"}, **extra}
    (tmp_path / "library.json").write_text(json.dumps(doc))
    lib = visuals.Library(tmp_path / "library.json", flash_policy="warn")
    lib.captions_ok = True
    return lib


def test_what_the_bar_says_first_follows_the_picture(tmp_path):
    cam = {"source": "goes", "item": "psw", "camera_id": "G18", "place": "Southern California from space", "territory": "CA",
           "tz": "America/Los_Angeles", "operator": "NOAA", "credit": "NOAA/NESDIS STAR", "media": "still", "freshness": "near-live",
           "captured_from": "2026-12-31T06:50:00Z", "captured_to": "2026-12-31T06:50:00Z", "time_source": "x", "approximate": False,
           "fresh_until": "2026-12-31T07:20:00Z"}
    lib = _lib(tmp_path, {
        "cam": {"camera": cam, "rights": {"uses": ["live"], "destinations": ["twitch"], "expires": "2027-12-31T00:00:00Z", "commercial": True}},
        "stock": {"credit": "Beeple", "rights": {"uses": ["live"], "destinations": ["twitch"], "expires": "2027-12-31T00:00:00Z",
                                                 "credit_required": True}},
        "past": {"archive": {"edition": "#019", "date": "2026-06-14"}},
        "loop": {}})
    lead = lambda aid: visuals.bar_lead(lib.assets[aid], NOW)
    assert lead("cam") == "Southern California from space · NOAA/NESDIS STAR · Still · 15 min ago"
    assert lead("stock") == "Visuals · Beeple"
    assert lead("past") == "From the archive · CLUB66 #019 · 14.06.2026"                 # never passed off as live
    assert lead("loop") is None and visuals.bar_lead(None, NOW) is None
    # a stock clip whose licence needs its credit on screen airs only while the bar can carry it
    assert lib.assets["stock"].eligibility("twitch", NOW) == "its licence needs its credit on screen: turn the bar on"
    lib.bar_ok = True
    assert lib.assets["stock"].eligibility("twitch", NOW) is None
    assert lib.assets["loop"].eligibility("twitch", NOW) is None and lib.assets["past"].eligibility("twitch", NOW) is None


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


def test_the_bar_shows_over_a_sets_picture_and_the_credit_layer_gives_way_only_to_the_same_credit():
    playout = _playout()
    from club66_engine.state import EngineState, Output
    s = replace(EngineState(), output=Output.ON, graphics=frozenset({playout.BAR}), video_bus=playout.VISUAL_PLAYER)
    shown = lambda gid, st=s, **kw: playout.layer_shown(gid, False, st, **kw)
    assert shown(playout.BAR) and shown(playout.BAR, replace(s, video_bus="live:artist-a"))
    for st in (replace(s, video_bus="station:loop"), replace(s, video_bus=playout.SAFE_VIDEO),
               replace(s, output=Output.STOPPED_LATCHED), replace(s, graphics=frozenset())):     # stopped: the emergency
        assert not shown(playout.BAR, st)
    assert not shown(playout.BAR, clean=True)
    # the camera credit: hidden only while the bar is on screen carrying this same picture's credit
    assert not shown("camcap", camcap_for="cam1", bar_credit_for="cam1")
    assert shown("camcap", camcap_for="cam1", bar_credit_for=None)
    assert shown("camcap", camcap_for="cam1", bar_credit_for="cam0")
    assert shown("camcap", replace(s, graphics=frozenset()), camcap_for="cam1", bar_credit_for="cam1")   # bar off: credit layer
    assert not shown("camcap", camcap_for="cam1", bar_credit_for="cam1", clean=True)                    # clean: nothing


def _cmd(op, **kw):
    import uuid
    from club66_engine.state import Command, Origin
    return Command(op=op, origin=Origin.OPERATOR, actor="test", idempotency_key=f"k{uuid.uuid4()}", authorized=True, **kw)


def test_the_bar_runs_in_the_2027_looks_and_comes_off_in_any_other(tmp_path):
    playout = _playout()
    from gi.repository import GLib, Gst
    from club66_engine.state import Op, Output
    _, stations, graphics = playout.load_assets(ASSETS, None)
    g = next(g for g in graphics if g.gid == playout.BAR)
    assert (g.x, g.y, g.w, g.h) == (0, 1080 - 32, 1920, 32)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "card-style").write_text("fog")
    w = playout.Worker(stations, str(tmp_path / "out.flv"), graphics, "token", state_dir=tmp_path / "state", assets=ASSETS)
    w.engine.state = replace(w.engine.state, output=Output.ON, video_bus="station:loop", audio_bus="station:loop")
    try:
        w.programme.pipeline.set_state(Gst.State.PLAYING)
        assert w.submit(_cmd(Op.GRAPHIC_ON, value=playout.BAR)).accepted
        loop = GLib.MainLoop(); GLib.timeout_add(1500, loop.quit); loop.run()
        assert w._bar_pipe is not None and w._bar_frames > 20                      # paced by its own clock
        assert w.library.bar_ok is True                                            # it can carry a clip's credit now
        w.set_card_style("red")                                                    # another look: the bar comes off
        loop = GLib.MainLoop(); GLib.timeout_add(300, loop.quit); loop.run()
        assert w._bar_pipe is None and playout.BAR not in w.engine.state.graphics and w.library.bar_ok is False
        assert w.submit(_cmd(Op.GRAPHIC_ON, value=playout.BAR)).reason == "the bar is in the 2027 looks only"
    finally:
        w._bar_stop()
        w.programme.pipeline.set_state(Gst.State.NULL)


def test_the_bar_carries_the_cameras_credit_at_the_cut_and_lets_it_go_at_the_next(tmp_path):
    playout = _playout()
    from gi.repository import GLib, Gst
    from club66_engine.state import Op, Output
    _, stations, graphics = playout.load_assets(ASSETS, None)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "card-style").write_text("fog")
    w = playout.Worker(stations, str(tmp_path / "out.flv"), graphics, "token", state_dir=tmp_path / "state", assets=ASSETS)
    now = datetime.now(timezone.utc)
    cam = {"source": "goes", "item": "psw", "camera_id": "G18", "place": "Southern California from space", "territory": "CA",
           "tz": "America/Los_Angeles", "operator": "NOAA", "credit": "NOAA/NESDIS STAR", "media": "still", "freshness": "near-live",
           "captured_from": (now - timedelta(minutes=4)).isoformat(), "captured_to": (now - timedelta(minutes=4)).isoformat(),
           "time_source": "x", "approximate": False, "fresh_until": (now + timedelta(minutes=20)).isoformat()}
    lib = _lib(tmp_path, {"cam": {"camera": cam}, "loop": {}})
    w.library.assets = lib.assets
    w.engine.state = replace(w.engine.state, output=Output.ON, video_bus=playout.VISUAL_PLAYER, audio_bus="station:loop")
    try:
        w.programme.pipeline.set_state(Gst.State.PLAYING)
        assert w.submit(_cmd(Op.GRAPHIC_ON, value=playout.BAR)).accepted
        loop = GLib.MainLoop(); GLib.timeout_add(300, loop.quit); loop.run()      # the worker applies it on its loop
        assert w._bar_pipe is not None
        w.player.feeding_asset = "cam"                       # the camera picture takes over
        w._camcap_guarded()
        assert w.programme.bar_credit_for == "cam" and w.programme.camcap_for == "cam"
        assert w._bar.visible_text(time.monotonic())[0].startswith("SOUTHERN CALIFORNIA FROM SPACE · NOAA/NESDIS STAR · STILL · 4 MIN AGO")
        st = w.engine.state
        assert not playout.layer_shown("camcap", False, st, camcap_for="cam", bar_credit_for=w.programme.bar_credit_for)  # one credit
        w.player.feeding_asset = "loop"                      # the cut to our own loop: the credit goes with the picture
        w._camcap_guarded()
        assert w.programme.bar_credit_for is None and w._bar.visible_text(time.monotonic())[0] == "CLUB66.TV"
        assert w.submit(_cmd(Op.GRAPHIC_OFF, value=playout.BAR)).accepted
        loop = GLib.MainLoop(); GLib.timeout_add(200, loop.quit); loop.run()
        assert w._bar_pipe is None and w.programme.bar_credit_for is None
    finally:
        w._bar_stop()
        w.programme.pipeline.set_state(Gst.State.NULL)
