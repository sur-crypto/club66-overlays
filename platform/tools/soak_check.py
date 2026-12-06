"""Soak test (Artist Sync spec 07: "eight-hour soak"): the engine under show-like work for a long stretch.

    python3 platform/tools/soak_check.py <work dir> [minutes=480] [preset=veryfast]

Runs the real engine with the safety delay and the visual library, writing the programme to /dev/null, and works it
like a show: takes between inputs, preview changes, artist names and cards, graphics on and off, visual cues and
skips, all through the authenticated command API. Every 10 s it samples the engine's own frame rate, its memory (RSS),
open file descriptors and threads. Pass: frames at 29+ fps in at least 99 % of samples, memory growth under 60 MB an
hour after warm-up, no growth in file descriptors or threads, no command refused for an unexpected reason, engine alive.
Writes soak.json (every sample) and prints a summary. On the show server run it for 480 minutes with the show preset.
"""
import json, os, statistics, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve(); WORK.mkdir(parents=True, exist_ok=True)
MINUTES = float(sys.argv[2]) if len(sys.argv) > 2 else 480
PRESET = sys.argv[3] if len(sys.argv) > 3 else "veryfast"
PORT = int(os.environ.get("SOAK_PORT", "8751")); E = f"http://127.0.0.1:{PORT}"; TOKEN = "soak"
SRT = PORT + 600       # two soaks can run side by side

for name, hz in (("a", 440), ("b", 550)):
    if not (WORK / f"{name}.mp4").exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=600", "-f", "lavfi",
                        "-i", f"sine=frequency={hz}:sample_rate=48000:duration=600", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(WORK / f"{name}.mp4")], check=True)
(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()


def cmd(op, source=None, value=None):
    body = json.dumps({"op": op, "source": source, "value": value, "actor": "soak", "idempotency_key": str(uuid.uuid4())}).encode()
    req = urllib.request.Request(E + "/command", data=body, method="POST",
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=10).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def proc(pid):
    st = Path(f"/proc/{pid}/status").read_text()
    rss = int(next(l for l in st.splitlines() if l.startswith("VmRSS")).split()[1]) / 1024
    threads = int(next(l for l in st.splitlines() if l.startswith("Threads")).split()[1])
    fds = len(os.listdir(f"/proc/{pid}/fd"))
    return rss, threads, fds


eng = subprocess.Popen(
    ["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", "/dev/null", "--port", str(PORT), "--preset", PRESET,
     "--state-dir", str(WORK / "state"), "--file", f"a={WORK / 'a.mp4'}", "--file", f"b={WORK / 'b.mp4'}",
     "--srt", f"artist-a={SRT}", "--srt-vj", f"vj-a={SRT + 2}", "--delay-seconds", "15",
     "--visuals", str(ROOT / "engine" / "assets" / "visuals" / "library.json")],
    cwd=ROOT / "engine", env={"MALLOC_ARENA_MAX": "2", **os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN},   # arenas as the service sets them
    stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
samples, refusals, ok = [], [], True
try:
    for _ in range(120):
        try:
            if json.loads(urllib.request.urlopen(E + "/state", timeout=2).read())["programme"]["fps"]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    start = time.time(); end = start + MINUTES * 60; step = 0
    script = [("set_mode", None, "manual"), ("take_source", "station:loop", None), ("preview_source", "file:a", None),
              ("take_preview", None, None), ("set_artist", "file:a", "Soak Artist A"), ("graphic_on", None, "card:file:a"),
              ("graphic_off", None, "card:file:a"), ("visual_collection", None, "calm"), ("visual_mode", None, "curated"), ("select_video", "visual:player", None),
              ("visual_skip", None, None), ("preview_source", "file:b", None), ("take_preview", None, None),
              ("select_audio", "file:a", None), ("select_video", "visual:player", None), ("take_source", "station:loop", None)]
    groups = {"visuals": {"visual_collection", "visual_mode", "select_video", "visual_skip", "set_mode", "take_source"},
              "recorded": {"preview_source", "take_preview", "select_audio", "take_source", "set_mode"},
              "graphics": {"set_artist", "graphic_on", "graphic_off", "set_mode"}}
    if os.environ.get("SOAK_ONLY") in groups:          # bisecting: repeat one area of the show only
        script = [x for x in script if x[0] in groups[os.environ["SOAK_ONLY"]]]
    while time.time() < end and eng.poll() is None:
        st = json.loads(urllib.request.urlopen(E + "/state", timeout=5).read())
        rss, threads, fds = proc(eng.pid)
        samples.append({"t": round(time.time() - start), "fps": st["programme"]["fps"], "cpu": st["programme"]["cpu_cores"],
                        "rss_mb": round(rss, 1), "threads": threads, "fds": fds, "alerts": [a["key"] for a in st.get("alerts") or []]})
        if os.environ.get("SOAK_IDLE"):        # baseline: the engine running with no commands at all
            time.sleep(10); (WORK / "soak.json").write_text(json.dumps({"samples": samples, "refusals": refusals})); continue
        op, source, value = script[step % len(script)]; step += 1
        r = cmd(op, source, value)
        if not r.get("accepted") and r.get("reason") not in ("output stopped: explicit authorized RESUME required",):
            refusals.append({"t": samples[-1]["t"], "op": op, "reason": r.get("reason") or r.get("error")})
        (WORK / "soak.json").write_text(json.dumps({"samples": samples, "refusals": refusals}))
        time.sleep(10)
    alive = eng.poll() is None
finally:
    if eng.poll() is None:
        eng.terminate(); eng.wait(15)

fps = [s["fps"] for s in samples if s["fps"] is not None]
warm = [s for s in samples if s["t"] >= 300] or samples                    # after five minutes
hours = max((warm[-1]["t"] - warm[0]["t"]) / 3600, 1e-6)
xs = [s_["t"] / 3600 for s_ in warm]; ys = [s_["rss_mb"] for s_ in warm]
mx, my = statistics.mean(xs), statistics.mean(ys)
growth = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / max(sum((x - mx) ** 2 for x in xs), 1e-9)   # trend, MB/hour
good = sum(1 for f in fps if f >= 29) / max(len(fps), 1)
fd_growth = warm[-1]["fds"] - warm[0]["fds"]; th_growth = warm[-1]["threads"] - warm[0]["threads"]
checks = [
    ("engine alive for the whole run", alive),
    (f"29+ fps in {good:.1%} of {len(fps)} samples (need 99 %); min {min(fps):.1f}, mean {statistics.mean(fps):.1f}", good >= 0.99),
    (f"memory {warm[0]['rss_mb']:.0f} -> {warm[-1]['rss_mb']:.0f} MB after warm-up; trend {growth:+.0f} MB/hour (limit 60)", growth < 60),
    (f"file descriptors {warm[0]['fds']} -> {warm[-1]['fds']} (no steady growth)", fd_growth <= 8),
    (f"threads {warm[0]['threads']} -> {warm[-1]['threads']} (no steady growth)", th_growth <= 8),
    (f"{len(refusals)} unexpected command refusals" + (f": {refusals[:3]}" if refusals else ""), not refusals),
]
print(f"SOAK {MINUTES:g} min, preset {PRESET}, {step} commands")
for name, cond in checks:
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
