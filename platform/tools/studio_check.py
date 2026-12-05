"""Event Studio graphics and public station state, end to end (experience addendum EX-02, EX-03, EX-07, EX-09).

    python3 platform/tools/studio_check.py /tmp/c66-studio-check

Throwaway PostgreSQL + portal + engine (linked, recording to a file). Checks:
- an approved graphics package for the current event reaches the engine, which applies it to the artist card
  without restarting and without touching the sound;
- a corrected revision, approved, replaces it live; an unapproved one never reaches air;
- the public station state is not 'live' for a file recording (not a public output), and drafts never appear;
- with the portal down, a restarted engine restores the last approved package from its cache.
"""
import json, os, subprocess, sys, tempfile, time, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve()
WORK.mkdir(parents=True, exist_ok=True)
PG = "/usr/lib/postgresql/16/bin"
LINK = "studio-check-link"
PORTAL, ENGINE = 8098, 8723
P, E = f"http://127.0.0.1:{PORTAL}", f"http://127.0.0.1:{ENGINE}"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def get(url):
    return json.loads(urllib.request.urlopen(url, timeout=3).read())


def wait(fn, timeout, step=0.4):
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


def cmd(op, source=None, value=None):
    req = urllib.request.Request(E + "/command", method="POST", data=json.dumps(
        {"op": op, "source": source, "value": value, "actor": "check", "idempotency_key": str(uuid.uuid4())}).encode(),
        headers={"Authorization": "Bearer t", "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=3).read())


if not (WORK / "a.mp4").exists():
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x204060:s=640x360:r=30:d=120", "-f", "lavfi",
                    "-i", "sine=frequency=440:sample_rate=48000:duration=120", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(WORK / "a.mp4")], check=True)
d = Path(tempfile.mkdtemp(prefix="c66studio"))
subprocess.run(["chown", "postgres", str(d)], check=True)
su = lambda c: subprocess.run(["su", "postgres", "-c", c], check=True, capture_output=True, text=True)
su(f"{PG}/initdb -D {d}/data -A trust")
su(f"{PG}/pg_ctl -D {d}/data -o '-k {d} -p 5499 -c listen_addresses=' -l {d}/log -w start")
for f in [ROOT / "db" / "schema.sql", *sorted((ROOT / "db").glob("0*.sql"))]:
    (d / f.name).write_bytes(f.read_bytes()); subprocess.run(["chown", "postgres", str(d / f.name)], check=True)
    su(f"psql -h {d} -p 5499 -v ON_ERROR_STOP=1 -q -f {d}/{f.name} postgres")
DSN = f"host={d} port=5499 user=postgres dbname=postgres"
import psycopg  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402


def sql(q, *a):
    with psycopg.connect(DSN, autocommit=True) as c:
        cur = c.execute(q, a)
        return cur.fetchall() if cur.description else None


ev = sql("UPDATE event SET starts_at = now() - interval '10 minutes', ends_at = now() + interval '2 hours', series = 'Friday Sessions', "
         "edition = 2, public_slug = 'two-years' RETURNING id")[0][0]
pkg = sql("INSERT INTO graphics_package (name) VALUES ('Two Years') RETURNING id")[0][0]
sql("INSERT INTO graphics_revision (package_id, revision, spec, created_by, approved_by, approved_at) VALUES (%s, 1, %s, 'check', 'check', now())",
    pkg, Jsonb({"card_label": "On air", "sub_line": "Club66 · {series} · {edition}", "accent": "red", "auto_card_s": 15, "intermission": "Back soon"}))
sql("UPDATE event SET graphics_package_id = %s, graphics_revision = 1 WHERE id = %s", pkg, ev)

(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()


def portal():
    return subprocess.Popen([sys.executable, "-m", "uvicorn", "--factory", "club66_sync.app:app_from_env", "--port", str(PORTAL)],
                            cwd=ROOT / "sync", env={**os.environ, "SYNC_DATABASE_URL": DSN, "SYNC_OUTBOX": str(WORK / "outbox"),
                                                    "SYNC_BASE_URL": P, "SYNC_STAFF_EMAILS": "s@example.com", "SYNC_LINK_TOKEN": LINK,
                                                    "SYNC_CHECK_INTERVAL_S": "0", "SYNC_PUBLISH_INTERVAL_S": "0"},
                            stdout=open(WORK / "portal.log", "a"), stderr=subprocess.STDOUT)


def engine(log):
    return subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / f"{log}.flv"),
                             "--port", str(ENGINE), "--preset", "ultrafast", "--state-dir", str(WORK / "state"),
                             "--file", f"a={WORK / 'a.mp4'}", "--portal-url", P],
                            cwd=ROOT / "engine", env={**os.environ, "CLUB66_OPERATOR_TOKEN": "t", "CLUB66_LINK_TOKEN": LINK},
                            stdout=open(WORK / f"{log}.log", "w"), stderr=subprocess.STDOUT)


procs = [portal()]
try:
    eng = engine("engine1"); procs.append(eng)
    wait(lambda: get(E + "/state")["access"]["portal"]["connected"], 40)
    st = wait(lambda: (g := get(E + "/state")["event_graphics"])["package"] is None and g, 6)
    check("draft event: the engine keeps the station default", st and st["card_label"] == "Now playing", st and st["card_label"])
    sql("UPDATE event SET publish_state = 'approved', approved_by = 'check', approved_at = now() WHERE id = %s", ev)
    g = wait(lambda: (x := get(E + "/state")["event_graphics"])["package"] and x, 10)
    check("approved package reaches the engine", g and g["card_label"] == "On air" and g["card_sub"] == "Club66 · Friday Sessions · No. 2",
          g and (g["card_label"], g["card_sub"]))
    cmd("set_artist", "file:a", "Kerri Chandler")
    cmd("take_source", "file:a")
    time.sleep(2)
    before = get(E + "/state")
    # Correction: revision 2 saved (not approved) must not reach air; approved, it replaces revision 1 live.
    sql("INSERT INTO graphics_revision (package_id, revision, spec, created_by) VALUES (%s, 2, %s, 'check')",
        pkg, Jsonb({"card_label": "Live", "sub_line": "Club66 · {series} · Two years", "accent": "red", "auto_card_s": 15, "intermission": "Back soon"}))
    sql("UPDATE event SET graphics_revision = 2 WHERE id = %s", ev)
    time.sleep(5)
    check("an unapproved revision never reaches air", get(E + "/state")["event_graphics"]["card_label"] == "On air")
    sql("UPDATE graphics_revision SET approved_by = 'check', approved_at = now() WHERE package_id = %s AND revision = 2", pkg)
    g = wait(lambda: (x := get(E + "/state")["event_graphics"])["card_label"] == "Live" and x, 10)
    check("approved correction applied live", g and g["card_sub"] == "Club66 · Friday Sessions · Two years", g and g["card_sub"])
    after = get(E + "/state")
    check("no restart, sound and picture untouched", eng.poll() is None and
          (after["engine"]["audio_bus"], after["engine"]["video_bus"]) == (before["engine"]["audio_bus"], before["engine"]["video_bus"]) == ("file:a", "file:a")
          and "restart" not in (WORK / "engine1.log").read_text().lower(), (after["engine"]["audio_bus"], after["engine"]["video_bus"]))
    check("change recorded for Master Control", any("package" in r["what"] for r in after["event_graphics"]["recent"]))
    pub = get(P + "/public/v1/station")
    check("draft event never public; file recording is not 'live'", pub["event"] is None and pub["live"] is False, pub["state"])
    sql("UPDATE event SET publish_state = 'published', published_at = now() WHERE id = %s", ev)
    pub = wait(lambda: (x := get(P + "/public/v1/station"))["event"] and x, 5)
    check("published: event visible, still not 'live' without a public output", pub and pub["event"]["slug"] == "two-years"
          and pub["state"] in ("starting", "interrupted") and not pub["live"], pub and pub["state"])
    # Partner credit in the sponsor layer (Partner Marks PM-02, PM-04): authorised for this destination only.
    sp = sql("INSERT INTO sponsor (name, category, accessible_name) VALUES ('adsurdam', 'fashion', 'adsurdam +S') RETURNING id")[0][0]
    cp = sql("INSERT INTO campaign (sponsor_id, tier, starts_on, ends_on, disclosure_copy, lifecycle, status, approved_by, approved_at) "
             "VALUES (%s, 'cultural', current_date - 1, current_date + 30, 'Visual programme supported by', 'approved', 'approved', 'check', now()) "
             "RETURNING id", sp)[0][0]
    pl = str(sql("INSERT INTO placement (campaign_id, type, surface, disclosure_text, destinations, enabled, verified_by, verified_at) "
                 "VALUES (%s, 'credit', 'broadcast', 'Visual programme supported by', '{mixcloud}', true, 'check', now()) RETURNING id", cp)[0][0])
    time.sleep(5)
    check("not permitted on this destination: no credit", get(E + "/state")["sponsor"]["on"] is None)
    sql("UPDATE placement SET destinations = '{recording}' WHERE id = %s", pl)
    on = wait(lambda: get(E + "/state")["sponsor"]["on"] == pl, 10)
    e = get(E + "/state")["engine"]
    check("authorised credit goes on air, sound and picture untouched", on and (e["audio_bus"], e["video_bus"]) == ("file:a", "file:a"))
    post = lambda path: urllib.request.urlopen(urllib.request.Request(E + path, method="POST", data=b"{}", headers={"Authorization": "Bearer t"}), timeout=3)
    time.sleep(5)                                  # one engine report (every 2 s) must see it on
    post("/sponsor/suppress")
    off = wait(lambda: get(E + "/state")["sponsor"]["on"] is None, 5)
    time.sleep(4)
    check("one-action suppress, latched", off and get(E + "/state")["sponsor"]["on"] is None and get(E + "/state")["sponsor"]["suppressed"])
    post("/sponsor/resume")
    check("resume puts it back", wait(lambda: get(E + "/state")["sponsor"]["on"] == pl, 5))
    time.sleep(5)
    cmd("stop_all_output")
    stopped = wait(lambda: get(E + "/state")["sponsor"]["on"] is None, 5)
    check("emergency stop removes the credit", stopped)
    urllib.request.urlopen(urllib.request.Request(E + "/command", method="POST", data=json.dumps(
        {"op": "resume", "actor": "check", "authorized": True, "idempotency_key": str(uuid.uuid4())}).encode(),
        headers={"Authorization": "Bearer t", "Content-Type": "application/json"}), timeout=3)
    wait(lambda: get(E + "/state")["engine"]["output"] == "on", 5)
    sql("UPDATE campaign SET lifecycle = 'revoked' WHERE id = %s", cp)
    time.sleep(1)
    gone = wait(lambda: get(E + "/state")["sponsor"]["authorised"] is None and get(E + "/state")["sponsor"]["on"] is None, 10)
    check("revoked campaign: off within one report", gone)
    time.sleep(3)
    dl = sql("SELECT count(*), bool_and(off_at IS NOT NULL), sum(extract(epoch FROM off_at - on_at)) FROM delivery_log WHERE placement_id = %s", pl)[0]
    check("delivery log: each on-air period recorded and closed", dl[0] >= 2 and dl[1] and float(dl[2]) > 1, dl)
    # Portal outage + engine restart: the cached approved package carries on.
    procs[0].terminate(); procs[0].wait(10)
    urllib.request.urlopen(urllib.request.Request(E + "/shutdown", method="POST", data=b"{}", headers={"Authorization": "Bearer t"}), timeout=3)
    eng.wait(30)
    eng = engine("engine2"); procs.append(eng)
    g = wait(lambda: (x := get(E + "/state")["event_graphics"])["package"] and x, 20)
    check("portal down, engine restarted: package restored from cache", g and g["card_label"] == "Live", g and g["recent"][:1])
    check("engine never fatal", eng.poll() is None)
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
            p.wait(10)
    su(f"{PG}/pg_ctl -D {d}/data stop")
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
