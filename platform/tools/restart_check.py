"""Crash and restart (Artist Sync spec 07; UX-04 "no unsafe resume"): the engine is killed with SIGKILL, as a crash would,
at the worst moments, and restarted the way systemd restarts it. Checks what comes back, and what must not.

    python3 platform/tools/restart_check.py <work dir>
"""
import json, os, signal, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve(); WORK.mkdir(parents=True, exist_ok=True)
PORT = 8756; E = f"http://127.0.0.1:{PORT}"; TOKEN = "restart"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


if not (WORK / "a.mp4").exists():
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=120", "-f", "lavfi",
                    "-i", "sine=frequency=440:sample_rate=48000:duration=120", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(WORK / "a.mp4")], check=True)
(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()


def start():
    p = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", "/dev/null", "--port", str(PORT),
                          "--preset", "ultrafast", "--state-dir", str(WORK / "state"), "--file", f"a={WORK / 'a.mp4'}"],
                         cwd=ROOT / "engine", env={**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN},
                         stdout=open(WORK / "engine.log", "a"), stderr=subprocess.STDOUT)
    for _ in range(120):
        try:
            if state()["programme"]["fps"]:
                return p
        except Exception:
            pass
        time.sleep(0.5)
    return p


def state():
    return json.loads(urllib.request.urlopen(E + "/state", timeout=3).read())


def cmd(op, source=None, value=None, auth=True):
    body = json.dumps({"op": op, "source": source, "value": value, "actor": "restart-check", "idempotency_key": str(uuid.uuid4())}).encode()
    h = {"Content-Type": "application/json", **({"Authorization": "Bearer " + TOKEN} if auth else {})}
    try:
        return json.loads(urllib.request.urlopen(urllib.request.Request(E + "/command", data=body, method="POST", headers=h), timeout=5).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def crash(p):
    p.send_signal(signal.SIGKILL); p.wait(10)


procs = []
try:
    # 1. Mid-show: a named artist on air, then killed (unsafe), then everything stopped. Crash.
    p = start(); procs.append(p)
    cmd("set_artist", "file:a", "Kerri Chandler"); cmd("take_source", "file:a")
    time.sleep(1.5)
    check("set up: the artist is on air", state()["engine"]["video_bus"] == "file:a")
    cmd("kill_source", "file:a"); cmd("stop_all_output")
    crash(p)
    p = start(); procs.append(p)
    e = state()["engine"]
    check("after a crash, a stop stays stopped", e["output"] == "stopped_latched", e["output"])
    check("a killed source stays killed", "file:a" in e["killed_sources"], e["killed_sources"])
    check("and the engine stays in Manual (the schedule cannot take anything)", e["mode"] == "manual", e["mode"])
    check("nothing is on air but the slate and silence", (e["video_bus"], e["audio_bus"]) == ("safe:slate", "safe:silence"))
    check("artist names come back", e["artists"].get("file:a") == "Kerri Chandler", e["artists"])
    check("the killed source cannot be taken", not cmd("take_source", "file:a")["accepted"])
    check("resume without the operator credential is refused", not cmd("resume", auth=False)["accepted"])
    r = cmd("resume")
    check("an authorized resume brings the output back on the slate only", r["accepted"] and state()["engine"]["video_bus"] == "safe:slate")
    # 2. Re-allowed, then crash again: nothing stays killed that the operator re-allowed.
    cmd("reauthorize_source", "file:a")
    crash(p)
    p = start(); procs.append(p)
    e = state()["engine"]
    check("after re-allow and a crash: nothing killed, output on", not e["killed_sources"] and e["output"] == "on", e)
    # 3. Crash mid-show with no stop: comes back on the slate; never resumes a source by itself.
    cmd("take_source", "file:a"); time.sleep(1.5)
    crash(p)
    p = start(); procs.append(p)
    e = state()["engine"]
    check("crash mid-show: back on the safe slate, no source restored by itself",
          (e["video_bus"], e["audio_bus"]) == ("safe:slate", "safe:silence"), (e["video_bus"], e["audio_bus"]))
    check("the engine is producing frames again", (state()["programme"]["fps"] or 0) > 25, state()["programme"]["fps"])
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate(); p.wait(10)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
