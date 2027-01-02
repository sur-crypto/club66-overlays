"""Longer clips, a slow zoom, and the glitch varied with the normal picture (Director, 1 Jan 2027: "try longer clips of
the graphics and slowly zoom in on them; vary the glitch with normal too"). A 2 min preview with the Director's mix:
California 60 s zooming into the LA lights, then the Earth (GOES-East) 60 s zooming into the disk.
- Longer: every frame the satellites sent in 48 h (not one in two), at 60 s a clip, blended to 30 fps (ffmpeg framerate).
- The zoom: sub-pixel (ffmpeg perspective, cubic), at a steady perceived speed (exponential), drifting to its target.
- The variation, section by section with 2 s eased changes: NORMAL (the clean picture), KICK (the clean picture, the
  glitch punching through on the kick: PERFORM's own BASS), GLITCH (PERFORM in full, played by the mix).
python3 long_preview.py <mix.wav> <at s>"""
import json, re, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
P, RAW, LONG = HERE / "perform", HERE / "raw", HERE / "long"
LONG.mkdir(exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (compatible; club66-build)"}
FF = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
FPS, W, H, T = 30, 1920, 1080, 60.0
mix, at = sys.argv[1], float(sys.argv[2])
LEN, PRE = 2 * T, 5.0
BENT = {"timebase": 30, "wow": 50, "jitter": 40, "bentSignal": 35, "vbend": 40, "ghost": 15, "hAudio": 30, "vAudio": 20}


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


def frames(name, base, pattern, keep):
    """Every frame of the last `keep`, downloading only those not already here."""
    d = RAW / name; d.mkdir(exist_ok=True)
    names = sorted(set(re.findall(pattern, get(base).decode("utf-8", "ignore"))))[-keep:]
    def one(n):
        f = d / n
        if not f.exists() or f.stat().st_size < 10000:
            get(base + n, f)
        return f
    with ThreadPoolExecutor(6) as ex:
        files = list(ex.map(one, names))
    lst = d / "list-all.txt"
    lst.write_text("".join(f"file '{f}'\nduration {T / len(files):.5f}\n" for f in files))
    print(name, len(files), "frames", flush=True)
    return lst


def zoom(Z, tx, ty):
    """A slow zoom to Z over T, drifting from the centre to (tx, ty), kept inside the frame."""
    p = f"min(in/{FPS}/{T}\\,1)"
    z = f"exp(log({Z})*{p})"
    w, h = f"(W/{z})", f"(H/{z})"
    cx = f"clip(W/2+({tx}-W/2)*{p}\\,{w}/2\\,W-{w}/2)"
    cy = f"clip(H/2+({ty}-H/2)*{p}\\,{h}/2\\,H-{h}/2)"
    x0, x1, y0, y2 = f"{cx}-{w}/2", f"{cx}+{w}/2", f"{cy}-{h}/2", f"{cy}+{h}/2"
    return (f"perspective=x0={x0}:y0={y0}:x1={x1}:y1={y0}:x2={x0}:y2={y2}:x3={x1}:y3={y2}"
            f":interpolation=cubic:eval=frame")


ENC = ["-c:v", "libx264", "-preset", "fast", "-crf", "14", *TAGS, "-an", "-frames:v", str(int(T * FPS))]
# 1. The two long clips, clean, zoomed (skipped when built: a rerun resumes)
prog = LONG / "programme.mp4"
if not prog.exists():
    socal = frames("goes-west-socal", "https://cdn.star.nesdis.noaa.gov/GOES18/ABI/SECTOR/psw/GEOCOLOR/",
                   r"\d{11}_GOES18-ABI-psw-GEOCOLOR-1200x1200\.jpg", 577)
    subprocess.run(FF + ["-f", "concat", "-safe", "0", "-i", str(socal), "-vf",
                         "crop=iw:trunc(ih*0.5625/2)*2:0:trunc(ih*0.34),scale=1920:1080:flags=lanczos,framerate=fps=30,"
                         + zoom(1.5, 1120, 700) + ",format=yuv420p", *ENC, str(LONG / "socal.mp4")], check=True)
    east = frames("goes-east-earth", "https://cdn.star.nesdis.noaa.gov/GOES19/ABI/FD/GEOCOLOR/",
                  r"\d{11}_GOES19-ABI-FD-GEOCOLOR-1808x1808\.jpg", 288)
    subprocess.run(FF + ["-f", "concat", "-safe", "0", "-i", str(east), "-loop", "1", "-i", str(HERE / "disk-mask.png"),
                         "-f", "lavfi", "-i", "color=black:s=1920x1080:r=30", "-filter_complex",
                         "[0]scale=1080:1080:flags=lanczos,framerate=fps=30,format=rgba[e];[1]format=gray,scale=1080:1080[m];"
                         "[e][m]alphamerge=shortest=1[d];[2][d]overlay=420:0:shortest=1," + zoom(1.6, 960, 540) + ",format=yuv420p",
                         *ENC, str(LONG / "east.mp4")], check=True)
    (LONG / "list.txt").write_text(f"file '{LONG / 'socal.mp4'}'\nfile '{LONG / 'east.mp4'}'\n")
    prog = LONG / "programme.mp4"
    subprocess.run(FF + ["-f", "concat", "-safe", "0", "-i", str(LONG / "list.txt"), "-c", "copy", str(prog)], check=True)
    print("programme", flush=True)

# 2. PERFORM played by the mix over the whole programme (the bent picture, and the ear's trace)
f32, bent, trace = LONG / "mix.f32", LONG / "bent.rgba", LONG / "trace.json"
if not (bent.exists() and trace.exists()):
    subprocess.run(FF + ["-ss", str(at - PRE), "-t", str(LEN + PRE + 1), "-i", mix, "-af", "pan=mono|c0=0.5*c0+0.5*c1",
                         "-ar", "48000", "-f", "f32le", str(f32)], check=True)
    cfg = {"rate": 48000, "start": PRE, "trace": str(trace), "base": BENT, "bass": ["bend", 80]}
    a = subprocess.Popen(FF + ["-i", str(prog), "-vf", "scale=752:240:flags=area,format=rgba", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    with open(bent, "wb") as out:
        b = subprocess.run(["node", str(P / "perform_music.cjs"), str(P), str(f32), json.dumps(cfg)], stdin=a.stdout, stdout=out)
    a.wait()
    assert b.returncode == 0
    print("bent", flush=True)

# 3. The variation: NORMAL 0, GLITCH 1, KICK the bass; 2 s eased changes between sections
SECTIONS = [(0, "normal"), (12, "kick"), (28, "glitch"), (44, "normal"), (58, "kick"), (72, "glitch"), (88, "normal"),
            (100, "kick"), (110, "glitch")]
bass = np.array([r[1] for r in json.load(open(trace))])
n = len(bass)                                                   # the programme's own frame count (a clip can end a frame short)
t = np.arange(n) / FPS
level = {"normal": np.zeros(n), "glitch": np.ones(n), "kick": np.clip(bass[:n] * 0.5, 0, 1)}   # at most half the glitch on a kick: full swings flashed 4.5-5 a second; half, 0.5
wet = level[SECTIONS[0][1]].copy()
for s, mode in SECTIONS[1:]:
    e = np.clip((t - s + 1) / 2, 0, 1); e = e * e * (3 - 2 * e)             # centred on the change, 2 s, smoothstep
    wet = wet * (1 - e) + level[mode] * e                                  # before the change e is 0; after, the new mode
np.save(LONG / "wet.npy", wet)
print("wet: normal", f"{100 * (wet < .05).mean():.0f}%", "glitch", f"{100 * (wet > .95).mean():.0f}%", flush=True)

# 4. Clean and bent, mixed frame by frame; the credits on top; the mix's sound
clean = subprocess.Popen(FF + ["-i", str(prog), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
big = subprocess.Popen(FF + ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "736x240", "-framerate", "30", "-i", str(bent),
                             "-vf", "scale=1920:1080:flags=bicubic,format=rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(FF + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-framerate", "30", "-i", "-",
                             "-ss", str(at), "-t", str(LEN), "-i", mix,
                             "-i", str(HERE / "credits" / "goes-west-socal.png"), "-i", str(HERE / "credits" / "goes-east-earth.png"),
                             "-filter_complex", f"[0][2]overlay=0:0:enable='lt(t,{T})'[a];[a][3]overlay=0:0:enable='gte(t,{T})',format=yuv420p[o]",
                             "-map", "[o]", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18", *TAGS,
                             "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", str(HERE / "long-preview.mp4")],
                       stdin=subprocess.PIPE)
FR = W * H * 3
for i in range(n):
    c, g = clean.stdout.read(FR), big.stdout.read(FR)
    if len(c) < FR or len(g) < FR:
        break
    w8 = int(round(wet[i] * 256))
    if w8 <= 0:
        enc.stdin.write(c)
    elif w8 >= 256:
        enc.stdin.write(g)
    else:
        ca = np.frombuffer(c, np.uint8).astype(np.uint16); ga = np.frombuffer(g, np.uint8).astype(np.uint16)
        enc.stdin.write(((ca * (256 - w8) + ga * w8) >> 8).astype(np.uint8).tobytes())
enc.stdin.close(); enc.wait(); clean.kill(); big.kill()
bent.unlink(missing_ok=True); f32.unlink(missing_ok=True)
print("preview ok", i + 1, "frames", flush=True)
