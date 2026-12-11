"""An original, quiet station bed that repeats exactly every 168 s (12 x the 14 s station picture), so the loop has
no seam. Every component completes a whole number of cycles in 168 s: chord partials, their slow swells, and an
'air' texture made of noise whose spectrum holds only multiples of 1/168 Hz. Deterministic (fixed seed).

    python3 make_bed.py bed.wav
"""
import sys
import numpy as np
import soundfile as sf

SR, T = 48000, 168
N = SR * T
t = np.arange(N) / SR
rng = np.random.default_rng(1866)


def per(f):                      # nearest frequency that completes whole cycles in T
    return round(f * T) / T


out = np.zeros((N, 2))
# a soft A-major-add9 pad (A2 E3 B3 C#4 E4), each partial slightly detuned left/right, slow independent swells
for f, a in ((110, .30), (164.8, .22), (246.9, .12), (277.2, .10), (329.6, .08)):
    for ch, det in ((0, -0.12), (1, 0.12)):
        ff = per(f + det)
        swell = 0.55 + 0.45 * np.sin(2 * np.pi * per(1 / rng.choice([21, 24, 28, 42])) * t + rng.uniform(0, 2 * np.pi))
        out[:, ch] += a * swell * np.sin(2 * np.pi * ff * t + rng.uniform(0, 2 * np.pi))
# 'air': periodic noise, pink-ish, band 200-3000 Hz, very low
for ch in (0, 1):
    spec = np.zeros(N // 2 + 1, complex)
    freqs = np.fft.rfftfreq(N, 1 / SR)
    band = (freqs > 200) & (freqs < 3000)
    spec[band] = (1 / np.sqrt(freqs[band])) * np.exp(1j * rng.uniform(0, 2 * np.pi, band.sum()))
    noise = np.fft.irfft(spec, N)
    out[:, ch] += 0.06 * noise / np.abs(noise).max()
out /= np.abs(out).max()
sf.write(sys.argv[1], (out * 0.5).astype(np.float32), SR, subtype="FLOAT")
