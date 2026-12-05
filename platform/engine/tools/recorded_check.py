"""Recorded sets, end to end: play once from the top, sound-only files with the visuals.

    python3 platform/engine/tools/recorded_check.py /tmp/c66-recorded-check

Makes a 10 s WAV (sound only) and an 8 s MP4, runs the engine with both, and checks: sets are
cued and do not run before they are taken; taking a set starts it at the beginning; a WAV
cannot be "taken" as picture and sound, but plays with the visuals as the picture and is heard
on the programme; at the end the sound falls back to silence while the picture stays; taking it
again starts from the top; cue works only off air; kill and allow again leave it cued.
Needs ffmpeg and the engine's GStreamer packages.
"""
import json, os, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

WORK = Path(sys.argv[1]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN = 8714, "rec-token"
WORK.mkdir(parents=True, exist_ok=True)
(WORK / "state").mkdir(exist_ok=True)
U = f"http://127.0.0.1:{PORT}"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def sh(*a):
    subprocess.run(a, check=True, capture_output=True)


def state():
    return json.loads(urllib.request.urlopen(U + "/state", timeout=3).read())


def post(path, body=None):
    req = urllib.request.Request(U + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=5).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def send(op, source=None, value=None):
    r = post("/command", {"op": op, "source": source, "value": value, "actor": "check", "idempotency_key": str(uuid.uuid4())})
    time.sleep(0.3)
    return r


def wait(pred, timeout):
    t = time.time()
    while time.time() - t < timeout:
        try:
            s = state()
            if pred(s):
                return s
        except Exception:
            pass                       # engine still starting
        time.sleep(0.25)
    return state()


sh("ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=10", "-ac", "2",
   "-c:a", "pcm_s16le", str(WORK / "mix.wav"))
sh("ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=8", "-f", "lavfi", "-i",
   "sine=frequency=660:sample_rate=48000:duration=8", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
   "-c:a", "aac", "-shortest", str(WORK / "av.mp4"))
env = {**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN}
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"),
                        "--port", str(PORT), "--preset", "ultrafast", "--state-dir", str(WORK / "state"),
                        "--file", f"mix={WORK / 'mix.wav'}", "--file", f"av={WORK / 'av.mp4'}"],
                       cwd=ENGINE, env=env, stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
try:
    s = wait(lambda s: s["programme"]["fps"], 15)
    m, a = s["sources"]["file:mix"], s["sources"]["file:av"]
    check("sets start cued", m["phase"] == "cued" and a["phase"] == "cued", (m["phase"], a["phase"]))
    check("WAV is sound only; MP4 has picture", not m["has_video"] and a["has_video"] and abs(m["duration_s"] - 10) < 0.5)
    time.sleep(4)
    send("take_source", "file:av")
    s = wait(lambda s: s["sources"]["file:av"]["phase"] == "playing" and (s["sources"]["file:av"]["position_s"] or 0) > 0, 4)
    check("taking a set starts it at the beginning", (s["sources"]["file:av"]["position_s"] or 99) < 2.5,
          s["sources"]["file:av"]["position_s"])
    r = send("take_source", "file:mix")
    check("a sound-only set cannot be taken as picture and sound", not r["accepted"] and "sound only" in r["reason"], r.get("reason"))
    send("select_audio", "file:mix")
    send("select_video", "visual:player")
    s = wait(lambda s: s["programme"]["audio_rms_db"] and max(s["programme"]["audio_rms_db"]) > -30, 4)
    e = s["engine"]
    check("plays with the visuals and is heard", e["audio_bus"] == "file:mix" and e["video_bus"] == "visual:player"
          and max(s["programme"]["audio_rms_db"]) > -30, s["programme"]["audio_rms_db"])
    s = wait(lambda s: s["sources"]["file:mix"]["phase"] == "ended", 14)
    check("ends after one play", s["sources"]["file:mix"]["phase"] == "ended")
    s = wait(lambda s: s["engine"]["audio_bus"] == "safe:silence", 4)
    check("at the end: sound falls back, picture stays", s["engine"]["audio_bus"] == "safe:silence" and
          s["engine"]["video_bus"] == "visual:player", (s["engine"]["audio_bus"], s["engine"]["video_bus"]))
    send("select_audio", "file:mix")
    s = wait(lambda s: s["sources"]["file:mix"]["phase"] == "playing", 3)
    check("taking it again starts from the top", s["sources"]["file:mix"]["phase"] == "playing" and
          (s["sources"]["file:mix"]["position_s"] or 0) < 2.5, s["sources"]["file:mix"]["position_s"])
    check("cue refused while on air", "error" in post("/source/file%3Amix/cue"))
    send("take_source", "station:loop")
    post("/source/file%3Amix/cue")
    s = wait(lambda s: s["sources"]["file:mix"]["phase"] == "cued", 3)
    check("cue off air returns it to the start", s["sources"]["file:mix"]["phase"] == "cued")
    send("kill_source", "file:mix")
    check("kill stops it", not state()["sources"]["file:mix"]["running"])
    send("reauthorize_source", "file:mix")
    s = wait(lambda s: s["sources"]["file:mix"]["running"], 3)
    check("allowed again: cued, not playing", s["sources"]["file:mix"]["phase"] == "cued")
    check("programme ran throughout", (state()["programme"]["fps"] or 0) > 25 and eng.poll() is None)
finally:
    eng.terminate(); eng.wait(10)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
