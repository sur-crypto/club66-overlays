"""OSC bridge check against the real engine booth (run by vj_live_check.py --engine when C66_VJ_OSC_PYTHON names a
Python with python-osc). Proves: a fader reaches the booth's preview; a burst of 200 fader moves becomes a handful of
edits with the last value winning; layer on/off and a source by number work; a pad presses Tap; Booth black, Kill and
Send to programme addresses are refused and change nothing; the bridge will not listen beyond this computer unless told.

    CLUB66_OPERATOR_TOKEN=... <python with python-osc> vj_osc_check.py <booth url>
"""
import json, os, socket, subprocess, sys, time, urllib.request
from pathlib import Path

from pythonosc.udp_client import SimpleUDPClient

url = sys.argv[1].rstrip("/")
auth = {"Authorization": "Bearer " + os.environ.get("CLUB66_OPERATOR_TOKEN", "")}
bridge = Path(__file__).with_name("vj_osc_bridge.py")
results, ok = [], True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    results.append({"name": name, "ok": bool(cond), "detail": detail})
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)


def st():
    return json.loads(urllib.request.urlopen(url + "/state", timeout=3).read())


def wait(pred, secs=4.0):
    end = time.time() + secs
    while time.time() < end:
        s = st()
        if pred(s):
            return s
        time.sleep(0.05)
    return st()


with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s_:
    s_.bind(("127.0.0.1", 0)); port = s_.getsockname()[1]
log = open(Path(os.environ.get("TMPDIR", "/tmp")) / f"vj-osc-bridge-{port}.log", "w+")
p = subprocess.Popen([sys.executable, str(bridge), "--booth", url, "--listen", f"127.0.0.1:{port}"], stdout=log, stderr=subprocess.STDOUT)
try:
    time.sleep(1.0)
    c = SimpleUDPClient("127.0.0.1", port)
    c.send_message("/booth/layer/1/opacity", 0.3)
    s = wait(lambda s: abs(s["smart_vj"]["preview"][0]["opacity"] - 0.3) < 0.001)
    check("a fader reaches the booth's preview", abs(s["smart_vj"]["preview"][0]["opacity"] - 0.3) < 0.001, s["smart_vj"]["preview"][0]["opacity"])
    rev0 = s["smart_vj"]["revision"]
    for i in range(200):                                          # a fader thrown across its range for a second
        c.send_message("/booth/layer/1/opacity", i / 199 * 0.9)
        time.sleep(0.005)
    c.send_message("/booth/layer/1/opacity", 0.62)
    s = wait(lambda s: abs(s["smart_vj"]["preview"][0]["opacity"] - 0.62) < 0.001)
    edits = s["smart_vj"]["revision"] - rev0
    check("200 fader moves become a handful of edits, the last value winning",
          abs(s["smart_vj"]["preview"][0]["opacity"] - 0.62) < 0.001 and 1 <= edits <= 30, f"{edits} edits")
    on = s["smart_vj"]["preview"][1]["enabled"]
    c.send_message("/booth/layer/2/enabled", 0 if on else 1)
    s = wait(lambda s: s["smart_vj"]["preview"][1]["enabled"] == (not on))
    check("layer on/off", s["smart_vj"]["preview"][1]["enabled"] == (not on))
    c.send_message("/booth/layer/2/enabled", 1 if on else 0)
    wait(lambda s: s["smart_vj"]["preview"][1]["enabled"] == on)
    srcs = s["smart_vj"]["sources"]
    c.send_message("/booth/layer/1/source", 1)
    s = wait(lambda s: s["smart_vj"]["preview"][0]["source"] == srcs[1])
    check("a source by its number", s["smart_vj"]["preview"][0]["source"] == srcs[1], s["smart_vj"]["preview"][0]["source"])
    c.send_message("/booth/tap", 1); time.sleep(0.8)
    log.seek(0); text = log.read()
    check("a pad presses Tap (the booth accepts it)", "tap: accepted" in text, text.strip().splitlines()[-1:] if text.strip() else "")
    # A take button: its press takes once; its release (0) is not a second take (desktop review, 26 Dec: the release
    # became an instant cut). The engine logs it as from the OSC bridge.
    log.seek(0); n0 = log.read().count("take: ")
    c.send_message("/booth/take", 1.0); time.sleep(0.15); c.send_message("/booth/take", 0.0); time.sleep(0.8)
    log.seek(0); text = log.read()
    audit = json.loads(urllib.request.urlopen(urllib.request.Request(url + "/audit", headers=auth), timeout=3).read())
    takes = [e for e in audit if e.get("op") == "smart_vj:take"]
    check("a take button takes once per press, logged as from the OSC bridge",
          text.count("take: ") - n0 == 1 and takes and takes[-1].get("actor") == "OSC bridge", [text.count("take: ") - n0, takes[-1:] and takes[-1].get("actor")])
    c.send_message("/booth/take", [0, 0])                         # two values: now, a cut (cancels any queued take)
    c.send_message("/booth/layer/1/opacity", float("nan")); c.send_message("/booth/layer/1/source", float("inf"))
    c.send_message("/booth/take", "soon"); time.sleep(0.6)
    c.send_message("/booth/layer/1/opacity", 0.44)
    s = wait(lambda s: abs(s["smart_vj"]["preview"][0]["opacity"] - 0.44) < 0.001)
    log.seek(0); text = log.read()
    check("nonsense values are refused with a line each, and the bridge keeps working",
          abs(s["smart_vj"]["preview"][0]["opacity"] - 0.44) < 0.001 and "Traceback" not in text and text.count("refused /booth/") >= 3,
          {"refusals": text.count("refused /booth/"), "traceback": "Traceback" in text})
    before = st()
    for a in ("/booth/black", "/booth/kill", "/booth/route", "/booth/reset", "/booth/allow", "/booth/layer/1/black", "/c66/stop"):
        c.send_message(a, 1)
    time.sleep(0.8)
    after = st()
    log.seek(0); text = log.read()
    check("Booth black, Kill, Send to programme and the rest are refused and change nothing",
          after["smart_vj"]["black"] == before["smart_vj"]["black"] and after["engine"]["video_bus"] == before["engine"]["video_bus"]
          and after["engine"]["killed_sources"] == before["engine"]["killed_sources"] and text.count("refused /") >= 7,
          {"refusals": text.count("refused /"), "black before/after": [before["smart_vj"]["black"], after["smart_vj"]["black"]]})
    r = subprocess.run([sys.executable, str(bridge), "--booth", url, "--listen", "0.0.0.0:0"], capture_output=True, text=True, timeout=10)
    check("the bridge will not listen beyond this computer without --allow-network and --allow-from",
          r.returncode == 2 and "refusing" in r.stderr, r.stderr.strip()[:120])
    check("the operator token never appears in the bridge's log", os.environ.get("CLUB66_OPERATOR_TOKEN", "x") not in text)
    # On the network, only listed senders: this computer (127.0.0.1) is not listed here, so it is ignored.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s_:
        s_.bind(("127.0.0.1", 0)); port2 = s_.getsockname()[1]
    q = subprocess.Popen([sys.executable, str(bridge), "--booth", url, "--listen", f"127.0.0.1:{port2}", "--allow-network",
                          "--allow-from", "192.0.2.10"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        was = st()["smart_vj"]["preview"][0]["opacity"]
        SimpleUDPClient("127.0.0.1", port2).send_message("/booth/layer/1/opacity", 0.11 if abs(was - 0.11) > 0.01 else 0.22)
        time.sleep(1.0)
        check("with --allow-network, a sender not listed with --allow-from is ignored", st()["smart_vj"]["preview"][0]["opacity"] == was,
              st()["smart_vj"]["preview"][0]["opacity"])
    finally:
        q.terminate(); q.wait(5)
    # A range is a range (it was compared as a string, so it never matched), and names are refused at the start.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s_:
        s_.bind(("127.0.0.1", 0)); port3 = s_.getsockname()[1]
    q = subprocess.Popen([sys.executable, str(bridge), "--booth", url, "--listen", f"127.0.0.1:{port3}", "--allow-network",
                          "--allow-from", "127.0.0.0/8"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        SimpleUDPClient("127.0.0.1", port3).send_message("/booth/layer/1/opacity", 0.27)
        s = wait(lambda s: abs(s["smart_vj"]["preview"][0]["opacity"] - 0.27) < 0.001)
        check("--allow-from takes a range (127.0.0.0/8 lets this computer in)", abs(s["smart_vj"]["preview"][0]["opacity"] - 0.27) < 0.001,
              s["smart_vj"]["preview"][0]["opacity"])
    finally:
        q.terminate(); q.wait(5)
    r = subprocess.run([sys.executable, str(bridge), "--booth", url, "--listen", "127.0.0.1:0", "--allow-network",
                        "--allow-from", "tablet.local"], capture_output=True, text=True, timeout=10)
    r2 = subprocess.run([sys.executable, str(bridge), "--booth", url, "--listen", "127.0.0.1:0", "--allow-network"],
                        capture_output=True, text=True, timeout=10)
    check("a name in --allow-from, or --allow-network with no sender, is refused at the start",
          r.returncode == 2 and "not names" in r.stderr and r2.returncode == 2, [r.stderr.strip()[:80], r2.stderr.strip()[:80]])
finally:
    p.terminate()
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        p.kill()
print("OSC_CHECK", json.dumps(results))
sys.exit(0 if ok else 1)
