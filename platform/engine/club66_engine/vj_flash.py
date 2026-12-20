"""Live photosensitivity gate for the Visual Booth's composite (Smart VJ addendum 06; review blocker PB-2).

Individual clips are checked when they are admitted (photosafe.py), but blends, effects and beat-quantised cuts can
make flashes that no single source contains. This gate looks at every composite frame before it is sent, with the
same rule as the clip check: a flash is a pair of opposing luminance changes of at least 0.10, counted in each cell of
a 4x4 grid; no cell may exceed 3 flashes in any one second. Saturated red is counted separately and more strictly
(changes of at least 0.20 in red where one side is saturated red, under the same limit), following the WCAG 2.3.1
red-flash idea.

Policy (Director, 20 Dec: blocking strobes is excessive for music-led programming; a warning on the club66.tv event
page suffices). CLUB66_FLASH_POLICY, default "warn":
  warn   every frame is still measured; a frame over the limit is let through and counted as a warning (status shows
         it, the engine raises a warning in Master Control). Nothing is withheld, latched or cut.
  block  check() returns a reason when the frame would break the limit. The caller must not send that frame: the
         booth then latches a fault and the engine falls back to safe picture with the music unchanged.
It is a conservative heuristic, not a compliance certification (ITU-R BT.1702 assessment remains a release item).
"""
from __future__ import annotations

import os
from collections import deque

import numpy as np

GRID = 4
POLICIES = ("warn", "block")


def flash_policy() -> str:
    """The engine's flash policy (CLUB66_FLASH_POLICY): "warn" (default) or "block"."""
    p = os.environ.get("CLUB66_FLASH_POLICY", "warn")
    if p not in POLICIES:
        raise ValueError(f"CLUB66_FLASH_POLICY={p!r}: warn or block")
    return p
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


class _Cell:
    """Incremental version of photosafe.transitions() for one cell, keeping the times of the transitions."""
    __slots__ = ("ext", "direction", "times")

    def __init__(self):
        self.ext, self.direction, self.times = None, 0, deque()

    def would_turn(self, v: float, threshold: float) -> tuple[bool, float, int]:
        if self.ext is None:
            return False, v, 0
        if self.direction == 0:
            if abs(v - self.ext) >= threshold:
                return True, v, (1 if v > self.ext else -1)
            return False, self.ext, 0
        if self.direction == 1:
            if v > self.ext:
                return False, v, 1
            if self.ext - v >= threshold:
                return True, v, -1
            return False, self.ext, 1
        if v < self.ext:
            return False, v, -1
        if v - self.ext >= threshold:
            return True, v, 1
        return False, self.ext, -1


class FlashGate:
    def __init__(self, fps: float = 30.0, max_flashes: float = 3.0, threshold: float = 0.10,
                 red_threshold: float = 0.20, window_s: float = 1.0, policy: str = "block"):
        if policy not in POLICIES:
            raise ValueError(f"flash policy {policy!r}")
        self.policy = policy
        self.warnings = 0           # warn: episodes over the limit (at most one counted per window)
        self.last_warning, self.last_warning_t = None, None
        self.fps, self.max_turns = float(fps), int(2 * max_flashes)
        self.threshold, self.red_threshold, self.window = threshold, red_threshold, window_s
        self.luma = [_Cell() for _ in range(GRID * GRID)]
        self.red = [_Cell() for _ in range(GRID * GRID)]
        self.frames = 0
        self.trips = 0
        self.worst = 0.0            # highest flashes per second seen in any cell over a 1 s window

    def reset(self) -> None:
        """After a cut to safe picture or a reset: history restarts (the safe picture itself is checked material)."""
        self.luma = [_Cell() for _ in range(GRID * GRID)]
        self.red = [_Cell() for _ in range(GRID * GRID)]

    @staticmethod
    def cells(frame: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        a = np.asarray(frame)
        if a.ndim != 3 or a.shape[2] < 3:
            raise ValueError("expected an RGB frame")
        # Only 16 cell averages are needed. A regular lattice of points, an equal number inside each cell (at most
        # 13 x 24 per cell), keeps the cell boundaries exact and a 1080p frame well under a millisecond.
        h, w = a.shape[:2]
        ny, nx = GRID * min(13, max(1, h // GRID)), GRID * min(24, max(1, w // GRID))
        ys = ((np.arange(ny) + 0.5) * h / ny).astype(int)
        xs = ((np.arange(nx) + 0.5) * w / nx).astype(int)
        rgb = a[np.ix_(ys, xs)][:, :, :3].astype(np.float32) / (255.0 if a.dtype == np.uint8 else 1.0)
        c = rgb.reshape(GRID, ny // GRID, GRID, nx // GRID, 3).mean(axis=(1, 3))          # 4x4x3
        luma = (c @ LUMA).ravel()
        total = c.sum(axis=2).ravel() + 1e-6
        red_share = c[:, :, 0].ravel() / total
        # red level counts only where the cell is saturated red (share >= 0.8); elsewhere it reads as no red
        red = np.where(red_share >= 0.8, c[:, :, 0].ravel(), 0.0)
        return luma, red

    def check(self, frame: np.ndarray, t: float | None = None) -> str | None:
        """t: the frame's presentation time in seconds when known (a monitor that may drop frames); else frame count."""
        t = self.frames / self.fps if t is None else float(t)
        luma, red = self.cells(frame)
        plan = []
        for kind, series, cells, thr in (("flash", luma, self.luma, self.threshold),
                                         ("red flash", red, self.red, self.red_threshold)):
            for i, cell in enumerate(cells):
                while cell.times and t - cell.times[0] >= self.window:
                    cell.times.popleft()
                turn, ext, direction = cell.would_turn(float(series[i]), thr)
                n = len(cell.times) + (1 if turn else 0)
                self.worst = max(self.worst, n / 2 / self.window)
                if turn and n > self.max_turns:
                    reason = f"{kind}: {n / 2:.1f} in one second in a screen area (limit {self.max_turns / 2:.0f})"
                    if self.policy == "block":
                        self.trips += 1
                        return reason
                    if self.last_warning_t is None or t - self.last_warning_t >= self.window:
                        self.warnings += 1
                    self.last_warning, self.last_warning_t = reason, t       # warn: measured, let through
                plan.append((cell, turn, ext, direction))
        for cell, turn, ext, direction in plan:             # only a frame that passes changes the history
            cell.ext, cell.direction = ext, direction
            if turn:
                cell.times.append(t)
        self.frames += 1
        return None

    def status(self) -> dict:
        return {"rule": "4x4 cells, opposing changes >= 0.10 (red >= 0.20), max 3 flashes in any second",
                "policy": self.policy, "frames": self.frames, "trips": self.trips, "warnings": self.warnings,
                "last_warning": self.last_warning, "worst_per_s": round(self.worst, 2)}
