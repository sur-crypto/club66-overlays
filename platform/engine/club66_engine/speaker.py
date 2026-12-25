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
        self._restart_pending = False      # one restart at a time, however many errors a failure posts

    def start(self) -> None:
        """Never raises: a speaker-feed failure is reported and retried, and never stops the engine or the programme.
        A pipeline still running is stopped first: there is only ever one (independent review, 24 Dec)."""
        self._restart_pending = False
        self.stop()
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
        bus.connect("message::error", self._on_error, p)
        with self._lock:
            self.pipeline, self.listeners = p, 0
        p.set_state(Gst.State.PLAYING)
        log.info("speaker feed: SRT listener on port %d, Opus %d kb/s", self.port, self.kbps)

    def _count(self, d: int) -> None:
        with self._lock:
            self.listeners = max(0, self.listeners + d)
        log.info("speaker feed: %d receiver(s) connected", self.listeners)

    RESTART_S = 2

    def _on_error(self, bus, msg, p=None) -> None:
        """An error from the current pipeline schedules one restart. An error from a pipeline already replaced, or a
        second error from the same failure, does nothing (two errors used to start two pipelines, one orphaned)."""
        if p is not None and p is not self.pipeline:
            return
        err, _ = msg.parse_error()
        self.last_error = err.message
        if self._restart_pending:
            return
        self._restart_pending = True
        log.warning("%s error (%s); restarting it only", type(self).__name__, err.message)
        GLib.idle_add(self._restart)

    def _restart(self) -> bool:
        self.stop()
        self.restarts += 1
        GLib.timeout_add_seconds(self.RESTART_S, lambda: (self.start(), False)[1])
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

    def __init__(self, channel: str, url: str, secret: str, kbps: int = 128, latency_ms: int = 40,
                 path: str = "vjmon/live", api: str = "http://127.0.0.1:9997"):
        if not url.startswith("srt://"):
            raise ValueError("the VJ monitor needs an srt:// MediaMTX address, e.g. srt://127.0.0.1:8890")
        if not 16 <= len(secret or "") <= 128:
            raise ValueError("the VJ monitor needs a publish secret of 16-128 characters")
        self.channel, self.url, self.secret, self.path = channel, url, secret, path
        self.api = api.rstrip("/")
        self.allowed: dict[str, int | None] | None = None   # signup -> window end, from the portal; None: closes nothing
        self.listening: list[str] = []                # signups with an open session, after the last check
        self.session_error = ""                       # the last session check's failure; cleared by the next success
        self.closed = 0
        self._enforce_at = 0.0
        self._enforcing = threading.Lock()                # one session check at a time
        self.port = None
        self.kbps = max(64, min(510, kbps))
        self.latency_ms = latency_ms
        self.pipeline = None
        self.listeners = 0
        self.restarts = 0
        self.last_error = ""
        self._lock = threading.Lock()
        self._restart_pending = False

    def _start(self) -> None:
        # Kept short for the VJ (VJA-03 measured it): the inter-pipeline handover reads in 10 ms periods with 20 ms
        # latency (its default is 100 ms), and each Opus frame leaves in its own SRT message (alignment=7 held about
        # 80 ms of audio at 128 kb/s before sending).
        desc = (f"interaudiosrc channel=\"{self.channel}\" latency-time=20000000 period-time=10000000 buffer-time=200000000 ! "
                f"audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=2 ! opusenc bitrate={self.kbps * 1000} frame-size=20 ! "
                f"mpegtsmux alignment=1 ! srtsink name=srt uri=\"{self.url}?mode=caller\" "
                f"latency={self.latency_ms} wait-for-connection=false sync=false async=false")
        p = Gst.parse_launch(desc)
        srt = p.get_by_name("srt")
        # The publish credential travels in the SRT stream id, set as a property: never in the launch string or logs.
        srt.set_property("streamid", f"publish:{self.path}:engine:{self.secret}")
        bus = p.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", self._on_error, p)
        with self._lock:
            self.pipeline, self.listeners = p, 0
        p.set_state(Gst.State.PLAYING)
        log.info("VJ monitor: publishing Opus %d kb/s to MediaMTX path %s", self.kbps, self.path)

    RESTART_S = 5                                                     # MediaMTX away: retry calmly

    MAX_PER_VJ = 2           # sessions one VJ may hold (a reconnect can overlap the old one for a moment)

    def enforce(self, allowed=None) -> None:
        """Close any listening session whose VJ may not listen now: not on the portal's list (declined, withdrawn,
        stopped), past the window end the portal gave ("until", judged by this engine's own clock, so a window still
        ends while the portal is unreachable), or beyond MAX_PER_VJ for one VJ (one grant cannot fill MediaMTX's
        places). Sessions are named by their ?vj=<signup> label, which the portal ties to the grant. With no list
        yet, nothing is closed. Called with the portal's list on each reply, and with none on a timer. Never raises."""
        import base64, json, time, urllib.parse, urllib.request
        if allowed is not None:
            self.allowed = {(a["id"] if isinstance(a, dict) else str(a)): (a.get("until") if isinstance(a, dict) else None)
                            for a in allowed}
        if self.allowed is None or time.time() - self._enforce_at < 4 or not self._enforcing.acquire(blocking=False):
            return
        self._enforce_at = time.time()
        auth = "Basic " + base64.b64encode(f"engine:{self.secret}".encode()).decode()
        try:
            now = time.time()
            req = urllib.request.Request(self.api + "/v3/webrtcsessions/list?itemsPerPage=200", headers={"Authorization": auth})
            items = json.loads(urllib.request.urlopen(req, timeout=2).read()).get("items", [])
            items = sorted((s for s in items if s.get("path") == self.path), key=lambda s: s.get("created") or "", reverse=True)
            still, held = [], {}
            for s in items:
                vj = (urllib.parse.parse_qs(s.get("query") or "").get("vj") or [""])[0]
                until = self.allowed.get(vj, 0) if vj in self.allowed else 0
                why = ("not allowed" if vj not in self.allowed else "window over" if until is not None and now >= until
                       else "too many sessions" if held.get(vj, 0) >= self.MAX_PER_VJ else None)
                if why:
                    urllib.request.urlopen(urllib.request.Request(self.api + f"/v3/webrtcsessions/kick/{s['id']}", method="POST",
                                                                  headers={"Authorization": auth}), timeout=2)
                    self.closed += 1
                    log.info("VJ monitor: closed a listening session (%s; %s)", why, vj[:8] or "unnamed")
                    continue
                held[vj] = held.get(vj, 0) + 1
                if vj not in still:
                    still.append(vj)
            self.listening, self.session_error = still, ""
        except Exception as e:                                       # noqa: BLE001 — never affects the programme
            self.session_error = f"session check: {e}"[:200]
        finally:
            self._enforcing.release()

    def status(self) -> dict:
        return {"path": self.path, "codec": "opus", "kbps": self.kbps, "running": self.pipeline is not None,
                "restarts": self.restarts, "last_error": self.last_error, "closed_sessions": self.closed,
                "allowed": None if self.allowed is None else len(self.allowed), "listening": list(self.listening),
                "session_error": self.session_error}
