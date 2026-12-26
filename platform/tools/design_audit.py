"""Design audit capture (Design Direction addendum 04, 08, 10 D-02/D-05): every built route, in its real states,
at phone and desktop sizes, with automated accessibility checks.

    python3 platform/tools/design_audit.py <work dir> <axe.min.js> [out dir]
    (AUDIT_ONLY=id,id re-captures only those routes; AUDIT_INTERACT=1 also runs the interaction checks)

Starts a throwaway PostgreSQL, the Artist Sync portal and the engine (linked), loads representative fixtures
(varied genres, long and non-Latin names, unusual set lengths, two VJs, every booking state), signs in as a
musician, a VJ and staff, then runs tools/design_audit_shots.cjs over the route list. Writes results.json,
JPEG screenshots and report.md to the out dir (default platform/docs/design-audit). Never uses real credentials.
"""
import collections, hashlib, json, os, secrets, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve()
AXE = Path(sys.argv[2]).resolve()
OUT = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else ROOT / "docs" / "design-audit"
WORK.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
PG = "/usr/lib/postgresql/16/bin"
LINK = "design-audit-link"
PORTAL, ENGINE = 8097, 8722
P, E = f"http://127.0.0.1:{PORTAL}", f"http://127.0.0.1:{ENGINE}"
PHONE, LAPTOP, DESK = (390, 844), (1280, 800), (1920, 1080)
SHORT = (1280, 680)          # a 1280 x 800 laptop in Safari with its toolbar and tabs (desktop review, 26 Dec)
SMALL, LARGEPHONE, TABLET, WIDE = (375, 667), (430, 932), (768, 1024), (1440, 900)

for name, colour, hz in (("a", "0x203040", 440), ("b", "0x402030", 550)):
    if not (WORK / f"{name}.mp4").exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s=1280x720:r=30:d=120", "-f", "lavfi",
                        "-i", f"sine=frequency={hz}:sample_rate=48000:duration=120", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(WORK / f"{name}.mp4")], check=True)

d = Path(tempfile.mkdtemp(prefix="c66audit"))
subprocess.run(["chown", "postgres", str(d)], check=True)
su = lambda c: subprocess.run(["su", "postgres", "-c", c], check=True, capture_output=True, text=True)
su(f"{PG}/initdb -D {d}/data -A trust")
su(f"{PG}/pg_ctl -D {d}/data -o '-k {d} -p 5498 -c listen_addresses=' -l {d}/log -w start")
for f in [ROOT / "db" / "schema.sql", *sorted((ROOT / "db").glob("0*.sql"))]:
    (d / f.name).write_bytes(f.read_bytes()); subprocess.run(["chown", "postgres", str(d / f.name)], check=True)
    su(f"psql -h {d} -p 5498 -v ON_ERROR_STOP=1 -q -f {d}/{f.name} postgres")
DSN = f"host={d} port=5498 user=postgres dbname=postgres"
import psycopg  # noqa: E402

S = {}   # session cookies
with psycopg.connect(DSN, autocommit=True) as c:
    # The show is always five days ahead of the audit run (signups close in three, files due in four), so every capture
    # shows an upcoming show: with the seed's fixed date, runs after 18 Dec captured post-show states (UX review, 20 Dec).
    ev, show_at = c.execute(
        # Deadlines as the portal stores them, the end of a day in Pacific time (round-13 review: "end of day Pacific"
        # beside a mid-afternoon time): signups close two days before the show's Pacific date, files are due the day before.
        "UPDATE event SET starts_at = date_trunc('day', now()) + interval '5 days 3 hours', "
        "reply_by = ((((date_trunc('day', now()) + interval '5 days 3 hours') AT TIME ZONE 'America/Los_Angeles')::date - 2) + time '23:59:59') AT TIME ZONE 'America/Los_Angeles', "
        "recordings_due = ((((date_trunc('day', now()) + interval '5 days 3 hours') AT TIME ZONE 'America/Los_Angeles')::date - 1) + time '23:59:59') AT TIME ZONE 'America/Los_Angeles', "
        "series = 'Friday Sessions', edition = 1, "
        "publish_state = 'published', approved_at = now(), public_slug = 'two-years', "
        "description = 'Two years of CLUB66: music and moving image, live.' WHERE slug = '2026-12-18' RETURNING id, starts_at").fetchone()
    nov = c.execute("INSERT INTO event (slug, title, starts_at, reply_by, recordings_due, registration_open) VALUES "
                    "('2026-11-20', 'CLUB66 Sessions', '2026-11-21 03:00+00', '2026-11-11 07:59:59+00', '2026-11-16 07:59:59+00', false) RETURNING id   -- end of the Pacific day, as the app stores it").fetchone()[0]
    # November's live sets, cut from its archive recording (round-12 review: Publishing's list of cut sets was never
    # captured). One artist allowed keeping and publishing, one only keeping; a third file matches no signup.
    for email, name, fmt, at, publish in (("mira@example.com", "Mira Okafor", "live_audio_set", "03:00", True),
                                          ("theo@example.com", "Theo Brandt", "live_av_set", "04:00", False)):
        c.execute("INSERT INTO event_registration (event_id, email, stage_name, format, requested_minutes, status, city, timezone, "
                  "verified_at, slot_starts_at, live_archive_ok, live_publish_ok, live_permissions_at) VALUES "
                  "(%s,%s,%s,%s,60,'confirmed','Lagos','Africa/Lagos',now(),%s,true,%s,now())",
                  (nov, email, name, fmt, f"2026-11-21 {at}+00", publish))
    for n, (slug, mb) in enumerate((("mira-okafor", 84), ("theo-brandt", 79), ("guest-b2b", 31)), 1):
        for ext in ("m4a", "mp4"):                     # the list offers the sound files only
            f = WORK / "store" / "gs:" / "audit-archive" / "sets" / f"programme-20261121-025500-{n:02d}-{slug}.{ext}"
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "wb") as fh:
                fh.truncate(mb * 1_000_000)               # its size, without the bytes
    show = f"timestamptz '{show_at.isoformat()}'"
    # A graphics package, so Event Studio's Graphics tab is captured with its revisions (round-11 review: no capture of
    # the revision list or Approve): r1 approved and chosen, r2 saved and waiting for approval.
    pkg = c.execute("INSERT INTO graphics_package (name, kind) VALUES ('TWO YEARS', 'bespoke') RETURNING id").fetchone()[0]
    for rev, sub, ok in ((1, "Club66 · {series} · {edition} · {date}", True), (2, "{title} · Club66 · {date}", False)):
        c.execute("INSERT INTO graphics_revision (package_id, revision, spec, created_by, approved_by, approved_at) VALUES "
                  "(%s,%s,%s,'producer@example.com',%s," + ("now()" if ok else "NULL") + ")",
                  (pkg, rev, json.dumps({"card_label": "Now playing", "sub_line": sub, "accent": "red", "intermission": "Next set loading",
                                         "auto_card_s": 20, "auto_card_every_s": 0, "upnext_window_s": 300, "upnext_every_s": 240}),
                   "producer@example.com" if ok else None))
    c.execute("UPDATE event SET graphics_package_id = %s, graphics_revision = 2 WHERE id = %s", (pkg, ev))
    regs = [  # email, name, format, minutes, status, offset min, input, genres, extra
        ("kerri@example.com", "Kerri Chandler", "live_av_set", 60, "confirmed", 0, "live/artist-a", ["deep house", "garage"], {"visuals": "own_vj", "vj_name": "Lumen", "vj_email": "lumen@example.com"}),
        ("aisha@example.com", "Aïsha Devi", "live_audio_set", 60, "confirmed", 60, "live/artist-b", ["experimental", "trance"], {}),
        ("ensemble@example.com", "Ensemble Nocturne für Elektronische Klangforschung und Raumklang", "prerecorded_mix", 95, "confirmed", 120, None, ["ambient", "drone"], {}),
        ("takuya@example.com", "黒田卓也", "original_productions", 25, "registered", None, None, ["jazz", "broken beat"], {}),
        ("reka@example.com", "Каменная Река", "cleared_av_performance", 45, "waitlist", None, None, ["techno"], {}),
        ("newcomer@example.com", "DJ Pending", "live_audio_set", 60, "pending_verification", None, None, [], {}),
        ("lumen@example.com", "Lumen", "vj_live", 90, "confirmed", 0, "live/vj-a", ["generative", "monochrome"],
         {"reel_link": "https://vimeo.com/example", "visual_tools": "TouchDesigner, analogue feedback"}),
        ("ojo@example.com", "Studio Ojo de Agua", "vj_collection", 90, "confirmed", 90, None, ["film grain", "water"],
         {"reel_link": "https://example.org/reel", "visual_tools": "16 mm, Resolume"}),
    ]
    ids = {}
    for email, name, fmt, mins, status, off, inp, genres, extra in regs:
        cols = dict(event_id=ev, email=email, stage_name=name, format=fmt, requested_minutes=mins, status=status,
                    ingest_input=inp, genres=genres, city="Berlin", timezone="Europe/Berlin", **extra)
        keys = list(cols)
        sql = (f"INSERT INTO event_registration ({', '.join(keys)}, verified_at, slot_starts_at, visual_rights_ok_at) VALUES "
               f"({', '.join(['%s'] * len(keys))}, {'NULL' if status == 'pending_verification' else 'now()'}, "
               f"{show} + %s * interval '1 minute', {'now()' if fmt.startswith('vj_') else 'NULL'}) RETURNING id")
        ids[name] = c.execute(sql, [*cols.values(), off if status == "confirmed" else None]).fetchone()[0]
    c.execute("UPDATE event_registration SET nominated_by = %s WHERE id = %s", (ids["Kerri Chandler"], ids["Lumen"]))
    c.execute("UPDATE event_registration SET vj_invited_at = now() WHERE id = %s", (ids["Kerri Chandler"],))
    c.execute("UPDATE event_registration SET tracklist_text = %s, tracklist = %s WHERE id = %s",
              ("00:00 Oneohtrix Point Never - Chrome Country\n08:12 Hiroshi Yoshimura - Blink [Sound Process]",
               json.dumps([{"at": "00:00", "artist": "Oneohtrix Point Never", "title": "Chrome Country", "label": None},
                           {"at": "08:12", "artist": "Hiroshi Yoshimura", "title": "Blink", "label": "Sound Process"}]),
               ids["Ensemble Nocturne für Elektronische Klangforschung und Raumklang"]))
    # Upload states: one approved recording with a warning, one failed check awaiting a new version.
    up = ("INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, "
          "technical_status, rights_status, rights_live, rights_archive, rights_publish, rights_declared_at, completed_at, "
          "check_status, check_problems, check_facts, checked_at) VALUES (%s,'recording',1,%s,%s,'audio/wav',%s,'received',"
          "%s,%s,true,true,true,now(),now(),%s,%s,%s,now())")
    c.execute(up, (ids["Ensemble Nocturne für Elektronische Klangforschung und Raumklang"], "o/1", "nocturne-club66-final-master.wav",
                   1_520_000_000, "approved", "approved", "warn", json.dumps(["Very loud (-6.2 LUFS); a little less limiting will sound better on air."]),
                   json.dumps({"duration_s": 5640, "lufs": -6.2})))
    c.execute(up, (ids["Каменная Река"], "o/2", "reka_av.mp4", 880_000_000, "rejected", "pending", "fail",
                   json.dumps(["No sound found in this file."]), json.dumps({"duration_s": 2600})))
    # Programme (the brief's fixture): music A 19-20, B 20-21, C 21-22; VJ A 19-20:30, VJ B 20:30-22 (Pacific).
    def slot(lane, a, b, src, reg, title=None):
        c.execute("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, title, updated_by) "
                  f"VALUES (%s,%s,{show} + %s * interval '1 minute',{show} + %s * interval '1 minute',%s,%s,%s,'audit')",
                  (ev, lane, a, b, src, ids.get(reg), title))
    # November's programme as it went: one set on time, one 4 min late and 7 min over into the next, which ended
    # 5 min early; one never seen on air; the visuals with no recorded end, as the last slot of a lane can have
    # (UX addendum 03: planned vs actual, extension; review, 24 Dec).
    for lane, a, b_, a0, a1, src, title in (("music", 0, 60, 0, 60, "live/artist-a", "Mira Okafor"),
                                           ("music", 60, 120, 64, 127, "live/artist-b", "Theo Brandt"),
                                           ("music", 120, 180, 127, 175, "file:c", "Closing mix"),
                                           ("music", 180, 210, None, None, "file:d", "Encore"),
                                           ("visual", 0, 210, 0, None, "visual:auto", "CLUB66 automatic visuals")):
        c.execute("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, actual_start, actual_end, source, title, updated_by) "
                  "VALUES (%s,%s,'2026-11-21 03:00+00'::timestamptz + %s * interval '1 minute','2026-11-21 03:00+00'::timestamptz + %s * interval '1 minute',"
                  "'2026-11-21 03:00+00'::timestamptz + %s * interval '1 minute','2026-11-21 03:00+00'::timestamptz + %s * interval '1 minute',%s,%s,'audit')",
                  (nov, lane, a, b_, a0, a1, src, title))
    slot("music", 0, 60, "live/artist-a", "Kerri Chandler")
    slot("music", 60, 120, "live/artist-b", "Aïsha Devi")
    slot("music", 120, 215, "file:a", "Ensemble Nocturne für Elektronische Klangforschung und Raumklang")
    slot("visual", 0, 90, "live/vj-a", "Lumen")
    slot("visual", 90, 215, "visual:collection:calm", "Studio Ojo de Agua")
    for who, kind, email in (("artist", "artist", "kerri@example.com"), ("vj", "artist", "lumen@example.com"),
                             ("recorded", "artist", "ensemble@example.com"), ("staff", "staff", "producer@example.com")):
        S[who] = secrets.token_urlsafe(24)
        c.execute("INSERT INTO web_session (token_hash, kind, email, expires_at) VALUES (%s, %s, %s, now() + interval '2 hours')",
                  (hashlib.sha256(S[who].encode()).digest(), kind, email))
    # A real confirmation link that has expired (round-17 review: the audit showed only an unknown one): the signup is
    # kept and the page offers a new link.
    S["expired_verify"] = "audit-expired-confirmation-link"     # a throwaway audit database; named so it reads as one
    c.execute("INSERT INTO email_token (token_hash, purpose, email, registration_id, expires_at) "
              "VALUES (%s, 'verify', 'newcomer@example.com', %s, now() - interval '1 hour')",
              (hashlib.sha256(S["expired_verify"].encode()).digest(), ids["DJ Pending"]))

procs = []
# The VJ music monitor (CLUB66-ADD-VJ-AUDIO-2026-V1) runs when the audit is given MediaMTX (AUDIT_MEDIAMTX=<binary>):
# the engine publishes the programme music to it, it asks the portal before every publish and read, and the VJ's green
# room listens over WebRTC. Without it the green room says the monitor is not switched on.
MTX = os.environ.get("AUDIT_MEDIAMTX", "")
VJMON_SECRET = "audit-vjmon-publish-secret-0123"
VJMON_ENV = {"SYNC_VJ_MONITOR_URL": "http://127.0.0.1:8889", "SYNC_VJ_MONITOR_SECRET": VJMON_SECRET} if MTX else {}
try:
    if MTX:
        (WORK / "mediamtx.yml").write_text(f"""logLevel: warn
authMethod: http
authHTTPAddress: http://127.0.0.1:{PORTAL}/internal/vjmon/auth
authHTTPExclude: []
api: yes
apiAddress: 127.0.0.1:9996
rtmp: no
rtsp: no
hls: no
srt: yes
srtAddress: 127.0.0.1:8892
webrtc: yes
webrtcAddress: 127.0.0.1:8889
webrtcLocalUDPAddress: 127.0.0.1:8191
webrtcIPsFromInterfaces: no
webrtcAdditionalHosts: [127.0.0.1]
paths:
  vjmon/live:
    source: publisher
""")
        procs.append(subprocess.Popen([MTX, str(WORK / "mediamtx.yml")], stdout=open(WORK / "mediamtx.log", "w"), stderr=subprocess.STDOUT))
    procs.append(subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "--factory", "club66_sync.app:app_from_env", "--port", str(PORTAL)], cwd=ROOT / "sync",
        env={**os.environ, "SYNC_DATABASE_URL": DSN, "SYNC_OUTBOX": str(WORK / "outbox"), "SYNC_BASE_URL": P,
             "SYNC_STAFF_EMAILS": "producer@example.com", "SYNC_INSECURE_COOKIES": "1", "SYNC_LINK_TOKEN": LINK,
             "SYNC_ENGINE_HOST": "engine.example", "SYNC_SRT_PASSPHRASE": "audit-passphrase", "SYNC_CHECK_INTERVAL_S": "0",
             "SYNC_PUBLISH_INTERVAL_S": "0", "SYNC_LOCAL_STORAGE": str(WORK / "store"), "SYNC_ARCHIVE_BUCKET": "audit-archive",
             # Placeholders, so the sign-in page shows "Continue with Google"; nothing calls Google in the audit.
             "SYNC_GOOGLE_CLIENT_ID": "audit.apps.example", "SYNC_GOOGLE_CLIENT_SECRET": "audit-placeholder", **VJMON_ENV},
        stdout=open(WORK / "portal.log", "w"), stderr=subprocess.STDOUT))
    (WORK / "state").mkdir(exist_ok=True)
    for f in (WORK / "state").glob("*"):
        f.unlink()
    procs.append(subprocess.Popen(
        ["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"), "--port", str(ENGINE),
         "--preset", "ultrafast", "--state-dir", str(WORK / "state"), "--file", f"a={WORK / 'a.mp4'}", "--file", f"b={WORK / 'b.mp4'}",
         "--srt", "artist-a=9321", "--srt", "artist-b=9322", "--srt-vj", "vj-a=9323", "--srt-vj", "vj-b=9324",
         "--portal-url", P, *(["--vj-monitor-url", "srt://127.0.0.1:8892"] if MTX else [])], cwd=ROOT / "engine",
        env={**os.environ, "CLUB66_OPERATOR_TOKEN": "audit", "CLUB66_LINK_TOKEN": LINK, "CLUB66_SRT_PASSPHRASE": "audit-passphrase",
             "CLUB66_VJ_MONITOR_SECRET": VJMON_SECRET, "CLUB66_VJ_MONITOR_API": "http://127.0.0.1:9996"},
        stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT))
    for _ in range(80):
        try:
            if json.loads(urllib.request.urlopen(E + "/state", timeout=2).read())["access"]["portal"]["connected"]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    time.sleep(3)
    # Live states (round-3 review: no evidence of cues open, an artist connected or on air). Kerri opens her two-hour
    # connection test, as she would from her green room; a test signal streams into the engine over SRT the way OBS
    # sends it, with her own stream code; the soundcheck passes by itself after steady signal; Master Control's
    # command takes her to air. Every capture after this shows those states (Aïsha and Lumen stay unconnected).
    if os.environ.get("AUDIT_LIVE", "1") == "1":
        sys.path.insert(0, str(ROOT / "sync"))
        from club66_sync.live import stream_code
        kid = ids["Kerri Chandler"]
        with psycopg.connect(DSN, autocommit=True) as c:
            c.execute("UPDATE event_registration SET test_until = now() + interval '2 hours' WHERE id = %s", (kid,))
            gen = c.execute("SELECT ingest_generation FROM event_registration WHERE id = %s", (kid,)).fetchone()[0]
        time.sleep(6)                                    # the engine collects the portal's grants with its telemetry
        procs.append(subprocess.Popen(
            ["ffmpeg", "-v", "error", "-re", "-stream_loop", "-1", "-i", str(WORK / "a.mp4"), "-c", "copy", "-f", "mpegts",
             f"srt://127.0.0.1:9321?streamid={stream_code(LINK, kid, gen)}&passphrase=audit-passphrase&pbkeylen=16&latency=200000"],
            stdout=open(WORK / "sender.log", "w"), stderr=subprocess.STDOUT))
        passed = False
        for _ in range(150):                             # connected, then 60 s of steady signal
            with psycopg.connect(DSN, autocommit=True) as c:
                passed = c.execute("SELECT soundcheck FROM event_registration WHERE id = %s", (kid,)).fetchone()[0] == "passed"
            if passed:
                break
            time.sleep(1)
        take = urllib.request.Request(E + "/command", method="POST", headers={"Authorization": "Bearer audit", "Content-Type": "application/json"},
                                      data=json.dumps({"op": "take_source", "source": "live/artist-a", "actor": "design-audit",
                                                       "reason": "design audit: on-air capture"}).encode())
        try:
            ack = json.loads(urllib.request.urlopen(take, timeout=10).read())
        except urllib.error.HTTPError as e:
            ack = json.loads(e.read() or b"{}")
        time.sleep(5)                                    # telemetry carries it; the automatic cue says "You're on air"
        print("live states: soundcheck", "passed by itself" if passed else "NOT passed", "· take to air:", ack.get("accepted"), ack.get("reason") or "")
    rid = lambda n: str(ids[n])
    nocturne = "Ensemble Nocturne für Elektronische Klangforschung und Raumklang"
    R = [  # id, surface, name, state, url, session, viewports
        ("join-list", "Artist Sync", "Sessions open for registration (/join)", "one session open", P + "/join", None, [SMALL, LAPTOP]),
        ("join", "Artist Sync", "Signup (musician)", "open, empty", P + "/join/2026-12-18", None, [SMALL, LARGEPHONE, TABLET, LAPTOP]),
        ("verify-expired", "Artist Sync", "Email confirmation", "expired link, signup kept", P + f"/verify/{S['expired_verify']}", None, [PHONE]),
        ("verify-unknown", "Artist Sync", "Email confirmation", "unknown link", P + "/verify/not-a-real-token", None, [PHONE]),
        ("session-expired", "Artist Sync", "Sign-in link", "expired link", P + "/session/not-a-real-token", None, [PHONE]),
        ("not-found", "Artist Sync", "Unknown page", "404", P + "/nothing-here", None, [PHONE]),
        ("join-vj", "Artist Sync", "Signup (VJ invitation)", "open, VJ role", P + f"/join/2026-12-18?as=vj&n={rid('Kerri Chandler')}", None, [PHONE, LAPTOP]),
        ("join-closed", "Artist Sync", "Signup", "closed", P + "/join/2026-11-20", None, [PHONE]),
        ("join-404", "Artist Sync", "Signup", "invalid link", P + "/join/nope", None, [PHONE]),
        ("login", "Artist Sync", "Sign in", "empty", P + "/login", None, [PHONE, LAPTOP]),
        ("me-live", "Artist Sync", "Artist home (live musician)", "confirmed", P + "/me", S["artist"], [SMALL, TABLET, LAPTOP]),
        ("me-recorded", "Artist Sync", "Artist home (recorded set)", "confirmed, file approved", P + "/me", S["recorded"], [PHONE]),
        ("me-vj", "Artist Sync", "Artist home (VJ)", "confirmed", P + "/me", S["vj"], [PHONE]),
        ("submit", "Artist Sync", "Files and tracklist", "file approved, with a loudness suggestion", P + f"/me/registrations/{rid(nocturne)}/submit", S["recorded"], [PHONE, LAPTOP]),
        ("green-room", "Artist Sync", "Green room (musician)", "on air (test signal), outside the slot", P + f"/me/registrations/{rid('Kerri Chandler')}/live", S["artist"], [PHONE, LAPTOP]),
        ("green-room-vj", "Artist Sync", "Green room (VJ)", "engine up, not connected", P + f"/me/registrations/{rid('Lumen')}/live", S["vj"], [PHONE]),
        ("me-signed-out", "Artist Sync", "Artist home", "unauthorized (signed out)", P + "/me", None, [PHONE]),
        ("staff", "Operations", "Signups and review", "all signups, mixed states", P + "/staff?view=all", S["staff"], [PHONE, TABLET, LAPTOP, WIDE, DESK]),
        ("staff-review-queue", "Operations", "Signups: to review", "queue view", P + "/staff?view=review", S["staff"], [PHONE, LAPTOP]),
        ("staff-detail", "Operations", "Signup detail", "one signup chosen", P + f"/staff?sel={rid(nocturne)}", S["staff"], [PHONE, LAPTOP]),
        ("staff-search", "Operations", "Signups: search", "search 'house'", P + "/staff?q=house", S["staff"], [LAPTOP]),
        ("show", "Operations", "Show night", "rundown, live artists, cues closed", P + "/staff/show", S["staff"], [PHONE, LAPTOP, WIDE]),
        ("today", "Operations", "Today (role home)", "next show, milestones", P + "/staff/today", S["staff"], [PHONE, LAPTOP, DESK]),
        ("tasks", "Operations", "Tracker", "show milestones", P + "/staff/tasks", S["staff"], [PHONE, LAPTOP]),
        ("team", "Operations", "Team and roles", "no roles yet", P + "/staff/team", S["staff"], [PHONE, LAPTOP]),
        ("archive", "Operations", "Archive permissions", "confirmed artists", P + "/staff/archive", S["staff"], [PHONE, LAPTOP]),
        ("visuals", "Operations", "Visuals review", "engine reporting", P + "/staff/visuals", S["staff"], [PHONE, LAPTOP]),
        ("programme", "Operations", "Two-lane programme", "planning, brief fixture", P + "/staff/programme", S["staff"], [PHONE, LAPTOP, DESK]),
        ("programme-past", "Operations", "Two-lane programme", "after a show: what aired against the plan", P + "/staff/programme?event=2026-11-20", S["staff"], [PHONE, LAPTOP]),
        ("publishing", "Operations", "Publishing", "cut sets from the archive", P + "/staff/publishing", S["staff"], [PHONE, LAPTOP]),
        ("emergency", "Emergency", "Independent emergency page", "engine reporting", P + "/staff/emergency", S["staff"], [PHONE, LAPTOP]),
        ("studio", "Operations", "Event Studio: Details", "published, default graphics", P + "/staff/events/2026-12-18", S["staff"], [PHONE, LAPTOP]),
        # Event Studio's other tabs (amendment CLUB66-ENG-AMD-2026-01): each part of the event is its own page.
        ("studio-artwork", "Operations", "Event Studio: Artwork", "no flyer, poster from the running order", P + "/staff/events/2026-12-18/artwork", S["staff"], [PHONE, LAPTOP]),
        ("studio-graphics", "Operations", "Event Studio: Graphics", "default package, live preview", P + "/staff/events/2026-12-18/graphics", S["staff"], [PHONE, LAPTOP]),
        ("studio-signup", "Operations", "Event Studio: Signup", "open", P + "/staff/events/2026-12-18/signup", S["staff"], [PHONE, LAPTOP]),
        ("studio-continuity", "Operations", "Event Studio: Continuity", "no plan yet", P + "/staff/events/2026-12-18/continuity", S["staff"], [PHONE, LAPTOP]),
        ("studio-history", "Operations", "Event Studio: History", "changes so far", P + "/staff/events/2026-12-18/history", S["staff"], [PHONE, LAPTOP]),
        ("audience", "Operations", "Audience notifications", "empty", P + "/staff/audience", S["staff"], [PHONE, LAPTOP]),
        ("partners", "Operations", "Partner marks", "empty, no director set", P + "/staff/partners", S["staff"], [PHONE, LAPTOP]),
        ("resources", "Operations", "Crew resources", "none configured", P + "/staff/resources", S["staff"], [PHONE, LAPTOP]),
        ("share", "Public", "Transmission share page", "upcoming", P + "/live/two-years", None, [PHONE, LAPTOP]),
        ("master-control", "Master Control", "Master Control", "running, no live inputs", E + "/", None, [SHORT, LAPTOP, WIDE, DESK]),
        ("master-control-phone", "Master Control", "Master Control", "phone width", E + "/", None, [PHONE]),
    ]
    routes = [{"id": i, "surface": s, "name": n, "state": st, "url": u, "cookie": ck, "viewports": vp, "settle_ms": 2500 if "master" in i else 700, "live": "master" in i or "green-room" in i or "emergency" in i or i == "share"}
              for i, s, n, st, u, ck, vp in R]
    if os.environ.get("AUDIT_INTERACT"):           # interaction checks a still cannot show (tools/design_audit_interact.cjs)
        # One set already finished, for the interaction checks only (Show night folds finished sets while the show is
        # on: amendment CLUB66-ENG-AMD-2026-01). Taken out again before the captures, so they show the brief's fixture.
        with psycopg.connect(DSN, autocommit=True) as c:
            c.execute("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, actual_start, actual_end, source, title, updated_by) VALUES "
                      "(%s,'music',now() - interval '90 minutes',now() - interval '30 minutes',now() - interval '90 minutes',now() - interval '30 minutes',"
                      "'file:warmup','Warm-up mix','audit-interact')", (ev,))   # seen on air by the engine: it folds
        # Mode C (recorded collaboration): Nocturne shares a short real mix with Lumen, linked to her slot, so the
        # browser can play it in her green room and seek in it. All of it is taken out again before the captures.
        ref = WORK / "store" / "audit-ref" / "mix.wav"
        ref.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=20",
                        "-c:a", "pcm_s16le", str(ref)], check=True, timeout=30)
        with psycopg.connect(DSN, autocommit=True) as c:
            ref_id = c.execute("INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, "
                               "technical_status, rights_status, rights_live, rights_declared_at, completed_at, check_status, check_facts) "
                               "VALUES (%s,'recording',99,'audit-ref/mix.wav','nocturne-reference.wav','audio/wav',%s,'received','approved',"
                               "'approved',true,now(),now(),'ok','{\"duration_s\": 20}') RETURNING id", (ids[nocturne], ref.stat().st_size)).fetchone()[0]
            c.execute("UPDATE event_registration SET reference_ok_at = now() WHERE id = %s", (ids[nocturne],))
            c.execute("INSERT INTO slot_link (music_slot, visual_slot) SELECT m.id, v.id FROM programme_slot m, programme_slot v "
                      "WHERE m.registration_id = %s AND v.registration_id = %s", (ids[nocturne], ids["Lumen"]))
        try:
            if MTX:                                   # Lumen's connection test window, for the monitor check only
                with psycopg.connect(DSN, autocommit=True) as c:
                    c.execute("UPDATE event_registration SET test_until = now() + interval '20 minutes', monitor_right = 'allowed', "
                              "monitor_right_by = 'producer@example.com', monitor_right_at = now() WHERE id = %s", (ids["Lumen"],))
            ok = subprocess.run(["node", str(ROOT / "tools" / "design_audit_interact.cjs"), P, S["staff"], str(OUT), "before", S["artist"],
                                 S["vj"], "mtx" if MTX else "-"]).returncode == 0
        finally:
            with psycopg.connect(DSN, autocommit=True) as c:
                c.execute("DELETE FROM programme_slot WHERE updated_by = 'audit-interact'")
                c.execute("DELETE FROM slot_link WHERE music_slot IN (SELECT id FROM programme_slot WHERE registration_id = %s)", (ids[nocturne],))
                c.execute("UPDATE event_registration SET reference_ok_at = NULL WHERE id = %s", (ids[nocturne],))
                c.execute("DELETE FROM upload WHERE id = %s", (ref_id,))
                c.execute("UPDATE event_registration SET test_until = NULL, monitor_right = NULL, monitor_right_by = NULL, "
                          "monitor_right_at = NULL WHERE id = %s", (ids["Lumen"],))   # as the fixture was
        print("interaction checks:", "all passed" if ok else "FAILED (see interact.json)")
    (WORK / "routes.json").write_text(json.dumps(routes))
    subprocess.run(["node", str(ROOT / "tools" / "design_audit_shots.cjs"), str(WORK / "routes.json"), str(OUT), str(AXE)], check=True)
    if os.environ.get("AUDIT_INTERACT"):           # after the captures: states that change the fixture
        big = WORK / "upload-40mb.wav"
        if not big.exists():
            big.write_bytes(b"RIFF" + os.urandom(40_000_000))
        ok = subprocess.run(["node", str(ROOT / "tools" / "design_audit_interact.cjs"), P, S["staff"], str(OUT), "after",
                             S["recorded"], rid(nocturne), str(big)]).returncode == 0
        print("after-capture checks:", "all passed" if ok else "FAILED (see interact-after.json)")
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
            p.wait(10)
    su(f"{PG}/pg_ctl -D {d}/data stop")
    import shutil
    shutil.rmtree(d, ignore_errors=True)            # the throwaway database (85 were left behind, 3.5 GB, before 20 Dec)

# ---------------------------------------------------------------- report
res = json.loads((OUT / "results.json").read_text())
rules = collections.defaultdict(lambda: {"help": "", "impact": "", "pages": set(), "nodes": 0})
for r in res:
    for v in r["axe"]:
        x = rules[v["id"]]
        x["help"], x["impact"] = v["help"], v["impact"]
        x["pages"].add(r["id"]); x["nodes"] += v["nodes"]
order = {"critical": 0, "serious": 1, "moderate": 2, "minor": 3}
lines = ["# Design audit: routes, states and automated checks", "",
         "Generated by `platform/tools/design_audit.py` (Design Direction addendum 04, 08; acceptance D-02, D-05).",
         "Representative fixtures: long and non-Latin names, set lengths from 25 to 95 minutes, two VJs, every booking state,",
         "the brief's two-lane programme. Re-run after each design change; the numbers below are the baseline to beat.", "",
         "## Route map and measurements", "",
         "| Surface | Screen | State | Width | Axe rules failed | Text < 12px | Targets < 24px | Tab stops | Focus not shown | Focus off-screen | Sideways scroll | 200% zoom reflow | Console errors | Shot |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for r in res:
    kb, z = r.get("keyboard") or {}, r.get("zoom200")
    lines.append(f"| {r['surface']} | {r['name']} | {r['state']} | {r['width']} | {len(r['axe'])} | {r['small_text_elements']} | "
                 f"{r['small_targets']} | {kb.get('stops', '')} | {len(kb.get('invisible', []))} | {len(kb.get('offscreen', []))} | "
                 f"{('yes: ' + ', '.join(r.get('overflow_by') or [])) if r['overflow_x'] else ''} | {('FAILS' if z['overflow_x'] else 'ok') if z else ''} | {len(r['js_errors'])} | [{r['id']}]({r['shot']}) |")
lines += ["", "## Accessibility rules failed (axe-core, WCAG 2.2 A/AA)", "", "| Impact | Rule | Elements | Screens |", "|---|---|---|---|"]
for rid_, x in sorted(rules.items(), key=lambda kv: (order.get(kv[1]["impact"], 9), -kv[1]["nodes"])):
    lines.append(f"| {x['impact']} | {x['help']} (`{rid_}`) | {x['nodes']} | {', '.join(sorted(x['pages']))} |")
lines += ["", "## Lab performance proxy (not field Core Web Vitals)", "",
          "Measured in headless Chromium on this container against the local portal. Phone rows: 150 ms round trip, 1.6 Mb/s down,",
          "CPU slowed 4x. Desktop rows: unthrottled. Targets for comparison: LCP 2.5 s, CLS 0.1. INP needs real interactions and field data;",
          "long-task time is shown as a hint only.", "",
          "| Screen | Width | Profile | LCP ms | CLS | Long-task ms | Requests | KB |", "|---|---|---|---|---|---|---|---|"]
for r in res:
    pf = r.get("perf")
    if pf:
        lines.append(f"| {r['name']} | {r['width']} | {pf['profile']} | {pf['lcp_ms']} | {pf['cls']} | {pf['blocking_ms']} | {pf['requests']} | {pf['kb']} |")
errs = [r for r in res if r["js_errors"]]
if errs:
    lines += ["", "## Script errors", ""] + [f"- {r['id']}@{r['width']}: {e}" for r in errs for e in r["js_errors"]]
(OUT / "report.md").write_text("\n".join(lines) + "\n")
print(f"wrote {OUT / 'report.md'}: {len(res)} captures, {len(rules)} distinct axe rules failed")
