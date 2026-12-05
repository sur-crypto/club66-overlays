"""Archive, end to end: record what aired, cut sets only with permission.

    python3 platform/engine/tools/archive_check.py /tmp/c66-archive-check

Runs the engine with a 3 s safety delay and an archive folder, switches the archive on, airs two
named artists' recorded sets (the second is killed part way), switches it off, then cuts sets with
permission for the first artist only. Checks: the first set comes out with the right length and
picture; the second is withheld (no files) and its kill is in the manifest; the killed material
that was dumped is not in the recording; the recording decodes.
Needs ffmpeg/ffprobe, numpy and the engine's GStreamer packages.
"""
import json, os, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

import numpy as np

WORK = Path(sys.argv[1]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN = 8719, "archive-token"
WORK.mkdir(parents=True, exist_ok=True)
(WORK / "state").mkdir(exist_ok=True)
U = f"http://127.0.0.1:{PORT}"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def api(path, body=None):
    req = urllib.request.Request(U + path, data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST",
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=8).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def cmd(op, source=None, value=None):
    return api("/command", {"op": op, "source": source, "value": value, "actor": "check", "idempotency_key": str(uuid.uuid4())})


def media(name, colour, hz):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={colour}:s=640x360:r=30:d=60", "-f", "lavfi",
                    "-i", f"sine=frequency={hz}:sample_rate=48000:duration=60", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(WORK / f"{name}.mp4")], check=True)


def mean_colour(path, at):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-vf", "scale=8:4",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return tuple(int(x) for x in np.frombuffer(raw, np.uint8).reshape(-1, 3).mean(axis=0))


media("one", "0x20a040", 440)
media("two", "0xd02020", 660)
media("blue", "0x2060c0", 330)
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"), "--port", str(PORT),
                        "--preset", "ultrafast", "--state-dir", str(WORK / "state"), "--delay-seconds", "3",
                        "--archive-dir", str(WORK / "archive"), "--file", f"one={WORK / 'one.mp4'}",
                        "--file", f"two={WORK / 'two.mp4'}", "--station-loop", str(WORK / "blue.mp4")],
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
    cmd("set_artist", "file:one", "Artist One")
    cmd("set_artist", "file:two", "Artist Two")
    cmd("take_source", "station:loop")
    r = api("/archive/start", {})
    check("archive switched on", r.get("ok") and r.get("on"), r)
    time.sleep(4)
    cmd("take_source", "file:one"); time.sleep(12)
    cmd("take_source", "file:two"); time.sleep(6)
    cmd("kill_source", "file:two"); time.sleep(2)
    cmd("take_source", "station:loop"); time.sleep(5)
    r = api("/archive/stop", {})
    check("archive switched off", r.get("ok") and not r.get("on"), r)
    api("/shutdown", {})
    eng.wait(30)
finally:
    if eng.poll() is None:
        eng.kill()

recs = sorted((WORK / "archive").glob("programme-*.flv"))
check("one recording with its event log", len(recs) == 1 and recs[0].with_name(recs[0].stem + ".segments.jsonl").exists())
rec = recs[-1]
dec = subprocess.run(["ffmpeg", "-v", "error", "-i", str(rec), "-map", "0:v", "-map", "0:a", "-f", "null", "-"], capture_output=True, text=True)
errs = [l for l in dec.stderr.splitlines() if l.strip() and "non monotonically increasing dts to muxer" not in l]
check("recording decodes", dec.returncode == 0 and not errs, errs[:2])
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(rec), "-vf", "fps=10,scale=16:9", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                     capture_output=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, 144, 3).mean(axis=1)
red_s = ((fr[:, 0] > 150) & (fr[:, 1] < 80)).sum() / 10
check("dumped material is not in the recording", 1.5 <= red_s <= 4.0, f"{red_s:.1f} s of the killed set (aired 6 s, 3 s delay dumped)")
allow = WORK / "permissions.json"
allow.write_text(json.dumps({"Artist One": True, "Artist Two": False}))
subprocess.run([sys.executable, str(Path(__file__).with_name("archive_cut.py")), str(rec), str(WORK / "sets"), "--allow", str(allow),
                "--min-seconds", "3"], check=True, capture_output=True)
man = json.loads((WORK / "sets" / f"{rec.stem}.manifest.json").read_text())
sets = {s["artist"]: s for s in man["sets"]}
one, two = sets.get("Artist One"), sets.get("Artist Two")
check("set with permission is cut", one and one["status"] == "kept" and 10 <= one["files"]["mp4"]["duration_s"] <= 14.5,
      one and one.get("files"))
if one and one["status"] == "kept":
    c = mean_colour(WORK / "sets" / one["files"]["mp4"]["file"], one["files"]["mp4"]["duration_s"] / 2)
    check("and shows that artist's picture", c[1] > 120 and c[0] < 80, c)
    check("sound-only file too", one["files"]["m4a"]["duration_s"] > 9)
check("set without permission is withheld, with no files", two and two["status"].startswith("withheld") and "files" not in two
      and not list((WORK / "sets").glob("*artist-two*")), two and two["status"])
check("its kill is in the manifest", two and any(i["event"] == "kill_source" for i in two["incidents"]), two and two["incidents"])
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
