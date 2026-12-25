"""Live inputs as Visual Booth layers (CLUB66-REV-SMART-VJ-2026-V1, PB-3: remote VJ inputs with a fail-closed
composite permission, multi-layer credits and playout logging).

A live input's picture (a guest VJ, or a musician's camera) can be a booth layer only while all of these hold, checked
on every frame the booth draws, not only when a scene is taken:
  - the output is running and the input is not killed;
  - a guest is connected with a code allowed now, and that guest gave CLUB66 permission to mix their picture
    (portal db/031), confirmed by the portal within the last 30 s (link.IngestGate.mix_problem);
  - the input's own picture is live by the engine's own rule (a frame within its STALE_VIDEO_S plus the input's
    receive allowance): a still or near-still picture arrives in bunches over SRT, and a stricter limit made the
    layer flap in and out of the mix (measured 25 Dec: ~1 s gaps with a solid-colour sender).
Otherwise the layer is drawn black, so a withdrawal, a Kill or a lost connection takes that picture out of the
composite at the next frame, and a take that would mix it is refused with the reason.

The frames come from a small pipeline of its own that reads each input's channel (the same intervideo channel the
programme reads) at the booth's size and rate. It never touches the programme pipeline: if it fails, the booth's
live layers are black and the reason is shown; the programme carries on.
"""
from __future__ import annotations

import logging
import threading
import time

import numpy as np

from .signal import H, W

log = logging.getLogger("club66.vj_live")

FPS = 15
LIVE_STALE_S = 2.0          # as playout.Worker.STALE_VIDEO_S, which the engine passes in (plus the input's grace)
PREFIX = "live:"


def key(sid: str) -> str:
    return PREFIX + sid


def description(channels: list[str]) -> str:
    """One branch per input: its intervideo channel, scaled with its shape kept (black borders), at FPS, RGB."""
    return " ".join(
        f"intervideosrc channel=\"{ch}\" timeout=1000000000 ! queue leaky=downstream max-size-buffers=2 ! videoconvert ! "
        f"videoscale add-borders=true ! videorate drop-only=true ! "
        f"video/x-raw,format=RGB,width={W},height={H},pixel-aspect-ratio=1/1,framerate={FPS}/1 ! "
        f"appsink name=lv{i} max-buffers=1 drop=true sync=false emit-signals=true"
        for i, ch in enumerate(channels))


class LiveLayers:
    """The live inputs the booth may offer, their newest frames, and whether each may be mixed now.

    sources: sid -> fallback label (the input's own name); problem(sid) -> reason or None (the engine's checks);
    name(sid) -> the connected guest's stage name or None (for labels and credits)."""

    def __init__(self, sources: dict[str, str], problem, name=lambda sid: None):
        self.sids = list(sources)
        self.fallback = dict(sources)
        self._problem = problem
        self._name = name
        self._frames: dict[str, np.ndarray] = {}
        self._lock = threading.Lock()
        self.pipeline = None
        self.error: str | None = None          # the tap pipeline's own fault, if any: every live layer is then black

    def names(self) -> tuple[str, ...]:
        return tuple(key(s) for s in self.sids)

    def label(self, k: str) -> str:
        sid = k.removeprefix(PREFIX)
        n = self._name(sid)
        return f"Live: {n}" if n else f"Live input {self.fallback.get(sid, sid)}"

    def credit(self, k: str) -> str | None:
        return self._name(k.removeprefix(PREFIX))

    def problem(self, k: str) -> str | None:
        """Why this live layer cannot be mixed now, or None."""
        sid = k.removeprefix(PREFIX)
        if sid not in self.fallback:
            return "not a live input of this engine"
        if self.error:
            return f"live layers unavailable: {self.error}"
        why = self._problem(sid)
        if why:
            return why
        with self._lock:
            have = sid in self._frames
        return None if have else "no picture yet"

    def frame(self, k: str) -> np.ndarray | None:
        """The newest frame, or None (drawn black) whenever the layer may not be mixed."""
        if self.problem(k) is not None:
            return None
        with self._lock:
            return self._frames.get(k.removeprefix(PREFIX))

    # -- the tap pipeline (GStreamer), started and stopped by the booth bridge
    def start(self, Gst) -> None:
        if not self.sids or self.pipeline is not None:
            return
        try:
            self.pipeline = Gst.parse_launch(description(self.sids))
            for i, sid in enumerate(self.sids):
                self.pipeline.get_by_name(f"lv{i}").connect("new-sample", self._sample, sid)
            bus = self.pipeline.get_bus()
            bus.add_signal_watch()
            bus.connect("message::error", self._on_error)
            if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                raise RuntimeError("could not start")
        except Exception as e:                    # never the programme's problem: the layers stay black
            self.error = f"tap pipeline failed ({e})"
            log.error("booth live layers: %s", self.error)

    def stop(self, Gst) -> None:
        if self.pipeline is not None:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
        with self._lock:
            self._frames.clear()

    def _on_error(self, bus, msg):
        err, _ = msg.parse_error()
        self.error = f"tap pipeline error ({err.message})"
        log.error("booth live layers: %s", self.error)
        with self._lock:
            self._frames.clear()

    def _sample(self, sink, sid):
        from gi.repository import Gst
        s = sink.emit("pull-sample")
        if s is None:
            return Gst.FlowReturn.OK
        b = s.get_buffer()
        if b.get_size() == W * H * 3:
            frame = np.frombuffer(b.extract_dup(0, W * H * 3), np.uint8).reshape(H, W, 3)
            with self._lock:
                self._frames[sid] = frame
        return Gst.FlowReturn.OK


def live_problem_for(engine_state, source, gate, now: float | None = None, stale_s: float = LIVE_STALE_S) -> str | None:
    """The engine's checks for one live input (kept here so they can be tested without a pipeline)."""
    from .state import Output
    now = time.monotonic() if now is None else now
    if engine_state.output is Output.STOPPED_LATCHED:
        return "output stopped"
    if source is None or not source.has_video:
        return "not a live picture input"
    if source.sid in engine_state.killed_sources:
        return "killed: allow it again in Master Control first"
    if gate is None:
        return "no portal link: mixing needs the guest's own permission"
    why = gate.mix_problem(source.sid)
    if why:
        return why
    if not source.last_video or now - source.last_video > stale_s + getattr(source, "stale_grace", 0.0):
        return "no picture from the guest"
    return None
