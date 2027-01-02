"""The whole mix, rendered: PERFORM played by the Director's mix over the weather and space pictures, in 2 min pieces
(Director, 1 Jan 2027: longer clips, a slow zoom, the glitch varied with normal, the analog instrument live with the music).

  python3 hour.py plan <mix>      the running order: a picture every 2 min, its zoom, its NORMAL/KICK/GLITCH sections
  python3 hour.py chunk <i>       one piece: the clean zoomed picture, PERFORM played by the mix, the two mixed, the
                                  credit on top, measured for flashes (re-mixed gentler if over 2.5 a second)
  python3 hour.py join            the pieces end to end with the whole mix's sound, measured again

A piece resumes from the steps it finished, and fits the Mac's 30 min limit for a background job. Encoding is done by
the Mac's own encoder (VideoToolbox), leaving the CPU to the instrument."""
import json, math, os, random, re, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import photosafe

HERE = Path(__file__).resolve().parent
P, RAW, OUT = HERE / "perform", HERE / "raw", Path(os.environ.get("HOUR_OUT", HERE / "hour"))   # HOUR_OUT: a test run's own folder
OUT.mkdir(exist_ok=True)
PLAN = OUT / "plan.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; club66-build)"}
FF = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
VT = lambda rate: ["-c:v", "h264_videotoolbox", "-b:v", rate, "-pix_fmt", "yuv420p", "-g", "60", *TAGS, "-an"]
FPS, W, H, SEG = 30, 1920, 1080, 120.0
BENT = {"timebase": 30, "wow": 50, "jitter": 40, "bentSignal": 35, "vbend": 40, "ghost": 15, "hAudio": 30, "vAudio": 20}
KICK, SAFE_KICK, SAFE_GLITCH, LIMIT = 0.5, 0.3, 0.7, 2.5
CREDIT = {"socal": "goes-west-socal", "west": "goes-west-earth", "east": "goes-east-earth", "epic": "earth-epic", "sun": "sun"}
# a picture every 2 min: (picture, zoom, target x, target y); targets in the 1920x1080 frame
ORDER = [("socal", 1.5, 1120, 700), ("east", 1.6, 960, 540), ("sun-0171", 1.35, 960, 540), ("west", 1.6, 960, 540),
         ("epic", 1.4, 960, 540), ("sun-0304", 1.5, 1250, 420), ("socal", 1.45, 330, 200), ("sun-0193", 1.35, 960, 540),
         ("east", 1.5, 760, 420), ("socal", 1.4, 1500, 420), ("sun-0131", 1.4, 960, 540), ("west", 1.5, 1160, 660)]
# (the list never repeats a picture back to back, also where it wraps round)


def get(url, dest=None):
    for k in range(3):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read()
            if dest:
                Path(dest).write_bytes(data)
            return data
        except Exception as e:
            err = e
    raise err


def fetch(name, base, pattern, keep):
    d = RAW / name; d.mkdir(exist_ok=True)
    names = sorted(set(re.findall(pattern, get(base).decode("utf-8", "ignore"))))[-keep:]
    def one(n):
        f = d / n
        if not f.exists() or f.stat().st_size < 10000:
            get(base + n, f)
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, names))
    (d / "names.json").write_text(json.dumps(names))
    print(name, len(names), "frames", flush=True)


def duration(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                capture_output=True, text=True, check=True).stdout)


def sections(rng, length, first_not):
    """NORMAL / KICK / GLITCH, 12-20 s each, never the same twice running."""
    out, t, mode = [], 0.0, None
    while t < length - 6:
        choices = [m for m in ("normal", "kick", "glitch") if m != (mode or first_not)]
        mode = rng.choices(choices, [{"normal": .45, "kick": .25, "glitch": .30}[m] for m in choices])[0]
        out.append([round(t, 2), mode]); t += rng.uniform(12, 20)
    return out


def plan(mix):
    D = duration(mix)
    n = max(1, round(D / SEG))
    bounds = [round(i * D / n, 3) for i in range(n + 1)]          # n pieces of about 2 min, ending with the mix
    rng, segs, last = random.Random(2027), [], None
    for i in range(n):
        pic, Z, tx, ty = ORDER[i % len(ORDER)]
        secs = sections(rng, bounds[i + 1] - bounds[i], last)
        last = secs[-1][1]
        segs.append({"i": i, "start": bounds[i], "dur": round(bounds[i + 1] - bounds[i], 3), "pic": pic, "zoom": Z,
                     "tx": tx, "ty": ty, "sections": secs})
    fetch("goes-west-socal", "https://cdn.star.nesdis.noaa.gov/GOES18/ABI/SECTOR/psw/GEOCOLOR/",
          r"\d{11}_GOES18-ABI-psw-GEOCOLOR-1200x1200\.jpg", 577)
    fetch("goes-west-earth", "https://cdn.star.nesdis.noaa.gov/GOES18/ABI/FD/GEOCOLOR/",
          r"\d{11}_GOES18-ABI-FD-GEOCOLOR-1808x1808\.jpg", 288)
    fetch("goes-east-earth", "https://cdn.star.nesdis.noaa.gov/GOES19/ABI/FD/GEOCOLOR/",
          r"\d{11}_GOES19-ABI-FD-GEOCOLOR-1808x1808\.jpg", 288)
    PLAN.write_text(json.dumps({"mix": str(Path(mix).resolve()), "duration": D, "segments": segs}, indent=1))
    modes = [m for s in segs for _, m in s["sections"]]
    print(f"plan: {D / 60:.1f} min, {n} pieces; sections {len(modes)}:",
          {m: modes.count(m) for m in ("normal", "kick", "glitch")}, flush=True)


def zoom(Z, tx, ty, T):
    p = f"min(in/{FPS}/{T}\\,1)"
    z = f"exp(log({Z})*{p})"
    w, h = f"(W/{z})", f"(H/{z})"
    cx = f"clip(W/2+({tx}-W/2)*{p}\\,{w}/2\\,W-{w}/2)"
    cy = f"clip(H/2+({ty}-H/2)*{p}\\,{h}/2\\,H-{h}/2)"
    x0, x1, y0, y2 = f"{cx}-{w}/2", f"{cx}+{w}/2", f"{cy}-{h}/2", f"{cy}+{h}/2"
    return f"perspective=x0={x0}:y0={y0}:x1={x1}:y1={y0}:x2={x0}:y2={y2}:x3={x1}:y3={y2}:interpolation=cubic:eval=frame"


def clean(seg, out):
    """The picture, clean, stretched to the piece's length (frames blended), zooming slowly."""
    T, pic, nf = seg["dur"], seg["pic"], int(round(seg["dur"] * FPS))
    zm = zoom(seg["zoom"], seg["tx"], seg["ty"], T)
    enc = VT("40M") + ["-frames:v", str(nf), str(out)]
    def listing(name, files):
        lst = out.parent / f"{name}.txt"
        lst.write_text("".join(f"file '{f}'\nduration {T / len(files):.5f}\n" for f in files) + f"file '{files[-1]}'\n")
        return ["-f", "concat", "-safe", "0", "-i", str(lst)]
    if pic == "socal":
        d = RAW / "goes-west-socal"; files = [d / n for n in json.loads((d / "names.json").read_text())]
        subprocess.run(FF + listing(pic, files) + ["-vf", "crop=iw:trunc(ih*0.5625/2)*2:0:trunc(ih*0.34),scale=1920:1080:flags=lanczos,"
                       f"framerate=fps={FPS}," + zm + ",format=yuv420p"] + enc, check=True)
    elif pic in ("west", "east"):
        d = RAW / f"goes-{pic}-earth"; files = [d / n for n in json.loads((d / "names.json").read_text())]
        subprocess.run(FF + listing(pic, files) + ["-loop", "1", "-i", str(HERE / "disk-mask.png"), "-f", "lavfi", "-i",
                       f"color=black:s={W}x{H}:r={FPS}", "-filter_complex",
                       f"[0]scale=1080:1080:flags=lanczos,framerate=fps={FPS},format=rgba[e];[1]format=gray,scale=1080:1080[m];"
                       "[e][m]alphamerge=shortest=1[d];[2][d]overlay=420:0:shortest=1," + zm + ",format=yuv420p"] + enc, check=True)
    elif pic == "epic":
        files = sorted((RAW / "epic").glob("*.jpg"))
        subprocess.run(FF + listing(pic, files) + ["-vf", f"scale=1080:1080:flags=lanczos,framerate=fps={FPS},"
                       f"pad={W}:{H}:420:0:black," + zm + ",format=yuv420p"] + enc, check=True)
    else:                                                          # the Sun: SDO's own movie, slowed to the piece
        src = RAW / f"sdo-{pic.split('-')[1]}.mp4"
        k = T / duration(src)
        subprocess.run(FF + ["-i", str(src), "-vf", f"setpts={k:.4f}*PTS,scale=1080:1080:flags=lanczos,framerate=fps={FPS},"
                       f"pad={W}:{H}:420:0:black," + zm + ",format=yuv420p"] + enc, check=True)


def wet_of(seg, bass, kick, glitch):
    n = len(bass); t = np.arange(n) / FPS
    level = {"normal": np.zeros(n), "glitch": np.full(n, glitch), "kick": np.clip(bass * kick, 0, 1)}
    secs = seg["sections"]
    wet = level[secs[0][1]].copy()
    for s, mode in secs[1:]:
        e = np.clip((t - s + 1) / 2, 0, 1); e = e * e * (3 - 2 * e)
        wet = wet * (1 - e) + level[mode] * e
    return wet


def composite(seg, d, wet, out):
    prog, bent = d / "clean.mp4", d / "bent.rgba"
    cred = HERE / "credits" / f"{CREDIT[seg['pic'].split('-')[0]]}.png"
    cl = subprocess.Popen(FF + ["-i", str(prog), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    bg = subprocess.Popen(FF + ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "736x240", "-framerate", str(FPS), "-i", str(bent),
                                "-vf", f"scale={W}:{H}:flags=bicubic,format=rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    en = subprocess.Popen(FF + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-framerate", str(FPS), "-i", "-",
                                "-i", str(cred), "-filter_complex", "[0][1]overlay=0:0,format=yuv420p"] + VT("16M") + [str(out)],
                          stdin=subprocess.PIPE)
    FR, i = W * H * 3, 0
    for i in range(len(wet)):
        c, g = cl.stdout.read(FR), bg.stdout.read(FR)
        if len(c) < FR or len(g) < FR:
            break
        w8 = int(round(wet[i] * 256))
        if w8 <= 0:
            en.stdin.write(c)
        elif w8 >= 256:
            en.stdin.write(g)
        else:
            ca = np.frombuffer(c, np.uint8).astype(np.uint16); ga = np.frombuffer(g, np.uint8).astype(np.uint16)
            en.stdin.write(((ca * (256 - w8) + ga * w8) >> 8).astype(np.uint8).tobytes())
    en.stdin.close(); en.wait(); cl.kill(); bg.kill()
    return i + 1


def chunk(i):
    doc = json.loads(PLAN.read_text()); seg = doc["segments"][i]; mix = doc["mix"]
    d = OUT / f"c{i:02d}"; d.mkdir(exist_ok=True)
    done = d / "chunk.json"
    if done.exists() and json.loads(done.read_text()).get("ok"):
        print("piece", i, "already done", flush=True); return
    if not (d / "clean.mp4").exists():
        clean(seg, d / "clean.tmp.mp4"); (d / "clean.tmp.mp4").rename(d / "clean.mp4")
        print("piece", i, "clean", seg["pic"], flush=True)
    bent, trace, f32 = d / "bent.rgba", d / "trace.json", d / "mix.f32"
    if not (bent.exists() and trace.exists()):
        subprocess.run(FF + ["-ss", str(max(0, seg["start"] - 5)), "-t", str(seg["dur"] + 6), "-i", mix, "-af",
                             "pan=mono|c0=0.5*c0+0.5*c1", "-ar", "48000", "-f", "f32le", str(f32)], check=True)
        secs = seg["sections"] + [[seg["dur"], "end"]]
        skip = [[a + 1.2, b - 1.2] for (a, m), (b, _) in zip(secs[:-1], secs[1:]) if m == "normal" and b - a > 2.4]
        cfg = {"rate": 48000, "start": min(5, seg["start"]), "trace": str(trace), "base": BENT, "skip": skip,
               "bass": ["bend", 25 if seg["pic"].startswith("sun") else 80]}    # the Sun: a gentler kick (red flashes)
        src = subprocess.Popen(FF + ["-i", str(d / "clean.mp4"), "-vf", "scale=752:240:flags=area,format=rgba", "-f", "rawvideo", "-"],
                               stdout=subprocess.PIPE)
        with open(d / "bent.tmp", "wb") as o:
            r = subprocess.run(["node", str(P / "perform_music.cjs"), str(P), str(f32), json.dumps(cfg)], stdin=src.stdout,
                               stdout=o, stderr=subprocess.DEVNULL)
        src.wait()
        assert r.returncode == 0, "the chain failed"
        (d / "bent.tmp").rename(bent); f32.unlink(missing_ok=True)
        print("piece", i, "bent", flush=True)
    bass = np.array([r[1] for r in json.loads(trace.read_text())])
    out, report = d / "chunk.mp4", {"i": i, "pic": seg["pic"], "retried": False}
    for kick, glitch in ((KICK, 1.0), (SAFE_KICK, SAFE_GLITCH)):
        wet = wet_of(seg, bass, kick, glitch)
        frames = composite(seg, d, wet, d / "chunk.tmp.mp4")
        m = photosafe.analyse(d / "chunk.tmp.mp4", seconds=seg["dur"] + 1)
        report.update({"frames": frames, "flashes": m["flashes_per_s"], "red": m["red_flashes_per_s"], "kick": kick,
                       "glitch": glitch, "normal%": round(100 * float((wet < .05).mean())), "glitch%": round(100 * float((wet > .95 * glitch).mean()))})
        if m["flashes_per_s"] <= LIMIT:
            break
        report["retried"] = True
        print("piece", i, "flashed", m["flashes_per_s"], "a second: re-mixing gentler", flush=True)
    report["ok"] = report["flashes"] <= LIMIT
    (d / "chunk.tmp.mp4").rename(out)
    if report["ok"]:
        bent.unlink(missing_ok=True); (d / "clean.mp4").unlink(missing_ok=True)
    done.write_text(json.dumps(report))
    print("piece", i, "done", json.dumps(report), flush=True)


def join():
    doc = json.loads(PLAN.read_text()); segs = doc["segments"]
    reps = [json.loads((OUT / f"c{s['i']:02d}" / "chunk.json").read_text()) for s in segs]
    bad = [r["i"] for r in reps if not r.get("ok")]
    assert not bad, f"pieces not passed: {bad}"
    pieces = [OUT / ("c%02d" % s["i"]) / "chunk.mp4" for s in segs]
    (OUT / "list.txt").write_text("".join(f"file '{f}'\n" for f in pieces))
    final = HERE / "pxclb-2027-analog.mp4"
    subprocess.run(FF + ["-f", "concat", "-safe", "0", "-i", str(OUT / "list.txt"), "-i", doc["mix"], "-map", "0:v", "-map", "1:a",
                         "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-t", str(doc["duration"]), "-movflags", "+faststart",
                         str(final)], check=True)
    m = photosafe.analyse(final, seconds=doc["duration"] + 1)
    print("joined", final.name, f"{duration(final) / 60:.1f} min;", photosafe.summary(m), flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "plan":
        plan(sys.argv[2])
    elif cmd == "chunk":
        chunk(int(sys.argv[2]))
    elif cmd == "join":
        join()
