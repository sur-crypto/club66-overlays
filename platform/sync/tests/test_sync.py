"""Artist Sync acceptance tests against a real PostgreSQL 16 (CLUB66-SPEC-SYNC-2026-V1 §10).

Starts a throwaway cluster, loads db/schema.sql + db/002_artist_sync.sql + db/003_contributions_visuals.sql, and drives the
app through FastAPI's test client with email going to an outbox folder.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sync"))

from fastapi.testclient import TestClient  # noqa: E402

from club66_sync.app import create_app  # noqa: E402
from club66_sync.mail import Mailer  # noqa: E402

PG = "/usr/lib/postgresql/16/bin"
STAFF = "producer@club66.test"


@pytest.fixture(scope="session")
def pg():
    d = Path(tempfile.mkdtemp(prefix="c66pg"))
    shutil.chown(d, "postgres")
    su = lambda cmd: subprocess.run(["su", "postgres", "-c", cmd], check=True, capture_output=True, text=True)
    su(f"{PG}/initdb -D {d}/data -A trust")
    su(f"{PG}/pg_ctl -D {d}/data -o '-k {d} -p 5488 -c listen_addresses=' -l {d}/log -w start")
    for f in ("schema.sql", "002_artist_sync.sql", "003_contributions_visuals.sql"):
        shutil.copy(ROOT / "db" / f, d / f)
        shutil.chown(d / f, "postgres")
        su(f"psql -h {d} -p 5488 -v ON_ERROR_STOP=1 -q -f {d}/{f} postgres")
    yield f"host={d} port=5488 user=postgres dbname=postgres"
    su(f"{PG}/pg_ctl -D {d}/data stop")


@pytest.fixture()
def env(pg, tmp_path):
    import psycopg
    with psycopg.connect(pg, autocommit=True) as c:      # clean slate per test, event kept
        c.execute("TRUNCATE notification, email_token, web_session, event_registration RESTART IDENTITY CASCADE")
        c.execute("DELETE FROM artist")
        c.execute("UPDATE event SET reply_by = now() + interval '3 days', registration_open = true")
    outbox = tmp_path / "outbox"
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF],
                     secure_cookies=False, signup_limit=(5, 3600))
    return TestClient(app), outbox, pg


def mails(outbox: Path, to: str | None = None, kind_subject: str | None = None):
    out = []
    for f in sorted(outbox.glob("*.json")) if outbox.exists() else []:
        m = json.loads(f.read_text())
        if (to is None or m["to"] == to) and (kind_subject is None or kind_subject in m["subject"]):
            out.append(m)
    return out


def link(m, path):
    return re.search(rf"https://sync\.test(/{path}/[A-Za-z0-9_\-]+(\?staff=1)?)", m["text"]).group(1)


def csrf(client, url):
    page = client.get(url)
    return re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)


def signup(client, email="kerri@example.com", name="Kerri Chandler", fmt="live_audio_set", minutes="60", **extra):
    data = dict(csrf=csrf(client, "/join/2026-12-18"), stage_name=name, email=email, city="Berlin",
                tz="Europe/Berlin", format=fmt, requested_minutes=minutes, availability="any time", notes="", **extra)
    return client.post("/join/2026-12-18", data=data, follow_redirects=False)


def rows(pg, sql, *a):
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(pg, row_factory=dict_row, autocommit=True) as c:
        return c.execute(sql, a).fetchall()


# ---------------------------------------------------------------- tests

def test_signup_page_shows_event_in_pacific_time(env):
    client, _, _ = env
    r = client.get("/join/2026-12-18")
    assert r.status_code == 200
    assert "TWO YEARS" in r.text and "Friday 18 December 2026, 7:00 PM PST" in r.text
    assert 'data-utc="2026-12-19T03:00:00+00:00"' in r.text           # local time computed in the browser


def test_signup_needs_email_verification_and_never_books(env):
    client, outbox, pg = env
    r = signup(client)
    assert r.status_code == 200 and "Check your email" in r.text
    reg, = rows(pg, "SELECT status, artist_id FROM event_registration")
    assert reg["status"] == "pending_verification" and reg["artist_id"] is None
    m, = mails(outbox, "kerri@example.com")
    r = client.get(link(m, "verify"))
    assert "You're signed up" in r.text
    reg, = rows(pg, "SELECT status, artist_id, slot_starts_at FROM event_registration")
    assert reg["status"] == "registered" and reg["artist_id"] and reg["slot_starts_at"] is None   # not booked
    assert len(mails(outbox, "kerri@example.com", "You're signed up")) == 1
    assert len(mails(outbox, STAFF, "New signup")) == 1


def test_links_are_single_use_and_expire(env):
    client, outbox, pg = env
    signup(client)
    url = link(mails(outbox, "kerri@example.com")[0], "verify")
    assert "signed up" in client.get(url).text
    assert "Link expired" in client.get(url).text                     # second use refused
    rows(pg, "UPDATE email_token SET used_at = NULL, expires_at = now() - interval '1 minute' RETURNING 1")
    assert "Link expired" in client.get(url).text                     # expired refused


def test_duplicate_signup_is_one_registration_and_no_duplicate_mail(env):
    client, outbox, pg = env
    signup(client)
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))      # double click
    fresh = TestClient(client.app)                                          # someone else, same email in caps
    r = signup(fresh, email="KERRI@example.com", name="Impostor")
    assert "already signed up" in r.text
    regs = rows(pg, "SELECT stage_name FROM event_registration")
    assert [x["stage_name"] for x in regs] == ["Kerri Chandler"]            # unchanged, still one
    assert len(mails(outbox, "kerri@example.com", "You're signed up")) == 1
    assert len(mails(outbox, "kerri@example.com", "sign-in link")) == 1     # the real artist gets a sign-in link


def test_rate_limit(env):
    client, _, _ = env
    codes = [signup(client, email=f"a{i}@example.com").status_code for i in range(7)]
    assert codes[:5] == [200] * 5 and 429 in codes[5:]


def test_validation_and_honeypot(env):
    client, outbox, pg = env
    r = signup(client, email="not-an-email", fmt="nonsense")
    assert r.status_code == 422 and "valid email" in r.text and "Choose what you" in r.text
    r = signup(client, email="bot@example.com", website="http://spam")
    assert r.status_code == 200 and not rows(pg, "SELECT 1 FROM event_registration") and not mails(outbox)


def test_csrf_required(env):
    client, _, pg = env
    client.get("/join/2026-12-18")
    r = client.post("/join/2026-12-18", data=dict(csrf="wrong", stage_name="X", email="x@example.com",
                                                   format="live_audio_set", requested_minutes="60"))
    assert r.status_code == 400 and not rows(pg, "SELECT 1 FROM event_registration")


def test_closed_after_deadline(env):
    client, _, pg = env
    rows(pg, "UPDATE event SET reply_by = now() - interval '1 hour' RETURNING 1")
    assert "is closed" in client.get("/join/2026-12-18").text


def test_artist_sees_only_their_own_and_can_withdraw(env):
    client, outbox, pg = env
    signup(client)
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))
    other = TestClient(client.app)
    signup(other, email="honey@example.com", name="Honey Dijon")
    other.get(link(mails(outbox, "honey@example.com")[0], "verify"))
    me = client.get("/me").text
    assert "Kerri Chandler" in me and "Honey Dijon" not in me and "honey@example.com" not in me
    honey_id = rows(pg, "SELECT id FROM event_registration WHERE email = 'honey@example.com'")[0]["id"]
    client.post(f"/me/registrations/{honey_id}/withdraw", data={"csrf": csrf(client, "/me")})
    assert rows(pg, "SELECT status FROM event_registration WHERE email = 'honey@example.com'")[0]["status"] == "registered"
    kerri_id = rows(pg, "SELECT id FROM event_registration WHERE email = 'kerri@example.com'")[0]["id"]
    client.post(f"/me/registrations/{kerri_id}/withdraw", data={"csrf": csrf(client, "/me")})
    assert rows(pg, "SELECT status FROM event_registration WHERE id = %s", kerri_id)[0]["status"] == "withdrawn"


def test_staff_only_by_allowlist_then_confirm_sends_one_email(env):
    client, outbox, pg = env
    signup(client)
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))
    # A non-staff address gets the same answer and no email.
    s = TestClient(client.app)
    s.post("/login", data={"csrf": csrf(s, "/login?staff_login=true"), "email": "kerri@example.com", "staff_login": "1"})
    assert not mails(outbox, "kerri@example.com", "staff sign-in")
    assert s.get("/staff", follow_redirects=False).status_code == 303
    # Artists' sessions do not open the staff view.
    assert client.get("/staff", follow_redirects=False).status_code == 303
    # Staff sign in by link.
    s.post("/login", data={"csrf": csrf(s, "/login?staff_login=true"), "email": STAFF, "staff_login": "1"})
    s.get(link(mails(outbox, STAFF, "staff sign-in")[0], "session"))
    page = s.get("/staff").text
    assert "Kerri Chandler" in page and "kerri@example.com" in page
    rid = rows(pg, "SELECT id FROM event_registration")[0]["id"]
    tok = csrf(s, "/staff")
    for _ in range(2):                                   # double submit: still one confirmation email
        s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": "2026-12-18T20:00"})
    reg = rows(pg, "SELECT status, slot_starts_at FROM event_registration")[0]
    assert reg["status"] == "confirmed" and reg["slot_starts_at"].isoformat() == "2026-12-19T04:00:00+00:00"
    conf = mails(outbox, "kerri@example.com", "Confirmed")
    assert len(conf) == 1 and "8:00 PM PST" in conf[0]["subject"]
    assert "Your set" in client.get("/me").text
    csv_text = s.get("/staff/export.csv?event=2026-12-18").text
    assert csv_text.splitlines()[1].startswith("Kerri Chandler,kerri@example.com")


def test_unverified_signup_cannot_be_confirmed(env):
    client, outbox, pg = env
    signup(client)
    s = TestClient(client.app)
    s.post("/login", data={"csrf": csrf(s, "/login?staff_login=true"), "email": STAFF, "staff_login": "1"})
    s.get(link(mails(outbox, STAFF, "staff sign-in")[0], "session"))
    rid = rows(pg, "SELECT id FROM event_registration")[0]["id"]
    s.post(f"/staff/registrations/{rid}", data={"csrf": csrf(s, "/staff"), "action": "confirm", "slot": "2026-12-18T19:00"})
    assert rows(pg, "SELECT status FROM event_registration")[0]["status"] == "pending_verification"


def test_signed_in_artist_edits_directly(env):
    client, outbox, pg = env
    signup(client)
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))
    r = signup(client, name="Kerri Chandler b2b Jerome Sydenham", minutes="90")
    assert r.status_code == 303 and r.headers["location"] == "/me?updated=1"
    reg = rows(pg, "SELECT stage_name, requested_minutes, status FROM event_registration")[0]
    assert reg == {"stage_name": "Kerri Chandler b2b Jerome Sydenham", "requested_minutes": 90, "status": "registered"}


def staff_client(client, outbox):
    s = TestClient(client.app)
    s.post("/login", data=dict(csrf=csrf(s, "/login?staff_login=true"), email=STAFF, staff_login="1"))
    s.get(link(mails(outbox, STAFF, "staff sign-in")[0], "session"))
    return s


def test_contribution_types_are_destination_agnostic(env):
    client, _, _ = env
    page = client.get("/join/2026-12-18").text
    for label in ("Live DJ set, on camera", "Live DJ set, audio only", "Prerecorded mix",
                  "Original productions", "Recorded audiovisual performance"):
        assert label in page
    choices = page[page.index("What you'll contribute"):page.index('id="genres"')]
    for platform in ("Twitch", "Mixcloud"):     # artists choose a contribution, never a platform
        assert platform not in choices
    assert signup(client, fmt="live_audio").status_code == 422      # old format values are gone


def test_genres_visuals_and_vj_nomination_grant_nothing(env):
    client, outbox, pg = env
    r = signup(client, fmt="original_productions", genres="Deep House, ambient ,deep house, jungle",
               visuals="own_vj", vj_name="Lumen", vj_email="lumen@example.com")
    assert r.status_code == 200
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))
    reg, = rows(pg, "SELECT genres, visuals::text, vj_name, vj_email FROM event_registration")
    assert reg == dict(genres=["Deep House", "ambient", "jungle"], visuals="own_vj", vj_name="Lumen",
                       vj_email="lumen@example.com")
    # A nomination is not approval: no account, link or mail for the VJ.
    assert not rows(pg, "SELECT 1 FROM artist WHERE lower(email) = 'lumen@example.com'")
    assert not mails(outbox, "lumen@example.com")
    staff_note, = mails(outbox, STAFF, "New signup")
    assert "nomination only, not approved" in staff_note["text"]
    me = client.get("/me").text
    assert "I&#39;m bringing a VJ: Lumen" in me and "File due" in me      # original productions arrive as files
    s = staff_client(client, outbox)
    assert "Nominated VJ: Lumen" in s.get("/staff").text


def test_vj_fields_validated_and_dropped_unless_nominating(env):
    client, outbox, pg = env
    r = signup(client, visuals="own_vj", vj_email="kerri@example.com")
    assert r.status_code == 422 and "their own email" in r.text
    r = signup(client, visuals="nonsense")
    assert r.status_code == 422
    r = signup(client, genres=",".join(f"g{i}" for i in range(9)))
    assert r.status_code == 422 and "Up to 8" in r.text
    assert signup(client, visuals="club66", vj_name="Ghost", vj_email="ghost@example.com").status_code == 200
    reg, = rows(pg, "SELECT visuals::text, vj_name, vj_email FROM event_registration")
    assert reg == dict(visuals="club66", vj_name=None, vj_email=None)


def test_csv_export_neutralises_formulas(env):
    client, outbox, pg = env
    signup(client, name="=HYPERLINK(\"http://evil\")", genres="techno")
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))
    s = staff_client(client, outbox)
    body = s.get("/staff/export.csv?event=2026-12-18").text
    assert "'=HYPERLINK" in body and "contribution" in body.splitlines()[0]


def test_migration_003_is_idempotent(env):
    import psycopg
    _, _, pg = env
    sql = (ROOT / "db" / "003_contributions_visuals.sql").read_text()
    with psycopg.connect(pg, autocommit=True) as c:
        c.execute(sql)
        labels = [r[0] for r in c.execute("SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid "
                                          "WHERE t.typname = 'participation_format' ORDER BY e.enumsortorder")]
    assert labels == ["live_av_set", "live_audio_set", "prerecorded_mix", "cleared_av_performance", "original_productions"]
