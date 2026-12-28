#!/usr/bin/env python3
"""Render the CLUB66 studies as seamless 1080p loops and measure each one (offline; no engine change).

    python3 render_studies.py <out dir> [study ...]

Each study (shaders/*.fs, ISF generators) is rendered for exactly one loop with render.cjs, in a CLUB66 palette from
the engine's Chromatic Signal palettes, its "drive" breathing slowly once per loop, with motion blur where things move
fast. Then photosafe.analyse (the clip library's own check) measures flashes, brightness and motion, and a full-size
colour seam check compares the last frame to the first, straight from the renderer. PASS: under 3 flashes a second
and a seam no bigger than 1.5 times the ordinary frame steps beside it. A loop goes to the library only through the
usual admission (load-loops.sh, photosafe, review). Writes <out>/report.json.
"""
import json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "engine"))
from club66_engine.photosafe import analyse, summary   # noqa: E402
from club66_engine.signal import PALETTES              # noqa: E402

# study -> (palette, loop seconds, sub-frames): each loop is the shader's own loopSeconds, so it is seamless; sub-frames
# (motion blur) where things move fast. Palettes chosen for contrast on black (review, 27 Dec: no near-single-colour
# palettes, nothing close to the reference's blue-green-pink spheres).
# Faster after the Director's note (27 Dec: "they're faster, morphing, scrolling"), within the flash limit.
PLAN = {"Pill Lanes": ("citrus", 30, 4), "Pill Grid": ("candy", 16, 3), "Liquid Pills": ("sunset_bloom", 16, 3),
        "Halftone Drift": ("pacific_dusk", 12, 3), "Bead Tide": ("citrus", 16, 3),
        # In the Director's chosen direction (28 Dec): 3D spheres and pills, depth, steady flow.
        "Halftone Tunnel": ("sunset_bloom", 16, 3), "Pill Tide": ("candy", 16, 3), "Pill Helix": ("pacific_dusk", 16, 3),
        # Flat, sideways, morph-led, like the reference (Director, 28 Dec: "the fun is in their morphing").
        "Split and Merge": ("sunset_bloom", 16, 3), "Bubble Chain": ("pacific_dusk", 16, 3), "Jelly Pills": ("citrus", 16, 3),
        "Morph Sheet": ("sunset_bloom", 16, 3)}


def png(path: Path):
    """A PNG as float RGB at its own size."""
    import numpy as np
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout.strip().split(",")
    w, h = int(probe[0]), int(probe[1])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float32)


def seam(shader: Path, out: Path, loop: int, extra: str) -> dict:
    """The loop's seam at full size and in colour, straight from the renderer (photosafe's loop_seam is brightness at
    64 x 36 and missed a colour jump; review, 27 Dec; the encoded file's keyframe adds noise of its own): the step from
    the last frame to the first, against the steps on either side of it. A seamless loop's ratio is about 1."""
    import numpy as np
    subprocess.run(["node", str(HERE / "render.cjs"), str(shader), str(out), str(loop), extra, "1920x1080"], check=True,
                   env={**__import__("os").environ, "SEAM": "1"})
    f = {k: png(Path(f"{out}-seam-{k}.png")) for k in "abcd"}
    for k in "abcd":
        Path(f"{out}-seam-{k}.png").unlink()
    jump = float(np.abs(f["b"] - f["c"]).mean())
    step = float(np.mean([np.abs(f["b"] - f["a"]).mean(), np.abs(f["d"] - f["c"]).mean()]))
    return {"seam": round(jump, 3), "step": round(step, 3), "seam_ratio": round(jump / max(step, 1e-3), 2)}


out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
only = sys.argv[2:] or list(PLAN)
report = json.loads((out / "report.json").read_text()) if (out / "report.json").exists() else {}
for name in only:
    palette, loop, sub = PLAN[name]
    cols = [[round(c / 255, 4) for c in rgb] + [1.0] for rgb in PALETTES[palette][1:]]
    extra = "set=" + json.dumps({"colorA": cols[0], "colorB": cols[1], "colorC": cols[2], "loopSeconds": loop}) + \
            "&mod=" + json.dumps([["drive", 0.2, 0.55, loop]]) + f"&sub={sub}"
    mp4 = out / f"club66-study-{name.lower().replace(' ', '-')}-{palette.replace('_', '-')}.mp4"
    subprocess.run(["node", str(HERE / "render.cjs"), str(HERE / "shaders" / f"{name}.fs"), str(mp4), str(loop), extra,
                    "1920x1080"], check=True)
    m = {**analyse(mp4), **seam(HERE / "shaders" / f"{name}.fs", mp4, loop, extra)}
    m["pass"] = m["flashes_per_s"] < 3 and m["seam_ratio"] <= 1.5
    report[name] = {"file": mp4.name, "palette": palette, "loop_s": loop, "subframes": sub, **m}
    print(f"{'PASS' if m['pass'] else 'FAIL'} {name}: {summary(m)}; motion {m['motion']}; "
          f"seam {m['seam']} against a frame step of {m['step']} (ratio {m['seam_ratio']})", flush=True)
    (out / "report.json").write_text(json.dumps(report, indent=2))
