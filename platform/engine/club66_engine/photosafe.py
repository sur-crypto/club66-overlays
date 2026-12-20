"""Photosensitivity analysis shared by the library builder, the acquisition worker and loop uploads (Visual Programming 05).

Counts flashes (pairs of opposing luminance changes of at least 0.10) in each cell of a 4x4 grid, following the WCAG
2.3.1 / ITU-R BT.1702 general-flash idea, and reports the worst rate in ANY one-second window over the whole clip
(up to MAX_SECONDS). Saturated red is counted separately and more strictly (changes of at least 0.20 in red where the
cell is saturated red), as in the Visual Booth's live gate. Also measures peak brightness and contrast. Callers set
their own rule: CLUB66's generated clips also cap brightness; the flash policy (D-016) decides what a rate means.

Until 20 Dec the rate was a cell's flashes divided by the first 60 s: a short burst of strobing in a longer clip
averaged out under the limit (peer review, 20 Dec). Measurements made before then are re-taken with
`python -m club66_engine.acquire remeasure`.
"""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path

GRID = 4
LUMA = (0.2126, 0.7152, 0.0722)
RED_SHARE, RED_THRESHOLD = 0.8, 0.20
MAX_SECONDS = 600


def transition_frames(series, threshold: float = 0.10) -> list[int]:
    """Indexes of the frames where an opposing luminance change of at least `threshold` from the last extreme
    completes (a flash is a pair). Direction-agnostic from the first frame."""
    out, ext, direction = [], float(series[0]), 0
    for i, v in enumerate(series[1:], 1):
        v = float(v)
        if direction == 0:
            if abs(v - ext) >= threshold:
                direction, ext = (1 if v > ext else -1), v
                out.append(i)
        elif direction == 1:
            if v > ext:
                ext = v
            elif ext - v >= threshold:
                direction, ext = -1, v
                out.append(i)
        else:
            if v < ext:
                ext = v
            elif v - ext >= threshold:
                direction, ext = 1, v
                out.append(i)
    return out


def worst_second(frames: list[int], fps: float) -> float:
    """Most flashes (transition pairs) in any one-second window."""
    best, lo, span = 0, 0, int(round(fps))
    for hi in range(len(frames)):
        while frames[hi] - frames[lo] >= span:
            lo += 1
        best = max(best, hi - lo + 1)
    return best / 2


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


def analyse(path: Path, seconds: float = MAX_SECONDS, fps: float = 30.0) -> dict:
    import numpy as np
    w, h = 64, 36
    size = w * h * 3
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-t", str(seconds), "-i", str(path), "-vf",
                             f"fps={fps},scale={w}:{h},format=rgb24", "-f", "rawvideo", "-"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    timer = threading.Timer(300, proc.kill)
    timer.start()
    luma, red, peaks, lows, diffs = [], [], [], [], []
    first = prev = None
    total = 0.0
    lw = np.array(LUMA, np.float32)
    try:
        while True:
            raw = proc.stdout.read(size)
            if len(raw) < size:
                break
            rgb = np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0
            gray = rgb @ lw
            c = rgb.reshape(GRID, h // GRID, GRID, w // GRID, 3).mean(axis=(1, 3))          # 4x4x3
            luma.append((c @ lw).ravel())
            share = c[:, :, 0] / (c.sum(axis=2) + 1e-6)
            red.append(np.where(share >= RED_SHARE, c[:, :, 0], 0.0).ravel())
            peaks.append(float(gray.max()))
            lows.append(float(gray.min()))
            total += float(gray.mean())
            if prev is not None:
                diffs.append(float(np.abs(gray - prev).mean()))
            first = gray if first is None else first
            prev = gray
        proc.wait(timeout=30)
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.kill()
    if proc.returncode not in (0, None) and len(luma) < 2:
        raise subprocess.CalledProcessError(proc.returncode, "ffmpeg", stderr=proc.stderr.read())
    if len(luma) < 2:
        raise ValueError("too few frames to analyse")
    L, R = np.array(luma), np.array(red)
    lum = max(worst_second(transition_frames(L[:, k]), fps) for k in range(GRID * GRID))
    redf = max(worst_second(transition_frames(R[:, k], RED_THRESHOLD), fps) for k in range(GRID * GRID))
    mean = max(len(transition_frames(L[:, k])) / 2 for k in range(GRID * GRID)) / (len(L) / fps)
    return {"flashes_per_s": round(float(max(lum, redf)), 2), "luma_flashes_per_s": round(float(lum), 2),
            "red_flashes_per_s": round(float(redf), 2), "mean_flashes_per_s": round(float(mean), 2),
            "seconds": round(len(L) / fps, 1), "peak": round(max(peaks), 2),
            "contrast": round(float(np.mean(np.array(peaks) - np.array(lows))), 2),
            "motion": round(float(min(1.0, float(np.mean(diffs)) * 12)), 2),               # 0 still .. 1 very busy
            "brightness": round(total / len(L), 2),
            "loop_seam": round(float(np.abs(first - prev).mean()), 3)}                     # small = seamless loop


def summary(m: dict) -> str:
    red = f" (saturated red {m['red_flashes_per_s']:.2f}/s)" if m.get("red_flashes_per_s") else ""
    return (f"max {m['flashes_per_s']:.2f} flashes/s in any one second in any grid cell{red}; "
            f"peak brightness {m['peak']:.2f}; contrast {m['contrast']:.2f}")
