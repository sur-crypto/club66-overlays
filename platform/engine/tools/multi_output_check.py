"""Two destinations at once (Twitch and Mixcloud), each independent, against two local RTMP servers.

    python3 platform/engine/tools/multi_output_check.py /tmp/c66-multi-output

The engine sends the same programme to both. Checks: the added destination starts off until switched on; both connect and both streams decode; losing one never
touches the other; one switched off stays off while the other carries on, through Stop all / Resume and through an
engine restart; switching on is refused while all output is stopped. (Rights for both destinations at once:
tests/test_visuals.py.) Needs ffmpeg/ffprobe and GStreamer.
"""
import json, os, signal, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

WORK = Path(sys.argv[1]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN = 8722, "multi-token"
A, B = "rtmp://127.0.0.1:19371/live/a", "rtmp://127.0.0.1:19372/live/b"
WORK.mkdir(parents=True, exist_ok=True)
(WORK / "state").mkdir(exist_ok=True)
for f in [*WORK.glob("*.flv"), *(WORK / "state").glob("*")]:
    f.unlink()
U = f"http://127.0.0.1:{PORT}"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def listener(url, name):
    return subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-listen", "1", "-f", "flv", "-i", url, "-c", "copy",
                             str(WORK / f"{name}.flv")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def state():
    return json.loads(urllib.request.urlopen(U + "/state", timeout=3).read())


def outs():
    return {o["id"]: o for o in state()["programme"]["outputs"]}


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
            if pred(outs()):
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def decodes(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"], capture_output=True, text=True)
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return r.returncode == 0 and {"video", "audio"} <= set(p.stdout.split())


def start_engine():
    env = {**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN, "CLUB66_OUTPUT": A, "CLUB66_OUTPUT_2": B}
    e = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--port", str(PORT), "--preset", "ultrafast",
                          "--reconnect-attempts", "5", "--state-dir", str(WORK / "state"), "--extra-output-label", "Second"],
                         cwd=ENGINE, env=env, stdout=open(WORK / "engine.log", "a"), stderr=subprocess.STDOUT)
    for _ in range(60):
        try:
            state(); return e
        except Exception:
            time.sleep(0.5)
    return e


up = lambda i: lambda o: o[i]["state"] == "connected"
fa, fb = listener(A, "a1"), listener(B, "b1")
time.sleep(1)
eng = start_engine()
try:
    o = outs()
    ida, idb = [k for k in o if o[k]["main"]][0], [k for k in o if not o[k]["main"]][0]
    check("two destinations, the first marked main", len(o) == 2 and o[idb]["label"] == "Second", list(o))
    check("the added destination starts off (nothing goes public by itself)",
          wait(lambda o: o[idb]["off"] and o[idb]["state"] == "stopped" and o[ida]["state"] == "connected", 25),
          {k: (v["state"], v["off"]) for k, v in outs().items()})
    check("switched on by the operator", post(f"/outputs/{idb}/on").get("ok"))
    check("both connect", wait(lambda o: o[ida]["state"] == o[idb]["state"] == "connected", 30),
          {k: v["state"] for k, v in outs().items()})
    time.sleep(6)
    o = outs()
    check("both send at about the encode rate", all(2500 < (o[k]["sent_kbps"] or 0) < 9000 for k in o),
          {k: v["sent_kbps"] for k, v in o.items()})

    # The second destination drops: the main one is untouched.
    fb.send_signal(signal.SIGINT); fb.wait(10)
    check("second lost: it retries on its own", wait(lambda o: o[idb]["state"] in ("retrying", "connecting") and o[idb]["reconnects"] >= 1, 25))
    sent0 = outs()[ida]["sent_kbps"]
    time.sleep(3)
    o = outs()
    check("main destination unaffected", o[ida]["state"] == "connected" and o[ida]["reconnects"] == 0 and (o[ida]["sent_kbps"] or 0) > 2500,
          {"state": o[ida]["state"], "reconnects": o[ida]["reconnects"], "kbps": o[ida]["sent_kbps"], "before": sent0})
    fb = listener(B, "b2")
    check("second reconnects when it returns", wait(up(idb), 40))

    # Switch the main off on its own: the second carries on.
    r = post(f"/outputs/{ida}/off")
    check("main switched off on its own", r.get("ok") and wait(lambda o: o[ida]["off"] and o[ida]["state"] == "stopped", 5), r)
    time.sleep(3)
    check("second still on air", outs()[idb]["state"] == "connected" and (outs()[idb]["sent_kbps"] or 0) > 2500)
    audit = json.loads(urllib.request.urlopen(U + "/audit", timeout=3).read())
    check("switching off is audited", any(a.get("op") == "output_off" and a.get("source") == ida for a in audit))

    # Stop all, then resume: the one switched off stays off.
    send("stop_all_output")
    check("stop all stops both", wait(lambda o: all(v["state"] == "stopped" for v in o.values()), 5))
    fb.send_signal(signal.SIGINT); fb.wait(10)       # a test listener takes one connection: start a fresh one
    fb = listener(B, "b2b")
    r = post(f"/outputs/{ida}/on")
    check("switching on refused while all output is stopped", not r.get("ok") and "Resume" in (r.get("error") or ""), r.get("error"))
    send("resume")
    check("resume brings back only the destination that was on", wait(up(idb), 30) and outs()[ida]["off"] and outs()[ida]["state"] == "stopped",
          {k: (v["state"], v["off"]) for k, v in outs().items()})

    # Restart: still off.
    eng.send_signal(signal.SIGKILL); eng.wait(10)
    fb.send_signal(signal.SIGINT); fb.wait(10)
    fb = listener(B, "b3")
    eng = start_engine()
    check("after an engine restart the switched-off destination stays off", wait(lambda o: o[ida]["off"] and o[ida]["state"] == "stopped", 10)
          and wait(up(idb), 30), {k: (v["state"], v["off"]) for k, v in outs().items()})

    # Switch it back on.
    fa.send_signal(signal.SIGINT); fa.wait(10)
    fa = listener(A, "a2")
    r = post(f"/outputs/{ida}/on")
    check("main switched back on and connects", r.get("ok") and wait(up(ida), 30))
    check("unknown destination refused", not post("/outputs/nope/off").get("ok"))
    time.sleep(5)
    for f in (fa, fb):
        f.send_signal(signal.SIGINT); f.wait(10)
    check("main stream decodes", decodes(WORK / "a2.flv"))
    check("second stream decodes", decodes(WORK / "b1.flv"))
    log = (WORK / "engine.log").read_text()
    check("engine never fatal", "FATAL" not in log and "Traceback" not in log, log[-300:] if "Traceback" in log else "")
    check("stream addresses never logged", "/live/a" not in log and "/live/b" not in log)
finally:
    for p in (eng, fa, fb):
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
