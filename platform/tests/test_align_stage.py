"""The alignment delay (engine/align.py, VJA-03): off by default; engaging inserts silence of the delay; releasing
discards what is held (nothing delayed is left to air); the timeline never goes backwards; over the maximum is refused."""
import time

import pytest

pytest.importorskip("gi")
import gi  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

Gst.init(None)                     # GStreamer before numpy and the engine's modules (see test_calibration_probes.py)
from club66_engine import align  # noqa: E402


def test_off_by_default_and_bounded():
    assert align.ENABLED is False
    a = align.AlignStage(max_ms=1500)
    assert a.set(1501, "too much") == (False, "the alignment must be 0 to 1500 ms") and a.ms == 0
    assert a.set(-1, "negative")[0] is False and a.set(1.5, "not whole")[0] is False
    assert a.set(800, "ok", on="live/vj-a", audio="file:a") == (True, "") and a.engaged_on == "live/vj-a"
    a.release("kill")
    assert a.ms == 0 and a.engaged_on is None and a.log[0]["why"] == "kill"


def test_engage_inserts_silence_release_discards_what_is_held():
    p = Gst.parse_launch(
        "audiotestsrc is-live=true samplesperbuffer=480 wave=sine ! audio/x-raw,format=S16LE,layout=interleaved,rate=48000,channels=2 ! "
        "appsink name=alignin sync=false async=false emit-signals=true max-buffers=0 drop=false "
        "appsrc name=alignout is-live=true format=time do-timestamp=false min-latency=0 ! appsink name=out sync=false async=false emit-signals=true")
    a = align.AlignStage(max_ms=1500)
    a.attach(p.get_by_name("alignin"), p.get_by_name("alignout"))
    got = []
    p.get_by_name("out").connect("new-sample", lambda s: (got.append(s.emit("pull-sample").get_buffer()), Gst.FlowReturn.OK)[1])
    p.set_state(Gst.State.PLAYING)
    try:
        time.sleep(1.0)
        n_before = len(got)
        assert n_before > 50                                   # off: it passes straight through
        a.set(400, "engage", on="live/vj-a", audio="file:a")
        time.sleep(1.2)
        assert 390 <= a.inserted_ms <= 420                     # silence for the new delay, once
        assert a.status()["held"] > 20                         # the delayed audio is held by the stage itself
        a.release("kill")
        assert a.log[0]["purged_ms"] >= 300 and a.status()["held"] == 0     # discarded, never handed on
        time.sleep(0.6)
    finally:
        p.set_state(Gst.State.NULL)
        a.stop()
    ends = [(b.pts, b.pts + b.duration) for b in got]
    assert all(s2 >= e1 - 2_000_000 for (_, e1), (s2, _) in zip(ends, ends[1:]))   # never backwards
    assert not a.error
