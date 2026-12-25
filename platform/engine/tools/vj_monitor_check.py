"""VJ music monitor (CLUB66-ADD-VJ-AUDIO-2026-V1), end to end: a real engine, a real MediaMTX, a stand-in for the portal's
grant check, and two listeners: ffmpeg (to measure what the VJ hears against the operator's commands) and Chromium
playing it over receive-only WebRTC (WHEP), as the green room does.

    python3.12 platform/engine/tools/vj_monitor_check.py <work dir> <mediamtx binary>

Checks (the addendum's VJA numbers in brackets):
  - the monitor follows the take within 2 s and is ahead of the 15 s safety delay (VJA-01);
  - Silence and Stop silence it within 2 s (VJA-05: Stop remains authoritative);
  - a browser with a valid grant receives Opus over WebRTC; one without, or with a wrong grant, is refused; a publisher
    with the wrong secret is refused (VJA-06);
  - MediaMTX going away and coming back restarts only the monitor: the programme keeps 29+ fps and the broadcast file
    still decodes (VJA-04);
  - no listener can publish, and the engine's publish credential never appears in its log.
Needs ffmpeg/ffprobe, numpy, Playwright's Chromium and the engine's GStreamer packages.
"""
import http.server, json, os, signal, subprocess, sys, threading, time, urllib.request, uuid
from pathlib import Path

import numpy as np

WORK = Path(sys.argv[1]).resolve(); WORK.mkdir(parents=True, exist_ok=True)
MTX = Path(sys.argv[2]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN = 8726, "vjmon-token"
SECRET = "vjmon-check-publish-secret-0123456789"
GRANT = "good-grant-for-check"
AUTH_PORT, SRT_PORT, RTSP_PORT, WEB_PORT, ICE_PORT = 8797, 8891, 8555, 8889, 8190
E = f"http://127.0.0.1:{PORT}"
RATE = 48000
ok = True
auth_log = []
VJ_RID = "11111111-2222-3333-4444-555555555555"
allowed = [VJ_RID]          # what the stand-in portal says may be listening


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)


class Auth(http.server.BaseHTTPRequestHandler):
    """The portal's rule, reduced: the engine publishes with its secret; a reader needs a valid grant (bearer token or
    RTSP password); nothing else."""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/engine/telemetry":                     # the portal link: who may still be listening
            out = json.dumps({"grants": {}, "vjmon": list(allowed)}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(out); return
        auth_log.append(body)
        if body.get("action") == "api":
            self.send_response(200 if body.get("user") == "engine" and body.get("password") == SECRET else 401)
            self.end_headers(); return
        action, path = body.get("action"), body.get("path")
        good = (path == "vjmon/live" and (
            (action == "publish" and body.get("user") == "engine" and body.get("password") == SECRET) or
            (action in ("read", "playback") and GRANT in (body.get("token"), body.get("password")))))
        self.send_response(200 if good else 401)
        self.end_headers()

    def log_message(self, *a):
        pass


def cmd(op, source=None, value=None):
    req = urllib.request.Request(E + "/command", method="POST", data=json.dumps(
        {"op": op, "source": source, "value": value, "actor": "check", "idempotency_key": str(uuid.uuid4())}).encode(),
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=5).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def state():
    return json.loads(urllib.request.urlopen(E + "/state", timeout=3).read())


class Reader:
    """ffmpeg reading the monitor over RTSP with a grant; keeps (arrival wall time, mono samples) blocks."""

    def __init__(self, grant):
        url = f"rtsp://reader:{grant}@127.0.0.1:{RTSP_PORT}/vjmon/live"
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-fflags", "nobuffer", "-rtsp_transport", "tcp", "-i", url,
                                   "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.blocks = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while True:
            b = self.p.stdout.read(RATE // 10 * 2)
            if not b:
                return
            self.blocks.append((time.time(), np.frombuffer(b, dtype=np.int16).astype(np.float32) / 32768))

    def stop(self):
        self.p.send_signal(signal.SIGTERM)
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()

    def window(self, t0, t1):
        parts = [x for t, x in self.blocks if t0 <= t < t1]
        return np.concatenate(parts) if parts else np.zeros(0, np.float32)


def tone(x):
    if len(x) < RATE // 10:
        return None, -120.0
    rms = float(np.sqrt(np.mean(x ** 2))) or 1e-9
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.fft.rfftfreq(len(x), 1 / RATE)[int(np.argmax(spec[1:])) + 1]), 20 * np.log10(rms)


def first_time(rx, since, pred, within=8.0):
    t = since
    while t < since + within:
        f, lv = tone(rx.window(t, t + 0.5))
        if f is not None and pred(f, lv):
            return round(t - since, 2)
        t += 0.25
    return None


for name, hz in (("a", 440), ("b", 880)):
    if not (WORK / f"{name}.mp4").exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=180", "-f", "lavfi",
                        "-i", f"sine=frequency={hz}:sample_rate=48000:duration=180", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(WORK / f"{name}.mp4")], check=True)
(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()
(WORK / "mediamtx.yml").write_text(f"""
logLevel: info
authMethod: http
authHTTPAddress: http://127.0.0.1:{AUTH_PORT}/auth
authHTTPExclude: []
api: yes
apiAddress: 127.0.0.1:9998
metrics: no
playback: no
rtmp: no
hls: no
srt: yes
srtAddress: :{SRT_PORT}
rtsp: yes
rtspAddress: :{RTSP_PORT}
rtspTransports: [tcp]
webrtc: yes
webrtcAddress: 127.0.0.1:{WEB_PORT}
webrtcLocalUDPAddress: 127.0.0.1:{ICE_PORT}
webrtcIPsFromInterfaces: no
webrtcAdditionalHosts: [127.0.0.1]
paths:
  vjmon/live:
    source: publisher
""")

srv = http.server.ThreadingHTTPServer(("127.0.0.1", AUTH_PORT), Auth)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def start_mtx():
    return subprocess.Popen([str(MTX), str(WORK / "mediamtx.yml")], stdout=open(WORK / "mediamtx.log", "a"),
                            stderr=subprocess.STDOUT)


mtx = start_mtx()
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.ts"),
                        "--port", str(PORT), "--preset", "ultrafast", "--state-dir", str(WORK / "state"),
                        "--file", f"a={WORK / 'a.mp4'}", "--file", f"b={WORK / 'b.mp4'}", "--delay-seconds", "15",
                        "--vj-monitor-url", f"srt://127.0.0.1:{SRT_PORT}", "--portal-url", f"http://127.0.0.1:{AUTH_PORT}"], cwd=ENGINE,
                       env={**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN, "CLUB66_VJ_MONITOR_SECRET": SECRET,
                            "CLUB66_LINK_TOKEN": "vjmon-link", "CLUB66_VJ_MONITOR_API": "http://127.0.0.1:9998"},
                       stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
rx = None
try:
    for _ in range(80):
        try:
            if state()["programme"]["fps"]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    s = state()
    check("engine up with the VJ monitor configured", s.get("vj_monitor") and s["vj_monitor"]["path"] == "vjmon/live",
          s.get("vj_monitor"))
    cmd("set_mode", value="manual")
    cmd("take_source", "file:a")
    time.sleep(4)
    rx = Reader(GRANT)
    time.sleep(4)
    f, lv = tone(rx.window(time.time() - 2, time.time()))
    check("a reader with a grant hears set A (440 Hz) [VJA-01]", f and abs(f - 440) < 15 and lv > -40, f"{f} Hz, {lv:.1f} dB")
    t = time.time(); cmd("take_source", "file:b")
    time.sleep(8)                                    # first_time reads what has arrived: let it arrive
    dt = first_time(rx, t, lambda f, lv: abs(f - 880) < 15 and lv > -40)
    check("the monitor follows the take within 2 s, ahead of the 15 s safety delay [VJA-01]", dt is not None and dt <= 2.0, dt)
    t = time.time(); cmd("mute_audio"); time.sleep(8)
    dt = first_time(rx, t, lambda f, lv: lv < -60)
    check("Silence reaches the monitor within 2 s", dt is not None and dt <= 2.0, dt)
    cmd("take_source", "file:a"); time.sleep(3)
    t = time.time(); cmd("stop_all_output"); time.sleep(8)
    dt = first_time(rx, t, lambda f, lv: lv < -60)
    check("Stop silences the monitor within 2 s [VJA-05]", dt is not None and dt <= 2.0, dt)
    cmd("resume"); cmd("take_source", "file:a"); time.sleep(3)

    bad = Reader("wrong-grant"); time.sleep(4); bad.stop()
    check("a reader with a wrong grant gets nothing [VJA-06]", not bad.blocks, len(bad.blocks))
    pub = subprocess.run(["ffmpeg", "-v", "error", "-re", "-f", "lavfi", "-i", "sine=frequency=1000:duration=3", "-c:a", "libopus",
                          "-f", "mpegts", f"srt://127.0.0.1:{SRT_PORT}?streamid=publish:vjmon/live:engine:wrong-secret"],
                         capture_output=True, timeout=20)
    check("a publisher with the wrong secret is refused [VJA-06]", pub.returncode != 0 and any(
        b.get("action") == "publish" and b.get("password") == "wrong-secret" for b in auth_log))

    # The browser, as the green room: WHEP with a bearer grant; Opus arrives; no grant and a wrong grant are refused.
    out = subprocess.run(["node", str(Path(__file__).with_name("vj_monitor_browser.cjs")), GRANT,
                          f"http://127.0.0.1:{WEB_PORT}", "once", VJ_RID], capture_output=True, text=True, timeout=90)
    res = json.loads(out.stdout.strip().splitlines()[-1]) if out.stdout.strip() else {"good": {}, "none": {"status": 0}, "wrong": {"status": 0}}
    if out.returncode:
        print(out.stderr[-800:])
    g = res["good"]
    check("the browser with a grant receives the music over WebRTC [VJA-01]",
          g.get("status") == 201 and g.get("packets", 0) > 100 and "audio/opus" in g.get("codecs", []), g)
    denied = [b for b in auth_log if b.get("action") == "read" and b.get("protocol") == "webrtc" and b.get("token") != GRANT]
    check("the browser without a grant, or with a wrong one, is refused [VJA-06]",
          res["none"].get("status") != 201 and res["wrong"].get("status") != 201 and denied, (res["none"], res["wrong"], len(denied)))
    # Revocation of a session already open (§03): she is listening; the portal stops listing her; the engine closes it.
    holder = subprocess.Popen(["node", str(Path(__file__).with_name("vj_monitor_browser.cjs")), GRANT, f"http://127.0.0.1:{WEB_PORT}",
                               "hold", VJ_RID], stdout=subprocess.PIPE, text=True)
    time.sleep(12)
    check("the engine reports her as listening, from MediaMTX's own sessions [VJA-07]",
          VJ_RID in (state()["vj_monitor"].get("listening") or []), state()["vj_monitor"])
    allowed.clear(); t_rev = time.time()
    hold = json.loads(holder.communicate(timeout=90)[0].strip().splitlines()[-1])
    stopped = hold.get("stopped_at_ms")
    check("still allowed, her session keeps playing", hold.get("packets_before", 0) > 300, hold)
    check("withdrawn by the portal: the engine closes her open session within 10 s [VJA-06]",
          stopped is not None and 0 <= stopped / 1000 - t_rev <= 10,
          {**hold, "closed_after_s": None if stopped is None else round(stopped / 1000 - t_rev, 1)})
    check("the engine reports the closed session", state()["vj_monitor"]["closed_sessions"] >= 1, state()["vj_monitor"])
    check("no session-check error while MediaMTX is up", not state()["vj_monitor"]["session_error"], state()["vj_monitor"])
    allowed.append(VJ_RID)
    tok_seen = any(b.get("token") == GRANT for b in auth_log)
    print(f"note: the grant reached the portal check as {'the bearer token' if tok_seen else 'not a token field'}")

    # Isolation: MediaMTX goes away and comes back; the programme never notices.
    fps = []
    mtx.send_signal(signal.SIGTERM); mtx.wait(10)
    for _ in range(10):
        fps.append(state()["programme"]["fps"]); time.sleep(1)
    mtx = start_mtx(); time.sleep(8)
    for _ in range(5):
        fps.append(state()["programme"]["fps"]); time.sleep(1)
    check("MediaMTX away and back: the programme keeps 29+ fps throughout [VJA-04]", min(fps) >= 29, min(fps))
    rx.stop(); rx = Reader(GRANT); time.sleep(6)
    f, lv = tone(rx.window(time.time() - 2, time.time()))
    check("the monitor publishes again by itself and is heard [VJA-04]", f and abs(f - 440) < 15 and lv > -40, f"{f} Hz, {lv:.1f} dB")
    for _ in range(20):                               # the next session check clears MediaMTX's absence
        if not state()["vj_monitor"]["session_error"]:
            break
        time.sleep(0.5)
    check("after MediaMTX is back, the session-check error clears by itself (no stale warning)",
          not state()["vj_monitor"]["session_error"], state()["vj_monitor"])
    print("note: monitor after MediaMTX came back:", state()["vj_monitor"], "(SRT reconnects inside the pipeline)")
finally:
    if rx:
        rx.stop()
    eng.send_signal(signal.SIGTERM)
    try:
        eng.wait(20)
    except subprocess.TimeoutExpired:
        eng.kill()
    mtx.send_signal(signal.SIGTERM)
    try:
        mtx.wait(10)
    except subprocess.TimeoutExpired:
        mtx.kill()
    srv.shutdown()

log = (WORK / "engine.log").read_text()
check("the publish secret never appears in the engine log", SECRET not in log)
pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(WORK / "out.ts")],
                    capture_output=True, text=True)
check("the broadcast output still decodes, with its own AAC sound", "aac" in pr.stdout and "h264" in pr.stdout, pr.stdout.split())
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
