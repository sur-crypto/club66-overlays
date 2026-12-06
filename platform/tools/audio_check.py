"""Programme sound, end to end with a real engine: even loudness from set to set, no peak over the ceiling,
operator trim, short fades on switches (no errors), configurable SRT latency.

    python3 platform/tools/audio_check.py <work dir>
"""
import json, os, statistics, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve(); WORK.mkdir(parents=True, exist_ok=True)
PORT = 8790; E = f"http://127.0.0.1:{PORT}"; TOKEN = "audio"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


# Two "sets": pink noise, one mastered loud (~ -8 LUFS) and one quiet (~ -22 LUFS), with a picture.
for name, gain in (("loud", 18), ("quiet", 4)):
    f = WORK / f"{name}.mp4"
    if not f.exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=120", "-f", "lavfi",
                        "-i", "anoisesrc=color=pink:amplitude=0.25:sample_rate=48000:duration=120", "-af", f"volume={gain}dB,alimiter=limit=0.95",
                        "-ac", "2", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                        "-shortest", str(f)], check=True)
(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()


def state():
    return json.loads(urllib.request.urlopen(E + "/state", timeout=3).read())


def cmd(op, source=None):
    body = json.dumps({"op": op, "source": source, "actor": "audio-check", "idempotency_key": str(uuid.uuid4())}).encode()
    return json.loads(urllib.request.urlopen(urllib.request.Request(E + "/command", data=body, method="POST",
                      headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"}), timeout=5).read())


def level(seconds=4.0):
    """Programme level after the gain: mean RMS and max peak over a few seconds (dBFS)."""
    rms, peak = [], []
    t = time.time()
    while time.time() - t < seconds:
        p = state()["programme"]
        if p["audio_rms_db"]:
            rms.append(max(p["audio_rms_db"])); peak.append(max(p["audio_peak_db"]))
        time.sleep(0.2)
    return statistics.mean(rms), max(peak)


eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", "/dev/null", "--port", str(PORT), "--preset", "ultrafast",
                        "--state-dir", str(WORK / "state"), "--file", f"loud={WORK / 'loud.mp4'}", "--file", f"quiet={WORK / 'quiet.mp4'}",
                        "--srt", "artist-a=9391", "--srt-latency-ms", "1500"],
                       cwd=ROOT / "engine", env={**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN}, stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
try:
    for _ in range(240):
        try:
            if len(state()["programme"]["loudness"]["measured_files"]) >= 2:
                break
        except Exception:
            pass
        time.sleep(0.5)
    m = state()["programme"]["loudness"]["measured_files"]
    check("both sets measured at load (EBU R128)", len(m) >= 2, m)
    cmd("take_source", "file:loud"); time.sleep(2.5)
    l_rms, l_peak = level()
    g_loud = state()["programme"]["loudness"]["gain_db"]
    cmd("take_source", "file:quiet"); time.sleep(2.5)
    q_rms, q_peak = level()
    g_quiet = state()["programme"]["loudness"]["gain_db"]
    raw_gap = m["file:quiet"]["lufs"] - m["file:loud"]["lufs"] if "file:quiet" in m else None
    check("sets differ by a lot before levelling", raw_gap is not None and raw_gap < -10, f"{raw_gap:.1f} LU" if raw_gap else "")
    check("on air they land within 2.5 dB of each other", abs(l_rms - q_rms) <= 2.5,
          f"loud {l_rms:.1f} dB (gain {g_loud:+.1f}), quiet {q_rms:.1f} dB (gain {g_quiet:+.1f})")
    check("no peak over the ceiling", max(l_peak, q_peak) <= -0.5, f"{max(l_peak, q_peak):.1f} dBFS")
    r = urllib.request.urlopen(urllib.request.Request(E + "/source/file:quiet/trim", data=json.dumps({"db": -3}).encode(), method="POST",
                               headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"}), timeout=5)
    time.sleep(1.5)
    t_rms, _ = level()
    check("operator trim moves the level", -4.5 <= t_rms - q_rms <= -1.5, f"{t_rms - q_rms:+.1f} dB for a -3 dB trim")
    check("trim is in the audit log", any(a.get("op") == "trim" for a in json.loads(urllib.request.urlopen(E + "/audit", timeout=3).read())))
    for _ in range(6):                                    # quick back-and-forth switching with fades
        cmd("take_source", "file:loud"); time.sleep(0.3); cmd("take_source", "file:quiet"); time.sleep(0.3)
    time.sleep(1)
    e = state()["engine"]
    check("rapid switching ends on the last source taken", e["audio_bus"] == "file:quiet", e["audio_bus"])
    check("frames steady", (state()["programme"]["fps"] or 0) > 28, state()["programme"]["fps"])
    check("engine never fatal", eng.poll() is None)
finally:
    if eng.poll() is None:
        eng.terminate(); eng.wait(10)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
