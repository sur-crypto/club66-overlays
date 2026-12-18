"""Eight-hour soak against the acceptance thresholds S1-S13 (docs/release/soak-acceptance.md).

    python3 platform/tools/soak_check.py <work dir> [minutes=480] [preset=veryfast]

Show-equivalent: the real engine with the 15 s safety delay, 1500 ms SRT latency, video 4500 / audio 256 kbps, fades
off, the visual library and the station visualizer; one synthetic live SRT artist sending for the whole run; two
recorded sets carrying sync markers (a one-frame white flash with a 1 kHz beep every 10 s); the programme streamed over
RTMP to a local receiver that records it in segments (SOAK_SEGMENT_S, default 3600). The show-like command cycle runs
every 10 s. Every 10 s it samples the engine (fps, CPU, RSS, threads, files, relay rate/backlog/overruns/reconnects,
alerts) and the host (CPU, memory, free storage). Afterwards it measures A/V offset from the markers in each segment,
checks the recording is continuous and decodes, and prints S1-S13 as PASS / FAIL / BLOCKED (a missing measurement is
BLOCKED, never PASS). Writes soak.json (every sample) and soak-report.txt.

Run it on the show-size engine server with the engine service stopped, never next to a live engine.
Synthetic artists (SOAK_SENDERS): "prepared" (default) encodes the artist stream once before the run, with the same
encoder and settings as an artist's OBS, and each sender plays it in real time over SRT without re-encoding. On show
day the artists encode on their own machines; encoding four live streams on the engine server would load it with
about 2.5 cores the show does not have. "live" encodes each sender on this server as before.
Options (environment): SOAK_SEGMENT_S, SOAK_AV_WINDOW_S (seconds of each segment analysed for A/V, default 600),
SOAK_PORT (default 8751), SOAK_WARMUP_S (default 1800), SOAK_IDLE=1 (no commands: baseline), SOAK_ONLY=visuals|recorded|graphics (bisecting).
SOAK_ENGINE_ARGS (extra engine arguments, e.g. the challenger's booth settings), SOAK_CARD_STYLE (default look, e.g. red), SOAK_BOOTH=1 (booth on programme once per cycle),
SOAK_BOOTH_RESET=1 (an operator's Reset when the booth is locked black; each one logged as an event),
SOAK_EXTRA_SOURCES (real recorded sets added to the cycle, e.g. "file:principleasure file:pxclb"; pass their --file in SOAK_ENGINE_ARGS).
"""
import json
import shlex, os, re, shutil, signal, statistics, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from soak_timestamps import evaluate, probe_segment  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve(); WORK.mkdir(parents=True, exist_ok=True)
ANALYSE_ONLY = len(sys.argv) > 2 and sys.argv[2] == "analyse"     # re-run the analysis on a finished run's saved data
MINUTES = float(sys.argv[2]) if len(sys.argv) > 2 and not ANALYSE_ONLY else 480
PRESET = sys.argv[3] if len(sys.argv) > 3 else "veryfast"
PORT = int(os.environ.get("SOAK_PORT", "8751")); E = f"http://127.0.0.1:{PORT}"; TOKEN = "soak"
SRT, RTMP_PORT = PORT + 600, PORT + 1100           # two soaks can run side by side
SPK_PORT, SPK_PASS = PORT + 1200, "soak-speaker-passphrase"   # the speaker feed, with a receiver attached
SEGMENT_S = int(os.environ.get("SOAK_SEGMENT_S", "3600"))
LIVE = int(os.environ.get("SOAK_LIVE_INPUTS", "4"))     # synthetic SRT senders: artist-a, vj-a, artist-b, vj-b (the show's worst case)
AV_WINDOW_S = int(os.environ.get("SOAK_AV_WINDOW_S", "600"))
WARMUP_S = int(os.environ.get("SOAK_WARMUP_S", "1800"))      # memory trend is taken after this (30 min; shorter for dry runs)
VIDEO_KBPS, AUDIO_KBPS, DELAY_S = 4500, 256, 15
ARCHIVE_GB_8H = 8 * 3600 * (VIDEO_KBPS + AUDIO_KBPS) * 1000 / 8 / 1e9     # ~17 GB: an 8-hour show archive

if ANALYSE_ONLY:
    saved = json.loads((WORK / "soak.json").read_text())
    samples, refusals, events, configs = saved["samples"], saved["refusals"], saved["events"], saved["configs"]
    final_config = saved.get("final_config")
    alive = saved.get("alive")            # unknown if the run was interrupted before its end: S1 and S12 then BLOCKED
    step = sum(1 for _ in samples)

# -- media with sync markers: a one-frame white flash and a 1 kHz beep of the same length, every 10 s
if not ANALYSE_ONLY:
    for name, colour in (("a", "0x20a040"), ("b", "0x2060c0")):
        if not (WORK / f"{name}.mp4").exists():
            subprocess.run(["ffmpeg", "-y", "-v", "error",
                            "-f", "lavfi", "-i", f"color=c={colour}:s=1280x720:r=30:d=600,"
                                                 "drawbox=w=iw:h=ih:color=white:t=fill:enable='lt(mod(t\\,10)\\,0.0334)'",
                            "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000:duration=600,"
                                                 "volume=volume=0:enable='gte(mod(t\\,10)\\,0.0334)'",
                            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                            str(WORK / f"{name}.mp4")], check=True)
    (WORK / "state").mkdir(exist_ok=True)
    for f in (WORK / "state").glob("*"):
        f.unlink()
    for f in WORK.glob("seg*.flv"):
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
        return rss, threads, len(os.listdir(f"/proc/{pid}/fd"))


    def host_cpu_times():
        v = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
        return sum(v), v[3] + v[4]                       # total, idle + iowait


    def host_mem_used_pct():
        m = {l.split(":")[0]: int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines()}
        return 100 * (m["MemTotal"] - m["MemAvailable"]) / m["MemTotal"], m["MemTotal"] / 1024


    SENDERS = os.environ.get("SOAK_SENDERS", "prepared")
    PREPARED = WORK / "sender.ts"
    if SENDERS == "prepared" and not PREPARED.exists():
        # Five minutes of an artist stream at a real artist's rate, encoded once (not live) and looped while sending:
        # moving picture with grain at a constant 2.5 Mb/s (x264 ultrafast/zerolatency, keyframe every 2 s), AAC tone.
        # Real camera content costs the engine more to decode than a flat test pattern, so this is the stricter load.
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=300,noise=alls=12:allf=t",
                        "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=300",
                        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-pix_fmt", "yuv420p",
                        "-b:v", "2500k", "-maxrate", "2500k", "-bufsize", "2500k", "-x264-params", "nal-hrd=cbr", "-g", "60",
                        "-c:a", "aac", "-b:a", "128k", "-f", "mpegts", str(PREPARED)], check=True)

    def sender(port):
        """A synthetic live artist or VJ over SRT (moving picture, tone), like OBS; encoded beforehand unless SOAK_SENDERS=live."""
        if SENDERS == "prepared":
            return subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-re", "-stream_loop", "-1", "-i", str(PREPARED),
                                     "-c", "copy", "-f", "mpegts", f"srt://127.0.0.1:{port}?mode=caller&latency=1500000"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return subprocess.Popen([
            "gst-launch-1.0", "-q", "videotestsrc", "is-live=true", "pattern=ball", "!",
            "video/x-raw,width=1280,height=720,framerate=30/1", "!", "x264enc", "tune=zerolatency", "speed-preset=ultrafast",
            "bitrate=2500", "key-int-max=60", "!", "h264parse", "config-interval=-1", "!", "queue", "!", "mux.",
            "audiotestsrc", "is-live=true", "wave=sine", "freq=330", "volume=0.3", "!", "audioconvert", "!", "avenc_aac", "!",
            "aacparse", "!", "queue", "!", "mux.", "mpegtsmux", "name=mux", "alignment=7", "!",
            "srtsink", f"uri=srt://127.0.0.1:{port}?mode=caller", "latency=1500"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


    def receiver():
        """The destination: a local RTMP server recording the programme in segments with continuous timestamps."""
        return subprocess.Popen(["ffmpeg", "-v", "error", "-listen", "1", "-f", "flv", "-i", f"rtmp://127.0.0.1:{RTMP_PORT}/live/soak",
                                 "-c", "copy", "-f", "segment", "-segment_time", str(SEGMENT_S), "-segment_format", "flv",
                                 "-reset_timestamps", "0", str(WORK / "seg%03d.flv")],
                                stdout=subprocess.DEVNULL, stderr=open(WORK / "receiver.log", "w"))


    rx = receiver(); time.sleep(1)
    if os.environ.get("SOAK_CARD_STYLE"):   # the show's default look (Director 16 Dec: red), as /var/lib/club66/card-style
        (WORK / "state").mkdir(parents=True, exist_ok=True); (WORK / "state" / "card-style").write_text(os.environ["SOAK_CARD_STYLE"] + "\n")
    eng = subprocess.Popen(
        ["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", f"rtmp://127.0.0.1:{RTMP_PORT}/live/soak",
         "--destination-id", "twitch", "--port", str(PORT), "--preset", PRESET, "--state-dir", str(WORK / "state"),
         "--file", f"a={WORK / 'a.mp4'}", "--file", f"b={WORK / 'b.mp4'}", "--srt", f"artist-a={SRT}", "--srt-vj", f"vj-a={SRT + 2}",
         "--srt", f"artist-b={SRT + 1}", "--srt-vj", f"vj-b={SRT + 3}", "--archive-dir", str(WORK / "archive"),
         "--speaker-port", str(SPK_PORT),
         "--delay-seconds", str(DELAY_S), "--video-kbps", str(VIDEO_KBPS), "--audio-kbps", str(AUDIO_KBPS),
         "--srt-latency-ms", "1500", "--fade-ms", "0", "--visuals", str(ROOT / "engine" / "assets" / "visuals" / "library.json"),
         *shlex.split(os.environ.get("SOAK_ENGINE_ARGS", ""))],   # the show's extra settings (challenger: booth, fades)
        cwd=ROOT / "engine", env={"MALLOC_ARENA_MAX": "2", **os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN, "CLUB66_FADE_MS": "0",
                                                       "CLUB66_SPEAKER_PASSPHRASE": SPK_PASS},
        stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
    txs = {}
    samples, refusals, events, configs = [], [], [], []
    try:
        for _ in range(120):
            try:
                if json.loads(urllib.request.urlopen(E + "/state", timeout=2).read())["programme"]["fps"]:
                    break
            except Exception:
                pass
            time.sleep(0.5)
        # The show records its archive: on for the whole soak.
        urllib.request.urlopen(urllib.request.Request(E + "/archive/start", data=b"{}", method="POST",
                               headers={"Authorization": "Bearer " + TOKEN}), timeout=10)
        ports = [SRT, SRT + 2, SRT + 1, SRT + 3][:LIVE]
        txs = {p_: sender(p_) for p_ in ports}
        # The room: a receiver on the speaker feed for the whole run (decoded and discarded).
        spk_rx = lambda: subprocess.Popen(["ffmpeg", "-v", "error", "-i", f"srt://127.0.0.1:{SPK_PORT}?mode=caller&passphrase={SPK_PASS}"
                                           "&pbkeylen=16&latency=200000", "-f", "null", "-"],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        txs["speaker-receiver"] = spk_rx()
        start = time.time(); end = start + MINUTES * 60; step = 0
        script = [("set_mode", None, "manual"), ("take_source", "station:loop", None), ("preview_source", "file:a", None),
                  ("take_preview", None, None), ("set_artist", "file:a", "Soak Artist A"), ("graphic_on", None, "card:file:a"),
                  ("graphic_off", None, "card:file:a"), ("visual_collection", None, "calm"), ("visual_mode", None, "curated"),
                  ("select_video", "visual:player", None), ("visual_skip", None, None), ("preview_source", "file:b", None),
                  ("take_preview", None, None), ("take_source", "live/artist-a", None), ("select_audio", "file:a", None),
                  ("select_video", "visual:player", None), ("take_source", "file:a", None), ("take_source", "station:loop", None)]
        groups = {"visuals": {"visual_collection", "visual_mode", "select_video", "visual_skip", "set_mode", "take_source"},
                  "recorded": {"preview_source", "take_preview", "select_audio", "take_source", "set_mode"},
                  "graphics": {"set_artist", "graphic_on", "graphic_off", "set_mode"}}
        if os.environ.get("SOAK_BOOTH") == "1":   # challenger: the Visual Booth on programme once per cycle
            i = max(j for j, x in enumerate(script) if x == ("select_video", "visual:player", None))
            script[i] = ("select_video", "visual:booth", None)
        for src in os.environ.get("SOAK_EXTRA_SOURCES", "").split():
            # Real recorded sets in the cycle (Director, 17 Dec): each taken in turn, with the booth (or the visuals)
            # over its music. The synthetic files a and b stay in the cycle: S9 measures their sync markers.
            script += [("select_audio", src, None),
                       ("select_video", "visual:booth" if os.environ.get("SOAK_BOOTH") == "1" else "visual:player", None)]
        if os.environ.get("SOAK_ONLY") in groups:
            script = [x for x in script if x[0] in groups[os.environ["SOAK_ONLY"]]]
        cpu_prev = host_cpu_times()
        while time.time() < end and eng.poll() is None:
            st = json.loads(urllib.request.urlopen(E + "/state", timeout=5).read())
            rss, threads, fds = proc(eng.pid)
            cpu_now = host_cpu_times()
            host_cpu = 100 * (1 - (cpu_now[1] - cpu_prev[1]) / max(1, cpu_now[0] - cpu_prev[0])); cpu_prev = cpu_now
            mem_pct, mem_total_mb = host_mem_used_pct()
            du = shutil.disk_usage(WORK)
            out = st["programme"].get("output") or {}
            if not configs or configs[-1] != st.get("config"):
                configs.append(st.get("config"))
            for p_, t_ in list(txs.items()):              # every synthetic sender must send for the whole run
                if t_.poll() is not None:
                    events.append({"t": round(time.time() - start), "event": f"SRT sender {p_} exited; restarted"})
                    txs[p_] = spk_rx() if p_ == "speaker-receiver" else sender(p_)
            samples.append({"t": round(time.time() - start), "fps": st["programme"]["fps"], "picture_lag_s": st["programme"].get("picture_lag_s"), "engine_cpu": st["programme"]["cpu_cores"],
                            "rss_mb": round(rss, 1), "threads": threads, "fds": fds, "host_cpu_pct": round(host_cpu, 1),
                            "host_mem_pct": round(mem_pct, 1), "host_mem_total_mb": round(mem_total_mb),
                            "disk_free_pct": round(100 * du.free / du.total, 1), "disk_free_gb": round(du.free / 1e9, 1),
                            "out_state": out.get("state"), "sent_kbps": out.get("sent_kbps"), "backlog_s": out.get("backlog_s"),
                            "overruns": out.get("overruns"), "reconnects": out.get("reconnects"),
                            "alerts": [a["key"] for a in st.get("alerts") or []],
                            "speaker_listeners": (st.get("speaker") or {}).get("listeners"),
                            "speaker_restarts": (st.get("speaker") or {}).get("restarts")})
            if not os.environ.get("SOAK_IDLE"):
                op, source, value = script[step % len(script)]; step += 1
                vj = st.get("smart_vj") or {}
                if os.environ.get("SOAK_BOOTH_RESET") == "1" and source == "visual:booth" and vj.get("black"):
                    # An operator's Reset after a lock (the output flash gate latches the booth black, whatever layer
                    # flashed): counted as an event with the lock's reason, never hidden.
                    rb = json.dumps({"op": "reset_black", "request_id": str(uuid.uuid4()), "session": vj.get("session"),
                                     "expected_revision": vj.get("revision")}).encode()
                    rq = urllib.request.Request(E + "/vj/command", data=rb, method="POST",
                                                headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
                    try:
                        rr = json.loads(urllib.request.urlopen(rq, timeout=10).read())
                    except urllib.error.HTTPError as e:
                        rr = json.loads(e.read())
                    events.append({"t": samples[-1]["t"], "event": "booth locked black; operator reset "
                                   + ("accepted" if rr.get("accepted") else "refused: " + str(rr.get("error"))),
                                   "lock": str(vj.get("render_error") or vj.get("reason") or "")[:200]})
                    time.sleep(3)
                r = cmd(op, source, value)
                if not r.get("accepted") and r.get("reason") not in ("output stopped: explicit authorized RESUME required",):
                    refusals.append({"t": samples[-1]["t"], "op": op, "reason": r.get("reason") or r.get("error")})
            (WORK / "soak.json").write_text(json.dumps({"samples": samples, "refusals": refusals, "events": events, "configs": configs}))
            time.sleep(max(0, 10 - (time.time() - start - samples[-1]["t"])))
        alive = eng.poll() is None
        final_config = json.loads(urllib.request.urlopen(E + "/state", timeout=5).read()).get("config") if alive else None
        (WORK / "soak.json").write_text(json.dumps({"samples": samples, "refusals": refusals, "events": events,
                                                    "configs": configs, "alive": alive, "final_config": final_config}))
    finally:
        for p in (eng, *txs.values()):
            if p is not None and p.poll() is None:
                p.terminate()
                try:
                    p.wait(15)
                except subprocess.TimeoutExpired:
                    p.kill()
        time.sleep(2)
        if rx.poll() is None:
            rx.send_signal(signal.SIGINT)
            try:
                rx.wait(20)
            except subprocess.TimeoutExpired:
                rx.kill()


# ---------------------------------------------------------------- analysis of the recording
segments = sorted(WORK.glob("seg*.flv"))


def av_offsets(path):
    """Beep onset minus flash time, for each marker pair in the first AV_WINDOW_S of a segment (seconds)."""
    v = subprocess.run(["ffmpeg", "-v", "error", "-t", str(AV_WINDOW_S), "-i", str(path), "-an", "-vf",
                        "scale=160:-2,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-"],
                       capture_output=True, text=True).stdout
    flashes, t = [], None
    for line in v.splitlines():
        m = re.search(r"pts_time:([\d.]+)", line)
        if m:
            t = float(m.group(1))
        m = re.search(r"YAVG=([\d.]+)", line)
        if m and t is not None and float(m.group(1)) > 200 and (not flashes or t - flashes[-1] > 1):
            flashes.append(t)
    a = subprocess.run(["ffmpeg", "-v", "info", "-t", str(AV_WINDOW_S), "-i", str(path), "-vn", "-af",
                        "highpass=f=800,silencedetect=n=-35dB:d=0.02", "-f", "null", "-"], capture_output=True, text=True).stderr
    onsets = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", a)]
    pairs = []
    for f in flashes:
        near = [o for o in onsets if abs(o - f) <= 0.5]
        if near:
            pairs.append(min(near, key=lambda o: abs(o - f)) - f)
    return pairs


av = {p.name: av_offsets(p) for p in segments}
cont = [probe_segment(p) for p in segments]          # S10: PTS/DTS gaps within and across segments, strict decode

# ---------------------------------------------------------------- S1-S13
results = []


def verdict(sid, name, value, ok):
    results.append((sid, "BLOCKED" if value is None else ("PASS" if ok else "FAIL"), name, value))


fps = [s["fps"] for s in samples if s["fps"] is not None]
warm = [s for s in samples if s["t"] >= WARMUP_S] or None
spk_restarts = max((s.get("speaker_restarts") or 0 for s in samples), default=0)
if spk_restarts:
    events.append({"event": f"speaker feed restarted {spk_restarts} time(s)"})
verdict("S1", "engine alive, no crash or restart", {"alive": alive, "events": events} if alive is not None else None,
        bool(alive) and not events)
verdict("S2", "no unexpected command refusals", refusals[:5], not refusals)
low_runs, run = 0, 0
for f in fps:
    run = run + 1 if f < 25 else 0
    low_runs = max(low_runs, run)
good = sum(1 for f in fps if f >= 29.0) / len(fps) if fps else None
verdict("S3", ">= 29 fps in >= 99 % of samples; < 25 fps never more than 2 samples running",
        {"share_29": round(good, 4), "min": min(fps), "longest_below_25": low_runs} if fps else None,
        bool(fps) and good >= 0.99 and low_runs <= 2)
# S4 measures the engine: the soak's own SRT senders and receiver run on this host but do not exist on show day.
ncpu = os.cpu_count() or 1
eng_pct = sorted(100 * s["engine_cpu"] / ncpu for s in samples[1:] if s["engine_cpu"] is not None)
host = sorted(s["host_cpu_pct"] for s in samples[1:])
p95 = eng_pct[int(0.95 * (len(eng_pct) - 1))] if eng_pct else None
verdict("S4", "engine CPU p95 <= 70 % of the server's vCPUs (host total reported)",
        {"engine_p95_pct": round(p95, 1), "vcpus": ncpu, "host_p95_pct": host[int(0.95 * (len(host) - 1))]} if eng_pct else None,
        p95 is not None and p95 <= 70)
mem_peak = max((s["host_mem_pct"] for s in samples), default=None)
verdict("S5", "host memory peak <= 80 %", mem_peak, mem_peak is not None and mem_peak <= 80)
if warm and len(warm) > 10:
    xs = [s["t"] / 3600 for s in warm]; ys = [s["rss_mb"] for s in warm]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    trend = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / max(sum((x - mx) ** 2 for x in xs), 1e-9)
    at12 = ys[-1] + trend * max(0, 12 - xs[-1])
    total = samples[0]["host_mem_total_mb"]
    verdict("S6", "RSS trend <= 250 MB/h and projected to 12 h <= 50 % of RAM",
            {"trend_mb_h": round(trend), "rss_end_mb": ys[-1], "projected_12h_mb": round(at12), "ram_mb": total},
            trend <= 250 and at12 <= 0.5 * total)
else:
    verdict("S6", "RSS trend <= 250 MB/h and projected to 12 h <= 50 % of RAM", None, False)
w0, w1 = (warm or samples)[0], samples[-1]
verdict("S7", "open files and threads grow by <= 8", {"fds": [w0["fds"], w1["fds"]], "threads": [w0["threads"], w1["threads"]]},
        w1["fds"] - w0["fds"] <= 8 and w1["threads"] - w0["threads"] <= 8)
hours = {}
for s in samples:
    if s["sent_kbps"]:
        hours.setdefault(s["t"] // 3600, []).append(s["sent_kbps"])
hourly = {h: round(statistics.median(v)) for h, v in hours.items()}
backlogs = [s["backlog_s"] for s in samples if s["backlog_s"] is not None]
ov = max((s["overruns"] or 0 for s in samples), default=None); rc = max((s["reconnects"] or 0 for s in samples), default=None)
s8 = {"hourly_median_kbps": hourly, "backlog_lt1_share": backlogs and round(sum(b < 1 for b in backlogs) / len(backlogs), 4),
      "backlog_max": backlogs and max(backlogs), "overruns": ov, "reconnects": rc}
verdict("S8", "sent 4.2-5.3 Mb/s per hour; backlog < 1 s in 99 %, max < 2 s; 0 overruns; 0 reconnects",
        s8 if hourly and backlogs else None,
        bool(hourly) and all(4200 <= v <= 5300 for v in hourly.values()) and s8["backlog_lt1_share"] >= 0.99
        and s8["backlog_max"] < 2 and ov == 0 and rc == 0)
offsets = {k: round(statistics.median(v) * 1000) for k, v in av.items() if v}
verdict("S9", "A/V offset <= 80 ms in every segment; change first -> last <= 33 ms",
        {"median_ms_by_segment": offsets, "pairs": {k: len(v) for k, v in av.items()}} if offsets and len(offsets) == len(segments) else None,
        bool(offsets) and all(abs(v) <= 80 for v in offsets.values()) and abs(list(offsets.values())[-1] - list(offsets.values())[0]) <= 33)
s10_ok, s10 = evaluate(cont)
verdict("S10", "no PTS or DTS gap > 1 s within or across segments; timestamps valid; every segment decodes strictly",
        s10, bool(s10_ok))
end_s = samples[-1] if samples else None
verdict("S11", ">= 20 % storage free and room for an 8-hour archive (~17 GB)",
        {"free_pct": end_s["disk_free_pct"], "free_gb": end_s["disk_free_gb"], "archive_gb": round(ARCHIVE_GB_8H, 1)} if end_s else None,
        bool(end_s) and end_s["disk_free_pct"] >= 20 and end_s["disk_free_gb"] >= ARCHIVE_GB_8H)
cfg_ok = (configs and final_config and len(configs) == 1 and configs[0] == final_config and final_config.get("fade_ms") == 0
          and final_config.get("revision"))
verdict("S12", "effective fade 0 and the same revision and settings at start and end",
        {"start": configs[0], "end": final_config} if configs and final_config else None, bool(cfg_ok))
lags = [x["picture_lag_s"] for x in samples if x.get("picture_lag_s") is not None]
missing = len(samples) - len(lags)          # every sample must carry a measurement (Marcus, 11 Dec): a gap is not a pass
verdict("S13", "programme picture follows takes: lag behind the clock <= 0.5 s in every sample, none missing (E-1)",
        {"max_s": max(lags), "p99_s": sorted(lags)[int(0.99 * (len(lags) - 1))], "samples": len(samples), "missing": missing}
        if lags and not missing else None,
        bool(lags) and not missing and max(lags) <= 0.5)

minutes = round(samples[-1]["t"] / 60) if samples else 0
lines = [f"SOAK {minutes} min{' (analysed from saved data)' if ANALYSE_ONLY else ''}, preset {PRESET}, {step} commands, {len(samples)} samples, {len(segments)} segments"]
lines += [f"{v:<7} {sid:<4} {name}  [{json.dumps(val, default=str)[:400]}]" for sid, v, name, val in results]
overall = "ALL PASS" if all(v == "PASS" for _, v, _, _ in results) else "NOT ACCEPTED"
lines.append(overall)
(WORK / "soak-report.txt").write_text("\n".join(lines) + "\n")
(WORK / "soak.json").write_text(json.dumps({"samples": samples, "refusals": refusals, "events": events, "configs": configs,
                                            "alive": alive, "final_config": final_config, "av_offsets_s": av, "continuity": cont,
                                            "results": [dict(zip(("id", "verdict", "name", "value"), r)) for r in results]}, default=str))
print("\n".join(lines))
sys.exit(0 if overall == "ALL PASS" else 1)
