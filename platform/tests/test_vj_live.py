"""Guests' live pictures as Visual Booth layers (Smart VJ review PB-3): only with the guest's own permission to mix
their picture, connected, fresh and not killed, checked on every frame; refused takes say why; credited; never picked
by Smart VJ's automatic looks."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from club66_engine import link  # noqa: E402
from club66_engine.link import IngestGate, digest  # noqa: E402
from club66_engine.signal import H, W  # noqa: E402
from club66_engine.state import Output  # noqa: E402
from club66_engine.vj_live import LIVE_STALE_S, LiveLayers, description, live_problem_for  # noqa: E402

CODE = "c66-" + "a" * 32


def grants(mix=True, until=None):
    return {"live/vj-a": [{"sha256": digest(CODE), "from": time.time() - 60, "until": until or time.time() + 3600,
                           "name": "Lumen", "mix": mix}]}


def gate(mix=True):
    g = IngestGate()
    g.update(grants(mix))
    assert g.on_connecting("live/vj-a", CODE)
    return g


def test_the_gate_says_whether_the_connected_guest_allowed_mixing():
    assert IngestGate().mix_problem("live/vj-a") == "no guest connected"
    assert gate(mix=False).mix_problem("live/vj-a") == "Lumen has not allowed mixing"
    g = gate(mix=True)
    assert g.mix_problem("live/vj-a") is None and g.name_for("live/vj-a") == "Lumen"
    g.update(grants(mix=False))                                   # withdrawn: at the portal's next report
    assert g.mix_problem("live/vj-a") == "Lumen has not allowed mixing"
    g.update(grants(mix=True))
    g.mix_at -= link.MIX_FRESH_S + 1                              # the portal silent for 30 s: lapses
    assert "not confirmed" in g.mix_problem("live/vj-a")
    g.update(grants(mix=True, until=time.time() - 1))             # the guest's window over
    assert g.mix_problem("live/vj-a") == "no guest connected"


def test_mixing_permission_never_comes_back_from_the_saved_grants(tmp_path):
    g = IngestGate(tmp_path)
    g.update(grants(mix=True))
    again = IngestGate(tmp_path)                                  # a restart while the portal is unreachable
    assert again.on_connecting("live/vj-a", CODE)                 # the guest may still connect and be shown ...
    assert again.mix_problem("live/vj-a") is not None             # ... but not mixed until the portal says so


def source(last=None, video=True):
    return SimpleNamespace(sid="live/vj-a", has_video=video, last_video=time.monotonic() if last is None else last)


def state(**kw):
    return SimpleNamespace(output=kw.get("output", Output.ON), killed_sources=kw.get("killed", set()))


def test_the_engine_checks_stop_kill_permission_and_a_fresh_picture():
    g = gate()
    assert live_problem_for(state(), source(), g) is None
    assert live_problem_for(state(output=Output.STOPPED_LATCHED), source(), g) == "output stopped"
    assert live_problem_for(state(killed={"live/vj-a"}), source(), g).startswith("killed")
    assert "no portal link" in live_problem_for(state(), source(), None)
    assert live_problem_for(state(), source(), gate(mix=False)) == "Lumen has not allowed mixing"
    assert live_problem_for(state(), source(last=time.monotonic() - LIVE_STALE_S - 0.5), g) == "no picture from the guest"
    assert live_problem_for(state(), source(last=time.monotonic() - LIVE_STALE_S + 0.3), g) is None   # bunched frames: still live
    late = source(last=time.monotonic() - LIVE_STALE_S - 0.5); late.stale_grace = 1.0                # the input's receive allowance
    assert live_problem_for(state(), late, g) is None
    assert live_problem_for(state(), source(video=False), g) == "not a live picture input"


class Live(LiveLayers):
    """LiveLayers with a frame put in by hand (no pipeline) and a switchable problem."""
    def __init__(self):
        self.why = None
        super().__init__({"live/vj-a": "VJ A"}, lambda sid: self.why, lambda sid: "Lumen")
        self._frames["live/vj-a"] = np.full((H, W, 3), 200, np.uint8)


def booth(live):
    from club66_engine.vj_bridge import EngineBooth
    b = EngineBooth(live=live)
    b.preview[0].update(source="live:live/vj-a", enabled=True, opacity=1.0, mode="normal", key="none", effect="none")
    for l in b.preview[1:]:
        l["enabled"] = False
    return b


def test_the_booth_offers_mixes_credits_and_drops_a_live_picture():
    live = Live()
    b = booth(live)
    assert "live:live/vj-a" in b.sources and b.status()["live_layers"]["live:live/vj-a"] == {"label": "Live: Lumen", "problem": None}
    live.why = "Lumen has not allowed mixing"
    with pytest.raises(ValueError, match="Live: Lumen: Lumen has not allowed mixing"):
        b.command({"op": "take"})
    assert b.status()["live_layers"]["live:live/vj-a"]["problem"] == "Lumen has not allowed mixing"
    live.why = None
    b.command({"op": "take"})
    assert b.status()["live_programme"] == ["Lumen"]
    assert b.frame("programme").mean() > 150                      # the guest's picture is in the mix
    live.why = "killed: allow it again in Master Control first"   # Kill (or a withdrawal) during the scene:
    assert b.frame("programme").max() == 0                        # black at the next frame, nobody credited
    assert b.status()["live_programme"] == []


def test_smart_vj_never_picks_a_live_picture_and_thumbnails_stay_black_when_not_allowed():
    live = Live()
    b = booth(live)
    for _, scene in b._looks():
        assert not any(l["source"].startswith("live:") for l in scene)
    live.why = "Lumen has not allowed mixing"
    assert b.source_frame("live:live/vj-a", 0).max() == 0


def test_the_tap_pipeline_reads_an_input_channel_at_the_booth_size():
    gi = pytest.importorskip("gi")
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    assert 'intervideosrc channel="live/vj-a"' in description(["live/vj-a"]) and f"width={W},height={H}" in description(["live/vj-a"])
    feed = Gst.parse_launch('videotestsrc is-live=true pattern=white ! video/x-raw,width=1280,height=720,framerate=30/1 ! '
                            'intervideosink channel="live/vj-a"')
    feed.set_state(Gst.State.PLAYING)
    live = LiveLayers({"live/vj-a": "VJ A"}, lambda sid: None)
    live.start(Gst)
    try:
        t0 = time.monotonic()
        while time.monotonic() - t0 < 5 and live.frame("live:live/vj-a") is None:
            time.sleep(0.05)
        f = live.frame("live:live/vj-a")
        assert live.error is None and f is not None and f.shape == (H, W, 3) and f.mean() > 200
    finally:
        live.stop(Gst)
        feed.set_state(Gst.State.NULL)
    assert live.frame("live:live/vj-a") is None                   # stopped: nothing kept
