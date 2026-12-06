"""Network output, end to end: bounded reconnection, stop and resume against a local RTMP server.

    python3 platform/engine/tools/output_check.py /tmp/c66-output-check

Runs the engine against ffmpeg acting as the RTMP destination, then: drops the destination
(engine must retry while the programme keeps running), brings it back (engine reconnects and
the new stream decodes from its first frame), stops output (the connection closes and nothing
reconnects, even with a destination waiting), resumes (connects again), and leaves the
destination away until the retries run out (engine waits for an operator, who can reconnect).
Needs ffmpeg/ffprobe and the engine's GStreamer packages.
"""
import json, os, shutil, signal, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

WORK = Path(sys.argv[1]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN, RTMP = 8712, "out-token", "rtmp://127.0.0.1:19351/live/test"
WORK.mkdir(parents=True, exist_ok=True)
(WORK / "state").mkdir(exist_ok=True)
for f in WORK.glob("seg*.flv"):
    f.unlink()
U = f"http://127.0.0.1:{PORT}"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def listener(n):
    return subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-listen", "1", "-f", "flv", "-i", RTMP, "-c", "copy",
                             str(WORK / f"seg{n}.flv")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def state():
    return json.loads(urllib.request.urlopen(U + "/state", timeout=3).read())


def out():
    return state()["programme"]["output"]


def post(path, body=None):
    req = urllib.request.Request(U + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=8).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def send(op):
    return post("/command", {"op": op, "actor": "check", "idempotency_key": str(uuid.uuid4())})


def wait(pred, timeout):
    t = time.time()
    while time.time() - t < timeout:
        try:
            if pred(out()):
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def decodes(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"], capture_output=True, text=True)
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return r.returncode == 0 and not r.stderr.strip() and {"video", "audio"} <= set(p.stdout.split()), r.stderr[:200]


ff = listener(1)
time.sleep(1)
env = {**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN, "CLUB66_OUTPUT": RTMP}
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--port", str(PORT), "--preset", "ultrafast",
                        "--reconnect-attempts", "3", "--state-dir", str(WORK / "state")],
                       cwd=ENGINE, env=env, stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
try:
    check("connects to the destination", wait(lambda o: o["state"] == "connected", 25))
    time.sleep(6)
    o = out()
    check("reports what it actually sends (about the encode rate) with no backlog",
          o.get("sent_kbps") and 2500 < o["sent_kbps"] < 9000 and (o.get("backlog_s") or 0) < 1.0 and o.get("overruns") == 0,
          {k: o.get(k) for k in ("sent_kbps", "backlog_s", "overruns")})
    time.sleep(3)
    ff.send_signal(signal.SIGINT); ff.wait(10)
    f0 = state()["programme"]["frames"]
    check("destination lost: engine retries", wait(lambda o: o["state"] in ("retrying", "connecting") and o["reconnects"] >= 1, 25),
          out()["last_error"])
    time.sleep(2)
    s = state()["programme"]
    check("programme keeps running while the output is down", s["frames"] > f0 and (s["fps"] or 0) > 25, s["fps"])
    ff = listener(2)
    check("reconnects when the destination returns", wait(lambda o: o["state"] == "connected", 40), out()["state"])
    time.sleep(4)
    send("stop_all_output")
    check("stop closes the connection", wait(lambda o: o["state"] == "stopped", 5) and ff.wait(15) is not None)
    d, why = decodes(WORK / "seg2.flv")
    check("reconnected stream decodes from its first frame", d, why)
    ff = listener(3)
    time.sleep(8)
    check("stopped: no reconnect even with a destination waiting", out()["state"] == "stopped" and
          (not (WORK / "seg3.flv").exists() or (WORK / "seg3.flv").stat().st_size == 0))
    send("resume")
    check("resume connects again", wait(lambda o: o["state"] == "connected", 25))
    ff.send_signal(signal.SIGINT); ff.wait(10)
    check("retries are bounded, then it waits for an operator", wait(lambda o: o["state"] == "failed", 90), out())
    r = post("/output/reconnect")
    check("operator reconnect starts a fresh set of attempts", r.get("ok") and r["output"]["attempts"] == 0, r)
    ff = listener(4)
    check("and connects", wait(lambda o: o["state"] == "connected", 40), out()["state"])
    check("engine never fatal", eng.poll() is None)
    log = (WORK / "engine.log").read_text()
    check("stream key never logged", "live/test" not in log)
finally:
    eng.terminate(); eng.wait(10)
    ff.kill()
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
