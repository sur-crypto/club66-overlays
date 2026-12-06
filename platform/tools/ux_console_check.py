"""Master Control UX-04 checks against a real engine (preview bus, Take, tally, command state, stable layout).

    python3 platform/tools/ux_console_check.py <work dir>

Starts the engine with two recorded sets and two live inputs (no portal: the console works on its own), then runs
tools/ux_console.cjs in Chromium. Refusals and lost connections between the console and the engine are simulated in
the browser (the request is answered or dropped before it reaches the engine) and are reported as such.
"""
import json, os, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve(); WORK.mkdir(parents=True, exist_ok=True)
ENGINE = 8741; E = f"http://127.0.0.1:{ENGINE}"
for name, hz in (("a", 440), ("b", 550)):
    if not (WORK / f"{name}.mp4").exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=300", "-f", "lavfi",
                        "-i", f"sine=frequency={hz}:sample_rate=48000:duration=300", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(WORK / f"{name}.mp4")], check=True)
(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()
eng = subprocess.Popen(
    ["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"), "--port", str(ENGINE),
     "--preset", "ultrafast", "--state-dir", str(WORK / "state"), "--file", f"a={WORK / 'a.mp4'}", "--file", f"b={WORK / 'b.mp4'}",
     "--srt", "artist-a=9341", "--srt-vj", "vj-a=9343"], cwd=ROOT / "engine",
    env={**os.environ, "CLUB66_OPERATOR_TOKEN": "check"}, stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
ok = False
try:
    for _ in range(80):
        try:
            if json.loads(urllib.request.urlopen(E + "/state", timeout=2).read())["sources"]["station:loop"]["thumb"]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    r = subprocess.run(["node", str(ROOT / "tools" / "ux_console.cjs"), E, str(WORK)], capture_output=True, text=True, timeout=300)
    print(r.stdout, r.stderr[-3000:])
    ok = "ALL PASS" in r.stdout and eng.poll() is None
    print("engine never fatal" if eng.poll() is None else "ENGINE EXITED")
finally:
    if eng.poll() is None:
        eng.terminate(); eng.wait(10)
sys.exit(0 if ok else 1)
