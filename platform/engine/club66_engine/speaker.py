"""Speaker feed (F-13): a dedicated high-fidelity programme audio output for CLUB66's own speakers.

Private and independent of the public broadcast. The programme pipeline hands its sound, after levelling and before the
broadcast AAC encode, to an inter-audio channel (muted while output is stopped). This pipeline encodes it as Opus at
high bitrate (transparent for music) and serves it as a passphrase-protected SRT listener: a receiver at the speakers
(VLC, ffplay, OBS or a small player) connects as an SRT caller.

It runs in its own pipeline: a receiver connecting, dropping or misbehaving, or an error here, restarts only this
pipeline and never touches the programme. It is taken before the safety delay, so the room hears the show in
near-real time; Silence and Kill change the programme sound and so act on it at once, and Stop mutes it.
"""
from __future__ import annotations

import logging
import threading

from gi.repository import GLib, Gst

log = logging.getLogger("club66.speaker")


class SpeakerFeed:
    def __init__(self, channel: str, port: int, passphrase: str, kbps: int = 320, latency_ms: int = 200):
        if not 10 <= len(passphrase or "") <= 79:
            raise ValueError("the speaker feed needs a passphrase of 10-79 characters")
        self.channel, self.port, self.passphrase = channel, port, passphrase
        self.kbps = max(64, min(510, kbps))
        self.latency_ms = latency_ms
        self.pipeline = None
        self.listeners = 0
        self.restarts = 0
        self.last_error = ""
        self._lock = threading.Lock()

    def start(self) -> None:
        """Never raises: a speaker-feed failure is reported and retried, and never stops the engine or the programme."""
        try:
            self._start()
        except Exception as e:                                  # noqa: BLE001 — isolation is the point
            self.last_error = str(e)
            log.error("speaker feed could not start (%s); programme unaffected; retrying in 10 s", e)
            self.restarts += 1
            GLib.timeout_add_seconds(10, lambda: (self.start(), False)[1])

    def _start(self) -> None:
        desc = (f"interaudiosrc channel=\"{self.channel}\" ! audioconvert ! audioresample ! "
                f"audio/x-raw,rate=48000,channels=2 ! opusenc bitrate={self.kbps * 1000} frame-size=20 ! "
                f"mpegtsmux alignment=7 ! srtsink name=srt uri=\"srt://0.0.0.0:{self.port}?mode=listener\" "
                f"latency={self.latency_ms} wait-for-connection=false sync=false async=false")
        p = Gst.parse_launch(desc)
        srt = p.get_by_name("srt")
        # The passphrase is set as a property, never through the launch string or logs.
        srt.set_property("passphrase", self.passphrase)
        srt.set_property("pbkeylen", 16)
        srt.connect("caller-added", lambda *_: self._count(+1))
        srt.connect("caller-removed", lambda *_: self._count(-1))
        bus = p.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", self._on_error)
        with self._lock:
            self.pipeline, self.listeners = p, 0
        p.set_state(Gst.State.PLAYING)
        log.info("speaker feed: SRT listener on port %d, Opus %d kb/s", self.port, self.kbps)

    def _count(self, d: int) -> None:
        with self._lock:
            self.listeners = max(0, self.listeners + d)
        log.info("speaker feed: %d receiver(s) connected", self.listeners)

    def _on_error(self, bus, msg) -> None:
        err, _ = msg.parse_error()
        self.last_error = err.message
        log.warning("speaker feed error (%s); restarting the speaker feed only", err.message)
        GLib.idle_add(self._restart)

    def _restart(self) -> bool:
        self.stop()
        self.restarts += 1
        GLib.timeout_add_seconds(2, lambda: (self.start(), False)[1])
        return False

    def stop(self) -> None:
        with self._lock:
            p, self.pipeline = self.pipeline, None
        if p is not None:
            p.get_bus().remove_signal_watch()
            p.set_state(Gst.State.NULL)

    def status(self) -> dict:
        return {"port": self.port, "codec": "opus", "kbps": self.kbps, "running": self.pipeline is not None,
                "listeners": self.listeners, "restarts": self.restarts, "last_error": self.last_error}


class VjMonitorFeed(SpeakerFeed):
    """The guest VJs' private music monitor (CLUB66-ADD-VJ-AUDIO-2026-V1 §02–§03): the same programme sound as the speaker
    feed (after levelling, before the safety delay, muted on Stop), in its own pipeline and its own inter-audio channel,
    published as Opus to the local MediaMTX, which serves it to authorised VJ green rooms as receive-only WebRTC.

    The engine only publishes; who may listen, and when, is decided by the portal (MediaMTX asks it for every reader).
    A slow, absent or failing MediaMTX restarts only this pipeline: it never backpressures or touches the programme.
    """

    def __init__(self, channel: str, url: str, secret: str, kbps: int = 128, latency_ms: int = 120,
                 path: str = "vjmon/live"):
        if not url.startswith("srt://"):
            raise ValueError("the VJ monitor needs an srt:// MediaMTX address, e.g. srt://127.0.0.1:8890")
        if not 16 <= len(secret or "") <= 128:
            raise ValueError("the VJ monitor needs a publish secret of 16-128 characters")
        self.channel, self.url, self.secret, self.path = channel, url, secret, path
        self.port = None
        self.kbps = max(64, min(510, kbps))
        self.latency_ms = latency_ms
        self.pipeline = None
        self.listeners = 0
        self.restarts = 0
        self.last_error = ""
        self._lock = threading.Lock()

    def _start(self) -> None:
        desc = (f"interaudiosrc channel=\"{self.channel}\" ! audioconvert ! audioresample ! "
                f"audio/x-raw,rate=48000,channels=2 ! opusenc bitrate={self.kbps * 1000} frame-size=20 ! "
                f"mpegtsmux alignment=7 ! srtsink name=srt uri=\"{self.url}?mode=caller\" "
                f"latency={self.latency_ms} wait-for-connection=false sync=false async=false")
        p = Gst.parse_launch(desc)
        srt = p.get_by_name("srt")
        # The publish credential travels in the SRT stream id, set as a property: never in the launch string or logs.
        srt.set_property("streamid", f"publish:{self.path}:engine:{self.secret}")
        bus = p.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", self._on_error)
        with self._lock:
            self.pipeline, self.listeners = p, 0
        p.set_state(Gst.State.PLAYING)
        log.info("VJ monitor: publishing Opus %d kb/s to MediaMTX path %s", self.kbps, self.path)

    def _restart(self) -> bool:
        self.stop()
        self.restarts += 1
        GLib.timeout_add_seconds(5, lambda: (self.start(), False)[1])     # MediaMTX away: retry calmly
        return False

    def status(self) -> dict:
        return {"path": self.path, "codec": "opus", "kbps": self.kbps, "running": self.pipeline is not None,
                "restarts": self.restarts, "last_error": self.last_error}
