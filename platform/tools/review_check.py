"""Acquired-visuals review through the portal, end to end: real portal + real engine, linked.

    python3 platform/tools/review_check.py /tmp/c66-review-check

The engine's library holds one acquired clip awaiting review (a copy of a CLUB66 clip with acquisition
provenance). Checks: the portal's review page lists it with a preview the engine sent on request; a staff
approval travels to the engine, which applies it (recorded as from the portal) and confirms; the clip then
plays; a withdrawal takes it off again.
"""
import hashlib, json, os, secrets, shutil, subprocess, sys, tempfile, time, urllib.parse, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve()
WORK.mkdir(parents=True, exist_ok=True)
PG = "/usr/lib/postgresql/16/bin"
LINK = "review-check-link"
PORTAL, ENGINE = 8099, 8734
P, E = f"http://127.0.0.1:{PORTAL}", f"http://127.0.0.1:{ENGINE}"
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def wait(fn, timeout, step=0.5):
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


# ---------------------------------------------------------------- library with one acquired clip
V = WORK / "visuals"
shutil.rmtree(V, ignore_errors=True)
shutil.copytree(ROOT / "engine" / "assets" / "visuals", V)
(V / "blacklist.json").unlink(missing_ok=True)     # this check exercises review and admission, not which clips may air
(V / "previews").mkdir(exist_ok=True)
doc = json.loads((V / "library.json").read_text())
src = doc["assets"]["c66-tide"]
shutil.copy(V / src["file"], V / "clips" / "nebmotion-retro-wave.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(V / "clips" / "nebmotion-retro-wave.mp4"), "-frames:v", "1",
                "-vf", "scale=320:-2", str(V / "previews" / "nebmotion-retro-wave.jpg")], check=True)
doc["assets"]["nebmotion-retro-wave"] = {**src, "file": "clips/nebmotion-retro-wave.mp4", "title": "Retro Wave", "creator": "Neb Motion",
                                         "credit": "Visuals: Neb Motion", "approved": False,
                                         "provenance": {"source": "nebmotion", "item": "80s-retro-sunsets-vol-1", "approval": "awaiting review"}}
doc["collections"]["acquired"] = {"label": "Acquired", "items": ["nebmotion-retro-wave"], "shuffle": False}
doc["programme"]["dwell_s"] = 5
(V / "library.json").write_text(json.dumps(doc, indent=2))

# ---------------------------------------------------------------- database, portal, engine
d = Path(tempfile.mkdtemp(prefix="c66review"))
subprocess.run(["chown", "postgres", str(d)], check=True)
su = lambda c: subprocess.run(["su", "postgres", "-c", c], check=True, capture_output=True, text=True)
su(f"{PG}/initdb -D {d}/data -A trust")
su(f"{PG}/pg_ctl -D {d}/data -o '-k {d} -p 5496 -c listen_addresses=' -l {d}/log -w start")
for f in [ROOT / "db" / "schema.sql", *sorted((ROOT / "db").glob("0*.sql"))]:
    (d / f.name).write_bytes(f.read_bytes()); subprocess.run(["chown", "postgres", str(d / f.name)], check=True)
    su(f"psql -h {d} -p 5496 -v ON_ERROR_STOP=1 -q -f {d}/{f.name} postgres")
DSN = f"host={d} port=5496 user=postgres dbname=postgres"
import psycopg  # noqa: E402
staff_session = secrets.token_urlsafe(24)
with psycopg.connect(DSN, autocommit=True) as c:
    c.execute("INSERT INTO web_session (token_hash, kind, email, expires_at) VALUES (%s, 'staff', 'staff@example.com', now() + interval '1 hour')",
              (hashlib.sha256(staff_session.encode()).digest(),))
cookie = {"Cookie": f"c66_s={staff_session}; c66_csrf={'x' * 20}"}
(WORK / "state").mkdir(exist_ok=True)
for f in (WORK / "state").glob("*"):
    f.unlink()
procs = []
try:
    procs.append(subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "--factory", "club66_sync.app:app_from_env", "--port", str(PORTAL)], cwd=ROOT / "sync",
        env={**os.environ, "SYNC_DATABASE_URL": DSN, "SYNC_OUTBOX": str(WORK / "outbox"), "SYNC_BASE_URL": P, "SYNC_INSECURE_COOKIES": "1",
             "SYNC_STAFF_EMAILS": "staff@example.com", "SYNC_LINK_TOKEN": LINK, "SYNC_CHECK_INTERVAL_S": "0", "SYNC_PUBLISH_INTERVAL_S": "0",
             "SYNC_REMINDER_INTERVAL_S": "0"},
        stdout=open(WORK / "portal.log", "w"), stderr=subprocess.STDOUT))
    eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"), "--port", str(ENGINE),
                            "--preset", "ultrafast", "--state-dir", str(WORK / "state"), "--visuals", str(V / "library.json"), "--portal-url", P],
                           cwd=ROOT / "engine", env={**os.environ, "CLUB66_OPERATOR_TOKEN": "t", "CLUB66_LINK_TOKEN": LINK},
                           stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
    procs.append(eng)
    page = lambda: urllib.request.urlopen(urllib.request.Request(P + "/staff/visuals", headers=cookie), timeout=5).read().decode()
    listed = wait(lambda: "Retro Wave" in page() and "/staff/visuals/preview/nebmotion-retro-wave.jpg" in page(), 40)
    check("portal lists the acquired clip with a preview the engine sent on request", listed)
    img = urllib.request.urlopen(urllib.request.Request(P + "/staff/visuals/preview/nebmotion-retro-wave.jpg", headers=cookie), timeout=5).read()
    check("preview is a JPEG still (not the clip)", img[:3] == b"\xff\xd8\xff" and len(img) < 200_000, len(img))

    def decide(decision):
        body = urllib.parse.urlencode({"csrf": "x" * 20, "asset": "nebmotion-retro-wave", "decision": decision}).encode()
        urllib.request.urlopen(urllib.request.Request(P + "/staff/visuals", data=body, method="POST",
                                                      headers={**cookie, "Content-Type": "application/x-www-form-urlencoded"}), timeout=5)
    t0 = time.time()
    decide("approve")
    lib = lambda: json.loads((V / "library.json").read_text())["assets"]["nebmotion-retro-wave"]
    applied = wait(lambda: lib()["approved"], 15)
    check("staff approval reaches the engine and is applied", applied, f"{time.time() - t0:.1f} s")
    check("recorded as the staff member, through the portal", "staff@example.com (portal)" in lib()["provenance"]["approval"],
          lib()["provenance"]["approval"])
    check("engine confirms: the portal stops resending", wait(lambda: "waiting for the engine to confirm" not in page() and "Approved" in page(), 15))
    req = lambda op, value=None, source=None: urllib.request.urlopen(urllib.request.Request(E + "/command", method="POST", data=json.dumps(
        {"op": op, "value": value, "source": source, "actor": "check", "idempotency_key": str(uuid.uuid4())}).encode(),
        headers={"Authorization": "Bearer t", "Content-Type": "application/json"}), timeout=5)
    req("visual_collection", "acquired"); req("visual_mode", "curated")
    played = wait(lambda: (json.loads(urllib.request.urlopen(E + "/state", timeout=3).read())["visuals"]["current"] or {}).get("id")
                  == "nebmotion-retro-wave", 20)
    check("the approved clip plays", played)
    decide("reject")
    off = wait(lambda: (json.loads(urllib.request.urlopen(E + "/state", timeout=3).read())["visuals"]["current"] or {}).get("id")
               not in (None, "nebmotion-retro-wave"), 25)
    check("withdrawing it takes it off air", off)
    check("engine never fatal", eng.poll() is None)
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate(); p.wait(10)
    su(f"{PG}/pg_ctl -D {d}/data stop")
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
