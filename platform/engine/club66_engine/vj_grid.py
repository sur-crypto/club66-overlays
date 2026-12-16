"""Beat grid of a prerecorded mix, read at the set's play position (Smart VJ staging).

Every TWO YEARS set is a prerecorded mix. Each one is analysed once, offline, when it arrives, with the beat-sync
renderer's analysis (platform/visuals/beatsync/beatsync.py, librosa in its own environment, never on the engine). The
result goes next to the mix as <mix>.beatgrid.json: beat and bar times on the file's own timeline, plus the bars where
the music changes section. During the show the booth reads the set's play position, so beat, bar and phrase come from
the analysis of the whole mix rather than from a live estimate of the last few seconds.

The grid is still an analysis: the downbeat phase and section changes are inferred from the music. Status says
"analysed grid", never certainty. A grid is used only for the exact file it was made from (size and SHA-256).

No GStreamer, no I/O on the streaming thread, no audio is touched.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

VERSION = 1
SUFFIX = ".beatgrid.json"
QUANTA = (0, 1, 4, 8, 16, 32, 64, 128)     # beats: instant, beat, bar, 2/4/8/16/32 bars (4/4)


def sidecar_for(mix: str | Path) -> Path:
    return Path(str(mix) + SUFFIX)


def file_identity(mix: str | Path) -> dict:
    p = Path(mix)
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return {"size": p.stat().st_size, "sha256": h.hexdigest()}


def make_grid(analysis: dict, mix: str | Path) -> dict:
    """The sidecar for one mix, from beatsync.analyse(mix) (whole file, no excerpt)."""
    beats, bars = analysis["beats"], analysis["bars"]
    return {"version": VERSION, "source": {"name": Path(mix).name, **file_identity(mix)},
            "duration_s": analysis["duration_s"], "tempo_bpm": analysis["tempo_bpm"],
            "beats": beats, "bars": bars, "section_bars": analysis.get("section_bars", []),
            "bar_energy": analysis.get("bar_energy", []), "analysis": "beatsync.analyse (librosa 0.11.0, low-band onsets)"}


@dataclass(frozen=True)
class Grid:
    beats: tuple[float, ...]
    bars: tuple[float, ...]
    sections: tuple[int, ...]          # bar indices where a section starts (phrases restart there)
    duration: float
    tempo: float
    name: str
    energy: tuple[float, ...] = ()     # per bar, 0 (quietest tenth of the mix) .. 1 (loudest tenth)

    @classmethod
    def from_dict(cls, d: dict) -> "Grid":
        if d.get("version") != VERSION:
            raise ValueError("unsupported beat grid version")
        beats = tuple(float(x) for x in d["beats"])
        bars = tuple(float(x) for x in d["bars"])
        duration = float(d["duration_s"])
        if len(beats) < 8 or len(bars) < 2:
            raise ValueError("beat grid too short")
        if any(not math.isfinite(x) for x in beats + bars) or not 0 < duration < 6 * 3600:
            raise ValueError("beat grid values out of range")
        if any(b <= a for a, b in zip(beats, beats[1:])) or any(b <= a for a, b in zip(bars, bars[1:])):
            raise ValueError("beat grid not strictly increasing")
        if beats[0] < -0.5 or beats[-1] > duration + 0.5:
            raise ValueError("beat grid outside the file")
        beat_set = {round(b, 4) for b in beats}
        if any(round(b, 4) not in beat_set for b in bars):
            raise ValueError("every bar must start on a beat")
        sections = tuple(sorted({int(j) for j in d.get("section_bars", []) if 0 <= int(j) < len(bars)} | {0}))
        energy = tuple(min(1.0, max(0.0, float(e))) for e in d.get("bar_energy", []))
        if energy and len(energy) != len(bars):
            raise ValueError("bar energy does not match the bars")
        return cls(beats, bars, sections, duration, float(d.get("tempo_bpm") or 0.0), str(d.get("source", {}).get("name", "")),
                   energy)

    def energy_at(self, pos: float) -> float:
        """Loudness of the bar playing at pos, 0..1; 0.5 when the grid carries none."""
        if not self.energy:
            return 0.5
        j = max(0, min(len(self.energy) - 1, bisect.bisect_right(self.bars, pos) - 1))
        return self.energy[j]

    def local_bpm(self, pos: float) -> float:
        i = min(max(bisect.bisect_right(self.beats, pos), 1), len(self.beats) - 1)
        return 60.0 / (self.beats[i] - self.beats[i - 1])

    def at(self, pos: float) -> dict:
        """Where the music is at file time pos: beat in bar (1-4), bar number (1-based), phase within the beat."""
        i = bisect.bisect_right(self.beats, pos) - 1
        j = bisect.bisect_right(self.bars, pos) - 1
        if i < 0 or j < 0:
            return {"beat": None, "bar": None, "phase": None, "bpm": round(self.local_bpm(pos), 2)}
        start = self.beats[i]
        nxt = self.beats[i + 1] if i + 1 < len(self.beats) else start + 60.0 / max(self.local_bpm(pos), 1e-6)
        beat_in_bar = i - bisect.bisect_left(self.beats, self.bars[j] - 1e-6)
        return {"beat": beat_in_bar % 4 + 1, "bar": j + 1, "phase": round((pos - start) / (nxt - start), 3),
                "bpm": round(self.local_bpm(pos), 2)}

    def next_boundary(self, pos: float, quantum: int) -> float | None:
        """File time of the next boundary strictly after pos; None when the set ends first.
        1 = next beat; 4 = next bar; 8..128 = the next bar that starts a 2..32-bar phrase, counting phrases from the
        last section change, so a phrase restarts at a drop or breakdown as the music does."""
        if quantum not in QUANTA:
            raise ValueError("quantization")
        if quantum == 0:
            return pos
        eps = 1e-3
        if quantum == 1:
            i = bisect.bisect_right(self.beats, pos + eps)
            return self.beats[i] if i < len(self.beats) else None
        span = quantum // 4                                   # bars per phrase
        j = bisect.bisect_right(self.bars, pos + eps)         # first bar after pos
        while j < len(self.bars):
            origin = self.sections[bisect.bisect_right(self.sections, j) - 1]
            if (j - origin) % span == 0 or j in self.sections:
                return self.bars[j]
            j += 1
        return None


def load_grid(mix: str | Path, verify: bool = True) -> Grid | None:
    """The mix's grid if its sidecar exists and was made from exactly this file; otherwise None (no grid)."""
    side = sidecar_for(mix)
    if not side.exists():
        return None
    d = json.loads(side.read_text())
    if verify:
        src = d.get("source") or {}
        if file_identity(mix) != {"size": src.get("size"), "sha256": src.get("sha256")}:
            raise ValueError(f"{side.name} was made from a different file")
    return Grid.from_dict(d)


class GridClock:
    """Beat clock following a playing set. position() returns (file position s or None, monotonic time of that
    reading). offset_s shifts every boundary later (positive) or earlier (negative): it corrects the difference
    between how long the booth's picture and the set's sound take to reach the programme (measured in the encoded
    recording; the safety delay applies equally to both and is not part of it)."""

    def __init__(self, grid: Grid, position, offset_s: float = 0.0):
        self.grid, self.position, self.offset_s = grid, position, float(offset_s)

    def _now_pos(self, now: float) -> float | None:
        pos, at = self.position()
        if pos is None:
            return None
        return pos + (now - at) - self.offset_s          # the file time the programme is carrying at `now`

    def status(self, now: float) -> dict:
        p = self._now_pos(now)
        if p is None:
            return {"source": "analysed grid", "locked": False, "bpm": None, "beat": None, "bar": None, "phase": None,
                    "set": self.grid.name}
        return {"source": "analysed grid", "locked": True, "set": self.grid.name, **self.grid.at(p)}

    def energy(self, now: float) -> float | None:
        p = self._now_pos(now)
        return None if p is None else self.grid.energy_at(p)

    def boundary(self, now: float, quantum: int) -> float | None:
        """Monotonic time at which the programme reaches the next boundary; None if the set ends first or is not
        playing."""
        p = self._now_pos(now)
        if p is None:
            return None
        t = self.grid.next_boundary(p, quantum)
        return None if t is None else now + (t - p)
