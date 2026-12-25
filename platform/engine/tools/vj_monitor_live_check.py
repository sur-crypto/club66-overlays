"""VJ music monitor with a live DJ, and its capacity (CLUB66-ADD-VJ-AUDIO-2026-V1, VJA-01, VJA-04, VJA-07 budgets).

    python3.12 platform/engine/tools/vj_monitor_live_check.py <work dir> <mediamtx binary>

  - A live DJ sends sound and picture over SRT, as OBS does (a 660 Hz tone); the programme takes them. The VJ's
    monitor (an RTSP reader that stays connected throughout) hears the DJ, then follows a take to a recorded set
    (440 Hz) and back to the DJ without reconnecting (VJA-01: live and recorded music; music changes without a VJ
    reconnect).
  - Capacity: 0, 1, 4 and 8 listeners at once over receive-only WebRTC (vj_monitor_capacity.cjs), 30 s each.
    Measured: MediaMTX's and the engine's CPU (from /proc, as a share of one core), each listener's bitrate, loss and
    jitter buffer, and the programme's frame rate. The engine publishes once whatever the listener count.
Results in <work dir>/capacity.json.
"""
import json, os, signal, subprocess, sys, threading, time, urllib.request, uuid
import http.server
from pathlib import Path

import numpy as np

WORK = Path(sys.argv[1]).resolve(); WORK.mkdir(parents=True, exist_ok=True)
MTX = Path(sys.argv[2]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN, SECRET, GRANT = 8730, "live-token", "live-check-publish-secret-0123456789", "live-grant"
AUTH_PORT, SRT_PORT, RTSP_PORT, WEB_PORT, ICE_PORT, DJ_PORT = 8800, 8896, 8559, 8892, 8194, 9337
E = f"http://127.0.0.1:{PORT}"
RATE = 48000
TICK = os.sysconf("SC_CLK_TCK")
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)


class Auth(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        good = body.get("path") == "vjmon/live" and (
            (body.get("action") == "publish" and body.get("user") == "engine" and body.get("password") == SECRET) or
            (body.get("action") == "read" and GRANT in (body.get("token"), body.get("password"))))
        self.send_response(200 if good else 401); self.end_headers()

    def log_message(self, *a):
        pass


def cmd(op, source=None, value=None):
    req = urllib.request.Request(E + "/command", method="POST", data=json.dumps(
        {"op": op, "source": source, "value": value, "actor": "live check", "idempotency_key": str(uuid.uuid4())}).encode(),
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=5).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def state():
    return json.loads(urllib.request.urlopen(E + "/state", timeout=3).read())


def cpu_s(pid):
    f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
    return (int(f[11]) + int(f[12])) / TICK


class Reader:
    """The VJ's monitor over RTSP, one connection for the whole run; keeps (arrival time, samples) blocks."""

    def __init__(self):
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-fflags", "nobuffer", "-rtsp_transport", "tcp", "-i",
                                   f"rtsp://reader:{GRANT}@127.0.0.1:{RTSP_PORT}/vjmon/live", "-ac", "1", "-ar", str(RATE),
                                   "-f", "s16le", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.blocks = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while True:
            b = self.p.stdout.read(RATE // 10 * 2)
            if not b:
                return
            self.blocks.append((time.time(), np.frombuffer(b, dtype=np.int16).astype(np.float32) / 32768))

    def tone(self, t0, t1):
        x = np.concatenate([v for t, v in self.blocks if t0 <= t < t1] or [np.zeros(1)])
        if len(x) < RATE // 4:
            return None
        spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
        return round(float(np.fft.rfftfreq(len(x), 1 / RATE)[int(np.argmax(spec[1:])) + 1]))

    def follows(self, since, hz, within=8.0):
        t = since
        while t < since + within:
            f = self.tone(t, t + 0.5)
            if f and abs(f - hz) < 15:
                return round(t - since, 2)
            t += 0.25
        return None

    def stop(self):
        self.p.send_signal(signal.SIGTERM)
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()


rec = WORK / "set-440.mp4"
if not rec.exists():
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=600", "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=600", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(rec)], check=True)
(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()
(WORK / "mediamtx.yml").write_text(f"""
logLevel: warn
authMethod: http
authHTTPAddress: http://127.0.0.1:{AUTH_PORT}/auth
authHTTPExclude: []
api: no
metrics: no
playback: no
rtmp: no
hls: no
srt: yes
srtAddress: 127.0.0.1:{SRT_PORT}
rtsp: yes
rtspAddress: 127.0.0.1:{RTSP_PORT}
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
mtx = subprocess.Popen([str(MTX), str(WORK / "mediamtx.yml")], stdout=open(WORK / "mediamtx.log", "w"), stderr=subprocess.STDOUT)
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"), "--port", str(PORT),
                        "--preset", "ultrafast", "--state-dir", str(WORK / "state"), "--file", f"a={rec}", "--file", f"b={rec}",
                        "--srt", f"artist-a={DJ_PORT}", "--delay-seconds", "15", "--vj-monitor-url", f"srt://127.0.0.1:{SRT_PORT}"],
                       cwd=ENGINE, env={**{k: v for k, v in os.environ.items() if k != "CLUB66_SRT_PASSPHRASE"}, "CLUB66_OPERATOR_TOKEN": TOKEN,
                                        "CLUB66_VJ_MONITOR_SECRET": SECRET, "CLUB66_SIGNAL": "0"},
                       stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
dj = rx = None
report = {"levels": {}}
code = 1
try:
    for _ in range(80):
        try:
            if state()["programme"]["fps"]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    cmd("set_mode", value="manual")
    dj = subprocess.Popen(["ffmpeg", "-v", "error", "-re", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30", "-f", "lavfi", "-i",
                           "sine=frequency=660:sample_rate=48000", "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
                           "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-f", "mpegts",
                           f"srt://127.0.0.1:{DJ_PORT}?mode=caller&latency=200000&streamid=dj"], stderr=subprocess.DEVNULL)
    for _ in range(60):
        inp = state()["sources"].get("live/artist-a", {})
        if inp.get("video_live") or (inp.get("video_age_s") is not None and inp["video_age_s"] < 1):
            break
        time.sleep(0.5)
    time.sleep(3)
    print("take DJ", cmd("take_source", "live/artist-a").get("accepted"), flush=True)
    rx = Reader()
    time.sleep(10)
    f = rx.tone(time.time() - 2, time.time())
    check("the VJ's monitor hears the live DJ sent over SRT (660 Hz) [VJA-01]", f and abs(f - 660) < 15, f"{f} Hz")
    t = time.time(); cmd("take_source", "file:a"); time.sleep(8)
    dt = rx.follows(t, 440)
    check("a take to a recorded set reaches the monitor, the VJ still connected [VJA-01]", dt is not None and dt <= 2.0, dt)
    t = time.time(); cmd("take_source", "live/artist-a"); time.sleep(8)
    dt = rx.follows(t, 660)
    check("and back to the live DJ, still without reconnecting [VJA-01]", dt is not None and dt <= 2.0 and rx.p.poll() is None, dt)
    rx.stop(); rx = None
    # Capacity: 0, 1, 4, 8 listeners, 30 s each.
    for n in (0, 1, 4, 8):
        m0, e0, w0 = cpu_s(mtx.pid), cpu_s(eng.pid), time.time()
        fps = []
        if n:
            proc = subprocess.Popen(["node", str(Path(__file__).with_name("vj_monitor_capacity.cjs")), f"http://127.0.0.1:{WEB_PORT}",
                                     GRANT, str(n), "30"], stdout=subprocess.PIPE, text=True)
        for _ in range(30 if not n else 0):
            fps.append(state()["programme"]["fps"]); time.sleep(1)
        if n:
            while proc.poll() is None:
                fps.append(state()["programme"]["fps"]); time.sleep(1)
            listeners = json.loads(proc.stdout.read().strip().splitlines()[-1])
        else:
            listeners = []
        secs = time.time() - w0
        good = [x for x in listeners if isinstance(x, dict) and x.get("status") == 201 and x.get("packets")]
        report["levels"][n] = {
            "mediamtx_cpu_pct": round(100 * (cpu_s(mtx.pid) - m0) / secs, 1), "engine_cpu_pct": round(100 * (cpu_s(eng.pid) - e0) / secs, 1),
            "listeners_ok": len(good), "kbps_each": [round(x["bytes"] * 8 / 1000 / 30) for x in good],
            "lost": [x["lost"] for x in good], "jitter_buffer_ms": [x["jitter_buffer_ms"] for x in good],
            "concealed": [x["concealed"] for x in good], "programme_fps_min": min(fps) if fps else None}
        print(n, json.dumps(report["levels"][n]), flush=True)
    for n in (1, 4, 8):
        lv = report["levels"][n]
        check(f"{n} listener(s) at once: all receive, no loss, programme 29+ fps [VJA-04]",
              lv["listeners_ok"] == n and all(l == 0 for l in lv["lost"]) and (lv["programme_fps_min"] or 0) >= 29, lv)
    report["mediamtx_cpu_per_listener_pct"] = round((report["levels"][8]["mediamtx_cpu_pct"] - report["levels"][0]["mediamtx_cpu_pct"]) / 8, 2)
    report["engine_cpu_change_0_to_8_pct"] = round(report["levels"][8]["engine_cpu_pct"] - report["levels"][0]["engine_cpu_pct"], 1)
    (WORK / "capacity.json").write_text(json.dumps(report, indent=1))
    print("capacity", json.dumps({k: v for k, v in report.items() if k != "levels"}), flush=True)
    code = 0 if ok else 1
finally:
    for p in (rx.p if rx else None, dj, eng, mtx):
        if p is not None and p.poll() is None:
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(15)
            except subprocess.TimeoutExpired:
                p.kill()
    srv.shutdown()
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(code)
