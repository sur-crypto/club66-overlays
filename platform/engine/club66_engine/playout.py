"""Playout worker: persistent encoder, independent audio/video routing, graphics and previews.

Topology (one process, several GStreamer pipelines):

  source pipelines (start/stop/restart independently)
    safe:slate / safe:silence   CLUB66 logo slate and silence, always running
    station:starting|loop|end   rendered station loops (from the overlay pages)
    live/<name>                 SRT listener for a remote artist (OBS -> SRT)
    file:<name>                 looped local media file (recorded set / visuals)
    visual:player               the visual programme: approved clips chosen by visual mode
                                (auto / curated / manual), picture only, never sound
        each ends in intervideosink / interaudiosink channel=<source id>, plus a
        2 fps JPEG thumbnail for the operator's preview

  programme pipeline (never restarted on a source change)
    intervideosrc x N -> input-selector (video) -> compositor -> tee -> x264 -> flvmux -> output
       base layer (live black), programme video, graphics layers --^     \\-> 5 fps JPEG preview
    interaudiosrc x N -> input-selector (audio) -> level -> AAC --------------^

Sources travel at full 1080p30 so nothing is upscaled on air. Inter elements emit
black/silence when their source has nothing, so a dying input can never stall the
encoder. All routing decisions go through club66_engine.state.Engine; this module
only mirrors accepted state into the pipelines.

Runs on the system Python with PyGObject (python3-gi, python3-gst-1.0).
"""

from __future__ import annotations

import argparse
from datetime import datetime
import collections
import faulthandler
import json
import logging
import os
import re
import shutil
import threading
import time
import urllib.parse
import uuid
import sys
from dataclasses import asdict, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from .state import (SAFE_AUDIO, SAFE_VIDEO, VISUAL_PLAYER, Ack, Command, Engine, Mode, Op, Origin,  # noqa: E402
                    Output, VisualMode)
from .visuals import DWELL_STEPS, WEIGHTS, Library, Refused, Selection, Selector, approvable, flash_policy  # noqa: E402
from .link import IngestGate, PortalLink  # noqa: E402
from .delay import DelayLine, tag_info, VIDEO as FLV_VIDEO  # noqa: E402
from .archive import Archive  # noqa: E402
from .timeline import Timeline  # noqa: E402

log = logging.getLogger("club66.playout")

W, H, FPS = 1920, 1080, 30
VIDEO_CAPS = f"video/x-raw,width={W},height={H},framerate={FPS}/1,pixel-aspect-ratio=1/1"
AUDIO_CAPS = "audio/x-raw,rate=48000,channels=2"
BUS_VIDEO = f"video/x-raw,format=I420,{VIDEO_CAPS[len('video/x-raw,'):]}"
BUS_AUDIO = "audio/x-raw,format=S16LE,layout=interleaved,rate=48000,channels=2"
STATION_LOOP = "station:loop"
SIGNAL = "visual:signal"
SPEAKER_CHANNEL = "c66-speaker-feed"
SMART_VJ = "visual:booth"
BUSY_S = 5.0                    # a caller that sent nothing for this long no longer holds its input
VJMON_CHANNEL = "c66-vj-monitor"       # guest VJs' private music monitor (CLUB66-ADD-VJ-AUDIO-2026-V1)
DEFAULT_ASSETS = Path(__file__).resolve().parent.parent / "assets"
CONSOLE_HTML = Path(__file__).resolve().parent / "console.html"
# Checked at startup so a missing package fails with a clear message, not mid-pipeline.
REQUIRED_ELEMENTS = [
    "videotestsrc", "audiotestsrc", "textoverlay", "intervideosink", "intervideosrc", "interaudiosink",
    "interaudiosrc", "input-selector", "compositor", "videoconvert", "videoscale", "videorate",
    "audioconvert", "audioresample", "level", "x264enc", "h264parse", "avenc_aac", "aacparse", "flvmux",
    "valve", "rtmp2sink", "filesink", "srtsrc", "decodebin", "uridecodebin", "pngdec", "imagefreeze",
    "tee", "jpegenc", "appsink", "appsrc",
]
FREEZE_DIFF = 0.6        # mean grey-level change between pictures half a second apart that counts as movement
DEFAULT_CARD_SUB = "club66.tv"   # neutral station default; the event's own line comes from its Event Studio package


def _jpeg_branch(name: str, fps: int, width: int, height: int, quality: int, gated: bool = False) -> str:
    """A tee branch that keeps the latest frame as JPEG in an appsink, never blocking the tee.
    gated: the branch sits behind a closed valve, so its sink must not wait for a first frame (async=false),
    or the whole pipeline would stall waiting for it."""
    return (f"queue leaky=downstream max-size-buffers=1 ! videorate drop-only=true ! "
            f"video/x-raw,framerate={fps}/1 ! videoscale ! video/x-raw,width={width},height={height} ! "
            f"videoconvert ! jpegenc quality={quality} ! "
            f"appsink name={name} max-buffers=1 drop=true emit-signals=true sync=false{' async=false' if gated else ''}")


def _sinks(channel: str, meter: bool = False) -> tuple[str, str]:
    lvl = "level name=alevel interval=250000000 ! " if meter else ""
    # Live inputs also keep a tiny greyscale picture twice a second, to tell a frozen picture
    # (frames still arriving, image not changing) from a live one.
    sig = (f"vt. ! queue leaky=downstream max-size-buffers=1 ! videorate drop-only=true ! video/x-raw,framerate=2/1 ! "
           f"videoscale ! videoconvert ! video/x-raw,format=GRAY8,width=32,height=18 ! "
           f"appsink name=sig max-buffers=1 drop=true emit-signals=true sync=false ") if meter else ""
    return (
        f"videoconvert ! videoscale ! videorate ! {BUS_VIDEO} ! tee name=vt "
        f"vt. ! queue ! intervideosink channel=\"{channel}\" "
        f"vt. ! {_jpeg_branch('thumb', 2, 480, 270, 70)} {sig}"
        # Preview bus: 15 fps, 960 x 540, closed unless this input is the one on preview. The gate drops picture
        # buffers only and passes every event (end-of-stream, flushes on seek), so looping clips keep looping.
        f"vt. ! identity name=pvgate ! {_jpeg_branch('pv', 15, 960, 540, 78, gated=True)} ",
        f"audioconvert ! audioresample ! {BUS_AUDIO} ! {lvl}interaudiosink channel=\"{channel}\"",
    )


def _level_of(msg) -> list[float] | None:
    """RMS dB per channel from a level element message."""
    m = re.search(r"rms=\([A-Za-z]+\)[<{]([^>}]*)[>}]", msg.get_structure().to_string())
    return [round(float(x), 1) for x in m.group(1).split(",")] if m else None


def _latest_jpeg(appsink, store, attr):
    """Connect an appsink so store.<attr> always holds the newest JPEG bytes."""
    def keep(sample):
        if sample is not None:
            buf = sample.get_buffer()
            setattr(store, attr, buf.extract_dup(0, buf.get_size()))
        return Gst.FlowReturn.OK
    appsink.connect("new-sample", lambda sink: keep(sink.emit("pull-sample")))
    # A paused pipeline (a cued recorded set) delivers its frame as a preroll sample, not a normal one.
    appsink.connect("new-preroll", lambda sink: keep(sink.emit("pull-preroll")))


class Source:
    """One input with its own pipeline, health tracking and thumbnail."""

    def __init__(self, sid: str, description: str, kind: str, label: str, loop_file: bool = False,
                 video_channel: str | None = None, audio_channel: str | None = None,
                 element_props: dict[str, dict[str, str]] | None = None):
        self.sid = sid
        self.kind = kind            # safe | station | live | file
        self.label = label
        # Set after parsing so secrets never pass through the launch-string parser.
        self.element_props = element_props or {}
        self.video_channel = video_channel or sid
        self.audio_channel = audio_channel or sid
        self.has_audio = True
        self.has_video = True
        self.description = description
        self.loop_file = loop_file
        self.pipeline: Gst.Pipeline | None = None
        self.last_video = 0.0
        self.last_audio = 0.0
        self.restarts = 0
        self.stopped = False
        self.thumb: bytes | None = None
        self.pv: bytes | None = None          # latest preview-bus frame (only while on preview)
        self.on_preview = False
        self.after_start = None          # callable(pipeline): e.g. connect SRT access control
        self.vprobes: list = []          # extra buffer probes on vtap (the Visual Booth's live layers), kept on restart
        self.level_db: list[float] | None = None
        self.stale_grace = 0.0           # extra seconds before "stale" (live inputs: their SRT receive latency)
        self.picture_changed = 0.0       # last time the picture visibly changed (live inputs)
        self._sig_prev = None

    def start(self, target=None) -> None:
        self.stopped = False
        self.pipeline = Gst.parse_launch(self.description)
        for el_name, props in self.element_props.items():
            el = self.pipeline.get_by_name(el_name)
            for k, v in props.items():
                Gst.util_set_object_arg(el, k, v)
        for name, attr in (("vtap", "last_video"), ("atap", "last_audio")):
            el = self.pipeline.get_by_name(name)
            if el is not None:
                el.get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, self._mark(attr))
                for extra in (self.vprobes if name == "vtap" else ()):
                    el.get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, extra)
        if self.kind == "live":                                        # staging calibration only (VJA-03)
            from . import calibration
            mk, vt = calibration.marker_for("decoded:" + self.sid), self.pipeline.get_by_name("vtap")
            if mk is not None and vt is not None:
                mk.attach(vt.get_static_pad("src"))
        thumb = self.pipeline.get_by_name("thumb")
        if thumb is not None:
            _latest_jpeg(thumb, self, "thumb")
        pv = self.pipeline.get_by_name("pv")
        if pv is not None:
            _latest_jpeg(pv, self, "pv")
        gate = self.pipeline.get_by_name("pvgate")
        if gate is not None:
            gate.get_static_pad("sink").add_probe(
                Gst.PadProbeType.BUFFER, lambda pad, info: Gst.PadProbeReturn.OK if self.on_preview else Gst.PadProbeReturn.DROP)
        sig = self.pipeline.get_by_name("sig")
        if sig is not None:
            sig.connect("new-sample", self._on_signature)
        if self.after_start:
            self.after_start(self.pipeline)
        bus = self.pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._on_message)
        self.pipeline.set_state(target or Gst.State.PLAYING)

    def set_preview(self, on: bool) -> None:
        """Open or close this input's preview-bus branch (only the input on preview spends CPU on it)."""
        self.on_preview = on
        if not on:
            self.pv = None

    def _on_signature(self, sink):
        sample = sink.emit("pull-sample")
        if sample is not None:
            buf = sample.get_buffer()
            data = buf.extract_dup(0, buf.get_size())
            prev, self._sig_prev = self._sig_prev, data
            if prev is None or len(prev) != len(data) or \
                    sum(abs(a - b) for a, b in zip(prev, data)) / max(1, len(data)) > FREEZE_DIFF:
                self.picture_changed = time.monotonic()
        return Gst.FlowReturn.OK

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
        self.thumb = self.pv = None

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
        if msg.type == Gst.MessageType.ELEMENT and msg.get_structure().get_name() == "level":
            self.level_db = _level_of(msg)
            return
        if msg.type in (Gst.MessageType.EOS, Gst.MessageType.ERROR) and not self.loop_file:
            # Connection gone: stale now, even if a drain just delivered buffered media.
            self.last_video = self.last_audio = 0.0
            self.thumb = None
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
        h = {
            "label": self.label,
            "kind": self.kind,
            "video_age_s": round(now - self.last_video, 2) if self.last_video else None,
            "audio_age_s": round(now - self.last_audio, 2) if self.last_audio else None,
            "restarts": self.restarts,
            "running": self.pipeline is not None,
            "thumb": self.thumb is not None,
        }
        if self.kind == "live":
            h["level_db"] = self.level_db if self.last_audio and now - self.last_audio < 2 else None
            h.update(self._live_details())
        return h

    def _live_details(self) -> dict:
        """Received picture size/rate and SRT link figures, for the green room."""
        out = {}
        if self.pipeline is None:
            return out
        vt = self.pipeline.get_by_name("vtap")
        caps = vt.get_static_pad("src").get_current_caps() if vt else None
        if caps and self.last_video:
            st = caps.get_structure(0)
            ok_w, w = st.get_int("width")
            ok_h, h_ = st.get_int("height")
            ok_f, num, den = st.get_fraction("framerate")
            out["video"] = {"width": w if ok_w else None, "height": h_ if ok_h else None,
                            "fps": round(num / den, 2) if ok_f and den else None}
        srt = self.pipeline.get_by_name("srt")
        if srt is not None:
            try:
                st = srt.get_property("stats")
                txt = (st.to_string() if st else "").replace("\\", "")   # per-caller stats are nested and escaped
                def num(key):
                    m = re.search(key + r"=\([a-z0-9]+\)(-?[\d.]+)", txt)
                    return float(m.group(1)) if m else None
                out["srt"] = {"rtt_ms": num("rtt-ms"), "lost": num("packets-received-lost"),
                              "mbps": num("receive-rate-mbps"), "bytes": num("bytes-received-total")}
            except Exception:
                pass
        return out


def safe_source(slate_png: str | None = None) -> Source:
    v, _ = _sinks(SAFE_VIDEO)
    _, a = _sinks(SAFE_AUDIO)
    if slate_png:
        video = (f"filesrc location=\"{slate_png}\" ! pngdec ! videoconvert ! videoscale ! "
                 f"video/x-raw,format=I420,width={W},height={H} ! imagefreeze is-live=true ! "
                 f"video/x-raw,framerate={FPS}/1 ! identity name=vtap ! {v} ")
    else:
        video = (f"videotestsrc is-live=true pattern=solid-color foreground-color=0xff060606 ! "
                 f"textoverlay text=\"CLUB66\" font-desc=\"Sans 28\" valignment=center halignment=center "
                 f"color=0xffe9e4da ! identity name=vtap ! {v} ")
    desc = video + f"audiotestsrc is-live=true wave=silence ! identity name=atap ! {a}"
    return Source("safe", desc, "safe", "Safe slate", video_channel=SAFE_VIDEO, audio_channel=SAFE_AUDIO)


def pattern_source(sid: str, label: str) -> Source:
    v, a = _sinks(sid)
    desc = (f"videotestsrc is-live=true pattern=gamut ! identity name=vtap ! {v} "
            f"audiotestsrc is-live=true wave=silence ! identity name=atap ! {a}")
    return Source(sid, desc, "station", label)


def srt_source(sid: str, port: int, latency_ms: int = 200, passphrase: str | None = None,
               picture_only: bool = False) -> Source:
    """SRT listener. With a passphrase, only senders using the same passphrase
    (AES-128) can connect; others are refused during the handshake.

    picture_only (guest VJ inputs, Visual Programming addendum): any sound the sender includes is
    decoded and dropped at ingest, never reaching an audio bus, so a VJ feed can only ever be picture."""
    v, a = _sinks(sid, meter=True)
    props = {}
    if passphrase:
        if not 10 <= len(passphrase) <= 79:
            raise SystemExit("CLUB66_SRT_PASSPHRASE must be 10-79 characters")
        props = {"srt": {"passphrase": passphrase, "pbkeylen": "16"}}
    desc = (
        f"srtsrc name=srt uri=\"srt://0.0.0.0:{port}?mode=listener\" latency={latency_ms} wait-for-connection=true ! "
        f"queue ! decodebin name=d "
        f"d. ! video/x-raw ! queue ! identity name=vtap ! {v} "
        + (f"d. ! audio/x-raw ! queue ! fakesink sync=false async=false" if picture_only else
           f"d. ! audio/x-raw ! queue ! identity name=atap ! {a}")
    )
    name = sid.split("/", 1)[-1].replace("-", " ").title()
    if picture_only:
        name = name.replace("Vj ", "VJ ")
    src = Source(sid, desc, "live", f"{name} (port {port}{', picture only' if picture_only else ''})", element_props=props)
    # On (re)connect the first frames pass vtap, then nothing for about the receive latency: the sinks hold each picture
    # until the clock reaches its time plus the pipeline latency (this SRT latency + ~0.7 s demuxer), and the queue in
    # front of the inter sink has room for only a few raw frames, so this streaming thread waits that long, while SRT
    # keeps receiving. Measured 2.1 s at the engine's default 1500 ms. The stale watchdog allows for it so a healthy
    # artist is never cut away, and the green room is told the same verdict (Worker._green_room), never a bare age.
    src.stale_grace = latency_ms / 1000
    src.has_audio = not picture_only
    return src


def file_source(sid: str, path: str, kind: str = "file", label: str | None = None) -> Source:
    v, a = _sinks(sid)
    uri = Path(path).resolve().as_uri()
    desc = (
        f"uridecodebin uri={uri} name=d "
        f"d. ! video/x-raw ! queue ! identity name=vtap ! {v} "
        f"d. ! audio/x-raw ! queue ! identity name=atap ! {a}"
    )
    src = Source(sid, desc, kind, label or sid.split(":", 1)[-1], loop_file=True)
    src.file_path = path                     # for loudness measurement
    return src


def repoint_file(src: Source, path: str) -> None:
    """Play another file in a file source (a station screen in another look): the same pipeline with the new
    location, restarted at once if it is running. Its last media times are kept, as in a restart after an error, so
    the stale watchdog never sees a gap. Callers re-point a source only while it is off the programme."""
    old, new = Path(src.file_path).resolve().as_uri(), Path(path).resolve().as_uri()
    src.description = src.description.replace(f"uri={old} ", f"uri={new} ", 1)
    src.file_path = path
    if src.pipeline is not None and not src.stopped:
        src.pipeline.get_bus().remove_signal_watch()
        src.pipeline.set_state(Gst.State.NULL)
        src.start()


class BoothSource(Source):
    """Only the experimental booth shares a pipeline lifecycle lock with its renderer."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.pipeline_lock=threading.RLock()
        self.appsrc=True        # False when the GL renderer (vj_glbooth) draws the booth: no appsrc in the pipeline

    def start(self,target=None):
        with self.pipeline_lock:
            self.last_video=0.0
            super().start(target)
            if not self.appsrc: return
            # Bound the nonblocking appsrc's internal queue, as well as the downstream queue.
            src=self.pipeline.get_by_name("src")
            src.set_property("max-buffers",2)
            src.set_property("leaky-type",2)  # downstream: drop oldest

    def stop(self):
        with self.pipeline_lock:
            super().stop()

    def _restart(self):
        with self.pipeline_lock:
            return super()._restart()

    def _on_message(self,bus,msg):
        # Stale bus callbacks after stop/restart must not restart killed content.
        with self.pipeline_lock:
            if self.stopped or self.pipeline is None or bus!=self.pipeline.get_bus(): return
            return super()._on_message(bus,msg)


class RecordedSource(Source):
    """A recorded set: cued at its first frame, played once from the top when taken.

    It does not run until it is taken, so taking it always starts the set at the beginning
    (not wherever a loop happened to be). At the end it stops; the watchdog then falls back
    to the safe sound and picture as for any lost input. Sound-only files (WAV, MP3, FLAC)
    have no picture bus: they play with whatever picture is on air, normally the visuals.
    """

    def __init__(self, sid: str, path: str, label: str):
        from gi.repository import GstPbutils
        self.file_path = path
        uri = Path(path).resolve().as_uri()
        try:
            info = GstPbutils.Discoverer.new(10 * Gst.SECOND).discover_uri(uri)
            has_video = bool(info.get_video_streams())
            has_audio = bool(info.get_audio_streams())
            duration = info.get_duration() / Gst.SECOND if info.get_duration() else None
        except GLib.Error as e:
            raise SystemExit(f"{path}: cannot read this file ({e.message})")
        if not has_audio and not has_video:
            raise SystemExit(f"{path}: no sound or picture found")
        v, a = _sinks(sid)
        desc = f"uridecodebin uri={uri} name=d "
        if has_video:
            desc += f"d. ! video/x-raw ! queue ! identity name=vtap ! {v} "
        if has_audio:
            desc += f"d. ! audio/x-raw ! queue ! identity name=atap ! {a} "
        super().__init__(sid, desc, "file", label)
        self.has_video, self.has_audio, self.duration = has_video, has_audio, duration
        self.phase = "cued"          # cued | playing | ended

    def start(self, target=None) -> None:
        super().start(target or Gst.State.PAUSED)      # prerolled at the first frame
        self.phase = "cued"

    def play_from_start(self) -> None:
        if self.pipeline is None:
            self.start()
        self.pipeline.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, 0)
        self.pipeline.set_state(Gst.State.PLAYING)
        self.phase = "playing"
        now = time.monotonic()                         # starting is not a lost signal
        self.last_audio = now if self.has_audio else 0.0
        self.last_video = now if self.has_video else 0.0

    def ensure_playing(self) -> None:
        if self.phase != "playing" and not self.stopped:
            self.play_from_start()

    def set_preview(self, on: bool) -> None:
        super().set_preview(on)
        if on and self.pipeline is not None and self.phase != "playing":
            # Paused at its cue point: re-show that frame so it reaches the preview bus (nothing plays, nothing airs).
            ok, pos = self.pipeline.query_position(Gst.Format.TIME)
            self.pipeline.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.ACCURATE, pos if ok and pos > 0 else 0)

    def cue(self) -> None:
        """Back to the first frame, paused."""
        if self.pipeline is None:
            self.start()
        self.pipeline.set_state(Gst.State.PAUSED)
        self.pipeline.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, 0)
        self.phase = "cued"

    def position(self) -> float | None:
        if self.pipeline is None:
            return None
        ok, pos = self.pipeline.query_position(Gst.Format.TIME)
        return round(pos / Gst.SECOND, 1) if ok and pos >= 0 else None

    def position_reading(self) -> tuple[float | None, float]:
        """Unrounded play position (s) and the monotonic time it was read. Only the Smart VJ beat grid uses it."""
        pipe = self.pipeline
        if pipe is None or self.phase != "playing":
            return None, time.monotonic()
        ok, pos = pipe.query_position(Gst.Format.TIME)
        return (pos / Gst.SECOND if ok and pos >= 0 else None), time.monotonic()

    def _on_message(self, bus, msg):
        if msg.type == Gst.MessageType.EOS:
            log.info("recorded set %s ended", self.sid)
            self.phase = "ended"
            self.last_audio = self.last_video = 0.0      # nothing more is coming: fall back now
            return
        if msg.type == Gst.MessageType.ERROR:
            err, _ = msg.parse_error()
            log.warning("recorded set %s error: %s; cueing it again", self.sid, err.message)
            self.phase = "ended"
            self.last_audio = self.last_video = 0.0
            GLib.idle_add(lambda: (self.stop(), self.start(), False)[2])
            return

    def health(self, now: float) -> dict:
        h = super().health(now)
        h.update(phase=self.phase, position_s=self.position() if self.phase == "playing" else
                 (0.0 if self.phase == "cued" else None),
                 duration_s=round(self.duration, 1) if self.duration else None, has_video=self.has_video)
        return h


class VisualPlayer(Source):
    """The visual programme input: plays one approved clip at a time, looped, picture only.

    Clip audio is never decoded (only the picture stream is exposed), so incidental sound
    can never reach the music bus. Changing clip rebuilds this small pipeline only; the programme keeps running and
    holds the last frame for the few hundred milliseconds that takes.

    Clips do not write the shared picture themselves: each clip ends in an appsink, and one small relay pipeline that
    outlives every clip (appsrc ! intervideosink) writes it. A stopping intervideosink clears the shared picture, so a
    clip's own sink stopping at every change showed one black frame (19 Dec); the relay's sink stops only when the
    visuals are taken off (or killed), which must clear the picture.
    """

    def __init__(self):
        super().__init__(VISUAL_PLAYER, "", "visual", "Visuals", loop_file=True)
        self.has_audio = False
        self.asset: str | None = None
        self.path: Path | None = None
        self.started_at = 0.0
        self.on_failure = lambda asset, reason: None
        self._errors = 0
        self._relay = None          # appsrc ! intervideosink: the only writer of the shared picture
        self._relay_src = None
        self._feeder = None         # the clip pipeline whose frames the relay passes on
        self._pipe_asset: dict = {}  # clip pipeline -> its asset (make before break: two can run for a moment)
        self.feeding_asset: str | None = None   # the clip actually on the picture now (not the one just asked for)
        self.on_feeding = lambda asset: None    # called on the main loop when that changes
        self.clip_last = 0.0        # last frame from the clip on the picture (before the relay)
        self._relay_since = 0.0     # when the current relay was started
        self._relay_restarts: list[float] = []
        self.relay_failed = False   # recovery given up: the supervisor keeps the picture on its fallback

    feeding_asset = None                # class defaults, for players built without __init__ (tests)
    on_feeding = staticmethod(lambda asset: None)
    RETIRE_AFTER_FIRST_FRAME_MS = 120   # the new clip has written a few frames before the old one lets go
    RETIRE_FALLBACK_MS = 3000           # a new clip that never starts: the old one still stops
    RELAY_STALE_S = 2.0                 # clip frames arriving but none leaving the relay for this long: relay broken
    RELAY_RETRIES, RELAY_RETRY_WINDOW_S = 3, 600.0   # at most this many relay restarts in this window, then give up
    RELAY_QUEUE_BUFFERS = 3             # frames the relay may hold; older frames are dropped, memory stays bounded

    def play(self, asset: str | None, path: Path | None) -> None:
        if asset == self.asset and self.pipeline is not None:
            return
        # Make before break (19 Dec): stopping the old clip first cleared the shared picture, and the programme showed
        # black for 4-6 frames until the new clip's first frame. The old clip now keeps running until the new one
        # has delivered frames, then stops.
        old, self.pipeline = self.pipeline, None
        self.asset, self.path = asset, path
        self._errors = 0
        if self.relay_failed:
            self._relay_stop()      # a given-up relay stays down until the visuals are taken off and on again
        if asset and path:
            v, _ = _sinks(VISUAL_PLAYER)
            v = v.replace(f'intervideosink channel="{VISUAL_PLAYER}"', "appsink name=relay sync=true max-buffers=2 drop=true emit-signals=true")
            # Only the picture is exposed: any sound in the clip is never decoded or linked. (A sink for
            # it would also stop the loop: a clip without sound would never let that sink finish.)
            self.description = (
                f"uridecodebin uri={path.resolve().as_uri()} caps=\"video/x-raw(ANY)\" expose-all-streams=false name=d "
                f"d. ! queue ! identity name=ctap ! {v}")
            self.started_at = time.monotonic()
            self.start()
            if self.pipeline is not None:
                self._pipe_asset[self.pipeline] = asset
            # A clip change is not a lost signal: the new clip gets the usual grace period to
            # deliver its first frame before the watchdog may treat the player as stale.
            self.last_video = time.monotonic()
            if old is not None:
                self._retire_when_new_plays(old)
                return
        if old is not None:
            self._retire(old)
        if not (asset and path):
            self._relay_stop()          # visuals off: the shared picture is cleared, as before
            self.relay_failed, self._relay_restarts = False, []
            self.stopped = True
            self.last_video = self.last_audio = 0.0
            self.thumb = self.pv = None

    def _retire(self, pipe) -> bool:
        if pipe is not None:
            pipe.get_bus().remove_signal_watch()
            pipe.set_state(Gst.State.NULL)
            getattr(self, "_pipe_asset", {}).pop(pipe, None)
        return False

    def _retire_when_new_plays(self, old) -> None:
        done = {"retired": False}

        def retire():
            if not done["retired"]:
                done["retired"] = True
                self._retire(old)
            return False

        def first_frame(pad, info):
            GLib.timeout_add(self.RETIRE_AFTER_FIRST_FRAME_MS, retire)
            return Gst.PadProbeReturn.REMOVE

        tap = self.pipeline.get_by_name("ctap") if self.pipeline is not None else None
        if tap is None:
            retire()
            return
        tap.get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, first_frame)
        GLib.timeout_add(self.RETIRE_FALLBACK_MS, retire)

    def start(self) -> None:
        if self.asset and self.path:
            self._relay_start()
            super().start()
            sink = self.pipeline.get_by_name("relay")
            if sink is not None:
                pipe = self.pipeline
                sink.connect("new-sample", lambda appsink: self._forward(pipe, appsink))
            tap = self.pipeline.get_by_name("ctap")
            if tap is not None:
                tap.get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, self._mark("clip_last"))

    def stop(self) -> None:
        super().stop()
        self._relay_stop()              # KILL: nothing of the clip may stay on the shared picture
        self.asset = self.path = None

    def _relay_start(self) -> None:
        if self._relay is not None or self.relay_failed:
            return
        # last_video (what the supervisor's stale-picture check reads) is stamped where frames LEAVE the relay, so a
        # broken relay looks like a lost picture: the supervisor moves the picture to its fallback; sound is untouched.
        self._relay = Gst.parse_launch(
            f"appsrc name=rsrc is-live=true format=time caps=\"{BUS_VIDEO}\" max-bytes=0 "
            f"max-buffers={self.RELAY_QUEUE_BUFFERS} leaky-type=downstream block=false ! identity name=vtap ! "
            f"intervideosink channel=\"{VISUAL_PLAYER}\" sync=false async=false")
        self._relay_src = self._relay.get_by_name("rsrc")
        self._relay.get_by_name("vtap").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, self._mark("last_video"))
        self._relay_since = time.monotonic()
        self._relay.set_state(Gst.State.PLAYING)

    def _set_feeding(self, asset) -> None:
        """From the streaming thread: the clip now on the picture; the worker hears it on the main loop."""
        if asset != self.feeding_asset:
            self.feeding_asset = asset
            GLib.idle_add(lambda: (self.on_feeding(asset), False)[1])

    def _relay_stop(self, keep_feeder: bool = False) -> None:
        relay, self._relay, self._relay_src = self._relay, None, None
        if not keep_feeder:
            self._feeder = None
            self._set_feeding(None)
        if relay is not None:
            relay.set_state(Gst.State.NULL)

    def check_relay(self, now: float) -> str | None:
        """Called by the supervisor's watchdog. Restarts a relay that has stopped passing frames while its clip is
        still delivering them, at most RELAY_RETRIES times in RELAY_RETRY_WINDOW_S. Never after a kill or with the
        visuals off. Returns a message for the operator when it acts or gives up, else None."""
        if self.stopped or self._relay is None or not self.asset or self.relay_failed:
            return None
        clip_ok = self.clip_last and now - self.clip_last < 1.0
        relay_quiet = now - max(self.last_video, self._relay_since) > self.RELAY_STALE_S
        if not (clip_ok and relay_quiet):
            return None
        self._relay_restarts = [t for t in self._relay_restarts if now - t < self.RELAY_RETRY_WINDOW_S]
        if len(self._relay_restarts) >= self.RELAY_RETRIES:
            self.relay_failed = True
            self._relay_stop()
            return (f"visual relay failed {self.RELAY_RETRIES} times in {self.RELAY_RETRY_WINDOW_S / 60:.0f} min: "
                    f"visuals held on the fallback picture; sound unaffected")
        self._relay_restarts.append(now)
        self._relay_stop(keep_feeder=True)
        self._relay_start()
        return f"visual relay passed no frames for {self.RELAY_STALE_S:g} s: restarted ({len(self._relay_restarts)} of {self.RELAY_RETRIES})"

    def _forward(self, pipe, appsink):
        """A clip's frame: passed on if that clip is the one on the picture. The new clip takes over at its first frame;
        until then the old one keeps the picture moving."""
        sample = appsink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.OK
        if pipe is not self._feeder:
            if pipe is not self.pipeline:
                return Gst.FlowReturn.OK        # the old clip, after the new one has taken over
            self._feeder = pipe
            self._set_feeding(getattr(self, "_pipe_asset", {}).get(pipe))
        src = self._relay_src
        if src is not None:
            buf = sample.get_buffer().copy()    # shares the picture memory; the relay restamps it
            buf.pts = buf.dts = Gst.CLOCK_TIME_NONE
            src.emit("push-buffer", buf)
        return Gst.FlowReturn.OK

    def _on_message(self, bus, msg):
        if self.stopped:
            return
        if self.pipeline is None or bus is not self.pipeline.get_bus():
            return          # the clip being retired: its end or errors no longer concern the player
        if msg.type == Gst.MessageType.ERROR:
            self._errors += 1
            if self._errors >= 3:      # a clip that will not play is taken out, not retried for ever
                err, _ = msg.parse_error()
                log.warning("visual %s failed: %s", self.asset, err.message)
                asset = self.asset
                self.stopped = True
                GLib.idle_add(lambda: self.on_failure(asset, f"playback failed: {err.message}") and False)
                return
        super()._on_message(bus, msg)


def layer_shown(gid: str, always_on: bool, state, clean: bool = False, next_ready: bool = False, camcap_for=None) -> bool:
    """Whether a graphics layer is on air now (a pure rule, so it can be tested without a pipeline)."""
    # Graphics never sit on the safe slate or on full-screen station screens.
    over_programme = (state.output is Output.ON and state.video_bus != SAFE_VIDEO
                      and not state.video_bus.startswith("station:"))
    show = over_programme and (always_on or gid in state.graphics)
    if gid == "sponsor":       # the sponsor layer: off in any emergency state
        show = over_programme and bool(state.sponsor_campaign) and not state.emergency
    if gid == "next":          # the reverse: only over the intermission loop between sets. Not over Starting
        # soon: the Director keeps that screen clean (CLUB66, the show title and its date), 11 Dec.
        show = state.output is Output.ON and not state.emergency and next_ready and state.video_bus == "station:loop"
    if gid == "camcap":        # only over the camera picture it was drawn for, while that picture is on
        show = over_programme and not state.emergency and state.video_bus == VISUAL_PLAYER and camcap_for is not None
    if gid == "bug" and show and layer_shown("upnext", False, state):
        # The CLUB66 logo (bottom right) gives way to Up next, which takes the same corner for its few minutes near the
        # end of a set; it comes back when Up next goes (they overlapped in every look, found 24 Dec).
        show = False
    if clean:
        show = False           # natural picture: nothing overlaid (a partner credit stays off too: fail closed)
    return show


def _acq_sources(acq_status, lib) -> list:
    try:
        return acq_status(lib).get("sources", [])
    except (OSError, ValueError, KeyError):
        return []


class Graphic:
    """A compositor layer: a fixed PNG (logo bug) or an artist card the engine redraws ("card")."""

    def __init__(self, gid: str, path: str | None, x: int = 0, y: int = 0, label: str | None = None,
                 always_on: bool = False, kind: str = "static", source: str | None = None, h: int | None = None):
        self.gid, self.path, self.x, self.y = gid, path, x, y
        self.h = h            # a redrawn card layer's height (None: the card canvas, cards.CANVAS_H)
        self.label = label or gid
        self.always_on = always_on
        self.kind = kind
        self.source = source
        self.pad = None
        self.appsrc = None


class Programme:
    """The persistent output pipeline."""

    def __init__(self, vchannels: list[str], achannels: list[str], output: str,
                 graphics: list[Graphic], preset: str, safe_stream: bool = False,
                 video_kbps: int = 4500, audio_kbps: int = 160, smart_vj: bool = False):
        from .loudness import Leveller
        self.leveller = Leveller()
        self.loudness_of = lambda channel: None     # set by the worker: measured (LUFS, peak) of a file input
        self._abus = None                           # audio bus the pipeline is set to (after any fade)
        self._fade_to = None
        self.on_audio_transition = None       # opt-in staging analysis only
        self.frames = 0
        self.level_db: list[float] = []
        self.peak_db: list[float] = []
        self.preview: bytes | None = None
        self.started = time.monotonic()
        self.graphics = graphics
        self.on_fatal = lambda reason: None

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
        # Graphics: decoded and converted once, then repeated by imagefreeze (no per-frame work).
        def layer(k, g):
            if g.kind == "card":
                from .cards import CANVAS_W, CANVAS_H
                # Redrawable: each new card image replaces the frozen frame without touching the pipeline.
                head = (f"appsrc name=gfx{k} format=time is-live=false "
                        f"caps=video/x-raw,format=RGBA,width={CANVAS_W},height={g.h or CANVAS_H},framerate=0/1,"
                        # Fully specified, as pngdec's caps are: without interlace-mode the compositor can
                        # refuse them at start-up (not-negotiated), which stalls the whole programme.
                        f"pixel-aspect-ratio=1/1,interlace-mode=progressive ! ")
            else:
                head = f"filesrc location=\"{g.path}\" ! pngdec ! "
            return (head + f"videoconvert ! video/x-raw,format=AYUV ! imagefreeze is-live=true allow-replace=true ! "
                    f"video/x-raw,framerate={FPS}/1 ! comp.sink_{2 + k} ")
        layers = "".join(layer(k, g) for k, g in enumerate(graphics))
        # Speaker feed (F-13): the programme sound after levelling, before the broadcast encode, handed to its own pipeline
        # (speaker.py) so a speaker-side problem never reaches the programme. Muted while output is stopped.
        speaker_tap = "tee name=pat pat. ! queue ! " if (self.SPEAKER or self.VJMON) else ""
        # The alignment delay (align.py, VJA-03): staging only, after the tap so the VJs still hear the music early,
        # before the encoder; the safety delay is untouched, after it. Off: the pipeline is exactly as before.
        from . import align
        self.align = align.AlignStage() if (align.ENABLED and speaker_tap) else None
        align_stage = ("appsink name=alignin sync=false async=false emit-signals=true max-buffers=0 drop=false "
                       "appsrc name=alignout is-live=true format=time do-timestamp=false min-latency=0 ! ") if self.align else ""
        mux_queue = "queue max-size-buffers=0 max-size-bytes=0 max-size-time=3000000000" if self.align else "queue"
        speaker_branch = (f"pat. ! queue leaky=downstream max-size-buffers=0 max-size-bytes=0 max-size-time=200000000 ! "
                          f"volume name=spkmute ! interaudiosink channel=\"{SPEAKER_CHANNEL}\" sync=false async=false ") if self.SPEAKER else ""
        # The VJs' music monitor: the same sound, its own leaky branch and channel (vjmonitor in speaker.py), so a
        # receiver or MediaMTX problem never reaches the programme or the room. Muted while output is stopped.
        speaker_branch += (f"pat. ! queue leaky=downstream max-size-buffers=0 max-size-bytes=0 max-size-time=200000000 ! "
                           f"volume name=vjmute ! interaudiosink channel=\"{VJMON_CHANNEL}\" sync=false async=false ") if self.VJMON else ""
        # Every output (Twitch connection or recording) is fed from this tap, through the safety
        # delay when one is set, by the worker's output stage.
        sink = "appsink name=outtap emit-signals=true sync=false async=false max-buffers=0 drop=false"   # behind the Stop valve: see _sink
        # With a safety delay, a second, cheap encode of the safe slate and silence is kept ready
        # to replace dumped material (see delay.py).
        safe = (f"intervideosrc channel=\"{SAFE_VIDEO}\" timeout=1000000000 ! {BUS_VIDEO} ! queue leaky=downstream max-size-buffers=2 ! "
                f"videoconvert ! {VIDEO_CAPS},format=I420 ! "
                f"x264enc name=senc bitrate=800 speed-preset=superfast tune=zerolatency key-int-max={FPS // 2} ! "
                f"video/x-h264,profile=main ! h264parse ! queue ! smux. "
                f"audiotestsrc is-live=true wave=silence ! {AUDIO_CAPS} ! audioconvert ! avenc_aac bitrate=96000 ! aacparse ! queue ! smux. "
                f"flvmux name=smux streamable=true ! appsink name=safetap emit-signals=true sync=false max-buffers=0 drop=false "
                ) if safe_stream else ""
        vj_tap = ""
        flash_branch = ""
        if smart_vj:
            from .vj_bridge import tap_description
            vj_tap = tap_description()
            # Output flash monitor (Smart VJ staging): the finished programme picture, graphics included, before the
            # encoder and the safety delay; small, leaky, never holds the programme back.
            flash_branch = ("pt. ! queue leaky=downstream max-size-buffers=2 max-size-bytes=0 max-size-time=0 ! videoscale ! "
                            "videoconvert ! video/x-raw,format=RGB,width=96,height=52 ! "
                            "appsink name=flashmon emit-signals=true sync=false max-buffers=2 drop=true ")
        desc = (
            f"input-selector name=vsel sync-streams=false cache-buffers=false ! "
            # skip-to-first: on each switch the selector passes on a new segment; without it videorate fills the gap from
            # the segment start with duplicates, a backlog that grows with uptime and froze the picture in the soak (E-1).
            f"videoconvert ! videoscale ! videorate skip-to-first=true ! {VIDEO_CAPS},format=AYUV ! comp.sink_1 "
            # Live black base layer (sink_0): keeps the compositor on the pipeline clock, so
            # programme video stays in time with audio whatever else is loaded.
            # It is 16x16: only its clock matters, so it costs next to nothing to blend.
            f"videotestsrc is-live=true pattern=black ! video/x-raw,format=AYUV,width=16,height=16,framerate={FPS}/1 ! comp.sink_0 "

            f"compositor name=comp background=black ! videoconvert ! {VIDEO_CAPS},format=I420 ! tee name=pt "
            f"pt. ! queue ! identity name=ftap ! "
            f"x264enc name=enc bitrate={video_kbps} speed-preset={preset} tune=zerolatency key-int-max={FPS * 2} "
            f"option-string=\"nal-hrd=cbr:vbv-maxrate={video_kbps}:vbv-bufsize={video_kbps}:scenecut=0\" ! "
            f"video/x-h264,profile=main ! h264parse ! queue ! mux. "
            f"pt. ! {_jpeg_branch('pview', 5, 960, 540, 80)} {flash_branch}"
            # Loudness: measured before the gain (prelevel), levelled by gain only (pgain), switches faded (pfade).
            f"input-selector name=asel sync-streams=false cache-buffers=false ! audioconvert ! audioresample ! "
            f"{AUDIO_CAPS} ! level name=prelevel interval=100000000 ! volume name=pgain ! volume name=pfade ! "
            f"level name=meter interval=100000000 ! {speaker_tap}{align_stage}{vj_tap}audioconvert ! avenc_aac bitrate={audio_kbps * 1000} ! "
            f"aacparse ! {mux_queue} ! mux. "
            f"{speaker_branch}"
            f"flvmux name=mux streamable=true ! valve name=gate drop=false ! {sink} "
            f"{vbranches}{abranches}{layers}{safe}"
        )
        self.pipeline = Gst.parse_launch(desc)
        self.vsel = self.pipeline.get_by_name("vsel")
        self.asel = self.pipeline.get_by_name("asel")
        self.pgain = self.pipeline.get_by_name("pgain")
        self.pfade = self.pipeline.get_by_name("pfade")
        self.gate = self.pipeline.get_by_name("gate")
        comp = self.pipeline.get_by_name("comp")
        # Explicit stacking: base 0, programme 1, graphics 2.. (default order follows pad creation).
        for z in range(2 + len(graphics)):
            comp.get_static_pad(f"sink_{z}").set_property("zorder", z)
        # Picture fades: the programme layer's opacity, animated by GStreamer itself (no per-frame Python).
        gi.require_version("GstController", "1.0")
        from gi.repository import GstController
        self.ppad = comp.get_static_pad("sink_1")
        self._acs = GstController.InterpolationControlSource()
        self._acs.set_property("mode", GstController.InterpolationMode.LINEAR)
        self.ppad.add_control_binding(GstController.DirectControlBinding.new(self.ppad, "alpha", self._acs))
        self._acs.set(0, 1.0)
        self._fading_to = None
        self.fade_ms = self.FADE_MS          # picture crossfade on ordinary changes; 0 = always cut
        self._vcur = None
        self._fade_id = None
        self._fade_lock = threading.Lock()
        self._fade_in = None                 # (target, half) while waiting for the new source's first frame
        for k, g in enumerate(graphics):
            g.pad = comp.get_static_pad(f"sink_{2 + k}")
            g.pad.set_property("xpos", g.x)
            g.pad.set_property("ypos", g.y)
            g.pad.set_property("alpha", 0.0)
            g.shown = False
            g.motion = None
            if g.gid.startswith("card:") or g.gid in ("next", "upnext"):
                # Card motion: opacity and a short slide, run by GStreamer's controller (no per-frame Python).
                ca, cx = GstController.InterpolationControlSource(), GstController.InterpolationControlSource()
                ca.set_property("mode", GstController.InterpolationMode.CUBIC_MONOTONIC)
                cx.set_property("mode", GstController.InterpolationMode.CUBIC_MONOTONIC)
                g.pad.add_control_binding(GstController.DirectControlBinding.new_absolute(g.pad, "alpha", ca))
                g.pad.add_control_binding(GstController.DirectControlBinding.new_absolute(g.pad, "xpos", cx))
                ca.set(0, 0.0)
                cx.set(0, float(g.x))
                g.motion = (ca, cx)
            if g.kind == "card":
                g.appsrc = self.pipeline.get_by_name(f"gfx{k}")
                # Queue a blank frame before the pipeline starts, so the layer negotiates with the
                # rest of the pipeline at start-up rather than racing it.
                from .cards import CANVAS_W, CANVAS_H
                self.set_card(g, bytes(CANVAS_W * (g.h or CANVAS_H) * 4))
        peer = lambda q: self.pipeline.get_by_name(q).get_static_pad("src").get_peer()
        self.vpads = {c: peer(f"vq{i}") for i, c in enumerate(vchannels)}
        self._vchannels = list(vchannels)
        self.apads = {c: peer(f"aq{i}") for i, c in enumerate(achannels)}
        self.pipeline.get_by_name("ftap").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, self._count)
        # Picture lag (E-1): how far behind the clock the programme picture reaching the compositor is. Healthy is a
        # frame or two; a growing value means takes no longer show on air although fps, sound and cards look fine.
        self._lag = [0.0, 0.0, 0]            # max in the current 10 s window, max in the previous one, window index
        comp.get_static_pad("sink_1").add_probe(Gst.PadProbeType.BUFFER, self._measure_lag)
        _latest_jpeg(self.pipeline.get_by_name("pview"), self, "preview")
        bus = self.pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._on_message)

    def set_card(self, g: Graphic, rgba: bytes) -> None:
        # Layers differ in height now (cards 540, the credit and camera caption 420): an image of the wrong size is
        # dropped, never pushed as a malformed frame into the programme's compositor.
        from .cards import CANVAS_W, CANVAS_H
        if len(rgba) != CANVAS_W * (g.h or CANVAS_H) * 4:
            log.error("card %s: %d bytes for a %dx%d layer; not shown", g.gid, len(rgba), CANVAS_W, g.h or CANVAS_H)
            return
        buf = Gst.Buffer.new_wrapped(rgba)
        buf.pts = 0
        g.appsrc.emit("push-buffer", buf)

    @staticmethod
    def _sink(output: str) -> str:
        if output.startswith(("rtmp://", "rtmps://")):
            # The network connection lives in its own pipeline (OutputRelay): a dropped destination
            # restarts only that, never the programme.
            return "appsink name=outtap emit-signals=true sync=false async=false max-buffers=0 drop=false"
        # async=false: this sink sits behind the Stop valve (gate). Restarted while Stopped, the valve can close before
        # the first buffer reaches the sink; a sink waiting for that buffer to preroll holds the whole programme in
        # PAUSED for good (CI 11 and 18-19 Dec; reproduced under CPU load, 19 Dec). Same rule as the gated branches.
        return f"filesink location={output} sync=false async=false"

    def _count(self, pad, info):
        self.frames += 1
        return Gst.PadProbeReturn.OK

    def _measure_lag(self, pad, info):
        buf = info.get_buffer()
        seg = pad.get_sticky_event(Gst.EventType.SEGMENT, 0)
        if seg is None or buf.pts == Gst.CLOCK_TIME_NONE:
            return Gst.PadProbeReturn.OK
        rt = seg.parse_segment().to_running_time(Gst.Format.TIME, buf.pts)
        lag = max(0.0, (self._running_time() - rt) / Gst.SECOND)
        w = int(time.monotonic() // 10)
        if w != self._lag[2]:
            self._lag = [0.0, self._lag[0] if w == self._lag[2] + 1 else 0.0, w]
        self._lag[0] = max(self._lag[0], lag)
        return Gst.PadProbeReturn.OK

    def picture_lag(self) -> float:
        """Largest picture lag (s) in the last 10-20 s."""
        if int(time.monotonic() // 10) > self._lag[2] + 1:
            return 0.0 if self.frames else None
        return round(max(self._lag[0], self._lag[1]), 3)

    def _on_message(self, bus, msg):
        if msg.type == Gst.MessageType.ELEMENT and msg.get_structure().get_name() == "level" \
                and msg.src.get_name() == "prelevel":
            st = msg.get_structure().to_string()
            vals = {}
            for key in ("rms", "peak"):
                m = re.search(key + r"=\([A-Za-z]+\)[<{]([^>}]*)[>}]", st)
                if m:
                    vals[key] = max(float(x) for x in m.group(1).split(","))
            if "rms" in vals and "peak" in vals:
                self._set_gain(self.leveller.measure(max(vals["rms"], -100.0), max(vals["peak"], -100.0), time.monotonic()))
            return
        if msg.type == Gst.MessageType.ELEMENT and msg.get_structure().get_name() == "level":
            s = msg.get_structure().to_string()
            for key, attr in (("rms", "level_db"), ("peak", "peak_db")):
                m = re.search(key + r"=\([A-Za-z]+\)[<{]([^>}]*)[>}]", s)
                if m:
                    setattr(self, attr, [round(float(x), 1) for x in m.group(1).split(",")])
        elif msg.type == Gst.MessageType.ERROR:
            err, dbg = msg.parse_error()
            log.error("programme error: %s (%s)", err.message, dbg)
            self.on_fatal(f"programme error: {err.message}")
        elif msg.type == Gst.MessageType.WARNING:
            w, _ = msg.parse_warning()
            log.warning("programme warning: %s", w.message)

    def _set_gain(self, db: float) -> None:
        self.pgain.set_property("volume", 10 ** (db / 20))

    def _switch_audio(self, bus: str, immediate: bool = False) -> None:
        """Change the sound source with a short fade: 40 ms down, switch, 150 ms up. The new source's gain is set
        in the silent moment. A stop or an emergency switch is immediate."""
        if bus == self._abus or bus == self._fade_to:
            return
        if self.on_audio_transition:
            self.on_audio_transition(bus,"starting")
        def switch():
            self.asel.set_property("active-pad", self.apads[bus])
            self._abus, self._fade_to = bus, None
            src_off = bus == SAFE_AUDIO
            self._set_gain(self.leveller.switch(bus, self.loudness_of(bus), off=src_off))
            if self.on_audio_transition:
                self.on_audio_transition(bus,"switched")
        if immediate or self._abus is None:
            self.pfade.set_property("volume", 1.0)
            return switch()
        self._fade_to = bus
        steps_down, steps_up = 4, 15
        def down(i=[0]):
            if self._fade_to != bus:            # superseded by a newer switch
                return False
            i[0] += 1
            self.pfade.set_property("volume", max(0.0, 1 - i[0] / steps_down))
            if i[0] >= steps_down:
                switch()
                GLib.timeout_add(10, up)
                return False
            return True
        def up(j=[0]):
            if self._abus != bus:
                return False
            j[0] += 1
            self.pfade.set_property("volume", min(1.0, j[0] / steps_up))
            return j[0] < steps_up
        GLib.timeout_add(10, down)

    next_ready = False               # set by the worker when a "Next set" card is drawn
    camcap_for = None                # the camera clip whose credit the "camcap" layer holds now (set by the worker)
    SPEAKER = False                  # speaker feed configured (set from --speaker-port before the programme is built)
    VJMON = False                    # VJ music monitor configured (set from --vj-monitor-url)
    FADE_MS = 0                      # picture fades OFF by default: see docs/release/dec18-audit.md (F-06)
    # Black held after the new source's first frame before fading in: after a switch videorate may keep repeating the
    # old source's last frame (new timestamps) until the new source's frames overtake it, measured up to ~0.3 s.
    FADE_SETTLE_MS = 500
    clean = False                    # "Clean picture": no overlay at all (logo, cards, credits), set by the operator

    def _running_time(self) -> int:
        clock = self.pipeline.get_clock()
        return (clock.get_time() - self.pipeline.get_base_time()) if clock else 0

    def _switch_video(self, state) -> None:
        """Cut, or fade through black over fade_ms (half out, switch, half in). Emergency and protective changes
        always cut: the safe slate, a stopped output, an emergency state, the first picture. A change during a fade
        finishes it at once."""
        target = state.video_bus
        if target == self._vcur:
            return
        if self._fade_id is not None:
            GLib.source_remove(self._fade_id)
            self._fade_id = None
        instant = (not self.fade_ms or self._vcur is None or target == SAFE_VIDEO or state.output is not Output.ON
                   or getattr(state, "emergency", False))
        self._vcur = target
        now = self._running_time()
        half = self.fade_ms * Gst.MSECOND // 2
        out_end = now + half
        # The opacity curve is always defined at every timestamp: the compositor applies it at the timestamp of the
        # frame it is drawing, which can be earlier than "now", and an undefined span keeps a stale value.
        # Every curve change happens under _fade_lock, so a fade-in started from a streaming thread can never be
        # appended to a cut made at the same moment (an emergency slate must not dip to black).
        with self._fade_lock:
            self._fade_in = None                           # a newer change supersedes a pending fade-in
            self._acs.unset_all()
            if instant:
                self._acs.set(0, 1.0)                      # opaque at every time
                self._fading_to = None
            else:
                self._fading_to = target
                self._acs.set(0, 1.0)                      # opaque up to now (old source still being drawn)
                self._acs.set(now, 1.0)
                self._acs.set(out_end, 0.0)                # out..., then held at 0 (the last point holds)
        if instant:
            self.vsel.set_property("active-pad", self.vpads[target])
            return

        def switch():
            # Hold the layer transparent, switch, and start the fade-in at the timestamp of the new source's first
            # frame (seen leaving the selector), not at the switch: frames of the old source still on their way to
            # the compositor, and videorate's repeats of its last frame, are older and so are drawn at alpha 0.
            with self._fade_lock:
                self._fade_in = (target, half, out_end)
            self.vsel.set_property("active-pad", self.vpads[target])
            # One-shot probe on the NEW source's own selector input, added after the switch: every buffer there now
            # is the new source's (a probe on the selector output could still catch the old source's last buffer).
            # No Python runs in a streaming thread otherwise (start-up, cuts, steady state).
            self.vpads[target].add_probe(Gst.PadProbeType.BUFFER, self._vsel_first_frame)
            self._fade_id = GLib.timeout_add(1000, fade_in_anyway)
            return False

        def fade_in_anyway():                              # the new source sent nothing for 1 s: never stay black
            self._start_fade_in(self._running_time(), target)
            self._fade_id = None
            return False
        self._fade_id = GLib.timeout_add(max(1, self.fade_ms // 2), switch)

    def _start_fade_in(self, rt: int, target) -> None:
        with self._fade_lock:
            if self._fade_in is None or self._fade_in[0] != target:
                return                                     # already started, or superseded by a newer switch
            half, out_end = self._fade_in[1], self._fade_in[2]
            self._fade_in = None
            rt = max(rt + self.FADE_SETTLE_MS * Gst.MSECOND, out_end)   # past videorate's repeats; never before fade-out
            self._acs.set(rt, 0.0)                         # added, not replacing: 0 from the fade-out's end to here
            self._acs.set(rt + half, 1.0)                  # ...and in on the new picture
            self._fading_to = None

    def _vsel_first_frame(self, pad, info):
        """One-shot probe on the new source's selector input: its first buffer after a fade's switch starts the
        fade-in at that buffer's running time; then the probe removes itself."""
        pending = self._fade_in
        own = self.vpads.get(pending[0]) if pending is not None else None
        if own is not None and pad.get_name() == own.get_name():   # not an orphan probe of a superseded fade
            buf = info.get_buffer()
            ev = pad.get_sticky_event(Gst.EventType.SEGMENT, 0)
            rt = ev.parse_segment().to_running_time(Gst.Format.TIME, buf.pts) if ev and buf.pts != Gst.CLOCK_TIME_NONE else -1
            self._start_fade_in(rt if rt >= 0 else self._running_time(), pending[0])
        return Gst.PadProbeReturn.REMOVE

    CARD_MOTION_MS = 450             # card entrance: fade + 40 px slide in; exit: fade (0 = cut, as before)

    def _show_layer(self, g: Graphic, show: bool, instant: bool = False) -> None:
        """Show or hide a graphic layer; artist cards and Up next move in and fade out when card motion is on."""
        if g.motion is None:
            g.pad.set_property("alpha", 1.0 if show else 0.0)
            return
        if show == g.shown:
            return
        g.shown = show
        ca, cx = g.motion
        now = self._running_time()
        ms = 0 if instant else self.CARD_MOTION_MS        # protective changes always cut
        ca.unset_all(); cx.unset_all()
        cx.set(now, float(g.x))
        if not ms:
            ca.set(now, 1.0 if show else 0.0)
            return
        d = ms * Gst.MSECOND
        if show:
            off = 40 if g.gid == "upnext" else -40          # in from the nearest edge
            ca.set(now, 0.0); ca.set(now + d, 1.0)
            cx.set(now, float(g.x + off)); cx.set(now + d, float(g.x))
        else:
            ca.set(now, 1.0); ca.set(now + d * 2 // 3, 0.0)

    def apply(self, state) -> None:
        """Mirror confirmed engine state into the pipeline."""
        a = getattr(self, "align", None)
        if a is not None and a.ms:                 # VJA-03: what ends the pairing releases the alignment, held audio and all
            why = ("output stopped" if state.output is not Output.ON else
                   "the sound changed" if state.audio_bus != a.engaged_audio else
                   "the picture left the aligned VJ" if state.video_bus != a.engaged_on else
                   "a source was killed" if (a.engaged_on in state.killed_sources or a.engaged_audio in state.killed_sources) else None)
            if why:
                a.release(why)
        self._switch_video(state)
        self._switch_audio(state.audio_bus, immediate=state.output is not Output.ON)
        self._last_state = state
        instant = (state.output is not Output.ON or getattr(state, "emergency", False) or self.clean or state.video_bus == SAFE_VIDEO)
        up = next((g for g in self.graphics if g.gid == "upnext"), None)
        if up is not None and getattr(up, "shown", False) and not instant and not layer_shown(
                "upnext", up.always_on, state, clean=self.clean, next_ready=self.next_ready, camcap_for=self.camcap_for):
            # Up next fades out: the logo comes back once it has gone, not under it (independent review, 24 Dec).
            self._bug_hold_until = time.monotonic() + (self.CARD_MOTION_MS + 60) / 1000
            GLib.timeout_add(self.CARD_MOTION_MS + 80, lambda: (self.apply(self._last_state), False)[1])
        for g in self.graphics:
            show = layer_shown(g.gid, g.always_on, state, clean=self.clean, next_ready=self.next_ready,
                               camcap_for=self.camcap_for)
            if g.gid == "bug" and show and time.monotonic() < getattr(self, "_bug_hold_until", 0.0):
                show = False
            self._show_layer(g, show, instant=instant)
        # A latched stop drops all data at the output. Gate II replaces this
        # with tearing down the destination connection and blocking reconnect.
        self.gate.set_property("drop", state.output is Output.STOPPED_LATCHED)
        spk = self.pipeline.get_by_name("spkmute") if self.SPEAKER else None
        if spk is not None:
            spk.set_property("mute", state.output is Output.STOPPED_LATCHED)    # Stop silences the room too
        vjm = self.pipeline.get_by_name("vjmute") if self.VJMON else None
        if vjm is not None:
            vjm.set_property("mute", state.output is Output.STOPPED_LATCHED)    # ...and the VJs' monitor

    def start(self):
        from . import calibration
        vjm = self.pipeline.get_by_name("vjmute") if self.VJMON else None
        if calibration.CLICKS is not None and vjm is not None:        # staging calibration only (VJA-03)
            calibration.CLICKS.attach(vjm.get_static_pad("src"))
        for i, c in enumerate(self._vchannels):                      # ...and each live input's picture as it enters
            mk = calibration.marker_for("programme:" + c) if c.startswith("live/") else None   # the programme
            if mk is not None:
                mk.attach(self.pipeline.get_by_name(f"vq{i}").get_static_pad("src"))
        if self.align is not None:
            self.align.attach(self.pipeline.get_by_name("alignin"), self.pipeline.get_by_name("alignout"))
        self.pipeline.set_state(Gst.State.PLAYING)

    def force_keyframe(self) -> None:
        """Next encoded frame is a keyframe, so output that resumes after a gap decodes cleanly at once
        (otherwise players show the last picture before the gap until the next scheduled keyframe)."""
        gi.require_version("GstVideo", "1.0")
        from gi.repository import GstVideo
        ev = GstVideo.video_event_new_upstream_force_key_unit(Gst.CLOCK_TIME_NONE, True, 0)
        self.pipeline.get_by_name("enc").get_static_pad("src").send_event(ev)

    def stop(self):
        self.pipeline.send_event(Gst.Event.new_eos())
        bus = self.pipeline.get_bus()
        bus.timed_pop_filtered(5 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        self.pipeline.set_state(Gst.State.NULL)


class OutputRelay:
    """Carries the programme's FLV stream to an RTMP destination, with bounded reconnection.

    The programme hands every FLV tag to push(); this relay owns the network pipeline
    (appsrc -> queue -> rtmp2sink). If the destination drops, the relay rebuilds its own
    pipeline with backoff (1, 2, 4 ... 30 s) up to max_attempts in a row, then gives up and
    says so until an operator asks it to reconnect. A new connection starts with the stream
    headers (codec settings) and then the next keyframe, so players can decode at once.
    Stop closes the connection and nothing reconnects until resume (spec: a stopped
    destination never reconnects on its own).
    """
    STABLE_S = 60          # connected this long: earlier failures are forgotten
    CONNECT_S = 20         # no data accepted within this long: treat as a failed attempt
    STALL_S = 15           # connected, but nothing more sent for this long: treat as dropped

    def __init__(self, location: str, max_attempts: int = 10, want_keyframe=lambda: None):
        self.want_keyframe = want_keyframe
        self.location = location
        self.max_attempts = max_attempts
        self.caps = None
        self.pipeline = None
        self.src = None
        self.lock = threading.Lock()
        self.state = "idle"          # idle | connecting | connected | retrying | failed | stopped
        self.attempts = 0
        self.reconnects = 0
        self.last_error = ""
        self.connected_at = 0.0
        self.need_key = True
        self._retry_id = None
        self._tick_id = None
        self.sink = None
        self.queue = None
        self.overruns = 0            # times the uplink fell 4 s behind and old data was dropped (a visible glitch)
        self._rate = collections.deque(maxlen=10)    # (time, bytes sent) for the sent bitrate

    # -- called from the programme's streaming thread for every FLV tag
    def set_caps(self, caps) -> None:
        if self.caps is None:
            self.caps = caps

    def push_bytes(self, data: bytes, header: bool) -> None:
        if header:
            return                   # carried in the caps' streamheader
        with self.lock:
            if self.src is None:
                return
            if self.need_key:
                ti = tag_info(data)
                if not (ti and ti["type"] == FLV_VIDEO and ti["key"]):
                    return           # start a fresh connection on a video keyframe
                self.need_key = False
            self.src.emit("push-buffer", Gst.Buffer.new_wrapped(data))

    # -- main loop only
    def start(self) -> bool:
        self._retry_id = None
        if self.state == "stopped":
            return False
        if self.caps is None:            # programme not producing yet
            self._retry_id = GLib.timeout_add(500, self.start)
            return False
        self._teardown()
        p = Gst.parse_launch("appsrc name=src is-live=true format=time block=false ! "
                             "queue name=upq max-size-time=4000000000 max-size-buffers=0 max-size-bytes=0 leaky=downstream ! "
                             "rtmp2sink name=sink sync=false")
        # The location carries the stream key: set as a property, never through the launch parser or logs.
        p.get_by_name("sink").set_property("location", self.location)
        src = p.get_by_name("src")
        src.set_property("caps", self.caps)
        bus = p.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._on_message)
        self.state, self.need_key = "connecting", True
        self._started, self._bytes, self._bytes_at = time.monotonic(), 0, time.monotonic()
        self._rate.clear()                       # a new connection counts its bytes from zero
        q = p.get_by_name("upq")
        q.connect("overrun", lambda *_: setattr(self, "overruns", self.overruns + 1))
        with self.lock:
            self.pipeline, self.src, self.sink, self.queue = p, src, p.get_by_name("sink"), q
        # Connecting happens on the sink's own thread: the main loop (and Stop) never waits on the network.
        if p.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            self._dropped("could not start the output")
        else:
            self.want_keyframe()                 # start the new connection without waiting up to 2 s
            if self._tick_id is None:
                self._tick_id = GLib.timeout_add(1000, self._tick)
        return False

    def _tick(self):
        """Connection health from what the sink has actually sent."""
        if self.pipeline is None or self.state not in ("connecting", "connected"):
            self._tick_id = None
            return False
        try:
            sent = self.sink.get_property("stats").get_value("out-bytes-total") or 0
        except Exception:
            sent = 0
        now = time.monotonic()
        self._rate.append((now, sent))
        if sent > self._bytes:
            self._bytes, self._bytes_at = sent, now
        if self.state == "connecting":
            if sent > 64 * 1024:
                self.state, self.connected_at = "connected", now
                log.info("output connected%s", f" (after {self.reconnects} reconnects)" if self.reconnects else "")
            elif now - self._started > self.CONNECT_S:
                self._dropped("no answer from the destination")
        elif now - self._bytes_at > self.STALL_S:
            self._dropped("the destination stopped receiving")
        if self.state == "connected" and now - self.connected_at > self.STABLE_S:
            self.attempts = 0
        return self.state in ("connecting", "connected")

    def _on_message(self, bus, msg):
        if msg.type == Gst.MessageType.ERROR:
            err, _ = msg.parse_error()
            self._dropped(err.message)
        elif msg.type == Gst.MessageType.EOS:
            self._dropped("destination closed the stream")

    def _dropped(self, reason: str):
        if self.state in ("stopped", "failed", "retrying"):
            return
        self._teardown()
        self.last_error = reason
        if self.state == "connected" and time.monotonic() - self.connected_at > self.STABLE_S:
            self.attempts = 0
        self.attempts += 1
        if self.attempts > self.max_attempts:
            self.state = "failed"
            log.critical("output lost and %d reconnects failed (%s): waiting for an operator", self.max_attempts, reason)
            return
        delay = min(30, 2 ** (self.attempts - 1))
        self.state = "retrying"
        log.warning("output dropped (%s); reconnecting in %d s (attempt %d of %d)", reason, delay, self.attempts,
                    self.max_attempts)
        self.reconnects += 1
        self._retry_id = GLib.timeout_add_seconds(delay, self._retry)

    def _retry(self):
        self._retry_id = None
        if self.state == "retrying":
            self.start()
        return False

    def _teardown(self):
        with self.lock:
            p, self.pipeline, self.src, self.sink = self.pipeline, None, None, None
        if p is not None:
            p.get_bus().remove_signal_watch()
            p.set_state(Gst.State.NULL)

    def _cancel_retry(self):
        if self._retry_id is not None:
            GLib.source_remove(self._retry_id)
            self._retry_id = None

    def stop(self):
        """Close the connection; nothing reconnects until resume()."""
        self._cancel_retry()
        self.state = "stopped"
        self._teardown()

    def resume(self):
        self._cancel_retry()
        self.state, self.attempts = "idle", 0
        self.start()

    def reconnect(self):
        """Operator: try again now, with a fresh set of attempts (not while stopped)."""
        if self.state == "stopped":
            return False
        self._cancel_retry()
        self.state, self.attempts = "idle", 0
        self.start()
        return True

    def status(self) -> dict:
        up = self.state == "connected"
        kbps = None
        if up and len(self._rate) >= 2 and self._rate[-1][0] > self._rate[0][0]:
            (t0, b0), (t1, b1) = self._rate[0], self._rate[-1]
            kbps = round((b1 - b0) * 8 / 1000 / (t1 - t0))
        backlog = None
        try:
            backlog = round(self.queue.get_property("current-level-time") / 1e9, 2) if self.queue is not None and up else None
        except Exception:
            pass
        return {"state": self.state, "attempts": self.attempts, "max_attempts": self.max_attempts,
                "reconnects": self.reconnects, "last_error": self.last_error,
                "connected_for_s": round(time.monotonic() - self.connected_at, 1) if up else None,
                "sent_kbps": kbps, "backlog_s": backlog, "overruns": self.overruns}


def label_of(src, state) -> str:
    if src is None:
        return "the programme"
    name = state.artist(src.sid)
    return f"{name} ({src.label})" if name else src.label


class FileOutput:
    """Writes the programme's FLV stream to a file (recording, tests)."""

    def __init__(self, path: str):
        self.pipeline = Gst.parse_launch(f"appsrc name=src format=time block=false ! filesink name=fs sync=false")
        self.pipeline.get_by_name("fs").set_property("location", path)
        self.src = self.pipeline.get_by_name("src")
        self.src.set_property("caps", Gst.Caps.from_string("video/x-flv"))
        self.pipeline.set_state(Gst.State.PLAYING)
        self.lock = threading.Lock()

    def set_caps(self, caps) -> None:
        pass

    def push_bytes(self, data: bytes, header: bool) -> None:
        with self.lock:
            if self.src is not None:
                self.src.emit("push-buffer", Gst.Buffer.new_wrapped(data))

    def close(self) -> None:
        with self.lock:
            src, self.src = self.src, None
        if src is not None:
            src.emit("end-of-stream")
            self.pipeline.get_bus().timed_pop_filtered(5 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        self.pipeline.set_state(Gst.State.NULL)

    def status(self) -> None:
        return None


class Fanout:
    """The same programme stream to every destination (Twitch, Mixcloud, ...). Each relay connects, drops and
    reconnects on its own, so one destination failing never touches another."""

    def __init__(self, outs):
        self.outs = list(outs)

    def set_caps(self, caps) -> None:
        for o in self.outs:
            o.set_caps(caps)

    def push_bytes(self, data: bytes, header: bool) -> None:
        for o in self.outs:
            o.push_bytes(data, header)


def _sample_bytes(sample) -> tuple[bytes, bool]:
    buf = sample.get_buffer()
    ok, info = buf.map(Gst.MapFlags.READ)
    try:
        return (bytes(info.data) if ok else b""), buf.has_flags(Gst.BufferFlags.HEADER)
    finally:
        if ok:
            buf.unmap(info)


LEVELS = {"info": 0, "warning": 1, "critical": 2}


class Worker:
    # Absence of media data, not silence: quiet music still produces buffers.
    # Level-based silence detection (with a longer, configurable threshold) is Gate II.
    STALE_VIDEO_S = 2.0
    CONFIG: dict = {}
    SPEAKER = None                   # SpeakerFeed, when configured
    VJMON = None                     # VjMonitorFeed, when configured
    FROZEN_S = 20.0          # a live picture unchanged this long while on air is treated as frozen
    DEAD_AIR_S = 30.0        # programme sound below DEAD_AIR_DB this long raises an alert (no automatic action)
    DEAD_AIR_DB = -55.0
    STALE_AUDIO_S = 2.0

    def __init__(self, sources: list[Source], output: str, graphics: list[Graphic],
                 operator_token: str, preset: str = "veryfast", audio_fallback: str = SAFE_AUDIO,
                 assets: Path | None = None, destination: str = "", card_sub: str = DEFAULT_CARD_SUB,
                 auto_card_s: int = 20, auto_card_every_s: int = 0, upnext_window_s: int = 0, upnext_every_s: int = 240,
                 state_dir: Path | None = None, visuals: Path | None = None,
                 destination_id: str = "unknown", reconnect_attempts: int = 10,
                 portal_url: str | None = None, link_token: str | None = None, delay_s: float = 0.0,
                 archive_dir: Path | None = None, video_kbps: int = 4500, audio_kbps: int = 256,
                 extra_outputs: list[tuple[str, str, str]] = (), peak_red_last: int = 0, vj_clips=None, vj_gl=None,
                 vj_broadcast: bool = False):
        self.flash_policy = flash_policy()      # D-016: warn (default) or block; one reader, passed everywhere (set first)
        self.vj = None
        smart_vj = any(s.sid == SMART_VJ for s in sources)
        if vj_clips is not None and (not smart_vj or (archive_dir and not vj_broadcast)):
            raise ValueError("clip composition requires private Smart VJ recording without separate archive")
        # --smart-vj-broadcast (Director, 16 Dec): the booth may feed the programme to the real outputs; the output
        # flash gate and every other booth check stay on. Without it the booth stays private-recording only.
        if smart_vj and not vj_broadcast and ("://" in output or extra_outputs or destination_id != "recording" or portal_url):
            raise ValueError("Smart VJ staging supports local recording only, without portal or network outputs")
        self.player = VisualPlayer()
        sources = [*sources, self.player]
        self.sources = {s.sid: s for s in sources}
        self.by_channel = {}
        for s in sources:
            if s.has_video:
                self.by_channel[s.video_channel] = s
            if s.has_audio:
                self.by_channel[s.audio_channel] = s
        # One redrawable artist card per input that can carry an artist (live and recorded).
        self.card_sources = [s.sid for s in sources if s.kind in ("live", "file")]
        self.cards_ok = _cards_available(assets)
        if self.cards_ok:
            from .cards import CANVAS_X, CANVAS_Y, TOP_LAYER_H
            graphics = graphics + [Graphic(f"card:{sid}", None, CANVAS_X, CANVAS_Y, kind="card", source=sid)
                                   for sid in self.card_sources]
            # Partner credit (sponsor layer): top right, shown only while an authorised placement is on.
            graphics = graphics + [Graphic("sponsor", None, 1920 - 80 - 1400, 48, label="Partner credit", kind="card", h=TOP_LAYER_H)]
            # Camera credit: top left, over a camera feed picture only, with the operator's credit and when it was
            # filmed (geographic spec V0.2, D4). A camera clip whose grant needs the credit cannot play without it.
            graphics = graphics + [Graphic("camcap", None, 0, 0, label="Camera credit", kind="card", h=TOP_LAYER_H)]
            # "Next set": who is up next, over the intermission and starting-soon screens only (drawn by the engine).
            graphics = graphics + [Graphic("next", None, CANVAS_X, CANVAS_Y, label="Next set", kind="card")]
            # "Up next" bug over the programme, bottom-right (the artist card is bottom-left), now and then near the
            # end of a set: off unless an event sets it (upnext_window_s).
            from .cards import CANVAS_W
            graphics = graphics + [Graphic("upnext", None, 1920 - CANVAS_W, CANVAS_Y, label="Up next", kind="card")]
        self.graphics = {g.gid: g for g in graphics}
        self.card_sub = self.default_card_sub = card_sub
        self.card_label = "Now playing"
        # On-air look (docs/design/directions): classic | dark | light | grid. Remembered across restarts.
        self.card_style = "dark"
        try:
            st_ = (state_dir / "card-style").read_text().strip() if state_dir else ""
            from .cards import STYLES
            if st_ in STYLES:
                self.card_style = st_
        except (OSError, ImportError):
            pass
        self.signal = None
        if SIGNAL in self.sources:
            from .signal import Driver, PALETTES
            def level():
                lv = self.programme.level_db
                return max(lv) if lv else None
            sig_src = self.sources[SIGNAL]
            self.signal = Driver(sig_src, level, active=lambda: (self.engine.state.video_bus == SIGNAL or sig_src.on_preview
                                                                 or getattr(self.programme, "_fading_to", None) == SIGNAL))
            try:
                saved = json.loads((state_dir / "signal.json").read_text()) if state_dir else {}
                if saved.get("custom"):
                    self.signal.field.custom = [tuple(c) for c in saved["custom"]][:4]
                if saved.get("palette") in PALETTES or (saved.get("palette") == "custom" and self.signal.field.custom):
                    self.signal.field.palette = saved["palette"]
                self.signal.field.intensity = max(0.0, min(1.0, float(saved.get("intensity", 0.5))))
                self.signal.field.speed = max(0.0, min(2.0, float(saved.get("speed", 1.0))))
            except (OSError, ValueError, TypeError):
                pass
        self.next_override: dict | None = None      # operator's own "next" (name, optional time), else the running order
        self._next_drawn = None
        self.auto_card_s = self.default_auto_card_s = auto_card_s
        # Repeat the on-air artist's card every N s while they stay on air (0 = off, the default): an MTV-style
        # locator, so a short clip of the stream still carries the artist's name. A hand-hidden card stays hidden
        # for that artist until their next take or slot.
        self.auto_card_every_s = self.default_auto_card_every_s = max(0, int(auto_card_every_s))
        self._card_last: dict[str, float] = {}
        # "Up next" bug: shown every upnext_every_s while the next set starts within upnext_window_s (0 = off).
        self.upnext_window_s = self.default_upnext_window_s = max(0, int(upnext_window_s))
        self.upnext_every_s = self.default_upnext_every_s = max(30, int(upnext_every_s))
        self._upnext_last = 0.0
        self._upnext_busy = False
        self._card_muted: str | None = None
        self.package: dict | None = None
        self.graphics_log = collections.deque(maxlen=20)      # recent graphics changes, for Master Control
        self.sponsor_auth: dict | None = None                 # partner credit authorised by the portal now
        self.sponsor_suppressed = False                       # operator pause, latched until resumed
        self._review_cache: tuple = (None, [])
        self._review_acks: dict[str, bool] = {}
        self._previews_wanted: set[str] = set()
        self._sponsor_on: tuple | None = None
        self.state_dir = state_dir
        self._auto_card: tuple[str, float] | None = None   # (graphic id, when shown) for the auto-hide timer
        self.visual_credit: str | None = None               # VJ named on the card while their picture is on air
        self._camcap_cache: dict = {}                         # camera credit images, by (clip, lines, look)
        self._camcap_key = None
        self._camcap_busy = False
        # The credit follows the picture really on air: the player tells us when its clip takes over the picture.
        self.player.on_feeding = lambda asset: self._camcap_guarded()
        self._credit_key: tuple | None = None
        self.vchannels = {s.video_channel for s in sources if s.has_video}
        self.achannels = {s.audio_channel for s in sources if s.has_audio}
        self.audit: list[dict] = []
        self.engine = Engine(purge_buffer=self._purge, audit=self._audit)
        self.programme = Programme([s.video_channel for s in sources if s.has_video],
                                   [s.audio_channel for s in sources if s.has_audio], output, graphics, preset,
                                   safe_stream=delay_s > 0, video_kbps=video_kbps, audio_kbps=audio_kbps, smart_vj=smart_vj)
        if smart_vj:
            from .vj_bridge import Bridge
            self._vj_grids = {}
            # Guests' live pictures as booth layers (Smart VJ review PB-3): each live picture input, mixable only with the
            # guest's own permission (portal db/031), connected, fresh and not killed; checked on every frame (vj_live).
            from .vj_live import LiveLayers, live_problem_for
            live_pictures = {s.sid: s.label for s in sources if s.kind == "live" and s.has_video}
            vj_live = LiveLayers(live_pictures,
                                 lambda sid: live_problem_for(self.engine.state, self.sources.get(sid), getattr(self, "gate", None),
                                                              stale_s=self.STALE_VIDEO_S),
                                 lambda sid: self.gate.name_for(sid) if getattr(self, "gate", None) else None,
                                 lambda sid: self.gate.connected.get(sid) if getattr(self, "gate", None) else None) if live_pictures else None
            for sid in (live_pictures if vj_live else ()):      # frames from the inputs' own pipelines (no second reader)
                self.sources[sid].vprobes.append(vj_live.probe_for(sid))
            self.vj = Bridge(self.sources[SMART_VJ], self.programme,clips=vj_clips, grid_for=self._vj_grid, gl=vj_gl,
                             scenes_path=(state_dir / "vj-scenes.json") if state_dir else None, live=vj_live)
            self.vj.on_live_change = lambda now_, before: GLib.idle_add(self._vj_live_changed, now_, before)
            self.programme.on_audio_transition = self.vj.reset_audio
            threading.Thread(target=self._load_vj_grids, name="vj-grids", daemon=True).start()
            from .vj_flash import FlashGate
            self._out_flash = FlashGate(fps=FPS, policy=self.flash_policy)
            self._out_flash_warned = None       # warn policy: the last warning seen (frame time)
            self._out_flash_sent = 0.0          # when a warning was last handed to the main loop (at most once a second)
            self._out_flash_last = 0.0          # when the programme last flashed over the limit
            self._out_flash_quiet_id = None     # the one timer that clears the warning after 15 s calm
            self._out_flash_trips: list[dict] = []
            self._out_flash_armed = True
            self.vj.on_reset = lambda: self._alert("output_flash", False)
            self.programme.pipeline.get_by_name("flashmon").connect("new-sample", self._on_output_frame)
        # File inputs (recorded sets, station clips) are measured once (EBU R128) so taking one sets its level at once.
        from .loudness import measure_in_background
        self._loudness: dict[str, tuple[float, float]] = {}
        for s_ in sources:
            path = getattr(s_, "path", None) or getattr(s_, "file_path", None)
            if s_.kind in ("file", "station") and path and s_.has_audio:
                measure_in_background(str(path), lambda r, ch=s_.audio_channel: r and self._loudness.__setitem__(ch, r))
        self.programme.loudness_of = lambda ch: self._loudness.get(ch)
        self.operator_token = operator_token
        self.audio_fallback = audio_fallback
        self.assets = assets
        self.destination = destination
        self.lock = threading.Lock()
        self._fps = collections.deque(maxlen=12)
        self._cpu = collections.deque(maxlen=12)
        self.fatal: str | None = None
        self.programme.on_fatal = self._fatal
        # Output stage: Twitch connection (with bounded reconnection) or a recording file, fed from the
        # programme's tap, through the safety delay when one is set.
        self.relay = None
        self.public_output = (output.startswith(("rtmp://", "rtmps://")) and "bandwidthtest=true" not in output.lower()
                              and "bandwidth test" not in str(destination).lower())
        # Every network destination has its own relay, id and label; the first is the main one (self.relay).
        self.relays: dict[str, OutputRelay] = {}
        self.output_info: dict[str, dict] = {}
        if output.startswith(("rtmp://", "rtmps://")):
            self.relay = OutputRelay(output, reconnect_attempts, want_keyframe=self.programme.force_keyframe)
            self.out = self.relay
            mid = _destination_of(output)
            self.relays[mid] = self.relay
            self.output_info[mid] = {"label": (destination or mid).split(" \u00b7 ")[0], "public": self.public_output}
        else:
            self.out = FileOutput(output)
        for oid, url, label in extra_outputs:
            while oid in self.relays:
                oid += "-2"
            self.relays[oid] = OutputRelay(url, reconnect_attempts, want_keyframe=self.programme.force_keyframe)
            self.output_info[oid] = {"label": label, "public": True}
            self.output_info[oid]["public"] = True   # an added destination (Mixcloud, YouTube) has no private test mode
        if extra_outputs:
            self.out = Fanout([self.out, *[r for k, r in self.relays.items() if r is not self.relay]])
            # Visuals and partner credit must be cleared for every destination the programme goes to (fail closed).
            destination_id = "+".join(dict.fromkeys([destination_id, *[k.split("-")[0] for k in self.relays if self.relays[k] is not self.relay]]))
        # Each destination's own on/off is remembered across restarts. The main one starts on; an added one (Mixcloud,
        # YouTube: no private test mode) starts OFF until an operator switches it on, so nothing goes public by itself.
        saved = {}
        try:
            saved = json.loads((state_dir / "outputs.json").read_text()) if state_dir else {}
        except (OSError, ValueError):
            pass
        self.outputs_off: set[str] = {oid for oid, r in self.relays.items()
                                      if saved.get(oid, "on" if r is self.relay else "off") == "off"}
        # The archive records exactly what is sent (after the delay and any dumps), beside the destination.
        self.archive = Archive(archive_dir, delay_s) if archive_dir else None

        def emit(data: bytes, header: bool):
            self.out.push_bytes(data, header)
            if self.archive is not None:
                self.archive.push_bytes(data, header)
        self.delay = DelayLine(delay_s, emit, self.programme.force_keyframe) if delay_s > 0 else None
        self._preview_ring: collections.deque = collections.deque(maxlen=int(delay_s * 5) + 25)
        tap = self.programme.pipeline.get_by_name("outtap")

        def on_main(sink):
            sample = sink.emit("pull-sample")
            self.out.set_caps(sample.get_caps())
            if self.archive is not None:
                self.archive.set_caps(sample.get_caps())
            if self.delay is not None:
                self.delay.push_main(sample)
            else:
                emit(*_sample_bytes(sample))
            return Gst.FlowReturn.OK
        tap.connect("new-sample", on_main)
        safetap = self.programme.pipeline.get_by_name("safetap")
        if safetap is not None:
            safetap.connect("new-sample", lambda sink: (self.delay.push_safe(sink.emit("pull-sample")), Gst.FlowReturn.OK)[1])
        # Visual programming: library, selector and a log of why each clip was chosen.
        self.destination_id = destination_id
        self.flash_policy = flash_policy()      # D-016: warn (default) or block; one reader, passed everywhere
        self.library = Library(visuals, self.flash_policy)
        self._verified_at = time.monotonic()
        self.selector = Selector(self.library, destination_id)
        self.visual_log: collections.deque = collections.deque(maxlen=40)
        # On-air time per clip since the engine started (programme picture = the visual player, output on), for the
        # operator's library view. The archive's segment log stays the record.
        self._airtime: collections.Counter = collections.Counter()
        self._last_on_air: dict[str, float] = {}
        self._air_tick = time.monotonic()
        self._air_since = time.time()
        self._still_lock = threading.Lock()
        # Loops uploaded from Master Control: quarantined beside the library, admitted one at a time by a separate
        # low-priority process (acquire.run_upload_job), then reviewed like any acquired clip.
        self._intake_q: "queue.Queue[Path]" = __import__("queue").Queue()
        self._intake_dir = (self.library.path.parent / "intake") if self.library.path else None
        self._intake_recover()
        threading.Thread(target=self._intake_loop, daemon=True, name="intake").start()
        self.player.on_failure = self._visual_failed
        self._failed_assets: dict[str, str] = {}
        self._visual_retry_at = 0.0
        # Per-artist ingest access (spec 04): with a portal link, each live input only accepts
        # stream IDs the portal currently allows; without one, the shared passphrase alone applies.
        self.gate = IngestGate(state_dir) if portal_url and link_token else None
        if self.gate is not None:
            # One guest per input: a different code is refused while the connected caller is still sending (review,
            # 25 Dec: a second allowed handshake took over the input's identity, and with it credit and permission).
            def busy(sid, src_of=self.sources.get):
                src = src_of(sid)
                now = time.monotonic()
                return src is not None and any(t and now - t < BUSY_S for t in (src.last_video, src.last_audio))
            self.gate.busy = busy
        self.link = PortalLink(portal_url, link_token, self.telemetry, self._apply_link) if self.gate else None
        if self.gate:
            for src in self.sources.values():
                if src.kind == "live":
                    src.element_props.setdefault("srt", {})["authentication"] = "true"
                    src.after_start = self._srt_access(src.sid)
        self._gate_check_at = 0.0
        self.alerts: dict[str, dict] = {}        # active alerts: key -> {kind, level, message, since}
        self._emergency_acks: dict[str, dict] = {}
        self.timeline = Timeline(state_dir)
        # Each explicit return to Auto starts a distinct scheduling activation.
        self._timeline_generation = 0
        self._sound_at = time.monotonic()
        self._video_on_since: tuple[str, float] = ("", 0.0)
        self._last_frames, self._last_progress = 0, time.monotonic()
        # A latched stop survives an engine restart: the spec forbids automatic reconnection after STOP.
        if self.state_dir and (self.state_dir / "output-stopped").exists():
            self.engine.state = replace(self.engine.state, output=Output.STOPPED_LATCHED, mode=Mode.MANUAL)
            log.warning("output was stopped before this restart: staying stopped until an authorized RESUME")
        # So does a kill: a source an operator killed stays killed (and the engine stays in Manual) until an
        # authorized re-allow, or a crash would quietly let an unsafe input back on air.
        try:
            killed = set(json.loads((self.state_dir / "killed.json").read_text())) if self.state_dir else set()
        except (OSError, ValueError):
            killed = set()
        if killed:
            self.engine.state = replace(self.engine.state, killed_sources=frozenset(killed), mode=Mode.MANUAL)
            log.warning("sources killed before this restart stay killed: %s", ", ".join(sorted(killed)))
        # Red look (cards.RED_LOOK): the station screens follow the on-air look, and the look can turn red by itself
        # for the last sets of the night (peak_red_last sets; 0 = off). The operator's setting survives restarts.
        self._station_seen: dict[str, float] = {}
        self.station_look_pending: list[str] = []
        self.peak_red_last = max(0, min(self.PEAK_MAX, int(peak_red_last)))
        self._peak_applied: str | None = None
        try:
            saved = json.loads((state_dir / "peak-look.json").read_text()) if state_dir else {}
            self.peak_red_last = max(0, min(self.PEAK_MAX, int(saved.get("last_sets", self.peak_red_last))))
            self._peak_applied = saved.get("applied")
        except (OSError, ValueError, TypeError):
            pass
        self._station_look_tick(time.monotonic())        # before the sources start: they open in the remembered look

    STALL_S = 5.0
    PEAK_MAX = 8             # "red for the last N sets": at most this many
    PEAK_AFTER_S = 3 * 3600  # ...and only on the show's night: up to this long after the last set ends
    STATION_HOLD_S = 2.0     # a station screen changes look only after this long off the programme (fades included)

    # -- per-artist ingest access
    def _srt_access(self, sid: str):
        def hook(pipeline):
            el = pipeline.get_by_name("srt")
            el.connect("caller-connecting", lambda _el, _addr, stream_id: self.gate.on_connecting(sid, stream_id))
            el.connect("caller-removed", lambda *_a: self.gate.connected.pop(sid, None))
        return hook

    def _apply_link(self, grants, reply):
        def apply():
            self._run_emergency(reply.get("commands") or [])
            if "schedule" in reply:
                self.timeline.update(reply["schedule"])
            self.gate.update(grants)
            if self.VJMON is not None and "vjmon" in reply:          # who may still be listening (portal's list)
                threading.Thread(target=self.VJMON.enforce, args=(reply.get("vjmon") or [],), daemon=True).start()
            self.library.set_external_profiles(reply.get("profiles") or {})
            self._drop_revoked()
            self._name_connected()
            if "package" in reply:
                self._apply_package(reply.get("package"))
            self._apply_visual_decisions(reply.get("visual_decisions") or [], reply.get("need_previews") or [])
            if "sponsor" in reply:
                self._authorise_sponsor(reply.get("sponsor"))
            return False
        GLib.idle_add(apply)

    # -- acquired-visuals review through the portal (staff approve from any browser; Remote Visual Sources 06)
    def _review_report(self) -> dict:
        """Acquired clips for the portal's review page, and previews it asked for (never the clips themselves)."""
        lib = self.library.path
        if not lib or not lib.exists():
            return {}
        try:
            mtime = lib.stat().st_mtime
            if mtime != self._review_cache[0]:
                from .acquire import Manifest
                rows = []
                for aid, a in Manifest(lib).acquired().items():
                    if a.get("camera"):
                        continue    # camera captures are reviewed in Master Control, with all six frames (not one still)
                    pv = a.get("provenance") or {}
                    rows.append({"id": aid, "title": a.get("title"), "creator": a.get("creator"), "credit": a.get("credit"),
                                 "duration_s": a.get("duration_s"), "descriptors": a.get("descriptors", [])[:12],
                                 "photosensitive_safe": a.get("photosensitive_safe") is True,
                                 "photosensitive_check": a.get("photosensitive_check"),
                                 "approvable": approvable(a, self.flash_policy),
                                 "evidence": ((a.get("rights") or {}).get("evidence") or "")[:600],
                                 "sha256": (a.get("sha256") or "")[:16], "source": pv.get("source"), "item": pv.get("item"),
                                 "approved": a.get("approved") is True, "rejected": a.get("rejected") is True,
                                 "approval": pv.get("approval"), "cached": a.get("cached", True)})
                self._review_cache = (mtime, rows[:200])
        except (OSError, ValueError):
            return {}
        out = {"visual_review": self._review_cache[1], "visual_review_acks": list(self._review_acks)[-50:]}
        # Discovered candidates (metadata only, never media, never playable) for the portal's Discovered list.
        try:
            disc = json.loads((lib.parent / "discovery.json").read_text()).get("candidates", {})
            out["visual_discovery"] = [{"key": k, "source": d.get("source"), "title": (d.get("title") or "")[:200],
                                        "published": d.get("published"), "preview": d.get("preview")}
                                       for k, d in list(disc.items())[:300]
                                       if re.fullmatch(r"[a-z]+:[A-Za-z0-9_-]{4,40}", k)
                                       and str(d.get("preview", "")).startswith("https://www.youtube.com/watch?v=")]
        except (OSError, ValueError, AttributeError):
            pass
        want = [x for x in self._previews_wanted if re.fullmatch(r"[a-z0-9-]{1,90}", x)][:3]   # a few per report
        if want:
            import base64
            prev = {}
            for aid in want:
                f = lib.parent / "previews" / f"{aid}.jpg"
                if f.exists() and f.stat().st_size < 200_000:
                    prev[aid] = base64.b64encode(f.read_bytes()).decode()
                self._previews_wanted.discard(aid)
            out["visual_previews"] = prev
        return out

    def _apply_visual_decisions(self, decisions, need_previews):
        self._previews_wanted |= {str(x)[:90] for x in need_previews[:20]}
        if not decisions or not self.library.path:
            return
        from .acquire import review
        for d in decisions[:20]:
            did = str(d.get("id", ""))[:64]
            if not did or did in self._review_acks:
                continue
            aid = str(d.get("asset", ""))[:90]
            a = self.library.assets.get(aid)
            if a is not None and a.camera is not None and d.get("decision") == "approve":
                self._review_acks[did] = False      # never approved from a single preview still (no portal contact sheet)
                log.warning("visual review from portal refused: %s is a camera capture (approve it in Master Control)", aid)
                continue
            ok = review(self.library.path, aid, str(d.get("decision", "")),
                        f"{str(d.get('actor', 'staff'))[:60]} (portal)", via="portal")
            self._review_acks[did] = ok
            log.info("visual review from portal: %s %s by %s -> %s", d.get("decision"), d.get("asset"), d.get("actor"),
                     "OK" if ok else "refused")

    # -- partner credit (Partner Marks addendum 03, 05): fail closed; operator suppress is latched
    def _authorise_sponsor(self, sp):
        ok = None
        if isinstance(sp, dict) and sp.get("id") and all(d in (sp.get("destinations") or []) for d in self.destination_id.split("+")):
            d, n = " ".join(str(sp.get("disclosure", "")).split()), " ".join(str(sp.get("name", "")).split())
            if 0 < len(d) <= 80 and 0 < len(n) <= 60 and not re.search(r"[<>]", d + n):
                u = " ".join(str(sp.get("display_url") or "").split())
                ok = {"id": str(sp["id"])[:64], "disclosure": d, "name": n, "until": float(sp.get("until") or 0),
                      "display_url": u if re.fullmatch(r"[a-z0-9.-]{3,40}(/[a-z0-9._-]{0,30})?", u.lower()) else ""}
        if (ok or {}).get("id") != (self.sponsor_auth or {}).get("id"):
            self.graphics_log.appendleft({"at": time.time(), "what": f"partner credit authorised: {ok['name']}" if ok
                                          else "partner credit not authorised", "by": "portal"})
        self.sponsor_auth = ok
        if (ok or {}).get("id") != getattr(self, "_credit_drawn", None):
            self._draw_credit()

    def _draw_credit(self):
        """The partner credit in the current look: the refined, boxless credit with a refined card style, else the
        original panel."""
        ok = self.sponsor_auth
        self._credit_drawn = (ok or {}).get("id")
        if ok and "sponsor" in self.graphics and self.cards_ok:
            from .cards import RED_LOOK, REFINED, render_credit, render_credit_refined
            img = (render_credit_refined(ok["disclosure"], ok["name"], ok.get("display_url", ""), self.card_style)
                   if self.card_style in REFINED or self.card_style in RED_LOOK else render_credit(ok["disclosure"], ok["name"]))
            self.programme.set_card(self.graphics["sponsor"], img.tobytes())

    def _sponsor_tick(self):
        """Keep the sponsor layer to what is authorised now. Unauthorised, expired or a destination it is not
        cleared for: off at once. Authorised: on in Auto unless an operator suppressed it (latched)."""
        s = self.engine.state
        auth = self.sponsor_auth
        if auth and auth["until"] and time.time() > auth["until"]:
            self.sponsor_auth = auth = None
        cur = s.sponsor_campaign
        blocked = not auth or self.sponsor_suppressed or s.emergency or s.output is not Output.ON
        if cur and (blocked or cur != auth["id"]):
            self.submit(self._sup(Op.SPONSOR_LAYER, None, "partner credit not authorised now", value=""))
        elif not cur and not blocked and s.mode is Mode.AUTO:
            self.submit(self._sup(Op.SPONSOR_LAYER, None, "authorised partner credit", value=auth["id"]))
        if s.sponsor_campaign and not self._sponsor_on:
            self._sponsor_on = (s.sponsor_campaign, time.time())
        elif self._sponsor_on and s.sponsor_campaign != self._sponsor_on[0]:
            self._sponsor_on = None

    # -- event graphics package (Event Studio): approved text and timing, applied without a restart
    PACKAGE_LIMITS = {"card_label": 24, "card_sub": 140, "intermission": 100}

    def _apply_package(self, pkg, source="portal"):
        """Validate and apply; anything invalid falls back to the station default (fail closed)."""
        clean = None
        if isinstance(pkg, dict) and pkg.get("id"):
            try:
                clean = {k: " ".join(str(pkg[k]).split()) for k in self.PACKAGE_LIMITS}
                if any(not v or len(v) > self.PACKAGE_LIMITS[k] or re.search(r"[<>]", v) for k, v in clean.items()):
                    raise ValueError("invalid text")
                clean.update(id=str(pkg["id"])[:120], event=str(pkg.get("event", ""))[:64],
                             auto_card_s=max(0, min(60, int(pkg.get("auto_card_s", self.default_auto_card_s)))),
                             auto_card_every_s=max(0, min(1800, int(pkg.get("auto_card_every_s",
                                                                         self.default_auto_card_every_s)))),
                             upnext_window_s=max(0, min(3600, int(pkg.get("upnext_window_s", self.default_upnext_window_s)))),
                             upnext_every_s=max(30, min(1800, int(pkg.get("upnext_every_s", self.default_upnext_every_s)))))
            except (KeyError, TypeError, ValueError) as e:
                log.warning("graphics package refused (%s); keeping the station default", e)
                clean = None
        if (clean or {}).get("id") == (self.package or {}).get("id"):
            return
        self.package = clean
        self.card_sub = clean["card_sub"] if clean else self.default_card_sub
        self.card_label = clean["card_label"] if clean else "Now playing"
        self.auto_card_s = clean["auto_card_s"] if clean else self.default_auto_card_s
        self.auto_card_every_s = clean["auto_card_every_s"] if clean else self.default_auto_card_every_s
        self.upnext_window_s = clean["upnext_window_s"] if clean else self.default_upnext_window_s
        self.upnext_every_s = clean["upnext_every_s"] if clean else self.default_upnext_every_s
        log.info("graphics package %s (%s)", clean["id"] if clean else "station default", source)
        self.graphics_log.appendleft({"at": time.time(), "what": f"package {clean['id']}" if clean else "station default",
                                      "by": source})
        if self.state_dir and source == "portal":
            try:
                (self.state_dir / "package.json").write_text(json.dumps({"saved": time.time(), "package": clean}))
            except OSError:
                pass
        for sid in self.card_sources:
            if self.engine.state.artist(sid):
                self._draw_card(sid)

    EMERGENCY_OPS = {"stop_all_output", "safe", "dump"}

    def _run_emergency(self, commands):
        """Emergency commands from the portal's independent emergency page: Stop, Safe (slate and
        silence), Dump. Each runs once (its id is the idempotency key) and is confirmed back."""
        for c in commands:
            cid, op = str(c.get("id", "")), c.get("op")
            if not cid or cid in self._emergency_acks or op not in self.EMERGENCY_OPS:
                continue
            actor = f"portal:{str(c.get('actor', ''))[:48]}"
            if op == "dump":
                ok = self.delay is not None
                if ok:
                    self.delay.dump()
                res = {"accepted": ok, "reason": "" if ok else "no safety delay is set"}
            else:
                ops = [Op.STOP_ALL_OUTPUT] if op == "stop_all_output" else [Op.CUT_VIDEO, Op.MUTE_AUDIO]
                acks = [self.submit(Command(op=o, origin=Origin.EMERGENCY_CONSOLE, actor=actor, idempotency_key=f"{cid}:{o.value}",
                                            authorized=True, reason="emergency page")) for o in ops]
                res = {"accepted": all(a.accepted for a in acks), "reason": "; ".join(a.reason for a in acks if a.reason)}
            log.warning("EMERGENCY %s from %s: %s", op, actor, "done" if res["accepted"] else res["reason"])
            self._emergency_acks[cid] = res
        return False

    def _name_connected(self):
        """Name each input after the artist whose code is connected, so their card is right without typing."""
        for sid, h in list(self.gate.connected.items()):
            name = self.gate.names.get(h)
            if name and self.engine.state.artist(sid) != name and sid in self.card_sources:
                self.submit(self._sup(Op.SET_ARTIST, sid, "artist connected with their code", value=name))

    def _drop_revoked(self):
        for sid in self.gate.to_drop():
            src = self.sources.get(sid)
            log.warning("%s: the artist's code was withdrawn or expired; closing their connection", sid)
            self.gate.connected.pop(sid, None)
            if src is not None and src.pipeline is not None and not src.stopped:
                src.stop()
                src.start()            # listening again, for allowed codes only

    def _received(self, src: Source, now: float) -> dict:
        """Whether the engine counts a live input's picture and sound as received, by the stale watchdog's own limits
        (_watchdog cuts away past them). Right after connecting an SRT input's ages pass 2 s although it is healthy (see
        srt_source): a screen judging the bare age says "lost" for an input the engine keeps on air."""
        return {"video_live": bool(src.last_video) and now - src.last_video <= self.STALE_VIDEO_S + src.stale_grace,
                "audio_live": bool(src.last_audio) and now - src.last_audio <= self.STALE_AUDIO_S + src.stale_grace}

    def _green_room(self, src: Source, now: float) -> dict:
        """A live input for its artist's green room: its health, plus the engine's verdict on its picture and sound.
        A portal judging the bare age said "not receiving" while the input was on air."""
        return {**src.health(now), **self._received(src, now)}

    def telemetry(self) -> dict:
        """What the engine receives and puts on air, for the artists' green rooms."""
        now = time.monotonic()
        s = self.engine.state
        return {"at": time.time(),
                "inputs": {sid: self._green_room(src, now) for sid, src in self.sources.items() if src.kind == "live"},
                "connected": dict(self.gate.connected) if self.gate else {},
                "on_air": {"video": s.video_bus, "audio": s.audio_bus,
                           "stopped": s.output is Output.STOPPED_LATCHED},
                "output": self.relay.status() if self.relay else None,
                "outputs": self.outputs_status(),
                # For the public station state: where the programme goes and whether it is a private test
                # (a Twitch bandwidth test is never public). The address itself is never sent.
                "destination": self.destination_id, "public_output": self.is_public(),
                "delay_s": self.delay.delay_s if self.delay else 0,
                # The VJ music monitor as it is (VJA-07): who is listening (signup ids, from MediaMTX's own session
                # list), whether it is sending, and whether Stop has muted it. None when it is not configured.
                "vj_monitor": ({**self.VJMON.status(), "muted": s.output is Output.STOPPED_LATCHED}
                               if self.VJMON is not None else None),
                "alerts": [{"key": k, **v} for k, v in self.alerts.items()],
                "timeline": self.timeline.status(),
                "visual_credit": self.visual_credit,
                "package": self.package and {k: self.package[k] for k in ("id", "event")},
                "sponsor_layer": {"id": self.engine.state.sponsor_campaign, "suppressed": self.sponsor_suppressed,
                                  "since": self._sponsor_on[1] if self._sponsor_on else None},
                "sources": {sid: {"label": src.label, "kind": src.kind, "video": src.has_video, "audio": src.has_audio}
                            for sid, src in self.sources.items() if src.kind not in ("safe",)},
                "collections": [{"id": cid, "label": c["label"]} for cid, c in self.library.collections.items()],
                "acks": dict(list(self._emergency_acks.items())[-20:]),
                **self._review_report()}

    def _fatal(self, reason: str):
        """The programme output is broken: exit so the service manager restarts the engine on safe output."""
        if self.fatal is None:
            self.fatal = reason
            # The emergency exit is armed first: shutting a stalled pipeline down can block for good (CI, 18-19 Dec:
            # the engine logged its exit and never exited, so nothing restarted it), and so can the diagnostics below.
            # The service manager can only restart a process that ends. (Marcus, 19 Dec: arm it before anything else.)
            t = threading.Timer(self.FATAL_EXIT_S, self._force_exit)
            t.daemon = True
            t.start()
            log.critical("%s; exiting so the engine is restarted on the safe slate", reason)
            GLib.idle_add(self._loop.quit)
            faulthandler.dump_traceback(file=sys.stderr, all_threads=True)    # where each thread was when it stalled
            self._log_pipeline_states()       # get_state(0) never waits, but it comes after the timer all the same

    FATAL_EXIT_S = 10.0

    def _force_exit(self):
        # Nothing here may block: no logging (its handlers take locks a stuck thread may hold), one raw write, then exit.
        try:
            os.write(2, b"CRITICAL shutdown did not finish within the limit; exiting now\n")
        except OSError:
            pass
        os._exit(1)

    def _log_pipeline_states(self):
        """One line per pipeline: its state, and whether it is changing, so a stall says which part stopped."""
        pipes = [("programme", getattr(self.programme, "pipeline", None))] + [(sid, getattr(src, "pipeline", None)) for sid, src in self.sources.items()]
        for name, pipe in pipes:
            if pipe is None:
                continue
            try:
                ret, cur, pending = pipe.get_state(0)
                log.critical("  %s: %s (pending %s, %s)", name, cur.value_nick, pending.value_nick, ret.value_nick)
                if pending != Gst.State.VOID_PENDING:      # which elements are still changing: the one holding it up
                    it, stuck = pipe.iterate_recurse(), []
                    while True:
                        res, el = it.next()
                        if res != Gst.IteratorResult.OK:
                            break
                        _, c, pnd = el.get_state(0)
                        if pnd != Gst.State.VOID_PENDING or c != Gst.State.PLAYING:
                            stuck.append(f"{el.get_name()}={c.value_nick}/{pnd.value_nick}")
                    log.critical("    not settled: %s", ", ".join(stuck[:40]) or "none")
            except Exception as e:      # diagnostics must never stop the exit
                log.critical("  %s: state unavailable (%s)", name, e)

    # -- Smart VJ beat grids (staging only)
    # Shift of beat-grid takes (negative = earlier). The booth's picture reaches the programme about 118 ms after the
    # sound of the same moment (NumPy renderer, 30 fps; measured in the encoded recording by
    # tools/vj_grid_engine_check.py, 11 Dec: uncorrected 117.6-121.2 ms late; corrected median 14.4 ms, p95 21.9 ms).
    # Re-measure on the show-size host and after any renderer change: --smart-vj-grid-offset-ms.
    VJ_GRID_OFFSET_S = -0.118

    def _load_vj_grids(self) -> None:
        """Each recorded set's analysed beat grid (<mix>.beatgrid.json), if one was made from exactly that file."""
        from .vj_grid import load_grid
        for s in list(self.sources.values()):
            if not isinstance(s, RecordedSource) or not s.has_audio:
                continue
            try:
                g = load_grid(s.file_path)
            except (OSError, ValueError, KeyError, TypeError) as e:
                log.warning("Smart VJ: beat grid for %s refused: %s", s.sid, e)
                continue
            if g is not None:
                self._vj_grids[s.audio_channel] = (g, s)
                log.info("Smart VJ: beat grid for %s, %d beats, %d bars", s.sid, len(g.beats), len(g.bars))
        bus = self.programme._abus                    # a set already on air when its grid finished loading
        if bus in self._vj_grids and self.vj is not None:
            self.vj.booth.set_grid(self._vj_grid(bus))

    # -- Smart VJ output flash monitor (staging only)
    def _on_output_frame(self, sink):
        import numpy as np
        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.OK
        buf, caps = sample.get_buffer(), sample.get_caps().get_structure(0)
        w, h = caps.get_value("width"), caps.get_value("height")
        ok, info = buf.map(Gst.MapFlags.READ)
        if not ok:
            return Gst.FlowReturn.OK
        try:
            stride = len(info.data) // h
            frame = np.frombuffer(info.data, np.uint8).reshape(h, stride)[:, :w * 3].reshape(h, w, 3)
            reason = self._out_flash.check(frame, buf.pts / Gst.SECOND if buf.pts != Gst.CLOCK_TIME_NONE else None)
        finally:
            buf.unmap(info)
        if reason and self._out_flash_armed:
            self._out_flash_armed = False
            GLib.idle_add(self._output_flash_trip, reason)
        elif self._out_flash.policy == "warn" and self._out_flash.last_warning_t is not None \
                and self._out_flash.last_warning_t != self._out_flash_warned:
            self._out_flash_warned = self._out_flash.last_warning_t
            self._out_flash_last = time.monotonic()
            if self._out_flash_last - self._out_flash_sent >= 1.0:        # streaming thread: one hand-off a second
                self._out_flash_sent = self._out_flash_last
                GLib.idle_add(self._output_flash_warn, self._out_flash.last_warning)
        return Gst.FlowReturn.OK

    def _output_flash_warn(self, reason: str):
        """Warn policy (D-016): the programme is flashing over 3/s. Nothing is cut: a warning in Master Control while it
        lasts (cleared after 15 s calm by one timer), and one record per episode. The event page carries the
        viewers' warning."""
        now = time.time()
        last = self._out_flash_trips[-1] if self._out_flash_trips else None
        if last and last.get("action") == "warned" and now - last.get("last", last["at"]) <= 15:
            self._out_flash_trips[-1] = {**last, "last": now}        # a new dict: /state may be serialising the old one
        else:
            self._out_flash_trips.append({"at": now, "last": now, "reason": reason, "video": self.engine.state.video_bus,
                                          "action": "warned"})
            del self._out_flash_trips[:-20]
            log.info("output flashing (warn policy, nothing cut): %s on %s", reason, self.engine.state.video_bus)
        self._alert("output_flash", True, "output_flash", "warning", f"Flashing on air: {reason}. Flash policy is warn: "
                    "nothing was cut; the event page carries the warning")
        if self._out_flash_quiet_id is None:
            self._out_flash_quiet_id = GLib.timeout_add_seconds(1, self._output_flash_quiet)
        return False

    def _output_flash_quiet(self):
        if time.monotonic() - self._out_flash_last < 15:
            return True                                                # still flashing recently: check again in 1 s
        self._out_flash_quiet_id = None
        if "output_flash" in self.alerts and self.alerts["output_flash"]["level"] == "warning":
            self._alert("output_flash", False)
        return False

    def _output_flash_trip(self, reason: str):
        """The finished programme broke the flash limit. Within the engine's own (non-privileged) powers: picture to
        the station loop, the booth latched black until an operator resets it, what viewers have not yet seen
        (the safety delay) replaced by the slate, and a critical alert. Music selection is not changed."""
        msg = f"Output flash gate: {reason}"
        self._out_flash_trips.append({"at": time.time(), "reason": reason, "video": self.engine.state.video_bus})
        del self._out_flash_trips[:-20]
        self._alert("output_flash", True, "output_flash", "critical", msg + "; picture to safe, held programme replaced")
        if self.vj is not None:
            self.vj.latch_fault(msg)
            self.vj.booth.invalidate("Output flash gate", black=True)
        s = self.engine.state
        if s.video_bus not in (SAFE_VIDEO, STATION_LOOP):
            self.submit(self._sup(Op.SELECT_VIDEO, STATION_LOOP if STATION_LOOP in self.by_channel else SAFE_VIDEO,
                                  "output flash gate"))
        if self.delay is not None:
            r = self.delay.dump()
            log.warning("output flash gate: replaced %.1f s of held programme", r["replaced_s"])
        self._out_flash.reset()
        self._out_flash_armed = True
        return False

    def _vj_grid(self, bus: str):
        from .vj_grid import GridClock
        hit = self._vj_grids.get(bus)
        return GridClock(hit[0], hit[1].position_reading, offset_s=self.VJ_GRID_OFFSET_S) if hit else None

    # -- engine hooks
    def _purge(self, sid: str) -> None:
        src = self.by_channel.get(sid)
        if self.vj is not None and sid == SMART_VJ:
            self.vj.invalidate("Booth source killed")
        if src is not None and src.kind in ("live", "visual", "file"):
            src.stop()      # drops its pipeline, and with it any picture still buffered

    def _audit(self, cmd, before, after, ack) -> None:
        self.audit.append({
            "at": time.time(), "op": cmd.op.value, "origin": cmd.origin.value, "actor": cmd.actor,
            "source": cmd.source, "value": cmd.value, "next": cmd.next_asset, "accepted": ack.accepted, "reason": ack.reason, "why": cmd.reason,
            "version_before": before.version, "version_after": after.version,
        })
        del self.audit[:-500]
        if ack.accepted and self.archive is not None and self.archive.on and cmd.op not in (Op.GRAPHIC_ON, Op.GRAPHIC_OFF):
            s = after
            self.archive.event({"event": cmd.op.value, "source": cmd.source, "value": cmd.value, "origin": cmd.origin.value,
                                "audio": s.audio_bus, "video": s.video_bus, "artist": s.artist(s.audio_bus),
                                "video_artist": s.artist(s.video_bus), "visual": s.visual_current,
                                "stopped": s.output is Output.STOPPED_LATCHED})
        log.info("cmd %s %s by %s/%s -> %s %s%s", cmd.op.value, cmd.source or cmd.value or "",
                 cmd.origin.value, cmd.actor, "OK" if ack.accepted else "REJECTED", ack.reason,
                 f" (why: {cmd.reason})" if getattr(cmd, "reason", None) and cmd.origin is Origin.SUPERVISOR else "")

    # -- commands (called from any thread; applied on the GLib main loop)
    def submit(self, cmd: Command):
        with self.lock:
            refusal = self._precheck(cmd)
            if refusal:
                ack = Ack(False, self.engine.state, refusal)
                self._audit(cmd, self.engine.state, self.engine.state, ack)   # refusals are logged too
                return ack
            if cmd.op is Op.VISUAL_SKIP and cmd.idempotency_key not in self.engine._seen \
                    and self.engine.state.visual_mode is not VisualMode.MANUAL:
                now, nxt = self._select(avoid={self.engine.state.visual_current} - {None})
                cmd = replace(cmd, value=now.asset, next_asset=nxt.asset if nxt else None)
                self._log_selection(now, "skip")
            if cmd.op is Op.TAKE_PREVIEW and cmd.idempotency_key not in self.engine._seen:
                cmd = replace(cmd, source=self.engine.state.preview, value=self._take_how(self.engine.state.preview))
            prior_mode = self.engine.state.mode
            ack = self.engine.apply(cmd)
            if (cmd.op is Op.SET_MODE and ack.accepted and not ack.duplicate
                    and prior_mode is Mode.MANUAL and self.engine.state.mode is Mode.AUTO):
                self._timeline_generation += 1
                self.timeline.applied = {"music": None, "visual": None}
                self.timeline.confirmed = {"music": None, "visual": None}
                self.timeline.refused = {}
            if self.vj is not None and ack.accepted and not ack.duplicate and cmd.op is Op.STOP_ALL_OUTPUT:
                self.vj.invalidate("Output stopped")
            if cmd.op in (Op.KILL_SOURCE, Op.REAUTHORIZE_SOURCE) and ack.accepted and not ack.duplicate and self.state_dir:
                try:
                    tmp = self.state_dir / "killed.json.tmp"
                    tmp.write_text(json.dumps(sorted(self.engine.state.killed_sources)))
                    tmp.replace(self.state_dir / "killed.json")      # atomic: a crash mid-write never loses the kill list
                except OSError as e:
                    log.warning("could not record killed sources: %s", e)
            if cmd.op is Op.PREVIEW_SOURCE and ack.accepted and not ack.duplicate:
                GLib.idle_add(self._sync_preview)
            rec = self.sources.get(cmd.source) if cmd.op in (Op.TAKE_SOURCE, Op.TAKE_PREVIEW, Op.SELECT_AUDIO, Op.SELECT_VIDEO) else None
            if ack.accepted and not ack.duplicate and isinstance(rec, RecordedSource) and rec.phase != "playing":
                rec.last_audio = rec.last_video = time.monotonic()   # grace until it starts (on the main loop)
                GLib.idle_add(lambda r=rec: (r.ensure_playing(), False)[1])
            if ack.accepted and not ack.duplicate:
                if cmd.op is Op.REAUTHORIZE_SOURCE and cmd.source in self.sources:
                    GLib.idle_add(self._restart_source, cmd.source)
                GLib.idle_add(self._sync)
                GLib.idle_add(self._after, cmd)
            return ack

    # -- follow-ups that issue further commands (run on the main loop, never inside submit)
    def _after(self, cmd: Command):
        s = self.engine.state
        if self.delay is not None and cmd.op is Op.STOP_ALL_OUTPUT:
            self.delay.clear()                 # nothing held is sent after a stop
        if self.delay is not None and cmd.op is Op.KILL_SOURCE:
            r = self.delay.dump()              # what viewers have not seen yet is replaced by the safe slate
            log.warning("safety delay: dumped %.1f s of held programme on kill", r["replaced_s"])
        if cmd.op is Op.STOP_ALL_OUTPUT:
            for r in self.relays.values():
                r.stop()                       # close every connection, not just send nothing
        elif cmd.op is Op.RESUME:
            for oid, r in self.relays.items():
                if oid not in self.outputs_off:   # one switched off on its own stays off
                    r.resume()
        if cmd.op is Op.RESUME:
            self.programme.force_keyframe()
        if cmd.op in (Op.STOP_ALL_OUTPUT, Op.RESUME) and self.state_dir:
            flag = self.state_dir / "output-stopped"
            try:
                flag.touch() if cmd.op is Op.STOP_ALL_OUTPUT else flag.unlink(missing_ok=True)
            except OSError as e:
                log.warning("could not record stop state: %s", e)
        if cmd.op in (Op.VISUAL_MODE, Op.VISUAL_COLLECTION):
            self.player.started_at = 0.0       # a new mode or collection takes effect now, not at the next change
        if cmd.op is Op.SET_ARTIST:
            self._draw_card(cmd.source)
            self._save_artists()
        elif cmd.op is Op.GRAPHIC_ON and cmd.value.startswith("card:"):
            self._card_last[cmd.value] = time.monotonic()
            for other in s.graphics:            # one artist card at a time
                if other.startswith("card:") and other != cmd.value:
                    self.submit(self._sup(Op.GRAPHIC_OFF, None, "one card at a time", value=other))
            if cmd.origin is not Origin.SUPERVISOR:
                self._auto_card = None          # shown by hand: stays until hidden by hand
                self._card_muted = None
        elif cmd.op is Op.GRAPHIC_OFF and (cmd.value or "").startswith("card:") and cmd.origin is not Origin.SUPERVISOR:
            self._card_muted = cmd.value        # hidden by hand: no repeats for this artist until their next take
        elif (cmd.op in (Op.TAKE_SOURCE, Op.SELECT_VIDEO, Op.TAKE_PREVIEW) and cmd.origin is not Origin.SUPERVISOR
              and (cmd.op is not Op.TAKE_PREVIEW or cmd.value in ("av", "picture"))
              and self.auto_card_s > 0 and s.artist(cmd.source) and f"card:{cmd.source}" in self.graphics):
            gid = f"card:{cmd.source}"
            self._card_muted = None
            self.submit(self._sup(Op.GRAPHIC_ON, None, "auto card on take", value=gid))
            shown = time.monotonic()
            self._auto_card = (gid, shown)
            GLib.timeout_add_seconds(self.auto_card_s, self._auto_hide, gid, shown)
        return False

    def _card_repeat_tick(self):
        """Show the on-air artist's card again every auto_card_every_s seconds (off at 0). Never while the output
        is stopped, for a killed source, while any card is up, or after the operator hid it by hand."""
        every, s = self.auto_card_every_s, self.engine.state
        if every <= 0 or self.auto_card_s <= 0 or s.output is not Output.ON:
            return
        src = s.audio_bus
        gid = f"card:{src}"
        if (not src or gid not in self.graphics or not s.artist(src) or src in s.killed_sources
                or gid == self._card_muted or any(g.startswith("card:") or g == "upnext" for g in s.graphics)):
            return
        now = time.monotonic()
        last = self._card_last.setdefault(gid, now)      # first sight: count from now, the take showed it already
        if now - last < every:
            return
        self._card_last[gid] = now
        self.submit(self._sup(Op.GRAPHIC_ON, None, f"artist card repeat (every {every} s)", value=gid))
        self._auto_card = (gid, now)
        GLib.timeout_add_seconds(self.auto_card_s, self._auto_hide, gid, now)

    def _upnext_tick(self):
        """Now and then near the end of a set: 'Up next' with the next artist and time, bottom-right, for
        auto_card_s seconds. Never while stopped, over station screens or the slate, or while an artist card is up."""
        win, s = self.upnext_window_s, self.engine.state
        if (win <= 0 or self.auto_card_s <= 0 or "upnext" not in self.graphics or self._upnext_busy
                or s.output is not Output.ON or s.emergency or s.video_bus == SAFE_VIDEO or s.video_bus.startswith("station:")
                or any(g.startswith("card:") or g == "upnext" for g in s.graphics)):
            return
        info = self._next_info()
        now, mono = time.time(), time.monotonic()
        if not info or not info.get("at") or not info.get("name") or not 0 < info["at"] - now <= win:
            return
        if self._upnext_last and mono - self._upnext_last < self.upnext_every_s:
            return
        self._upnext_last = mono
        try:
            from zoneinfo import ZoneInfo
            at = datetime.fromtimestamp(info["at"], ZoneInfo("America/Los_Angeles")).strftime("%H:%M") + " PT"
        except Exception:
            at = time.strftime("%H:%M", time.localtime(info["at"]))
        mins = max(1, round((info["at"] - now) / 60))
        when = f"{at}  \u00b7  in {mins} min"
        name, style = info["name"], self.card_style
        self._upnext_busy = True

        def draw():
            try:
                from .cards import render_upnext
                img = render_upnext(name, when, style)
                self.programme.set_card(self.graphics["upnext"], img.tobytes())
                GLib.idle_add(show)
            except Exception:
                self._upnext_busy = False
                log.exception("up next bug not drawn")

        def show():
            self._upnext_busy = False
            self.submit(self._sup(Op.GRAPHIC_ON, None, "up next near the end of the set", value="upnext"))
            GLib.timeout_add_seconds(self.auto_card_s, hide)
            return False

        def hide():
            if "upnext" in self.engine.state.graphics:
                self.submit(self._sup(Op.GRAPHIC_OFF, None, "up next time up", value="upnext"))
            return False
        threading.Thread(target=draw, daemon=True, name="upnext").start()

    def _auto_hide(self, gid, shown):
        if self._auto_card == (gid, shown) and gid in self.engine.state.graphics:
            self.submit(self._sup(Op.GRAPHIC_OFF, None, "auto card time up", value=gid))
        return False

    def _draw_card(self, sid):
        g = self.graphics.get(f"card:{sid}")
        name = self.engine.state.artist(sid)
        if g is None or not name:
            return
        from .cards import render_card
        credit = self.visual_credit if sid == self.engine.state.audio_bus else None
        sub = f"Visuals {credit} \u00a0\u00b7\u00a0 {self.card_sub}" if credit else self.card_sub
        src = self.sources.get(sid)
        img = render_card(name, self.card_sub if self.card_style != "classic" else sub, self.assets / "logo.png",
                          label=self.card_label, style=self.card_style, visual=credit,
                          kind=self._card_kind(sid), date=self._log_date())
        self.programme.set_card(g, img.tobytes())
        g.label = name

    def _card_kind(self, sid: str) -> str:
        """TYPE on the card: the running order's contribution format for this input's slot, else from the input."""
        now = time.time()
        slot = next((x for x in getattr(self.timeline, "slots", []) if x.get("lane") == "music" and x.get("source") == sid
                     and x["start"] - 600 <= now < x["end"]), None)
        fmt = (slot or {}).get("format")
        if fmt:
            return {"local_live": "live", "remote_live": "live", "exclusive_recorded": "recorded", "archive_recorded": "archive"}[fmt]
        src = self.sources.get(sid)
        return "recorded" if src is not None and src.kind == "file" else "live"

    @staticmethod
    def _log_date() -> str:
        try:
            from zoneinfo import ZoneInfo
            return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%d.%m.%Y")
        except Exception:
            return time.strftime("%d.%m.%Y")

    def set_card_style(self, style: str, actor: str = "console", origin: str = "operator") -> tuple[bool, str]:
        """Switch the on-air look; every card is redrawn at once, and the station screens follow as soon as each is
        off air (_station_look_tick). Main loop only. Audited and remembered."""
        from .cards import STYLES
        if style not in STYLES:
            return False, "unknown style"
        self.card_style = style
        if self.state_dir:
            try:
                (self.state_dir / "card-style").write_text(style)
            except OSError:
                pass
        for sid in self.card_sources:
            if self.engine.state.artist(sid):
                self._draw_card(sid)
        self._next_drawn = None
        self._next_tick()
        self._draw_credit()                     # the partner credit follows the look too
        self._station_look_tick(time.monotonic())
        self.graphics_log.appendleft({"at": time.time(), "what": f"look: {STYLES[style]}", "by": actor})
        self.audit.append({"at": time.time(), "op": "card_style", "origin": origin, "actor": actor, "source": None,
                           "value": style, "accepted": True, "reason": ""})
        return True, ""

    def _station_look(self) -> str | None:
        """The station screens' version for the on-air look: the look's own files where the manifest has them (red),
        else the standard screens (the white look's are the standard ones)."""
        from .cards import RED_LOOK
        return self.card_style if self.card_style in RED_LOOK else None

    def _station_look_tick(self, now: float) -> None:
        """Station screens in the on-air look. A screen is re-pointed to its other version only once it has been off
        the programme (picture and sound, fades included) for STATION_HOLD_S, so a picture never changes under the
        viewers; one on air waits for the next tick after it leaves. Main loop."""
        look = self._station_look()
        s = self.engine.state
        fading = getattr(self.programme, "_fading_to", None)
        pending = []
        for src in self.sources.values():
            paths = getattr(src, "look_paths", None)
            if not paths:
                continue
            if src.video_channel in (s.video_bus, fading) or src.audio_channel == s.audio_bus:
                self._station_seen[src.sid] = now
            want = paths.get(look) or paths[None]
            if src.file_path == want:
                continue
            if src.pipeline is not None and now - self._station_seen.get(src.sid, -1e9) < self.STATION_HOLD_S:
                pending.append(src.sid)
                continue
            repoint_file(src, want)
            log.info("%s now plays %s (look: %s)", src.sid, Path(want).name, look or "standard")
        self.station_look_pending = pending

    def _peak_info(self) -> dict | None:
        """Where the red look starts by itself: the start of the Nth-from-last music set of the running order."""
        n = self.peak_red_last
        slots = sorted((x for x in getattr(self.timeline, "slots", []) if x.get("lane") == "music"), key=lambda x: x["start"])
        if n <= 0 or not slots:
            return None
        first = slots[-min(n, len(slots))]
        return {"from": first["start"], "until": slots[-1]["end"], "name": first.get("name"),
                "key": f"{n}:{first['id']}:{int(first['start'])}"}

    def _peak_tick(self, now: float | None = None) -> None:
        """Turn the look red once, when the first of the last N sets starts (or at once if the show is already
        inside them). Only once per running order and setting: an operator who then picks another look keeps it."""
        info = self._peak_info()
        now = time.time() if now is None else now
        if not info or info["key"] == self._peak_applied or not info["from"] <= now < info["until"] + self.PEAK_AFTER_S:
            return
        self._peak_applied = info["key"]
        self._save_peak()
        if self.card_style != "red":      # "red for the last sets" means red, from any other look (white included)
            self.set_card_style("red", actor=f"automatic: last {self.peak_red_last} sets", origin="supervisor")

    def set_peak(self, last_sets, actor: str = "console") -> tuple[bool, str]:
        """Red for the last N sets of the night (0 = off). Main loop only. Audited and remembered."""
        try:
            n = int(last_sets)
        except (TypeError, ValueError):
            return False, "a number of sets"
        if not 0 <= n <= self.PEAK_MAX:
            return False, f"0 to {self.PEAK_MAX} sets"
        self.peak_red_last = n
        self._save_peak()
        self.graphics_log.appendleft({"at": time.time(), "what": f"red for the last {n} sets" if n else "red for the last sets: off",
                                      "by": actor})
        self.audit.append({"at": time.time(), "op": "peak_look", "origin": "operator", "actor": actor, "source": None,
                           "value": n, "accepted": True, "reason": ""})
        self._peak_tick()
        return True, ""

    def _save_peak(self) -> None:
        if self.state_dir:
            try:
                (self.state_dir / "peak-look.json").write_text(json.dumps({"last_sets": self.peak_red_last,
                                                                           "applied": self._peak_applied}))
            except OSError:
                pass

    def _look_status(self) -> dict:
        info = self._peak_info()
        return {"station": self._station_look() or "standard", "pending": self.station_look_pending,
                "peak": {"last_sets": self.peak_red_last, "from": info and info["from"], "name": info and info["name"],
                         "applied": bool(info and info["key"] == self._peak_applied)}}

    def _next_info(self) -> dict | None:
        """Who is up next: the operator's own entry, else the running order (a music slot due within the hour
        that is not on air yet)."""
        if self.next_override:
            return self.next_override
        now = time.time()
        s = self.engine.state
        # Station screens (Starting soon, intermissions, the end screen) are never "next": a titled intermission
        # read "UP NEXT · INTERMISSION" on air (18 Dec). Only sets count.
        slots = [x for x in getattr(self.timeline, "slots", []) if x.get("lane") == "music"
                 and not str(x.get("source") or "").startswith("station:")]
        cur = next((x for x in slots if x["start"] <= now < x["end"]), None)
        if cur and cur.get("source") != s.audio_bus and cur.get("name"):
            return {"name": cur["name"], "at": None, "kind": self._slot_kind(cur)}
        nxt = next((x for x in sorted(slots, key=lambda x: x["start"]) if x["start"] > now and x.get("name")), None)
        if nxt and nxt["start"] - now < 3600:
            return {"name": nxt["name"], "at": nxt["start"], "kind": self._slot_kind(nxt)}
        return None

    def _slot_kind(self, slot: dict) -> str:
        """TYPE on a card for a running-order slot: its contribution format, else what its source is."""
        fmt = slot.get("format")
        if fmt in ("local_live", "remote_live", "exclusive_recorded", "archive_recorded"):
            return {"local_live": "live", "remote_live": "live", "exclusive_recorded": "recorded", "archive_recorded": "archive"}[fmt]
        src = self.sources.get(slot.get("source") or "")
        return "recorded" if src is not None and src.kind == "file" else "live"

    def _next_tick(self):
        """Draw the "Next set" card when what it says changes; the pipeline shows it over station screens. With a
        start time it counts down on the engine's clock (the server's time, as club66.tv's countdown uses), redrawn
        once a second off the main loop."""
        if "next" not in self.graphics or not self.cards_ok:
            return
        info = self._next_info()
        when, left = "", None
        if info and info.get("at"):
            try:
                from zoneinfo import ZoneInfo
                when = datetime.fromtimestamp(info["at"], ZoneInfo("America/Los_Angeles")).strftime("%H:%M") + " PT"
            except Exception:
                when = time.strftime("%H:%M", time.localtime(info["at"]))
            secs = int(info["at"] - time.time())
            on_screen = self.engine.state.video_bus in ("station:loop", "station:starting")
            if secs > 0 and on_screen:
                left = f"in {secs // 3600}:{secs // 60 % 60:02d}:{secs % 60:02d}" if secs >= 3600 else f"in {secs // 60}:{secs % 60:02d}"
        line = " \u00b7 ".join(x for x in (when, left) if x) or "Up next"
        kind = (info or {}).get("kind") or "live"     # the operator's own entry carries no format
        key = (self.card_style, self.card_sub, info and info.get("name"), line, kind)
        if key == self._next_drawn:
            return
        ready = bool(info)
        if ready and not getattr(self, "_next_busy", False):
            self._next_drawn = key
            self._next_busy = True
            style, sub, name, logo, date = self.card_style, self.card_sub, info["name"], self.assets / "logo.png", self._log_date()

            def draw():
                try:
                    from .cards import render_card
                    img = render_card(name, (line + " \u00a0\u00b7\u00a0 " + sub) if style == "classic" else line, logo,
                                      label="Next set", style=style, kind=kind, date=date)
                    self.programme.set_card(self.graphics["next"], img.tobytes())
                finally:
                    self._next_busy = False
            threading.Thread(target=draw, daemon=True, name="next-card").start()
        elif not ready:
            self._next_drawn = key
        if ready != self.programme.next_ready:
            self.programme.next_ready = ready
            self.programme.apply(self.engine.state)

    def _save_artists(self):
        if not self.state_dir:
            return
        try:
            (self.state_dir / "artists.json").write_text(json.dumps(dict(self.engine.state.artists), indent=2))
        except OSError as e:
            log.warning("could not save artist names: %s", e)

    def _load_package(self):
        """After a restart, the last approved package carries on if it is recent (a portal outage must not
        drop the event's look mid-show); an old one is not trusted and the station default is used."""
        try:
            saved = json.loads((self.state_dir / "package.json").read_text()) if self.state_dir else None
        except (OSError, ValueError):
            saved = None
        if saved and time.time() - float(saved.get("saved", 0)) < 6 * 3600 and saved.get("package"):
            self._apply_package(saved["package"], source="restored from last session")
        return False

    def _load_artists(self):
        if not self.state_dir or not (self.state_dir / "artists.json").exists():
            return
        try:
            names = json.loads((self.state_dir / "artists.json").read_text())
        except (OSError, ValueError):
            return
        for sid, name in names.items():
            if sid in self.card_sources:
                self.submit(self._sup(Op.SET_ARTIST, sid, "restored from last session", value=name))

    def _precheck(self, cmd: Command) -> str | None:
        """Refusals that depend on what this engine has loaded (sources, buses, graphics)."""
        target = self.engine.state.preview if cmd.op is Op.TAKE_PREVIEW else cmd.source
        if target == SMART_VJ and cmd.op in (Op.PREVIEW_SOURCE, Op.TAKE_PREVIEW, Op.SELECT_VIDEO):
            if self.vj is None or not cmd.authorized or cmd.origin is not Origin.OPERATOR:
                return "Smart VJ requires an authenticated staging operator"
            if cmd.op is not Op.PREVIEW_SOURCE and (self.vj.booth.black or not self.vj.ready(time.monotonic())):
                return "Smart VJ is black or not ready"
        if cmd.op is Op.PREVIEW_SOURCE:
            if cmd.source and (cmd.source not in self.sources or self.sources[cmd.source] is self.player):
                return f"unknown source {cmd.source}"
            return None
        if cmd.op is Op.TAKE_PREVIEW:
            return None if self.engine.state.preview else "nothing on preview"
        if cmd.source and cmd.source not in self.by_channel:
            return f"unknown source {cmd.source}"
        # Each bus only accepts sources that carry it (the slate's sound is safe:silence).
        if cmd.op is Op.TAKE_SOURCE and not (cmd.source in self.vchannels and cmd.source in self.achannels):
            if isinstance(self.sources.get(cmd.source), RecordedSource):
                return f"{cmd.source} is sound only: take its sound, with the visuals as the picture"
            if cmd.source in self.vchannels and getattr(self.sources.get(cmd.source), "kind", "") == "live":
                return f"{cmd.source} is picture only (a VJ input): cut it to the picture, the sound stays as it is"
            return f"{cmd.source} is not a single source; use cut_video / mute_audio"
        if cmd.op is Op.SELECT_VIDEO and cmd.source not in self.vchannels:
            return f"{cmd.source} has no picture"
        if cmd.op is Op.SELECT_AUDIO and cmd.source not in self.achannels:
            return f"{cmd.source} has no sound"
        if cmd.op is Op.GRAPHIC_ON and cmd.value not in self.graphics:
            return f"unknown graphic {cmd.value}"
        if cmd.op is Op.SET_ARTIST and cmd.source not in self.card_sources:
            return f"{cmd.source} cannot carry an artist name"
        if cmd.op is Op.VISUAL_COLLECTION and cmd.value not in self.library.collections:
            return f"unknown collection {cmd.value}"
        if cmd.op is Op.VISUAL_CUE:
            why = self._ineligible(cmd.value)
            if why:
                return f"{cmd.value} cannot play: {why}"     # never outside the cleared pool
        return None

    def _take_how(self, sid: str | None) -> str | None:
        """How the input on preview goes to air, from what it carries."""
        src = self.sources.get(sid) if sid else None
        if src is None:
            return None
        if src.kind == "safe":
            return "safe"
        if not src.has_video:
            return "sound+visuals"
        if not src.has_audio:
            return "picture"
        return "av"

    def _sync_preview(self):
        pv = self.engine.state.preview
        for sid, src in self.sources.items():
            if src.on_preview != (sid == pv):
                src.set_preview(sid == pv)
        return False

    def _restart_source(self, sid):
        src = self.by_channel[sid]
        if src is self.player:
            return False        # restarts when a clip is next cued or selected
        if src.pipeline is None:
            src.start()
        return False

    def _restart_stations_coming_on(self, s) -> list[str]:
        """A station screen starts from the top each time it comes on air (it loops in the background between
        uses), so its voice line always lands 8 s in and finishes inside a short intermission (18 Dec: in 17-39 s
        gaps the line could start or end mid-sentence). Only on the change from off air to on air."""
        prev = getattr(self, "_stations_on", set())
        now_on = {b for b in (s.audio_bus, s.video_bus) if b and b.startswith("station:")}
        restarted = []
        for sid in sorted(now_on - prev):
            src = self.by_channel.get(sid)
            pipe = getattr(src, "pipeline", None)
            if pipe is not None and getattr(src, "loop_file", False):
                pipe.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, 0)
                restarted.append(sid)
        self._stations_on = now_on
        return restarted

    def _sync(self):
        s = self.engine.state
        self._restart_stations_coming_on(s)
        self._camcap_guarded(apply=False)       # a camera picture's credit is ready before its picture shows
        self.programme.apply(s)
        if VISUAL_PLAYER not in s.killed_sources and s.visual_current != self.player.asset:
            a = self.library.assets.get(s.visual_current or "")
            self.player.play(s.visual_current, a.path if a else None)
            self.selector.played(s.visual_current)
        return False

    # -- visual director (addendum 05): runs on the main loop beside the watchdog
    def _ineligible(self, asset: str | None) -> str | None:
        a = self.library.assets.get(asset or "")
        if a is None:
            return "not in the visual library"
        if asset in self._failed_assets:
            return self._failed_assets[asset]
        return a.eligibility(self.destination_id, self.selector.now())

    def _select(self, avoid=frozenset()) -> tuple[Selection, Selection | None]:
        """What to play now, and what to queue next, for the current mode."""
        s = self.engine.state
        now = self.selector.now()
        artist = s.artist(s.audio_bus)
        if s.visual_mode is VisualMode.CURATED:
            pick = self.selector.from_collection(s.visual_collection, now, avoid)
            if pick.asset is None:
                pick = self.selector.fallback(now, pick.reasons, avoid)
            nxt = self.selector.from_collection(s.visual_collection, now, {pick.asset} - {None}, advance=False)
        else:
            if s.visual_next and not self._ineligible(s.visual_next) and s.visual_next not in avoid \
                    and not getattr(self.library.assets.get(s.visual_next), "out", False):
                pick = Selection(s.visual_next, ["queued next"])
            else:
                pick = self.selector.choose(artist, now, s.visual_current, avoid)
            nxt = self.selector.choose(artist, now, pick.asset, avoid | {pick.asset} - {None})
        if pick.asset in self._failed_assets:
            pick = Selection(None, pick.reasons + [f"{pick.asset}: {self._failed_assets[pick.asset]}"], fallback=True)
        return pick, (nxt if nxt and nxt.asset not in self._failed_assets else None)

    def _log_selection(self, sel: Selection, why: str):
        self.visual_log.append({"at": time.time(), "asset": sel.asset, "trigger": why,
                                "reasons": sel.reasons, "fallback": sel.fallback,
                                "mode": self.engine.state.visual_mode.value})

    def _visual_failed(self, asset, reason):
        if asset is None or asset in self._failed_assets:
            return
        self._failed_assets[asset] = reason
        self.submit(self._sup(Op.VISUAL_BLOCK, None, reason, value=asset))

    def _count_airtime(self):
        now = time.monotonic()
        dt, self._air_tick = min(now - self._air_tick, 2.0), now
        s = self.engine.state
        aid = s.visual_current
        if aid and aid == self.player.asset and s.video_bus == VISUAL_PLAYER and s.output is Output.ON \
                and VISUAL_PLAYER not in s.killed_sources:
            self._airtime[aid] += dt
            self._last_on_air[aid] = time.time()

    # -- camera credit (geographic spec V0.2): drawn off the main loop ahead of time; shown only with its picture
    def _camcap_text(self, aid):
        a = self.library.assets.get(aid or "")
        if a is None or a.camera is None:
            return None
        from .visuals import camera_caption
        return camera_caption(a.camera, self.selector.now())

    def _camcap_draw(self, key) -> bytes:
        from .cards import render_camera_caption
        return render_camera_caption(key[1], key[2], key[3]).tobytes()

    def _camcap_prepare(self, aid):
        """Draw the credit for a camera clip that is queued (or whose minutes-ago line changed) in the background."""
        if "camcap" not in self.graphics or getattr(self, "_camcap_busy", False):
            return
        t = self._camcap_text(aid)
        key = (aid, *t, self.card_style) if t else None
        if key is None or key in self._camcap_cache:
            return
        self._camcap_busy = True

        def work():
            try:
                data = self._camcap_draw(key)
            except Exception as e:           # noqa: BLE001 - never let a drawing fault reach the main loop
                log.warning("camera credit not drawn: %s", e)
                data = None

            def done():
                self._camcap_busy = False
                if data:
                    self._camcap_cache[key] = data
                    while len(self._camcap_cache) > 6:
                        self._camcap_cache.pop(next(iter(self._camcap_cache)))
                    self._camcap_sync()
                return False
            GLib.idle_add(done)
        threading.Thread(target=work, daemon=True, name="camera-credit").start()

    def _camcap_guarded(self, apply: bool = True):
        """Camera credit work never stops the main loop (Stop, the watchdog): any fault hides the credit, and the
        picture comes off at the next check because its caption cannot be shown."""
        try:
            self._camcap_sync(apply)
        except Exception as e:      # noqa: BLE001
            log.warning("camera credit hidden: %s", e)
            self.programme.camcap_for = None
            self.library.captions_ok = False
            if apply:
                self.programme.apply(self.engine.state)
        return False

    def _camcap_sync(self, apply: bool = True):
        """The credit layer follows the picture really on air (the player's feeding clip, which takes over only at
        its first frame): that camera clip's own credit, from the cache (drawn ahead, off the main loop), else drawn
        at once (a camera picture with no credit is never shown), or nothing."""
        if "camcap" not in self.graphics:
            return
        s = self.engine.state
        self._camcap_prepare(s.visual_current)          # the incoming clip's credit, ready when its picture takes over
        aid = self.player.feeding_asset
        t = self._camcap_text(aid)
        if t is None:
            if self.programme.camcap_for is not None:
                self.programme.camcap_for = None
                if apply:
                    self.programme.apply(s)
            return
        want = (aid, *t, self.card_style)
        if want != self._camcap_key:
            data = self._camcap_cache.get(want)
            if data is None and self.programme.camcap_for == aid:
                self._camcap_prepare(aid)    # same clip, newer minutes-ago line: keep the shown one until it is drawn
                return
            if data is None:
                data = self._camcap_cache[want] = self._camcap_draw(want)
            self.programme.set_card(self.graphics["camcap"], data)
            self._camcap_key = want
        if self.programme.camcap_for != aid:
            self.programme.camcap_for = aid
            if apply:
                self.programme.apply(s)

    def _revalidate_on_air(self):
        """A clip whose rights, readiness or camera conditions lapsed comes off at once (current and next)."""
        self.library.captions_ok = "camcap" in self.graphics and not self.programme.clean
        s = self.engine.state
        for asset in (s.visual_current, s.visual_next):
            why = asset and self._ineligible(asset)
            # A near-live picture replaced by a newer capture of its camera finishes its turn (it is still within its
            # ceiling and was approved): taking it off now would blank the picture in Manual or on hold. It is never
            # chosen again; queued next, it comes off the queue.
            if why and asset == s.visual_current and why == "a newer capture of this camera replaced it":
                continue
            if why:
                self.submit(self._sup(Op.VISUAL_BLOCK, None, f"{asset}: {why}", value=asset))

    def _visual_tick(self):
        self._count_airtime()
        if self.library.changed():
            self.library.load()
            self._failed_assets.clear()
            log.info("visual library reloaded: %d assets%s", len(self.library.assets),
                     f" ({self.library.error})" if self.library.error else "")
        elif time.monotonic() - self._verified_at > 5:
            # Files can vanish or change under a loaded manifest (cache eviction, a failed copy): re-check readiness.
            # Only changed files are re-hashed (the checksum cache is keyed by size and modification time).
            self.library.verify()
            self._verified_at = time.monotonic()
        s = self.engine.state
        self.library.captions_ok = "camcap" in self.graphics and not self.programme.clean
        if VISUAL_PLAYER in s.killed_sources or s.output is Output.STOPPED_LATCHED:
            return
        # Revalidate on air: a clip whose rights or readiness lapsed comes off at once.
        self._revalidate_on_air()
        s = self.engine.state
        try:
            self._camcap_prepare(s.visual_next)
            self._camcap_prepare(s.visual_current)
        except Exception as e:      # noqa: BLE001
            log.warning("camera credit not prepared: %s", e)
        self._camcap_guarded()
        if s.visual_mode is VisualMode.MANUAL or s.visual_hold:
            return
        if time.monotonic() < self._visual_retry_at:
            return
        due = (s.visual_current is None
               or time.monotonic() - self.player.started_at >= self.library.dwell_s)
        if not due:
            return
        pick, nxt = self._select(avoid={s.visual_current} - {None})
        if pick.asset == s.visual_current and (nxt.asset if nxt else None) == s.visual_next:
            if pick.asset is not None:
                self.player.started_at = time.monotonic()     # nothing else eligible: keep this one
            return
        self._log_selection(pick, "dwell" if s.visual_current else "start")
        ack = self.submit(replace(self._sup(Op.VISUAL_PLAY, None, "; ".join(pick.reasons)[:200], value=pick.asset),
                                  next_asset=nxt.asset if nxt else None))
        if not ack.accepted:
            self._visual_retry_at = time.monotonic() + 5     # refused: try again later, not every tick

    # -- supervisor: fallback rules from spec §09, plus rate sampling for the console
    def _watchdog(self):
        now = time.monotonic()
        self._fps.append((now, self.programme.frames))
        # Stall: the encoder has produced nothing for STALL_S (after a start-up grace period).
        if self.programme.frames != self._last_frames:
            self._last_frames, self._last_progress = self.programme.frames, now
        elif now - self.programme.started > 10 and now - self._last_progress > self.STALL_S:
            self._fatal(f"programme stalled: no frames for {now - self._last_progress:.0f} s")
            return False
        t = os.times()
        self._cpu.append((now, t.user + t.system))
        msg = self.player.check_relay(now)
        if msg:
            log.warning("%s", msg)
            self._alert("visual-relay", True, "visuals", "critical" if self.player.relay_failed else "warning", msg)
        elif "visual-relay" in self.alerts and not self.player.relay_failed and (not self.player.asset or now - self.player.last_video < 1.0):
            self._alert("visual-relay", False)
        self._visual_tick()
        if self.delay is not None and self.programme.preview:
            self._preview_ring.append((now, self.programme.preview))
        if self.gate and now - self._gate_check_at > 2:
            self._gate_check_at = now
            self._drop_revoked()            # expiry is enforced here even if the portal is unreachable
            self._name_connected()
        s = self.engine.state
        if s.output is Output.ON:
            v = self.by_channel.get(s.video_bus)
            booth_fault = bool(self.vj and s.video_bus == SMART_VJ and self.vj.unhealthy(now))
            if booth_fault:
                self.vj.latch_fault("Renderer heartbeat or flow failure")
            if v and s.video_bus != SAFE_VIDEO and (booth_fault or not v.last_video or now - v.last_video > self.STALE_VIDEO_S + v.stale_grace):
                self.submit(self._sup(Op.SELECT_VIDEO, STATION_LOOP if STATION_LOOP in self.by_channel else SAFE_VIDEO,
                                      f"video stale on {s.video_bus}"))
            a = self.by_channel.get(s.audio_bus)
            if a and s.audio_bus != SAFE_AUDIO and (not a.last_audio or now - a.last_audio > self.STALE_AUDIO_S + a.stale_grace):
                fb, why = self.audio_fallback, f"audio stale on {s.audio_bus}"
                st = self.by_channel.get(STATION_LOOP)
                # A recorded set that finished before its slot ended (Director, 16 Dec): the intermission bed and the
                # station voice until the next set, not silence. Only if the station loop is running with sound;
                # live inputs and anything else keep the safe fallback.
                if (isinstance(a, RecordedSource) and a.phase == "ended" and st is not None and st.has_audio
                        and st.last_audio and now - st.last_audio < self.STALE_AUDIO_S):
                    fb, why = STATION_LOOP, f"recorded set {s.audio_bus} ended before its slot: intermission bed"
                self.submit(self._sup(Op.SELECT_AUDIO, fb, why))
        self._check_signal(now)
        self._peak_tick()                   # before the running order's take, so a peak set's card is drawn red
        self._station_look_tick(now)
        self._card_repeat_tick()
        self._upnext_tick()
        self._timeline_tick()
        self._update_credit()
        self._sponsor_tick()
        self._next_tick()
        return True

    # -- visuals credit (Visual Programming addendum 06): the artist card names the VJ whose picture is on air
    def _vj_live_changed(self, now_: list, before: list) -> bool:
        """Who is in the booth's mix changed: logged, archived (playout logging, PB-3) and credited."""
        log.info("booth mix: %s (was %s)", ", ".join(now_) or "no guest", ", ".join(before) or "no guest")
        if self.archive is not None:
            self.archive.event({"event": "smart_vj:live", "source": SMART_VJ, "in_mix": now_, "before": before})
        self._update_credit()
        return False

    def _visual_credit_now(self) -> str | None:
        s = self.engine.state
        if s.output is Output.STOPPED_LATCHED:
            return None
        if self.vj is not None and s.video_bus == SMART_VJ:
            # The booth on air: the named guests whose live pictures are in its mix (clips are credited in metadata),
            # except the artist the audience hears, already on their card (a musician's own camera in the mix).
            with self.vj.booth.lock:
                names = [n for n in self.vj.booth.live_credits() if n != s.artist(s.audio_bus)]
            return " & ".join(names) if names else None
        visual = self.timeline.current("visual")
        name = None
        carried = visual and (s.video_bus == visual["source"] or
                              (visual["source"].startswith("visual:") and s.video_bus == VISUAL_PLAYER))
        if carried and visual.get("credit"):
            name = visual["credit"]
        else:
            v = self.sources.get(s.video_bus)
            if v is not None and v.kind == "live" and not v.has_audio:      # a picture-only VJ input
                name = s.artist(s.video_bus)
        return None if not name or name == s.artist(s.audio_bus) else name

    def _update_credit(self):
        s = self.engine.state
        key = (s.audio_bus, self._visual_credit_now())
        if key == self._credit_key:
            return
        before, self._credit_key = self._credit_key, key
        self.visual_credit = key[1]
        for sid in {before[0] if before else None, key[0]}:
            if sid in self.card_sources and s.artist(sid):
                self._draw_card(sid)

    # -- programme timeline (VJ scheduling addendum 05)
    def _sched(self, op, source=None, value=None, key=""):
        return self.submit(Command(op=op, origin=Origin.SCHEDULER, actor="timeline", idempotency_key=f"tl:{self._timeline_generation}:{key}:{op.value}",
                                   source=source, value=value, reason="programme timeline"))

    def _timeline_tick(self):
        s = self.engine.state
        if not self.timeline.slots or s.output is Output.STOPPED_LATCHED:
            return
        if s.mode is Mode.MANUAL:
            self.timeline.held = {"music": "engine in Manual", "visual": "engine in Manual"}
            return
        tl = self.timeline
        tl.held = {lane: why for lane, (key, why) in tl.refused.items() if tl.applied.get(lane) == key}
        music, visual = tl.current("music"), tl.current("visual")
        mkey = f"{music['id']}:{music['rev']}" if music else "none"
        if mkey != tl.applied["music"]:
            tl.confirmed["music"] = None
            tl.refused.pop("music", None); tl.held.pop("music", None)
            if music:
                src = music["source"]
                if src not in self.achannels:
                    tl.held["music"] = f"unknown sound source {src}"
                    tl.refused["music"] = (mkey, tl.held["music"])
                else:
                    if music.get("name") and src in self.card_sources and s.artist(src) != music["name"]:
                        self.submit(self._sup(Op.SET_ARTIST, src, "programme timeline", value=music["name"]))
                    ack = self._sched(Op.SELECT_AUDIO, src, key=mkey)
                    if ack.accepted and not ack.duplicate and self.engine.state.audio_bus == src:
                        tl.confirmed["music"] = mkey
                    if not ack.accepted:
                        tl.held["music"] = ack.reason
                        tl.refused["music"] = (mkey, ack.reason)
                    elif music.get("name") and f"card:{src}" in self.graphics and self.auto_card_s > 0:
                        gid = f"card:{src}"
                        self._card_muted = None
                        self.submit(self._sup(Op.GRAPHIC_ON, None, "artist card at the start of their slot", value=gid))
                        shown = time.monotonic()
                        self._auto_card = (gid, shown)
                        GLib.timeout_add_seconds(self.auto_card_s, self._auto_hide, gid, shown)
            tl.applied["music"] = mkey
        # Picture: the visual slot, or in a gap the music source's camera, else automatic visuals.
        msrc = music["source"] if music else None
        vkey = f"{visual['id']}:{visual['rev']}" if visual else f"gap:{mkey}"
        if vkey == tl.applied["visual"]:
            return
        if s.visual_mode is VisualMode.MANUAL and (not visual or visual["source"].startswith("visual:")):
            tl.held["visual"] = "visuals held in Manual by the operator"
            return
        tl.confirmed["visual"] = None
        tl.refused.pop("visual", None); tl.held.pop("visual", None)
        src = visual["source"] if visual else (msrc if msrc in self.vchannels else "visual:auto")
        if src == "visual:auto" or src.startswith("visual:collection:"):
            if src == "visual:auto":
                self._sched(Op.VISUAL_MODE, value="auto", key=vkey)
            else:
                self._sched(Op.VISUAL_COLLECTION, value=src.split(":", 2)[2], key=vkey)
                self._sched(Op.VISUAL_MODE, value="curated", key=vkey)
            ack = self._sched(Op.SELECT_VIDEO, VISUAL_PLAYER, key=vkey)
        elif src in self.vchannels:
            ack = self._sched(Op.SELECT_VIDEO, src, key=vkey)
        else:
            ack = None
            tl.held["visual"] = f"unknown picture source {src}"
            tl.refused["visual"] = (vkey, tl.held["visual"])
        if visual and ack is not None and ack.accepted and not ack.duplicate:
            current = self.engine.state
            expected = VISUAL_PLAYER if src == "visual:auto" or src.startswith("visual:collection:") else src
            mode_matches = (src != "visual:auto" or current.visual_mode is VisualMode.AUTO)
            if src.startswith("visual:collection:"):
                mode_matches = current.visual_mode is VisualMode.CURATED and current.visual_collection == src.split(":", 2)[2]
            if current.video_bus == expected and mode_matches:
                tl.confirmed["visual"] = vkey
        if ack is not None and not ack.accepted:
            tl.held["visual"] = ack.reason            # e.g. a killed input: never restored automatically
            tl.refused["visual"] = (vkey, ack.reason)
        tl.applied["visual"] = vkey

    # -- signal quality (spec 07): frozen picture, sustained silence, lost destination
    def _alert(self, key: str, on: bool, kind: str = "", level: str = "warning", message: str = ""):  # noqa: D401
        if on and key not in self.alerts:
            self.alerts[key] = {"kind": kind, "level": level, "message": message, "since": time.time()}
            log.warning("ALERT %s: %s", kind, message)
        elif on:
            a = self.alerts[key]
            a["message"] = message
            if LEVELS.get(level, 0) > LEVELS.get(a["level"], 0):     # an alert can rise (warning -> critical), never fall
                a["level"] = level
        elif not on and key in self.alerts:
            log.info("alert cleared: %s", self.alerts.pop(key)["message"])

    def _check_dead_air(self, now: float, live: bool) -> None:
        """Sustained silence on the programme. Quiet music is still sound; only near-silence counts, and it is never
        acted on automatically: it may be intentional. The station screens (Starting soon, the intermission loop, End)
        are silent by design: no alert while one carries the programme sound, and the count starts again when it
        leaves air, so a silent set after it still raises the alert (Director, 11 Dec, after the dry run)."""
        s = self.engine.state
        lv = self.programme.level_db
        on_station = s.audio_bus.startswith("station:")
        if on_station or (lv and max(lv) > self.DEAD_AIR_DB):
            self._sound_at = now
        silent_for = now - self._sound_at
        self._alert("dead_air", live and not on_station and s.audio_bus != SAFE_AUDIO and silent_for > self.DEAD_AIR_S,
                    "dead_air", "warning",
                    f"No sound on the programme for {silent_for:.0f} s from {label_of(self.sources.get(s.audio_bus), s)}. "
                    f"If this is not intentional, take another source.")

    def _check_signal(self, now: float):
        s = self.engine.state
        live = s.output is Output.ON
        # Frozen picture on a live input that is on air: frames arrive, the image does not change.
        src = self.sources.get(s.video_bus)
        if self._video_on_since[0] != s.video_bus:
            self._video_on_since = (s.video_bus, now)
        frozen = False
        if live and src is not None and src.kind == "live" and src.last_video and now - src.last_video < self.STALE_VIDEO_S:
            still_for = now - max(src.picture_changed, self._video_on_since[1])
            frozen = still_for > self.FROZEN_S
            if frozen:
                self._alert(f"frozen:{s.video_bus}", True, "frozen_picture", "critical",
                            f"{label_of(src, s)}: picture frozen for {still_for:.0f} s; picture moved to the fallback, sound kept")
                self.submit(self._sup(Op.SELECT_VIDEO, STATION_LOOP if STATION_LOOP in self.by_channel else SAFE_VIDEO,
                                      f"picture frozen on {s.video_bus}"))
        for key in [k for k in self.alerts if k.startswith("frozen:")]:
            sid = key.split(":", 1)[1]
            other = self.sources.get(sid)
            if other is None or (other.picture_changed and now - other.picture_changed < 2):
                self._alert(key, False)                  # moving again: cleared (the operator decides whether to retake)
        self._check_dead_air(now, live)
        for oid, r in self.relays.items():
            main = r is self.relay
            name = "the destination" if main and len(self.relays) == 1 else self.output_info[oid]["label"]
            # Destination connection given up.
            self._alert("output" if main else f"output:{oid}", r.state == "failed", "output_lost", "critical",
                        f"Not connected to {name}: {r.last_error}")
            # Uplink falling behind: data waiting to leave for more than 2 s, or old data already dropped recently.
            st_ = r.status()
            slow = bool(st_.get("backlog_s") and st_["backlog_s"] > 2.0)
            seen = getattr(self, "_seen_overruns", {})
            if r.overruns != seen.get(oid, 0):
                seen[oid] = r.overruns; self._seen_overruns = seen
                self._overrun_at = {**getattr(self, "_overrun_at", {}), oid: now}
            slow = slow or now - getattr(self, "_overrun_at", {}).get(oid, -1e9) < 60
            self._alert("uplink" if main else f"uplink:{oid}", slow, "uplink_slow", "warning",
                        f"The connection to {name} is falling behind ({st_.get('backlog_s') or 0:.1f} s waiting to send"
                        f"{'; some video was dropped' if r.overruns else ''}). Viewers may see buffering.")

    @staticmethod
    def _sup(op, source, reason, value=None):  # noqa: D401
        return Command(op=op, origin=Origin.SUPERVISOR, actor="automatic",
                       idempotency_key=f"sup-{uuid.uuid4()}", source=source, value=value, reason=reason)

    @staticmethod
    def _rate(samples) -> float | None:
        if len(samples) < 2 or samples[-1][0] == samples[0][0]:
            return None
        return (samples[-1][1] - samples[0][1]) / (samples[-1][0] - samples[0][0])

    def status(self) -> dict:
        now = time.monotonic()
        st = asdict(self.engine.state)
        st["killed_sources"] = sorted(st["killed_sources"])
        st["graphics"] = sorted(st["graphics"])
        st["artists"] = dict(st["artists"])
        st = {k: (v.value if hasattr(v, "value") else v) for k, v in st.items()}
        fps, cpu = self._rate(list(self._fps)), self._rate(list(self._cpu))
        return {
            "engine": st,
            "config": self.CONFIG,
            "speaker": ({**self.SPEAKER.status(), "muted": self.engine.state.output is Output.STOPPED_LATCHED}
                        if self.SPEAKER is not None else None),
            "vj_monitor": ({**self.VJMON.status(), "muted": self.engine.state.output is Output.STOPPED_LATCHED}
                           if self.VJMON is not None else None),
            "alignment": self.programme.align.status() if getattr(self.programme, "align", None) else None,
            "calibration": __import__("club66_engine.calibration", fromlist=["status"]).status(),   # None unless switched on
            "programme": {
                "uptime_s": round(now - self.programme.started, 1),
                "frames": self.programme.frames,
                "fps": round(fps, 1) if fps is not None else None,
                "picture_lag_s": self.programme.picture_lag(),
                "cpu_cores": round(cpu, 2) if cpu is not None else None,
                "cpu_count": os.cpu_count(),
                "audio_rms_db": self.programme.level_db,
                "loudness": {**self.programme.leveller.status(),
                             "measured_files": {ch: {"lufs": round(l, 1), "peak": round(p_, 1)} for ch, (l, p_) in self._loudness.items()}},
                "audio_peak_db": self.programme.peak_db,
                "destination": self.destination,
                "output": self.relay.status() if self.relay else None,
                "outputs": self.outputs_status(),
                "delay": ({"seconds": self.delay.delay_s, "held_s": self.delay.held_s(), "dumps": self.delay.dumps,
                           "last_dump": self.delay.last_dump} if self.delay else {"seconds": 0}),
            },
            # Live inputs also carry the engine's verdict (video_live, audio_live), so the console's "Signal lost"
            # agrees with the watchdog rather than a bare age (which passes 2 s for a moment after an SRT connect).
            "sources": {sid: {**s.health(now), **(self._received(s, now) if s.kind == "live" else {}),
                              "artist": self.engine.state.artist(sid), "has_video": s.has_video,
                              "has_audio": s.has_audio, "can_name": sid in self.card_sources} for sid, s in self.sources.items()},
            # Cards are listed only for inputs that have an artist name.
            "graphics": [{"id": g.gid, "label": g.label, "always_on": g.always_on, "kind": g.kind, "source": g.source,
                          # on, but stepping aside: the logo while Up next takes its corner
                          "hidden_by_upnext": g.gid == "bug" and "bug" in self.engine.state.graphics
                          and layer_shown("upnext", False, self.engine.state)}
                         for g in self.graphics.values() if g.kind != "card" or self.engine.state.artist(g.source)],
            "auto_card_s": self.auto_card_s if self.cards_ok else 0,
            "auto_card_every_s": self.auto_card_every_s if self.cards_ok else 0,
            "upnext": {"window_s": self.upnext_window_s, "every_s": self.upnext_every_s} if self.cards_ok else None,
            "visuals": self._visual_status(),
            "archive": self.archive.status() if self.archive else None,
            "alerts": [{"key": k, **v} for k, v in self.alerts.items()],
            "timeline": self.timeline.status(),
            "visual_credit": self.visual_credit,
            "sponsor": {"authorised": self.sponsor_auth, "on": self.engine.state.sponsor_campaign,
                        "suppressed": self.sponsor_suppressed},
            "card_style": self.card_style,
            "look": self._look_status(),
            "signal": self.signal_status(),
            "smart_vj": ({**self.vj.status(), "output_flash": {**self._out_flash.status(), "trips_recent": self._out_flash_trips[-5:]}}
                         if self.vj else None),
            "clean_picture": self.programme.clean,
            "transition_ms": self.programme.fade_ms,
            "next_set": {**(self._next_info() or {}), "manual": bool(self.next_override), "ready": self.programme.next_ready},
            "event_graphics": {"package": self.package, "card_label": self.card_label, "card_sub": self.card_sub,
                         "auto_card_s": self.auto_card_s,
                         "auto_card_every_s": self.auto_card_every_s, "recent": list(self.graphics_log)[:8]},
            "access": {"mode": "per-artist codes" if self.gate else "shared passphrase",
                       "portal": self.link.status() if self.link else None,
                       "connected": {k: v[:6] for k, v in self.gate.connected.items()} if self.gate else {},
                       "refused": dict(self.gate.rejections) if self.gate else {}},
        }

    def is_public(self) -> bool:
        """Viewers can see the programme now: a public destination (not a Twitch bandwidth test) is connected."""
        if not self.relays:
            return False
        return any(self.output_info[oid]["public"] and r.state == "connected" and oid not in self.outputs_off
                   for oid, r in self.relays.items())

    def outputs_status(self) -> list[dict]:
        return [{"id": oid, "label": self.output_info[oid]["label"], "main": r is self.relay,
                 "off": oid in self.outputs_off, **r.status()} for oid, r in self.relays.items()]

    def set_output(self, oid: str, on: bool, actor: str = "console") -> tuple[bool, str]:
        """One destination on or off on its own (the others keep going). Main loop only. Audited and remembered."""
        r = self.relays.get(oid)
        if r is None:
            return False, "no such destination"
        if on and self.engine.state.output is Output.STOPPED_LATCHED:
            return False, "all output is stopped: Resume first"
        if on:
            self.outputs_off.discard(oid)
            if r.state == "stopped":
                r.resume()
        else:
            self.outputs_off.add(oid)
            r.stop()
        if self.state_dir:
            try:
                tmp = self.state_dir / "outputs.json.tmp"
                tmp.write_text(json.dumps({oid: "off" if oid in self.outputs_off else "on" for oid in self.relays}))
                tmp.replace(self.state_dir / "outputs.json")
            except OSError as e:
                log.warning("could not record destination state: %s", e)
        self.audit.append({"at": time.time(), "op": "output_on" if on else "output_off", "origin": "operator", "actor": actor,
                           "source": oid, "value": None, "accepted": True, "reason": ""})
        log.warning("destination %s switched %s by %s", oid, "on" if on else "off", actor)
        return True, ""

    TRANSITIONS = (0, 600, 1000)     # the operator's choices: cut, or a dip through black of 0.6 s or 1 s

    def set_alignment(self, ms, actor: str = "console") -> tuple[bool, str]:
        """The music's alignment delay to the VJ on programme (VJA-03; staging). Only with the stage present, only
        while the output is on and a live VJ input is the programme picture; 0 releases it. Audited."""
        a = getattr(self.programme, "align", None)
        s = self.engine.state
        src = self.sources.get(s.video_bus)
        if a is None:
            ok, err = False, "alignment is not available in this engine (staging: CLUB66_VJ_ALIGN=1)"
        elif type(ms) is not int:
            ok, err = False, "ms must be a whole number"
        elif ms and s.output is not Output.ON:
            ok, err = False, "output is stopped"
        elif ms and not (src is not None and src.kind == "live" and not src.has_audio):
            ok, err = False, "the programme picture is not a guest VJ input"
        else:
            ok, err = a.set(ms, f"set by {actor}", on=s.video_bus if ms else None, audio=s.audio_bus if ms else None)
        # Every request audited, refusals included (independent review, 24 Dec).
        self.audit.append({"at": time.time(), "op": "align", "origin": "operator", "actor": actor, "source": s.video_bus if ms else None,
                           "value": ms if type(ms) is int else str(ms)[:20], "accepted": ok, "reason": err})
        return ok, err

    def set_transition(self, ms: int, actor: str = "console") -> bool:
        """Cut or dip for ordinary picture changes, chosen in Master Control (north-star review, 20 Dec: ATEM's CUT /
        AUTO with a rate). It applies from the next change: a fade in progress keeps the timing it started with, and
        emergency and protective changes always cut (Programme._switch_video). Remembered across restarts; audited."""
        if ms not in self.TRANSITIONS:
            return False
        self.programme.fade_ms = ms
        if self.state_dir:
            try:
                (self.state_dir / "transition-ms").write_text(str(ms))
            except OSError:
                pass
        self.audit.append({"at": time.time(), "op": "set_transition", "origin": "operator", "actor": actor, "source": None,
                           "value": ms, "accepted": True, "reason": ""})
        return True

    def visual_edit(self, op: str, asset: str | None, value, actor: str = "operator", reason: str = "") -> dict:
        """The operator's live loop programming (Master Control, Library): dwell, in/out of rotation, weight, undo.
        Runs on the main loop. Writes only rotation.json (visuals.Library.edit), so it can never change rights,
        approval or a flash check, and never makes an ineligible clip playable. Applies at once; audited and
        logged in the archive like any other show command. Raises Refused with the reason."""
        now = self.selector.now()
        if op == "undo":
            change = self.library.undo(actor, self.destination_id, now)
        else:
            change = self.library.edit(op, asset, value, actor, reason, self.destination_id, now)
        if change.get("unchanged"):
            return change
        s = self.engine.state
        rec = {"op": "visual_" + ("undo" if op == "undo" else change["op"]), "asset": change["asset"],
               "before": change["before"], "after": change["after"], "n": change["n"], "undo_of": change.get("undo_of")}
        self.audit.append({"at": time.time(), "origin": "operator", "actor": actor, "source": None,
                           "value": rec["after"], "accepted": True, "reason": "", "why": change.get("reason", ""), **rec})
        del self.audit[:-500]
        if self.archive is not None and self.archive.on:
            self.archive.event({"event": "visual_library", "actor": actor, "reason": change.get("reason", ""), **rec})
        log.info("visual library: %s %s %s -> %s by %s%s", rec["op"], change["asset"] or "", change["before"],
                 change["after"], actor, f" ({change['reason']})" if change.get("reason") else "")
        # A clip taken out while queued next comes off the queue now, so Master Control never shows a next clip
        # that will not play; the next one is chosen at the change.
        a = self.library.assets.get(change["asset"] or "")
        if a is not None and a.out and s.visual_next == a.id:
            self.submit(self._sup(Op.VISUAL_BLOCK, None, "taken out of rotation by the operator", value=a.id))
        if change["op"] == "cameras":
            self._revalidate_on_air()        # the camera switch: a camera picture on air or queued comes off now
        return change

    def set_clean(self, on: bool, actor: str = "console") -> None:
        self.programme.clean = bool(on)
        self.programme.apply(self.engine.state)
        self._revalidate_on_air()            # a camera picture whose credit is now hidden comes off at once
        if self.state_dir:
            try:
                flag = self.state_dir / "clean-picture"
                flag.touch() if on else flag.unlink(missing_ok=True)
            except OSError:
                pass
        self.graphics_log.appendleft({"at": time.time(), "what": "clean picture on" if on else "overlays back", "by": actor})
        self.audit.append({"at": time.time(), "op": "clean_picture", "origin": "operator", "actor": actor, "source": None,
                           "value": bool(on), "accepted": True, "reason": ""})

    def signal_status(self) -> dict | None:
        if self.signal is None:
            return None
        from .signal import LABELS
        f = self.signal.field
        return {"palette": f.palette, "palettes": LABELS, "intensity": f.intensity, "speed": f.speed,
                "custom": ["#%02x%02x%02x" % c for c in f.custom[1:]] if f.custom else None,
                "envelope": round(self.signal.env.value, 2), "render_ms": round(self.signal.render_ms, 1)}

    def set_signal(self, body: dict) -> tuple[bool, str]:
        from .signal import PALETTES
        if self.signal is None:
            return False, "no visualizer"
        f = self.signal.field
        try:
            if "colors" in body:
                from .signal import custom_palette
                f.custom = custom_palette(body["colors"])
                f.palette = "custom"
            if "palette" in body:
                if body["palette"] not in PALETTES and not (body["palette"] == "custom" and f.custom):
                    return False, "unknown palette"
                f.palette = body["palette"]
            if "intensity" in body:
                f.intensity = max(0.0, min(1.0, float(body["intensity"])))
            if "speed" in body:
                f.speed = max(0.0, min(2.0, float(body["speed"])))      # 0 = still (reduced motion)
        except (TypeError, ValueError) as e:
            return False, str(e) if str(e) in ("three colours", "colours as #rrggbb") else "bad value"
        if self.state_dir:
            try:
                (self.state_dir / "signal.json").write_text(json.dumps({"palette": f.palette, "intensity": f.intensity, "speed": f.speed,
                                                                        "custom": f.custom}))
            except OSError:
                pass
        self.audit.append({"at": time.time(), "op": "signal", "origin": "operator", "actor": "console", "source": SIGNAL,
                           "value": {"palette": f.palette, "intensity": f.intensity, "speed": f.speed}, "accepted": True, "reason": ""})
        return True, ""

    def _visual_status(self) -> dict:
        s = self.engine.state
        lib = self.library
        def info(aid):
            a = lib.assets.get(aid or "")
            return a.public() if a else None
        playing = self.player.asset is not None and self.player.pipeline is not None
        return {
            "destination_id": self.destination_id,
            "library_error": lib.error,
            "dwell_s": lib.dwell_s,
            "cameras": "on" if lib.cameras_on else "off",
            "camera_credit": ({"asset": self.programme.camcap_for, "lines": list(self._camcap_key[1:3])}
                              if self.programme.camcap_for and self._camcap_key and self._camcap_key[0] == self.programme.camcap_for
                              else None),
            "current": info(s.visual_current),
            "next": info(s.visual_next),
            "elapsed_s": round(time.monotonic() - self.player.started_at, 1) if playing else None,
            "killed": VISUAL_PLAYER in s.killed_sources,
            "collections": [{"id": cid, "label": c["label"], "items": len(c["items"]), "shuffle": c["shuffle"]}
                            for cid, c in lib.collections.items()],
            "default_collection": lib.default_collection,
            # Every clip with its readiness, so the operator sees why something cannot play, and its rotation settings.
            "assets": [self._asset_row(aid, a) for aid, a in sorted(lib.assets.items())],
            "log": list(self.visual_log)[-12:],
            "dwell_set_by": lib.dwell_set_by,
            "flash_policy": lib.flash_policy,
            "dwell_steps": list(DWELL_STEPS),
            "weights": list(WEIGHTS),
            "rotation_error": lib.rotation_error,
            "undo": lib.undoable() and next((c for c in reversed(lib.changes(200)) if c["n"] == lib.undoable()["n"]), None),
            "changes": lib.changes(12),
            "airtime_since": self._air_since,
        }

    def still(self, aid: str) -> bytes | None:
        """A still of a library clip for the library view, made once from the verified file (middle frame, 320 px,
        at lowest CPU priority, one at a time) and kept beside the library under its checksum, so a replaced file
        gets a new still. Stays on the server with the clips; served only on the control port."""
        a = self.library.assets.get(aid)
        if a is None or not a.ready or not a.sha256 or not self.library.path:
            return None
        out = self.library.path.parent / "previews" / f"still-{a.sha256[:16]}.jpg"
        with self._still_lock:
            if not out.exists():
                import subprocess
                tmp = out.with_name(out.stem + ".tmp.jpg")
                try:
                    out.parent.mkdir(exist_ok=True)
                    subprocess.run(["nice", "-n", "19", "ffmpeg", "-v", "error", "-y", "-threads", "1",
                                    "-ss", f"{max(0.0, a.duration_s / 2):.2f}", "-i", str(a.path), "-frames:v", "1",
                                    "-vf", "scale=320:-2", str(tmp)], capture_output=True, timeout=20)
                    if tmp.exists() and tmp.stat().st_size:
                        os.replace(tmp, out)
                except (OSError, subprocess.SubprocessError) as e:
                    log.warning("still for %s not made: %s", aid, e)
            try:
                return out.read_bytes()
            except OSError:
                return None

    INTAKE_TIMEOUT_S = 1800

    def _intake_recover(self):
        """After a restart: an upload that was being received or checked is not resumed (it could be half there);
        it is marked so Master Control says to send it again, and its file is removed."""
        if not self._intake_dir or not self._intake_dir.exists():
            return
        for f in self._intake_dir.glob("*.part"):
            f.unlink(missing_ok=True)
        for j in self._intake_dir.glob("*.json"):
            try:
                d = json.loads(j.read_text())
            except (OSError, ValueError):
                continue
            if d.get("state") in ("queued", "running"):
                d.update(state="failed", step="interrupted by an engine restart: upload it again")
                j.write_text(json.dumps(d))
                j.with_suffix(".upload").unlink(missing_ok=True)

    def _intake_loop(self):
        import subprocess
        while True:
            job = self._intake_q.get()
            try:
                r = subprocess.run(["nice", "-n", "19", sys.executable, "-m", "club66_engine.acquire", "upload",
                                    "--library", str(self.library.path), "--job", str(job)],
                                   cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
                                   timeout=self.INTAKE_TIMEOUT_S, env={**os.environ, "C66_FFMPEG_THREADS": "2"})
                if r.returncode:
                    raise RuntimeError((r.stderr or r.stdout).strip()[-200:])
            except Exception as e:      # the job must end in a state the operator can see, whatever happened
                log.warning("upload %s failed: %s", job.name, e)
                try:
                    d = json.loads(job.read_text())
                    if d.get("state") in ("queued", "running"):
                        d.update(state="failed", step=f"could not be checked: {str(e)[:160]}")
                        job.write_text(json.dumps(d))
                except (OSError, ValueError):
                    pass
                job.with_suffix(".upload").unlink(missing_ok=True)
            try:
                d = json.loads(job.read_text())
                self.audit.append({"at": time.time(), "op": "visual_upload", "origin": "operator", "actor": d.get("actor", "operator"),
                                   "source": None, "value": d.get("asset") or d.get("name"), "accepted": d.get("state") in ("review", "unsafe", "duplicate"),
                                   "reason": d.get("step", "") if d.get("state") in ("refused", "failed") else "", "why": d.get("step", "")})
            except (OSError, ValueError):
                pass

    def intake_receive(self, rfile, length: int, name: str, meta: dict, actor: str) -> tuple[int, dict]:
        """Store an uploaded loop in quarantine and queue it for admission. Checks the details and the room on disk
        before reading the file, and stops reading at the declared length."""
        from .acquire import UPLOAD_MAX_BYTES, VIDEO_EXT, Refused as AcqRefused, check_upload_meta
        if not self._intake_dir:
            return 409, {"error": "no visual library"}
        try:
            check_upload_meta(meta)
        except AcqRefused as e:
            return 422, {"error": str(e)}
        if Path(name).suffix.lower() not in VIDEO_EXT:
            return 422, {"error": "send a video file (.mp4, .mov, .m4v, .webm, .mkv)"}
        if not 0 < length <= UPLOAD_MAX_BYTES:
            return 413, {"error": f"a loop file can be at most {UPLOAD_MAX_BYTES // 1024 ** 3} GB"}
        self._intake_dir.mkdir(exist_ok=True)
        free = shutil.disk_usage(self._intake_dir).free
        if free < 3 * length + 5 * 1024 ** 3:
            return 507, {"error": f"not enough room on the server ({free // 1024 ** 3} GB free)"}
        jid = time.strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
        part = self._intake_dir / f"{jid}.part"
        got = 0
        with part.open("wb") as f:
            while got < length:
                chunk = rfile.read(min(1 << 20, length - got))
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
        if got != length:
            part.unlink(missing_ok=True)
            return 400, {"error": "the upload was cut off: send it again"}
        os.replace(part, part.with_suffix(".upload"))
        job = self._intake_dir / f"{jid}.json"
        dests = sorted({*self.destination_id.split("+"), "recording"} - {""})
        job.write_text(json.dumps({"id": jid, "name": Path(name).name[:120], "bytes": got, "meta": meta, "actor": actor,
                                   "destinations": dests, "flash_policy": self.flash_policy, "state": "queued", "step": "waiting to be checked",
                                   "received": datetime.now().astimezone().isoformat(timespec="seconds")}))
        self._intake_q.put(job)
        return 202, {"ok": True, "job": jid}

    def intake_jobs(self, n: int = 12) -> list[dict]:
        if not self._intake_dir or not self._intake_dir.exists():
            return []
        out = []
        for j in sorted(self._intake_dir.glob("*.json"))[-n:]:
            try:
                d = json.loads(j.read_text())
            except (OSError, ValueError):
                continue
            out.append({k: d.get(k) for k in ("id", "name", "bytes", "state", "step", "asset", "seamless", "flashing", "received", "actor")})
        return out

    def _asset_row(self, aid, a) -> dict:
        return {"id": aid, "title": a.title, "credit": a.credit, "blocked": self._ineligible(aid),
                "out": a.out, "weight": a.weight, "duration_s": a.duration_s, "source": a.source,
                "licence": a.licence, "flash": a.flash_check, "flash_safe": a.photosensitive_safe, "flashing": a.flashing,
                "expires": a.expires.isoformat() if a.expires else None,
                "on_air_s": round(self._airtime.get(aid, 0.0)), "last_on_air": self._last_on_air.get(aid)}

    def run(self, port: int):
        for s in self.sources.values():
            if s.sid == SMART_VJ and s.sid in self.engine.state.killed_sources:
                continue
            s.start()
        self.programme.start()
        self._sync()
        for oid, r in self.relays.items():
            if self.engine.state.output is Output.STOPPED_LATCHED or oid in self.outputs_off:
                r.state = "stopped"            # latched stop survives restarts: no connection until RESUME / on
            else:
                GLib.idle_add(r.start)
        if self.SPEAKER is not None:
            self.SPEAKER.start()
        if self.VJMON is not None:
            self.VJMON.start()
            # Windows end by the engine's own clock too, portal reply or not (independent review, 24 Dec): off the
            # main loop, at most one check at a time (VjMonitorFeed.enforce).
            GLib.timeout_add_seconds(5, lambda: (threading.Thread(target=self.VJMON.enforce, daemon=True).start(), True)[1])
        if self.signal is not None and os.environ.get("CLUB66_SIGNAL_DRIVER", "1") != "0":
            self.signal.start()
        if self.vj is not None:
            if self.engine.state.output is Output.STOPPED_LATCHED or SMART_VJ in self.engine.state.killed_sources:
                self.vj.booth.invalidate("Engine safety latch", black=True)
            self.vj.start()
        if self.state_dir and (self.state_dir / "clean-picture").exists():
            self.programme.clean = True
            self.programme.apply(self.engine.state)
        try:   # the operator's transition choice outlives a restart; the start-up setting is only the first default
            saved = int((self.state_dir / "transition-ms").read_text()) if self.state_dir else None
            if saved in self.TRANSITIONS:
                self.programme.fade_ms = saved
        except (OSError, ValueError):
            pass
        GLib.idle_add(self._load_artists)
        GLib.idle_add(self._load_package)
        if self.archive is not None and self.state_dir and (self.state_dir / "archive-on").exists():
            log.warning("archive was on before this restart: recording again to a new file")
            self.set_archive(True)
        if self.link:
            self.link.start()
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
            if self.vj is not None:
                self.vj.stop()
            self.programme.stop()
            if isinstance(self.out, FileOutput):
                self.out.close()
            if self.archive is not None and self.archive.on:
                self.archive.stop()         # the flag in state_dir stays: a restart resumes recording
            if self.delay is not None:
                self.delay.stop()
            for s in self.sources.values():
                s.stop()
        if self.fatal:
            sys.exit(1)

    def set_archive(self, on: bool) -> dict:
        if self.archive is None:
            return {"ok": False, "error": "no archive folder is set (CLUB66_ARCHIVE_DIR)"}
        if on:
            path = self.archive.start()
            s = self.engine.state
            self.archive.event({"event": "state", "audio": s.audio_bus, "video": s.video_bus, "artist": s.artist(s.audio_bus),
                                "video_artist": s.artist(s.video_bus), "visual": s.visual_current,
                                "stopped": s.output is Output.STOPPED_LATCHED})
            log.info("archive on: %s", path)
        else:
            self.archive.stop()
            log.info("archive off")
        if self.state_dir:
            flag = self.state_dir / "archive-on"
            try:
                flag.touch() if on else flag.unlink(missing_ok=True)
            except OSError:
                pass
        return {"ok": True, **self.archive.status()}

    def shutdown(self):
        GLib.idle_add(self._loop.quit)


def _handler(worker: Worker):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body):
            data = json.dumps(body).encode()
            self._raw(code, data, "application/json")

        def _raw(self, code, data: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self) -> bool:
            return self.headers.get("Authorization") == f"Bearer {worker.operator_token}"

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if path == "/state":
                return self._send(200, worker.status())
            if path == "/audit":
                return self._send(200, worker.audit[-200:])
            if path in ("/", "/console"):
                # The control port listens on 127.0.0.1 only: whoever can load this page is on the
                # server or came through an authenticated SSH tunnel, so the page carries the token.
                boot = json.dumps({"token": worker.operator_token})
                html = CONSOLE_HTML.read_text().replace("__C66_BOOT__", boot)
                return self._raw(200, html.encode(), "text/html; charset=utf-8")
            if path == "/visual-booth" and worker.vj is not None:
                # Same private loopback / authenticated SSH trust boundary as Master Control.
                boot = json.dumps({"token": worker.operator_token}).replace("<", "\\u003c")
                html = (Path(__file__).resolve().parent / "vj_engine.html").read_text().replace("__C66_BOOT__", boot)
                return self._raw(200, html.encode(), "text/html; charset=utf-8")
            if path.startswith("/vj/source/") and path.endswith(".jpg") and worker.vj is not None:
                jpg = worker.vj.source_jpeg(urllib.parse.unquote(path[len("/vj/source/"):-len(".jpg")]))
                return self._raw(200, jpg, "image/jpeg") if jpg is not None else self._send(503, {"error":"thumbnail unavailable"})
            if path in ("/vj/preview.jpg", "/vj/composite.jpg") and worker.vj is not None:
                jpg = worker.vj.jpeg("preview" if "preview" in path else "programme")
                return self._raw(200, jpg, "image/jpeg") if jpg is not None else self._send(503, {"error":"preview busy"})
            if path == "/multiview":
                # Second screen: view only (no controls, no token), same confirmed state and pictures as the console.
                return self._raw(200, (Path(__file__).resolve().parent / "multiview.html").read_bytes(), "text/html; charset=utf-8")
            if path == "/preview-delayed.jpg":
                # Post-delay monitor: the programme as viewers receive it now (dumped spans show the slate).
                if worker.delay is None:
                    return self._send(404, {"error": "no safety delay"})
                target = time.monotonic() - worker.delay.delay_s
                frames = [f for f in list(worker._preview_ring) if f[0] <= target]
                if not frames:
                    return self._send(404, {"error": "nothing sent yet"})
                at, jpg = frames[-1]
                if worker.delay.was_replaced(at) and worker.sources["safe"].thumb:
                    jpg = worker.sources["safe"].thumb
                return self._raw(200, jpg, "image/jpeg")
            if path == "/preview.jpg":
                jpg = worker.programme.preview
                return self._raw(200, jpg, "image/jpeg") if jpg else self._send(404, {"error": "no preview yet"})
            if path == "/preview-bus.jpg":
                # The preview bus: the input on preview at 15 fps (its 2 fps thumbnail until the branch delivers).
                src = worker.sources.get(worker.engine.state.preview or "")
                jpg = src and (src.pv or src.thumb)
                return self._raw(200, jpg, "image/jpeg") if jpg else self._send(404, {"error": "nothing on preview"})
            if path.startswith("/thumb/"):
                src = worker.sources.get(urllib.parse.unquote(path[len("/thumb/"):]))
                if src and src.thumb:
                    return self._raw(200, src.thumb, "image/jpeg")
                return self._send(404, {"error": "no thumbnail"})
            if path == "/visuals/intake":
                return self._send(200, {"jobs": worker.intake_jobs()})
            if path == "/visuals/review":
                # Acquired clips awaiting review, with what an operator needs to decide (Remote Visual Sources 06).
                lib = worker.library.path
                if not lib or not lib.exists():
                    return self._send(200, {"candidates": [], "sources": []})
                from .acquire import Manifest, status as acq_status
                man = Manifest(lib)
                items = [{"id": aid, "title": a.get("title"), "creator": a.get("creator"), "credit": a.get("credit"),
                          "duration_s": a.get("duration_s"), "descriptors": a.get("descriptors", []),
                          "photosensitive_safe": a.get("photosensitive_safe"), "photosensitive_check": a.get("photosensitive_check"),
                          "approvable": approvable(a, worker.flash_policy),
                          "evidence": (a.get("rights") or {}).get("evidence"), "sha256": a.get("sha256"),
                          "provenance": a.get("provenance"), "approved": a.get("approved"), "rejected": a.get("rejected", False),
                          "cached": a.get("cached", True),
                          # Camera captures: where and when, whether it can still air, and the whole-capture contact sheet.
                          "camera": a.get("camera"), "superseded": a.get("superseded", False),
                          "camera_problem": (worker.library.assets[aid].camera_problem(worker.selector.now())
                                             if aid in worker.library.assets and a.get("camera") else None),
                          "sheet": bool(a.get("camera")) and (lib.parent / "previews" / f"{aid}-sheet.jpg").exists()}
                         for aid, a in man.acquired().items()]
                return self._send(200, {"candidates": items, "sources": _acq_sources(acq_status, lib),
                                        "cameras": "on" if worker.library.cameras_on else "off"})

            if path.startswith("/visuals/camera-clip/") and worker.library.path:
                # A camera capture awaiting review, whole, for Master Control's player (approval needs it played through).
                aid = urllib.parse.unquote(path[len("/visuals/camera-clip/"):]).removesuffix(".mp4")
                a = worker.library.assets.get(aid)
                if a is not None and a.camera is not None and re.fullmatch(r"[a-z0-9-]{1,90}", aid) and a.path.exists():
                    return self._raw(200, a.path.read_bytes(), "video/mp4")
                return self._send(404, {"error": "no camera capture"})
            if path.startswith("/visuals/preview/") and worker.library.path:
                aid = urllib.parse.unquote(path[len("/visuals/preview/"):]).removesuffix(".jpg")
                f = worker.library.path.parent / "previews" / f"{aid}.jpg"
                if re.fullmatch(r"[a-z0-9-]{1,90}", aid) and f.exists():
                    return self._raw(200, f.read_bytes(), "image/jpeg")
                jpg = worker.still(aid)          # any other library clip: a still made from its verified file
                return self._raw(200, jpg, "image/jpeg") if jpg else self._send(404, {"error": "no preview"})
            if path == "/logo.png" and worker.assets and (worker.assets / "logo.png").exists():
                return self._raw(200, (worker.assets / "logo.png").read_bytes(), "image/png")
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path == "/vj/command":
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                if worker.vj is None:
                    return self._send(404, {"error": "Smart VJ not enabled"})
                body = {}
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                    if not 0 < n <= 12000:
                        raise ValueError("invalid body size")
                    parsed = json.loads(self.rfile.read(n))
                    if not isinstance(parsed, dict):
                        raise ValueError("object required")
                    body = parsed
                    malformed = None
                except (ValueError, TypeError, OverflowError) as e:
                    malformed = str(e)[:180]
                with worker.lock:
                    st = worker.engine.state
                    def allowed(op):
                        if op in ("take", "reset_black") and (st.output is Output.STOPPED_LATCHED or SMART_VJ in st.killed_sources):
                            return "engine safety latch: resume or reauthorize first"
                        return None
                    if malformed is None:
                        code, result = worker.vj.execute(body,allowed)
                    else:
                        current = worker.vj.status()
                        code, result = 400, {"accepted":False,"duplicate":False,"error":malformed,
                                             "state":current,"revision_before":current["revision"],
                                             "revision_after":current["revision"]}
                    # Never log tokens or raw request bodies; bounded audit is shared with Master Control.
                    op = str(body.get("op","invalid"))[:40]
                    request_id = body.get("request_id")
                    # Who sent it: the booth page (its own buttons and MIDI) or the OSC bridge (desktop review, 26 Dec:
                    # an OSC take could not be told from one made on the screen). A label only; the token is the gate.
                    actor = {"osc":"OSC bridge","midi":"console (MIDI)"}.get(body.get("via"),"console")
                    entry = {"at":time.time(),"op":"smart_vj:"+op,"origin":"operator","actor":actor,
                             "source":SMART_VJ,"accepted":result["accepted"],"reason":result["error"],
                             "duplicate":result["duplicate"],"request_id":request_id[:96] if isinstance(request_id,str) else None,
                             "version_before":st.version,"version_after":worker.engine.state.version,
                             "booth_revision_before":result["revision_before"],"booth_revision_after":result["revision_after"]}
                    worker.audit.append(entry)
                    del worker.audit[:-500]
                    if result["accepted"] and not result["duplicate"] and worker.archive is not None and worker.archive.on:
                        worker.archive.event({"event":"smart_vj:"+op,"source":SMART_VJ,
                                              "booth_revision":result["revision_after"],"audio":st.audio_bus,"video":st.video_bus})
                return self._send(code,result)
            if self.path == "/shutdown":
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                worker.shutdown()
                return self._send(200, {"ok": True})
            if self.path == "/visuals/review":
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                except ValueError:
                    return self._send(400, {"error": "bad request"})
                from .acquire import review
                seen = body.get("seen_sha256")
                ok = bool(worker.library.path) and review(worker.library.path, str(body.get("id", "")),
                                                         str(body.get("decision", "")), str(body.get("actor", "operator"))[:60],
                                                         seen_sha256=str(seen)[:64] if seen else None, via="console")
                return self._send(200 if ok else 409, {"ok": ok, **({} if ok else {"error": "not changed: a camera capture is "
                                                       "approved only after playing all of it here"})})
            if self.path == "/output/dump":
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                if worker.delay is None:
                    return self._send(409, {"error": "no safety delay is set"})
                r = worker.delay.dump()
                log.warning("safety delay: operator dumped %.1f s of held programme", r["replaced_s"])
                if worker.archive is not None:
                    worker.archive.event({"event": "dump", "replaced_s": r["replaced_s"]})
                worker.audit.append({"at": time.time(), "op": "dump_delay", "origin": "operator", "actor": "console",
                                     "source": None, "value": f"{r['replaced_s']} s", "accepted": True, "reason": "",
                                     "why": "", "version_before": worker.engine.state.version,
                                     "version_after": worker.engine.state.version})
                return self._send(200, {"ok": True, **r})
            if self.path in ("/archive/start", "/archive/stop"):
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                done, res = threading.Event(), {}
                GLib.idle_add(lambda: (res.update(worker.set_archive(self.path == "/archive/start")), done.set(), False)[2])
                done.wait(5)
                return self._send(200 if res.get("ok") else 409, res)
            if self.path in ("/sponsor/suppress", "/sponsor/resume"):
                # One-action suppress for the partner credit; latched until an operator resumes it.
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                suppress = self.path.endswith("suppress")
                def go():
                    worker.sponsor_suppressed = suppress
                    worker.graphics_log.appendleft({"at": time.time(), "by": "operator",
                                                    "what": "partner credit suppressed" if suppress else "partner credit resumed"})
                    worker._sponsor_tick()
                    return False
                GLib.idle_add(go)
                return self._send(200, {"ok": True, "suppressed": suppress})
            if self.path == "/output/reconnect":
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                if worker.relay is None:
                    return self._send(409, {"error": "output is not a network destination"})
                done = threading.Event()
                result = {}
                def go():
                    result["ok"] = worker.relay.reconnect()
                    done.set()
                    return False
                GLib.idle_add(go)
                done.wait(5)
                return self._send(200 if result.get("ok") else 409,
                                  {"ok": bool(result.get("ok")), "output": worker.relay.status()})
            if self.path == "/visuals/intake":
                # A loop file from Master Control: body = the file; X-C66-Name = its name; X-C66-Meta = base64url JSON
                # of its details (source, creator, licence, source_url, expires, uses, tags, title).
                if not self._authorized():
                    self.close_connection = True
                    return self._send(401, {"error": "unauthorized"})
                import base64
                try:
                    meta = json.loads(base64.urlsafe_b64decode(self.headers.get("X-C66-Meta", "") + "=="))
                    length = int(self.headers.get("Content-Length", 0))
                except (ValueError, TypeError):
                    self.close_connection = True
                    return self._send(400, {"error": "bad request"})
                code, body = worker.intake_receive(self.rfile, length, urllib.parse.unquote(self.headers.get("X-C66-Name", "upload.mp4")),
                                                   meta if isinstance(meta, dict) else {}, "Master Control")
                if code != 202:
                    self.close_connection = True      # the body was not read: do not reuse this connection
                return self._send(code, body)
            if self.path == "/visuals/library":
                # Live loop programming from Master Control: {"op": "dwell"|"rotation"|"weight"|"undo", "id", "value",
                # "reason", "actor"}. Applied on the main loop, between visual ticks.
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    return self._send(400, {"error": "bad request"})
                done, res = threading.Event(), {}
                def go():
                    try:
                        aid = body.get("id")
                        res["change"] = worker.visual_edit(str(body.get("op", "")), None if aid is None else str(aid)[:200],
                                                           body.get("value"),
                                                           str(body.get("actor") or "operator")[:60], str(body.get("reason") or "")[:200])
                    except Refused as e:
                        res["error"] = str(e)
                    except (OSError, ValueError, TypeError) as e:
                        log.exception("visual library edit failed")
                        res["error"] = f"not saved: {e}"
                    done.set()
                    return False
                GLib.idle_add(go)
                if not done.wait(5):
                    return self._send(503, {"ok": False, "error": "engine busy: not confirmed, check the library view"})
                if "error" in res:
                    return self._send(409, {"ok": False, "error": res["error"]})
                return self._send(200, {"ok": True, "change": res["change"]})
            if self.path == "/visuals/signal":
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                except ValueError:
                    return self._send(400, {"error": "bad json"})
                ok, err = worker.set_signal(body if isinstance(body, dict) else {})
                return self._send(200 if ok else 400, {"ok": ok, "error": err or None, "signal": worker.signal_status()})
            if self.path == "/graphics/clean":
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                try:
                    on = bool(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}").get("on"))
                except (ValueError, AttributeError):
                    return self._send(400, {"error": "bad json"})
                done = threading.Event()
                GLib.idle_add(lambda: (worker.set_clean(on), done.set(), False)[2])
                done.wait(5)
                return self._send(200, {"ok": True, "clean_picture": worker.programme.clean})
            if self.path == "/programme/align":
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                try:
                    ms = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}").get("ms")
                except (ValueError, AttributeError):
                    return self._send(400, {"error": "bad json"})
                # A refusal for "busy" is final: once answered, the queued change is cancelled, never applied later
                # (independent review, 24 Dec).
                done, res, gate = threading.Event(), [], {"state": "pending", "lock": threading.Lock()}
                def go():
                    with gate["lock"]:
                        if gate["state"] != "pending":
                            return False
                        gate["state"] = "running"
                    res.append(worker.set_alignment(ms)); done.set()
                    return False
                GLib.idle_add(go)
                if not done.wait(5):
                    with gate["lock"]:
                        cancelled = gate["state"] == "pending"
                        if cancelled:
                            gate["state"] = "cancelled"
                    if not cancelled:
                        done.wait(5)                      # it had started: report what it did
                ok, err = res[0] if res else (False, "engine busy: not changed")
                return self._send(200 if ok else 400, {"ok": ok, "error": err,
                                                       "alignment": worker.programme.align.status() if worker.programme.align else None})
            if self.path == "/programme/transition":
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                try:
                    ms = int(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}").get("ms"))
                except (ValueError, AttributeError, TypeError):
                    return self._send(400, {"error": "bad json"})
                done, ok = threading.Event(), []
                GLib.idle_add(lambda: (ok.append(worker.set_transition(ms)), done.set(), False)[2])
                done.wait(5)
                if not (ok and ok[0]):
                    return self._send(400, {"error": f"transition must be one of {list(worker.TRANSITIONS)} ms"})
                return self._send(200, {"ok": True, "transition_ms": worker.programme.fade_ms})
            if self.path in ("/graphics/style", "/graphics/next", "/graphics/peak"):
                # On-air look, red for the last N sets, or the operator's own "Next set" name (empty = follow the
                # running order). Audited.
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                except ValueError:
                    return self._send(400, {"error": "bad json"})
                done, result = threading.Event(), {}
                def go():
                    try:
                        if self.path == "/graphics/style":
                            result["ok"], result["error"] = worker.set_card_style(str(body.get("style", "")))
                        elif self.path == "/graphics/peak":
                            result["ok"], result["error"] = worker.set_peak(body.get("last_sets"))
                        else:
                            nm = " ".join(str(body.get("name") or "").split())[:60]
                            if re.search(r"[<>]", nm):
                                result["ok"], result["error"] = False, "no < or > in names"
                            else:
                                worker.next_override = {"name": nm, "at": None} if nm else None
                                worker._next_tick()
                                worker.audit.append({"at": time.time(), "op": "next_set", "origin": "operator", "actor": "console",
                                                     "source": None, "value": nm or None, "accepted": True, "reason": ""})
                                result["ok"], result["error"] = True, ""
                    finally:
                        done.set()
                    return False
                GLib.idle_add(go)
                done.wait(5)
                return self._send(200 if result.get("ok") else 400, {"ok": bool(result.get("ok")), "error": result.get("error") or None,
                                                                      "style": worker.card_style, "look": worker._look_status(),
                                                                      "next_set": worker._next_info()})
            m_ = re.fullmatch(r"/outputs/([a-z0-9-]{1,32})/(on|off|reconnect)", self.path)
            if m_:
                # One destination on its own: switch on, off (remembered across restarts) or reconnect now.
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                oid, action = m_.groups()
                done, result = threading.Event(), {}
                def go():
                    try:
                        if action == "reconnect":
                            r = worker.relays.get(oid)
                            result["ok"], result["error"] = (r.reconnect(), "destination is off or stopped") if r else (False, "no such destination")
                        else:
                            result["ok"], result["error"] = worker.set_output(oid, action == "on")
                    finally:
                        done.set()
                    return False
                GLib.idle_add(go)
                done.wait(5)
                return self._send(200 if result.get("ok") else 409,
                                  {"ok": bool(result.get("ok")), "error": result.get("error") or None, "outputs": worker.outputs_status()})
            if self.path.startswith("/source/") and self.path.endswith("/cue"):
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                sid = urllib.parse.unquote(self.path[len("/source/"):-len("/cue")])
                src = worker.sources.get(sid)
                if not isinstance(src, RecordedSource):
                    return self._send(404, {"error": "not a recorded set"})
                st = worker.engine.state
                if sid in (st.audio_bus, st.video_bus):
                    return self._send(409, {"error": "on air: take something else first"})
                GLib.idle_add(lambda: (src.cue(), False)[1])
                return self._send(200, {"ok": True})
            if self.path.startswith("/source/") and self.path.endswith("/trim"):
                # Operator level trim for one input, on top of the automatic levelling (-12..+12 dB). Audited.
                if not self._authorized():
                    return self._send(401, {"error": "unauthorized"})
                sid = urllib.parse.unquote(self.path[len("/source/"):-len("/trim")])
                src = worker.sources.get(sid)
                if src is None or not src.has_audio:
                    return self._send(404, {"error": "no such sound input"})
                try:
                    db = max(-12.0, min(12.0, float(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")["db"])))
                except (KeyError, ValueError, TypeError):
                    return self._send(400, {"error": "give db, -12 to 12"})
                ch = src.audio_channel
                def apply_trim():
                    lv = worker.programme.leveller
                    lv.trim[ch] = db
                    if worker.programme._abus == ch:        # on air now: re-level with the new trim
                        worker.programme._set_gain(lv.switch(ch, worker._loudness.get(ch)) if lv.mode != "auto" else lv.gain)
                    worker.audit.append({"at": time.time(), "op": "trim", "origin": "operator", "actor": "console", "source": sid, "value": db, "accepted": True, "reason": ""})
                    return False
                GLib.idle_add(apply_trim)
                return self._send(200, {"ok": True, "trim_db": db})
            if self.path != "/command":
                return self._send(404, {"error": "not found"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                cmd = Command(
                    op=Op(body["op"]),
                    origin=Origin(body.get("origin", "operator")),
                    actor=str(body.get("actor", "unknown"))[:64],
                    idempotency_key=body.get("idempotency_key") or str(uuid.uuid4()),
                    # authorization comes from the credential, never from the body
                    authorized=self._authorized(),
                    source=body.get("source"),
                    value=body.get("value"),
                    reason=str(body.get("reason", ""))[:200],
                )
            except (KeyError, ValueError, json.JSONDecodeError) as e:
                return self._send(400, {"error": str(e)})
            ack = worker.submit(cmd)
            st = worker.status()["engine"]
            self._send(200 if ack.accepted else 409, {
                "accepted": ack.accepted, "reason": ack.reason, "duplicate": ack.duplicate, "state": st,
            })
    return H


def _cards_available(assets: Path | None) -> bool:
    if not assets or not (assets / "logo.png").exists():
        return False
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        log.warning("Pillow not installed: artist cards disabled (apt install python3-pil fonts-inter)")
        return False


def load_assets(assets: Path | None, station_loop: str | None):
    """Station sources, slate and graphics from an assets folder (see tools/build_station_assets.mjs)."""
    manifest = {}
    if assets and (assets / "manifest.json").exists():
        manifest = json.loads((assets / "manifest.json").read_text())
    slate = str(assets / manifest["slate"]) if manifest.get("slate") else None
    stations = []
    looks = {name: look.get("station", {}) for name, look in manifest.get("looks", {}).items()}
    for sid, item in manifest.get("station", {}).items():
        path = station_loop if (sid == STATION_LOOP and station_loop) else str(assets / item["file"])
        src = file_source(sid, path, "station", item.get("label", sid))
        if not (sid == STATION_LOOP and station_loop):           # an operator's own loop file stays in every look
            # This screen in each look that has a version of it (Worker._station_look_tick); None = the standard one.
            src.look_paths = {None: path, **{name: str(assets / files[sid]) for name, files in looks.items()
                                             if sid in files and (assets / files[sid]).exists()}}
        stations.append(src)
    if not any(s.sid == STATION_LOOP for s in stations):
        stations.append(file_source(STATION_LOOP, station_loop, "station", "Station loop") if station_loop
                        else pattern_source(STATION_LOOP, "Test pattern"))
    graphics = [Graphic(gid, str(assets / g["file"]), g.get("x", 0), g.get("y", 0), g.get("label"))
                for gid, g in manifest.get("graphics", {}).items()]
    return slate, stations, graphics


def main(argv=None):
    # Diagnostics (11 Dec engine stall investigation): `kill -USR1 <pid>` writes every Python thread's stack to the
    # log without stopping the engine. Nothing happens unless that signal is sent.
    import faulthandler, signal as _signal
    faulthandler.register(_signal.SIGUSR1, all_threads=True)
    p = argparse.ArgumentParser(description="CLUB66 playout worker")
    p.add_argument("--output", default=os.environ.get("CLUB66_OUTPUT", "programme.flv"),
                   help="file path or rtmp(s):// URL. Use CLUB66_OUTPUT so a stream key never appears in shell history.")
    p.add_argument("--srt", action="append", default=[], metavar="NAME=PORT",
                   help="live SRT listener, e.g. artist-a=9001 (source id live/artist-a)")
    p.add_argument("--srt-vj", action="append", default=[], metavar="NAME=PORT",
                   help="picture-only SRT listener for a guest VJ, e.g. vj-a=9003 (sound is dropped at ingest)")
    p.add_argument("--file", action="append", default=[], metavar="NAME=PATH",
                   help="looped media file, e.g. set1=/media/set1.mp4 (source id file:set1)")
    p.add_argument("--assets", default=str(DEFAULT_ASSETS),
                   help="station assets folder with manifest.json ('' for none)")
    p.add_argument("--station-loop", help="file to use as station:loop instead of the asset")
    p.add_argument("--overlay", help="transparent 1920x1080 PNG always shown over programme video")
    p.add_argument("--port", type=int, default=8700)
    p.add_argument("--smart-vj", action="store_true", help="experimental Visual Booth, private local recording only")
    p.add_argument("--smart-vj-broadcast", action="store_true",
                   default=os.environ.get("CLUB66_SMART_VJ_BROADCAST", "") == "1",
                   help="let the Visual Booth feed the real outputs (Director, 16 Dec); the output flash gate stays on")
    p.add_argument("--smart-vj-library", help="dedicated approved local compositing manifest, private staging only")
    p.add_argument("--smart-vj-clip", action="append", default=[], help="explicit eligible asset ID, up to three")
    p.add_argument("--smart-vj-gl", metavar="WxH", default=None,
                   help="Smart VJ: render the booth's programme picture in GL at 1280x720 or 1920x1080 (also 960x540, "
                        "640x360) instead of the 320x180 CPU render; staging only")
    p.add_argument("--smart-vj-grid-offset-ms", type=float, default=None,
                   help="Smart VJ: shift beat-grid takes by this many ms (negative = earlier); default -118, "
                        "measured with tools/vj_grid_engine_check.py")
    p.add_argument("--preset", default="veryfast", help="x264 speed preset")
    p.add_argument("--video-kbps", type=int, default=int(os.environ.get("CLUB66_VIDEO_KBPS", "4500")),
                   help="programme video bitrate, CBR (Twitch allows up to 6000)")
    p.add_argument("--audio-kbps", type=int, default=int(os.environ.get("CLUB66_AUDIO_KBPS", "256")),
                   help="programme AAC bitrate (Twitch allows up to 320)")
    p.add_argument("--srt-latency-ms", type=int, default=int(os.environ.get("CLUB66_SRT_LATENCY_MS", "1500")),
                   help="SRT receive latency for remote artists; more absorbs internet packet loss (the safety delay hides it)")
    p.add_argument("--card-sub", default=os.environ.get("CLUB66_CARD_SUB", DEFAULT_CARD_SUB),
                   help="small line under the artist name on Now Playing cards")
    p.add_argument("--auto-card-seconds", type=int, default=int(os.environ.get("CLUB66_AUTO_CARD_SECONDS", "20")),
                   help="show the artist's card for this long when they are taken (0 = off)")
    p.add_argument("--auto-card-every-seconds", type=int,
                   default=int(os.environ.get("CLUB66_AUTO_CARD_EVERY_SECONDS", "0")),
                   help="show the on-air artist's card again every N seconds while they stay on air (0 = off)")
    p.add_argument("--card-motion-ms", type=int, default=int(os.environ.get("CLUB66_CARD_MOTION_MS", "450")),
                   help="artist card / Up next entrance (fade + short slide) in ms; 0 = cut as before")
    p.add_argument("--red-last-sets", type=int, default=int(os.environ.get("CLUB66_RED_LAST_SETS", "0")),
                   help="turn the on-air look red when the first of the last N sets of the running order starts "
                        "(0 = off; Master Control can change it, and the operator can switch back)")
    p.add_argument("--upnext-window-seconds", type=int, default=int(os.environ.get("CLUB66_UPNEXT_WINDOW_SECONDS", "0")),
                   help="show an 'Up next' bug when the next set starts within this many seconds (0 = off)")
    p.add_argument("--upnext-every-seconds", type=int, default=int(os.environ.get("CLUB66_UPNEXT_EVERY_SECONDS", "240")),
                   help="how often the 'Up next' bug comes back inside that window")
    p.add_argument("--visuals", default=os.environ.get("CLUB66_VISUALS"),
                   help="visual library manifest (default: <assets>/visuals/library.json)")
    p.add_argument("--destination-id", default=os.environ.get("CLUB66_DESTINATION_ID"),
                   help="rights-matrix destination for visual eligibility (twitch, mixcloud, recording); "
                        "default from --output")
    p.add_argument("--reconnect-attempts", type=int, default=int(os.environ.get("CLUB66_RECONNECT_ATTEMPTS", "10")),
                   help="network output: reconnect attempts in a row before waiting for an operator")
    p.add_argument("--portal-url", default=os.environ.get("CLUB66_PORTAL_URL"),
                   help="Artist Sync portal (e.g. https://sync.club66.tv): per-artist ingest codes and green-room "
                        "telemetry; needs CLUB66_LINK_TOKEN")
    p.add_argument("--delay-seconds", type=float, default=float(os.environ.get("CLUB66_DELAY_SECONDS", "0")),
                   help="safety delay on the output (0 = off; 10-20 is usual). Kill and Dump replace what viewers "
                        "have not seen yet with the safe slate")
    p.add_argument("--archive-dir", default=os.environ.get("CLUB66_ARCHIVE_DIR", ""),
                   help="private folder for the broadcast archive (recording is still switched on per show)")
    p.add_argument("--frozen-seconds", type=float, default=float(os.environ.get("CLUB66_FROZEN_SECONDS", "20")),
                   help="a live picture unchanged this long while on air is treated as frozen")
    p.add_argument("--dead-air-seconds", type=float, default=float(os.environ.get("CLUB66_DEAD_AIR_SECONDS", "30")),
                   help="near-silence on the programme this long raises an alert (no automatic switch)")
    p.add_argument("--state-dir", default=os.environ.get("CLUB66_STATE_DIR", "/var/lib/club66"),
                   help="where artist names are kept between restarts ('' = nowhere)")
    p.add_argument("--fade-ms", type=int, default=int(os.environ.get("CLUB66_FADE_MS", "0")),
                   help="picture fade through black on ordinary source changes, ms (0 = cut, the default until the fade defect F-06 is fixed); emergencies always cut")
    p.add_argument("--speaker-port", type=int, default=int(os.environ.get("CLUB66_SPEAKER_PORT", "0")),
                   help="speaker feed: private SRT listener port for CLUB66's own speakers (0 = off); passphrase from "
                        "CLUB66_SPEAKER_PASSPHRASE")
    p.add_argument("--speaker-kbps", type=int, default=int(os.environ.get("CLUB66_SPEAKER_KBPS", "320")),
                   help="speaker feed Opus bitrate, kb/s (64-510)")
    p.add_argument("--vj-monitor-url", default=os.environ.get("CLUB66_VJ_MONITOR_URL", ""),
                   help="VJ music monitor: the local MediaMTX SRT address to publish to, e.g. srt://127.0.0.1:8890 "
                        "('' = off); publish secret from CLUB66_VJ_MONITOR_SECRET")
    p.add_argument("--extra-output-label", action="append", default=[], metavar="LABEL",
                   help="label for CLUB66_OUTPUT_2, _3 (default from the address, e.g. Mixcloud)")
    args = p.parse_args(argv)
    try:
        flash_policy()                  # a mistyped CLUB66_FLASH_POLICY stops here, with the reason, before anything starts
    except ValueError as e:
        p.error(str(e))
    if args.smart_vj and not args.smart_vj_broadcast and ("://" in args.output or extra_outputs(args.extra_output_label) or args.portal_url or args.destination_id not in (None, "recording")):
        p.error("--smart-vj requires local file output, recording rights and no portal or extra output")

    if bool(args.smart_vj_library)!=bool(args.smart_vj_clip) or ((args.smart_vj_library or args.smart_vj_clip) and not args.smart_vj):
        p.error("--smart-vj-library and --smart-vj-clip require each other and --smart-vj")
    if args.smart_vj_clip and args.archive_dir and not args.smart_vj_broadcast:
        p.error("Smart VJ clip composition requires local recording without a separate archive")
    if args.smart_vj_gl and not args.smart_vj:
        p.error("--smart-vj-gl requires --smart-vj")
    if args.smart_vj_gl:
        from .vj_glbooth import SIZES
        if args.smart_vj_gl not in SIZES:
            p.error("--smart-vj-gl must be one of " + ", ".join(SIZES))
        # Software GL with no window (Mesa llvmpipe; no GPU on the engine hosts). Read when GL first starts.
        for k, v in {"GST_GL_PLATFORM": "egl", "GST_GL_WINDOW": "surfaceless", "LIBGL_ALWAYS_SOFTWARE": "1"}.items():
            os.environ.setdefault(k, v)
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

    assets = Path(args.assets) if args.assets else None
    slate, stations, graphics = load_assets(assets, args.station_loop)
    if args.overlay:
        graphics.append(Graphic("overlay", args.overlay, label="Overlay", always_on=True))
    sources = [safe_source(slate), *stations]
    for spec in args.srt:
        name, port = spec.split("=", 1)
        sources.append(srt_source(f"live/{name}", int(port), latency_ms=args.srt_latency_ms, passphrase=os.environ.get("CLUB66_SRT_PASSPHRASE")))
    for spec in args.srt_vj:
        name, _, port = spec.partition("=")
        sources.append(srt_source(f"live/{name}", int(port), latency_ms=args.srt_latency_ms, passphrase=os.environ.get("CLUB66_SRT_PASSPHRASE"),
                                  picture_only=True))
    # The station's own visualizer (North Star addendum 05): a picture-only input in the visual lane.
    if os.environ.get("CLUB66_SIGNAL", "1") != "0":
        from .signal import signal_description
        sig = Source(SIGNAL, signal_description(_sinks(SIGNAL)[0]), "signal", "Chromatic Signal")
        sig.has_audio = False
        sources.append(sig)
    if args.smart_vj:
        from .signal import signal_description
        booth = BoothSource(SMART_VJ, signal_description(_sinks(SMART_VJ)[0]), "visual", "Visual Booth (staging)")
        booth.has_audio = False
        sources.append(booth)
    for spec in args.file:
        name, path = spec.split("=", 1)
        sources.append(RecordedSource(f"file:{name}", path, f"Recorded \u00b7 {name}"))
    test = os.environ.get("TWITCH_BANDWIDTH_TEST")
    destination = ("Twitch · bandwidth test" if test not in (None, "0") else
                   "Twitch · LIVE" if test == "0" else
                   "Twitch" if args.output.startswith("rtmp") else "Recording")
    state_dir = Path(args.state_dir) if args.state_dir and os.access(args.state_dir, os.W_OK) else None
    visuals = Path(args.visuals) if args.visuals else (assets / "visuals" / "library.json" if assets else None)
    vj_clips=None
    if args.smart_vj_clip:
        from .vj_media import ClipBank
        try:
            # Broadcast (--smart-vj-broadcast): clip rights are checked for the real destination, and the credits
            # record goes to the state folder (the output is a network address, not a file).
            vj_dest = (args.destination_id or "twitch") if args.smart_vj_broadcast else "recording"
            vj_clips=ClipBank(args.smart_vj_library,args.smart_vj_clip,vj_dest,strict=True)
            # Attribution accompanies the output, including all potential layers.
            if args.smart_vj_broadcast:
                sidecar = (state_dir or Path("/tmp")) / "vj-credits.json"
                mode, how = "w", "broadcast"
            else:
                sidecar, mode, how = Path(str(args.output)+".vj-credits.json"), "x", "private recording only"
            with sidecar.open(mode) as stream:
                json.dump({"mode":how,"destination":vj_dest,"selected_clips":vj_clips.credit_records},stream,indent=2)
        except (ValueError,RuntimeError,OSError,KeyError,TypeError) as e:
            p.error("Smart VJ staging clips refused: "+str(e))
    vj_gl=None
    if args.smart_vj_gl:
        from .vj_glbooth import GLRenderer
        vj_gl=GLRenderer(args.smart_vj_gl,vj_clips)
        booth=next(s for s in sources if s.sid==SMART_VJ)
        booth.description=vj_gl.description(_sinks(SMART_VJ)[0]);booth.appsrc=False
        booth.label=f"Visual Booth (staging, GL {vj_gl.width}x{vj_gl.height})"
        for sid,desc in vj_gl.clip_pipelines():
            helper=Source(sid,desc,"vjclip","Visual Booth clip",loop_file=True)
            helper.has_audio=False
            vj_gl.helpers.append(helper)
    Worker.FROZEN_S, Worker.DEAD_AIR_S = args.frozen_seconds, args.dead_air_seconds
    if args.smart_vj and args.smart_vj_grid_offset_ms is not None:
        if not -500 <= args.smart_vj_grid_offset_ms <= 500:
            p.error("--smart-vj-grid-offset-ms must be within ±500")
        Worker.VJ_GRID_OFFSET_S = args.smart_vj_grid_offset_ms / 1000
    Programme.FADE_MS = max(0, min(3000, args.fade_ms))
    Programme.CARD_MOTION_MS = max(0, min(1500, args.card_motion_ms))
    speaker = None
    if args.speaker_port:
        from .speaker import SpeakerFeed
        try:
            speaker = SpeakerFeed(SPEAKER_CHANNEL, args.speaker_port, os.environ.get("CLUB66_SPEAKER_PASSPHRASE", ""),
                                  kbps=args.speaker_kbps)
        except ValueError as e:
            raise SystemExit(f"speaker feed: {e} (set CLUB66_SPEAKER_PASSPHRASE)")
        Programme.SPEAKER = True
    Worker.SPEAKER = speaker
    vjmon = None
    if args.vj_monitor_url:
        from .speaker import VjMonitorFeed
        try:
            vjmon = VjMonitorFeed(VJMON_CHANNEL, args.vj_monitor_url, os.environ.get("CLUB66_VJ_MONITOR_SECRET", ""),
                                  api=os.environ.get("CLUB66_VJ_MONITOR_API", "http://127.0.0.1:9997"))
        except ValueError as e:
            raise SystemExit(f"VJ monitor: {e} (set CLUB66_VJ_MONITOR_SECRET)")
        Programme.VJMON = True
    Worker.VJMON = vjmon
    # Effective settings and the running commit, reported in /state so rehearsals and soaks verify them, not defaults.
    from .revision import running_revision
    rev = running_revision()
    Worker.CONFIG = {"revision": rev, "fade_ms": Programme.FADE_MS, "delay_s": max(0.0, args.delay_seconds),
                     "video_kbps": args.video_kbps, "audio_kbps": args.audio_kbps, "srt_latency_ms": args.srt_latency_ms,
                     "preset": args.preset, "bandwidth_test": os.environ.get("TWITCH_BANDWIDTH_TEST", "1") != "0",
                     "speaker_port": args.speaker_port or None, "vj_monitor": bool(args.vj_monitor_url)}
    Worker(sources, args.output, graphics, token, args.preset, assets=assets, destination=destination,
           card_sub=args.card_sub, auto_card_s=args.auto_card_seconds,
           auto_card_every_s=args.auto_card_every_seconds, upnext_window_s=args.upnext_window_seconds,
           upnext_every_s=args.upnext_every_seconds, state_dir=state_dir,
           visuals=visuals, destination_id=args.destination_id or destination_id(args.output),
           reconnect_attempts=args.reconnect_attempts, portal_url=args.portal_url,
           link_token=os.environ.get("CLUB66_LINK_TOKEN"), delay_s=max(0.0, args.delay_seconds),
           archive_dir=Path(args.archive_dir) if args.archive_dir else None,
           video_kbps=args.video_kbps, audio_kbps=args.audio_kbps, extra_outputs=extra_outputs(args.extra_output_label), peak_red_last=args.red_last_sets, vj_clips=vj_clips, vj_gl=vj_gl,
           vj_broadcast=args.smart_vj_broadcast).run(args.port)


def extra_outputs(labels=()) -> list[tuple[str, str, str]]:
    """More destinations beside --output, each from an environment variable so no stream key is ever on a command
    line: CLUB66_OUTPUT_2, CLUB66_OUTPUT_3. Returned as (id, address, label)."""
    names = {"twitch": "Twitch", "mixcloud": "Mixcloud", "youtube": "YouTube"}
    out = []
    for n, var in enumerate(("CLUB66_OUTPUT_2", "CLUB66_OUTPUT_3")):
        url = os.environ.get(var, "").strip()
        if not url:
            continue
        if not url.startswith(("rtmp://", "rtmps://")):
            raise SystemExit(f"{var} must be an rtmp:// or rtmps:// address")
        did = destination_id(url)
        out.append((did, url, labels[n] if n < len(labels) else names.get(did, f"Destination {n + 2}")))
    return out


def _destination_of(output: str) -> str:
    return destination_id(output)          # for code where a parameter called destination_id hides the function


def destination_id(output: str) -> str:
    """The rights-matrix destination an output goes to. Unrecognised destinations stay 'unknown',
    which no visual is cleared for (fail closed)."""
    if not output.startswith(("rtmp://", "rtmps://")):
        return "recording"
    host = urllib.parse.urlparse(output).hostname or ""
    if host.endswith(("twitch.tv", "live-video.net")):      # Twitch's ingest hosts are *.contribute.live-video.net
        return "twitch"
    if host.endswith("mixcloud.com"):
        return "mixcloud"
    if host.endswith(("youtube.com", "youtube-nocookie.com")):
        return "youtube"
    return "unknown"


if __name__ == "__main__":
    main()
