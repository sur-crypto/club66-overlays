"""The alignment delay (engine/align.py; CLUB66-ADD-VJ-AUDIO-2026-V1 §05, VJA-03 and VJA-05), checked in the broadcast
output itself: the file the engine writes after its safety delay.

    python3.12 platform/engine/tools/vj_align_apply_check.py <work dir> <mediamtx binary>

The chain is vj_align_check.py's, locally: a click every 4 s as the programme music; a simulated VJ that hears the
monitor and shows a small mid-grey corner square per click, sent back over SRT; that VJ input as the programme picture.
  1. Without alignment: in the output file each marker follows its click by the loop's offset (about 0.8 s here).
  2. The operator sets the alignment to the measured offset: in the file, marker and click now coincide (within a
     frame). The music monitor is untouched: the VJ keeps hearing every click.
  3. A sound change (Silence) just after a click, while aligned: the alignment releases itself and discards the audio
     it held, so that click never reaches the output (no stale re-entry); its marker still airs, alone.
  4. Aligned again, then Kill the music source just after a click: released at once, the held audio discarded (the
     engine's safety delay also dumps its held programme on kill, as before).
  5. Throughout: the safety delay stays at its configured 15 s; the programme keeps 29+ fps.
"""
import http.server, json, os, signal, statistics, subprocess, sys, threading, time, urllib.request, uuid
from pathlib import Path

import numpy as np

WORK = Path(sys.argv[1]).resolve(); WORK.mkdir(parents=True, exist_ok=True)
MTX = Path(sys.argv[2]).resolve()
ENGINE = Path(__file__).resolve().parent.parent
PORT, TOKEN, SECRET, GRANT = 8728, "apply-token", "apply-check-publish-secret-0123456789", "apply-grant"
AUTH_PORT, SRT_PORT, RTSP_PORT, WEB_PORT, ICE_PORT, VJ_PORT = 8799, 8894, 8558, 8891, 8193, 9335
E = f"http://127.0.0.1:{PORT}"
RATE, PERIOD, W, H, FPS, DELAY = 48000, 4.0, 640, 360, 30, 15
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


def post(path, body):
    req = urllib.request.Request(E + path, method="POST", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=8).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def cmd(op, source=None, value=None):
    return post("/command", {"op": op, "source": source, "value": value, "actor": "apply check", "idempotency_key": str(uuid.uuid4())})


def state():
    return json.loads(urllib.request.urlopen(E + "/state", timeout=3).read())


class SimVJ:
    """As in vj_align_check.py: hears the monitor (RTSP), shows the marker on each click, sends its picture over SRT."""

    def __init__(self, srt_url):
        self.reader = subprocess.Popen(["ffmpeg", "-v", "error", "-fflags", "nobuffer", "-flags", "low_delay", "-rtsp_transport", "tcp",
                                        "-i", f"rtsp://reader:{GRANT}@127.0.0.1:{RTSP_PORT}/vjmon/live", "-ac", "1", "-ar", str(RATE),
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
            b = self.reader.stdout.read(RATE // 100 * 2)
            if not b:
                return
            now = time.time()
            if np.abs(np.frombuffer(b, dtype=np.int16).astype(np.float32) / 32768).max() > 0.25:
                if now - last > 0.3:
                    self.heard.append(now); self.until = now + 0.3
                last = now

    def _draw(self):
        """Black, a slow dim bar moving down the right half (a VJ's picture moves: without it the engine rightly calls
        the picture frozen and moves to its fallback), and the marker square in the top-left corner on each click."""
        side, t0, n = H // 10, time.time(), 0
        while not self.stop_:
            n += 1
            wait = t0 + n / FPS - time.time()
            if wait > 0:
                time.sleep(wait)
            f = np.zeros((H, W), np.uint8)
            y = (n * 3) % (H - 24)
            f[y:y + 24, W // 2:] = 60
            if time.time() < self.until:
                f[:side, :side] = 128
            try:
                self.writer.stdin.write(f.tobytes())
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


def onsets(times, values, on, off, quiet):
    """Rising edges: a value over `on` after at least `quiet` seconds under `off`."""
    out, last_hi = [], -1e9
    for t, v in zip(times, values):
        if v > on:
            if t - last_hi > quiet:
                out.append(t)
            last_hi = t
    return out


def file_events(path):
    """Clicks (audio) and markers (picture) in the output file's own timeline."""
    a0 = float(json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=start_time",
                                          "-of", "json", str(path)], capture_output=True, text=True).stdout)["streams"][0]["start_time"])
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
                         capture_output=True).stdout
    x = np.abs(np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768)
    blocks = x[: len(x) // 48 * 48].reshape(-1, 48).max(axis=1)                       # 1 ms blocks
    clicks = onsets(a0 + np.arange(len(blocks)) / 1000, blocks, 0.25, 0.25, 0.3)
    csv = subprocess.run(["ffprobe", "-v", "error", "-f", "lavfi", "-i", f"movie={path},crop=ih/40:ih/40:ih/80:ih/80,signalstats",
                          "-show_entries", "frame=pts_time:frame_tags=lavfi.signalstats.YAVG", "-of", "csv=p=0"],
                         capture_output=True, text=True).stdout
    rows = [r.split(",") for r in csv.splitlines() if r.count(",") == 1]
    ft = [float(a) for a, b in rows]; fy = [float(b) for a, b in rows]
    markers = []
    dark = 0
    for t, y in zip(ft, fy):                          # as MarkerProbe: lit after at least 3 dark frames
        if y < 40:
            dark += 1
        elif y > 90 and dark >= 3:
            markers.append(t); dark = 0
        elif y > 90:
            dark = 0
    return clicks, markers


(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()
fixture = WORK / "clicks-4s-600s.mp4"
if not fixture.exists():
    click = "0.7*sin(2*PI*1000*t)*lt(mod(t\\,4)\\,0.01)*sin(PI*mod(t\\,4)/0.01)"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=black:s={W}x{H}:r={FPS}:d=600", "-f", "lavfi",
                    "-i", f"aevalsrc={click}:s={RATE}:d=600", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", str(fixture)], check=True)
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
webrtc: no
paths:
  vjmon/live:
    source: publisher
""")
srv = http.server.ThreadingHTTPServer(("127.0.0.1", AUTH_PORT), Auth)
threading.Thread(target=srv.serve_forever, daemon=True).start()
out = WORK / "out.flv"
if out.exists():
    out.unlink()
mtx = subprocess.Popen([str(MTX), str(WORK / "mediamtx.yml")], stdout=open(WORK / "mediamtx.log", "w"), stderr=subprocess.STDOUT)
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(out), "--port", str(PORT),
                        "--preset", "ultrafast", "--state-dir", str(WORK / "state"), "--file", f"a={fixture}", "--file", f"b={fixture}",
                        "--srt-vj", f"vj-a={VJ_PORT}", "--delay-seconds", str(DELAY), "--vj-monitor-url", f"srt://127.0.0.1:{SRT_PORT}"],
                       cwd=ENGINE, env={**{k: v for k, v in os.environ.items() if k != "CLUB66_SRT_PASSPHRASE"}, "CLUB66_OPERATOR_TOKEN": TOKEN,
                                        "CLUB66_VJ_MONITOR_SECRET": SECRET, "CLUB66_VJ_PROBE": "1", "CLUB66_VJ_ALIGN": "1", "CLUB66_SIGNAL": "0"},
                       stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
vj, fps, code = None, [], 1
try:
    for _ in range(80):
        try:
            if state()["programme"]["fps"]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    s = state()
    check("the alignment stage is present and at 0 ms", s.get("alignment") and s["alignment"]["ms"] == 0, s.get("alignment"))
    refused = post("/programme/align", {"ms": 500})
    check("refused while the programme picture is not a guest VJ", not refused.get("ok"), refused.get("error"))
    cmd("set_mode", value="manual"); cmd("take_source", "file:a")
    vj = SimVJ(f"srt://127.0.0.1:{VJ_PORT}?mode=caller&latency={(s['config'].get('srt_latency_ms') or 1500) * 1000}&streamid=vj")
    time.sleep(8)
    print("select video", cmd("select_video", "live/vj-a").get("accepted"), flush=True)
    time.sleep(24)
    cal = state()["calibration"]
    clicks = sorted(cal["clicks"]); marks = cal["markers"].get("programme:live/vj-a", [])
    offs = [m - max(c for c in clicks if c <= m) for m in marks if any(c <= m for c in clicks) and m - max(c for c in clicks if c <= m) < 3.9]
    loop_ms = int(round(statistics.median(offs[-5:]) * 1000)) if offs else 0
    check("the loop's offset is measured at the engine", 300 < loop_ms < 1500, f"{loop_ms} ms from {len(offs)} markers")
    too_big = post("/programme/align", {"ms": 1501})
    check("a request over the maximum (1500 ms) is refused, not clipped", not too_big.get("ok"), too_big.get("error"))
    t_align = time.time()
    r = post("/programme/align", {"ms": loop_ms})
    check("the operator sets the alignment to the measured offset", r.get("ok") and r["alignment"]["ms"] == loop_ms, r)
    heard_before = len(vj.heard)
    def wait_s(secs):
        for _ in range(secs):
            fps.append((time.time(), state()["programme"]["fps"])); time.sleep(1)
    def after_a_click():
        n0 = len(state()["calibration"]["clicks"])
        for _ in range(60):
            if len(state()["calibration"]["clicks"]) > n0:
                break
            time.sleep(0.1)
        time.sleep(0.2)
    def released(within=3.0):
        end = time.time() + within
        while time.time() < end:
            a = state()["alignment"]
            if a["ms"] == 0:
                return a
            time.sleep(0.1)
        return state()["alignment"]
    wait_s(32)
    check("the monitor is untouched by the alignment: the VJ hears every click", len(vj.heard) - heard_before >= 7,
          len(vj.heard) - heard_before)
    # A sound change just after a click: that click is held in the delay; it must never air.
    after_a_click()
    t_mute = time.time(); cmd("mute_audio")
    a = released()
    check("a sound change releases the alignment, and discards what it held", a["ms"] == 0 and a["log"] and a["log"][0]["purged_ms"] > 300,
          {"ms": a["ms"], "why": a["log"][0]["why"] if a["log"] else None, "purged_ms": a["log"][0].get("purged_ms") if a["log"] else None})
    wait_s(6)
    cmd("select_audio", "file:a"); wait_s(3)
    r = post("/programme/align", {"ms": loop_ms})
    wait_s(12)
    # Kill just after a click, while aligned again.
    after_a_click()
    t_kill = time.time(); k = cmd("kill_source", "file:a")
    a = released()
    check("kill releases the alignment at once, and discards what it held",
          k.get("accepted") and a["ms"] == 0 and a["log"] and a["log"][0]["purged_ms"] > 300,
          {"engaged again": r.get("ok"), "accepted": k.get("accepted"), "ms": a["ms"], "why": a["log"][0]["why"] if a["log"] else None,
           "purged_ms": a["log"][0].get("purged_ms") if a["log"] else None})
    s = state()
    check("the safety delay stays at its configured value", (s.get("config") or {}).get("delay_s", DELAY) == DELAY,
          (s.get("config") or {}).get("delay_s"))
    wait_s(DELAY + 8)                                 # the file gets material after the safety delay: let it arrive
    low = [(round(t - t_kill, 1), f) for t, f in fps if f < 29]
    check("the programme keeps 29+ fps throughout", not low, low[:6])
    eng.send_signal(signal.SIGTERM); eng.wait(20)
    clicks, markers = file_events(out)
    pairs = []
    for m in markers:                                   # each marker against the nearest click (before or after it)
        near = min(clicks, key=lambda c: abs(c - m)) if clicks else None
        pairs.append((m, near, None if near is None else round((m - near) * 1000)))
    print("file pairs (marker, click, marker - click ms):", [p[2] for p in pairs], flush=True)
    before = [p[2] for p in pairs if p[2] is not None and abs(p[2] - loop_ms) <= 80]
    after = [p[2] for p in pairs if p[2] is not None and abs(p[2]) <= 50]
    check("in the output, before alignment: each marker follows its click by the loop's offset",
          len(before) >= 4, f"{len(before)} at about +{loop_ms} ms")
    check("in the output, aligned: marker and click coincide, within 50 ms", len(after) >= 6,
          f"{len(after)} pairs; median {statistics.median(after) if after else None} ms, max {max(map(abs, after)) if after else None} ms")
    # The click held at the sound change: its marker airs; the click must not, anywhere near it.
    run = [n for n, p in enumerate(pairs) if p[2] is not None and abs(p[2]) <= 50]
    first_run_end = next((n for n in run if n + 1 not in run), None)
    held = pairs[first_run_end + 1] if first_run_end is not None and first_run_end + 1 < len(pairs) else None
    check("after a sound change while aligned: the held click never airs (its marker does, alone)",
          held is not None and (held[2] is None or abs(held[2]) > 1000), held)
    code = 0 if ok else 1
finally:
    if vj:
        vj.close()
    for p in (eng, mtx):
        if p.poll() is None:
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(15)
            except subprocess.TimeoutExpired:
                p.kill()
    srv.shutdown()
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(code)
