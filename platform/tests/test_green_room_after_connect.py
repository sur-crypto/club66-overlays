"""Green-room regression: live_check "VJ green room shows their picture on air" failed about 1 run in 2 or 3.

Right after an SRT sender connects, the first pictures pass vtap, then nothing passes for about the input's pipeline
latency: the sinks hold each picture until the clock reaches its time plus that latency (the SRT receive latency,
1500 ms by default, + ~0.7 s demuxer), and the queue in front of the inter sink has room for only a few raw frames,
so the streaming thread through vtap waits. SRT keeps receiving all along. At the default latency last_video was
2.1 s old at the end of that wait. The engine's watchdog allows for it (stale_grace); the portal judged the bare age
against a flat 2 s, so a telemetry snapshot taken in that moment, just after a VJ was cut to air, said "not
receiving" for a healthy input.

This runs the engine's own picture-only SRT input with a real SRT sender that connects after the listener has been up
a while, and samples, from the first picture on, what the engine sends the green room for that input: the engine must
count the picture as received throughout, and so must the portal's green room. At the default latency the bare age
only just passes 2 s; at a raised latency (for a lossy link) it passes it by more than a second.
"""
import socket
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
gi = pytest.importorskip("gi")
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from club66_engine.playout import Worker, srt_source  # noqa: E402

Gst.init(None)

NEEDED = ("srtsrc", "srtsink", "x264enc", "h264parse", "mpegtsmux", "tsdemux", "decodebin", "intervideosink")
DEFAULT_SRT_LATENCY_MS = 1500        # the engine's --srt-latency-ms default (the wait after connecting: 2.1 s measured)

pytestmark = pytest.mark.skipif(any(Gst.ElementFactory.find(e) is None for e in NEEDED),
                                reason="SRT / H.264 GStreamer elements missing")


def _free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _run(loop: GLib.MainLoop, seconds: float) -> None:
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


@pytest.fixture(scope="module", params=[DEFAULT_SRT_LATENCY_MS, 3000], ids=lambda ms: f"srt-latency-{ms}ms")
def reports(request):
    """The engine's green-room report for a VJ input, every 50 ms from its first picture until well past the wait."""
    latency_ms = request.param
    port = _free_udp_port()
    src = srt_source("live/vj-test", port, latency_ms=latency_ms, picture_only=True)
    worker = Worker.__new__(Worker)              # only its green-room report is used: no programme needed
    sender = Gst.parse_launch(
        "videotestsrc is-live=true pattern=ball ! video/x-raw,width=320,height=180,framerate=30/1 ! "
        "x264enc tune=zerolatency speed-preset=ultrafast bitrate=300 key-int-max=30 ! h264parse config-interval=-1 ! "
        f"mpegtsmux alignment=7 ! srtsink uri=srt://127.0.0.1:{port} latency=200")
    out = []
    loop = GLib.MainLoop()
    try:
        src.start()
        _run(loop, 3)                            # the listener waits a while, as on show night
        sender.set_state(Gst.State.PLAYING)
        deadline = time.monotonic() + 15
        while not src.last_video and time.monotonic() < deadline:
            _run(loop, 0.05)
        assert src.last_video, "the sender's pictures never reached the input"
        end = time.monotonic() + latency_ms / 1000 + 2.0
        while time.monotonic() < end:
            out.append(worker._green_room(src, time.monotonic()))
            _run(loop, 0.05)
    finally:
        sender.set_state(Gst.State.NULL)
        src.stop()
    return out


def _worst(reports):
    return max((r["video_age_s"] or 0) for r in reports)


def test_engine_counts_a_just_connected_input_as_received(reports):
    lost = [r["video_age_s"] for r in reports if not r["video_live"]]
    assert not lost, f"engine reported the picture lost right after connecting at ages {lost}"
    assert not any(r["audio_live"] for r in reports), "a picture-only input never reports sound"


def test_green_room_says_receiving_from_the_first_picture(reports):
    pytest.importorskip("fastapi")
    sys.path.insert(0, str(ROOT / "sync"))
    from club66_sync.live import received
    gaps = [r["video_age_s"] for r in reports if not received(r)[0]]
    assert not gaps, (f"green room said 'not receiving' for a healthy input at ages {gaps} "
                      f"(largest age after connecting {_worst(reports):.2f} s)")
