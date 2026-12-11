"""Operator console: "Signal lost" follows the engine's verdict on a live input, not a bare 2 s age.

Right after an SRT sender connects, a live input's media ages pass 2 s for about its pipeline latency (the SRT receive
latency, --srt-latency-ms 1500 by default, + ~0.7 s demuxer: 2.1 s measured) although SRT keeps receiving all along
(see test_green_room_after_connect.py). The watchdog allows for it (STALE_*_S + stale_grace); the console compared the
bare ages from /state with a flat 2 s, so it showed "Signal lost" for a moment on every SRT connect. /state now carries
the watchdog's verdict for live inputs (video_live, audio_live) and the console uses it, falling back to the bare age
only where the verdict is absent.

The console's status line comes from console.html's own health(), run in Node on what /state returns.
"""
import json
import re
import shutil
import socket
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONSOLE = ROOT / "engine" / "club66_engine" / "console.html"
DEFAULT_SRT_LATENCY_MS = 1500        # the engine's --srt-latency-ms default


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


def _free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _js_function(src: str, name: str) -> str:
    m = re.search(rf"^function {name}\(.*?^}}$", src, re.S | re.M)
    assert m, f"console.html has no function {name}"
    return m.group(0) + "\n"


def console_says(entries: list[tuple[str, dict]]) -> list[str]:
    """The console's status text for each (source id, /state source entry), by console.html's own health()."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    page = CONSOLE.read_text()
    script = (_js_function(page, "hms") + _js_function(page, "health") +
              "const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
              "process.stdout.write(JSON.stringify(cases.map(([id, s]) => health(id, s, {killed_sources: []})[1])));\n")
    out = subprocess.run([node, "-e", script], input=json.dumps(entries), capture_output=True, text=True,
                         timeout=60, check=True)
    return json.loads(out.stdout)


def _state(worker) -> dict:
    return json.loads(json.dumps(worker.status()))       # as /state serves it


@pytest.mark.parametrize("latency_ms", [DEFAULT_SRT_LATENCY_MS, 3000])
def test_state_says_received_exactly_while_the_watchdog_keeps_it_on_air(tmp_path, latency_ms):
    playout = _playout()
    av = playout.srt_source("live/artist-a", _free_udp_port(), latency_ms=latency_ms)
    vj = playout.srt_source("live/vj-a", _free_udp_port(), latency_ms=latency_ms, picture_only=True)
    worker = playout.Worker([av, vj], str(tmp_path / "out.flv"), [], "token")
    fallbacks = []
    worker.submit = fallbacks.append                      # the watchdog's cut-aways, recorded, not applied
    grace = latency_ms / 1000
    v_limit, a_limit = playout.Worker.STALE_VIDEO_S + grace, playout.Worker.STALE_AUDIO_S + grace
    seen = []
    try:
        for src in (av, vj):
            src.start()                                   # listening; nothing connects: the ages are set below
            for age in (0.1, 2.1, min(v_limit, a_limit) - 0.2, max(v_limit, a_limit) + 0.2, v_limit + 5):
                fallbacks.clear()
                worker.engine.state = replace(worker.engine.state, video_bus=src.sid,
                                              audio_bus=src.sid if src.has_audio else playout.SAFE_AUDIO)
                now = time.monotonic()
                src.last_video = now - age
                src.last_audio = now - age if src.has_audio else 0.0
                entry = _state(worker)["sources"][src.sid]
                assert worker._watchdog()
                cut = {c.op for c in fallbacks}
                assert entry["video_live"] is (playout.Op.SELECT_VIDEO not in cut), (src.sid, age, entry)
                if src.has_audio:
                    assert entry["audio_live"] is (playout.Op.SELECT_AUDIO not in cut), (src.sid, age, entry)
                else:
                    assert entry["audio_live"] is False and entry["audio_age_s"] is None
                seen.append((src.sid, entry))
    finally:
        av.stop()
        vj.stop()
    # Received at 2.1 s (the wait after connecting), lost past the watchdog's limit: and the console says so.
    assert console_says(seen) == ["Receiving"] * 3 + ["Signal lost"] * 2 + ["Receiving"] * 3 + ["Signal lost"] * 2
    # Inputs that are not live carry no verdict: the console judges their bare age, as before.
    assert not {"video_live", "audio_live"} & set(_state(worker)["sources"]["visual:player"])


def test_console_says_receiving_from_the_first_picture_after_an_srt_connect(tmp_path):
    """A real SRT sender connects to a live input at the default latency: from its first picture until well past the
    wait, the console must show the input as receiving, never "Signal lost"."""
    playout = _playout()
    from gi.repository import GLib, Gst
    needed = ("srtsrc", "srtsink", "x264enc", "h264parse", "avenc_aac", "aacparse", "mpegtsmux", "tsdemux", "decodebin")
    if any(Gst.ElementFactory.find(e) is None for e in needed):
        pytest.skip("SRT / H.264 / AAC GStreamer elements missing")

    def run(loop, seconds):
        GLib.timeout_add(int(seconds * 1000), loop.quit)
        loop.run()

    port = _free_udp_port()
    src = playout.srt_source("live/artist-a", port, latency_ms=DEFAULT_SRT_LATENCY_MS)
    worker = playout.Worker([src], str(tmp_path / "out.flv"), [], "token")
    sender = Gst.parse_launch(
        "videotestsrc is-live=true pattern=ball ! video/x-raw,width=320,height=180,framerate=30/1 ! "
        "x264enc tune=zerolatency speed-preset=ultrafast bitrate=300 key-int-max=30 ! h264parse config-interval=-1 ! mux. "
        "audiotestsrc is-live=true wave=sine ! audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=2 ! "
        "avenc_aac ! aacparse ! mux. "
        f"mpegtsmux name=mux alignment=7 ! srtsink uri=srt://127.0.0.1:{port} latency=200")
    samples = []
    loop = GLib.MainLoop()
    try:
        src.start()
        run(loop, 3)                                      # the listener waits a while, as on show night
        sender.set_state(Gst.State.PLAYING)
        deadline = time.monotonic() + 15
        while not (src.last_video and src.last_audio) and time.monotonic() < deadline:
            run(loop, 0.05)
        assert src.last_video and src.last_audio, "the sender's picture and sound never reached the input"
        end = time.monotonic() + DEFAULT_SRT_LATENCY_MS / 1000 + 2.0
        while time.monotonic() < end:
            samples.append(_state(worker)["sources"]["live/artist-a"])
            run(loop, 0.05)
    finally:
        sender.set_state(Gst.State.NULL)
        src.stop()

    worst = max(max(e["video_age_s"] or 0, e["audio_age_s"] or 0) for e in samples)
    assert all(e["video_live"] and e["audio_live"] for e in samples), \
        f"/state reported a healthy input lost right after connecting (largest age {worst:.2f} s)"
    said = console_says([("live/artist-a", e) for e in samples])
    lost = [(e["video_age_s"], e["audio_age_s"]) for e, s in zip(samples, said) if s != "Receiving"]
    assert not lost, (f"console said 'Signal lost' for a healthy input at (video, audio) ages {lost} "
                      f"(largest age after connecting {worst:.2f} s)")


def test_console_falls_back_to_the_bare_age_without_a_verdict():
    """An engine (or input) that sends no verdict: the bare ages against 2 s, as before."""
    live = {"kind": "live", "running": True}
    assert console_says([
        ("live/a", {**live, "video_age_s": 1.2, "audio_age_s": 1.1}),
        ("live/a", {**live, "video_age_s": 2.08, "audio_age_s": 1.1}),
        ("live/a", {**live, "video_age_s": 1.2, "audio_age_s": 2.3}),
        ("live/a", {**live, "video_age_s": None, "audio_age_s": None}),
        ("station:loop", {"kind": "station", "running": True, "video_age_s": 2.5, "audio_age_s": 0.1}),
        ("station:loop", {"kind": "station", "running": True, "video_age_s": 0.1, "audio_age_s": 0.1}),
    ]) == ["Receiving", "Signal lost", "Signal lost", "Waiting for artist", "Signal lost", "Ready"]
    # With a verdict, the verdict decides; a stream never received (a VJ input's sound) is not "lost".
    assert console_says([
        ("live/a", {**live, "video_age_s": 2.08, "audio_age_s": 2.11, "video_live": True, "audio_live": True}),
        ("live/a", {**live, "video_age_s": 3.6, "audio_age_s": 0.1, "video_live": False, "audio_live": True}),
        ("live/vj", {**live, "video_age_s": 2.1, "audio_age_s": None, "video_live": True, "audio_live": False}),
    ]) == ["Receiving", "Signal lost", "Receiving"]
