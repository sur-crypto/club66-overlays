#!/usr/bin/env python3
# Usage: python3 stripes.py <video>...  (ITU-R BT.1702 regular-pattern check for the CLUB66 studies)
# Light-dark pairs along each column (vertical stripes from the rows) and each row of pixels, by hysteresis
# (a pair = a rise and a fall of at least 0.1 in relative luminance), over sampled frames.
import subprocess, sys, numpy as np
def frames(path, n=8, w=320, h=180):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={n}/8,scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.float32) / 255
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)
def pairs(line, step=0.1):
    lo = hi = line[0]; state = 0; n = 0
    for v in line[1:]:
        if state >= 0 and v < hi - step: state, lo = -1, v; n += 1
        elif state <= 0 and v > lo + step: state, hi = 1, v; n += 1
        hi = max(hi, v) if state >= 0 else hi; lo = min(lo, v) if state <= 0 else lo
        if state == -1: hi = v if v > hi else hi
    return n / 2
for path in sys.argv[1:]:
    Y = frames(path)
    col = max(np.mean([pairs(f[:, x]) > 5 for x in range(f.shape[1])]) for f in Y)
    row = max(np.mean([pairs(f[y, :]) > 5 for y in range(f.shape[0])]) for f in Y)
    print(f"{path}: columns with >5 pairs {col:.0%}, pixel rows with >5 pairs {row:.0%}")
