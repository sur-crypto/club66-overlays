"""Gate I playout worker: persistent encoder with independent audio/video routing.

Topology (one process, several GStreamer pipelines):

  source pipelines (start/stop/restart independently)
    safe:slate / safe:silence   known-safe local content, always running
    station:loop                local station loop (continuity)
    live/<name>                 SRT listener for a remote artist (OBS -> SRT)
    file:<name>                 looped local media file (recorded set / visuals)
        each ends in intervideosink / interaudiosink channel=<source id>

  programme pipeline (never restarted on a source change)
    intervideosrc x N -> input-selector (video) -> scale/rate -> compositor(+overlay) -> x264 -> flvmux -> output
    interaudiosrc x N -> input-selector (audio) -> level -> AAC                    ------^

Inter elements emit black/silence when their source has nothing, so a dying
input can never stall the encoder. All routing decisions go through
club66_engine.state.Engine; this module only mirrors accepted state into
the pipeline.

Runs on the system Python with PyGObject (python3-gi, python3-gst-1.0).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import threading
import time
import uuid
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from .state import SAFE_AUDIO, SAFE_VIDEO, Command, Engine, Op, Origin, Output  # noqa: E402

log = logging.getLogger("club66.playout")

W, H, FPS = 1920, 1080, 30
VIDEO_CAPS = f"video/x-raw,width={W},height={H},framerate={FPS}/1,pixel-aspect-ratio=1/1"
AUDIO_CAPS = "audio/x-raw,rate=48000,channels=2"
# Small, cheap frames on the inter bus; scaling to 1080p happens once, after selection.
BUS_VIDEO = "video/x-raw,format=I420,width=640,height=360,framerate=30/1,pixel-aspect-ratio=1/1"
BUS_AUDIO = "audio/x-raw,format=S16LE,layout=interleaved,rate=48000,channels=2"
STATION_LOOP = "station:loop"
# Checked at startup so a missing package fails with a clear message, not mid-pipeline.
REQUIRED_ELEMENTS = [
    "videotestsrc", "audiotestsrc", "textoverlay", "intervideosink", "intervideosrc", "interaudiosink",
    "interaudiosrc", "input-selector", "compositor", "videoconvert", "videoscale", "videorate",
    "audioconvert", "audioresample", "level", "x264enc", "h264parse", "avenc_aac", "aacparse", "flvmux",
    "valve", "rtmp2sink", "filesink", "srtsrc", "decodebin", "uridecodebin", "pngdec", "imagefreeze",
]


def _sinks(channel: str) -> str:
    return (
        f"videoconvert ! videoscale ! videorate ! {BUS_VIDEO} ! intervideosink channel=\"{channel}\"",
        f"audioconvert ! audioresample ! {BUS_AUDIO} ! interaudiosink channel=\"{channel}\"",
    )


class Source:
    """One input with its own pipeline and health tracking."""

    def __init__(self, sid: str, description: str, loop_file: bool = False,
                 video_channel: str | None = None, audio_channel: str | None = None,
                 element_props: dict[str, dict[str, str]] | None = None):
        self.sid = sid
        # Set after parsing so secrets never pass through the launch-string parser.
        self.element_props = element_props or {}
        self.video_channel = video_channel or sid
        self.audio_channel = audio_channel or sid
        self.description = description
        self.loop_file = loop_file
        self.pipeline: Gst.Pipeline | None = None
        self.last_video = 0.0
        self.last_audio = 0.0
        self.restarts = 0
        self.stopped = False

    def start(self) -> None:
        self.stopped = False
        self.pipeline = Gst.parse_launch(self.description)
        for el_name, props in self.element_props.items():
            el = self.pipeline.get_by_name(el_name)
            for k, v in props.items():
                Gst.util_set_object_arg(el, k, v)
        for name, attr in (("vtap", "last_video"), ("atap", "last_audio")):
            el = self.pipeline.get_by_name(name)
            if el is not None:
                el.get_static_pad("src").add_probe(
                    Gst.PadProbeType.BUFFER, self._mark(attr)
                )
        bus = self.pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._on_message)
        self.pipeline.set_state(Gst.State.PLAYING)

    def _mark(self, attr):
        def probe(pad, info):
            setattr(self, attr, time.monotonic())
            return Gst.PadProbeReturn.OK
        return probe

    def stop(self) -> None:
        """Stop and drop everything this source has produced (used by KILL)."""
        self.stopped = True
        if self.pipeline is not None:
            self.pipeline.get_bus().remove_signal_watch()
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
        self.last_video = self.last_audio = 0.0

    def _restart(self) -> bool:
        if self.stopped:
            return False
        self.restarts += 1
        if self.pipeline is not None:
            self.pipeline.get_bus().remove_signal_watch()
            self.pipeline.set_state(Gst.State.NULL)
        self.start()
        return False

    def _on_message(self, bus, msg):
        if msg.type in (Gst.MessageType.EOS, Gst.MessageType.ERROR) and not self.loop_file:
            # Connection gone: stale now, even if a drain just delivered buffered media.
            self.last_video = self.last_audio = 0.0
        if msg.type == Gst.MessageType.EOS:
            if self.loop_file:
                self.pipeline.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, 0)
            else:
                log.warning("source %s ended; relistening", self.sid)
                GLib.timeout_add(500, self._restart)
        elif msg.type == Gst.MessageType.ERROR:
            err, _ = msg.parse_error()
            log.warning("source %s error: %s; restarting", self.sid, err.message)
            GLib.timeout_add(1000, self._restart)

    def health(self, now: float) -> dict:
        return {
            "video_age_s": round(now - self.last_video, 2) if self.last_video else None,
            "audio_age_s": round(now - self.last_audio, 2) if self.last_audio else None,
            "restarts": self.restarts,
            "running": self.pipeline is not None,
        }


def safe_source() -> Source:
    v, _ = _sinks(SAFE_VIDEO)
    _, a2 = _sinks(SAFE_AUDIO)
    desc = (
        f"videotestsrc is-live=true pattern=solid-color foreground-color=0xff060606 ! "
        f"textoverlay text=\"CLUB66\" font-desc=\"Sans 28\" valignment=center halignment=center color=0xffe9e4da ! "
        f"identity name=vtap ! {v} "
        f"audiotestsrc is-live=true wave=silence ! identity name=atap ! {a2}"
    )
    return Source("safe", desc, video_channel=SAFE_VIDEO, audio_channel=SAFE_AUDIO)


def station_loop_source(path: str | None) -> Source:
    if path:
        return file_source(STATION_LOOP, path)
    v, a = _sinks(STATION_LOOP)
    desc = (
        f"videotestsrc is-live=true pattern=gamut ! identity name=vtap ! {v} "
        f"audiotestsrc is-live=true wave=silence ! identity name=atap ! {a}"
    )
    return Source(STATION_LOOP, desc)


def srt_source(sid: str, port: int, latency_ms: int = 200, passphrase: str | None = None) -> Source:
    """SRT listener. With a passphrase, only senders using the same passphrase
    (AES-128) can connect; others are refused during the handshake."""
    v, a = _sinks(sid)
    props = {}
    if passphrase:
        if not 10 <= len(passphrase) <= 79:
            raise SystemExit("CLUB66_SRT_PASSPHRASE must be 10-79 characters")
        props = {"srt": {"passphrase": passphrase, "pbkeylen": "16"}}
    desc = (
        f"srtsrc name=srt uri=\"srt://0.0.0.0:{port}?mode=listener\" latency={latency_ms} wait-for-connection=true ! "
        f"queue ! decodebin name=d "
        f"d. ! video/x-raw ! queue ! identity name=vtap ! {v} "
        f"d. ! audio/x-raw ! queue ! identity name=atap ! {a}"
    )
    return Source(sid, desc, element_props=props)


def file_source(sid: str, path: str) -> Source:
    v, a = _sinks(sid)
    uri = Path(path).resolve().as_uri()
    desc = (
        f"uridecodebin uri={uri} name=d "
        f"d. ! video/x-raw ! queue ! identity name=vtap ! {v} "
        f"d. ! audio/x-raw ! queue ! identity name=atap ! {a}"
    )
    return Source(sid, desc, loop_file=True)


class Programme:
    """The persistent output pipeline."""

    def __init__(self, vchannels: list[str], achannels: list[str], output: str,
                 overlay_png: str | None, preset: str):
        self.frames = 0
        self.level_db: list[float] = []
        self.started = time.monotonic()

        vbranches = "".join(
            f"intervideosrc channel=\"{c}\" timeout=1000000000 ! {BUS_VIDEO} ! "
            f"queue name=vq{i} max-size-buffers=2 leaky=downstream ! vsel. "
            for i, c in enumerate(vchannels)
        )
        abranches = "".join(
            f"interaudiosrc channel=\"{c}\" ! {BUS_AUDIO} ! "
            f"queue name=aq{i} max-size-time=200000000 leaky=downstream ! asel. "
            for i, c in enumerate(achannels)
        )
        overlay = ""
        if overlay_png:
            overlay = (
                f"filesrc location={overlay_png} ! pngdec ! imagefreeze is-live=true ! videoconvert ! "
                f"videoscale ! video/x-raw,format=AYUV,width={W},height={H},framerate={FPS}/1 ! comp.sink_2 "
            )
        sink = self._sink(output)
        desc = (
            f"input-selector name=vsel sync-streams=false cache-buffers=false ! "
            f"videoconvert ! videoscale ! videorate ! {VIDEO_CAPS},format=AYUV ! comp.sink_1 "
            # Live black base layer (sink_0): keeps the compositor on the pipeline clock, so
            # programme video stays in time with audio whether or not an overlay is loaded.
            f"videotestsrc is-live=true pattern=black ! {VIDEO_CAPS},format=AYUV ! comp.sink_0 "
            f"compositor name=comp background=black ! videoconvert ! {VIDEO_CAPS},format=I420 ! "
            f"identity name=ftap ! "
            f"x264enc name=enc bitrate=4500 speed-preset={preset} tune=zerolatency key-int-max={FPS * 2} "
            f"option-string=\"nal-hrd=cbr:vbv-maxrate=4500:vbv-bufsize=4500:scenecut=0\" ! "
            f"video/x-h264,profile=main ! h264parse ! queue ! mux. "
            f"input-selector name=asel sync-streams=false cache-buffers=false ! audioconvert ! audioresample ! "
            f"{AUDIO_CAPS} ! level name=meter interval=500000000 ! audioconvert ! avenc_aac bitrate=160000 ! "
            f"aacparse ! queue ! mux. "
            f"flvmux name=mux streamable=true ! valve name=gate drop=false ! {sink} "
            f"{vbranches}{abranches}{overlay}"
        )
        self.pipeline = Gst.parse_launch(desc)
        self.vsel = self.pipeline.get_by_name("vsel")
        self.asel = self.pipeline.get_by_name("asel")
        self.gate = self.pipeline.get_by_name("gate")
        comp = self.pipeline.get_by_name("comp")
        # Explicit stacking: base 0, programme 1, overlay 2 (default order follows pad creation).
        for z, pad_name in enumerate(("sink_0", "sink_1", "sink_2")):
            pad = comp.get_static_pad(pad_name)
            if pad is not None:
                pad.set_property("zorder", z)
        self.comp_overlay = comp.get_static_pad("sink_2") if overlay_png else None
        peer = lambda q: self.pipeline.get_by_name(q).get_static_pad("src").get_peer()
        self.vpads = {c: peer(f"vq{i}") for i, c in enumerate(vchannels)}
        self.apads = {c: peer(f"aq{i}") for i, c in enumerate(achannels)}
        self.pipeline.get_by_name("ftap").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, self._count)
        bus = self.pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._on_message)

    @staticmethod
    def _sink(output: str) -> str:
        if output.startswith(("rtmp://", "rtmps://")):
            return f"rtmp2sink location=\"{output}\" async-connect=false"
        return f"filesink location={output} sync=false"

    def _count(self, pad, info):
        self.frames += 1
        return Gst.PadProbeReturn.OK

    def _on_message(self, bus, msg):
        if msg.type == Gst.MessageType.ELEMENT and msg.get_structure().get_name() == "level":
            m = re.search(r"rms=\([A-Za-z]+\)[<{]([^>}]*)[>}]", msg.get_structure().to_string())
            if m:
                self.level_db = [round(float(x), 1) for x in m.group(1).split(",")]
        elif msg.type == Gst.MessageType.ERROR:
            err, dbg = msg.parse_error()
            log.error("programme error: %s (%s)", err.message, dbg)
        elif msg.type == Gst.MessageType.WARNING:
            w, _ = msg.parse_warning()
            log.warning("programme warning: %s", w.message)

    def apply(self, state) -> None:
        """Mirror confirmed engine state into the pipeline."""
        self.vsel.set_property("active-pad", self.vpads[state.video_bus])
        self.asel.set_property("active-pad", self.apads[state.audio_bus])
        if self.comp_overlay is not None:
            self.comp_overlay.set_property("alpha", 0.0 if state.video_bus == SAFE_VIDEO else 1.0)
        # Gate I: a latched stop drops all data at the output. Gate II replaces this
        # with tearing down the destination connection and blocking reconnect.
        self.gate.set_property("drop", state.output is Output.STOPPED_LATCHED)

    def start(self):
        self.pipeline.set_state(Gst.State.PLAYING)

    def stop(self):
        self.pipeline.send_event(Gst.Event.new_eos())
        bus = self.pipeline.get_bus()
        bus.timed_pop_filtered(5 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        self.pipeline.set_state(Gst.State.NULL)


class Worker:
    # Absence of media data, not silence: quiet music still produces buffers.
    # Level-based silence detection (with a longer, configurable threshold) is Gate II.
    STALE_VIDEO_S = 2.0
    STALE_AUDIO_S = 2.0

    def __init__(self, sources: list[Source], output: str, overlay_png: str | None,
                 operator_token: str, preset: str = "veryfast", audio_fallback: str = SAFE_AUDIO):
        self.sources = {s.sid: s for s in sources}
        self.by_channel = {}
        for s in sources:
            self.by_channel[s.video_channel] = s
            self.by_channel[s.audio_channel] = s
        self.audit_path = None
        self.audit: list[dict] = []
        self.engine = Engine(purge_buffer=self._purge, audit=self._audit)
        self.programme = Programme([s.video_channel for s in sources], [s.audio_channel for s in sources],
                                   output, overlay_png, preset)
        self.operator_token = operator_token
        self.audio_fallback = audio_fallback
        self.lock = threading.Lock()

    # -- engine hooks
    def _purge(self, sid: str) -> None:
        src = self.by_channel.get(sid)
        if src is not None and src.sid != "safe":
            src.stop()

    def _audit(self, cmd, before, after, ack) -> None:
        self.audit.append({
            "at": time.time(), "op": cmd.op.value, "origin": cmd.origin.value, "actor": cmd.actor,
            "source": cmd.source, "value": cmd.value, "accepted": ack.accepted, "reason": ack.reason,
            "version_before": before.version, "version_after": after.version,
        })
        log.info("cmd %s %s by %s/%s -> %s %s", cmd.op.value, cmd.source or cmd.value or "",
                 cmd.origin.value, cmd.actor, "OK" if ack.accepted else "REJECTED", ack.reason)

    # -- commands (called from any thread; applied on the GLib main loop)
    def submit(self, cmd: Command):
        with self.lock:
            if cmd.source and cmd.source not in self.by_channel:
                from .state import Ack
                return Ack(False, self.engine.state, f"unknown source {cmd.source}")
            ack = self.engine.apply(cmd)
            if ack.accepted and not ack.duplicate:
                if cmd.op is Op.REAUTHORIZE_SOURCE and cmd.source in self.sources:
                    GLib.idle_add(self._restart_source, cmd.source)
                GLib.idle_add(self._sync)
            return ack

    def _restart_source(self, sid):
        src = self.by_channel[sid]
        if src.pipeline is None:
            src.start()
        return False

    def _sync(self):
        self.programme.apply(self.engine.state)
        return False

    # -- supervisor: fallback rules from spec §09
    def _watchdog(self):
        now = time.monotonic()
        s = self.engine.state
        if s.output is Output.ON:
            v = self.by_channel.get(s.video_bus)
            if v and s.video_bus != SAFE_VIDEO and (not v.last_video or now - v.last_video > self.STALE_VIDEO_S):
                self.submit(self._sup(Op.SELECT_VIDEO, STATION_LOOP if STATION_LOOP in self.by_channel else SAFE_VIDEO,
                                      f"video stale on {s.video_bus}"))
            a = self.by_channel.get(s.audio_bus)
            if a and s.audio_bus != SAFE_AUDIO and (not a.last_audio or now - a.last_audio > self.STALE_AUDIO_S):
                self.submit(self._sup(Op.SELECT_AUDIO, self.audio_fallback, f"audio stale on {s.audio_bus}"))
        return True

    @staticmethod
    def _sup(op, source, reason):
        return Command(op=op, origin=Origin.SUPERVISOR, actor="watchdog",
                       idempotency_key=f"sup-{uuid.uuid4()}", source=source, reason=reason)

    def status(self) -> dict:
        now = time.monotonic()
        st = asdict(self.engine.state)
        st["killed_sources"] = sorted(st["killed_sources"])
        st = {k: (v.value if hasattr(v, "value") else v) for k, v in st.items()}
        return {
            "engine": st,
            "programme": {
                "uptime_s": round(now - self.programme.started, 1),
                "frames": self.programme.frames,
                "audio_rms_db": self.programme.level_db,
            },
            "sources": {sid: s.health(now) for sid, s in self.sources.items()},
        }

    def run(self, port: int):
        for s in self.sources.values():
            s.start()
        self.programme.start()
        self._sync()
        GLib.timeout_add(500, self._watchdog)
        server = ThreadingHTTPServer(("127.0.0.1", port), _handler(self))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        log.info("control on http://127.0.0.1:%d", port)
        loop = GLib.MainLoop()
        self._loop = loop
        try:
            loop.run()
        finally:
            server.shutdown()
            self.programme.stop()
            for s in self.sources.values():
                s.stop()

    def shutdown(self):
        GLib.idle_add(self._loop.quit)


def _handler(worker: Worker):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/state":
                return self._send(200, worker.status())
            if self.path == "/audit":
                return self._send(200, worker.audit)
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path == "/shutdown":
                if self.headers.get("Authorization") != f"Bearer {worker.operator_token}":
                    return self._send(401, {"error": "unauthorized"})
                worker.shutdown()
                return self._send(200, {"ok": True})
            if self.path != "/command":
                return self._send(404, {"error": "not found"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                cmd = Command(
                    op=Op(body["op"]),
                    origin=Origin(body.get("origin", "operator")),
                    actor=body.get("actor", "unknown"),
                    idempotency_key=body.get("idempotency_key") or str(uuid.uuid4()),
                    # authorization comes from the credential, never from the body
                    authorized=self.headers.get("Authorization") == f"Bearer {worker.operator_token}",
                    source=body.get("source"),
                    value=body.get("value"),
                    reason=body.get("reason", ""),
                )
            except (KeyError, ValueError, json.JSONDecodeError) as e:
                return self._send(400, {"error": str(e)})
            ack = worker.submit(cmd)
            st = worker.status()["engine"]
            self._send(200 if ack.accepted else 409, {
                "accepted": ack.accepted, "reason": ack.reason, "duplicate": ack.duplicate, "state": st,
            })
    return H


def main(argv=None):
    p = argparse.ArgumentParser(description="CLUB66 Gate I playout worker")
    p.add_argument("--output", default=os.environ.get("CLUB66_OUTPUT", "programme.flv"),
                   help="file path or rtmp(s):// URL. Use CLUB66_OUTPUT so a stream key never appears in shell history.")
    p.add_argument("--srt", action="append", default=[], metavar="NAME=PORT",
                   help="live SRT listener, e.g. artist-a=9001 (source id live/artist-a)")
    p.add_argument("--file", action="append", default=[], metavar="NAME=PATH",
                   help="looped media file, e.g. set1=/media/set1.mp4 (source id file:set1)")
    p.add_argument("--station-loop", help="file for the station loop (default: generated pattern)")
    p.add_argument("--overlay", help="transparent 1920x1080 PNG composited over programme video")
    p.add_argument("--port", type=int, default=8700)
    p.add_argument("--preset", default="veryfast", help="x264 speed preset")
    args = p.parse_args(argv)

    token = os.environ.get("CLUB66_OPERATOR_TOKEN")
    if not token:
        raise SystemExit("set CLUB66_OPERATOR_TOKEN")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    Gst.init(None)
    missing = [e for e in REQUIRED_ELEMENTS if Gst.ElementFactory.find(e) is None]
    if missing:
        raise SystemExit(
            "missing GStreamer elements: " + ", ".join(missing) + ". Install: gstreamer1.0-plugins-base "
            "gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-libav gstreamer1.0-x")
    sources = [safe_source(), station_loop_source(args.station_loop)]
    for spec in args.srt:
        name, port = spec.split("=", 1)
        sources.append(srt_source(f"live/{name}", int(port), passphrase=os.environ.get("CLUB66_SRT_PASSPHRASE")))
    for spec in args.file:
        name, path = spec.split("=", 1)
        sources.append(file_source(f"file:{name}", path))
    Worker(sources, args.output, args.overlay, token, args.preset).run(args.port)


if __name__ == "__main__":
    main()
