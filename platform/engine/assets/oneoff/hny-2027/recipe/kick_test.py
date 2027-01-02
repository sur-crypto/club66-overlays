"""KICK sections measured for flashes at several strengths: one stretch of long/programme.mp4, PERFORM played by the
mix over it, the clean and bent pictures mixed by `gain x bass + floor`, photosafe on the result.
python3 kick_test.py <mix.wav> <programme start s in the mix> <from s> <to s> <name:gain:floor> ..."""
import json, subprocess, sys
from pathlib import Path
import numpy as np
import photosafe

HERE = Path(__file__).resolve().parent
P, LONG = HERE / "perform", HERE / "long"
FF = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
BENT = {"timebase": 30, "wow": 50, "jitter": 40, "bentSignal": 35, "vbend": 40, "ghost": 15, "hAudio": 30, "vAudio": 20}
mix, at, a0, a1 = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
prog, secs = LONG / "programme.mp4", a1 - a0
f32, bent, trace = LONG / f"k-{a0:.0f}.f32", LONG / f"k-{a0:.0f}.rgba", LONG / f"k-{a0:.0f}.json"
subprocess.run(FF + ["-ss", str(at + a0 - 5), "-t", str(secs + 6), "-i", mix, "-af", "pan=mono|c0=0.5*c0+0.5*c1", "-ar", "48000",
                     "-f", "f32le", str(f32)], check=True)
cfg = {"rate": 48000, "start": 5, "trace": str(trace), "base": BENT, "bass": ["bend", 80]}
src = subprocess.Popen(FF + ["-ss", str(a0), "-t", str(secs), "-i", str(prog), "-vf", "scale=752:240:flags=area,format=rgba",
                             "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
with open(bent, "wb") as out:
    subprocess.run(["node", str(P / "perform_music.cjs"), str(P), str(f32), json.dumps(cfg)], stdin=src.stdout, stdout=out,
                   stderr=subprocess.DEVNULL, check=True)
src.wait()
bass = np.array([r[1] for r in json.load(open(trace))])
FR = 1920 * 1080 * 3
for spec in sys.argv[5:]:
    name, gain, floor = spec.split(":"); gain, floor = float(gain), float(floor)
    wet = np.clip(floor + gain * bass, 0, 1)
    clean = subprocess.Popen(FF + ["-ss", str(a0), "-t", str(secs), "-i", str(prog), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             stdout=subprocess.PIPE)
    big = subprocess.Popen(FF + ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "736x240", "-framerate", "30", "-i", str(bent),
                                 "-vf", "scale=1920:1080:flags=bicubic,format=rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    out = LONG / f"k-{a0:.0f}-{name}.mp4"
    enc = subprocess.Popen(FF + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-framerate", "30", "-i", "-",
                                 "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", str(out)], stdin=subprocess.PIPE)
    for i in range(len(wet)):
        c, g = clean.stdout.read(FR), big.stdout.read(FR)
        if len(c) < FR or len(g) < FR:
            break
        w8 = int(round(wet[i] * 256))
        ca = np.frombuffer(c, np.uint8).astype(np.uint16); ga = np.frombuffer(g, np.uint8).astype(np.uint16)
        enc.stdin.write(((ca * (256 - w8) + ga * w8) >> 8).astype(np.uint8).tobytes())
    enc.stdin.close(); enc.wait(); clean.kill(); big.kill()
    m = photosafe.analyse(out, seconds=secs)
    print(f"{a0:.0f}-{a1:.0f}", name, f"gain {gain} floor {floor}", "flashes/s", m["flashes_per_s"], "red", m["red_flashes_per_s"], flush=True)
bent.unlink(); f32.unlink()
