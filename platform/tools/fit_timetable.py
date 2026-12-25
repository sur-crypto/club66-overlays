"""Fit the running order to the recorded sets' real lengths (Director, 17 Dec): every set plays in full.

Each set starts at the next half-minute mark after the previous set's file ends, with at least 15 s between them.
The first set keeps its start. A set's slot ends 3 s after its file ends (the clock never cuts a file), and the gap
up to the next set is an intermission slot (station:loop), written by this tool: viewers get the station screen
with NEXT SET and a countdown, and the intermission music (card test, 18 Dec: without that slot the gap showed only
the visual loops, with no card). After the last set it writes the end screen (station:end, "TWO YEARS · THANK YOU",
with Cori's closing line) for 10 minutes, and prints when output can stop. The public timetable leaves station slots
out. Running it again replaces the intermission and end slots it wrote before.

The portal's running-order panel works in whole minutes, so `apply` writes the times directly with the same history
entry the portal writes when staff move a slot (revision + 1, updated_by, history "moved", from). Nothing moves
that has started or is under a minute away. Pure Python; the servers are reached with gcloud (run where gcloud is
signed in: Cloud Shell or the Director's Mac).

  python3 fit_timetable.py plan  <event-slug> [--audible <set>=<seconds> ...]   read-only: lengths (ffprobe on the
                                                  engine) and the new times
  python3 fit_timetable.py apply <event-slug> [--audible ...]   the same, then writes the times in one transaction

--audible <set>=<seconds> times a set to its last audible second instead of its file length, when the file ends in
silence (Director, 18 Dec: rubnoise=3894.2, the last 35 s of the file are silent). The set's slot then ends 3 s after
that point and the intermission takes over: only silence is cut, never music.

Exit status: 0 done, 1 refused (a set without a loaded file, a started slot), 2 usage.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

MIN_GAP = timedelta(seconds=15)
TAIL = timedelta(seconds=3)
END_HOLD = timedelta(minutes=10)            # the red "TWO YEARS · THANK YOU" end screen after the last set                 # a set's slot ends this long after its file, then the intermission slot
STEP = 30                                   # seconds: starts on :00 or :30
MEDIA = "/var/lib/club66/media"
PROJECT, ZONE = "club66-broadcast-28540", "us-west1-b"


def next_mark(t: datetime) -> datetime:
    """The first :00 or :30 second mark at or after t."""
    s = math.ceil(t.timestamp() / STEP) * STEP
    return datetime.fromtimestamp(s, tz=timezone.utc)


def fit(slots: list[dict], seconds: dict[str, float]) -> list[dict]:
    """slots: planned music-lane file slots in order (id, source, starts_at, ends_at as aware datetimes).
    seconds: set name -> file length. Returns one row per slot: start, file_end, end (file_end + TAIL, whole
    seconds), next (the next set's start) and gap (the intermission slot to the next set, or None for the last)."""
    missing = [s["source"] for s in slots if s["source"][5:] not in seconds]
    if missing:
        raise ValueError("no loaded file for " + ", ".join(missing))
    rows, t = [], slots[0]["starts_at"] if slots else None
    for i, s in enumerate(slots):
        start = t
        file_end = start + timedelta(seconds=seconds[s["source"][5:]])
        end = datetime.fromtimestamp(math.ceil((file_end + TAIL).timestamp()), tz=timezone.utc)
        t = next_mark(file_end + MIN_GAP)
        last = i == len(slots) - 1
        rows.append({**s, "start": start, "file_end": file_end, "end": end, "next": t,
                     "gap": None if last else (end, t), "card_s": round((t - file_end).total_seconds())})
    return rows


def ssh(vm: str, cmd: str, stdin: str | None = None) -> str:
    r = subprocess.run(["gcloud", "compute", "ssh", vm, f"--zone={ZONE}", f"--project={PROJECT}", "--quiet",
                        f"--command={cmd}"], input=stdin, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{vm}: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'ssh failed'}")
    return r.stdout


SLOTS_SQL = """SELECT coalesce(json_agg(x ORDER BY x.starts_at), '[]') FROM (
  SELECT s.id, s.event_id, s.source, s.starts_at, s.ends_at, s.revision, coalesce(r.stage_name, s.title, s.source) AS name,
         (s.actual_start IS NOT NULL OR s.actual_end IS NOT NULL OR s.starts_at <= now() + interval '1 minute') AS locked
  FROM programme_slot s JOIN event e ON e.id = s.event_id LEFT JOIN event_registration r ON r.id = s.registration_id
  WHERE e.slug = :'slug' AND s.lane = 'music' AND s.status = 'planned' AND s.source LIKE 'file:%') x;
"""


def psql(sql: str, slug: str) -> str:
    return ssh("club66-sync", f"sudo -u postgres psql -d club66 -At -v ON_ERROR_STOP=1 -v slug='{slug}'", sql)


def lengths(names: list[str]) -> dict[str, float]:
    """name -> seconds, from the file the engine plays (its --file setting), by ffprobe on the engine server."""
    out = ssh("club66-engine", "sudo python3 -", stdin=(
        "import json,re,shlex,subprocess\n"
        "a=[l.split('=',1)[1].strip().strip(chr(34)) for l in open('/etc/club66/engine.env') if l.startswith('CLUB66_ENGINE_ARGS=')]\n"
        "t=shlex.split(a[-1]) if a else []\n"
        "f={t[i+1].split('=',1)[0]:t[i+1].split('=',1)[1] for i in range(len(t)-1) if t[i]=='--file'}\n"
        "d={}\n"
        "for n,p in f.items():\n"
        " r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',p],capture_output=True,text=True)\n"
        " d[n]=float(r.stdout.strip()) if r.stdout.strip() else None\n"
        "print(json.dumps(d))\n"))
    d = json.loads(out.strip().splitlines()[-1])
    return {n: v for n, v in d.items() if n in names and v}


def pt(t: datetime) -> str:
    return t.astimezone(timezone(timedelta(hours=-8))).strftime("%a %H:%M:%S")


def main(argv: list[str]) -> int:
    audible = {}
    rest = argv[3:]
    while rest:
        if len(rest) < 2 or rest[0] != "--audible" or not re.fullmatch(r"[a-z0-9-]{1,60}=\d+(\.\d+)?", rest[1]):
            print(__doc__); return 2
        k, v = rest[1].split("="); audible[k] = float(v); rest = rest[2:]
    if len(argv) < 3 or argv[1] not in ("plan", "apply") or not re.fullmatch(r"[a-z0-9-]{1,60}", argv[2]):
        print(__doc__); return 2
    cmd, slug = argv[1], argv[2]
    raw = json.loads(psql(SLOTS_SQL, slug).strip() or "[]")
    for s in raw:
        s["starts_at"] = datetime.fromisoformat(s["starts_at"]); s["ends_at"] = datetime.fromisoformat(s["ends_at"])
    if not raw:
        print("no planned file slots for", slug); return 1
    secs = lengths([s["source"][5:] for s in raw])
    for k, v in audible.items():
        if k not in secs or not 0 < v <= secs[k]:
            print(f"Refused: --audible {k}={v} (file length {secs.get(k)})"); return 1
        print(f"{k}: timed to its last audible second, {v:.1f} s of {secs[k]:.1f} s (silent tail cut)")
        secs[k] = v
    try:
        rows = fit(raw, secs)
    except ValueError as e:
        print("Refused:", e); return 1
    print(f"{'set':<20} {'now (PT)':<22} {'file length':>11}  {'new start (PT)':<16} {'file ends':<10} {'card':>5}")
    for r in rows:
        n = secs[r["source"][5:]]
        print(f"{r['name'][:20]:<20} {pt(r['starts_at'])[4:]}-{pt(r['ends_at'])[4:]:<9} {int(n // 3600)}:{int(n % 3600 // 60):02d}:{int(n % 60):02d}"
              f"{'':>4} {pt(r['start'])[4:]:<16} {pt(r['file_end'])[4:]:<10} {r['card_s']:>4}s")
    print(f"last set ends {pt(rows[-1]['end'])} PT; {sum(1 for r in rows if r['gap'])} intermission slot(s) between sets; "
          f"end screen until {pt(rows[-1]['end'] + END_HOLD)} PT, then output can stop")
    moved = [r for r in rows if (r["start"], r["end"]) != (r["starts_at"], r["ends_at"])]
    locked = [r["name"] for r in moved if r["locked"]]
    if locked:
        print("Refused: started or under a minute away:", ", ".join(locked)); return 1
    if cmd == "plan":
        print(f"{len(moved)} slot(s) would move."); return 0
    entry = {"at": datetime.now(timezone.utc).isoformat(), "by": "engineering:fit_timetable", "via": "fit_timetable",
             "why": "Director 17 Dec: every set in full; next half-minute, 15 s card minimum", "what": "moved"}
    # The slots may not overlap (exclusion constraint), so the moved ones are first parked far ahead, one second
    # each, then placed; all in one transaction that stops if any slot changed since it was read.
    ev = rows[0]["event_id"]
    body = [f"UPDATE programme_slot SET status='cancelled', revision=revision+1, updated_at=now() WHERE event_id='{ev}' "
            "AND lane='music' AND status='planned' AND source IN ('station:loop', 'station:end') AND updated_by='engineering:fit_timetable' "
            "AND actual_start IS NULL;"]           # this tool's own intermission slots from an earlier run
    for k, r in enumerate(moved):
        body.append(f"UPDATE programme_slot SET starts_at=timestamptz '2100-01-01 00:00:00+00' + interval '{2 * k} seconds', "
                    f"ends_at=timestamptz '2100-01-01 00:00:01+00' + interval '{2 * k} seconds' WHERE id='{r['id']}' "
                    f"AND revision={int(r['revision'])} AND status='planned' AND actual_start IS NULL; "
                    f"IF NOT FOUND THEN RAISE EXCEPTION 'slot {r['id']} changed since it was read'; END IF;")
    for r in moved:
        h = json.dumps([{**entry, "from": [r["starts_at"].isoformat(), r["ends_at"].isoformat()]}]).replace("'", "''")
        body.append(f"UPDATE programme_slot SET starts_at='{r['start'].isoformat()}', ends_at='{r['end'].isoformat()}', "
                    f"revision=revision+1, updated_by='engineering:fit_timetable', updated_at=now(), "
                    f"history=history||'{h}'::jsonb WHERE id='{r['id']}';")
    gh = json.dumps([{**entry, "what": "created", "why": "intermission between sets (NEXT SET card and music)"}]).replace("'", "''")
    for r in rows:
        if r["gap"]:
            body.append("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by, history) "
                        f"VALUES ('{ev}', 'music', '{r['gap'][0].isoformat()}', '{r['gap'][1].isoformat()}', 'station:loop', "
                        f"'Intermission', 'engineering:fit_timetable', '{gh}'::jsonb);")
    eh = json.dumps([{**entry, "what": "created", "why": "end screen after the last set (Director, 18 Dec)"}]).replace("'", "''")
    body.append("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by, history) "
                f"VALUES ('{ev}', 'music', '{rows[-1]['end'].isoformat()}', '{(rows[-1]['end'] + END_HOLD).isoformat()}', "
                f"'station:end', 'Thank you', 'engineering:fit_timetable', '{eh}'::jsonb);")
    sql = ["BEGIN;", "DO $fit$ BEGIN", *body, "END $fit$;", "COMMIT;"]
    try:
        psql("\n".join(sql) + "\n", slug)
    except RuntimeError as e:
        print("Refused, nothing changed:", e); return 1
    print(f"{len(moved)} slot(s) moved; {sum(1 for r in rows if r['gap'])} intermission slot(s) written."); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
