"""Visual modes, end to end: runs the real engine against a copy of the visual library and drives every control.

    python3 platform/engine/tools/visuals_check.py platform/engine/assets/visuals /tmp/c66-visuals-check

Checks auto/curated/manual, dwell, hold (through clip loops), skip, cue, visual-only kill and
re-authorisation, picture-only playback of clips with sound, revocation on air and the compliant
fallback when nothing is eligible, with the programme running throughout. Prints PASS/FAIL per check.
Needs the engine's GStreamer packages and /usr/bin/python3.12 (python3-gi).
"""
import json, os, shutil, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

LIB, WORK = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN = 8711, "e2e-token"
WORK.mkdir(parents=True, exist_ok=True)
lib = WORK / "visuals"
if lib.exists():
    shutil.rmtree(WORK / "visuals")
shutil.copytree(LIB, lib)
(lib / "blacklist.json").unlink(missing_ok=True)   # this check exercises the engine's visual modes, not which clips may air
doc = json.loads((lib / "library.json").read_text())
doc["programme"]["dwell_s"] = 5
(lib / "library.json").write_text(json.dumps(doc))
(WORK / "state").mkdir(exist_ok=True)
env = {**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN}
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"),
                        "--port", str(PORT), "--visuals", str(lib / "library.json"), "--destination-id", "twitch",
                        "--state-dir", str(WORK / "state"), "--preset", "ultrafast"],
                       cwd=ENGINE, env=env, stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
U = f"http://127.0.0.1:{PORT}"
ok = True


def state():
    return json.loads(urllib.request.urlopen(U + "/state", timeout=3).read())


def send(op, source=None, value=None):
    body = json.dumps({"op": op, "source": source, "value": value, "actor": "e2e",
                       "idempotency_key": str(uuid.uuid4())}).encode()
    req = urllib.request.Request(U + "/command", data=body, method="POST",
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=3).read())
    except urllib.error.HTTPError as e:
        r = json.loads(e.read())
    time.sleep(0.4)
    return r


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def wait(pred, timeout=8):
    t = time.time()
    while time.time() - t < timeout:
        try:
            s = state()
            if pred(s):
                return s
        except Exception:
            pass
        time.sleep(0.25)
    return state()


try:
    s = wait(lambda s: s["engine"]["visual_current"] and s["programme"]["fps"], 15)
    e = s["engine"]
    check("auto mode starts a cleared clip", e["visual_current"] in doc["assets"], e["visual_current"])
    check("player has no sound bus", "visual:player" not in [k for k, v in s["sources"].items() if False] and
          send("select_audio", "visual:player")["accepted"] is False)
    send("take_source", "station:loop")
    r = send("select_video", "visual:player")
    check("visuals on air, sound untouched", r["accepted"] and r["state"]["audio_bus"] == "station:loop")
    s = wait(lambda s: s["sources"]["visual:player"]["thumb"], 5)
    check("private preview available", s["sources"]["visual:player"]["thumb"])
    first = s["engine"]["visual_current"]
    s = wait(lambda s: s["engine"]["visual_current"] != first, 9)
    time.sleep(2.5)
    check("visuals stay on air through a clip change", state()["engine"]["video_bus"] == "visual:player")
    check("dwell advances the clip", s["engine"]["visual_current"] != first,
          f'{first} -> {s["engine"]["visual_current"]}')
    cur = s["engine"]["visual_current"]
    # Loop: hold a 12 s clip on air for 28 s; the picture must stay live through two loops.
    send("visual_hold")
    stale = []
    for _ in range(28):
        time.sleep(1)
        st = state()
        if st["engine"]["video_bus"] != "visual:player" or (st["sources"]["visual:player"]["video_age_s"] is None or st["sources"]["visual:player"]["video_age_s"] > 1):
            stale.append(st["sources"]["visual:player"]["video_age_s"])
    check("held clip loops seamlessly on air", not stale, str(stale[:3]))
    send("visual_release")
    # A clip with a sound track: its sound must never reach the programme.
    import shutil as sh
    sh.copy(ENGINE / "assets" / "starting.mp4", lib / "clips" / "withsound.mp4")
    d = json.loads((lib / "library.json").read_text())
    import hashlib
    d["assets"]["withsound"] = {**d["assets"][cur], "file": "clips/withsound.mp4", "title": "With sound",
        "sha256": hashlib.sha256((lib / "clips" / "withsound.mp4").read_bytes()).hexdigest()}
    (lib / "library.json").write_text(json.dumps(d))
    time.sleep(1.5)
    r = send("visual_cue", value="withsound")
    time.sleep(2)
    st = state()
    check("clip with a sound track plays picture only", r["accepted"] and st["sources"]["visual:player"]["video_age_s"] is not None
          and st["sources"]["visual:player"]["video_age_s"] < 1 and st["sources"]["visual:player"]["audio_age_s"] is None
          and st["engine"]["audio_bus"] == "station:loop", str(st["sources"]["visual:player"]))
    send("visual_mode", value="auto")
    s = wait(lambda s: s["engine"]["visual_current"] != "withsound", 3)
    cur = s["engine"]["visual_current"]
    r = send("visual_skip")
    check("skip moves on", r["accepted"] and r["state"]["visual_current"] != cur, r["state"]["visual_current"])
    send("visual_hold")
    held = state()["engine"]["visual_current"]
    time.sleep(6)
    check("hold keeps the clip past its dwell", state()["engine"]["visual_current"] == held)
    r = send("visual_skip")
    check("skip while held moves and stays held", r["accepted"] and r["state"]["visual_hold"] and
          r["state"]["visual_current"] != held)
    send("visual_release")
    r = send("visual_mode", value="curated")
    check("curated refused without a collection", not r["accepted"], r.get("reason"))
    check("unknown collection refused", not send("visual_collection", value="nope")["accepted"])
    send("visual_collection", value="calm")
    send("visual_mode", value="curated")
    s = wait(lambda s: s["engine"]["visual_current"] in doc["collections"]["calm"]["items"], 3)
    check("curated plays from the collection at once", s["engine"]["visual_current"] in doc["collections"]["calm"]["items"],
          s["engine"]["visual_current"])
    r = send("visual_cue", value="c66-spiral")
    check("cue switches to manual", r["accepted"] and r["state"]["visual_mode"] == "manual" and
          r["state"]["visual_current"] == "c66-spiral")
    time.sleep(6)
    check("manual never changes on its own", state()["engine"]["visual_current"] == "c66-spiral")
    check("cue of unknown clip refused", not send("visual_cue", value="youtube-random")["accepted"])
    f0 = state()["programme"]["frames"]
    r = send("kill_source", "visual:player")
    st = r["state"]
    check("kill visuals: picture to slate, sound kept", r["accepted"] and st["video_bus"] == "safe:slate" and
          st["audio_bus"] == "station:loop" and st["visual_current"] is None)
    check("killed: cue refused", not send("visual_cue", value="c66-tide")["accepted"])
    check("killed: cannot take visuals", not send("select_video", "visual:player")["accepted"])
    check("player stopped (buffer purged)", not state()["sources"]["visual:player"]["running"])
    send("reauthorize_source", "visual:player")
    send("visual_mode", value="auto")
    s = wait(lambda s: s["engine"]["visual_current"], 3)
    check("allowed again and back in auto", s["engine"]["visual_current"] is not None)
    send("select_video", "visual:player")
    # Revoke the clip on air: it must come off within a second or two.
    cur = state()["engine"]["visual_current"]
    d = json.loads((lib / "library.json").read_text())
    d["assets"][cur]["approved"] = False
    (lib / "library.json").write_text(json.dumps(d))
    s = wait(lambda s: s["engine"]["visual_current"] != cur, 4)
    check("revoked clip removed from air", s["engine"]["visual_current"] != cur,
          f'{cur} -> {s["engine"]["visual_current"]}')
    blocked = [a for a in s["visuals"]["assets"] if a["id"] == cur][0]["blocked"]
    check("revoked clip shown as blocked with reason", blocked == "not approved", blocked)
    # Revoke everything: picture falls back to the station loop, music unaffected.
    for a in d["assets"].values():
        a["rights"]["destinations"] = ["mixcloud"]
    (lib / "library.json").write_text(json.dumps(d))
    s = wait(lambda s: s["engine"]["video_bus"] != "visual:player", 6)
    check("no eligible clips: compliant fallback", s["engine"]["video_bus"] == "station:loop" and
          s["engine"]["audio_bus"] == "station:loop", s["engine"]["video_bus"])
    s = state()
    check("programme kept running at ~30 fps", s["programme"]["fps"] and s["programme"]["fps"] > 25 and
          s["programme"]["frames"] > f0, s["programme"]["fps"])
    check("engine never fatal", eng.poll() is None)
    if len(sys.argv) > 3:
        d = json.loads((LIB / "library.json").read_text()); d["programme"]["dwell_s"] = 30
        (lib / "library.json").write_text(json.dumps(d))
        send("take_source", "station:loop"); send("select_video", "visual:player")
        input("engine running for screenshots; press Enter to stop") if sys.stdin.isatty() else time.sleep(float(sys.argv[3]))
finally:
    eng.terminate()
    eng.wait(10)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
