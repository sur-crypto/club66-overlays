"""One loop, played by the mix at a point in it, with a given PERFORM setting; measured for flashes.
python3 sun_variant.py <mix.wav> <at s> <clip> <seconds> <name> '<cfg json>'"""
import subprocess, sys, json
from pathlib import Path
import photosafe

HERE = Path(__file__).resolve().parent
P = HERE / "perform"
mix, at, clip, secs, name, cfg = sys.argv[1], float(sys.argv[2]), sys.argv[3], float(sys.argv[4]), sys.argv[5], json.loads(sys.argv[6])
FF = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
f32 = HERE / f"v-{name}.f32"
subprocess.run(FF + ["-ss", str(at - 5), "-t", str(secs + 6), "-i", mix, "-af", "pan=mono|c0=0.5*c0+0.5*c1", "-ar", "48000",
                     "-f", "f32le", str(f32)], check=True)
cfg.update({"rate": 48000, "start": 5})
a = subprocess.Popen(FF + ["-stream_loop", "-1", "-t", str(secs), "-i", str(HERE / "clips" / f"{clip}.mp4"), "-vf",
                           "fps=30,scale=752:240:flags=area,format=rgba", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
b = subprocess.Popen(["node", str(P / "perform_music.cjs"), str(P), str(f32), json.dumps(cfg)], stdin=a.stdout,
                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
a.stdout.close()
out = HERE / f"v-{name}.mp4"
subprocess.run(FF + ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "736x240", "-framerate", "30", "-i", "-", "-vf",
                     "scale=1920:1080:flags=bicubic,format=yuv420p", "-c:v", "libx264", "-preset", "fast", "-crf", "18", str(out)],
               stdin=b.stdout, check=True)
b.wait(); a.wait(); f32.unlink()
m = photosafe.analyse(out, seconds=secs)
print(name, "flashes/s", m["flashes_per_s"], "red", m["red_flashes_per_s"], "luma", m["luma_flashes_per_s"], flush=True)
