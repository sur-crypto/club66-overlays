"""Independent music and visual timelines, end to end: portal schedule executed by the real engine.

    python3 platform/tools/timeline_check.py /tmp/c66-timeline-check

Throwaway PostgreSQL + portal + engine (linked), two recorded sets (A green, B blue), and a schedule
a few seconds apart: music A then B; visuals: gap, then a curated collection across the music
boundary, then gap, then automatic visuals. Checks VJ-02 (a music change keeps the scheduled picture;
a visual change keeps the sound), gaps follow the music source's camera, a manual lock is respected and
Auto catches up, and VJ-09 (an engine restart mid-show recovers both lanes without repeating takes).
"""
import json, os, subprocess, sys, tempfile, time, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve()
WORK.mkdir(parents=True, exist_ok=True)
PILOT = '--pilot-rehearsal' in sys.argv[2:]
PG = "/usr/lib/postgresql/16/bin"
LINK = "timeline-link-secret"
PORTAL, ENGINE = 8096, 8721
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def get(url):
    return json.loads(urllib.request.urlopen(url, timeout=3).read())


def cmd(op, value=None, source=None):
    req = urllib.request.Request(f"http://127.0.0.1:{ENGINE}/command", method="POST", data=json.dumps(
        {"op": op, "value": value, "source": source, "actor": "check", "idempotency_key": str(uuid.uuid4())}).encode(),
        headers={"Authorization": "Bearer t", "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=3).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def media(name, colour, hz):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={colour}:s=640x360:r=30:d=90", "-f", "lavfi",
                    "-i", f"sine=frequency={hz}:sample_rate=48000:duration=90", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(WORK / f"{name}.mp4")], check=True)


def engine_proc(log):
    return subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / f"{log}.flv"),
                             "--port", str(ENGINE), "--preset", "ultrafast", "--state-dir", str(WORK / "state"),
                             "--file", f"a={WORK / 'a.mp4'}", "--file", f"b={WORK / 'b.mp4'}",
                             *(["--file", f"c={WORK / 'c.mp4'}"] if PILOT else []),
                             "--portal-url", f"http://127.0.0.1:{PORTAL}"],
                            cwd=ROOT / "engine", env={**os.environ, "CLUB66_OPERATOR_TOKEN": "t", "CLUB66_LINK_TOKEN": LINK},
                            stdout=open(WORK / f"{log}.log", "w"), stderr=subprocess.STDOUT)


LATE_S = 1.0     # a checkpoint reached later than this tests a different moment of the schedule: that is a failure


def at(t0, s):
    """Sleep until t0 + s. If the harness is already past that time (a slow step before it), say so as a FAIL:
    the checks that follow would otherwise test a later slot than the one they name."""
    late = time.time() - (t0 + s)
    if late > LATE_S:
        check(f"harness on time at t0+{s}s", False, f"ran {late:.1f} s late (harness): the following checks see a later slot")
    time.sleep(max(0, -late))


def clock_probe(*args):
    """Master Control's programme clock as an operator sees it (Chromium via Node). An empty result prints why."""
    started = time.time()
    r = subprocess.run(["node", str(ROOT / "tools" / "console_clock.cjs"), *args], capture_output=True, text=True, timeout=60)
    if not r.stdout.strip():
        print(f"  clock probe produced no result after {time.time() - started:.1f} s (exit {r.returncode}): "
              f"{r.stderr.strip()[-600:] or 'no error output'}", flush=True)
        return {}
    return json.loads(r.stdout)


def warm_browser():
    """Start Chromium once before the timed schedule: its first launch on a cold runner can take 30 s."""
    started = time.time()
    r = subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b => b.close())"],
                       cwd=ROOT / "tools", capture_output=True, text=True, timeout=180)
    print(f"  browser warm-up {time.time() - started:.1f} s (exit {r.returncode})"
          + (f": {r.stderr.strip()[-300:]}" if r.returncode else ""), flush=True)


media("a", "0x20a040", 440)
media("b", "0x2060c0", 660)
if PILOT:
    media("c", "0x403060", 880)
(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()
d = Path(tempfile.mkdtemp(prefix="c66tl"))
subprocess.run(["chown", "postgres", str(d)], check=True)
su = lambda c: subprocess.run(["su", "postgres", "-c", c], check=True, capture_output=True, text=True)
su(f"{PG}/initdb -D {d}/data -A trust")
su(f"{PG}/pg_ctl -D {d}/data -o '-k {d} -p 5497 -c listen_addresses=' -l {d}/log -w start")
for f in [ROOT / "db" / "schema.sql", *sorted((ROOT / "db").glob("0*.sql"))]:
    (d / f.name).write_bytes(f.read_bytes()); subprocess.run(["chown", "postgres", str(d / f.name)], check=True)
    su(f"psql -h {d} -p 5497 -v ON_ERROR_STOP=1 -q -f {d}/{f.name} postgres")
DSN = f"host={d} port=5497 user=postgres dbname=postgres"
import psycopg  # noqa: E402

procs = []
try:
    portal = subprocess.Popen([sys.executable, "-m", "uvicorn", "--factory", "club66_sync.app:app_from_env", "--port", str(PORTAL)],
                              cwd=ROOT / "sync", env={**os.environ, "SYNC_DATABASE_URL": DSN, "SYNC_OUTBOX": str(WORK / "outbox"),
                                                      "SYNC_BASE_URL": f"http://127.0.0.1:{PORTAL}", "SYNC_STAFF_EMAILS": "s@example.com",
                                                      "SYNC_LINK_TOKEN": LINK, "SYNC_CHECK_INTERVAL_S": "0", "SYNC_PUBLISH_INTERVAL_S": "0"},
                              stdout=open(WORK / "portal.log", "w"), stderr=subprocess.STDOUT)
    procs.append(portal)
    eng = engine_proc("engine1")
    procs.append(eng)
    E = f"http://127.0.0.1:{ENGINE}"
    for _ in range(60):
        try:
            if get(E + "/state")["access"]["portal"]["connected"]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    warm_browser()
    t0 = time.time() + 2
    with psycopg.connect(DSN, autocommit=True) as c:
        ev = c.execute("SELECT id FROM event LIMIT 1").fetchone()[0]
        vj = c.execute("INSERT INTO event_registration (event_id, email, stage_name, format, requested_minutes, status, "
                       "verified_at, slot_starts_at) VALUES (%s, 'lumen@example.com', 'Lumen', 'vj_collection', 30, "
                       "'confirmed', now(), now()) RETURNING id", (ev,)).fetchone()[0]
        def add(lane, a, b, src, title, reg=None):
            c.execute("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by, registration_id) "
                      "VALUES (%s,%s, to_timestamp(%s), to_timestamp(%s), %s, %s, 'check', %s)", (ev, lane, t0 + a, t0 + b, src, title, reg))
        add("music", 0, 14, "file:a", "Artist A")
        add("music", 14, 180 if PILOT else 70, "file:b", "Artist B")
        add("visual", 7, 20, "visual:collection:calm", "VJ Calm", vj)
        add("visual", 30, 180 if PILOT else 70, "visual:auto", "CLUB66 Auto")
    st = lambda: get(E + "/state")["engine"]
    at(t0, 4)
    e = st()
    check("music slot A takes the sound; visual gap follows A's camera", (e["audio_bus"], e["video_bus"]) == ("file:a", "file:a"),
          (e["audio_bus"], e["video_bus"]))
    check("artist named from the schedule", get(E + "/state")["sources"]["file:a"]["artist"] == "Artist A")
    at(t0, 10)
    e = st()
    check("visual slot takes the picture, sound unchanged", (e["audio_bus"], e["video_bus"], e["visual_mode"], e["visual_collection"])
          == ("file:a", "visual:player", "curated", "calm"), (e["audio_bus"], e["video_bus"], e["visual_mode"]))
    check("the card credits the booked VJ while their visuals are on air", get(E + "/state")["visual_credit"] == "Lumen",
          get(E + "/state")["visual_credit"])
    clock = clock_probe(E + "/", str(WORK / "clock.png"))
    check("Master Control clock: both lanes, current and next, from the engine's schedule",
          clock.get("blocks") == 4 and clock.get("current_blocks") == 2 and clock.get("playhead") and not clock.get("errors")
          and clock["music"].startswith("Artist A") and clock["visual"].startswith("VJ Calm") and "Artist B" in clock["music_next"], clock)
    at(t0, 17)
    e = st()
    check("VJ-02: music changes to B, the scheduled picture stays", (e["audio_bus"], e["video_bus"]) == ("file:b", "visual:player"),
          (e["audio_bus"], e["video_bus"]))
    at(t0, 23)
    e = st()
    check("visual gap: picture follows B's camera, sound unchanged", (e["audio_bus"], e["video_bus"]) == ("file:b", "file:b"),
          (e["audio_bus"], e["video_bus"]))
    check("no visuals credit once the VJ's slot ends", get(E + "/state")["visual_credit"] is None)
    cmd("set_mode", "manual")
    at(t0, 33)
    e = st()
    clock = clock_probe(E + "/")
    check("Master Control clock says the visual lane is held, in words", "HELD: engine in Manual" in clock.get("visual", ""), clock.get("visual"))
    check("manual lock: the visual boundary is not applied", e["video_bus"] == "file:b" and
          get(E + "/state")["timeline"]["visual"]["held"] == "engine in Manual", e["video_bus"])
    cmd("set_mode", "auto")
    time.sleep(2)
    e = st()
    check("back to Auto: the timeline catches up", (e["video_bus"], e["visual_mode"]) == ("visual:player", "auto"),
          (e["video_bus"], e["visual_mode"]))
    # VJ-09: restart the engine mid-show.
    urllib.request.urlopen(urllib.request.Request(E + "/shutdown", method="POST", data=b"{}",
                                                  headers={"Authorization": "Bearer t"}), timeout=3)
    eng.wait(30)
    eng = engine_proc("engine2")
    procs.append(eng)
    rec = None
    for _ in range(40):
        try:
            e = st()
            if e["audio_bus"] == "file:b" and e["video_bus"] == "visual:player":
                rec = e
                break
        except Exception:
            pass
        time.sleep(0.5)
    check("VJ-09: restart recovers both lanes", rec is not None, rec and (rec["audio_bus"], rec["video_bus"]))
    time.sleep(3)
    log = (WORK / "engine2.log").read_text()
    check("without repeating takes", log.count("cmd select_audio file:b by scheduler") == 1 and
          log.count("cmd select_video visual:player by scheduler") == 1,
          (log.count("cmd select_audio file:b by scheduler"), log.count("cmd select_video visual:player by scheduler")))
    with psycopg.connect(DSN, autocommit=True) as c:
        acts = c.execute("SELECT title, actual_start IS NOT NULL AS started FROM programme_slot ORDER BY starts_at, lane").fetchall()
    check("actual starts recorded from the engine", all(a[1] for a in acts), acts)
    check("engine never fatal", eng.poll() is None)
    if PILOT:
        observations = []
        def observe(label):
            snapshot = get(E + "/state")
            data = {"label": label, "monotonic_s": time.monotonic(),
                    "selected_audio": snapshot["engine"]["audio_bus"],
                    "sources": {sid: {k: snapshot["sources"][sid].get(k)
                                       for k in ("phase", "position_s", "duration_s")}
                                for sid in ("file:b", "file:c")}}
            observations.append(data)
            print("POSITION " + json.dumps(data), flush=True)
        # Isolated synthetic rehearsal. All controls are the existing local operator interface.
        check("standby is cued and not selected", st()["audio_bus"] == "file:b" and
              get(E + "/state")["sources"]["file:c"]["phase"] == "cued")
        check("operator explicitly holds schedule", cmd("set_mode", "manual").get("accepted"))
        check("operator previews standby", cmd("preview_source", source="file:c").get("accepted"))
        check("preview does not change programme", st()["audio_bus"] == "file:b")
        observe("before_standby")
        check("operator explicitly takes standby", cmd("take_preview").get("accepted"))
        time.sleep(4)
        check("standby selected under manual hold", st()["audio_bus"] == "file:c", st()["audio_bus"])
        observe("during_standby")
        check("operator explicitly returns to Auto", cmd("set_mode", "auto").get("accepted"))
        time.sleep(3)
        check("return to current scheduled recording", st()["audio_bus"] == "file:b", st()["audio_bus"])
        observe("after_return")
        (WORK / "standby-positions.json").write_text(json.dumps(observations, indent=2))
        # Preserve independent evidence of the existing emergency controls.
        check("operator enters Manual for next exercise", cmd("set_mode", "manual").get("accepted"))
        check("operator takes primary explicitly", cmd("select_audio", source="file:b").get("accepted"))
        time.sleep(3)
        check("primary selected before Kill", st()["audio_bus"] == "file:b")
        check("operator kills selected primary", cmd("kill_source", source="file:b").get("accepted"))
        time.sleep(2)
        check("killed primary leaves audio bus", st()["audio_bus"] == "safe:silence", st()["audio_bus"])
        check("killed source cannot be selected", not cmd("select_audio", source="file:b").get("accepted"))
        check("operator returns to Auto after Kill", cmd("set_mode", "auto").get("accepted"))
        time.sleep(3)
        check("schedule does not restore killed source", st()["audio_bus"] != "file:b", st()["audio_bus"])
        check("operator stops all output", cmd("stop_all_output").get("accepted"))
        check("Stop is latched", st()["output"] == "stopped_latched")
        check("standby selection refused while stopped", not cmd("select_audio", source="file:c").get("accepted"))
        check("Auto may not override Stop", cmd("set_mode", "auto").get("accepted"))
        time.sleep(3)
        check("Stop persists in Auto", st()["output"] == "stopped_latched" and st()["audio_bus"] == "safe:silence")
        urllib.request.urlopen(urllib.request.Request(E + "/shutdown", method="POST", data=b"{}",
                                                       headers={"Authorization": "Bearer t"}), timeout=3)
        eng.wait(30)
        # Decode the actual extended rehearsal output, not the separate recorded_check fixture.
        out = WORK / "engine2.flv"
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out),
                        "-f", "null", "-"], check=True)
        import numpy as np
        audio = np.frombuffer(subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(out),
                              "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"]), dtype="<f4")
        runs = []
        for i in range(0, len(audio) - 8000 + 1, 8000):
            block = audio[i:i+8000]
            rms = float(np.sqrt(np.mean(block**2)))
            peak = int(np.argmax(np.abs(np.fft.rfft(block * np.hanning(len(block))))) * 2)
            label = ("primary" if abs(peak - 660) <= 4 else "standby" if abs(peak - 880) <= 4 else "other") if rms > .001 else "silence"
            if runs and runs[-1]["label"] == label:
                runs[-1]["end_s"] = (i+8000)/16000
            else:
                runs.append({"label": label, "start_s": i/16000, "end_s": (i+8000)/16000})
        # Require a sustained tone, allowing transition windows and startup silence.
        sequence = [r["label"] for r in runs if r["label"] in ("primary", "standby") and r["end_s"]-r["start_s"] >= 1.0]
        first = next((i for i, label in enumerate(sequence) if label == "primary"), -1)
        second = next((i for i, label in enumerate(sequence) if i > first and label == "standby"), -1)
        third = next((i for i, label in enumerate(sequence) if i > second and label == "primary"), -1)
        (WORK / "standby-audio-evidence.json").write_text(json.dumps({"tone_runs": runs, "sequence": sequence,
            "limitations": "Synthetic dominant-tone classification; not a gapless-delivery or external-destination test."}, indent=2))
        check("encoded audio contains primary, standby, primary in order", first >= 0 and second > first and third > second, sequence)
        eng = engine_proc("engine3")
        procs.append(eng)
        for _ in range(40):
            try:
                if st()["output"] == "stopped_latched":
                    break
            except OSError:
                pass
            time.sleep(.5)
        check("Stop persists after restart", st()["output"] == "stopped_latched")
        time.sleep(3)
        check("restart does not restore programme", st()["output"] == "stopped_latched" and st()["audio_bus"] == "safe:silence")
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
            p.wait(10)
    su(f"{PG}/pg_ctl -D {d}/data stop")
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
