#!/usr/bin/env python3
"""Beat-synced picture for a prerecorded mix (plan of record, Visuals track; offline, no engine change).

    python beatsync.py <mix audio> <out.mp4> --clips clips.json [--looks "optical geometry,fosfora"] [--seconds N]

The mix's tempo, beats and an estimated downbeat phase are taken from the audio (librosa). Beats are grouped into
bars of four and phrases of eight bars. Each phrase gets an energy level from the mix's loudness. The picture cuts
only on bar lines: once per phrase in quiet sections, every four bars in loud ones. Each cut takes a clip from the
artist's looks whose own energy suits the section, never repeating one of the last few. Segments are rendered
frame-exact (cut frame = round(time x 30)), so cuts stay on the beat over a full hour. The result is muxed with the
untouched mix audio: the engine plays it as a recorded set, picture and sound in one file, in sync from the first frame.

clips.json: {"<id>": {"file": "path.mp4", "looks": ["fosfora", ...], "energy": 0.0-1.0}, ...}, only admitted clips.
The mix is brought to the engine's loudness target (-14 LUFS, true peak under -1 dBTP) in two passes, by gain alone
where possible; the report says whether any limiting was needed. A report (<out>.json) records tempo, beats, phrases,
every cut with its reason, the loudness before and after, and the photosafe result of the output.

Limits, stated plainly: the downbeat is an estimate (the bar phase with the strongest onsets), not a confirmed
downbeat. Tempo changes inside a mix are followed beat by beat, but phrase lengths assume 4/4. No flashes are added:
the only luminance changes are cuts at least one bar apart.
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

FPS = 30
W, H = 1920, 1080
BEATS_PER_BAR = 4
BARS_PER_PHRASE = 8
RECENT = 3                      # a clip is not reused within the last N cuts (if the pool allows)


# ---------------------------------------------------------------- analysis
def analyse(audio: str, seconds: float | None = None) -> dict:
    import librosa
    import numpy as np
    y, sr = librosa.load(audio, sr=22050, mono=True, duration=seconds)
    duration = len(y) / sr
    # Beats from the low end (kick and bass), so the grid locks to the kick rather than to off-beat hi-hats.
    onset = librosa.onset.onset_strength(y=y, sr=sr, n_mels=24, fmax=220)
    tempo, beat_frames = librosa.beat.beat_track(onset_envelope=onset, sr=sr, units="frames")
    raw = refine(librosa.frames_to_time(beat_frames, sr=sr).tolist(), y, sr)
    if len(raw) < BEATS_PER_BAR * 2:
        raise SystemExit(f"{audio}: no usable beat found (tempo {float(np.atleast_1d(tempo)[0]):.1f})")
    beats = fill_grid(raw, duration)
    # Loudness per beat (RMS): drives section changes and per-bar energy.
    rms = librosa.feature.rms(y=y)[0]
    rms_t = librosa.frames_to_time(range(len(rms)), sr=sr)
    edges = beats + [duration]
    beat_e = []
    for a_, b_ in zip(edges[:-1], edges[1:]):
        m = (rms_t >= a_) & (rms_t < b_)
        beat_e.append(float(rms[m].mean()) if m.any() else 0.0)
    changes = section_changes(beat_e)
    # Downbeat phase: section changes (drops, breakdowns) land on downbeats; tie-break with onset strength per beat.
    strength = [float(onset[min(int(librosa.time_to_frames(b, sr=sr)), len(onset) - 1)]) for b in beats]
    phase = max(range(BEATS_PER_BAR), key=lambda k: (sum(1 for c in changes if c % BEATS_PER_BAR == k),
                                                       sum(strength[k::BEATS_PER_BAR])))
    bar_beats = list(range(phase, len(beats), BEATS_PER_BAR))
    if phase:
        bar_beats = [0] + bar_beats                # the partial bar before the first downbeat
    bars = [beats[i] for i in bar_beats]
    # A section change is snapped to its nearest bar; the planner restarts its phrase count there.
    section_bars = sorted({min(range(len(bar_beats)), key=lambda j: abs(bar_beats[j] - c)) for c in changes})
    bar_energy = []
    for j, i in enumerate(bar_beats):
        k = bar_beats[j + 1] if j + 1 < len(bar_beats) else len(beats)
        bar_energy.append(sum(beat_e[i:k]) / max(1, k - i))
    lo, hi = np.percentile(bar_energy, 10), np.percentile(bar_energy, 90)
    norm = [float(min(1.0, max(0.0, (e - lo) / (hi - lo)))) if hi > lo else 0.5 for e in bar_energy]
    return {"duration_s": round(duration, 3), "tempo_bpm": round(float(np.atleast_1d(tempo)[0]), 2),
            "beats": [round(b, 4) for b in beats], "beats_detected": len(raw), "downbeat_phase": phase,
            "bars": [round(b, 4) for b in bars], "bar_energy": [round(e, 3) for e in norm],
            "section_bars": section_bars}


def refine(raw: list[float], y, sr: int, window: float = 0.06) -> list[float]:
    """Snap each tracked beat to the kick's actual onset. The tracker works in 23 ms frames and favours one steady
    period, so on a mix its beats drift by up to a frame or two from the kick. Here: the low end only (below 200 Hz,
    zero-phase filter, so no delay), its loudness every 2.9 ms, and the steepest rise within 60 ms of each beat. A beat
    with no clear rise near it (a breakdown, a beatless intro) keeps the tracker's time."""
    import librosa
    import numpy as np
    from scipy.signal import butter, sosfiltfilt
    low = sosfiltfilt(butter(4, 200, "low", fs=sr, output="sos"), y)
    hop = 64
    env = librosa.feature.rms(y=low, frame_length=256, hop_length=hop, center=True)[0]
    rise = np.maximum(0.0, np.diff(env, prepend=env[0]))
    t = librosa.frames_to_time(np.arange(len(rise)), sr=sr, hop_length=hop)
    floor = float(np.median(rise[rise > 0])) if (rise > 0).any() else 0.0
    out: list[float] = []
    sure: list[bool] = []
    for b in raw:
        hit = False
        m = np.flatnonzero(np.abs(t - b) <= window)
        if len(m):
            k = int(m[np.argmax(rise[m])])
            if rise[k] > 4 * floor and (not out or t[k] - out[-1] > 0.15):
                b, hit = float(t[k]), True
        if not out or b - out[-1] > 0.15:
            out.append(b)
            sure.append(hit)
    # Between two confirmed kicks, unconfirmed beats (a breakdown) are spaced evenly: the tracker's own spacing there
    # follows its rounded tempo and drifts by several ms a beat.
    known = [i for i, ok in enumerate(sure) if ok]
    for a, b in zip(known, known[1:]):
        if b - a > 1:
            for i in range(a + 1, b):
                out[i] = out[a] + (out[b] - out[a]) * (i - a) / (b - a)
    return out


def fill_grid(raw: list[float], duration: float) -> list[float]:
    """The tracker's beats, with gaps (beatless intros, breakdowns) filled from the local beat length, and the grid
    extended back to the start and on to the end, so bars keep counting through passages without a kick."""
    def local(i):                                  # median of the beat lengths around position i
        d = sorted(raw[j + 1] - raw[j] for j in range(max(0, i - 8), min(len(raw) - 1, i + 8)))
        return d[len(d) // 2]
    out = []
    period = local(0)
    t = raw[0]
    while t - period > -0.05:                       # back to the start
        t -= period
        out.insert(0, max(0.0, t))
    for i, b in enumerate(raw):
        out.append(b)
        if i + 1 < len(raw):
            p = local(i)
            gap = raw[i + 1] - b
            k = round(gap / p) - 1
            for n in range(1, k + 1):               # missing beats, evenly spaced
                out.append(b + gap * n / (k + 1))
    period = local(len(raw) - 2)
    while out[-1] + period < duration - 0.05:       # on to the end
        out.append(out[-1] + period)
    return out


def section_changes(beat_e: list[float], span: int = 8) -> list[int]:
    """Beats where the music changes section: loudness over the next `span` beats differs strongly from the last
    `span` (drops, breakdowns, intro to main). Local maxima of that contrast, at least two bars apart."""
    import numpy as np
    e = np.asarray(beat_e)
    if len(e) < 2 * span + 1:
        return []
    scale = float(np.percentile(e, 90) - np.percentile(e, 10)) or 1.0
    nov = np.zeros(len(e))
    for i in range(span, len(e) - span):
        nov[i] = abs(e[i:i + span].mean() - e[i - span:i].mean()) / scale
    out = []
    for i in range(span, len(e) - span):
        if nov[i] >= 0.35 and nov[i] == nov[max(0, i - span):i + span + 1].max():
            if not out or i - out[-1] >= 2 * BEATS_PER_BAR:
                out.append(i)
    return out


# ---------------------------------------------------------------- plan
def plan(a: dict, clips: dict, looks: list[str] | None, seed: int = 66) -> list[dict]:
    """Cuts on bar lines: per phrase when quiet, every four bars when loud. Returns segments with frame bounds."""
    pool = {k: c for k, c in clips.items() if not looks or set(c.get("looks", [])) & set(looks)}
    if not pool:
        raise SystemExit("no admitted clip matches the artist's looks")
    rng = random.Random(seed)
    bars, energy, duration = a["bars"], a["bar_energy"], a["duration_s"]
    # Phrases of eight bars, restarted at every section change so a cut always lands on a drop or breakdown.
    starts = sorted(set(a.get("section_bars", [])) | {0})
    cuts = []
    for n, s0 in enumerate(starts):
        s1 = starts[n + 1] if n + 1 < len(starts) else len(bars)
        i = s0
        while i < s1:
            phrase = energy[i:min(i + BARS_PER_PHRASE, s1)]
            level = sum(phrase) / len(phrase)
            step = BARS_PER_PHRASE // 2 if level >= 0.6 else BARS_PER_PHRASE
            for j in range(i, min(i + BARS_PER_PHRASE, s1), step):
                cuts.append((j, level))
            i += BARS_PER_PHRASE
    recent: list[str] = []
    segments = []
    for n, (bar_i, level) in enumerate(cuts):
        t0 = bars[bar_i]
        t1 = bars[cuts[n + 1][0]] if n + 1 < len(cuts) else duration
        ranked = sorted(pool, key=lambda k: (k in recent, abs(pool[k].get("energy", 0.5) - level), rng.random()))
        pick = ranked[0]
        recent = (recent + [pick])[-min(RECENT, max(1, len(pool) - 1)):]
        f0, f1 = round(t0 * FPS), round(t1 * FPS)
        if f1 > f0:
            segments.append({"clip": pick, "t0": round(t0, 4), "t1": round(t1, 4), "frames": f1 - f0, "bar": bar_i,
                             "section_energy": round(level, 2),
                             "why": f"bar {bar_i + 1}, {'loud: 4-bar cuts' if level >= 0.6 else 'phrase cut'}; "
                                    f"clip energy {pool[pick].get('energy', 0.5)} vs section {level:.2f}"})
    return segments


# ---------------------------------------------------------------- loudness
TARGET_I, TARGET_TP = -14.0, -1.0          # the engine's own target (-14 LUFS, peaks under -1 dBTP)


def loudness_filter(audio: str, seconds: float | None) -> tuple[str, dict]:
    """Two-pass EBU R128 normalisation (ffmpeg loudnorm): pass 1 measures, pass 2 applies. linear=true asks for pure
    gain; ffmpeg falls back to gentle dynamic processing only when gain alone would push true peaks over -1 dBTP."""
    import re
    dur = ["-t", str(seconds)] if seconds else []
    p = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", *dur, "-i", audio, "-af",
                        f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = json.loads(re.findall(r"\{[^{}]*\}", p.stderr)[-1])
    lra = min(50.0, max(11.0, float(m["input_lra"]) + 1.0))   # wide enough that gain alone can be used
    f = (f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA={lra}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
         f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:"
         f"linear=true:print_format=json")
    return f, {"input_lufs": float(m["input_i"]), "input_true_peak_db": float(m["input_tp"]),
               "input_lra": float(m["input_lra"]), "target_lufs": TARGET_I, "ceiling_dbtp": TARGET_TP}


# ---------------------------------------------------------------- render
def render(segments: list[dict], clips: dict, audio: str, out: str, seconds: float | None, preset: str,
           normalise: bool = True) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="beatsync-"))
    parts = []
    for n, s in enumerate(segments):
        p = tmp / f"s{n:05d}.ts"
        start = round(random.Random(n).uniform(0, 3), 2)   # vary the entry point into a clip a little
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-stream_loop", "-1", "-ss", str(start), "-i",
                        clips[s["clip"]]["file"], "-an",
                        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1",
                        "-frames:v", str(s["frames"]), "-c:v", "libx264", "-preset", preset, "-crf", "22", "-maxrate", "10M", "-bufsize", "20M",
                        "-pix_fmt", "yuv420p", "-g", str(FPS * 2), "-f", "mpegts", str(p)], check=True)
        parts.append(p)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    dur = ["-t", str(seconds)] if seconds else []
    loud: dict = {"normalised": False}
    af = []
    if normalise:
        flt, loud = loudness_filter(audio, seconds)
        af = ["-af", flt]
    p = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), *dur,
                        "-i", audio, "-map", "0:v", "-map", "1:a", "-c:v", "copy", *af, "-c:a", "aac", "-b:a", "256k",
                        "-ar", "48000", "-shortest", "-movflags", "+faststart", out], capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(p.stderr[-2000:])
    if normalise:
        import re
        r = json.loads(re.findall(r"\{[^{}]*\}", p.stderr)[-1])
        loud.update(normalised=True, output_lufs=float(r["output_i"]), output_true_peak_db=float(r["output_tp"]),
                    gain_db=round(float(r["output_i"]) - loud["input_lufs"], 2),
                    processing=r.get("normalization_type", "unknown"))   # linear = pure gain; dynamic = limiting used
    for part in parts:
        part.unlink()
    lst.unlink()
    tmp.rmdir()
    return loud


def write_grid(audio: str, engine: str) -> dict:
    """The Smart VJ beat grid for one mix: <mix>.beatgrid.json, made from the whole file (no excerpt)."""
    sys.path.insert(0, engine)
    from club66_engine.vj_grid import Grid, make_grid, sidecar_for
    grid = make_grid(analyse(audio), audio)
    Grid.from_dict(grid)                           # the engine must accept it
    sidecar_for(audio).write_text(json.dumps(grid))
    return grid


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "grid":
        # beatsync.py grid MIX [MIX ...]: beat grids only (for the live VJ console), no render
        gp = argparse.ArgumentParser(prog="beatsync.py grid")
        gp.add_argument("cmd"); gp.add_argument("mixes", nargs="+")
        gp.add_argument("--engine", default=str(Path(__file__).resolve().parents[2] / "engine"))
        ga = gp.parse_args()
        for mix in ga.mixes:
            g = write_grid(mix, ga.engine)
            print(f"{mix}.beatgrid.json: {g['tempo_bpm']} BPM, {len(g['beats'])} beats, {len(g['bars'])} bars, "
                  f"sections at bars {g['section_bars']}, sha256 {g['source']['sha256'][:12]}")
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("audio"); ap.add_argument("out")
    ap.add_argument("--clips", required=True); ap.add_argument("--looks", default="")
    ap.add_argument("--seconds", type=float); ap.add_argument("--preset", default="veryfast")
    ap.add_argument("--no-normalise", action="store_true", help="keep the mix's own level (the engine still levels it)")
    ap.add_argument("--engine", default=str(Path(__file__).resolve().parents[2] / "engine"))
    args = ap.parse_args()
    clips = json.loads(Path(args.clips).read_text())
    looks = [x.strip() for x in args.looks.split(",") if x.strip()] or None
    a = analyse(args.audio, args.seconds)
    segs = plan(a, clips, looks)
    loud = render(segs, clips, args.audio, args.out, args.seconds, args.preset, normalise=not args.no_normalise)
    report = {"audio": Path(args.audio).name, "looks": looks, "tempo_bpm": a["tempo_bpm"], "duration_s": a["duration_s"],
              "beats": len(a["beats"]), "beats_detected": a["beats_detected"], "bars": len(a["bars"]),
              "downbeat_phase": a["downbeat_phase"], "section_bars": a["section_bars"],
              "cuts": len(segs), "loudness": loud, "segments": segs}
    sys.path.insert(0, args.engine)
    try:
        from club66_engine.photosafe import analyse as photosafe
        report["photosafe"] = photosafe(Path(args.out), seconds=min(600.0, a["duration_s"]))
    except Exception as e:                          # the check is required before air; record why it did not run
        report["photosafe"] = {"error": repr(e)}
    Path(args.out + ".json").write_text(json.dumps(report, indent=1))
    ps = report["photosafe"]
    print(f"{args.out}: {a['tempo_bpm']} BPM, {len(a['bars'])} bars, {len(segs)} cuts on bar lines; photosafe "
          f"{ps.get('flashes_per_s', ps)}; loudness {loud.get('input_lufs')} -> {loud.get('output_lufs')} LUFS, "
          f"peak {loud.get('output_true_peak_db')} dBTP ({loud.get('processing', 'not normalised')})")


if __name__ == "__main__":
    main()
