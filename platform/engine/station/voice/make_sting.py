"""An original sound for each 2027 ident (Director, 30 Dec: the ident in the engine, with a sting): 10 s, the length of
the ident file (8 s of motion and 2 s held on the mark). Made only from synthesis, deterministic, no samples:

- a soft bloom of the station bed's own chord (A-major add9: A2 E3 B3 C#4 E4) as the ident cuts in, swelling under it
  and dying away on the mark;
- a quiet tick for each tab or step of the cascade, a 16th apart, exactly when it moves on screen;
- a low, round thump (a sine falling from 110 to 48 Hz) on each move, and a last one as the ident lands on its mark.

The times follow station/sets/sets.html's idents (120 BPM). Mastered to -29 LUFS: the engine's leveller adds at most
+9 dB, so it plays at about -20 LUFS on air, under the programme's -14.

    python3 make_sting.py <fog|fog-night|window|spectrum> out.wav
"""
import struct
import sys

import numpy as np

SR, T = 48000, 10.0
N = int(SR * T)
t = np.arange(N) / SR
CASCADE = 0.125
# (cascade starts, number of layers, moves): from the idents in sets.html
CUES = {
    "fog": ([1.0], 4, [4.0, 6.0], 7.0),             # tabs out at 1.0; the move at 4.0; back to the page at 6.0, held from 7.0
    "window": ([0.2], 3, [2.0, 4.0, 6.0], 6.0),     # windows out at 0.2; moves at 2, 4, 6 (whole at 6)
    "spectrum": ([0.2], 3, [2.0, 4.0, 6.0], 6.0),   # steps rise at 0.2; moves at 2, 4, 6
}
CUES["fog-night"] = CUES["fog"]


def env(start, attack, decay):
    x = t - start
    e = np.where(x < 0, 0.0, np.where(x < attack, x / max(attack, 1e-4), np.exp(-(x - attack) / decay)))
    return e


def thump(start, amp):
    x = np.clip(t - start, 0, None)
    f = 48 + 62 * np.exp(-x / 0.05)                     # 110 Hz falling to 48 Hz
    phase = 2 * np.pi * np.cumsum(f) / SR
    return amp * np.sin(phase) * env(start, 0.004, 0.22)


def tick(start, amp, pan):
    tone = np.sin(2 * np.pi * 2600 * t) * 0.6 + np.sin(2 * np.pi * 5200 * t) * 0.2
    m = amp * tone * env(start, 0.001, 0.018)
    return m * (1 - pan), m * (1 + pan)


def main(look: str, out: str) -> None:
    starts, layers, moves, rest = CUES[look]
    L = np.zeros(N); R = np.zeros(N)
    # the bloom: the bed's chord, swelling from the cut and dying away on the mark
    swell = np.clip(t / 1.2, 0, 1) ** 2 * np.exp(-np.clip(t - rest, 0, None) / 1.1)
    rng = np.random.default_rng(66)
    for f, a in ((110, .30), (164.8, .22), (246.9, .12), (277.2, .10), (329.6, .08)):
        for ch, det in ((L, -0.15), (R, 0.15)):
            ch += a * swell * np.sin(2 * np.pi * (f + det) * t + rng.uniform(0, 2 * np.pi))
    # the cascade: a tick per layer, a 16th apart
    for s in starts:
        for i in range(layers):
            l, r = tick(s + i * CASCADE, 0.22, (i - (layers - 1) / 2) * 0.25)
            L += l; R += r
    # a thump on each move; the last lands on the mark
    for k, m in enumerate(moves):
        th = thump(m, 0.9 if k == len(moves) - 1 else 0.6)
        L += th; R += th
    th = thump(0.0, 0.5)                                  # the cut in
    L += th; R += th
    fade = np.clip((T - t) / 0.6, 0, 1)                    # nothing at the file's end
    out_ = np.stack([L * fade, R * fade], axis=1).astype(np.float32)
    out_ *= 0.5 / max(1e-6, float(np.abs(out_).max()))
    raw = out_.astype("<f4").tobytes()
    fmt = struct.pack("<HHIIHH", 3, 2, SR, SR * 8, 8, 32)
    with open(out, "wb") as fh:
        fh.write(b"RIFF" + struct.pack("<I", 4 + 8 + len(fmt) + 8 + len(raw)) + b"WAVE")
        fh.write(b"fmt " + struct.pack("<I", len(fmt)) + fmt)
        fh.write(b"data" + struct.pack("<I", len(raw)) + raw)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
