"""Per-artist live access, end to end: the real engine linked to the real portal, with SRT encoders.

    python3 platform/tools/live_check.py /tmp/c66-live-check

Starts a throwaway PostgreSQL, the Artist Sync portal and the engine (linked with a shared
secret), creates a confirmed live artist on input A, and checks: a wrong code is refused;
the artist's own code is received, and the artist's green room shows it; a new code withdraws
the old one and the engine drops that connection; with the portal down, an artist whose code
the engine already holds can still connect (a portal outage must not stop the show).
Needs PostgreSQL 16, the engine's GStreamer packages and the portal's Python packages.
"""
import hashlib, json, os, secrets, signal, subprocess, sys, tempfile, time, urllib.parse, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve()
WORK.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "sync"))
from club66_sync.live import stream_code  # noqa: E402

PG = "/usr/lib/postgresql/16/bin"
LINK, PASS = "live-check-link-secret", "live-check-passphrase"
PORTAL, ENGINE = 8093, 8715
SRT_A, SRT_B, SRT_VJ = 9311, 9312, 9313
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def wait(fn, timeout, step=0.3):
    t = time.time()
    while time.time() - t < timeout:
        try:
            v = fn()
            if v:
                return v
        except Exception:
            pass
        time.sleep(step)
    return None


def get(url, headers=None):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=3).read())


def command(op, source=None):
    req = urllib.request.Request(f"http://127.0.0.1:{ENGINE}/command", method="POST", headers={"Authorization": "Bearer t",
        "Content-Type": "application/json"}, data=json.dumps({"op": op, "source": source, "actor": "check",
                                                               "idempotency_key": str(uuid.uuid4())}).encode())
    try:
        return json.loads(urllib.request.urlopen(req, timeout=3).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def encoder(stream_id, port=SRT_A, seconds=60):
    return subprocess.Popen([
        "gst-launch-1.0", "-q", "videotestsrc", "is-live=true", "!", "video/x-raw,width=640,height=360,framerate=30/1", "!",
        "x264enc", "tune=zerolatency", "speed-preset=ultrafast", "bitrate=600", "key-int-max=30", "!",
        "h264parse", "config-interval=-1", "!", "queue", "!", "mux.",
        "audiotestsrc", "is-live=true", "wave=sine", "volume=0.3", "!", "audioconvert", "!", "avenc_aac", "!", "queue", "!", "mux.",
        "mpegtsmux", "name=mux", "alignment=7", "!",
        "srtsink", f"uri=srt://127.0.0.1:{port}?streamid={stream_id}&passphrase={PASS}&pbkeylen=16", "latency=200"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# --- database
d = Path(tempfile.mkdtemp(prefix="c66live"))
subprocess.run(["chown", "postgres", str(d)], check=True)
su = lambda cmd: subprocess.run(["su", "postgres", "-c", cmd], check=True, capture_output=True, text=True)
su(f"{PG}/initdb -D {d}/data -A trust")
su(f"{PG}/pg_ctl -D {d}/data -o '-k {d} -p 5494 -c listen_addresses=' -l {d}/log -w start")
for f in [ROOT / "db" / "schema.sql", *sorted((ROOT / "db").glob("0*.sql"))]:
    (d / f.name).write_bytes(f.read_bytes()); subprocess.run(["chown", "postgres", str(d / f.name)], check=True)
    su(f"psql -h {d} -p 5494 -v ON_ERROR_STOP=1 -q -f {d}/{f.name} postgres")
DSN = f"host={d} port=5494 user=postgres dbname=postgres"
import psycopg  # noqa: E402
with psycopg.connect(DSN, autocommit=True) as c:
    ev = c.execute("SELECT id FROM event LIMIT 1").fetchone()[0]
    rid = c.execute("INSERT INTO event_registration (event_id, email, stage_name, format, requested_minutes, status, "
                    "verified_at, slot_starts_at, ingest_input) VALUES (%s, 'dj@example.com', 'Test DJ', 'live_av_set', 60, "
                    "'confirmed', now(), now() + interval '1 hour', 'live/artist-a') RETURNING id", (ev,)).fetchone()[0]
    staff_session = secrets.token_urlsafe(24)
    c.execute("INSERT INTO web_session (token_hash, kind, email, expires_at) VALUES (%s, 'staff', 'staff@example.com', now() + interval '1 hour')",
              (hashlib.sha256(staff_session.encode()).digest(),))
    # A Stop that was never collected and is now stale: must never run.
    c.execute("INSERT INTO emergency_command (op, actor, created_at) VALUES ('stop_all_output', 'old', now() - interval '5 minutes')")
    session = secrets.token_urlsafe(24)
    c.execute("INSERT INTO web_session (token_hash, kind, email, expires_at) VALUES (%s, 'artist', 'dj@example.com', now() + interval '1 hour')",
              (hashlib.sha256(session.encode()).digest(),))
    # A guest VJ on the picture-only input VJ A.
    vj = c.execute("INSERT INTO event_registration (event_id, email, stage_name, format, requested_minutes, status, "
                   "verified_at, slot_starts_at, ingest_input) VALUES (%s, 'vj@example.com', 'Lumen', 'vj_live', 60, "
                   "'confirmed', now(), now() + interval '1 hour', 'live/vj-a') RETURNING id", (ev,)).fetchone()[0]
    vj_session = secrets.token_urlsafe(24)
    c.execute("INSERT INTO web_session (token_hash, kind, email, expires_at) VALUES (%s, 'artist', 'vj@example.com', now() + interval '1 hour')",
              (hashlib.sha256(vj_session.encode()).digest(),))
code1 = stream_code(LINK, rid, 1)

procs = []
try:
    portal_env = {**os.environ, "SYNC_DATABASE_URL": DSN, "SYNC_OUTBOX": str(WORK / "outbox"), "SYNC_BASE_URL": f"http://127.0.0.1:{PORTAL}",
                  "SYNC_STAFF_EMAILS": "staff@example.com", "SYNC_INSECURE_COOKIES": "1", "SYNC_LINK_TOKEN": LINK,
                  "SYNC_ENGINE_HOST": "127.0.0.1", "SYNC_SRT_PASSPHRASE": PASS, "SYNC_CHECK_INTERVAL_S": "0"}
    portal = subprocess.Popen([sys.executable, "-m", "uvicorn", "--factory", "club66_sync.app:app_from_env", "--host", "127.0.0.1",
                               "--port", str(PORTAL)], cwd=ROOT / "sync", env=portal_env,
                              stdout=open(WORK / "portal.log", "w"), stderr=subprocess.STDOUT)
    procs.append(portal)
    (WORK / "state").mkdir(exist_ok=True)
    for f in (WORK / "state").glob("*"):
        f.unlink()
    eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"),
                            "--port", str(ENGINE), "--preset", "ultrafast", "--srt", f"artist-a={SRT_A}", "--srt", f"artist-b={SRT_B}",
                            "--srt-vj", f"vj-a={SRT_VJ}",
                            "--state-dir", str(WORK / "state"), "--portal-url", f"http://127.0.0.1:{PORTAL}"],
                           cwd=ROOT / "engine", env={**os.environ, "CLUB66_OPERATOR_TOKEN": "t", "CLUB66_SRT_PASSPHRASE": PASS,
                                                     "CLUB66_LINK_TOKEN": LINK},
                           stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
    procs.append(eng)
    E = f"http://127.0.0.1:{ENGINE}"
    st = wait(lambda: (s := get(E + "/state"))["access"]["portal"]["connected"] and s, 30)
    check("engine linked to the portal, per-artist codes on", st and st["access"]["mode"] == "per-artist codes")

    bad = encoder("c66-" + "0" * 32)
    time.sleep(5)
    s = get(E + "/state")
    check("wrong code refused", s["access"]["refused"].get("live/artist-a", 0) > 0 and s["sources"]["live/artist-a"]["video_age_s"] is None,
          s["access"]["refused"])
    bad.kill(); bad.wait()

    good = encoder(code1)
    s = wait(lambda: (x := get(E + "/state"))["sources"]["live/artist-a"]["video_age_s"] is not None and
             x["sources"]["live/artist-a"]["video_age_s"] < 1 and x, 20)
    check("the artist's own code is received", bool(s))
    check("input named after the connected artist", wait(lambda: get(E + "/state")["sources"]["live/artist-a"]["artist"] == "Test DJ", 8))
    gr = lambda: get(f"http://127.0.0.1:{PORTAL}/me/registrations/{rid}/live/status", {"Cookie": f"c66_s={session}"})
    g = wait(lambda: (x := gr())["receiving"] and x["level_db"] and x, 15)
    check("green room shows engine truth", g and g["connected"] and g["video"]["height"] == 360 and g["level_db"], g)
    urllib.request.urlopen(urllib.request.Request(E + "/command", method="POST", headers={"Authorization": "Bearer t",
        "Content-Type": "application/json"}, data=json.dumps({"op": "take_source", "source": "live/artist-a", "actor": "check",
        "idempotency_key": str(uuid.uuid4())}).encode()), timeout=3)
    check("green room shows on air", wait(lambda: gr()["on_air"], 8))

    # Guest VJ: picture only. The encoder sends sound too; it must never reach a sound bus.
    vjenc = encoder(stream_code(LINK, vj, 1), port=SRT_VJ)
    s = wait(lambda: (x := get(E + "/state"))["sources"]["live/vj-a"]["video_age_s"] is not None and
             x["sources"]["live/vj-a"]["video_age_s"] < 1 and x, 20)
    check("the VJ's own code is received on VJ A", bool(s))
    check("VJ input is picture only: sound dropped at ingest", s and s["sources"]["live/vj-a"]["audio_age_s"] is None,
          s and s["sources"]["live/vj-a"]["audio_age_s"])
    check("VJ input named after the VJ", wait(lambda: get(E + "/state")["sources"]["live/vj-a"]["artist"] == "Lumen", 8))
    r = command("take_source", "live/vj-a")
    check("a VJ input cannot be taken as sound and picture", not r.get("accepted") and "picture only" in r.get("reason", ""), r)
    r = command("select_audio", "live/vj-a")
    check("nor as the sound", not r.get("accepted"), r.get("reason"))
    take = command("select_video", "live/vj-a")
    check("VJ picture selection accepted", take.get("accepted") is True, take.get("reason", ""))
    e = wait(lambda: (x := get(E + "/state"))["visual_credit"] == "Lumen" and x, 6)
    check("VJ picture over the artist's sound, and the card credits the VJ",
          e and (e["engine"]["video_bus"], e["engine"]["audio_bus"]) == ("live/vj-a", "live/artist-a"), e and e["engine"]["video_bus"])
    vgr = lambda: get(f"http://127.0.0.1:{PORTAL}/me/registrations/{vj}/live/status", {"Cookie": f"c66_s={vj_session}"})

    # Keep the original first-on-air assertion: do not wait past a bad snapshot to make CI green.
    # On failure, record bounded, credential-free observations from both status surfaces.
    trace = []
    trace_start = time.monotonic()
    def portal_sample():
        x = vgr()
        trace.append({"elapsed_s": round(time.monotonic() - trace_start, 3),
                      **{k: x.get(k) for k in ("connected", "receiving", "on_air", "audio_ok", "video", "srt")}})
        return x
    def engine_sample(state):
        if not state:
            return None
        src = state.get("sources", {}).get("live/vj-a", {})
        eng_state = state.get("engine", {})
        return {"elapsed_s": round(time.monotonic() - trace_start, 3),
                "source": {k: src.get(k) for k in ("video_age_s", "audio_age_s", "video", "srt", "running", "restarts")},
                "video_bus": eng_state.get("video_bus"), "audio_bus": eng_state.get("audio_bus"),
                "output": eng_state.get("output"), "sender_exit": vjenc.poll()}
    g = wait(lambda: (x := portal_sample())["on_air"] and x, 8)
    vj_green_ok = g and g["receiving"] and not g["audio_ok"]
    check("VJ green room shows their picture on air", vj_green_ok, g)
    if not vj_green_ok:
        print("VJ_GREEN_TRACE initial_engine", json.dumps(engine_sample(e)), flush=True)
        print("VJ_GREEN_TRACE portal_before_failure", json.dumps(trace), flush=True)
        # Observe recovery or continued loss without changing the failed result.
        for _ in range(8):
            try:
                portal_sample()
                print("VJ_GREEN_TRACE paired", json.dumps({"portal": trace[-1],
                      "engine": engine_sample(get(E + "/state"))}), flush=True)
            except (OSError, ValueError) as exc:
                print("VJ_GREEN_TRACE observation_error", type(exc).__name__, flush=True)
            time.sleep(0.5)
    command("select_video", "live/artist-a")
    check("credit cleared when the artist's camera is back", wait(lambda: get(E + "/state")["visual_credit"] is None, 6))
    vjenc.kill(); vjenc.wait()

    check("a stale emergency command never runs", get(E + "/state")["engine"]["output"] == "on")
    # Independent emergency route: the portal's emergency page, no Master Control, no tunnel.
    form = urllib.parse.urlencode({"csrf": "x" * 20, "op": "stop_all_output"}).encode()
    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORTAL}/staff/emergency", data=form, method="POST",
        headers={"Cookie": f"c66_s={staff_session}; c66_csrf={'x' * 20}", "Content-Type": "application/x-www-form-urlencoded"}), timeout=5)
    t_sent = time.time()
    stopped = wait(lambda: get(E + "/state")["engine"]["output"] == "stopped_latched", 10)
    check("emergency stop from the portal reaches the engine", stopped, f"{time.time() - t_sent:.1f} s")
    em = wait(lambda: (x := get(f"http://127.0.0.1:{PORTAL}/staff/emergency/state", {"Cookie": f"c66_s={staff_session}"}))["last"]["acked_at"] and x, 8)
    check("and the engine confirms it on the emergency page", em and em["last"]["accepted"] and em["on_air"]["stopped"], em and em["last"])
    urllib.request.urlopen(urllib.request.Request(E + "/command", method="POST", headers={"Authorization": "Bearer t",
        "Content-Type": "application/json"}, data=json.dumps({"op": "resume", "actor": "check", "idempotency_key": str(uuid.uuid4())}).encode()), timeout=3)
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("UPDATE event_registration SET ingest_generation = 2 WHERE id = %s", (rid,))
    dropped = wait(lambda: get(E + "/state")["access"]["connected"].get("live/artist-a") is None, 15)
    check("new code withdraws the old one: connection dropped", bool(dropped))
    time.sleep(3)
    check("old code no longer received", (get(E + "/state")["sources"]["live/artist-a"]["video_age_s"] or 99) > 2)
    good.kill(); good.wait()

    portal.send_signal(signal.SIGTERM); portal.wait(10)
    check("engine notices the portal is down", wait(lambda: not get(E + "/state")["access"]["portal"]["connected"], 20))
    code2 = stream_code(LINK, rid, 2)
    again = encoder(code2)
    s = wait(lambda: (x := get(E + "/state"))["sources"]["live/artist-a"]["video_age_s"] is not None and
             x["sources"]["live/artist-a"]["video_age_s"] < 1 and x, 20)
    check("portal down: an allowed artist still connects", bool(s))
    again.kill()
    check("engine never fatal", eng.poll() is None)
    log = (WORK / "engine.log").read_text()
    check("codes never logged", code1 not in log and code2 not in log)
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
            p.wait(10)
    su(f"{PG}/pg_ctl -D {d}/data stop")
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
