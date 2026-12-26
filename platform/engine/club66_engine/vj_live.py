"""Live inputs as Visual Booth layers (CLUB66-REV-SMART-VJ-2026-V1, PB-3: remote VJ inputs with a fail-closed
composite permission, multi-layer credits and playout logging).

A live input's picture (a guest VJ, or a musician's camera) can be a booth layer only while all of these hold, checked
on every frame the booth draws, not only when a scene is taken:
  - the output is running and the input is not killed;
  - a guest is connected with a code allowed now, and that guest gave CLUB66 permission to mix their picture
    (portal db/031), confirmed by the portal within the last 30 s (link.IngestGate.mix_problem);
  - the input's own picture is live by the engine's own rule (a frame within its STALE_VIDEO_S plus the input's
    receive allowance);
  - the frame the booth holds came from that same guest's connection (a frame is never used under another code).
Otherwise the layer is drawn black, so a withdrawal, a Kill or a lost connection takes that picture out of the
composite at the next frame, and a take that would mix it is refused with the reason.

The frames: a probe on the pad where the input's pipeline already stamps its last frame (vtap) copies a small,
downscaled RGB picture at most FPS times a second, and only while the guest may be mixed, so a picture nobody allowed
is never even copied. The input's pipeline is otherwise untouched. (A second intervideo reader on the input's
channel, the first design, shortened how long the programme holds a live input's last frame, from ~1.0 s to ~0.7 s,
because intervideo readers share one timeout count: independent review, 25 Dec.)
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
# Picture formats the booth reads, each verified against a known colour in tests/test_vj_live.py. Anything else (tiled,
# palette or a layout this list does not name) leaves the layer black with the format named, never guessed.
FORMATS = ("I420", "YV12", "NV12", "NV21", "Y42B", "Y444", "YUY2", "UYVY", "YVYU", "I420_10LE", "I422_10LE",
           "Y444_10LE", "RGB", "BGR", "RGBx", "BGRx", "xRGB", "xBGR", "RGBA", "BGRA", "ARGB", "ABGR", "GRAY8")


def _plan(w: int, h: int):
    """Sampling for a w x h picture into the booth's W x H, shape kept (black borders): 2 x 2 supersampled positions,
    and where the fitted picture sits."""
    scale = min(W / w, H / h)
    tw, th = max(1, round(w * scale)), max(1, round(h * scale))
    x0, y0 = (W - tw) // 2, (H - th) // 2
    ys = [np.minimum(((np.arange(th) + o) * h / th).astype(np.int64), h - 1) for o in (0.25, 0.75)]
    xs = [np.minimum(((np.arange(tw) + o) * w / tw).astype(np.int64), w - 1) for o in (0.25, 0.75)]
    return tw, th, x0, y0, ys, xs


def sampler(vi, offsets=None, strides=None):
    """How to read one picture format, from GStreamer's own description of it (planes, subsampling, pixel stride,
    bit depth), with byte indices precomputed for the booth's size. None: a format the booth does not read.
    offsets / strides: the buffer's own plane layout (its GstVideoMeta), which wins over the caps' default layout: a
    decoder may pad its frames (avdec_h264 aligns strides and adds rows; desktop review, 26 Dec: a 1366 x 768 guest
    read with the caps' layout came out 95 % wrong)."""
    from gi.repository import GstVideo
    f = vi.finfo
    flags = int(f.flags)
    bad = int(GstVideo.VideoFormatFlags.TILED) | int(GstVideo.VideoFormatFlags.COMPLEX) | int(GstVideo.VideoFormatFlags.PALETTE)
    if f.name not in FORMATS or flags & bad:
        return None
    tw, th, x0, y0, ys, xs = _plan(vi.width, vi.height)
    offs = list(offsets) if offsets is not None else list(vi.offset)
    strides = list(strides) if strides is not None else list(vi.stride)
    comps = []
    for c in range(min(f.n_components, 3)):
        plane, poff, ps, ws, hs = f.plane[c], f.poffset[c], f.pixel_stride[c], f.w_sub[c], f.h_sub[c]
        idx = [offs[plane] + (yi >> hs)[:, None] * strides[plane] + poff + (xi >> ws)[None, :] * ps for yi in ys for xi in xs]
        comps.append((idx, f.depth[c], f.shift[c]))
    c = vi.colorimetry
    full = int(c.range) == 1                # GST_VIDEO_COLOR_RANGE_0_255 (its name starts with a digit: not exposed)
    # The stream's own matrix (desktop review, 26 Dec: BT.2020 was read as BT.709). An HDR transfer (PQ or HLG) is
    # refused, by name, rather than shown washed out: the booth has no tone mapping.
    M = GstVideo.VideoColorMatrix
    k = {M.BT601: (0.299, 0.114), M.SMPTE240M: (0.212, 0.087), M.BT2020: (0.2627, 0.0593)}.get(c.matrix, (0.2126, 0.0722))
    T = GstVideo.VideoTransferFunction
    if c.transfer in tuple(getattr(T, n) for n in ("SMPTE2084", "ARIB_STD_B67") if hasattr(T, n)):
        return None
    kind = "yuv" if flags & int(GstVideo.VideoFormatFlags.YUV) else "gray" if flags & int(GstVideo.VideoFormatFlags.GRAY) else "rgb"
    if kind == "gray" and int(c.range) == 0:  # unknown range for grey: GStreamer's default for GRAY8 is full
        full = True
    return {"name": f.name, "kind": kind, "le": bool(flags & int(GstVideo.VideoFormatFlags.LE)), "comps": comps,
            "full": full, "k": k, "place": (tw, th, x0, y0)}


def to_rgb(data, spec) -> np.ndarray:
    """One decoded frame to the booth's W x H RGB, 2 x 2 supersampled, in the stream's own range and matrix."""
    buf = np.frombuffer(data, np.uint8)
    vals = []
    for idx, depth, shift in spec["comps"]:
        acc = 0.0
        for ix in idx:
            if depth <= 8:
                v = buf[ix].astype(np.float32)
            else:
                lo, hi = buf[ix].astype(np.uint16), buf[ix + 1].astype(np.uint16)
                v = (((hi << 8) | lo) if spec["le"] else ((lo << 8) | hi)) >> shift
                v = v.astype(np.float32) / (1 << (depth - 8))
            acc = acc + v
        vals.append(acc / len(idx))
    if spec["kind"] == "yuv":
        y, u, v = vals[0], vals[1] - 128, vals[2] - 128
        if not spec["full"]:
            y, u, v = (y - 16) * (255 / 219), u * (255 / 224), v * (255 / 224)
        kr, kb = spec["k"]
        kg = 1 - kr - kb
        r, b = y + 2 * (1 - kr) * v, y + 2 * (1 - kb) * u
        g = y - (2 * kb * (1 - kb) / kg) * u - (2 * kr * (1 - kr) / kg) * v
        rgb = np.stack([r, g, b], axis=-1)
    elif spec["kind"] == "gray":
        g = vals[0] if spec["full"] else (vals[0] - 16) * (255 / 219)
        rgb = np.repeat(g[..., None], 3, axis=-1)
    else:
        rgb = np.stack(vals[:3], axis=-1)
    tw, th, x0, y0 = spec["place"]
    out = np.zeros((H, W, 3), np.uint8)
    out[y0:y0 + th, x0:x0 + tw] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    return out


class LiveLayers:
    """The live inputs the booth may offer, their newest frames, and whether each may be mixed now.

    sources: sid -> fallback label (the input's own name); problem(sid) -> reason or None (the engine's checks);
    name(sid) -> the connected guest's stage name or None; caller(sid) -> the connected guest's code hash or None."""

    def __init__(self, sources: dict[str, str], problem, name=lambda sid: None, caller=lambda sid: None):
        self.sids = list(sources)
        self.fallback = dict(sources)
        self._problem = problem
        self._name = name
        self._caller = caller
        self._frames: dict[str, tuple[str, np.ndarray]] = {}     # sid -> (caller hash it came from, frame)
        self._lock = threading.Lock()
        self.formats: dict[str, str] = {}      # sid -> a picture format the booth cannot read (said, not guessed)
        self.error: str | None = None          # kept for the status shape; per-input faults are in self.faults
        self.faults: dict[str, str] = {}       # sid -> why its last frame copy failed; cleared by the next good one

    def names(self) -> tuple[str, ...]:
        return tuple(key(s) for s in self.sids)

    def label(self, k: str) -> str:
        sid = k.removeprefix(PREFIX)
        n = self._name(sid)
        return f"Live: {n}" if n else f"Live input {self.fallback.get(sid, sid)}"

    def credit(self, k: str) -> str | None:
        """The guest's name for the on-air credit; None if the portal gave no name (then nobody is credited)."""
        return self._name(k.removeprefix(PREFIX))

    def problem(self, k: str) -> str | None:
        """Why this live layer cannot be mixed now, or None."""
        sid = k.removeprefix(PREFIX)
        if sid not in self.fallback:
            return "not a live input of this engine"
        if sid in self.faults:
            return f"picture could not be read: {self.faults[sid]}"
        why = self._problem(sid)
        if why:
            return why
        if sid in self.formats:
            return f"picture format {self.formats[sid]} cannot be mixed here"
        with self._lock:
            got = self._frames.get(sid)
        if got is None:
            return "no picture yet"
        if got[0] != self._caller(sid):
            return "no picture yet from this guest"
        return None

    def frame(self, k: str) -> np.ndarray | None:
        """The newest frame from the guest connected now, or None (drawn black) whenever the layer may not be mixed."""
        if self.problem(k) is not None:
            return None
        with self._lock:
            got = self._frames.get(k.removeprefix(PREFIX))
        return got[1] if got is not None and got[0] == self._caller(k.removeprefix(PREFIX)) else None

    # -- frames, from a probe on each input's vtap (installed by the engine through Source.vprobes)
    def probe_for(self, sid: str):
        from gi.repository import Gst
        st = {"next": 0.0, "caps": None, "spec": None}

        def probe(pad, info):
            now = time.monotonic()
            if now < st["next"]:
                return Gst.PadProbeReturn.OK
            st["next"] = now + 1 / FPS
            h = self._caller(sid)
            if not h or self._problem(sid) is not None:        # not mixable now: nothing is copied, nothing kept
                with self._lock:
                    self._frames.pop(sid, None)
                return Gst.PadProbeReturn.OK
            try:
                caps = pad.get_current_caps()
                if caps is None:
                    return Gst.PadProbeReturn.OK
                gi_video()
                from gi.repository import GstVideo
                buf = info.get_buffer()
                meta = GstVideo.buffer_get_video_meta(buf)
                n = 4
                layout = (tuple(meta.offset)[:n], tuple(meta.stride)[:n]) if meta is not None else None
                ident = (caps.to_string(), layout)                # the buffer's own layout, when it has one
                if ident != st["caps"]:
                    vi = GstVideo.VideoInfo.new_from_caps(caps)
                    st["caps"] = ident
                    st["spec"] = sampler(vi, *(layout or (None, None)))
                    if st["spec"] is None:
                        hdr = vi.colorimetry.transfer in tuple(getattr(GstVideo.VideoTransferFunction, n)
                                                               for n in ("SMPTE2084", "ARIB_STD_B67")
                                                               if hasattr(GstVideo.VideoTransferFunction, n))
                        self.formats[sid] = f"{vi.finfo.name} HDR (PQ or HLG)" if hdr else vi.finfo.name
                    else:
                        self.formats.pop(sid, None)
                if st["spec"] is None:
                    return Gst.PadProbeReturn.OK
                ok, m = buf.map(Gst.MapFlags.READ)
                if not ok:
                    return Gst.PadProbeReturn.OK
                try:
                    frame = to_rgb(m.data, st["spec"])
                finally:
                    buf.unmap(m)
                with self._lock:
                    self._frames[sid] = (h, frame)
                self.faults.pop(sid, None)            # a good frame ends an earlier fault on this input
            except Exception as e:                    # never the input's problem: this one layer stays black
                why = f"frame copy failed ({type(e).__name__})"
                if self.faults.get(sid) != why:
                    log.error("booth live layer %s: %s", sid, e)
                self.faults[sid] = why
                st["caps"] = None                     # read the layout afresh with the next frame
                with self._lock:
                    self._frames.pop(sid, None)
            return Gst.PadProbeReturn.OK
        return probe

    def start(self, Gst) -> None:          # frames come from the inputs' own pipelines: nothing to start
        pass

    def stop(self, Gst) -> None:
        with self._lock:
            self._frames.clear()


def gi_video():
    import gi
    try:
        gi.require_version("GstVideo", "1.0")
    except ValueError:
        pass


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
