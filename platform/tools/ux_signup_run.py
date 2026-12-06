"""Runs a browser test against a throwaway portal with a staff session:
    python3 platform/tools/ux_signup_run.py <out dir> [script.cjs (default ux_signup.cjs)]
The script gets: <portal url> <out dir> <staff session cookie> <database dsn>."""
import hashlib, os, secrets, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
ROOT = Path('/home/user/club66-overlays/platform'); PG = "/usr/lib/postgresql/16/bin"
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
d = Path(tempfile.mkdtemp(prefix="c66ux")); subprocess.run(["chown", "postgres", str(d)], check=True)
su = lambda c: subprocess.run(["su", "postgres", "-c", c], check=True, capture_output=True, text=True)
su(f"{PG}/initdb -D {d}/data -A trust"); su(f"{PG}/pg_ctl -D {d}/data -o '-k {d} -p 5495 -c listen_addresses=' -l {d}/log -w start")
for f in [ROOT / "db" / "schema.sql", *sorted((ROOT / "db").glob("0*.sql"))]:
    (d / f.name).write_bytes(f.read_bytes()); subprocess.run(["chown", "postgres", str(d / f.name)], check=True)
    su(f"psql -h {d} -p 5495 -v ON_ERROR_STOP=1 -q -f {d}/{f.name} postgres")
su(f"psql -h {d} -p 5495 -q -c \"UPDATE event SET reply_by = now() + interval '3 days'\" postgres")
DSN = f"host={d} port=5495 user=postgres dbname=postgres"
SCRIPT = sys.argv[2] if len(sys.argv) > 2 else "ux_signup.cjs"
staff = secrets.token_urlsafe(24)
su(f"psql -h {d} -p 5495 -q -c \"INSERT INTO web_session (token_hash, kind, email, expires_at) VALUES "
   f"(decode('{hashlib.sha256(staff.encode()).hexdigest()}', 'hex'), 'staff', 's@example.com', now() + interval '1 hour')\" postgres")
p = subprocess.Popen([sys.executable, "-m", "uvicorn", "--factory", "club66_sync.app:app_from_env", "--port", "8100"], cwd=ROOT / "sync",
    env={**os.environ, "SYNC_DATABASE_URL": DSN, "SYNC_OUTBOX": str(OUT / "outbox"), "SYNC_BASE_URL": "http://127.0.0.1:8100",
         "SYNC_STAFF_EMAILS": "s@example.com", "SYNC_INSECURE_COOKIES": "1", "SYNC_CHECK_INTERVAL_S": "0", "SYNC_PUBLISH_INTERVAL_S": "0",
         "SYNC_REMINDER_INTERVAL_S": "0"}, stdout=open(OUT / "portal.log", "w"), stderr=subprocess.STDOUT)
try:
    for _ in range(40):
        try: urllib.request.urlopen("http://127.0.0.1:8100/healthz", timeout=2); break
        except Exception: time.sleep(0.5)
    r = subprocess.run(["node", str(ROOT / "tools" / SCRIPT), "http://127.0.0.1:8100", str(OUT), staff, DSN], capture_output=True, text=True, timeout=180)
    print(r.stdout, r.stderr[-2000:])
finally:
    p.terminate(); p.wait(10); su(f"{PG}/pg_ctl -D {d}/data stop")
