"""Programme loudness: even levels from one artist to the next without touching the music's dynamics.

Gain only, never compression or limiting (the sample-level limiters available distort music). Two parts:

* Files (recorded sets, station clips) are measured once with ffmpeg's EBU R128 analyser when they load: integrated
  loudness and true peak. Taking one applies the gain that brings it to the target straight away.
* Everything else (live inputs) is levelled slowly while it plays, from the programme's own short-term level measured
  before the gain: towards the target by at most 0.5 dB a second, held still during quiet passages and breakdowns, and
  never so high that recent peaks would pass the ceiling.

Target -14 LUFS (streaming norm). The short-term level from GStreamer's level element is unweighted RMS, which reads
about 2 dB below LUFS on dance music; TARGET_RMS allows for that. Gain stays within -12..+9 dB.
"""

from __future__ import annotations

import math
import re
import subprocess
import threading
from collections import deque

TARGET_LUFS = -14.0
TARGET_RMS = -16.0           # unweighted RMS that corresponds to about -14 LUFS on full-range music
CEILING_DB = -1.0            # peaks after gain stay below this
MIN_GAIN, MAX_GAIN = -12.0, 9.0
SLEW_DB_PER_S = 0.5
QUIET_DB = -40.0             # below this (breakdown, silence, intro) the gain is held, never raised


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


class Leveller:
    """Decides the programme gain. Pure logic: fed measurements, returns a gain in dB."""

    def __init__(self):
        self.gain = 0.0
        self.source = None
        self.mode = "auto"                     # auto | fixed (a measured file) | off
        self.trim: dict[str, float] = {}       # operator trim per source, dB
        self._rms = deque(maxlen=30)           # 3 s of 100 ms readings
        self._peaks = deque(maxlen=100)        # 10 s of peaks
        self._last = None

    def switch(self, source: str, file_loudness: tuple[float, float] | None = None, off: bool = False) -> float:
        """A new source is on the audio bus. A measured file gets its gain at once; a live one starts from
        its last trim and is levelled as it plays."""
        self.source = source
        self._rms.clear(); self._peaks.clear(); self._last = None
        trim = self.trim.get(source, 0.0)
        if off:
            self.mode, self.gain = "off", 0.0
        elif file_loudness:
            lufs, peak = file_loudness
            want = TARGET_LUFS - lufs
            self.gain = clamp(min(want, CEILING_DB - peak), MIN_GAIN, MAX_GAIN) + trim
            self.mode = "fixed"
        else:
            self.mode = "auto"
            self.gain = clamp(self.gain, MIN_GAIN, MAX_GAIN)     # carry on from where the programme was
        return self.gain

    def measure(self, rms_db: float, peak_db: float, now: float) -> float:
        """One reading of the programme before the gain (dBFS). Returns the gain to use now."""
        if self.mode != "auto":
            return self.gain
        self._rms.append(rms_db); self._peaks.append(peak_db)
        dt = 0.1 if self._last is None else clamp(now - self._last, 0.0, 1.0)
        self._last = now
        if len(self._rms) < 10:                                    # one second before the first move
            return self.gain
        mean = lambda xs: 10 * math.log10(sum(10 ** (r / 10) for r in xs) / len(xs))
        level = mean(self._rms)
        if rms_db < QUIET_DB or level < QUIET_DB or mean(list(self._rms)[-10:]) < QUIET_DB:
            return self.gain                                       # never pump up a breakdown or silence, even as it starts
        want = TARGET_RMS - level + self.trim.get(self.source, 0.0)
        want = min(want, CEILING_DB - max(self._peaks))            # recent peaks stay under the ceiling
        want = clamp(want, MIN_GAIN, MAX_GAIN)
        step = SLEW_DB_PER_S * dt
        self.gain += clamp(want - self.gain, -step * 4 if want < self.gain else -step, step)   # down faster than up
        return self.gain

    def status(self) -> dict:
        return {"mode": self.mode, "gain_db": round(self.gain, 1), "source": self.source,
                "trim_db": round(self.trim.get(self.source, 0.0), 1) if self.source else 0.0}


def measure_file(path: str, timeout: float = 900) -> tuple[float, float] | None:
    """EBU R128 integrated loudness (LUFS) and true peak (dBTP) of a file, or None if it cannot be measured."""
    try:
        r = subprocess.run(["ffmpeg", "-nostats", "-hide_banner", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    tail = r.stderr[r.stderr.rfind("Summary:"):] if "Summary:" in r.stderr else ""
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
    p = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", tail)
    if not i:
        return None
    lufs = float(i.group(1))
    peak = float(p.group(1)) if p and p.group(1) != "-inf" else -1.0
    return (lufs, peak) if lufs > -70 else None


def measure_in_background(path: str, done) -> None:
    threading.Thread(target=lambda: done(measure_file(path)), daemon=True, name="loudness").start()
