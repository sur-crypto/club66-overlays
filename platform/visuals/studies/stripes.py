#!/usr/bin/env python3
"""ITU-R BT.1702 regular-pattern check for CLUB66 loops and graphics.
Usage: python3 stripes.py <video>...

Down each pixel column and along each pixel row, it finds light-dark pairs by hysteresis (a rise and a fall of at
least 0.1 in relative luminance). It reports two shares:
- raw: lines with more than five pairs of any spacing;
- regular: lines with five or more consecutive pairs at a near-constant period (the spread of the periods under 30%
  of their mean).
BT.1702 concerns regular patterns: stripes, gratings, rows of like elements. So the decision uses "regular". Raw
counts type and unrelated stacked bands too, and over-counts graphics. The limits are 25% of the screen for a
pattern that moves other than smoothly one way, and 40% for a still one."""
import subprocess, sys
import numpy as np

def frames(path, n=8, w=320, h=180):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={n}/8,scale={w}:{h}", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.float32) / 255
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)

def rises(line, step=0.1):
    """Positions where the line rises by at least `step` after falling by at least `step` (hysteresis)."""
    lo = hi = line[0]; state = 0; out = []
    for i, v in enumerate(line[1:], 1):
        if state >= 0 and v < hi - step: state, lo = -1, v
        elif state <= 0 and v > lo + step:
            if state == -1: out.append(i)
            state, hi = 1, v
        if state == 1: hi = max(hi, v)
        if state == -1: lo = min(lo, v)
    return out

def classify(line):
    r = rises(line); periods = np.diff(r)
    raw = len(r) > 5
    regular = any(np.std(periods[k:k + 5]) < 0.3 * np.mean(periods[k:k + 5]) for k in range(0, len(periods) - 4))
    return raw, regular

def measure(path):
    Y = frames(path); worst = {"cols_raw": 0, "cols_regular": 0, "rows_raw": 0, "rows_regular": 0}
    for f in Y:
        c = [classify(f[:, x]) for x in range(f.shape[1])]; r = [classify(f[y, :]) for y in range(f.shape[0])]
        for key, vals in (("cols", c), ("rows", r)):
            worst[f"{key}_raw"] = max(worst[f"{key}_raw"], np.mean([v[0] for v in vals]))
            worst[f"{key}_regular"] = max(worst[f"{key}_regular"], np.mean([v[1] for v in vals]))
    return worst

if __name__ == "__main__":
    for path in sys.argv[1:]:
        w = measure(path)
        print(f"{path}: regular pattern in {w['cols_regular']:.0%} of columns, {w['rows_regular']:.0%} of rows "
              f"(raw >5 pairs: {w['cols_raw']:.0%} columns, {w['rows_raw']:.0%} rows)")
