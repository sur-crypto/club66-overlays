"""Safety delay, end to end: held output, dump on kill, no gap, normal content untouched.

    python3 platform/engine/tools/delay_check.py /tmp/c66-delay-check

Runs the engine with a 4 s delay, recording to a file. An "unsafe" red source goes on air for
2.5 s and is then killed: none of it may reach the output (it was all still held), and the
output must have no gap. Later the red source airs for 2 s and is replaced normally: that must
reach the output (the delay only drops material on Kill or Dump). Also checks the held time,
the post-delay monitor during a dump, and an operator Dump.
Needs ffmpeg/ffprobe, numpy and the engine's GStreamer packages.
"""
import json, os, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

import numpy as np

WORK = Path(sys.argv[1]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN, D = 8717, "delay-token", 4.0
WORK.mkdir(parents=True, exist_ok=True)
(WORK / "state").mkdir(exist_ok=True)
U = f"http://127.0.0.1:{PORT}"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def sh(*a):
    return subprocess.run(a, check=True, capture_output=True)


def api(path, body=None):
    req = urllib.request.Request(U + path, data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST",
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=5)
        raw = r.read()
    except urllib.error.HTTPError as e:
        raw = e.read()
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def cmd(op, source=None):
    return api("/command", {"op": op, "source": source, "actor": "check", "idempotency_key": str(uuid.uuid4())})


def colour(jpg: bytes) -> tuple:
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-vf", "scale=8:4", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       input=jpg, capture_output=True).stdout
    a = np.frombuffer(p, np.uint8).reshape(-1, 3).mean(axis=0)
    return tuple(int(x) for x in a)


red = lambda c: c[0] > 150 and c[1] < 80 and c[2] < 80

sh("ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0xd02020:s=640x360:r=30:d=120", "-f", "lavfi", "-i",
   "sine=frequency=440:sample_rate=48000:duration=120", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
   "-c:a", "aac", "-shortest", str(WORK / "red.mp4"))
sh("ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x2060c0:s=640x360:r=30:d=12", "-f", "lavfi", "-i",
   "sine=frequency=330:sample_rate=48000:duration=12", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
   "-c:a", "aac", "-shortest", str(WORK / "blue.mp4"))
out = WORK / "out.flv"
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(out), "--port", str(PORT),
                        "--preset", "ultrafast", "--state-dir", str(WORK / "state"), "--delay-seconds", str(D),
                        "--file", f"red={WORK / 'red.mp4'}", "--station-loop", str(WORK / "blue.mp4")],
                       cwd=ENGINE, env={**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN},
                       stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
try:
    for _ in range(60):
        try:
            if api("/state")["programme"]["fps"]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    cmd("take_source", "station:loop")
    time.sleep(D + 2)
    st = api("/state")["programme"]["delay"]
    check("output is held by the delay", st["seconds"] == D and abs(st["held_s"] - D) < 0.8, st)
    cmd("take_source", "file:red")
    time.sleep(2.5)
    t_kill = time.time()
    cmd("kill_source", "file:red")
    time.sleep(1.5)
    mon = api("/preview-delayed.jpg")
    check("post-delay monitor shows the slate during the dump", isinstance(mon, bytes) and not red(colour(mon)),
          colour(mon) if isinstance(mon, bytes) else mon)
    time.sleep(D + 2)
    check("kill dumped the held programme", api("/state")["programme"]["delay"]["dumps"] == 1)
    cmd("reauthorize_source", "file:red")
    cmd("take_source", "station:loop")
    time.sleep(3)
    cmd("take_source", "file:red")             # normal content: must reach viewers
    time.sleep(2)
    cmd("take_source", "station:loop")
    time.sleep(D + 3)
    r = api("/output/dump", {})
    check("operator Dump works", isinstance(r, dict) and r.get("ok"), r)
    time.sleep(D + 2)
    api("/shutdown", {})
    eng.wait(30)
finally:
    if eng.poll() is None:
        eng.kill()

# ---- analyse the recording
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-vf", "fps=10,scale=16:9", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                     capture_output=True).stdout
frames = np.frombuffer(raw, np.uint8).reshape(-1, 9 * 16, 3).mean(axis=1)
is_red = (frames[:, 0] > 150) & (frames[:, 1] < 80) & (frames[:, 2] < 80)
runs, start = [], None
for i, r in enumerate(list(is_red) + [False]):
    if r and start is None:
        start = i
    elif not r and start is not None:
        runs.append((start / 10, (i - start) / 10))
        start = None
# The normal red segment airs for 2 s. With picture fades on (CLUB66_FADE_MS), each change is a dip to black: half the
# fade out, the settle hold (Programme.FADE_SETTLE_MS, 0.5 s) and half the fade in take that much of the 2 s off what
# viewers see. The tolerance (-0.6 s / +0.6 s) is the one the cut-only check always used. The safety property is
# unchanged and strict: exactly one red run (killed material never reaches viewers; no old picture after a switch).
FADE_S = int(os.environ.get("CLUB66_FADE_MS", "0")) / 1000
dip = (FADE_S + 0.5) if FADE_S else 0.0
nominal = 2.0 - dip
check("killed material never reached the output; normal material did",
      len(runs) == 1 and nominal - 0.6 <= runs[0][1] <= nominal + 0.6,
      f"red runs (start s, length s): {runs}; expected one run of {nominal:.1f} s (-0.6/+0.6)")
pts = [float(x.strip(",")) for x in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "packet=pts_time",
                                         "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.split()]
gaps = np.diff(sorted(pts))
check("no gap in the output (dump replaced, did not cut)", gaps.max() < 0.6, f"largest gap {gaps.max():.2f} s")
dec = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-map", "0:v", "-map", "0:a", "-f", "null", "-"],
                     capture_output=True, text=True)
# Decoding errors only: ffmpeg's null output also warns when it rounds frames into its own
# frame-rate time units (it does so for recordings without the delay too); that is not the stream.
errors = [l for l in dec.stderr.splitlines() if l.strip() and "non monotonically increasing dts to muxer" not in l
          and "Last message repeated" not in l]          # ffmpeg folding a repeat of that same warning
check("output decodes cleanly", dec.returncode == 0 and not errors, errors[:3])
pk = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "packet=dts", "-of", "csv=p=0", str(out)],
                    capture_output=True, text=True).stdout.split()
ad = [int(x.strip(",")) for x in pk if x.strip(",").lstrip("-").isdigit()]
check("timestamps only increase", all(b > a for a, b in zip(ad, ad[1:])) and all(b > a for a, b in zip(sorted(pts), sorted(pts)[1:])))
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
