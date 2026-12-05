"""Signal quality, end to end: frozen picture and sustained silence (spec 07).

    python3 platform/engine/tools/signal_check.py /tmp/c66-signal-check

Runs the engine with short thresholds (6 s) and two SRT inputs: a still picture with silent sound,
and a moving picture with quiet music. Checks: the moving input with quiet music raises nothing; the
still picture on air is detected as frozen and moved to the fallback while its sound stays; silence
on the programme raises an alert but changes nothing (it may be intentional); alerts clear when the
cause goes away. Needs the engine's GStreamer packages.
"""
import json, os, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

WORK = Path(sys.argv[1]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN = 8720, "signal-token"
WORK.mkdir(parents=True, exist_ok=True)
U = f"http://127.0.0.1:{PORT}"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def state():
    return json.loads(urllib.request.urlopen(U + "/state", timeout=3).read())


def cmd(op, source=None):
    req = urllib.request.Request(U + "/command", method="POST", data=json.dumps(
        {"op": op, "source": source, "actor": "check", "idempotency_key": str(uuid.uuid4())}).encode(),
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=3).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def kinds(s):
    return sorted(a["kind"] for a in s["alerts"])


def publisher(port, pattern, wave, volume):
    return subprocess.Popen([
        "gst-launch-1.0", "-q", "videotestsrc", "is-live=true", f"pattern={pattern}", "!",
        "video/x-raw,width=640,height=360,framerate=30/1", "!", "x264enc", "tune=zerolatency", "speed-preset=ultrafast",
        "bitrate=600", "key-int-max=30", "!", "h264parse", "config-interval=-1", "!", "queue", "!", "mux.",
        "audiotestsrc", "is-live=true", f"wave={wave}", f"volume={volume}", "!", "audioconvert", "!", "avenc_aac", "!",
        "queue", "!", "mux.", "mpegtsmux", "name=mux", "alignment=7", "!", "srtsink", f"uri=srt://127.0.0.1:{port}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"), "--port", str(PORT),
                        "--preset", "ultrafast", "--state-dir", "", "--srt", "still=9331", "--srt", "moving=9332",
                        "--frozen-seconds", "6", "--dead-air-seconds", "6"],
                       cwd=ENGINE, env={**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN},
                       stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
pubs = [publisher(9331, "solid-color", "silence", 1.0), publisher(9332, "ball", "sine", 0.01)]   # sine at -40 dBFS: quiet, not silent
try:
    for _ in range(60):
        try:
            s = state()
            if all((s["sources"][k]["video_age_s"] or 99) < 1 for k in ("live/still", "live/moving")):
                break
        except Exception:
            pass
        time.sleep(0.5)
    cmd("take_source", "live/moving")
    time.sleep(10)
    s = state()
    check("moving picture with quiet music: no alerts", not s["alerts"] and s["engine"]["video_bus"] == "live/moving",
          (kinds(s), s["programme"]["audio_rms_db"]))
    cmd("take_source", "live/still")
    t0 = time.time()
    switched = None
    while time.time() - t0 < 15:
        s = state()
        if s["engine"]["video_bus"] != "live/still":
            switched = time.time() - t0
            break
        time.sleep(0.25)
    s = state()
    check("still picture on air detected as frozen and moved to the fallback", switched and 5 < switched < 9,
          f"after {switched and round(switched, 1)} s -> {s['engine']['video_bus']}")
    check("its sound stays on air", s["engine"]["audio_bus"] == "live/still")
    check("frozen alert raised, critical", any(a["kind"] == "frozen_picture" and a["level"] == "critical" for a in s["alerts"]))
    time.sleep(4)
    s = state()
    check("silence raises a dead-air alert", "dead_air" in kinds(s), kinds(s))
    check("silence changes nothing on its own", s["engine"]["audio_bus"] == "live/still", s["engine"]["audio_bus"])
    cmd("take_source", "live/moving")
    time.sleep(2)
    s = state()
    check("dead-air alert clears when sound returns", "dead_air" not in kinds(s), kinds(s))
    check("engine never fatal", eng.poll() is None)
finally:
    for p in pubs:
        p.kill()
    eng.terminate(); eng.wait(10)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
