"""Beat-grid timing on real music: how close a mix's analysed grid (<mix>.beatgrid.json) sits to the music's beats.

    <python with librosa and scipy> vj_grid_music_check.py MIX.wav [MIX.wav ...]

Each grid is measured against detectors it does not use. The grid's refine() snaps beats to low-end (kick) rises, so
checking it against kicks would be circular. Instead:
  - phase: onsets of the percussive part over the full spectrum (kick, snare, hats; librosa HPSS, onset-strength
    peaks at 1.5 ms steps; on known beats the detector reads +3.6 ms, p95 4.7 ms). For each grid beat with an onset
    within +-100 ms, the signed offset onset - beat. Median |offset| and p95 against the Smart VJ addendum's limits
    (<= 50 ms median, <= 100 ms p95);
  - measured over three 5-minute windows (early, middle, late); the grid itself is built from the whole mix;
  - coverage: the share of measured grid beats with such an onset (beatless passages have none: shown, not judged);
  - steadiness: each beat's distance from a straight line fitted through its 16 neighbours (a DJ mix holds tempo,
    so a large deviation is a grid error, not the music).
Prints one line per mix and a JSON summary per mix (MIX.timing.json).
"""
import json
import sys
from pathlib import Path

import numpy as np

LIMIT_MEDIAN_MS, LIMIT_P95_MS, WINDOW_S, WINDOW_LEN_S = 50.0, 100.0, 0.100, 300.0


def measure(audio: str) -> dict:
    import librosa
    grid = json.loads(Path(audio + ".beatgrid.json").read_text())   # the engine's sidecar name (vj_grid.sidecar_for)
    beats = np.array(grid["beats"], float)
    # Three windows (early, middle, late), WINDOW_LEN_S each: HPSS over a whole hour needs several GB.
    dur = float(grid.get("duration_s") or beats[-1])
    on_all, inside = [], np.zeros(len(beats), bool)
    for frac in (0.15, 0.5, 0.85):
        t0 = max(0.0, min(dur - WINDOW_LEN_S, dur * frac - WINDOW_LEN_S / 2))
        y, sr = librosa.load(audio, sr=22050, mono=True, offset=t0, duration=WINDOW_LEN_S)
        _, perc = librosa.effects.hpss(y)
        hop = 32                                               # 1.5 ms
        env = librosa.onset.onset_strength(y=perc, sr=sr, hop_length=hop)
        on = librosa.onset.onset_detect(onset_envelope=env, sr=sr, hop_length=hop, backtrack=False, units="time")
        on_all.extend((on + t0).tolist())
        inside |= (beats >= t0 + WINDOW_S) & (beats <= t0 + len(y) / sr - WINDOW_S)
    on = np.array(sorted(on_all))
    idx = np.searchsorted(on, beats)
    near = np.full(len(beats), np.nan)
    for i, (b, k) in enumerate(zip(beats, idx)):
        if not inside[i]:
            continue
        cands = [on[j] - b for j in (k - 1, k) if 0 <= j < len(on)]
        if cands:
            d = min(cands, key=abs)
            if abs(d) <= WINDOW_S:
                near[i] = d
    have = ~np.isnan(near)
    measured = int(inside.sum())
    off_ms = near[have] * 1000
    dev = []
    for i in range(8, len(beats) - 8):
        k = np.arange(i - 8, i + 9)
        a, c = np.polyfit(k, beats[k], 1)
        dev.append(abs(beats[i] - (a * i + c)) * 1000)
    dev = np.array(dev) if dev else np.zeros(1)
    r = {"mix": Path(audio).name, "tempo_bpm": grid.get("tempo_bpm"), "beats": int(len(beats)),
         "beats_measured": measured, "coverage": round(float(have.sum() / max(1, measured)), 3),
         "phase_median_abs_ms": round(float(np.median(np.abs(off_ms))), 1) if len(off_ms) else None,
         "phase_p95_abs_ms": round(float(np.percentile(np.abs(off_ms), 95)), 1) if len(off_ms) else None,
         "phase_median_signed_ms": round(float(np.median(off_ms)), 1) if len(off_ms) else None,
         "steadiness_median_ms": round(float(np.median(dev)), 1), "steadiness_p95_ms": round(float(np.percentile(dev, 95)), 1)}
    r["pass"] = bool(len(off_ms) and r["phase_median_abs_ms"] <= LIMIT_MEDIAN_MS and r["phase_p95_abs_ms"] <= LIMIT_P95_MS)
    return r


if __name__ == "__main__":
    for mix in sys.argv[1:]:
        r = measure(mix)
        Path(mix + ".timing.json").write_text(json.dumps(r, indent=1))
        print(("PASS " if r["pass"] else "FAIL ") + f"{r['mix']}: {r['tempo_bpm']} BPM, phase |median| {r['phase_median_abs_ms']} ms, "
              f"p95 {r['phase_p95_abs_ms']} ms (signed median {r['phase_median_signed_ms']}), coverage {r['coverage']:.0%}, "
              f"steadiness median {r['steadiness_median_ms']} / p95 {r['steadiness_p95_ms']} ms", flush=True)
