"""Safety delay for the programme output (spec 07): hold, release, and dump to safe content.

The programme's encoded FLV tags wait here for `delay_s` before they go to the destination
(Twitch connection or recording). The operator watches the live programme (pre-delay) and a
post-delay monitor shows what viewers are receiving.

Kill or Dump replaces everything not yet sent with the safe stream: a second, cheap encoder
that always encodes the safe slate and silence. Its tags for the same span of time take the
place of the programme's, starting at a safe keyframe with its own codec headers, so viewers
see the slate where the unsafe material would have been, with no gap. The programme then
resumes after a short settling time (frames already in the compositor and encoder when the
cut to the slate was made are still the old picture), at a keyframe forced for that moment,
after its own codec headers; the live safe stream covers the settling time. Stop drops
everything held. Released timestamps only ever increase per stream.

Timestamps: both encoders run in one pipeline, but each muxer counts from its own first
tag, so the safe stream's timestamps are mapped onto the programme's by their arrival times.
"""

from __future__ import annotations

import collections
import statistics
import threading
import time

from gi.repository import Gst

VIDEO, AUDIO, SCRIPT = 9, 8, 18
SETTLE_S = 0.8          # after a dump, the programme resumes only with frames encoded this much later


# ---------------------------------------------------------------- FLV tag helpers (pure bytes)
def tag_info(data: bytes) -> dict | None:
    """Type, timestamp (ms), keyframe and codec-header flags of one FLV tag."""
    if len(data) < 13 or data[0] not in (VIDEO, AUDIO, SCRIPT):
        return None
    ts = (data[4] << 16 | data[5] << 8 | data[6]) | (data[7] << 24)
    t = data[0]
    key = t == VIDEO and (data[11] >> 4) == 1
    seqhdr = (t == VIDEO and data[11] & 0x0F == 7 and data[12] == 0) or \
             (t == AUDIO and (data[11] >> 4) == 10 and data[12] == 0)
    return {"type": t, "ts": ts, "key": key, "seqhdr": seqhdr}


def with_ts(data: bytes, ts_ms: int) -> bytes:
    ts_ms = max(0, int(ts_ms)) & 0xFFFFFFFF
    b = bytearray(data)
    b[4], b[5], b[6], b[7] = (ts_ms >> 16) & 0xFF, (ts_ms >> 8) & 0xFF, ts_ms & 0xFF, (ts_ms >> 24) & 0xFF
    return bytes(b)


def headers_from_caps(caps) -> list[bytes]:
    """The video and audio codec-header tags carried in an FLV stream's caps."""
    out = []
    if caps is None:
        return out
    st = caps.get_structure(0)
    if not st.has_field("streamheader"):
        return out
    val = st.get_value("streamheader")
    for buf in val:
        ok, info = buf.map(Gst.MapFlags.READ)
        if not ok:
            continue
        data = bytes(info.data)
        buf.unmap(info)
        ti = tag_info(data)
        if ti and ti["seqhdr"]:
            out.append(data)
    out.sort(key=lambda d: 0 if d[0] == VIDEO else 1)
    return out


def _bytes(buf) -> bytes:
    ok, info = buf.map(Gst.MapFlags.READ)
    try:
        return bytes(info.data) if ok else b""
    finally:
        if ok:
            buf.unmap(info)


class DelayLine:
    """Holds programme tags for delay_s, then hands them to `sink(data: bytes, header: bool)`."""

    def __init__(self, delay_s: float, sink, force_keyframe=lambda: None, clock=time.monotonic):
        self.delay_s = float(delay_s)
        self.sink = sink                       # callable(bytes, is_header)
        self.force_keyframe = force_keyframe
        self.clock = clock
        self.q: collections.deque = collections.deque()      # (due, bytes, header)
        self.safe: collections.deque = collections.deque()   # (arrival, bytes, info)
        self.main_caps = self.safe_caps = None
        self.cv = threading.Condition()
        self.need_key = False                  # after a dump: programme resumes at a keyframe
        self.need_headers = False              # ... preceded by its own codec headers
        self._main_pts: collections.deque = collections.deque(maxlen=60)   # (arrival_ms, ts)
        self._safe_pts: collections.deque = collections.deque(maxlen=60)
        self.dumps = 0
        self.last_dump: float | None = None
        self.replaced: list[tuple[float, float]] = []     # arrival spans replaced (for the post-delay monitor)
        self.substitute_until = 0.0            # live safe tags replace the programme until then
        self._last_ts: dict[int, int] = {}
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True, name="delay-line")
        self._thread.start()

    # ---------------------------------------------------------------- input (streaming threads)
    def push_main(self, sample) -> None:
        if self.main_caps is None:
            self.main_caps = sample.get_caps()
        buf = sample.get_buffer()
        data = _bytes(buf)
        ti = tag_info(data)
        # Only true stream headers (file header, metadata, codec settings) go out at once; the muxer
        # also flags its first media frames as headers, and those must be delayed like any other.
        header = buf.has_flags(Gst.BufferFlags.HEADER) and (data[:3] == b"FLV" or not ti or ti["seqhdr"]
                                                              or ti["type"] == SCRIPT)
        now = self.clock()
        if ti and ti["type"] == VIDEO:
            self._main_pts.append((now * 1000, ti["ts"]))
        with self.cv:
            if header:
                self.q.append((now, data, True))           # stream start: pass on at once
            else:
                if now < self.substitute_until:
                    return                                  # still the old picture in the pipeline
                if self.need_key:
                    if not (ti and ti["type"] == VIDEO and ti["key"]):
                        return
                    self.need_key = False
                    if self.need_headers:
                        self.need_headers = False
                        for h in headers_from_caps(self.main_caps):
                            self.q.append((now + self.delay_s, with_ts(h, ti["ts"]), False))
                self.q.append((now + self.delay_s, data, False))
            self.cv.notify()

    def push_safe(self, sample) -> None:
        if self.safe_caps is None:
            self.safe_caps = sample.get_caps()
        buf = sample.get_buffer()
        if buf.has_flags(Gst.BufferFlags.HEADER):
            return
        data = _bytes(buf)
        ti = tag_info(data)
        if not ti:
            return
        now = self.clock()
        if ti["type"] == VIDEO:
            self._safe_pts.append((now * 1000, ti["ts"]))
        with self.cv:
            self.safe.append((now, data, ti))
            while self.safe and self.safe[0][0] < now - self.delay_s - 3:
                self.safe.popleft()
            if now < self.substitute_until and ti["type"] != SCRIPT:
                self.q.append((now + self.delay_s, with_ts(data, ti["ts"] + self._offset_ms()), False))
                self.cv.notify()

    # ---------------------------------------------------------------- operator actions
    def _offset_ms(self) -> float:
        """Programme timestamp minus safe timestamp at the same moment."""
        if not self._main_pts or not self._safe_pts:
            return 0.0
        m = statistics.median(ts - at for at, ts in self._main_pts)
        s = statistics.median(ts - at for at, ts in self._safe_pts)
        return m - s

    def dump(self) -> dict:
        """Replace everything not yet sent with the safe stream for the same time span."""
        now = self.clock()
        off = self._offset_ms()
        with self.cv:
            held = [e for e in self.q if not e[2]]
            frontier = (held[0][0] - self.delay_s) if held else now
            self.q = collections.deque(e for e in self.q if e[2])
            safe = [e for e in self.safe if frontier <= e[0] <= now]
            start = next((k for k, e in enumerate(safe) if e[2]["type"] == VIDEO and e[2]["key"]), None)
            n = 0
            if start is not None:
                first_ts = safe[start][2]["ts"] + off
                due0 = safe[start][0] + self.delay_s
                for h in headers_from_caps(self.safe_caps):
                    self.q.append((due0, with_ts(h, first_ts), False))
                for at, data, ti in safe[start:]:
                    if ti["type"] == SCRIPT:
                        continue
                    self.q.append((at + self.delay_s, with_ts(data, ti["ts"] + off), False))
                    n += 1
            self.need_key = self.need_headers = True
            self.substitute_until = now + SETTLE_S
            self.dumps += 1
            self.last_dump = time.time()
            self.replaced.append((frontier, now + SETTLE_S))
            self.replaced = self.replaced[-20:]
            self.cv.notify()
        t = threading.Timer(SETTLE_S + 0.05, self.force_keyframe)   # resume point: a fresh programme keyframe
        t.daemon = True
        t.start()
        return {"replaced_s": round(now - frontier, 2), "safe_tags": n}

    def clear(self) -> None:
        """Stop: drop everything held; output resumes at a keyframe."""
        with self.cv:
            self.q = collections.deque(e for e in self.q if e[2])
            self.need_key = True
            self.cv.notify()

    def held_s(self) -> float:
        with self.cv:
            held = [e for e in self.q if not e[2]]
            return round(self.clock() - (held[0][0] - self.delay_s), 2) if held else 0.0

    def was_replaced(self, arrival: float) -> bool:
        return any(a <= arrival <= b for a, b in self.replaced)

    # ---------------------------------------------------------------- release
    def _run(self):
        while not self._stop:
            with self.cv:
                if not self.q:
                    self.cv.wait(0.5)
                    continue
                due, data, header = self.q[0]
                wait = due - self.clock()
                if wait > 0:
                    self.cv.wait(min(wait, 0.5))
                    continue
                self.q.popleft()
            if not header:
                ti = tag_info(data)
                if ti and ti["type"] in (VIDEO, AUDIO):
                    last = self._last_ts.get(ti["type"], -1)
                    if ti["ts"] <= last:
                        if ti["type"] == AUDIO and not ti["seqhdr"]:
                            continue                        # overlap at a switch: drop a few ms of sound
                        data = with_ts(data, last + 1)      # video and codec headers: nudge forward
                        ti["ts"] = last + 1
                    self._last_ts[ti["type"]] = ti["ts"]
            try:
                self.sink(data, header)
            except Exception:
                pass

    def stop(self):
        self._stop = True
        with self.cv:
            self.cv.notify()
