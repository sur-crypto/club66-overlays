"""Remote VJ timing calibration (CLUB66-ADD-VJ-AUDIO-2026-V1 §05, VJA-03): what a guest VJ's returned picture lags the
music by, measured with engine timestamps on one clock, from a non-flashing click/marker fixture.

    python3.12 platform/engine/tools/vj_align_check.py <work dir> <mediamtx binary> [seconds per condition] [soak seconds]

The chain, all on this machine:
  - the programme plays a click track (a 10 ms 1 kHz click every 4 s, nothing else); the engine's ClickProbe stamps
    each click at the music monitor's tap (engine/calibration.py, on only with CLUB66_VJ_PROBE=1);
  - leg A, the monitor to a browser: Chromium joins over receive-only WebRTC (WHEP), as the green room does, and stamps
    each click as its audio graph outputs it (AudioContext.getOutputTimestamp; the sound card's own latency is not
    included);
  - the loop, music to return picture: a simulated VJ reads the monitor (RTSP), and on each click shows a small
    mid-grey square in its picture's top-left corner for 0.3 s (no flash), sends its picture back over SRT like OBS,
    and the engine's MarkerProbe stamps the square's arrival in that VJ input. The VJ's own reaction here is a few
    tens of milliseconds; real VJ software adds its own analysis, rendering and OBS capture.

Network conditions are emulated in user space (the kernel here has no netem): relays add one-way delay, jitter
(without reordering) and, for UDP, loss, in both directions, on the monitor leg and on the return leg. They are models,
not measured networks: labelled "emulated" in the report. The report (calibration.json and calibration.md in the work
dir) gives per condition and leg: count, p50, p95, max, standard deviation, drift over the run, clicks missed, and the
browser's packet loss and jitter-buffer delay. Targets proposed by the addendum, pending approval: monitor p95 <= 500 ms
(leg A); residual offset after calibration p95 <= 100 ms, which here is the loop's spread (p95 - p50), since a fixed
offset is what an alignment buffer would remove; no drift over an hour.
"""
import heapq, http.server, json, os, random, signal, socket, statistics, subprocess, sys, threading, time, urllib.request, uuid
from pathlib import Path

import numpy as np

WORK = Path(sys.argv[1]).resolve(); WORK.mkdir(parents=True, exist_ok=True)
MTX = Path(sys.argv[2]).resolve()
SECONDS = int(sys.argv[3]) if len(sys.argv) > 3 else 60
SOAK = int(sys.argv[4]) if len(sys.argv) > 4 else 0
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN, SECRET, GRANT = 8727, "align-token", "align-check-publish-secret-0123456789", "align-grant"
AUTH_PORT, SRT_PORT, RTSP_PORT, WEB_PORT, ICE_PORT = 8798, 8893, 8556, 8890, 8192
VJ_PORT, VJ_RELAY, RTSP_RELAY = 9333, 9334, 8557
E = f"http://127.0.0.1:{PORT}"
RATE, PERIOD = 48000, 4.0          # a click every 4 s: an answer up to ~3.9 s late still matches its click
W, H, FPS = 640, 360, 30
CONDITIONS = {                        # one-way delay, jitter (+/-), UDP loss: emulated models, applied both ways
    "local": (0.0, 0.0, 0.0),
    "typical remote (emulated)": (0.040, 0.010, 0.005),
    "international (emulated)": (0.120, 0.030, 0.010),
}


class Condition:
    """The current emulated network, shared by every relay; changed between runs."""
    delay, jitter, loss = 0.0, 0.0, 0.0

    @classmethod
    def set(cls, d, j, l):
        cls.delay, cls.jitter, cls.loss = d, j, l

    @classmethod
    def after(cls, prev):
        return max(prev, time.time() + max(0.0, cls.delay + random.uniform(-cls.jitter, cls.jitter)))


class Sender(threading.Thread):
    """Sends queued packets at their times; one per relay direction, so delay never reorders a direction."""

    def __init__(self):
        super().__init__(daemon=True)
        self.q, self.cv, self.last = [], threading.Condition(), 0.0

    def put(self, data, fn):
        with self.cv:
            self.last = Condition.after(self.last)
            heapq.heappush(self.q, (self.last, id(data), data, fn)); self.cv.notify()

    def run(self):
        while True:
            with self.cv:
                while not self.q:
                    self.cv.wait()
                at, _, data, fn = self.q[0]
                if at > time.time():
                    self.cv.wait(at - time.time()); continue
                heapq.heappop(self.q)
            try:
                fn(data)
            except OSError:
                pass


def udp_relay(listen, target):
    """One client <-> target, with the emulated delay, jitter and loss both ways."""
    a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); a.bind(listen)
    b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); b.bind(("127.0.0.1", 0))
    peer = {"addr": None}
    up, down = Sender(), Sender(); up.start(); down.start()

    def pump(src, to_up):
        while True:
            data, addr = src.recvfrom(65536)
            if to_up:
                peer["addr"] = addr
            if random.random() < Condition.loss:
                continue
            if to_up:
                up.put(data, lambda d: b.sendto(d, target))
            elif peer["addr"]:
                down.put(data, lambda d, p=peer["addr"]: a.sendto(d, p))
    threading.Thread(target=pump, args=(a, True), daemon=True).start()
    threading.Thread(target=pump, args=(b, False), daemon=True).start()


def tcp_relay(listen, target):
    """TCP <-> target with the emulated delay and jitter (TCP has no loss of its own to model here)."""
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(listen); srv.listen(4)

    def serve(c):
        u = socket.create_connection(target)
        for x, y in ((c, u), (u, c)):
            s = Sender(); s.start()
            def pump(x=x, y=y, s=s):
                while True:
                    try:
                        d = x.recv(65536)
                    except OSError:
                        return
                    if not d:
                        return
                    s.put(d, lambda d, y=y: y.sendall(d))
            threading.Thread(target=pump, daemon=True).start()
    def accept():
        while True:
            c, _ = srv.accept(); threading.Thread(target=serve, args=(c,), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()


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
        {"op": op, "source": source, "value": value, "actor": "align check", "idempotency_key": str(uuid.uuid4())}).encode(),
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=5).read())


def state():
    return json.loads(urllib.request.urlopen(E + "/state", timeout=3).read())


class SimVJ:
    """Hears the monitor over RTSP; shows the marker square on each click; sends its picture over SRT."""

    def __init__(self, srt_url):
        self.reader = subprocess.Popen(["ffmpeg", "-v", "error", "-fflags", "nobuffer", "-flags", "low_delay", "-rtsp_transport", "tcp",
                                        "-i", f"rtsp://reader:{GRANT}@127.0.0.1:{RTSP_RELAY}/vjmon/live", "-ac", "1", "-ar", str(RATE),
                                        "-f", "s16le", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.writer = subprocess.Popen(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", str(FPS),
                                        "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-g", str(FPS),
                                        "-pix_fmt", "yuv420p", "-f", "mpegts", srt_url], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.until, self.heard, self.stop_ = 0.0, [], False
        threading.Thread(target=self._listen, daemon=True).start()
        threading.Thread(target=self._draw, daemon=True).start()

    def _listen(self):
        last = 0.0
        while not self.stop_:
            b = self.reader.stdout.read(RATE // 100 * 2)            # 10 ms
            if not b:
                return
            now = time.time()
            x = np.abs(np.frombuffer(b, dtype=np.int16).astype(np.float32) / 32768)
            if x.max() > 0.25:
                if now - last > 0.3:
                    self.heard.append(now); self.until = now + 0.3
                last = now

    def _draw(self):
        side, t0, n = H // 10, time.time(), 0
        black = bytes(W * H)
        lit = bytearray(black)
        for r in range(side):
            lit[r * W: r * W + side] = b"\x80" * side
        lit = bytes(lit)
        while not self.stop_:
            n += 1
            wait = t0 + n / FPS - time.time()
            if wait > 0:
                time.sleep(wait)
            try:
                self.writer.stdin.write(lit if time.time() < self.until else black)
            except (BrokenPipeError, ValueError):
                return

    def close(self):
        self.stop_ = True
        for p in (self.reader, self.writer):
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()


def offsets(all_clicks, events, window):
    """Each event against the click it answers: the latest of all clicks before it, within one period, counted only
    if that click is inside the run's window (an event is never credited to an older click)."""
    out, inside = [], set(window)
    for e in events:
        prior = [c for c in all_clicks if c <= e]
        if prior and e - prior[-1] < PERIOD - 0.05 and prior[-1] in inside:
            out.append((prior[-1], e - prior[-1]))
    return out


def stats(pairs, clicks_in_run):
    if not pairs:
        return {"n": 0, "missed": len(clicks_in_run)}
    d = [x * 1000 for _, x in pairs]
    t = [c for c, _ in pairs]
    drift = float(np.polyfit(np.array(t) - t[0], d, 1)[0] * 60) if len(d) > 2 else 0.0
    answered = {c for c, _ in pairs}
    return {"n": len(d), "p50_ms": round(statistics.median(d), 1), "p95_ms": round(float(np.percentile(d, 95)), 1),
            "max_ms": round(max(d), 1), "std_ms": round(statistics.pstdev(d), 1), "drift_ms_per_min": round(drift, 2),
            "missed": sum(1 for c in clicks_in_run if c not in answered)}


# The click fixture: black picture, a click every 4 s (10 ms, 1 kHz, a raised-sine envelope), nothing else; long enough
# for every run (recorded sets end, they do not loop: a fixture shorter than the soak ends it early).
LENGTH = 3 * (SECONDS + 20) + SOAK + 300
fixture = WORK / f"clicks-{PERIOD:g}s-{LENGTH}s.mp4"           # named by period and length: never a stale fixture
if not fixture.exists():
    click = f"0.7*sin(2*PI*1000*t)*lt(mod(t\\,{PERIOD:g})\\,0.01)*sin(PI*mod(t\\,{PERIOD:g})/0.01)"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=black:s={W}x{H}:r={FPS}:d={LENGTH}",
                    "-f", "lavfi", "-i", f"aevalsrc={click}:s={RATE}:d={LENGTH}", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", str(fixture)], check=True)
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
webrtcAdditionalHosts: [127.0.0.2]
paths:
  vjmon/live:
    source: publisher
""")
srv = http.server.ThreadingHTTPServer(("127.0.0.1", AUTH_PORT), Auth)
threading.Thread(target=srv.serve_forever, daemon=True).start()
udp_relay(("127.0.0.2", ICE_PORT), ("127.0.0.1", ICE_PORT))          # the browser's WebRTC media: via the relay
udp_relay(("127.0.0.1", VJ_RELAY), ("127.0.0.1", VJ_PORT))           # the VJ's return picture (SRT)
tcp_relay(("127.0.0.1", RTSP_RELAY), ("127.0.0.1", RTSP_PORT))       # the simulated VJ's monitor (RTSP)
mtx = subprocess.Popen([str(MTX), str(WORK / "mediamtx.yml")], stdout=open(WORK / "mediamtx.log", "w"), stderr=subprocess.STDOUT)
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.ts"), "--port", str(PORT),
                        "--preset", "ultrafast", "--state-dir", str(WORK / "state"), "--file", f"a={fixture}", "--file", f"b={fixture}",
                        "--srt-vj", f"vj-a={VJ_PORT}", "--delay-seconds", "15", "--vj-monitor-url", f"srt://127.0.0.1:{SRT_PORT}"],
                       cwd=ENGINE, env={**{k: v for k, v in os.environ.items() if k != "CLUB66_SRT_PASSPHRASE"}, "CLUB66_OPERATOR_TOKEN": TOKEN,
                                        "CLUB66_VJ_MONITOR_SECRET": SECRET, "CLUB66_VJ_PROBE": "1", "CLUB66_SIGNAL": "0"},
                       stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
report, vj = {"conditions": {}, "fixture": "click every 4 s; marker square, top-left, a tenth of the picture's height, mid-grey"}, None
code = 1
try:
    for _ in range(80):
        try:
            if state()["programme"]["fps"]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    cmd("set_mode", value="manual"); cmd("take_source", "file:a")
    time.sleep(3)
    s = state(); srt_lat = (s.get("config") or {}).get("srt_latency_ms")
    vj = SimVJ(f"srt://127.0.0.1:{VJ_RELAY}?mode=caller&latency={(srt_lat or 200) * 1000}&streamid=vj")
    time.sleep(6)
    runs = list(CONDITIONS.items()) + ([("soak, local", (0.0, 0.0, 0.0))] if SOAK else [])
    for name, (d, j, l) in runs:
        secs = SOAK if name.startswith("soak") else SECONDS
        Condition.set(d, j, l); time.sleep(4)                          # let the new condition settle in
        t0 = time.time()
        br = subprocess.run(["node", str(Path(__file__).with_name("vj_align_browser.cjs")), f"http://127.0.0.1:{WEB_PORT}", GRANT, str(secs)],
                            capture_output=True, text=True, timeout=secs + 90)
        t1 = time.time(); time.sleep(2.5)
        cal = state()["calibration"]
        all_clicks = sorted(cal["clicks"])
        clicks = [c for c in all_clicks if t0 + 1 <= c <= t1 - PERIOD]
        markers = [m for m in cal["markers"].get("programme:live/vj-a", []) if t0 <= m <= t1 + 4]
        decoded = [m for m in cal["markers"].get("decoded:live/vj-a", []) if t0 <= m <= t1 + 4]
        try:
            b = json.loads(br.stdout.strip().splitlines()[-1])
        except Exception:
            b = {"error": (br.stderr or br.stdout)[-300:]}
        heard = [x for x in b.get("clicks", []) if t0 <= x <= t1 + 2]
        report["conditions"][name] = {
            "network": {"one_way_ms": d * 1000, "jitter_ms": j * 1000, "udp_loss": l},
            "monitor_to_browser": {**stats(offsets(all_clicks, heard, clicks), clicks), "webrtc": b.get("webrtc"), "error": b.get("error")},
            "music_to_return_picture": stats(offsets(all_clicks, markers, clicks), clicks),
            "music_to_return_decoded": stats(offsets(all_clicks, decoded, clicks), clicks),
            "sim_vj_monitor_heard": stats(offsets(all_clicks, [x for x in vj.heard if t0 <= x <= t1 + 4], clicks), clicks),
            "clicks": len(clicks),
            "raw": {"clicks": clicks, "browser": heard, "markers": markers, "decoded": decoded, "sim_vj": [x for x in vj.heard if t0 <= x <= t1 + 4]}}
        print(name, json.dumps(report["conditions"][name]), flush=True)
    report["srt_latency_ms"] = srt_lat
    report["probe_errors"] = {k: v for k, v in (state()["calibration"] or {}).items() if "error" in k and v}
    report["tap"] = state()["calibration"].get("tap")
    report["programme_fps_end"] = state()["programme"]["fps"]
    (WORK / "calibration.json").write_text(json.dumps(report, indent=1))
    rows = ["| Condition | Leg | n | p50 ms | p95 ms | max ms | sd ms | drift ms/min | missed |", "|---|---|---|---|---|---|---|---|---|"]
    for name, c in report["conditions"].items():
        for leg, key in (("Monitor to browser (WebRTC)", "monitor_to_browser"), ("Music to return picture, entering the programme", "music_to_return_picture"),
                         ("Music to return picture, decoded (before the SRT receive latency)", "music_to_return_decoded"),
                         ("Monitor to the simulated VJ (RTSP)", "sim_vj_monitor_heard")):
            x = c[key]
            rows.append(f"| {name} | {leg} | {x.get('n')} | {x.get('p50_ms', '–')} | {x.get('p95_ms', '–')} | {x.get('max_ms', '–')} | "
                        f"{x.get('std_ms', '–')} | {x.get('drift_ms_per_min', '–')} | {x.get('missed')} |")
    (WORK / "calibration.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))
    code = 0
finally:
    if vj:
        vj.close()
    for p in (eng, mtx):
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill()
    srv.shutdown()
sys.exit(code)
