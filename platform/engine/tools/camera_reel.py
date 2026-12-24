"""Raw versus processed: the geographic spec's demonstration reel, with flash checks on what would air (V0.2 §04).

    python3.12 platform/engine/tools/camera_reel.py <work dir>

The pictures are synthetic stand-ins for camera footage (made here, so their use is ours): a night freeway with
headlights, a day street, an hour of sky as a time-lapse, and emergency lights. No real camera footage is used until
a source is admitted with the "process" transform in its grant.

Each one is treated with offline renderers already used for CLUB66 loops (ffmpeg filters, frei0r plugins), encoded as
the engine would get it, and measured with photosafe.analyse (the admission gate: general flashes and saturated red,
worst one-second window, per grid cell). The reel then cuts raw, processed, raw... with hard cuts, and is measured as
a whole, so a transition between a bright and a dark picture is counted too. Output: report.json, reel.mp4 and
pairs.jpg (raw above processed, one frame each) in the work dir.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from club66_engine.photosafe import analyse, summary  # noqa: E402

WORK = Path(sys.argv[1]).resolve()
MARK = WORK / ".camera_reel"
# Only ever clears a folder this tool made (or an empty one): never a checkout, a docs folder or the current directory.
if WORK.exists() and any(WORK.iterdir()) and not MARK.exists():
    sys.exit(f"{WORK} is not empty and was not made by camera_reel.py: give a new folder")
shutil.rmtree(WORK, ignore_errors=True)
(WORK / "src").mkdir(parents=True)
MARK.write_text("made by camera_reel.py\n")
(WORK / "out").mkdir()
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30", "-an"]
THREADS = ["-threads", "2"]


def ff(*args, timeout=600):
    subprocess.run(["nice", "-n", "10", "ffmpeg", "-v", "error", "-y", *THREADS, *args], check=True, timeout=timeout)


# ---------------------------------------------------------------- stand-in camera pictures (synthetic)
lanes = ",".join(f"drawbox=x='mod(t*{180 + 60 * i}+{i * 260},1280)':y={390 + i * 36}:w=24:h=9:color=0xfff0c8:t=fill"
                 for i in range(6))
SOURCES = {
    "night-freeway": f"color=c=0x0a0c12:s=1280x720:r=30,{lanes},noise=alls=5:allf=t",
    "day-street": ("gradients=s=1280x720:c0=0x8fb6e0:c1=0xdfe8f2:speed=0.002,drawbox=y=430:h=290:color=0x5a5e66:t=fill,"
                   + ",".join(f"drawbox=x='mod(t*{90 + 40 * i}+{i * 300},1280)':y={470 + i * 50}:w=80:h=34:color=0x{c}:t=fill"
                              for i, c in enumerate(("c8ccd2", "34383f", "a83a2e", "e6e1d2")))),
    "sky-timelapse": "gradients=s=1280x720:c0=0x1d2b4a:c1=0xf0b070:speed=0.03,drawbox=y=560:h=160:color=0x101014:t=fill",
    "emergency-lights": ("color=c=0x0a0c12:s=1280x720:r=30,"
                         "drawbox=x=190:y=80:w=900:h=560:color=0xff1010:t=fill:enable='lt(mod(t\\,0.2)\\,0.1)',"
                         "drawbox=x=190:y=80:w=900:h=560:color=0x1030ff:t=fill:enable='gte(mod(t\\,0.2)\\,0.1)'"),
}
for name, lav in SOURCES.items():
    ff("-f", "lavfi", "-i", lav, "-t", "8", *ENC, str(WORK / "src" / f"{name}.mp4"))

# ---------------------------------------------------------------- treatments (offline, as for CLUB66 loops)
TREATMENTS = {
    "clean": None,                                                    # Tier 2: clean display only
    "light-trails": "lagfun=decay=0.95,eq=contrast=1.1",              # headlights drawn as trails
    "glow": "frei0r=glow:0.6,eq=saturation=1.2",
    "time-smear": "frei0r=baltan",                                   # frames averaged over time
    "edges": "edgedetect=mode=colormix:high=0.2:low=0.05",
    "mono-threshold": "format=gray,lutyuv=y='if(gt(val,110),235,16)',format=yuv420p",   # needs validation (spec)
    "feedback-zoom": "frei0r=vertigo:0.2|0.01",
}
rows = []
for src in SOURCES:
    for tname, vf in TREATMENTS.items():
        out = WORK / "out" / f"{src}--{tname}.mp4"
        if vf is None:
            shutil.copy(WORK / "src" / f"{src}.mp4", out)
        else:
            try:
                ff("-i", str(WORK / "src" / f"{src}.mp4"), "-vf", f"{vf},format=yuv420p", *ENC, str(out))
            except subprocess.CalledProcessError as e:
                rows.append({"source": src, "treatment": tname, "error": f"render failed ({e.returncode})"})
                continue
        m = analyse(out)
        rows.append({"source": src, "treatment": tname, "flashes_per_s": m["flashes_per_s"], "peak": round(m["peak"], 2),
                     "passes": m["flashes_per_s"] < 3.0, "check": summary(m)})
        print(f"{src:17} {tname:15} {m['flashes_per_s']:5.2f}/s  {'pass' if m['flashes_per_s'] < 3.0 else 'FLASHING'}", flush=True)

# ---------------------------------------------------------------- the reel: raw then processed, hard cuts, measured whole
# Only treatments that stayed under the limit on every ordinary picture (the emergency lights are the stress case):
# a treatment that makes ordinary footage flash is not one to use on camera pictures at all.
ordinary = [r for r in rows if r["source"] != "emergency-lights" and "passes" in r]
unsafe = sorted({r["treatment"] for r in ordinary if not r["passes"]})
wanted = [("night-freeway", "light-trails"), ("day-street", "glow"), ("sky-timelapse", "time-smear"), ("night-freeway", "edges"),
          ("day-street", "mono-threshold"), ("sky-timelapse", "feedback-zoom")]
rendered = {(r["source"], r["treatment"]) for r in rows if "passes" in r}
pairs = [(s_, t) for s_, t in wanted if t not in unsafe and (s_, t) in rendered and (s_, "clean") in rendered]
lst = WORK / "reel.txt"
parts = []
for src, t in pairs:
    for name in (f"{src}--clean", f"{src}--{t}"):
        part = WORK / "out" / f"cut-{len(parts):02d}.mp4"
        ff("-i", str(WORK / "out" / f"{name}.mp4"), "-t", "4", *ENC, str(part))
        parts.append(part)
lst.write_text("".join(f"file '{p}'\n" for p in parts))
ff("-protocol_whitelist", "file", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(WORK / "reel.mp4"))
reel = analyse(WORK / "reel.mp4")
ff("-i", str(WORK / "reel.mp4"), "-vf", f"fps=0.25,scale=320:-2,tile=2x{len(pairs)}:padding=4", "-frames:v", "1", str(WORK / "pairs.jpg"))
report = {"treatments": rows, "unsafe_treatments": unsafe, "reel": {"pairs": pairs, "cut_every_s": 4, "flashes_per_s": reel["flashes_per_s"],
                                       "passes": reel["flashes_per_s"] < 3.0, "check": summary(reel)}}
(WORK / "report.json").write_text(json.dumps(report, indent=2))
print("reel:", summary(reel))
bad = [r for r in rows if r.get("passes") is False and r["source"] != "emergency-lights"]
print("treatments over the limit on ordinary footage:", [(r["source"], r["treatment"]) for r in bad] or "none")
