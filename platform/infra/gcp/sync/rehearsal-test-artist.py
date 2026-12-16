"""Rehearsal only: the test artist of the never-published rehearsal event, on the portal server (run as root).

    python3 rehearsal-test-artist.py list                  live artists of events titled REHEARSAL* (no emails)
    python3 rehearsal-test-artist.py open <id-prefix> [input]
                     assign the input (default live/artist-a) and open the 2-hour connection test window, as the
                     staff "test" action does, but without emailing the artist; REHEARSAL events only
    python3 rehearsal-test-artist.py url <id-prefix>       the artist's SRT address on stdout: redirect it into a
                     chmod-600 file, never to a screen (it holds the ingest passphrase)

Secrets and the database URL are read from the running portal's own environment, never printed.
"""
import os
import subprocess
import sys

pid = subprocess.run(["systemctl", "show", "-p", "MainPID", "--value", "club66-sync"], capture_output=True, text=True).stdout.strip()
env = dict(x.split("=", 1) for x in open(f"/proc/{pid}/environ", "rb").read().decode().split("\0") if "=" in x)
sys.path.insert(0, "/opt/club66/platform/sync")
from club66_sync.live import INPUTS, stream_code  # noqa: E402
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

db_url = next(v for k, v in env.items() if k.endswith("DATABASE_URL"))
cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
with psycopg.connect(db_url, row_factory=dict_row, autocommit=True) as c:
    rows = c.execute("SELECT r.id::text AS id, r.stage_name, r.format, r.ingest_input, r.status, r.test_until, "
                     "r.ingest_generation, e.title FROM event_registration r JOIN event e ON e.id = r.event_id "
                     "WHERE e.title ILIKE 'REHEARSAL%%' AND r.ingest_input IS DISTINCT FROM 'x' ORDER BY e.title, r.stage_name").fetchall()
    if cmd == "list":
        for r in rows:
            print(f"{r['id'][:8]}  {r['title'][:32]:32s}  {r['stage_name'][:24]:24s}  {r['format']:10s}  "
                  f"input={r['ingest_input']}  status={r['status']}  test_until={r['test_until']}")
        sys.exit(0)
    match = [r for r in rows if r["id"].startswith(arg)] if arg else []
    if len(match) != 1:
        sys.exit(f"need exactly one rehearsal registration matching {arg!r} (found {len(match)})")
    r = match[0]
    if cmd == "open":
        inp = sys.argv[3] if len(sys.argv) > 3 else "live/artist-a"
        if inp not in INPUTS:
            sys.exit(f"unknown input {inp}")
        c.execute("UPDATE event_registration SET ingest_input = %s, test_until = now() + interval '2 hours' WHERE id = %s",
                  (inp, r["id"]))
        print(f"{r['stage_name']} ({r['id'][:8]}): {inp}, connection test open for 2 hours")
    elif cmd == "url":
        if not r["ingest_input"]:
            sys.exit("no input assigned: run open first")
        code = stream_code(env["SYNC_LINK_TOKEN"], r["id"], r["ingest_generation"])
        print(f"srt://{env['SYNC_ENGINE_HOST']}:{INPUTS[r['ingest_input']]}?streamid={code}"
              f"&passphrase={env['SYNC_SRT_PASSPHRASE']}&pbkeylen=16&latency=200000")
