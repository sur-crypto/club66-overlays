"""VJA-03 calibration probes (engine/calibration.py): a click is stamped once, at its first loud sample; a marker square
is stamped once, as it appears after dark frames; neither changes a sample or a frame; both are off unless switched on."""
import time

import pytest

pytest.importorskip("gi")
import gi  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

# GStreamer first, then numpy and the engine's modules, as the engine does: numpy loaded before Gst.init made the SRT
# connect test (test_console_signal_after_connect) crash later in the same run.
Gst.init(None)
import numpy as np  # noqa: E402

from club66_engine import calibration  # noqa: E402


def run(caps, frames, probe, frame_s):
    """Push frames through appsrc ! identity ! appsink, the probe on identity's src pad; return what came out."""
    p = Gst.parse_launch(f"appsrc name=src caps=\"{caps}\" format=time ! identity name=tap ! appsink name=out sync=false emit-signals=true")
    probe.attach(p.get_by_name("tap").get_static_pad("src"))
    got = []
    p.get_by_name("out").connect("new-sample", lambda s: (got.append(s.emit("pull-sample").get_buffer().extract_dup(0, 1 << 24)), Gst.FlowReturn.OK)[1])
    p.set_state(Gst.State.PLAYING)
    src = p.get_by_name("src")
    for i, f in enumerate(frames):
        b = Gst.Buffer.new_wrapped(f)
        b.pts, b.duration = int(i * frame_s * Gst.SECOND), int(frame_s * Gst.SECOND)
        src.emit("push-buffer", b)
        time.sleep(frame_s)                                   # in real time: the probes read the wall clock
    src.emit("end-of-stream")
    p.get_bus().timed_pop_filtered(5 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
    p.set_state(Gst.State.NULL)
    return got


def test_off_unless_switched_on():
    assert calibration.ENABLED is False and calibration.CLICKS is None and calibration.status() is None
    assert calibration.marker_for("live/vj-a") is None


def test_click_probe_stamps_each_click_once_and_changes_nothing():
    rate, n = 48000, 480                                     # 10 ms buffers, stereo S16LE, as at the monitor tap
    frames = []
    for i in range(60):
        a = np.zeros((n, 2), np.int16)
        if i in (10, 11, 45):                                 # a click across two buffers, and another 0.33 s later
            a[240 if i != 11 else 0:, :] = 20000
        frames.append(a.tobytes())
    probe = calibration.ClickProbe()
    t0 = time.time()
    out = run(f"audio/x-raw,format=S16LE,layout=interleaved,rate={rate},channels=2", frames, probe, n / rate)
    assert len(probe.times) == 2 and t0 <= probe.times[0] <= time.time() and probe.times[1] > probe.times[0]
    assert b"".join(out) == b"".join(frames) and probe.peak > 0.6 and probe.fmt == "S16LE 48000 Hz x2" and not probe.error


def test_marker_probe_stamps_the_square_once_after_dark_frames():
    w, h = 64, 40
    side = h // 10

    def frame(lit):
        y = np.zeros((h, w), np.uint8)
        if lit:
            y[:side, :side] = 128
        return y.tobytes() + bytes(w * h // 2)                # I420: luma, then the two chroma planes
    frames = [frame(i in range(5, 9) or i in range(11, 14) or i in range(20, 24)) for i in range(30)]
    probe = calibration.MarkerProbe()
    out = run(f"video/x-raw,format=I420,width={w},height={h},framerate=30/1", frames, probe, 1 / 30)
    # Lit at 5 and at 20 after enough dark frames; the relight at 11 follows only two dark frames: not a new marker.
    assert len(probe.times) == 2 and not probe.error
    assert b"".join(out) == b"".join(frames)


def test_marker_probe_says_when_it_cannot_read_a_picture():
    probe = calibration.MarkerProbe()
    run("video/x-raw,format=RGBA,width=8,height=8,framerate=30/1", [bytes(8 * 8 * 4)] * 3, probe, 1 / 30)
    assert not probe.times and "RGBA" in probe.error
