#!/usr/bin/env python3
"""Build the engine's visual library: CLUB66's own editorial loops plus library.json.

    python3 platform/engine/tools/build_visual_library.py [outDir]        # render clips + write manifest
    python3 platform/engine/tools/build_visual_library.py [outDir] --rehash   # re-checksum, keep everything else

The clips are original CLUB66 works generated here with ffmpeg, so their rights
are CLUB66's own: cleared for live use on every destination, recorded in each
asset's rights block. They are slow, monochrome and in the station palette, and
every one loops seamlessly (all motion is periodic over the clip length).

Photosensitive safety is measured, not assumed: every clip is checked for flashes
(opposing brightness changes of 10% of full range or more, in any region of a 4x4
grid, counted per second; the limit is under 3) and for stripe contrast. Clips are
rendered at reduced contrast (no brighter than about 55%) with broad stripes, so
regular patterns stay well away from the high-contrast fine-stripe risk. A clip that
fails is written with photosensitive_safe false and the engine will not play it.
Third-party material still needs a formal photosensitivity test before approval.

Other visuals (artists' own, commissioned, licensed) are added to library.json by the
control plane after rights review, each with its own rights block and checksum. This
tool never adds third-party material and never downloads anything.

Needs ffmpeg.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = 12                      # clip length and motion period, seconds
W, H, RW, RH = 1280, 720, 960, 540      # stored size, render size (scaled up softly)
cx, cy = RW / 2, RH / 2
ph = f"2*PI*T/{P}"          # phase: one full cycle per clip, so every clip loops seamlessly

# Brightness expressions in 0..1. Station ink is #e9e4da on near-black.
CLIPS = {
    "c66-interference": dict(
        title="Interference", descriptors=["optical geometry", "monochrome", "interference", "abstract"],
        energy=0.5, motion=0.35,
        v=f"0.5+0.5*sin(hypot(X-{cx}-90*sin({ph}),Y-{cy})/24-{ph})*sin(hypot(X-{cx}+90*sin({ph}),Y-{cy})/24)"),
    "c66-tide": dict(
        title="Tide", descriptors=["abstract", "texture", "waves", "monochrome", "slow"],
        energy=0.3, motion=0.25,
        v=f"0.5+0.5*sin(Y/60+1.6*sin(X/170+{ph})+{ph})"),
    "c66-lattice": dict(
        title="Lattice", descriptors=["architectural", "optical geometry", "grid", "monochrome"],
        energy=0.45, motion=0.3,
        v=(f"min(1,pow(abs(sin(((X-{cx})*cos(0.25*sin({ph}))-(Y-{cy})*sin(0.25*sin({ph})))/40)),40)"
           f"+pow(abs(sin(((X-{cx})*sin(0.25*sin({ph}))+(Y-{cy})*cos(0.25*sin({ph})))/40)),40))")),
    "c66-pulse-field": dict(
        title="Pulse field", descriptors=["generative", "optical geometry", "rhythmic", "monochrome"],
        energy=0.7, motion=0.5,
        v=(f"clip((7+5*sin(2*{ph}-hypot(X-{cx},Y-{cy})/70)-hypot(mod(X,48)-24,mod(Y,48)-24))/2+0.5,0,1)")),
    "c66-spiral": dict(
        title="Spiral", descriptors=["optical geometry", "hypnotic", "spiral", "monochrome"],
        energy=0.6, motion=0.55,
        v=f"0.5+0.5*sin(4*atan2(Y-{cy},X-{cx})+hypot(X-{cx},Y-{cy})/45-{ph})"),
    "c66-horizon": dict(
        title="Horizon", descriptors=["cinematic", "minimal", "ambient", "light"],
        energy=0.2, motion=0.15,
        v=f"exp(-pow((Y-{cy}-70*sin({ph}))/60,2))*(0.75+0.25*sin(X/240+{ph}))"),
}


def render(cid: str, spec: dict, out: Path) -> None:
    lum = f"16+219*(0.04+0.51*({spec['v']}))"       # 4%..55% brightness: restrained, never glaring
    vf = (f"nullsrc=s={RW}x{RH}:r=30:d={P},geq=lum='{lum}':cb=128:cr=128,"
          f"format=rgb24,colorchannelmixer=rr=0.914:gg=0.894:bb=0.855,"
          f"scale={W}:{H}:flags=lanczos,gblur=sigma=0.6,format=yuv420p")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", vf, "-an", "-c:v", "libx264",
                    "-preset", "slow", "-crf", "24", "-g", "30", "-movflags", "+faststart", str(out)], check=True)


def photosensitive_check(path: Path) -> tuple[bool, str]:
    """Flash count per second in each cell of a 4x4 grid, and the strongest stripe contrast."""
    import numpy as np
    w, h = 64, 36
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={w}:{h},format=gray",
                          "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(float) / 255.0
    cells = frames.reshape(len(frames), 4, h // 4, 4, w // 4).mean(axis=(2, 4))   # (n, 4, 4)
    worst = 0.0
    for i in range(4):
        for j in range(4):
            series = cells[:, i, j]
            # Count opposing transitions of at least 0.10 (a flash is a pair of them).
            ext, direction, turns = series[0], 0, []
            for k, v in enumerate(series[1:], 1):
                if direction >= 0 and v >= ext:
                    ext = v
                    direction = 1 if v - series[0] > 0 else direction
                elif direction <= 0 and v <= ext:
                    ext = v
                if abs(v - ext) >= 0.10 and np.sign(v - ext) != direction:
                    turns.append(k)
                    direction, ext = int(np.sign(v - ext)), v
            per_s = (len(turns) / 2) / (len(series) / 30.0)
            worst = max(worst, per_s)
    contrast = float(frames.max(axis=(1, 2)).mean() - frames.min(axis=(1, 2)).mean())
    ok = bool(worst < 3.0 and frames.max() <= 0.62)
    return ok, f"max {worst:.2f} flashes/s in any grid cell; peak brightness {frames.max():.2f}; contrast {contrast:.2f}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: list[str]) -> None:
    args = [a for a in argv if not a.startswith("--")]
    out = Path(args[0]) if args else HERE.parent / "assets" / "visuals"
    manifest = out / "library.json"
    if "--rehash" in argv:
        doc = json.loads(manifest.read_text())
        for aid, a in doc["assets"].items():
            a["sha256"] = sha256(out / a["file"])
        manifest.write_text(json.dumps(doc, indent=2) + "\n")
        print(f"rehashed {len(doc['assets'])} assets in {manifest}")
        return

    (out / "clips").mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    assets = {}
    for cid, spec in CLIPS.items():
        f = out / "clips" / f"{cid}.mp4"
        print("rendering", f.name, flush=True)
        render(cid, spec, f)
        safe, measured = photosensitive_check(f)
        print("  photosensitive check:", "pass" if safe else "FAIL", "-", measured, flush=True)
        assets[cid] = {
            "file": f"clips/{f.name}", "sha256": sha256(f), "title": spec["title"],
            "creator": "CLUB66", "credit": "Visuals: CLUB66", "duration_s": P,
            "descriptors": spec["descriptors"], "genres": [], "energy": spec["energy"], "motion": spec["motion"],
            "photosensitive_safe": safe, "photosensitive_check": measured,
            "approved": True, "artists": [],
            "rights": {
                "uses": ["live", "recording", "archive"],
                "destinations": ["twitch", "mixcloud", "recording"],
                "expires": (now + timedelta(days=365 * 3)).isoformat().replace("+00:00", "Z"),
                "evidence": "Original CLUB66 work generated by engine/tools/build_visual_library.py",
            },
        }
    doc = {
        "generated": now.isoformat().replace("+00:00", "Z"),
        "assets": assets,
        "collections": {
            "default": {"label": "CLUB66 default", "items": list(CLIPS), "shuffle": False},
            "calm": {"label": "Calm", "items": ["c66-horizon", "c66-tide", "c66-interference"], "shuffle": False},
            "geometry": {"label": "Geometry", "items": ["c66-lattice", "c66-interference", "c66-spiral",
                                                        "c66-pulse-field"], "shuffle": True},
        },
        "programme": {"default_collection": "default", "dwell_s": 30, "prohibited": [], "prefer": [],
                      "motion_max": 1.0, "energy": 0.5},
        "profiles": {},
    }
    manifest.write_text(json.dumps(doc, indent=2) + "\n")
    total = sum((out / a["file"]).stat().st_size for a in assets.values())
    print(f"wrote {manifest} ({len(assets)} clips, {total / 1e6:.1f} MB)")


if __name__ == "__main__":
    main(sys.argv[1:])
