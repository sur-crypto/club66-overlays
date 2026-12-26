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
from club66_engine.vj_live import LIVE_STALE_S, LiveLayers, live_problem_for  # noqa: E402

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
    """LiveLayers with a frame put in by hand (no pipeline), a switchable problem and caller."""
    def __init__(self):
        self.why = None
        self.who = "hash-lumen"
        super().__init__({"live/vj-a": "VJ A"}, lambda sid: self.why, lambda sid: "Lumen", lambda sid: self.who)
        self._frames["live/vj-a"] = ("hash-lumen", np.full((H, W, 3), 200, np.uint8))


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


def test_smart_vj_never_takes_a_saved_scene_with_a_live_picture():
    """Review, 25 Dec: with two or more saved scenes Smart VJ took them as they were, a guest's live layer included,
    without the take's check."""
    live = Live()
    b = booth(live)
    b.command({"op": "save", "name": "with lumen"})
    plain = [dict(l, source="grid", enabled=True) if i == 0 else dict(l) for i, l in enumerate(b.preview)]
    b.command({"op": "edit", "layers": plain}); b.command({"op": "save", "name": "plain a"})
    looks = b._looks()
    assert all(not any(l["source"].startswith("live:") and l["enabled"] for l in sc) for _, sc in looks)
    b.command({"op": "edit", "layers": [dict(l, source="rings") if i == 0 else dict(l) for i, l in enumerate(plain)]})
    b.command({"op": "save", "name": "plain b"})
    looks = b._looks()
    assert {n for n, _ in looks} == {"plain a", "plain b"}           # the saved scene with Lumen is never offered
    for _ in range(6):
        b.pending = None
        b._smart_plan()
        assert b.pending is None or not any(l["source"].startswith("live:") and l["enabled"] for l in b.pending[1])


def test_a_frame_is_never_used_under_another_guests_code_and_unnamed_inputs_are_not_credited():
    live = Live()
    b = booth(live)
    b.command({"op": "take"})
    assert b.live_credits() == ["Lumen"] and b.frame("programme").mean() > 150
    live.who = "hash-next-guest"                                  # another guest's code on the input now
    assert live.problem("live:live/vj-a") == "no picture yet from this guest" and b.frame("programme").max() == 0
    assert b.live_credits() == []
    unnamed = LiveLayers({"live/vj-a": "VJ A"}, lambda sid: None, lambda sid: None, lambda sid: "h")
    unnamed._frames["live/vj-a"] = ("h", np.full((H, W, 3), 200, np.uint8))
    ub = booth(unnamed)
    ub.command({"op": "take"})
    assert ub.live_on_air() == ["Live input VJ A"] and ub.live_credits() == []   # shown in the booth, never credited by port


def test_one_guest_per_input_while_the_connected_one_is_still_sending():
    g = gate()
    other = "c66-" + "b" * 32
    g.update({"live/vj-a": grants()["live/vj-a"] + [{"sha256": digest(other), "from": time.time() - 60,
                                                      "until": time.time() + 3600, "name": "Next", "mix": True}]})
    g.busy = lambda sid: True
    assert not g.on_connecting("live/vj-a", other) and g.name_for("live/vj-a") == "Lumen"   # Lumen keeps the input
    assert g.on_connecting("live/vj-a", CODE)                                                # Lumen reconnecting: fine
    g.busy = lambda sid: False                                     # Lumen's sender gone quiet (no caller-removed seen)
    assert g.on_connecting("live/vj-a", other) and g.name_for("live/vj-a") == "Next"


def _probe_frame(fmt, w, h):
    gi = pytest.importorskip("gi")
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    live = LiveLayers({"live/vj-a": "VJ A"}, lambda sid: None, lambda sid: "Lumen", lambda sid: "h")
    pipe = Gst.parse_launch(f"videotestsrc num-buffers=30 pattern=solid-color foreground-color=0xffff00ff ! "
                            f"video/x-raw,width={w},height={h},framerate=30/1 ! videoconvert ! video/x-raw,format={fmt} ! "
                            f"identity name=vtap ! fakesink sync=false")
    pipe.get_by_name("vtap").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, live.probe_for("live/vj-a"))
    pipe.set_state(Gst.State.PLAYING)
    pipe.get_bus().timed_pop_filtered(5 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
    pipe.set_state(Gst.State.NULL)
    return live, live.frame("live:live/vj-a")


from club66_engine.vj_live import FORMATS  # noqa: E402


@pytest.mark.parametrize("fmt", FORMATS)
def test_the_probe_copies_the_inputs_own_frames_at_the_booth_size(fmt):
    """Every format the booth accepts, checked against a known colour (the review found decoders give Y444_10LE)."""
    live, f = _probe_frame(fmt, 1280, 720)
    assert live.error is None and f is not None and f.shape == (H, W, 3)
    r, g, b = (float(f[..., i].mean()) for i in range(3))
    if fmt == "GRAY8":                                              # magenta's luma, as grey
        assert r == g == b and 90 < r < 120, (fmt, r)
    else:
        assert r > 200 and b > 200 and g < 40, (fmt, r, g, b)      # magenta, in the right colours


def test_a_square_picture_keeps_its_shape_and_an_unknown_format_is_refused_not_guessed():
    _, f = _probe_frame("I420", 720, 720)
    assert f[:, :60].max() == 0 and f[:, W - 60:].max() == 0 and f[:, W // 2].mean() > 100   # borders, not stretched
    live, f = _probe_frame("P010_10LE", 320, 180)       # not on the verified list: refused, by name
    assert f is None and live.problem("live:live/vj-a") == "picture format P010_10LE cannot be mixed here"


def test_nothing_is_copied_while_the_guest_may_not_be_mixed():
    gi = pytest.importorskip("gi")
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    live = LiveLayers({"live/vj-a": "VJ A"}, lambda sid: "Lumen has not allowed mixing", lambda sid: "Lumen", lambda sid: "h")
    pipe = Gst.parse_launch("videotestsrc num-buffers=10 ! video/x-raw,format=I420,width=320,height=180 ! identity name=vtap ! fakesink sync=false")
    pipe.get_by_name("vtap").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, live.probe_for("live/vj-a"))
    pipe.set_state(Gst.State.PLAYING)
    pipe.get_bus().timed_pop_filtered(5 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
    pipe.set_state(Gst.State.NULL)
    assert live._frames == {}


def test_leaving_the_mix_is_logged_when_the_booth_is_killed_or_faulted():
    """Review, 25 Dec: the change was noticed only after a successful render, so a Kill of the booth or a latched
    fault left the archive saying the guest was still in the mix."""
    import threading
    from club66_engine.vj_bridge import Bridge
    live = Live()
    b = booth(live)
    b.command({"op": "take"})
    br = Bridge.__new__(Bridge)
    br._fault_lock, br.error, br.booth, br._live_on_air = threading.RLock(), None, b, []
    br.source = SimpleNamespace(stopped=False)
    seen = []
    br.on_live_change = lambda now_, before: seen.append((now_, before))
    br._note_live()
    assert seen == [(["Lumen"], [])]
    br.source.stopped = True                       # the booth killed: its source stops, nothing renders
    br._note_live()
    assert seen[-1] == ([], ["Lumen"])
    br.source.stopped, br.error = False, "render fault"
    br._note_live()
    assert len(seen) == 2                          # still nobody: no repeated entry


def test_a_decoders_padded_frames_are_read_with_their_own_layout(tmp_path):
    """Desktop review, 26 Dec: avdec_h264 pads its frames (wider strides, extra rows) and says so in each buffer's
    video meta; read with the caps' layout, a 1366 x 768 guest came out 95 % wrong. The engine's own input chain
    (playout.file_source: decodebin, vtap, the inter sink), compared position by position with ffmpeg's picture."""
    import shutil
    import subprocess
    gi = pytest.importorskip("gi")
    gi.require_version("Gst", "1.0")
    from gi.repository import GLib, Gst
    Gst.init(None)
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg")
    from club66_engine import playout
    clip, ref = tmp_path / "smpte.mp4", tmp_path / "ref.rgb"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "smptebars=size=1366x768:rate=30", "-t", "2",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(clip)], check=True, timeout=60)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", "1", "-i", str(clip), "-frames:v", "1", "-vf",
                    f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,format=rgb24",
                    "-f", "rawvideo", str(ref)], check=True, timeout=60)
    src = playout.file_source("live/x", str(clip))
    reader = Gst.parse_launch('intervideosrc channel="live/x" ! fakesink sync=true')       # the programme's reader
    live = LiveLayers({"live/x": "X"}, lambda sid: None, lambda sid: "n", lambda sid: "h")
    src.vprobes = [live.probe_for("live/x")]
    reader.set_state(Gst.State.PLAYING)
    src.start()
    loop = GLib.MainLoop()
    GLib.timeout_add(1500, loop.quit)
    loop.run()
    f = live.frame("live:live/x")
    src.stop()
    reader.set_state(Gst.State.NULL)
    want = np.fromfile(ref, np.uint8).reshape(H, W, 3).astype(int)
    err = np.abs(f.astype(int) - want)
    assert (err.max(axis=2) > 40).mean() < 0.05 and err.mean() < 6, (err.mean(), (err.max(axis=2) > 40).mean())


def test_a_copy_fault_blacks_only_its_own_input_and_clears_with_the_next_good_frame():
    live = LiveLayers({"live/a": "A", "live/b": "B"}, lambda sid: None, lambda sid: "n", lambda sid: "h")
    live._frames["live/b"] = ("h", np.zeros((H, W, 3), np.uint8))
    live.faults["live/a"] = "frame copy failed (IndexError)"
    assert live.problem("live:live/a").startswith("picture could not be read") and live.problem("live:live/b") is None
    live.faults.pop("live/a")                                     # what the next good copy does
    live._frames["live/a"] = ("h", np.zeros((H, W, 3), np.uint8))
    assert live.problem("live:live/a") is None


def test_a_queued_take_is_cancelled_with_the_reason_when_its_guest_may_no_longer_be_mixed():
    live = Live()
    b = booth(live)
    b.clock.set_bpm(120, b.now())
    b.command({"op": "take", "beats": 32})
    assert b.pending is not None
    live.why = "Lumen has not allowed mixing"
    b.tick()
    assert b.pending is None and b.clock_warning == "Queued take cancelled: Live: Lumen: Lumen has not allowed mixing"


def test_bt2020_is_read_with_its_own_matrix_and_hdr_is_refused_by_name():
    gi = pytest.importorskip("gi")
    gi.require_version("Gst", "1.0")
    gi.require_version("GstVideo", "1.0")
    from gi.repository import Gst, GstVideo
    from club66_engine.vj_live import sampler
    Gst.init(None)
    vi = lambda col: GstVideo.VideoInfo.new_from_caps(Gst.Caps.from_string(
        f"video/x-raw,format=I420_10LE,width=64,height=36,framerate=30/1,colorimetry={col}"))
    assert sampler(vi("bt709"))["k"] == (0.2126, 0.0722)
    assert sampler(vi("bt2020"))["k"] == (0.2627, 0.0593)
    assert sampler(vi("bt2100-pq")) is None and sampler(vi("bt2100-hlg")) is None
