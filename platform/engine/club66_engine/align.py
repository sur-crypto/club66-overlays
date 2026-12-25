"""Alignment delay for the programme music (CLUB66-ADD-VJ-AUDIO-2026-V1 §05, VJA-03). Staging only: part of the
programme pipeline only with CLUB66_VJ_ALIGN=1, and inert (0 ms) until an operator sets it.

For beat-critical audio-reactive visuals the addendum delays the music, before composition, by the calibrated
music-to-return-picture offset, so a guest VJ's picture and the sound it reacts to leave the engine together.
- Bounded: at most CLUB66_VJ_ALIGN_MAX_MS (1500 ms unless set; the Director's proposed maximum). A larger request
  is refused, never clipped.
- Not the safety delay: this stage sits before the encoder; the configured safety delay is untouched, after it.
- The VJs' music monitor is tapped before it: they keep hearing the music early.
- Engaging inserts silence for the new delay (a gap of that length, at a moment the operator chooses). Releasing
  drops the audio still held (a skip of the same length).
- Any kill, Stop, sound change, or a picture change away from the aligned VJ releases it at once (programme.apply).
  The held audio of a killed source is dropped, never aired (§05: purge on kill, no stale re-entry).

How: the programme sound leaves the pipeline into an appsink and comes back through an appsrc, each buffer re-stamped
by the delay. The stage itself holds the delayed audio and hands each buffer on only shortly before it is due (LEAD),
so releasing it discards what it holds. What has already been handed on (at most LEAD, 60 ms, and what sits in the
encoder, as without the alignment) still airs: a kill is as immediate as it is without the stage. The appsink is fed by
the speaker tap's tee, which shares buffers between branches, so a buffer is copied before its timestamps change.
"""
from __future__ import annotations

import os
import threading
import time
from collections import deque

from gi.repository import Gst

ENABLED = os.environ.get("CLUB66_VJ_ALIGN") == "1"
MAX_MS = int(os.environ.get("CLUB66_VJ_ALIGN_MAX_MS", "1500"))
TOLERANCE_NS = 2_000_000          # under 2 ms is jitter between buffers, not a gap or an overlap
SILENCE_NS = 20_000_000           # silence goes out in 20 ms buffers
LEAD_NS = 60_000_000              # a buffer is handed to the encoder 60 ms before it is due, no earlier


class AlignStage:
    def __init__(self, max_ms: int = MAX_MS):
        self.max_ms = max_ms
        self.ms = 0
        self.engaged_on: str | None = None       # the VJ input the music is aligned to
        self.engaged_audio: str | None = None    # and the sound it was aligned with
        self._target = 0
        self._end: int | None = None             # end of the last buffer sent, in running time
        self._lock = threading.Lock()
        self.inserted_ms = 0.0
        self.dropped_ms = 0.0
        self.log: deque[dict] = deque(maxlen=50)
        self.src = None
        self._caps_set = False
        self.bpf, self.rate = 4, 48000
        self.error = ""
        self._held: deque = deque()               # delayed buffers, in order, not yet handed on
        self._pushed_end: int | None = None
        self._gen = 0                              # bumped on every shorter delay: buffers taken before it are not sent
        self._stop = threading.Event()

    def attach(self, appsink, appsrc) -> None:
        self.src = appsrc
        appsink.connect("new-sample", self._on_sample)
        threading.Thread(target=self._pump, name="align-pump", daemon=True).start()

    def _now(self) -> int | None:
        clock = self.src.get_clock() if self.src is not None else None
        return None if clock is None else clock.get_time() - self.src.get_base_time()

    def _pump(self) -> None:
        """Hands each held buffer on once it is within LEAD of being due."""
        while not self._stop.wait(0.005):
            now = self._now()
            due = []
            with self._lock:
                while self._held and (now is None or self._held[0].pts <= now + LEAD_NS):
                    due.append(self._held.popleft())
                if due:
                    self._pushed_end = due[-1].pts + due[-1].duration
                gen = self._gen
            for b in due:
                if self._gen != gen:               # released while these were on their way: they never air
                    break
                self.src.emit("push-buffer", b)

    def stop(self) -> None:
        self._stop.set()

    def set(self, ms: int, why: str, on: str | None = None, audio: str | None = None) -> tuple[bool, str]:
        if type(ms) is not int or not 0 <= ms <= self.max_ms:
            return False, f"the alignment must be 0 to {self.max_ms} ms"
        purged = 0.0
        with self._lock:
            prev, self.ms, self._target = self.ms, ms, ms * 1_000_000
            self.engaged_on, self.engaged_audio = (on, audio) if ms else (None, None)
            if ms < prev:                       # a shorter delay: what is held past it never airs (purge on kill)
                self._gen += 1
                cut = (self._pushed_end or 0) + ms * 1_000_000 - LEAD_NS
                keep = deque(b for b in self._held if b.pts < cut) if ms else deque()
                purged = sum(b.duration for b in self._held if b not in keep) / 1e6
                self._held = keep
                self._end = (keep[-1].pts + keep[-1].duration) if keep else self._pushed_end
                self.dropped_ms += purged
        self.log.appendleft({"at": round(time.time(), 3), "from_ms": prev, "to_ms": ms, "why": why, "on": on,
                             "purged_ms": round(purged)})
        return True, ""

    def release(self, why: str) -> None:
        if self.ms:
            self.set(0, why)

    def _silence(self, start: int, end: int) -> None:
        t = start
        while t < end:
            d = min(SILENCE_NS, end - t)
            frames = max(1, int(d * self.rate / 1_000_000_000))
            b = Gst.Buffer.new_wrapped(bytes(frames * self.bpf))
            b.pts, b.duration = t, frames * 1_000_000_000 // self.rate
            self._held.append(b)
            t += b.duration
        self.inserted_ms += (end - start) / 1e6
        self._end = t

    def _on_sample(self, sink):
        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.OK
        try:
            b, seg = sample.get_buffer(), sample.get_segment()
            if not self._caps_set:
                st = sample.get_caps().get_structure(0)
                self.rate, self.bpf = st.get_int("rate")[1], 2 * st.get_int("channels")[1]      # S16LE
                self.src.set_property("caps", sample.get_caps())
                self._caps_set = True
            with self._lock:
                self._take(b, seg)
        except Exception as e:                                       # noqa: BLE001 - reported, never raised
            self.error = f"alignment: {e}"[:160]
        return Gst.FlowReturn.OK

    def _take(self, b, seg) -> None:
        """One buffer in: re-stamped by the delay, after silence for a longer delay or trimmed for a shorter one."""
        size = b.get_size()
        dur = b.duration if b.duration != Gst.CLOCK_TIME_NONE else size // self.bpf * 1_000_000_000 // self.rate
        rt = seg.to_running_time(Gst.Format.TIME, b.pts) if b.pts != Gst.CLOCK_TIME_NONE else Gst.CLOCK_TIME_NONE
        if rt is None or rt == Gst.CLOCK_TIME_NONE or rt < 0 or rt >= 1 << 62:
            self.dropped_ms += dur / 1e6               # no valid time: dropped, never followed by endless silence
            return
        pts = rt + self._target
        if self._end is not None and pts > self._end + TOLERANCE_NS:              # a longer delay: silence first
            gap = pts - self._end
            if gap <= self.max_ms * 1_000_000 + 100_000_000:
                self._silence(self._end, pts)
            else:                                      # a jump in the stream's own time: start again from it
                self.error = f"alignment: a {gap / 1e9:.1f} s jump in the sound's time, not filled"
                self._end = None
        if self._end is not None and pts < self._end - TOLERANCE_NS:              # shorter: drop the overlap
            over = self._end - pts
            if over >= dur:
                self.dropped_ms += dur / 1e6
                return
            cut = min(size, int(over * self.rate / 1_000_000_000) * self.bpf)
            out = Gst.Buffer.new_wrapped(b.extract_dup(cut, size - cut))
            self.dropped_ms += over / 1e6
            pts, dur = self._end, dur - over
        else:
            out = b.copy()                     # new metadata, same samples: the tap's other branches keep theirs
            if self._end is not None and abs(pts - self._end) <= TOLERANCE_NS:
                pts = self._end                # contiguous, as the encoder expects
        out.pts, out.duration, out.dts = pts, dur, Gst.CLOCK_TIME_NONE
        self._end = pts + dur
        self._held.append(out)

    def status(self) -> dict:
        return {"ms": self.ms, "max_ms": self.max_ms, "engaged_on": self.engaged_on, "held": len(self._held), "inserted_ms": round(self.inserted_ms),
                "dropped_ms": round(self.dropped_ms), "log": list(self.log)[:10], "error": self.error}
