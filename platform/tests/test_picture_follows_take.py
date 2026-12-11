"""E-1 regression (8-hour soak, 11 December): after a take, the programme picture must change at once.

The programme's input-selector passes on a new segment at each switch. With the default videorate after it, the
first frame of each switch was preceded by duplicates filling the gap back to the segment start, a backlog that grew
with uptime (about 1 s per minute of running): the picture lagged takes, and after hours it never caught up while
fps, sound and cards all looked healthy. This runs the real programme pipeline, switches after some uptime and checks
that frames reaching the compositor stay close to the clock.
"""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
gi = pytest.importorskip("gi")
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from club66_engine.playout import BUS_VIDEO, BUS_AUDIO, Programme  # noqa: E402

Gst.init(None)


def _feed(channel: str, pattern: str) -> Gst.Pipeline:
    p = Gst.parse_launch(
        f"videotestsrc is-live=true pattern={pattern} ! videoconvert ! videoscale ! videorate ! {BUS_VIDEO} ! "
        f"intervideosink channel=\"{channel}\" "
        f"audiotestsrc is-live=true wave=silence ! audioconvert ! audioresample ! {BUS_AUDIO} ! "
        f"interaudiosink channel=\"{channel}\"")
    p.set_state(Gst.State.PLAYING)
    return p


def _run(loop: GLib.MainLoop, seconds: float) -> None:
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


def test_picture_follows_take_without_backlog(tmp_path):
    feeds = [_feed("t-a", "red"), _feed("t-b", "blue")]
    prog = Programme(["t-a", "t-b"], ["t-a", "t-b"], str(tmp_path / "out.flv"), [], "ultrafast",
                     video_kbps=1000, audio_kbps=96)
    behind = []                                    # seconds by which each compositor input frame trails the clock

    def probe(pad, info):
        buf = info.get_buffer()
        seg = pad.get_sticky_event(Gst.EventType.SEGMENT, 0)
        if seg is not None and buf.pts != Gst.CLOCK_TIME_NONE:
            rt = seg.parse_segment().to_running_time(Gst.Format.TIME, buf.pts)
            behind.append((prog._running_time() - rt) / Gst.SECOND)
        return Gst.PadProbeReturn.OK

    prog.pipeline.get_by_name("comp").get_static_pad("sink_1").add_probe(Gst.PadProbeType.BUFFER, probe)
    loop = GLib.MainLoop()
    try:
        prog.vsel.set_property("active-pad", prog.vpads["t-a"])
        prog.start()
        _run(loop, 8)                              # uptime: the old backlog would be ~8 s of duplicates per switch
        for target in ("t-b", "t-a", "t-b", "t-a"):
            behind.clear()
            prog.vsel.set_property("active-pad", prog.vpads[target])
            _run(loop, 1.5)
            assert behind, "no frames reached the compositor after the switch"
            assert max(behind) < 0.5, f"switch to {target}: frames up to {max(behind):.1f} s behind the clock"
    finally:
        prog.pipeline.set_state(Gst.State.NULL)
        for f in feeds:
            f.set_state(Gst.State.NULL)
