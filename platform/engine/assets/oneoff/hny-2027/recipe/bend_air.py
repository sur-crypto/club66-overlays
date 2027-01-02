"""CLUB66 New Year stream (1 Jan 2027): the weather and space loops through PERFORM's analog chain, the whole time
(Director: "I want the analog instrument running the whole time"). Heavy bending, as in the Director's mock. Each
loop's credit goes on after the bend, crisp, as on-air graphics sit over the picture.
Needs: ./clips (build_space.py), ./raw (its frames), ./credits, ./perform (signal.js, controls.js, perform_bend.cjs).
Output: ./air/*.mp4 (1920x1080, 30 fps, BT.709)."""
import subprocess, sys, time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
P = HERE / "perform"
AIR = HERE / "air"; AIR.mkdir(exist_ok=True)
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
BENT = '{"timebase":30,"wow":50,"jitter":40,"bentSignal":35,"vbend":40,"ghost":15}'   # the heavy-bending mock
FF = ["ffmpeg", "-nostdin", "-v", "error", "-y"]

# 1. The whole-Earth loops, clean: the disk kept, black outside it (NOAA's emblem and caption strip are outside the disk)
S = 1080
mask = Image.new("L", (S, S), 0)
r = 0.478 * S
ImageDraw.Draw(mask).ellipse((S / 2 - r, S / 2 - r + 0.004 * S, S / 2 + r, S / 2 + r + 0.004 * S), fill=255)
mask.filter(ImageFilter.GaussianBlur(1.2)).save(HERE / "disk-mask.png")
for name in ("goes-west-earth", "goes-east-earth"):
    subprocess.run(FF + ["-f", "concat", "-safe", "0", "-i", str(HERE / "raw" / name / "list.txt"),
                         "-loop", "1", "-i", str(HERE / "disk-mask.png"), "-f", "lavfi", "-i", "color=black:s=1920x1080:r=30",
                         "-filter_complex", f"[0]scale={S}:{S}:flags=lanczos,fps=30,format=rgba[e];[1]format=gray,scale={S}:{S}[m];"
                         f"[e][m]alphamerge=shortest=1[d];[2][d]overlay=420:0:shortest=1,format=yuv420p",   # ends with the picture
                         "-c:v", "libx264", "-preset", "medium", "-crf", "16", *TAGS, "-an", str(HERE / "clips" / f"{name}.mp4")],
                   check=True)
    print("clean", name, flush=True)

# 2. Bend, then the credit on top
jobs = [("goes-west-socal", "goes-west-socal"), ("goes-west-earth", "goes-west-earth"), ("goes-east-earth", "goes-east-earth"),
        ("earth-epic", "earth-epic"), ("sun-0171", "sun"), ("sun-0193", "sun"), ("sun-0304", "sun"), ("sun-0131", "sun")]
for clip, credit in jobs:
    t0 = time.time()
    a = subprocess.Popen(FF + ["-i", str(HERE / "clips" / f"{clip}.mp4"), "-vf", "scale=752:240:flags=area,format=rgba",
                               "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    b = subprocess.Popen(["node", str(P / "perform_bend.cjs"), str(P), BENT], stdin=a.stdout, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL)
    a.stdout.close()
    c = subprocess.run(FF + ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "736x240", "-framerate", "30", "-i", "-",
                             "-i", str(HERE / "credits" / f"{credit}.png"), "-filter_complex",
                             "[0]scale=1920:1080:flags=bicubic,format=rgba[v];[v][1]overlay=0:0,format=yuv420p",
                             "-c:v", "libx264", "-preset", "medium", "-crf", "18", *TAGS, "-an", str(AIR / f"{clip}.mp4")],
                       stdin=b.stdout)
    b.wait(); a.wait()
    print("bent", clip, "ok" if c.returncode == 0 and b.returncode == 0 else "FAILED", f"{time.time() - t0:.0f}s", flush=True)
print("DONE", flush=True)
