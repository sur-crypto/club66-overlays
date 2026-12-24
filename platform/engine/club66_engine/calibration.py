"""Timing calibration probes (CLUB66-ADD-VJ-AUDIO-2026-V1 §05, VJA-03). Staging only: off unless CLUB66_VJ_PROBE=1.

The addendum asks for the music-to-return-picture offset to be measured with engine timestamps on one clock, from a
controlled non-flashing click/marker fixture, never assumed from remote clocks or round-trip times. Two probes:

- ClickProbe, on the music monitor's tap branch (after its leaky queue, so a slow probe can only drop monitor audio,
  never touch the programme): the wall-clock time each click of the fixture passes the tap.
- MarkerProbe, on each live input's picture, twice: as it is decoded ("decoded:<input>"), and as it enters the
  programme's composition ("programme:<input>"), after the input's SRT receive latency; the second is the moment
  that matters for alignment. Each stamps the wall-clock time a small marker square in the top-left corner (a tenth
  of the picture's height; mid-grey on black, well under the area that counts as a flash) appears.

Both keep the last 2,000 times (over an hour of clicks), for tools/vj_align_check.py to read from /state. Neither changes a sample or
a frame, and neither runs in a show unless switched on.
"""
from __future__ import annotations

import os
import time
from collections import deque

import numpy as np
from gi.repository import Gst

GstVideo = None                         # loaded on the first picture: never before GStreamer is initialised


def _video():
    global GstVideo
    if GstVideo is None:
        import gi
        gi.require_version("GstVideo", "1.0")
        from gi.repository import GstVideo as gv
        GstVideo = gv
    return GstVideo

ENABLED = os.environ.get("CLUB66_VJ_PROBE") == "1"
LUMA_FIRST = {"I420", "YV12", "NV12", "NV21", "Y42B", "Y444", "GRAY8", "Y41B", "I420_10LE"}


class ClickProbe:
    """Onsets of the click fixture at the monitor tap: a peak over `threshold` after at least `quiet_s` below it."""

    def __init__(self, threshold: float = 0.25, quiet_s: float = 0.3):
        self.threshold, self.quiet_s = threshold, quiet_s
        self.times: deque[float] = deque(maxlen=2000)   # over an hour at one click every 4 s
        self._last_loud = 0.0
        self.error = ""
        self.seen, self.peak, self.fmt = 0, 0.0, ""      # what the probe sees, to tell a quiet fixture from no audio

    def attach(self, pad) -> None:
        pad.add_probe(Gst.PadProbeType.BUFFER, self._on_buffer)

    def _on_buffer(self, pad, info):
        try:
            now = time.time()
            self.seen += 1
            caps = pad.get_current_caps()
            st = caps.get_structure(0) if caps else None
            if st is None:
                return Gst.PadProbeReturn.OK
            fmt, rate, ch = st.get_string("format"), st.get_int("rate")[1], st.get_int("channels")[1] or 1
            buf = info.get_buffer()
            ok, m = buf.map(Gst.MapFlags.READ)
            if not ok:
                return Gst.PadProbeReturn.OK
            try:
                if fmt == "S16LE":
                    a = np.frombuffer(m.data, dtype="<i2").astype(np.float32) / 32768.0
                elif fmt == "F32LE":
                    a = np.frombuffer(m.data, dtype="<f4")
                else:
                    self.error = f"click probe: audio format {fmt} not read"
                    return Gst.PadProbeReturn.OK
            finally:
                buf.unmap(m)
            frames = np.abs(a.reshape(-1, ch)).max(axis=1) if ch > 1 else np.abs(a)
            self.fmt = f"{fmt} {rate} Hz x{ch}"
            if frames.size:
                self.peak = max(self.peak, float(frames.max()))
            loud = np.flatnonzero(frames > self.threshold)
            if loud.size:
                at = now - (len(frames) - int(loud[0])) / rate        # the first loud sample's own moment
                if at - self._last_loud > self.quiet_s:
                    self.times.append(round(at, 4))
                self._last_loud = now - (len(frames) - int(loud[-1])) / rate
        except Exception as e:                                       # noqa: BLE001 - never affects the stream
            self.error = f"click probe: {e}"[:160]
        return Gst.PadProbeReturn.OK


class MarkerProbe:
    """Onsets of the marker square in a live input's decoded picture: the top-left patch's mean luma rising over
    `on` after at least `off_frames` frames under `off`."""

    def __init__(self, on: float = 90, off: float = 40, off_frames: int = 3):
        self.on, self.off, self.off_frames = on, off, off_frames
        self.times: deque[float] = deque(maxlen=2000)   # over an hour at one click every 4 s
        self._dark = 0
        self.error = ""

    def attach(self, pad) -> None:
        pad.add_probe(Gst.PadProbeType.BUFFER, self._on_buffer)

    def _on_buffer(self, pad, info):
        try:
            now = time.time()
            caps = pad.get_current_caps()
            if caps is None:
                return Gst.PadProbeReturn.OK
            vi = _video().VideoInfo.new_from_caps(caps)
            fmt = vi.finfo.name if vi and vi.finfo else "?"
            if fmt not in LUMA_FIRST:
                self.error = f"marker probe: picture format {fmt} not read"
                return Gst.PadProbeReturn.OK
            side, stride = max(4, vi.height // 10), vi.stride[0]
            buf = info.get_buffer()
            ok, m = buf.map(Gst.MapFlags.READ)
            if not ok:
                return Gst.PadProbeReturn.OK
            try:
                y = np.frombuffer(m.data, dtype=np.uint8, count=stride * side, offset=vi.offset[0]).reshape(side, stride)
                # Only the inside of the square: its edges blur in the encoder.
                luma = float(y[side // 4: side * 3 // 4, side // 4: side * 3 // 4].mean())
            finally:
                buf.unmap(m)
            if luma < self.off:
                self._dark += 1
            elif luma > self.on and self._dark >= self.off_frames:
                self.times.append(round(now, 4)); self._dark = 0
            elif luma > self.on:
                self._dark = 0
        except Exception as e:                                       # noqa: BLE001 - never affects the picture
            self.error = f"marker probe: {e}"[:160]
        return Gst.PadProbeReturn.OK


CLICKS = ClickProbe() if ENABLED else None
MARKERS: dict[str, MarkerProbe] = {}


def marker_for(sid: str) -> MarkerProbe | None:
    if not ENABLED:
        return None
    return MARKERS.setdefault(sid, MarkerProbe())


def status() -> dict | None:
    if not ENABLED:
        return None
    return {"clicks": list(CLICKS.times), "click_error": CLICKS.error,
            "tap": {"buffers": CLICKS.seen, "peak": round(CLICKS.peak, 3), "format": CLICKS.fmt},
            "markers": {sid: list(p.times) for sid, p in MARKERS.items()},
            "marker_errors": {sid: p.error for sid, p in MARKERS.items() if p.error}}
