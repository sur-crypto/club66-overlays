"""A 45 s preview: the Director's mix playing PERFORM, over three space loops, credits on top, the mix's sound.
python3 music_preview.py <mix.wav> <start s>"""
import subprocess, sys, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = HERE / "perform"
mix, at = sys.argv[1], float(sys.argv[2])
LEN, PRE = 45.0, 5.0                     # the ear gets 5 s of the mix before the picture starts
FF = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
# the analyser's input: the mix, mono as Web Audio down-mixes it
subprocess.run(FF + ["-ss", str(at - PRE), "-t", str(LEN + PRE + 1), "-i", mix, "-af", "pan=mono|c0=0.5*c0+0.5*c1",
                     "-ar", "48000", "-f", "f32le", str(HERE / "excerpt.f32")], check=True)
cfg = {"rate": 48000, "start": PRE, "trace": str(HERE / "preview-trace.json"),
       "base": {"timebase": 30, "wow": 50, "jitter": 40, "bentSignal": 35, "vbend": 40, "ghost": 15, "hAudio": 30, "vAudio": 20},
       "bass": ["bend", 80], "parts": [{"from": 27, "to": 45, "bass": ["bend", 25]}]}   # the red Sun: a gentler kick (photosafe)
parts = [("goes-west-socal", 15), ("goes-east-earth", 12), ("sun-0304", 18)]
inputs, chains, t = [], [], 0
for i, (c, d) in enumerate(parts):
    inputs += ["-stream_loop", "-1", "-t", str(d), "-i", str(HERE / "clips" / f"{c}.mp4")]
    chains.append(f"[{i}]fps=30,scale=752:240:flags=area,format=rgba,setsar=1[p{i}]")
fc = ";".join(chains) + ";" + "".join(f"[p{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1[v]"
a = subprocess.Popen(FF + inputs + ["-filter_complex", fc, "-map", "[v]", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
b = subprocess.Popen(["node", str(P / "perform_music.cjs"), str(P), str(HERE / "excerpt.f32"), json.dumps(cfg)],
                     stdin=a.stdout, stdout=subprocess.PIPE)
a.stdout.close()
creds = [("goes-west-socal", 0, 15), ("goes-east-earth", 15, 27), ("sun", 27, 45)]
ci, over, last = [], "[0]scale=1920:1080:flags=bicubic,format=rgba[b0]", "b0"
for k, (c, s, e) in enumerate(creds):
    ci += ["-i", str(HERE / "credits" / f"{c}.png")]
    over += f";[{last}][{k + 2}]overlay=0:0:enable='between(t,{s},{e - 0.001})'[b{k + 1}]"; last = f"b{k + 1}"
subprocess.run(FF + ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "736x240", "-framerate", "30", "-i", "-",
                     "-ss", str(at), "-t", str(LEN), "-i", mix, *ci, "-filter_complex", over + f";[{last}]format=yuv420p[o]",
                     "-map", "[o]", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18", *TAGS,
                     "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", str(HERE / "music-preview.mp4")],
               stdin=b.stdout, check=True)
b.wait(); a.wait()
print("preview ok" if b.returncode == 0 else "driver FAILED", flush=True)
