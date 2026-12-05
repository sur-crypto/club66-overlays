"""Photosensitivity analysis shared by the library builder and the acquisition worker (Visual Programming 05).

Counts flashes (pairs of opposing luminance changes of at least 0.10) per second in each cell of a 4x4 grid,
following the WCAG 2.3.1 general-flash idea; measures peak brightness and contrast. Callers set their own
rule: CLUB66's generated clips also cap brightness; acquired clips must stay under 3 flashes per second.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


def transitions(series, threshold: float = 0.10) -> int:
    """Opposing luminance changes of at least `threshold` from the last extreme (a flash is a pair).
    Direction-agnostic from the first frame: a clip that starts bright and drops is counted like one that rises."""
    turns, ext, direction = 0, float(series[0]), 0
    for v in series[1:]:
        v = float(v)
        if direction == 0:
            if abs(v - ext) >= threshold:
                direction, ext, turns = (1 if v > ext else -1), v, turns + 1
        elif direction == 1:
            if v > ext:
                ext = v
            elif ext - v >= threshold:
                direction, ext, turns = -1, v, turns + 1
        else:
            if v < ext:
                ext = v
            elif v - ext >= threshold:
                direction, ext, turns = 1, v, turns + 1
    return turns


def analyse(path: Path, seconds: float = 60.0, fps: float = 30.0) -> dict:
    import numpy as np
    w, h = 64, 36
    raw = subprocess.run(["ffmpeg", "-v", "error", "-t", str(seconds), "-i", str(path), "-vf", f"fps={fps},scale={w}:{h},format=gray",
                          "-f", "rawvideo", "-"], check=True, capture_output=True, timeout=300).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(float) / 255.0
    if len(frames) < 2:
        raise ValueError("too few frames to analyse")
    cells = frames.reshape(len(frames), 4, h // 4, 4, w // 4).mean(axis=(2, 4))
    worst = 0.0
    for i in range(4):
        for j in range(4):
            worst = max(worst, (transitions(cells[:, i, j]) / 2) / (len(cells) / fps))
    diffs = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    return {"flashes_per_s": round(float(worst), 2), "peak": round(float(frames.max()), 2),
            "contrast": round(float(frames.max(axis=(1, 2)).mean() - frames.min(axis=(1, 2)).mean()), 2),
            "motion": round(float(min(1.0, diffs.mean() * 12)), 2),               # 0 still .. 1 very busy
            "brightness": round(float(frames.mean()), 2),
            "loop_seam": round(float(np.abs(frames[0] - frames[-1]).mean()), 3)}   # small = seamless loop


def summary(m: dict) -> str:
    return (f"max {m['flashes_per_s']:.2f} flashes/s in any grid cell; peak brightness {m['peak']:.2f}; "
            f"contrast {m['contrast']:.2f}")
