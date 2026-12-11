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
A report (<out>.json) records tempo, beats, phrases, every cut with its reason, and the photosafe result of the output.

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
    onset = librosa.onset.onset_strength(y=y, sr=sr)
    tempo, beat_frames = librosa.beat.beat_track(onset_envelope=onset, sr=sr, units="frames")
    beats = librosa.frames_to_time(beat_frames, sr=sr).tolist()
    if len(beats) < BEATS_PER_BAR * 2:
        raise SystemExit(f"{audio}: no usable beat found (tempo {float(np.atleast_1d(tempo)[0]):.1f})")
    # Downbeat phase estimate: the phase of the bar whose beats carry the strongest onsets (kick emphasis).
    strength = [float(onset[min(f, len(onset) - 1)]) for f in beat_frames]
    phase = max(range(BEATS_PER_BAR), key=lambda k: sum(strength[k::BEATS_PER_BAR]))
    bars = beats[phase::BEATS_PER_BAR]
    if phase:
        bars = [0.0] + bars                       # the partial bar before the first downbeat
    # Loudness per bar (RMS), normalised over the mix: sections are relative to this mix, not absolute.
    rms = librosa.feature.rms(y=y)[0]
    rms_t = librosa.frames_to_time(range(len(rms)), sr=sr)
    edges = bars + [duration]
    bar_energy = []
    for a, b in zip(edges[:-1], edges[1:]):
        m = (rms_t >= a) & (rms_t < b)
        bar_energy.append(float(rms[m].mean()) if m.any() else 0.0)
    lo, hi = np.percentile(bar_energy, 10), np.percentile(bar_energy, 90)
    norm = [float(min(1.0, max(0.0, (e - lo) / (hi - lo)))) if hi > lo else 0.5 for e in bar_energy]
    return {"duration_s": round(duration, 3), "tempo_bpm": round(float(np.atleast_1d(tempo)[0]), 2),
            "beats": [round(b, 4) for b in beats], "downbeat_phase": phase,
            "bars": [round(b, 4) for b in bars], "bar_energy": [round(e, 3) for e in norm]}


# ---------------------------------------------------------------- plan
def plan(a: dict, clips: dict, looks: list[str] | None, seed: int = 66) -> list[dict]:
    """Cuts on bar lines: per phrase when quiet, every four bars when loud. Returns segments with frame bounds."""
    pool = {k: c for k, c in clips.items() if not looks or set(c.get("looks", [])) & set(looks)}
    if not pool:
        raise SystemExit("no admitted clip matches the artist's looks")
    rng = random.Random(seed)
    bars, energy, duration = a["bars"], a["bar_energy"], a["duration_s"]
    cuts, i = [], 0
    while i < len(bars):
        phrase = energy[i:i + BARS_PER_PHRASE]
        level = sum(phrase) / len(phrase)
        step = BARS_PER_PHRASE // 2 if level >= 0.6 else BARS_PER_PHRASE
        for j in range(i, min(i + BARS_PER_PHRASE, len(bars)), step):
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


# ---------------------------------------------------------------- render
def render(segments: list[dict], clips: dict, audio: str, out: str, seconds: float | None, preset: str) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="beatsync-"))
    parts = []
    for n, s in enumerate(segments):
        p = tmp / f"s{n:05d}.ts"
        start = round(random.Random(n).uniform(0, 3), 2)   # vary the entry point into a clip a little
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-stream_loop", "-1", "-ss", str(start), "-i",
                        clips[s["clip"]]["file"], "-an",
                        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1",
                        "-frames:v", str(s["frames"]), "-c:v", "libx264", "-preset", preset, "-crf", "20",
                        "-pix_fmt", "yuv420p", "-g", str(FPS * 2), "-f", "mpegts", str(p)], check=True)
        parts.append(p)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    dur = ["-t", str(seconds)] if seconds else []
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), *dur, "-i", audio,
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
                    "-shortest", "-movflags", "+faststart", out], check=True)
    for p in parts:
        p.unlink()
    lst.unlink()
    tmp.rmdir()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("audio"); ap.add_argument("out")
    ap.add_argument("--clips", required=True); ap.add_argument("--looks", default="")
    ap.add_argument("--seconds", type=float); ap.add_argument("--preset", default="veryfast")
    ap.add_argument("--engine", default=str(Path(__file__).resolve().parents[2] / "engine"))
    args = ap.parse_args()
    clips = json.loads(Path(args.clips).read_text())
    looks = [x.strip() for x in args.looks.split(",") if x.strip()] or None
    a = analyse(args.audio, args.seconds)
    segs = plan(a, clips, looks)
    render(segs, clips, args.audio, args.out, args.seconds, args.preset)
    report = {"audio": Path(args.audio).name, "looks": looks, "tempo_bpm": a["tempo_bpm"], "duration_s": a["duration_s"],
              "beats": len(a["beats"]), "bars": len(a["bars"]), "downbeat_phase": a["downbeat_phase"],
              "cuts": len(segs), "segments": segs}
    sys.path.insert(0, args.engine)
    try:
        from club66_engine.photosafe import analyse as photosafe
        report["photosafe"] = photosafe(Path(args.out), seconds=min(600.0, a["duration_s"]))
    except Exception as e:                          # the check is required before air; record why it did not run
        report["photosafe"] = {"error": repr(e)}
    Path(args.out + ".json").write_text(json.dumps(report, indent=1))
    ps = report["photosafe"]
    print(f"{args.out}: {a['tempo_bpm']} BPM, {len(a['bars'])} bars, {len(segs)} cuts on bar lines; photosafe "
          f"{ps.get('flashes_per_s', ps)}")


if __name__ == "__main__":
    main()
