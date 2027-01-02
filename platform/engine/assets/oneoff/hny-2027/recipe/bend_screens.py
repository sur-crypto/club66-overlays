"""CLUB66 New Year stream (1 Jan 2027): the Spectrum New Year screens through PERFORM's analog chain, the same heavy
bending as the loops, their sound kept. Input ./screens/*-hny.mp4 (from git); output ./air-screens/*-hny-analog.mp4."""
import subprocess, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = HERE / "perform"
OUT = HERE / "air-screens"; OUT.mkdir(exist_ok=True)
BENT = '{"timebase":30,"wow":50,"jitter":40,"bentSignal":35,"vbend":40,"ghost":15}'   # as the loops
FF = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
for n in ("starting", "loop", "end"):
    t0, src = time.time(), HERE / "screens" / f"{n}-hny.mp4"
    a = subprocess.Popen(FF + ["-i", str(src), "-vf", "scale=752:240:flags=area,format=rgba", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    b = subprocess.Popen(["node", str(P / "perform_bend.cjs"), str(P), BENT], stdin=a.stdout, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL)
    a.stdout.close()
    c = subprocess.run(FF + ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "736x240", "-framerate", "30", "-i", "-", "-i", str(src),
                             "-map", "0:v", "-map", "1:a", "-vf", "scale=1920:1080:flags=bicubic,scale=out_color_matrix=bt709:out_range=tv",
                             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-g", "60", "-c:a", "copy", "-shortest",
                             "-movflags", "+faststart", str(OUT / f"{n}-hny-analog.mp4")], stdin=b.stdout)
    b.wait(); a.wait()
    print("bent", n, "ok" if c.returncode == 0 and b.returncode == 0 else "FAILED", f"{time.time() - t0:.0f}s", flush=True)
print("DONE", flush=True)
