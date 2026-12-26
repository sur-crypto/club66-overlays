"""Artist Sync acceptance tests against a real PostgreSQL 16 (CLUB66-SPEC-SYNC-2026-V1 §10).

Starts a throwaway cluster, loads db/schema.sql + db/002_artist_sync.sql + db/003_contributions_visuals.sql, and drives the
app through FastAPI's test client with email going to an outbox folder.
"""

from __future__ import annotations

import base64
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sync"))

from fastapi.testclient import TestClient  # noqa: E402

from club66_sync.app import create_app  # noqa: E402
from club66_sync.mail import Mailer  # noqa: E402

PG = "/usr/lib/postgresql/16/bin"
STAFF = "producer@club66.test"


# The suite was written before the 18 Dec 2026 show, with that date in the future. After it, the show date and the
# times around it are shifted forward in whole weeks (same weekday), so the suite sees the calendar it was written for.
import math as _math  # noqa: E402
from datetime import date as _date, datetime as _dt, timedelta as _td  # noqa: E402
SHIFT_DAYS = 7 * _math.ceil(max(0, (_date.today() - _date(2026, 12, 17)).days + 1) / 7)   # the show 3-9 days ahead, never 2 or fewer


def sd(s: str) -> str:
    """Every YYYY-MM-DD in s, moved forward SHIFT_DAYS (the event's slug '2026-12-18' is an identifier: never passed here)."""
    return re.sub(r"\d{4}-\d{2}-\d{2}", lambda m: (_dt.strptime(m.group(0), "%Y-%m-%d") + _td(days=SHIFT_DAYS)).strftime("%Y-%m-%d"), s)


@pytest.fixture(scope="session")
def pg():
    d = Path(tempfile.mkdtemp(prefix="c66pg"))
    shutil.chown(d, "postgres")
    su = lambda cmd: subprocess.run(["su", "postgres", "-c", cmd], check=True, capture_output=True, text=True)
    su(f"{PG}/initdb -D {d}/data -A trust")
    su(f"{PG}/pg_ctl -D {d}/data -o '-k {d} -p 5488 -c listen_addresses=' -l {d}/log -w start")
    for f in ("schema.sql", "002_artist_sync.sql", "003_contributions_visuals.sql", "004_submissions.sql", "005_upload_checks.sql", "006_live_connections.sql", "007_publishing.sql", "008_emergency.sql", "009_programme_slots.sql", "010_guest_vjs.sql", "011_event_studio.sql", "012_subscribers.sql", "013_partner_marks.sql", "014_visual_review.sql", "015_staff_ops.sql", "016_registration_calendar.sql", "017_visual_discovery.sql", "018_event_flyer.sql", "019_contribution_format.sql", "021_staff_submission_provenance.sql", "022_event_continuity.sql", "023_staff_coordinated_intake.sql", "024_event_poster.sql", "025_auto_cues.sql", "026_milestone_dates.sql", "027_event_pending.sql", "028_soundcheck_by.sql", "029_vj_monitor_right.sql", "030_vj_reference.sql", "031_picture_mix.sql"):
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
        c.execute("DELETE FROM event WHERE slug <> '2026-12-18'")
        # Signups close in three days, or an hour before the show if that is sooner (the shifted show can be 2–8 days
        # away, by the weekday the suite runs on; a deadline after the show is refused by the portal).
        c.execute("UPDATE event SET reply_by = LEAST(now() + interval '3 days', timestamptz '" + sd('2026-12-19 03:00:00+00') + "' - interval '1 hour'), "
                  "registration_open = true, registration_state = 'open', registration_formats = NULL, "
                  "starts_at = '" + sd('2026-12-19 03:00:00+00') + "', ends_at = NULL, title = 'TWO YEARS', subtitle = NULL, series = NULL, "
                  "edition = NULL, description = NULL, public_slug = slug, publish_state = 'draft', approved_at = NULL, "
                  "published_at = NULL, history = '[]', graphics_package_id = NULL, graphics_revision = NULL, flyer = NULL, flyer_share = NULL, "
                  "flyer_version = 0, poster_lineup = NULL, pending = NULL, pending_flyer = NULL, pending_flyer_share = NULL")
        c.execute("DELETE FROM graphics_revision"); c.execute("DELETE FROM graphics_package")
        c.execute("TRUNCATE subscriber_delivery, subscriber, subscriber_import")
        c.execute("TRUNCATE event_continuity, event_standby, staff_task, staff_activity, staff_member")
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


def follow_signin(client, url):
    """A sign-in link shows Continue; pressing it signs in (scanners that only open links no longer use them up)."""
    return client.post(url, data={"csrf": csrf(client, url)})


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
    assert "TWO YEARS" in r.text and (_date(2026, 12, 18) + _td(days=SHIFT_DAYS)).strftime('%A %-d %B %Y') + ', 7:00 PM PST' in r.text
    assert 'data-utc="' + sd("2026-12-19T03:00:00+00:00") + '"' in r.text           # local time computed in the browser


def test_unknown_address_gets_a_designed_page_but_apis_keep_json(env):
    client, _, _ = env
    r = client.get("/no-such-page", headers={"Accept": "text/html,application/xhtml+xml"})
    assert r.status_code == 404 and r.headers["content-type"].startswith("text/html")
    assert '<html lang="en"' in r.text and "<title>Page not found" in r.text and 'href="/me"' in r.text
    assert "Content-Security-Policy" in r.headers
    r = client.get("/public/v1/no-such", headers={"Accept": "text/html"})
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    assert client.get("/no-such-page").headers["content-type"].startswith("application/json")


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
    again = client.get(url).text                                      # second use: refused, and says it's done already
    assert "Already confirmed" in again and "signed up" in again
    other = TestClient(client.app)                                    # never confirmed, link expired: a new one is needed
    signup(other, email="late@example.com", name="Late")
    url2 = link(mails(outbox, "late@example.com")[0], "verify")
    rows(pg, "UPDATE email_token SET expires_at = now() - interval '1 minute' WHERE email = 'late@example.com' RETURNING 1")
    page = other.get(url2).text
    assert "Link expired" in page and "Email me a new link" in page                  # round-3 review: not "sign up again"
    other.post(url2 + "/again", data={"csrf": csrf(other, url2)})
    fresh = mails(outbox, "late@example.com")
    assert len(fresh) == 2 and "signed up" in other.get(link(fresh[-1], "verify")).text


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
    follow_signin(s, link(mails(outbox, STAFF, "staff sign-in")[0], "session"))
    page = s.get("/staff").text
    assert "Kerri Chandler" in page and "kerri@example.com" in page
    rid = rows(pg, "SELECT id FROM event_registration")[0]["id"]
    tok = csrf(s, "/staff")
    for _ in range(2):                                   # double submit: still one confirmation email
        s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T20:00")})
    reg = rows(pg, "SELECT status, slot_starts_at FROM event_registration")[0]
    assert reg["status"] == "confirmed" and reg["slot_starts_at"].isoformat() == sd("2026-12-19T04:00:00+00:00")
    conf = mails(outbox, "kerri@example.com", "Confirmed")
    assert len(conf) == 1 and "8:00 PM PST" in conf[0]["subject"]
    assert "Your set" in client.get("/me").text
    csv_text = s.get("/staff/export.csv?event=2026-12-18").text
    assert csv_text.splitlines()[1].startswith("Kerri Chandler,kerri@example.com")


def test_confirmation_places_moves_and_withdraws_the_running_order_slot(lenv):
    # Director, 11 Dec: the staff artist confirmation assigns the artist's programme slot (one transaction).
    client, outbox, pg = lenv
    rid = verified(client, outbox)                                     # Kerri Chandler, prerecorded mix, 60 min
    signup(client, email="other@example.com", name="Other Artist", fmt="prerecorded_mix")
    client.get(link(mails(outbox, "other@example.com")[0], "verify"))
    other = str(rows(pg, "SELECT id FROM event_registration WHERE email='other@example.com'")[0]["id"])
    signup(client, email="twin@example.com", name="kerri  chandler!", fmt="prerecorded_mix")
    client.get(link(mails(outbox, "twin@example.com")[0], "verify"))
    twin = str(rows(pg, "SELECT id FROM event_registration WHERE email='twin@example.com'")[0]["id"])
    s = staff_of(client, outbox)
    page = s.get(f"/staff?event=2026-12-18&sel={rid}").text
    assert "Place in the running order" in page and "file:kerri-chandler" in page
    tok = csrf(s, "/staff")
    def act(reg, **kw):
        return s.post(f"/staff/registrations/{reg}", data={"csrf": tok, **kw}, follow_redirects=False)
    # confirm + place: one music slot, 20:00-21:00 PT, plays the recorded set's engine name; one email
    r = act(rid, action="confirm", slot=sd("2026-12-18T20:00"), minutes="60", place="1")
    assert "Running+order" in r.headers["location"] or "Running%20order" in r.headers["location"] or "Running order" in r.headers["location"]
    slot, = rows(pg, "SELECT * FROM programme_slot WHERE registration_id=%s AND status='planned'", rid)
    assert slot["lane"] == "music" and slot["source"] == "file:kerri-chandler" and slot["contribution"] == "exclusive_recorded"
    assert slot["starts_at"].isoformat() == sd("2026-12-19T04:00:00+00:00") and slot["ends_at"].isoformat() == sd("2026-12-19T05:00:00+00:00")
    assert slot["history"][0]["via"] == "staff_confirmation" and slot["history"][0]["what"] == "created"
    assert len(mails(outbox, "kerri@example.com", "Confirmed")) == 1
    assert "running order: created" in rows(pg, "SELECT what FROM staff_activity ORDER BY id DESC LIMIT 1")[0]["what"]
    page = s.get(f"/staff?event=2026-12-18&sel={rid}").text
    assert "Running order" in page and 'plays <span title="file:kerri-chandler">Recorded set</span>' in page                 # words first, engine name on hover
    # an overlapping confirmation is refused whole: not confirmed, no slot, no email
    r = act(other, action="confirm", slot=sd("2026-12-18T20:30"), minutes="60", place="1")
    assert "refused" in r.headers["location"]
    assert rows(pg, "SELECT status FROM event_registration WHERE id=%s", other)[0]["status"] == "registered"
    assert not rows(pg, "SELECT id FROM programme_slot WHERE registration_id=%s", other)
    assert not mails(outbox, "other@example.com", "Confirmed")
    assert "overlaps Kerri Chandler" in s.get(r.headers["location"]).text
    # the next hour is free: confirmed and placed back to back
    act(other, action="confirm", slot=sd("2026-12-18T21:00"), minutes="90", place="1")
    o, = rows(pg, "SELECT * FROM programme_slot WHERE registration_id=%s AND status='planned'", other)
    assert (o["ends_at"] - o["starts_at"]).seconds == 90 * 60
    # moving the confirmed artist moves the same slot (revision 2), source kept
    act(rid, action="confirm", slot=sd("2026-12-18T19:00"), minutes="60", place="1")
    moved, = rows(pg, "SELECT * FROM programme_slot WHERE registration_id=%s AND status='planned'", rid)
    assert moved["id"] == slot["id"] and moved["revision"] == 2 and moved["starts_at"].isoformat() == sd("2026-12-19T03:00:00+00:00")
    assert moved["history"][-1]["what"] == "moved"
    # confirming without the box changes only the confirmation (the old behaviour)
    act(rid, action="confirm", slot=sd("2026-12-18T23:00"))
    assert rows(pg, "SELECT starts_at FROM programme_slot WHERE id=%s", slot["id"])[0]["starts_at"].isoformat() == sd("2026-12-19T03:00:00+00:00")
    assert "differ" in s.get(f"/staff?event=2026-12-18&sel={rid}").text
    # a second artist whose name gives the same engine file name is refused (two sets, one file)
    r = act(twin, action="confirm", slot=sd("2026-12-19T02:00"), minutes="60", place="1")
    assert "refused" in r.headers["location"] and "already plays file:kerri-chandler" in s.get(r.headers["location"]).text
    assert rows(pg, "SELECT status FROM event_registration WHERE id=%s", twin)[0]["status"] == "registered"
    # decline takes the artist out of the running order, after one confirmation naming the slot (round-7 review)
    r = act(other, action="decline")
    assert r.status_code == 200 and "comes out of the running order" in r.text and 'name="sure" value="1"' in r.text
    assert rows(pg, "SELECT status FROM programme_slot WHERE id=%s", o["id"])[0]["status"] == "planned"
    act(other, action="decline", sure="1")
    assert rows(pg, "SELECT status FROM programme_slot WHERE id=%s", o["id"])[0]["status"] == "cancelled"
    # "place" for a confirmed artist not in the order: uses their confirmed time, sends no email
    rows(pg, "UPDATE programme_slot SET status='cancelled' WHERE id=%s RETURNING id", slot["id"])
    before = len(mails(outbox, "kerri@example.com"))
    act(rid, action="place", minutes="60")
    placed, = rows(pg, "SELECT * FROM programme_slot WHERE registration_id=%s AND status='planned'", rid)
    assert placed["starts_at"].isoformat() == sd("2026-12-19T07:00:00+00:00") and len(mails(outbox, "kerri@example.com")) == before
    # a live artist without a live input cannot be placed; nothing changes
    live = verified(client, outbox, fmt="live_audio_set", email="live@example.com")
    r = act(live, action="confirm", slot=sd("2026-12-19T01:00"), minutes="60", place="1")
    assert "refused" in r.headers["location"]
    assert rows(pg, "SELECT status FROM event_registration WHERE id=%s", live)[0]["status"] == "registered"
    rows(pg, "UPDATE event_registration SET ingest_input='live/artist-a' WHERE id=%s RETURNING id", live)
    act(live, action="confirm", slot=sd("2026-12-19T01:00"), minutes="60", place="1")
    assert rows(pg, "SELECT source FROM programme_slot WHERE registration_id=%s AND status='planned'", live)[0]["source"] == "live/artist-a"


def test_confirm_and_move_email_is_optional(lenv):
    # Director, 11 Dec: staff may confirm or move an artist without emailing them; the page shows the time either way.
    client, outbox, pg = lenv
    rid = verified(client, outbox, email="quiet@example.com")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    r = s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T20:00"),
                                                     "email_choice": "1"}, follow_redirects=False)  # box unticked
    assert "no email sent" in urllib.parse.unquote_plus(r.headers["location"])
    reg, = rows(pg, "SELECT status, slot_starts_at FROM event_registration WHERE id=%s", rid)
    assert reg["status"] == "confirmed" and reg["slot_starts_at"].isoformat() == sd("2026-12-19T04:00:00+00:00")
    assert not mails(outbox, "quiet@example.com", "Confirmed")
    assert "staff chose no email" in rows(pg, "SELECT what FROM staff_activity ORDER BY id DESC LIMIT 1")[0]["what"]
    # moving with the box ticked emails the new time
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T21:00"),
                                                "email_choice": "1", "email": "1"})
    sent = mails(outbox, "quiet@example.com", "New time")                  # a move says so (22 Dec), not "Confirmed" again
    assert len(sent) == 1 and "9:00 PM" in sent[0]["subject"]


def test_confirming_never_double_books_and_suggests_the_first_free_time(lenv):
    """Staff UX review, 20 Dec: the confirm form defaulted to the show start and only checked overlaps when the artist was
    placed in the running order, so an artist could be emailed a time someone else already had."""
    client, outbox, pg = lenv
    a = verified(client, outbox, email="first@example.com")
    b = verified(client, outbox, email="second@example.com")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{a}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T19:00"),
                                              "email_choice": "1"})          # confirmed, not in the running order
    r = s.post(f"/staff/registrations/{b}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T19:30"),
                                                  "email_choice": "1", "email": "1"}, follow_redirects=False)
    why = urllib.parse.unquote_plus(r.headers["location"])
    assert "overlaps" in why and "nobody was emailed" in why
    assert rows(pg, "SELECT status FROM event_registration WHERE id=%s", b)[0]["status"] == "registered"
    assert not mails(outbox, "second@example.com", "Confirmed")
    page = s.get(f"/staff?sel={b}").text           # the form now offers the first free hour, not the show start
    assert sd("2026-12-18T20:00")[:16] in page and "The first free 60 minutes" in page
    # Without an email (a placeholder time, to be ordered in the running order panel) it goes through, and the
    # result names the overlap so staff set the order before anyone is told a time.
    r = s.post(f"/staff/registrations/{b}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T19:30"),
                                                  "email_choice": "1"}, follow_redirects=False)
    done = urllib.parse.unquote_plus(r.headers["location"])
    assert "Note:" in done and "overlaps" in done and "set the order before emailing" in done
    assert rows(pg, "SELECT status FROM event_registration WHERE id=%s", b)[0]["status"] == "confirmed"
    assert not mails(outbox, "second@example.com", "Confirmed")


def test_artist_page_says_the_one_next_step():
    """Artist UX review, 20 Dec: the page listed nine equal rows and never said what to do next."""
    from club66_sync.app import next_step
    base = {"id": "r1", "slug": "s", "format": "prerecorded_mix", "status": "confirmed", "recordings_due": None,
            "tracklist": None, "ingest_input": None, "soundcheck": None}
    assert next_step({**base, "status": "registered"}, {})["text"].startswith("Nothing to do now")
    n = next_step(base, {})
    assert n["label"] == "Send your recording" and n["href"] == "/me/registrations/r1/submit"
    up = {"technical_status": "pending", "rights_status": "pending", "check_status": None, "check_problems": None}
    assert next_step(base, {"recording": up})["text"].startswith("We have your recording")
    ok = {**up, "technical_status": "approved", "rights_status": "approved", "check_status": "warn"}
    assert next_step(base, {"recording": ok})["label"] == "Add your tracklist"
    assert next_step({**base, "tracklist": [1]}, {"recording": ok})["text"].startswith("Nothing else needed")
    bad = {**up, "technical_status": "rejected", "check_status": "fail", "check_problems": ["No sound found in this file."]}
    assert "No sound found" in next_step(base, {"recording": bad})["text"]
    live = {**base, "format": "live_av_set"}
    assert "connection details" in next_step(live, {})["text"] and "href" not in next_step(live, {})
    assert next_step({**live, "ingest_input": "live/artist-a"}, {})["label"] == "Open the green room"


def test_artists_can_change_their_details_after_the_signup_deadline_until_the_show(lenv):
    """Artist UX review, 20 Dec: "Change details" said signups were closed exactly when artists are being confirmed."""
    client, outbox, pg = lenv
    rows(pg, "UPDATE event SET starts_at = now() + interval '5 days' RETURNING 1")
    verified(client, outbox, email="kerri@example.com")                  # the client is now signed in as Kerri
    rows(pg, "UPDATE event SET reply_by = now() - interval '1 hour' RETURNING 1")
    page = client.get("/join/2026-12-18").text
    assert "is closed" not in page and 'value="Kerri Chandler"' in page
    r = client.post("/join/2026-12-18", data=dict(csrf=csrf(client, "/join/2026-12-18"), stage_name="Kerri Chandler (DJ set)",
                    email="kerri@example.com", city="Berlin", tz="Europe/Berlin", format="live_audio_set", requested_minutes="60",
                    availability="any time", notes=""), follow_redirects=False)
    assert r.headers["location"] == "/me?updated=1"
    assert rows(pg, "SELECT stage_name FROM event_registration")[0]["stage_name"] == "Kerri Chandler (DJ set)"
    other = TestClient(client.app)                                     # someone new cannot sign up after the deadline
    assert "closed" in other.get("/join/2026-12-18").text
    r = other.post("/join/2026-12-18", data=dict(csrf=csrf(other, "/login"), stage_name="Late", email="late@example.com",
                   city="", tz="", format="live_audio_set", requested_minutes="60", availability="", notes=""))
    assert "closed" in r.text
    assert not rows(pg, "SELECT 1 FROM event_registration WHERE email = 'late@example.com'")


def test_a_used_confirmation_link_says_already_confirmed(env):
    client, outbox, pg = env
    signup(client)
    url = link(mails(outbox, "kerri@example.com")[0], "verify")
    TestClient(client.app).get(url)                                    # a mail scanner opens it first
    page = client.get(url).text
    assert "Already confirmed" in page and "Sign up again" not in page and 'href="/login"' in page


def test_unverified_signup_cannot_be_confirmed(env):
    client, outbox, pg = env
    signup(client)
    s = TestClient(client.app)
    s.post("/login", data={"csrf": csrf(s, "/login?staff_login=true"), "email": STAFF, "staff_login": "1"})
    follow_signin(s, link(mails(outbox, STAFF, "staff sign-in")[0], "session"))
    rid = rows(pg, "SELECT id FROM event_registration")[0]["id"]
    s.post(f"/staff/registrations/{rid}", data={"csrf": csrf(s, "/staff"), "action": "confirm", "slot": sd("2026-12-18T19:00")})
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
    follow_signin(s, link(mails(outbox, STAFF, "staff sign-in")[0], "session"))
    return s


def test_contribution_types_are_destination_agnostic(env):
    client, _, _ = env
    page = client.get("/join/2026-12-18").text
    for value, label in (("live_av_set", "On camera"), ("live_audio_set", "Audio only"), ("prerecorded_mix", "DJ mix"),
                         ("original_productions", "Your own music"), ("cleared_av_performance", "Audiovisual set")):
        assert f'value="{value}"' in page and label in page                        # tiles: short titles (Director, 20 Dec)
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
    assert "I&#39;m bringing a VJ: Lumen" in me and "Files due" in me      # original productions arrive as files
    s = staff_client(client, outbox)
    assert "<dt>Nominated VJ</dt><dd>Lumen" in s.get("/staff").text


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
    assert labels[:5] == ["live_av_set", "live_audio_set", "prerecorded_mix", "cleared_av_performance", "original_productions"]


# ------------------------------------------------------------------ submissions (brief 05)
from club66_sync.app import parse_tracklist  # noqa: E402
from club66_sync.storage import LocalStorage  # noqa: E402
from club66_sync.publishing import recording_began  # noqa: E402


@pytest.fixture()
def senv(env, tmp_path):
    _, outbox, pg = env
    store = LocalStorage(tmp_path / "store", "https://sync.test")
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF],
                     secure_cookies=False, signup_limit=(50, 3600), storage=store)
    return TestClient(app), outbox, pg, store


def verified(client, outbox, fmt="prerecorded_mix", email="kerri@example.com"):
    signup(client, email=email, fmt=fmt)
    client.get(link(mails(outbox, email)[0], "verify"))
    return str(rows(pg_of(client), "SELECT id FROM event_registration WHERE email = %s", email)[0]["id"])


def pg_of(client):
    return client.app.state.pg


def start(client, rid, **body):
    tok = csrf(client, f"/me/registrations/{rid}/submit")
    return client.post(f"/me/registrations/{rid}/uploads", json=body, headers={"x-csrf": tok}), tok


def upload_chunks(client, url, data, chunk, stop_after=None):
    path = url.replace("https://sync.test", "")
    r = client.put(path, headers={"content-range": f"bytes */{len(data)}"})
    have = int(r.headers["range"].split("-")[1]) + 1 if r.status_code == 308 and "range" in r.headers else 0
    sent = 0
    while have < len(data):
        if stop_after is not None and sent == stop_after:
            return have
        part = data[have:have + chunk]
        r = client.put(path, content=part, headers={"content-range": f"bytes {have}-{have + len(part) - 1}/{len(data)}"})
        assert r.status_code in (200, 308), r.status_code
        have = len(data) if r.status_code == 200 else int(r.headers["range"].split("-")[1]) + 1
        sent += 1
    return have


def test_recording_upload_resumes_and_is_received_once(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox)
    data = bytes(range(256)) * 4096                       # 1 MiB
    r, tok = start(client, rid, kind="recording", filename="My Set (final).WAV", size=len(data), rights_live=True,
                   rights_archive=True)
    assert r.status_code == 200, r.text
    up = r.json()
    assert upload_chunks(client, up["url"], data, 256 * 1024, stop_after=2) == 512 * 1024   # connection drops
    assert client.post(f"/me/uploads/{up['id']}/complete", headers={"x-csrf": tok}).status_code == 409
    assert upload_chunks(client, up["url"], data, 256 * 1024) == len(data)                  # resumes, finishes
    for _ in range(2):                                     # double completion: one receipt
        assert client.post(f"/me/uploads/{up['id']}/complete", headers={"x-csrf": tok}).json() == {"ok": True}
    sub, = rows(pg, "SELECT * FROM upload")
    assert sub["status"] == "received" and sub["size_bytes"] == len(data) and sub["md5"]
    assert sub["content_type"] == "audio/wav" and sub["rights_live"] and sub["rights_archive"] and not sub["rights_publish"]
    assert "My Set" not in sub["object_name"] and sub["object_name"].endswith(".wav")
    assert (store.root / sub["object_name"]).read_bytes() == data
    assert len(mails(outbox, "kerri@example.com", "We've got your recording")) == 1
    assert len(mails(outbox, STAFF, "New recording")) == 1
    assert "My Set (final).WAV" in client.get("/me").text
    assert [r["what"] for r in rows(pg, "SELECT what FROM staff_activity")] == ["artist sent recording v1"]   # once, though completed twice


def test_new_version_supersedes_and_staff_review_is_separate(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox)
    ids = []
    for v in (b"one" * 1000, b"two" * 2000):
        r, tok = start(client, rid, kind="recording", filename="set.mp3", size=len(v), rights_live=True)
        upload_chunks(client, r.json()["url"], v, 1 << 20)
        client.post(f"/me/uploads/{r.json()['id']}/complete", headers={"x-csrf": tok})
        ids.append(r.json()["id"])
    st = {str(x["id"]): x["status"] for x in rows(pg, "SELECT id, status FROM upload")}
    assert st == {ids[0]: "superseded", ids[1]: "received"}
    s = TestClient(client.app)
    s.post("/login", data={"csrf": csrf(s, "/login?staff_login=true"), "email": STAFF, "staff_login": "1"})
    follow_signin(s, link(mails(outbox, STAFF, "staff sign-in")[0], "session"))
    page = s.get("/staff").text
    assert "Recording v2" in page and "Recording v1" not in page
    tok = csrf(s, "/staff")
    s.post(f"/staff/submissions/{ids[1]}", data={"csrf": tok, "action": "technical:approved"})
    s.post(f"/staff/submissions/{ids[1]}", data={"csrf": tok, "action": "rights:rejected", "note": "Need label clearance"})
    s.post(f"/staff/submissions/{ids[1]}", data={"csrf": tok, "action": "rights:sql;drop"})
    sub = rows(pg, "SELECT technical_status::text t, rights_status::text r, review_note, reviewed_by FROM upload "
                   "WHERE id = %s", ids[1])[0]
    assert sub == {"t": "approved", "r": "rejected", "review_note": "Need label clearance", "reviewed_by": STAFF}
    assert "Need label clearance" in client.get(f"/me/registrations/{rid}/submit").text
    # Artists cannot review.
    client.post(f"/staff/submissions/{ids[1]}", data={"csrf": csrf(client, "/me"), "action": "rights:approved"})
    assert rows(pg, "SELECT rights_status::text r FROM upload WHERE id = %s", ids[1])[0]["r"] == "rejected"


def test_upload_rules(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox)
    r, _ = start(client, rid, kind="recording", filename="set.wav", size=100)
    assert r.status_code == 422 and "rights" in r.json()["error"]
    r, _ = start(client, rid, kind="recording", filename="set.exe", size=100, rights_live=True)
    assert r.status_code == 422 and "WAV" in r.json()["error"]
    r, _ = start(client, rid, kind="recording", filename="set.mp4", size=100, rights_live=True)
    assert r.status_code == 422                            # video only for cleared audiovisual performances
    r, _ = start(client, rid, kind="artwork", filename="cover.png", size=30 * 1024 ** 2)
    assert r.status_code == 422
    r, _ = start(client, rid, kind="artwork", filename="cover.png", size=1000)
    assert r.status_code == 200
    tok = csrf(client, f"/me/registrations/{rid}/submit")
    assert client.post(f"/me/registrations/{rid}/uploads", json={"kind": "artwork", "filename": "a.png", "size": 9},
                       headers={"x-csrf": "wrong"}).status_code == 403
    # Another artist cannot upload to, complete or see this registration.
    other = TestClient(client.app)
    signup(other, email="honey@example.com", name="Honey")
    other.get(link(mails(outbox, "honey@example.com")[0], "verify"))
    r, _ = start(other, rid, kind="artwork", filename="x.png", size=10)
    assert r.status_code == 403
    sid = rows(pg, "SELECT id FROM upload")[0]["id"]
    tok2 = csrf(other, "/me")
    assert other.post(f"/me/uploads/{sid}/complete", headers={"x-csrf": tok2}).status_code == 404
    assert other.get(f"/me/registrations/{rid}/submit", follow_redirects=False).status_code == 303
    # A withdrawn signup takes no files.
    client.post(f"/me/registrations/{rid}/withdraw", data={"csrf": csrf(client, "/me")})
    r, _ = start(client, rid, kind="artwork", filename="cover.png", size=1000)
    assert r.status_code == 409


def test_cleared_av_performance_takes_video(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox, fmt="cleared_av_performance")
    r, _ = start(client, rid, kind="recording", filename="performance.MOV", size=100, rights_live=True)
    assert r.status_code == 200 and rows(pg, "SELECT content_type FROM upload")[0]["content_type"] == "video/quicktime"


def test_tracklist_parsing_and_saving(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rows_, bad = parse_tracklist("00:00 Kerri Chandler - Rain [Madhouse]\n1. 05:42 Moodymann – Shades of Jae\n"
                                 "[1:02:10] Theo Parrish - Summertime Is Here (Sound Signature)\njust some words\n\n")
    assert [r["artist"] for r in rows_] == ["Kerri Chandler", "Moodymann", "Theo Parrish"]
    assert rows_[0]["label"] == "Madhouse" and rows_[1]["at"] == "05:42" and rows_[2]["at"] == "1:02:10"
    assert rows_[2]["label"] == "Sound Signature" and bad == ["just some words"]
    rid = verified(client, outbox)
    tok = csrf(client, f"/me/registrations/{rid}/submit")
    r = client.post(f"/me/registrations/{rid}/tracklist", data={"csrf": tok, "tracklist": "00:00 A - B\nhmm"},
                    follow_redirects=False)
    assert r.headers["location"].endswith("saved=tracklist-partial")
    reg = rows(pg, "SELECT tracklist, tracklist_text FROM event_registration")[0]
    assert reg["tracklist"] == [{"at": "00:00", "artist": "A", "title": "B", "label": None}]
    assert "1 tracks" in client.get("/me").text
    # What the artist does shows in staff's Activity, not only what staff do for them (re-score 3, 20 Dec).
    client.post(f"/me/registrations/{rid}/withdraw", data={"csrf": csrf(client, "/me")})
    acts = [r["what"] for r in rows(pg, "SELECT what FROM staff_activity WHERE subject = %s ORDER BY at", f"registration:{rid}")]
    assert acts == ["artist updated tracklist", "artist withdrew"]


def test_submit_page_csp_allows_only_storage(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox)
    r = client.get(f"/me/registrations/{rid}/submit")
    assert r.status_code == 200 and "connect-src 'self'" in r.headers["content-security-policy"]


def test_uploads_are_checked_automatically(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox)
    wav = store.root.parent / "quiet.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:sample_rate=48000:duration=20,volume=-14dB",
                    "-ac", "1", str(wav)], check=True)
    data = wav.read_bytes()
    r, tok = start(client, rid, kind="recording", filename="mix.wav", size=len(data), rights_live=True)
    upload_chunks(client, r.json()["url"], data, 1 << 20)
    client.post(f"/me/uploads/{r.json()['id']}/complete", headers={"x-csrf": tok})
    assert "Checking it now" in client.get(f"/me/registrations/{rid}/submit").text
    assert client.app.state.run_checks() == 1 and client.app.state.run_checks() == 0      # once only
    u = rows(pg, "SELECT check_status, check_problems, check_facts FROM upload")[0]
    assert u["check_status"] == "warn" and any("mono" in p for p in u["check_problems"]) and u["check_facts"]["channels"] == 1
    m, = mails(outbox, "kerri@example.com", "About your recording")
    assert "mono" in m["text"] and "intentional" in m["text"]
    assert len(mails(outbox, STAFF, "Check warn")) == 1
    page = client.get(f"/me/registrations/{rid}/submit").text
    assert "Our check noticed:" in page and "mono" in page


# ------------------------------------------------------------------ live connections (spec 04)
import hashlib  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402

LINK = "link-secret-for-tests"
from zoneinfo import ZoneInfo  # noqa: E402
PT_ZONE = ZoneInfo("America/Los_Angeles")


@pytest.fixture()
def lenv(env, tmp_path):
    _, outbox, pg = env
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF],
                     secure_cookies=False, signup_limit=(50, 3600), link_token=LINK, engine_host="34.1.2.3",
                     srt_passphrase="passphrase-123")
    c = TestClient(app)
    c.app.state.pg = pg
    return c, outbox, pg


def shared(c):
    """The shared styles and scripts every page links (moved out of the pages, round-16 review)."""
    return "".join(c.get(f"/assets/{n}").text for n in ("portal.css", "portal-head.js", "portal.js"))


def staff_of(client, outbox):
    s = TestClient(client.app)
    s.post("/login", data={"csrf": csrf(s, "/login?staff_login=true"), "email": STAFF, "staff_login": "1"})
    follow_signin(s, link(mails(outbox, STAFF, "staff sign-in")[-1], "session"))
    return s


def telemetry(client, body, token=LINK):
    return client.post("/engine/telemetry", json=body, headers={"Authorization": f"Bearer {token}"})


def code_in(page):
    return re.search(r"streamid=(c66-[0-9a-f]{32})", page).group(1)


def test_live_artist_gets_own_code_windows_and_green_room(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    slot = (datetime.now(timezone.utc) + timedelta(hours=1)).astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M")
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": slot})
    # Confirming gives them an input by itself (Director, 20 Dec); staff can still change it.
    assert rows(pg, "SELECT ingest_input FROM event_registration WHERE id=%s", rid)[0]["ingest_input"] == "live/artist-a"
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-a"})
    page = client.get(f"/me/registrations/{rid}/live").text
    code = code_in(page)
    assert "srt://34.1.2.3:9001?streamid=" in page and "passphrase=passphrase-123" in page
    assert "From your VJ software into OBS" not in page and "Music monitor" not in page        # a musician's page
    g = telemetry(client, {"inputs": {}}).json()["grants"]
    assert list(g) == ["live/artist-a"] and g["live/artist-a"][0]["sha256"] == hashlib.sha256(code.encode()).hexdigest()
    now = datetime.now(timezone.utc).timestamp()
    assert g["live/artist-a"][0]["from"] <= now < g["live/artist-a"][0]["until"]      # within 2 h of the slot
    # The engine reports this artist connected and on air.
    h = hashlib.sha256(code.encode()).hexdigest()
    telemetry(client, {"connected": {"live/artist-a": h}, "on_air": {"video": "live/artist-a", "audio": "live/artist-a", "stopped": False},
                       "inputs": {"live/artist-a": {"video_age_s": 0.03, "audio_age_s": 0.02, "level_db": [-14.0, -15.0],
                                                     "video": {"width": 1920, "height": 1080, "fps": 30}}}})
    st = client.get(f"/me/registrations/{rid}/live/status").json()
    assert st["engine"] and st["connected"] and st["receiving"] and st["on_air"] and st["video"]["height"] == 1080
    # A new code withdraws the old one.
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "newcode"})
    code2 = code_in(client.get(f"/me/registrations/{rid}/live").text)
    g2 = telemetry(client, {"inputs": {}}).json()["grants"]["live/artist-a"]
    assert code2 != code and [x["sha256"] for x in g2] == [hashlib.sha256(code2.encode()).hexdigest()]
    assert client.get(f"/me/registrations/{rid}/live/status").json()["connected"] is False


def test_green_room_follows_the_engines_verdict_right_after_connecting(lenv):
    """live_check "green room shows their picture on air", 1 run in 2 or 3: right after an SRT sender connects, the
    engine's picture age passes 2 s while the input waits out its receive latency (tests/test_green_room_after_connect.py).
    The engine counts it received (its watchdog allows for that latency); the green room must say the same."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    slot = (datetime.now(timezone.utc) + timedelta(hours=1)).astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M")
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": slot})
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-a"})
    h = hashlib.sha256(code_in(client.get(f"/me/registrations/{rid}/live").text).encode()).hexdigest()
    picture = {"width": 640, "height": 360, "fps": 30}

    def status(inp):
        telemetry(client, {"connected": {"live/artist-a": h}, "on_air": {"video": "live/artist-a", "audio": "x", "stopped": False},
                           "inputs": {"live/artist-a": {"video": picture, **inp}}})
        return client.get(f"/me/registrations/{rid}/live/status").json()

    st = status({"video_age_s": 2.08, "audio_age_s": 2.11, "video_live": True, "audio_live": True})   # waiting out latency
    assert st["on_air"] and st["receiving"] and st["video"] == picture and st["audio_ok"]
    st = status({"video_age_s": 3.6, "audio_age_s": 3.6, "video_live": False, "audio_live": False})   # really lost
    assert st["on_air"] and not st["receiving"] and st["video"] is None and not st["audio_ok"]
    # An engine that sends no verdict: the bare ages, as before.
    assert status({"video_age_s": 1.2, "audio_age_s": None})["receiving"]
    assert not status({"video_age_s": 2.08, "audio_age_s": None})["receiving"]


def test_engine_endpoint_needs_the_link_secret(lenv):
    client, outbox, pg = lenv
    assert telemetry(client, {}, token="wrong").status_code == 401
    assert client.post("/engine/telemetry", json={}).status_code == 401


def test_connection_test_window_cues_and_acknowledgement(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-b"})
    assert telemetry(client, {}).json()["grants"] == {}                 # registered, no slot, no test: closed
    page = client.get(f"/me/registrations/{rid}/live").text
    assert "Start a connection test" in page and "Ask us for help" in page
    # Window closed: one line says so first, and the all-"waiting" status panel is held back until it opens.
    assert 'id="gr-closed">' in page and 'id="grcard" hidden' in page
    client.post(f"/me/registrations/{rid}/live/test-request", data={"csrf": csrf(client, "/me")})
    assert len(mails(outbox, STAFF, "Connection test requested")) == 1
    page = client.get(f"/me/registrations/{rid}/live").text           # the page says the request went through, after a reload too
    assert "You asked us for help on" in page and "Ask again" in page
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "test"})
    assert len(mails(outbox, "kerri@example.com", "connection test is open")) == 1
    page = client.get(f"/me/registrations/{rid}/live").text
    assert "Your test is open until" in page and 'id="grcard" hidden' not in page and 'id="gr-closed" hidden' in page
    g = telemetry(client, {}).json()["grants"]["live/artist-b"]
    assert len(g) == 1 and g[0]["until"] - datetime.now(timezone.utc).timestamp() > 7000
    assert "9002" in client.get(f"/me/registrations/{rid}/live").text
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "cue:standby"})
    st = client.get(f"/me/registrations/{rid}/live/status").json()
    assert st["cue"]["name"] == "standby" and st["cue"]["needs_ack"]
    client.post(f"/me/registrations/{rid}/live/ack", data={"csrf": csrf(client, "/me")})
    assert not client.get(f"/me/registrations/{rid}/live/status").json()["cue"]["needs_ack"]
    assert "acknowledged" in s.get("/staff").text
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "test_end"})
    assert telemetry(client, {}).json()["grants"] == {}


def test_green_room_is_private_and_live_only(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    other = TestClient(client.app)
    signup(other, email="honey@example.com", name="Honey", fmt="prerecorded_mix")
    other.get(link(mails(outbox, "honey@example.com")[0], "verify"))
    assert other.get(f"/me/registrations/{rid}/live", follow_redirects=False).status_code == 303
    assert other.get(f"/me/registrations/{rid}/live/status").status_code == 403
    own = str(rows(pg, "SELECT id FROM event_registration WHERE email = 'honey@example.com'")[0]["id"])
    assert other.get(f"/me/registrations/{own}/live", follow_redirects=False).status_code == 303    # recorded set: no green room


# ------------------------------------------------------------------ publishing (brief 08A)
import threading as _threading  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402


class FakeMixcloud:
    def __init__(self):
        self.uploads, self.fail_next = [], []
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if me.fail_next:
                    code = me.fail_next.pop(0)
                    return self._json(code, {"error": {"type": "X", "message": "nope"}})
                me.uploads.append((self.path, self.headers["Content-Type"], body))
                return self._json(200, {"result": {"success": True, "key": f"/club66/show-{len(me.uploads)}/"}})

            def do_GET(self):
                if self.path.startswith("/club66/"):
                    return self._json(200, {"key": self.path, "url": "https://www.mixcloud.com" + self.path, "name": "x"})
                return self._json(404, {})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        _threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"


@pytest.fixture()
def penv(env, tmp_path):
    _, outbox, pg = env
    fake = FakeMixcloud()
    store = LocalStorage(tmp_path / "store", "https://sync.test")

    def make(token="tok"):
        app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF],
                         secure_cookies=False, signup_limit=(50, 3600), storage=store, mixcloud_token=token,
                         mixcloud_account="club66", mixcloud_api=fake.url)
        c = TestClient(app)
        c.app.state.pg = pg
        return c
    yield make, outbox, pg, fake
    fake.srv.shutdown()


def approved_recording(client, outbox, pg, publish=True, tracks="00:00 A - One\n05:00 B - Two\n10:00 C - Three"):
    rid = verified(client, outbox)
    data = b"ID3" + bytes(5000)
    r, tok = start(client, rid, kind="recording", filename="mix.mp3", size=len(data), rights_live=True, rights_publish=publish)
    upload_chunks(client, r.json()["url"], data, 1 << 20)
    client.post(f"/me/uploads/{r.json()['id']}/complete", headers={"x-csrf": tok})
    client.post(f"/me/registrations/{rid}/tracklist", data={"csrf": csrf(client, f"/me/registrations/{rid}/submit"), "tracklist": tracks})
    uid = r.json()["id"]
    rows(pg, "UPDATE upload SET technical_status = 'approved', rights_status = 'approved', check_status = 'ok' WHERE id = %s RETURNING 1", uid)
    return rid, uid


def prepare(s, uid):
    r = s.post("/staff/publishing/new", data={"csrf": csrf(s, "/staff/publishing"), "upload_id": uid}, follow_redirects=False)
    return r.headers["location"].rsplit("/", 1)[1]


def test_operator_path_publishes_with_link_check(penv):
    make, outbox, pg, fake = penv
    client = make(token=None)                          # no token: operator path only
    rid, uid = approved_recording(client, outbox, pg)
    s = staff_of(client, outbox)
    did = prepare(s, uid)
    assert prepare(s, uid) == did                      # one delivery per item
    page = s.get(f"/staff/deliveries/{did}").text
    assert "Automatic upload" not in page and "Record as published" in page and "3 tracks" in page
    tok = csrf(s, f"/staff/deliveries/{did}")
    s.post(f"/staff/deliveries/{did}", data={"csrf": tok, "action": "published", "url": "https://www.mixcloud.com/someoneelse/x/"})
    assert rows(pg, "SELECT status, error FROM delivery")[0]["status"] == "draft"
    s.post(f"/staff/deliveries/{did}", data={"csrf": tok, "action": "published", "url": "https://www.mixcloud.com/club66/kerri-two-years/"})
    d = rows(pg, "SELECT status, path, url FROM delivery")[0]
    assert d == {"status": "published", "path": "operator", "url": "https://www.mixcloud.com/club66/kerri-two-years/"}
    assert len(mails(outbox, "kerri@example.com", "on Mixcloud")) == 1
    assert "kerri-two-years" in client.get("/me").text


def test_automated_upload_once_with_sections_tags_and_retries(penv):
    make, outbox, pg, fake = penv
    client = make()
    rid, uid = approved_recording(client, outbox, pg)
    rows(pg, "UPDATE event_registration SET genres = '{house,disco}' RETURNING 1")
    rows(pg, "UPDATE event SET starts_at = now() - interval '1 day' WHERE slug = '2026-12-18' RETURNING 1")   # it has aired
    s = staff_of(client, outbox)
    did = prepare(s, uid)
    tok = csrf(s, f"/staff/deliveries/{did}")
    fake.fail_next = [503]                             # Mixcloud busy once
    s.post(f"/staff/deliveries/{did}", data={"csrf": tok, "action": "release"})
    assert client.app.state.run_publishing() == 0
    d = rows(pg, "SELECT status, attempts, error FROM delivery")[0]
    assert d["status"] == "queued" and d["attempts"] == 1 and "busy" in d["error"]
    rows(pg, "UPDATE delivery SET next_attempt_at = now() RETURNING 1")
    assert client.app.state.run_publishing() == 1 and client.app.state.run_publishing() == 0
    path, ctype, body = fake.uploads[0]
    assert len(fake.uploads) == 1 and path.startswith("/upload/?access_token=tok") and "multipart/form-data" in ctype
    for field in (b'name="name"', b'name="tags-0-tag"\r\n\r\nhouse', b'name="sections-1-artist"\r\n\r\nB',
                  b'name="sections-2-start_time"\r\n\r\n600', b'name="mp3"; filename="mix.mp3"', b"ID3"):
        assert field in body, field
    d = rows(pg, "SELECT status, url, path FROM delivery")[0]
    assert d == {"status": "published", "url": "https://www.mixcloud.com/club66/show-1/", "path": "automated"}


def test_refusals_go_to_the_operator(penv):
    make, outbox, pg, fake = penv
    client = make()
    rid, uid = approved_recording(client, outbox, pg)
    rows(pg, "UPDATE event SET starts_at = now() - interval '1 day' WHERE slug = '2026-12-18' RETURNING 1")   # it has aired
    s = staff_of(client, outbox)
    did = prepare(s, uid)
    fake.fail_next = [400]
    s.post(f"/staff/deliveries/{did}", data={"csrf": csrf(s, f"/staff/deliveries/{did}"), "action": "release"})
    client.app.state.run_publishing()
    d = rows(pg, "SELECT status, error FROM delivery")[0]
    assert d["status"] == "needs_operator" and "refused" in d["error"] and not fake.uploads


def test_nothing_releases_without_permission_approval_and_tracklist(penv):
    make, outbox, pg, fake = penv
    client = make()
    rid, uid = approved_recording(client, outbox, pg, publish=False,
                                  tracks="\\n".join(f"0{i}:00 Same Artist - Track {i}" for i in range(5)).replace("\\n", "\n"))
    rows(pg, "UPDATE upload SET rights_status = 'pending' RETURNING 1")
    s = staff_of(client, outbox)
    did = prepare(s, uid)
    page = s.get(f"/staff/deliveries/{did}").text
    assert "Cannot be released yet" in page and "not given permission to publish" in page and "Rights are not approved" in page
    assert "current licensing terms for tracks per artist" in page   # unverified rule: advice, not a block
    s.post(f"/staff/deliveries/{did}", data={"csrf": csrf(s, f"/staff/deliveries/{did}"), "action": "release"})
    assert rows(pg, "SELECT status FROM delivery")[0]["status"] == "draft"
    client.app.state.run_publishing()
    assert not fake.uploads


def test_live_set_permissions_feed_the_archive_cutter(penv):
    make, outbox, pg, fake = penv
    client = make()
    rid = verified(client, outbox, fmt="live_av_set")
    rows(pg, "UPDATE event_registration SET status = 'confirmed', slot_starts_at = now() + interval '1 day' RETURNING 1")
    client.post(f"/me/registrations/{rid}/live/permissions", data={"csrf": csrf(client, "/me"), "archive": "1", "publish": "1"})
    s = staff_of(client, outbox)
    assert s.get("/staff/archive-permissions.json?event=2026-12-18").json() == {"Kerri Chandler": True}
    client.post(f"/me/registrations/{rid}/live/permissions", data={"csrf": csrf(client, "/me"), "publish": "1"})
    r = rows(pg, "SELECT live_archive_ok, live_publish_ok FROM event_registration")[0]
    assert r == {"live_archive_ok": False, "live_publish_ok": False}   # publishing needs keeping
    assert [a["what"] for a in rows(pg, "SELECT what FROM staff_activity WHERE subject = %s ORDER BY at", f"registration:{rid}")] == \
        ["artist set recording: keep and publish", "artist set recording: don't keep"]



def test_configured_per_artist_limit_blocks(penv):
    from club66_sync.publishing import tracklist_advice, tracklist_problems
    same = [{"at": f"0{i}:00", "artist": "Same", "title": f"T{i}"} for i in range(5)]
    assert tracklist_problems(same) == [] and tracklist_advice(same)
    assert tracklist_problems(same, max_per_artist=4) and not any("check Mixcloud" in a for a in tracklist_advice(same, 4))
    assert tracklist_problems([]) == ["A tracklist is needed before release (expansion brief 08A)."]


# ------------------------------------------------------------------ programme timelines (VJ addendum 02)
def slot(s, ev_id, lane, start, end, source, reg="", slot_id="", action="save", expected_revision=""):
    return s.post("/staff/programme/slots", data={"csrf": csrf(s, "/staff/programme"), "event_id": ev_id, "slot_id": slot_id,
                                                  "lane": lane, "start": start, "end": end, "source": source,
                                                  "registration_id": reg, "action": action, "expected_revision": expected_revision}, follow_redirects=False)


def test_all_recorded_evening_is_ordinary_programming(lenv):
    """VEN-09: an edition of recorded sets only validates and is scheduled like any other; formats are labelled."""
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    ev = str(rows(pg, "SELECT id FROM event WHERE slug = '2026-12-18'")[0]["id"])
    post = lambda **d: s.post("/staff/programme/slots", data={"csrf": csrf(s, "/staff/programme"), "event_id": ev, "lane": "music",
                                                              "registration_id": "", "action": "save", **d}, follow_redirects=False)
    r = post(start=sd("2026-12-18T19:00"), end=sd("2026-12-18T20:00"), source="live/artist-a", contribution="exclusive_recorded")
    assert "plays from a file" in urllib.parse.unquote(r.headers["location"])           # recorded needs a file source
    post(start=sd("2026-12-18T19:00"), end=sd("2026-12-18T20:00"), source="file:set1", contribution="exclusive_recorded", title="Guest A")
    post(start=sd("2026-12-18T20:00"), end=sd("2026-12-18T21:00"), source="file:set2", contribution="archive_recorded", title="Guest B")
    post(start=sd("2026-12-18T21:00"), end=sd("2026-12-18T22:00"), source="file:set3", title="Guest C")                  # inferred
    post(start=sd("2026-12-18T18:30"), end=sd("2026-12-18T19:00"), source="station:starting", title="Starting soon")      # a station screen
    got = rows(pg, "SELECT source, contribution FROM programme_slot WHERE event_id = %s AND source LIKE 'file:%%' ORDER BY starts_at", ev)
    assert [g["contribution"] for g in got] == ["exclusive_recorded", "archive_recorded", "exclusive_recorded"]
    rows(pg, "UPDATE event SET publish_state = 'published', approved_at = now(), public_slug = 'rec' RETURNING 1")
    prog = TestClient(client.app).get("/public/v1/events/rec").json()["programme"]["music"]
    assert [(p_["name"], p_["format"]) for p_ in prog] == [("Guest A", "Recorded"), ("Guest B", "Archive"),
                                                           ("Guest C", "Recorded")]   # station screens are not sets (18 Dec)
    assert "file:" not in str(prog)                                                    # never the input


def test_two_independent_lanes(lenv):
    client, outbox, pg = lenv
    client.app.state.final_schedule_days = 400      # the schedule is final: changes are emailed at once (22 Dec rule)
    rid = verified(client, outbox, fmt="live_av_set")
    vj = verified(TestClient(client.app), outbox, email="vj@example.com")
    s = staff_of(client, outbox)
    ev = str(rows(pg, "SELECT id FROM event")[0]["id"])
    D = sd("2026-12-18T")
    # VJ-01: a featured VJ across three music slots, with no music parent.
    for a, b, src in (("19:00", "20:00", "live/artist-a"), ("20:00", "21:00", "live/artist-b"), ("21:00", "22:00", "file:set1")):
        assert slot(s, ev, "music", D + a, D + b, src, reg=rid).status_code == 303
    r = slot(s, ev, "visual", D + "19:00", D + "22:00", "visual:collection:calm", reg=vj)
    assert "error" not in r.headers["location"]
    # Overlap in one lane is refused; the other lane is unaffected.
    r = slot(s, ev, "music", D + "21:30", D + "22:30", "live/artist-a")
    assert "overlaps another music slot" in urllib.parse.unquote(r.headers["location"])
    assert "error" in slot(s, ev, "visual", D + "18:00", D + "19:30", "visual:auto").headers["location"]
    assert "error" in slot(s, ev, "visual", D + "18:00", D + "18:30", "visual:../../etc").headers["location"]
    # VJ-03: change the visual lane; music revisions stay as they were.
    rows(pg, "UPDATE event SET reply_by = now() - interval '3 days' RETURNING 1")   # ...and the line-up was due (rounds 19-20)
    vslot = rows(pg, "SELECT id FROM programme_slot WHERE lane = 'visual'")[0]["id"]
    before = rows(pg, "SELECT id, revision, starts_at FROM programme_slot WHERE lane = 'music' ORDER BY starts_at")
    rows(pg, "UPDATE event_registration SET status = 'confirmed', slot_starts_at = %s WHERE id = %s RETURNING 1", sd("2026-12-19T03:00:00+00:00"), vj)
    slot(s, ev, "visual", D + "19:00", D + "20:30", "visual:collection:calm", reg=vj, slot_id=str(vslot), expected_revision="1")
    after = rows(pg, "SELECT id, revision, starts_at FROM programme_slot WHERE lane = 'music' ORDER BY starts_at")
    assert before == after
    assert len(mails(outbox, "vj@example.com", "moved")) == 1
    assert slot(s, ev, "visual", D + "20:30", D + "22:00", "visual:auto").status_code == 303     # second VJ's lane slot fits now
    # The engine gets both lanes in its schedule.
    rows(pg, "UPDATE event SET starts_at = now() RETURNING 1")
    rows(pg, "UPDATE programme_slot SET starts_at = starts_at - (timestamptz '" + sd('2026-12-19') + " 03:00+00' - now()), "
             "ends_at = ends_at - (timestamptz '" + sd('2026-12-19') + " 03:00+00' - now()) RETURNING 1")
    sched = telemetry(client, {}).json()["schedule"]
    assert sorted(x["lane"] for x in sched) == ["music", "music", "music", "visual", "visual"]
    m = [x for x in sched if x["lane"] == "music"]
    assert m[0]["name"] == "Kerri Chandler" and m[0]["source"] == "live/artist-a"
    # The engine reports what it carried out: actual start is recorded.
    cur = next(x for x in sched if x["lane"] == "visual" and x["start"] <= time.time() < x["end"])
    key = f"{cur['id']}:{cur['rev']}"
    current = {"id": cur["id"], "source": cur["source"], "rev": cur["rev"]}
    observed = {"current": current, "applied": key, "confirmed": key}
    actual = lambda: rows(pg, "SELECT actual_start FROM programme_slot WHERE id = %s", cur["id"])[0]["actual_start"]
    # A scheduled or attempted selection is not proof that it aired.
    for state, on_air in (
        ({"current": current, "applied": key}, {"video": "visual:player", "stopped": False}),
        ({**observed, "confirmed": None}, {"video": "visual:player", "stopped": False}),
        ({**observed, "held": "selection refused"}, {"video": "visual:player", "stopped": False}),
        ({**observed, "held": "engine in Manual"}, {"video": "visual:player", "stopped": False}),
        (observed, {"video": "visual:player", "stopped": True}),
        (observed, {"video": "safe:slate", "stopped": False}),
        (observed, None),
        ({**observed, "current": {**current, "source": "visual:auto"}}, {"video": "visual:player", "stopped": False}),
        ({**observed, "current": {**current, "rev": 1}, "applied": f"{cur['id']}:1", "confirmed": f"{cur['id']}:1"},
         {"video": "visual:player", "stopped": False}),
        ({**observed, "confirmed": key + "0"}, {"video": "visual:player", "stopped": False}),
    ):
        telemetry(client, {"timeline": {"visual": state}, "on_air": on_air})
        assert actual() is None
    telemetry(client, {"timeline": {"visual": observed}, "on_air": {"video": "visual:player", "stopped": False}})
    first_observed = actual()
    assert first_observed
    telemetry(client, {"timeline": {"visual": observed}, "on_air": {"video": "visual:player", "stopped": False}})
    assert actual() == first_observed
    # Routine cancellation cannot modify an on-air slot.
    rejected=slot(s, ev, "visual", "", "", "", slot_id=cur["id"], action="cancel", expected_revision="2")
    assert "locked" in rejected.headers["location"]
    assert rows(pg, "SELECT status FROM programme_slot WHERE id = %s", cur["id"])[0]["status"] == "planned"
    resp = s.get("/staff/programme", follow_redirects=False)
    page = resp.text
    assert resp.status_code == 200, (resp.status_code, resp.headers.get("location"))
    assert "Music" in page and "Visuals" in page and "Add a visual slot" in page


def test_monthly_cadence_and_next_show(lenv):
    from club66_sync.programme import next_show, second_to_last_friday
    from zoneinfo import ZoneInfo
    assert second_to_last_friday(2026, 12) == 18 and second_to_last_friday(2027, 1) == 22 and second_to_last_friday(2027, 2) == 19
    assert second_to_last_friday(2027, 4) == 23        # April 2027 has five Fridays: 2, 9, 16, 23, 30
    pt = ZoneInfo("America/Los_Angeles")
    assert next_show(datetime(2026, 12, 19, 4, 0, tzinfo=timezone.utc)) == datetime(2027, 1, 22, 19, 0, tzinfo=pt)
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    r = s.post("/staff/events/next", data={"csrf": csrf(s, "/staff/programme"), "title": "January Session"}, follow_redirects=False)
    assert r.headers["location"].endswith("event=2027-01-22")
    ev = rows(pg, "SELECT * FROM event WHERE slug = '2027-01-22'")[0]
    assert ev["title"] == "January Session" and ev["starts_at"].astimezone(pt).hour == 19
    assert ev["reply_by"].astimezone(pt).date().isoformat() == "2027-01-13"
    assert client.get("/join/2027-01-22").status_code == 200


# ------------------------------------------------------------------ guest VJs (Visual Programming addendum 06)
def vj_signup(client, email="lumen@example.com", name="Lumen", fmt="vj_live", **extra):
    base = dict(role="visual", reel_link="https://vimeo.com/lumen", visual_tools="TouchDesigner", rights_ok="1")
    base.update(extra)
    return signup(client, email=email, name=name, fmt=fmt, **base)


def test_vj_signup_is_picture_only_and_needs_clearance(env):
    client, outbox, pg = env
    page = client.get("/join/2026-12-18?as=vj").text
    assert 'value="visual" checked' in page and 'value="vj_live"' in page and "Picture only; we carry the music" in page and "Reel or portfolio" in page
    assert vj_signup(client, fmt="live_av_set").status_code == 422             # a VJ cannot pick a music type
    assert signup(client, fmt="vj_live").status_code == 422                    # nor a musician a VJ type
    r = vj_signup(client, rights_ok="")
    assert r.status_code == 422 and "cleared to use" in r.text
    assert vj_signup(client, reel_link="javascript:alert(1)").status_code == 422
    assert vj_signup(client, visuals="own_vj", vj_name="X", vj_email="x@example.com").status_code == 200
    client.get(link(mails(outbox, "lumen@example.com")[0], "verify"))
    reg, = rows(pg, "SELECT format::text, visuals::text, vj_email, reel_link, visual_tools, visual_rights_ok_at IS NOT NULL AS ok, "
                    "nominated_by FROM event_registration")
    assert reg == dict(format="vj_live", visuals="club66", vj_email=None, reel_link="https://vimeo.com/lumen",
                       visual_tools="TouchDesigner", ok=True, nominated_by=None)
    assert "Guest VJ" in mails(outbox, STAFF, "New signup")[0]["text"]
    me = client.get("/me").text
    assert "Live VJ feed" in me and "Tracklist" not in me and "Visuals</dt>" not in me


def test_staff_invites_nominated_vj_and_the_link_is_made_only_for_that_email(lenv):
    client, outbox, pg = lenv
    signup(client, fmt="live_audio_set", visuals="own_vj", vj_name="Lumen", vj_email="Lumen@example.com")
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))
    rid = str(rows(pg, "SELECT id FROM event_registration")[0]["id"])
    assert not mails(outbox, "Lumen@example.com")                                # nomination alone sends nothing
    s = staff_of(client, outbox)
    assert "Invite nominated VJ" in s.get("/staff").text
    s.post(f"/staff/registrations/{rid}/invite-vj", data={"csrf": csrf(s, "/staff")})
    inv, = mails(outbox, "Lumen@example.com")
    assert "Kerri Chandler" in inv["subject"] and "picture only" in inv["text"]
    url = re.search(r"https://sync\.test(/join/2026-12-18\?as=vj&n=[0-9a-f-]{36})", inv["text"]).group(1)
    assert f"n={rid}" in url
    # Someone else using the invitation link is not linked to Kerri, and is told so instead of being signed up unlinked
    # without a word (round-13 review); signing up on their own is the way on.
    other = TestClient(client.app)
    r = vj_signup(other, email="else@example.com", name="Else", nominated=rid)
    assert r.status_code == 422 and "This invitation was sent to another address (l\u2022\u2022\u2022@example.com)" in r.text
    assert "lumen@example.com" not in r.text.lower()                          # said masked, never in full
    assert 'href="/join/2026-12-18?as=vj">Sign up as a VJ on your own instead</a>' in r.text and "Please fix 1 thing " in r.text
    assert vj_signup(other, email="else@example.com", name="Else").status_code == 200
    vjc = TestClient(client.app)
    assert "asked for you as their VJ" in vjc.get(url).text and "sent to (l\u2022\u2022\u2022@example.com)" in vjc.get(url).text
    assert vj_signup(vjc, email="lumen@example.com", nominated=rid).status_code == 200
    vjc.get(link(mails(outbox, "lumen@example.com")[0], "verify"))
    by = {r["stage_name"]: r["nominated_by"] for r in rows(pg, "SELECT stage_name, nominated_by FROM event_registration")}
    assert str(by["Lumen"]) == rid and by["Else"] is None
    lumen = rows(pg, "SELECT id FROM event_registration WHERE stage_name = 'Lumen'")[0]["id"]
    assert "signed up as Lumen" in s.get(f"/staff?sel={rid}").text
    assert "<dt>Nominated by</dt><dd>Kerri Chandler" in s.get(f"/staff?sel={lumen}").text
    assert "vj_nominated_by" in s.get("/staff/export.csv?event=2026-12-18").text
    # An invitation the musician has since dropped is a plain VJ signup, with its own set length.
    rows(pg, "UPDATE event_registration SET visuals = 'club66', vj_email = NULL WHERE id = %s RETURNING 1", rid)
    page = TestClient(client.app).get(url).text
    assert "asked for you as their VJ" not in page and 'name="requested_minutes"' in page


def test_vj_gets_only_vj_inputs_and_a_window_from_the_programme(lenv):
    client, outbox, pg = lenv
    vj_signup(client)
    client.get(link(mails(outbox, "lumen@example.com")[0], "verify"))
    rid = str(rows(pg, "SELECT id FROM event_registration")[0]["id"])
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    later = (datetime.now(timezone.utc) + timedelta(hours=5)).astimezone(PT_ZONE)
    rows(pg, "UPDATE event SET starts_at = now() + interval '3 hours', ends_at = NULL RETURNING 1")   # slots belong to their show (round 22)
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": later.strftime("%Y-%m-%dT%H:%M")})
    assert "Your visuals: " in mails(outbox, "lumen@example.com", "Confirmed")[0]["text"]
    assert rows(pg, "SELECT ingest_input FROM event_registration")[0]["ingest_input"] == "live/vj-a"   # given on confirming
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-a"})   # a musician's input: refused
    assert rows(pg, "SELECT ingest_input FROM event_registration")[0]["ingest_input"] == "live/vj-a"
    staff_page = s.get("/staff").text
    assert "VJ A" in staff_page and f'value="input:live/artist-a"' not in staff_page.split(f'id="r-{rid}"')[1].split("</tr>")[0]
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/vj-a"})
    # Slot time is 5 hours away: the window opens 2 hours before it. A planned visual slot in 1 hour moves it.
    g = telemetry(client, {}).json()["grants"]["live/vj-a"]
    assert g[0]["from"] > datetime.now(timezone.utc).timestamp() + 3600 * 2.5
    ev = str(rows(pg, "SELECT id FROM event")[0]["id"])
    soon = datetime.now(timezone.utc) + timedelta(hours=1)
    fmt_ = lambda d: d.astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M")
    assert "error" not in slot(s, ev, "visual", fmt_(soon), fmt_(soon + timedelta(minutes=45)), "live/vj-a", reg=rid).headers["location"]
    g = telemetry(client, {}).json()["grants"]
    assert list(g) == ["live/vj-a"] and g["live/vj-a"][0]["name"] == "Lumen"
    assert abs(g["live/vj-a"][0]["until"] - (soon + timedelta(minutes=75)).timestamp()) < 61
    page = client.get(f"/me/registrations/{rid}/live").text
    assert "srt://34.1.2.3:9003?" in page and "Not used: picture only" in page and "your visuals" in page


# ------------------------------------------------------------------ Event Studio and public API (experience addendum)
def studio_post(s, slug, **data):
    return s.post(f"/staff/events/{slug}", data={"csrf": csrf(s, f"/staff/events/{slug}"), **data}, follow_redirects=False)


def test_event_studio_publishes_only_public_fields(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    s = staff_of(client, outbox)
    ev = str(rows(pg, "SELECT id FROM event WHERE slug = '2026-12-18'")[0]["id"])
    slot(s, ev, "music", sd("2026-12-18T19:00"), sd("2026-12-18T20:00"), "live/artist-a", reg=rid)
    anon = TestClient(client.app)
    assert anon.get("/public/v1/events").json()["events"] == []                        # drafts never leave
    assert anon.get("/public/v1/events/2026-12-18").status_code == 404
    assert anon.get("/live/2026-12-18").status_code == 404
    r = studio_post(s, "2026-12-18", action="save", title="TWO YEARS <b>", series="Friday Sessions", edition="1",
                    description="Two years of CLUB66.", public_slug="two-years", starts=sd("2026-12-18T19:00"), ends=sd("2026-12-18T23:00"))
    assert "Saved" in urllib.parse.unquote(r.headers["location"])
    assert anon.get("/public/v1/events/two-years").status_code == 404                  # saved, still draft
    studio_post(s, "2026-12-18", action="approve")
    studio_post(s, "2026-12-18", action="publish")
    e = anon.get("/public/v1/events/two-years", headers={"Origin": "https://club66.tv"})
    assert e.status_code == 200 and e.headers["access-control-allow-origin"] == "https://club66.tv"
    body = e.json()
    assert body["title"] == "TWO YEARS <b>" and body["series"] == "Friday Sessions" and body["url"].endswith("/live/two-years")
    assert body["programme"]["music"][0]["name"] == "Kerri Chandler" and body["programme"]["music"][0]["link"] is None
    raw = e.text
    for private in ("@", "live/artist", "srt", "ingest", "staff_note", "registration"):
        assert private not in raw, private
    assert "access-control-allow-origin" not in anon.get("/public/v1/events", headers={"Origin": "https://evil.example"}).headers
    page = anon.get("/live/two-years")
    assert page.status_code == 200 and 'og:title" content="CLUB66 — Friday Sessions · TWO YEARS &lt;b&gt;"' in page.text
    # Photosensitivity warning on the event page and in the API (Director, 20 Dec: warn, not block).
    assert '<p class="notice">Contains flashing lights and strobe effects.</p>' in page.text
    assert anon.get("/public/v1/events/two-years").json()["photosensitivity"] == "Contains flashing lights and strobe effects."
    assert "<b>" not in page.text and "default-src 'none'" in page.headers["content-security-policy"]
    ics = anon.get("/public/v1/events/two-years.ics").text
    day = sd("2026-12-19").replace("-", "")
    assert f"DTSTART:{day}T030000Z" in ics and f"DTEND:{day}T070000Z" in ics
    # Consent: the link appears only when the contributor allows a public profile.
    rows(pg, "UPDATE event_registration SET public_profile_ok = true, public_link = 'https://soundcloud.com/kerri' RETURNING 1")
    assert anon.get("/public/v1/events/two-years").json()["programme"]["music"][0]["link"] == "https://soundcloud.com/kerri"
    # Edits to a published event are held, not public, until "Publish changes" (round-11 reviews; db/027). The site keeps
    # the published version meanwhile; it is not taken off.
    before = anon.get("/public/v1/events/two-years").json()
    r = studio_post(s, "2026-12-18", action="save", title="TWO YEARS (NEW)", public_slug="two-years", starts=sd("2026-12-18T20:00"),
                    series="Friday Sessions", edition="1")
    assert "not public yet" in urllib.parse.unquote(r.headers["location"])
    held = anon.get("/public/v1/events/two-years").json()
    assert held["title"] == before["title"] and held["starts_at"] == before["starts_at"]          # still the published version
    page = s.get("/staff/events/2026-12-18").text
    assert "Unpublished changes" in page and 'value="TWO YEARS (NEW)"' in page and "Publish changes" in page
    assert rows(pg, "SELECT publish_state FROM event WHERE slug='2026-12-18'")[0]["publish_state"] == "published"
    studio_post(s, "2026-12-18", action="publish_changes")
    now_ = anon.get("/public/v1/events/two-years").json()
    assert now_["title"] == "TWO YEARS (NEW)" and now_["starts_at"] != before["starts_at"]
    assert rows(pg, "SELECT pending FROM event WHERE slug='2026-12-18'")[0]["pending"] is None
    studio_post(s, "2026-12-18", action="save", title="TWO YEARS (DISCARD ME)", public_slug="two-years", starts=sd("2026-12-18T20:00"),
                series="Friday Sessions", edition="1")
    studio_post(s, "2026-12-18", action="discard_changes")                                     # discard: back to published
    assert anon.get("/public/v1/events/two-years").json()["title"] == "TWO YEARS (NEW)"
    studio_post(s, "2026-12-18", action="save", title="TWO YEARS", public_slug="two-years", starts=sd("2026-12-18T20:00"),
                series="Friday Sessions", edition="1")
    studio_post(s, "2026-12-18", action="publish_changes")                                     # and back, published
    assert anon.get("/public/v1/events/two-years").json()["title"] == "TWO YEARS"
    assert rows(pg, "SELECT pending FROM event WHERE slug='2026-12-18'")[0]["pending"] is None
    whats = [h["what"] for h in rows(pg, "SELECT history FROM event WHERE slug='2026-12-18'")[0]["history"]]
    assert "edited (held until published)" in whats and "published changes" in whats and "discarded unpublished changes" in whats
    studio_post(s, "2026-12-18", action="withdraw")
    assert anon.get("/public/v1/events/two-years").status_code == 404
    # Duplicate: details and graphics, never people, approval or publication.
    r = studio_post(s, "2026-12-18", action="duplicate")
    new = r.headers["location"].split("/staff/events/")[1].split("?")[0]
    d = rows(pg, "SELECT publish_state, title, series, edition, registration_open FROM event WHERE slug = %s", new)[0]
    assert d == dict(publish_state="draft", title="TWO YEARS", series="Friday Sessions", edition=2, registration_open=False)
    assert not rows(pg, "SELECT 1 FROM event_registration r JOIN event e ON e.id = r.event_id WHERE e.slug = %s", new)
    assert len(rows(pg, "SELECT history FROM event WHERE slug = '2026-12-18'")[0]["history"]) >= 6


def _png(w, h, color=(200, 30, 30)):
    import io
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", (w, h), color).save(b, "PNG"); return b.getvalue()


def test_flyer_upload_replace_and_public_use(lenv):
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    anon = TestClient(client.app)
    up = lambda data, name="f.png": s.post("/staff/events/2026-12-18/flyer", data={"csrf": csrf(s, "/staff/events/2026-12-18")},
                                            files={"flyer": (name, data, "image/png")}, follow_redirects=False)
    assert "refused" in urllib.parse.unquote(up(b"not an image", "x.png").headers["location"])
    assert "400 pixels" in urllib.parse.unquote(up(_png(200, 200)).headers["location"])
    assert anon.post("/staff/events/2026-12-18/flyer", files={"flyer": ("f.png", _png(1080, 1350), "image/png")},
                     follow_redirects=False).status_code == 303                       # not signed in: nothing saved
    assert rows(pg, "SELECT flyer_version FROM event WHERE slug = '2026-12-18'")[0]["flyer_version"] == 0
    assert "Flyer saved" in urllib.parse.unquote(up(_png(1080, 1350)).headers["location"])
    r = rows(pg, "SELECT flyer_version, flyer_w, flyer_h, length(flyer_share) AS n FROM event WHERE slug = '2026-12-18'")[0]
    assert (r["flyer_version"], r["flyer_w"], r["flyer_h"]) == (1, 1080, 1350) and r["n"] > 0
    assert s.get("/staff/events/2026-12-18/flyer.jpg").headers["content-type"] == "image/jpeg"
    # Not public until the event is.
    assert anon.get("/public/v1/events/2026-12-18/flyer.jpg").status_code == 404
    # The signup link's preview shows the flyer only while signup is open (or once published): a lineup poster
    # used as the flyer must not leak from the date-like address of a closed, unpublished event.
    flyer = bytes(rows(pg, "SELECT flyer_share FROM event WHERE slug = '2026-12-18'")[0]["flyer_share"])
    assert anon.get("/join/2026-12-18/share.jpg").content == flyer                     # signup open: the flyer
    rows(pg, "UPDATE event SET registration_state = 'closed' WHERE slug = '2026-12-18' RETURNING id")
    closed = anon.get("/join/2026-12-18/share.jpg")
    assert closed.status_code == 200 and closed.content != flyer                       # the plain CLUB66 card
    studio_post(s, "2026-12-18", action="save", title="TWO YEARS", public_slug="two-years", starts=sd("2026-12-18T19:00"))
    studio_post(s, "2026-12-18", action="approve"); studio_post(s, "2026-12-18", action="publish")
    assert anon.get("/join/2026-12-18/share.jpg").content == flyer                     # published: the flyer again
    ev = anon.get("/public/v1/events").json()
    e = ev["events"][0]
    assert e["image"].endswith("/public/v1/events/two-years/flyer.jpg?v=1") and e["share_image"].endswith("share.jpg?v=1")
    assert ev["server_time"].endswith("Z")                                             # the countdown runs on this clock
    img = anon.get("/public/v1/events/two-years/flyer.jpg?v=1")
    assert img.status_code == 200 and img.content[:2] == b"\xff\xd8" and "86400" in img.headers["cache-control"]
    from PIL import Image
    import io
    assert Image.open(io.BytesIO(anon.get("/public/v1/events/two-years/share.jpg?v=1").content)).size == (1200, 630)
    page = anon.get("/live/two-years").text
    assert 'og:image" content="' in page and "share.jpg?v=1" in page and 'class="flyer"' in page and 'id="count"' in page
    # Replace on a published event: held until "Publish changes" (round-11 fourth review), then a new version and a new
    # address; remove: held the same way, then back to the CLUB66 image.
    assert "not public yet" in urllib.parse.unquote(up(_png(1200, 1200, (10, 10, 10))).headers["location"])
    assert anon.get("/public/v1/events/two-years").json()["image"].endswith("flyer.jpg?v=1")         # still the published one
    assert "New flyer, not public yet" in s.get("/staff/events/2026-12-18/artwork").text
    assert s.get("/staff/events/2026-12-18/flyer.jpg?kind=pending").status_code == 200
    studio_post(s, "2026-12-18", action="publish_changes")
    assert anon.get("/public/v1/events/two-years").json()["image"].endswith("flyer.jpg?v=2")
    assert "server_time" in anon.get("/public/v1/events/two-years").json()
    s.post("/staff/events/2026-12-18/flyer", data={"csrf": csrf(s, "/staff/events/2026-12-18"), "action": "remove"})
    assert anon.get("/public/v1/events/two-years").json()["image"].endswith("flyer.jpg?v=2")         # held
    studio_post(s, "2026-12-18", action="publish_changes")
    assert anon.get("/public/v1/events/two-years").json()["image"] is None
    assert "/public/v1/events/two-years/share.jpg" in anon.get("/live/two-years").text      # the CLUB66 card instead
    from PIL import Image as _I
    assert _I.open(io.BytesIO(anon.get("/public/v1/events/two-years/share.jpg").content)).size == (1200, 630)
    # Signup links preview well too: a share image and a solid icon (never the outlined bare logo).
    j = anon.get("/join/2026-12-18").text
    assert 'og:image" content="' in j and "/join/2026-12-18/share.jpg" in j and 'apple-touch-icon" href="/icon.png"' in j
    assert anon.get("/join/2026-12-18/share.jpg").headers["content-type"] == "image/jpeg"
    assert anon.get("/icon.png").content[:4] == b"\x89PNG"


def test_station_state_follows_the_engine_not_the_clock(lenv):
    client, outbox, pg = lenv
    rows(pg, "UPDATE event SET publish_state = 'published', approved_at = now(), public_slug = 'now-show', "
             "starts_at = now() - interval '5 minutes', ends_at = now() + interval '2 hours' RETURNING 1")
    anon = TestClient(client.app)
    st = lambda: anon.get("/public/v1/station").json()
    assert st()["state"] == "starting" and st()["live"] is False                   # scheduled, nothing confirmed
    rows(pg, "UPDATE event SET starts_at = now() - interval '30 minutes' RETURNING 1")
    assert st()["state"] == "interrupted"                                          # should be on, not confirmed
    on = {"output": {"state": "connected"}, "public_output": True, "on_air": {"video": "live/artist-a", "audio": "live/artist-a", "stopped": False},
          "timeline": {"music": {"current": {"id": "x", "name": "Kerri Chandler"}}, "visual": {"current": {"id": "y", "name": "VJ slot", "credit": "Lumen"}}}}
    telemetry(client, on)
    s_ = st()
    assert s_["state"] == "live" and s_["now"] == {"music": "Kerri Chandler", "visual": "Lumen"} and s_["verified_at"]
    telemetry(client, {**on, "public_output": False})                              # a private bandwidth test
    assert st()["state"] == "interrupted"
    telemetry(client, {**on, "on_air": {**on["on_air"], "stopped": True}})
    assert st()["live"] is False
    # Two destinations: Twitch on a private test, Mixcloud connected and public -> live; Mixcloud switched off -> not.
    telemetry(client, {**on, "output": {"state": "connected"}, "outputs": [{"id": "twitch"}, {"id": "mixcloud"}], "public_output": True})
    assert st()["live"] is True
    telemetry(client, {**on, "outputs": [{"id": "twitch"}, {"id": "mixcloud", "off": True}], "public_output": False})
    assert st()["live"] is False
    telemetry(client, on)
    client.app.state.live["at"] = time.time() - 30                                  # reports went stale
    assert st()["state"] == "interrupted" and st()["now"] == {"music": None, "visual": None}
    rows(pg, "UPDATE event SET starts_at = now() - interval '5 hours', ends_at = now() - interval '1 hour' RETURNING 1")
    assert st()["state"] == "concluded"


def test_graphics_packages_are_text_only_versioned_and_need_approval(lenv):
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    gp = lambda **d: s.post("/staff/graphics", data={"csrf": csrf(s, "/staff/events/2026-12-18"), "event": "2026-12-18", **d},
                            follow_redirects=False)
    r = gp(name="Two Years", sub_line="<script>x</script>", card_label="Now playing", intermission="Back soon", accent="red")
    assert "text only" in urllib.parse.unquote(r.headers["location"]) and not rows(pg, "SELECT 1 FROM graphics_revision")
    assert "only {title}" in urllib.parse.unquote(gp(name="Two Years", sub_line="{password}", card_label="x", intermission="y").headers["location"])
    gp(name="Two Years", sub_line="Club66 · {series} · {edition} · {date}", card_label="On air", intermission="Next set soon", accent="red", auto_card_s="15")
    pid = str(rows(pg, "SELECT id FROM graphics_package")[0]["id"])
    rows(pg, "UPDATE event SET series = 'Friday Sessions', edition = NULL, starts_at = now() + interval '1 hour', "
             "publish_state = 'approved', approved_at = now() RETURNING 1")
    studio_post(s, "2026-12-18", action="save", title="TWO YEARS", public_slug="2026-12-18",
                starts=(datetime.now(timezone.utc) + timedelta(hours=1)).astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M"), package=f"{pid}:1",
                series="Friday Sessions")
    rows(pg, "UPDATE event SET publish_state = 'approved', approved_at = now() RETURNING 1")
    assert telemetry(client, {}).json()["package"] is None                          # revision 1 not approved yet
    gp(action="approve", package_id=pid, revision="1")
    pkg = telemetry(client, {}).json()["package"]
    assert pkg["card_label"] == "On air" and pkg["accent"] == "red" and pkg["auto_card_s"] == 15
    assert pkg["card_sub"].startswith("Club66 · Friday Sessions · ") and "· ·" not in pkg["card_sub"]   # empty {edition} leaves no gap
    gp(package_id=pid, sub_line="Changed", card_label="X", intermission="Y")         # revision 2: the event stays on 1
    assert telemetry(client, {}).json()["package"]["card_label"] == "On air"
    assert "On air" in s.get("/staff/events/2026-12-18/graphics").text


# ------------------------------------------------------------------ audience notifications (experience addendum 07, EX-08)
def test_subscribe_double_opt_in_unsubscribe_and_reminders_once(lenv):
    client, outbox, pg = lenv
    anon = TestClient(client.app)
    r = anon.post("/public/v1/subscribe", json={"email": "fan@example.com", "timezone": "Europe/Berlin"}, headers={"Origin": "https://club66.tv"})
    assert r.json()["ok"] and r.headers["access-control-allow-origin"] == "https://club66.tv"
    assert anon.post("/public/v1/subscribe", json={"email": "not-an-email"}).json()["ok"]       # same answer, nothing stored
    sub, = rows(pg, "SELECT id, status, purpose FROM subscriber")
    assert sub["status"] == "pending" and sub["purpose"] == "transmission_notifications"
    m, = mails(outbox, "fan@example.com")
    confirm = re.search(r"https://sync\.test(/s/confirm/\S+)", m["text"]).group(1)
    assert "Confirmed" not in anon.get(confirm.replace(confirm[-4:], "0000")).text
    assert "on the list" in anon.get(confirm).text
    assert rows(pg, "SELECT status FROM subscriber")[0]["status"] == "confirmed"
    # Reminders: only for published events, once per person, event and kind; pending people get nothing.
    anon.post("/public/v1/subscribe", json={"email": "later@example.com"})
    rows(pg, "UPDATE event SET starts_at = now() + interval '22 hours', series = 'Friday Sessions', public_slug = 'two-years' RETURNING 1")
    assert client.app.state.send_reminders() == 0                                      # draft: no reminders
    rows(pg, "UPDATE event SET publish_state = 'published', approved_at = now() RETURNING 1")
    assert client.app.state.send_reminders() == 1 and client.app.state.send_reminders() == 0
    rem = mails(outbox, "fan@example.com", "Tomorrow")
    assert len(rem) == 1 and "where you are" in rem[0]["text"] and "club66.tv/live/two-years" in rem[0]["text"]
    assert rem[0]["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert not mails(outbox, "later@example.com", "Tomorrow")
    # Unsubscribe: a GET (mail scanner) changes nothing; the button (POST) does; later reminders skip them.
    unsub = re.search(r"https://sync\.test(/s/unsubscribe/\S+)", rem[0]["text"]).group(1)
    anon.get(unsub)
    assert rows(pg, "SELECT status FROM subscriber WHERE email = 'fan@example.com'")[0]["status"] == "confirmed"
    assert "Unsubscribed" in anon.post(unsub).text
    rows(pg, "UPDATE event SET starts_at = now() + interval '5 minutes' RETURNING 1")
    assert client.app.state.send_reminders() == 0
    assert rows(pg, "SELECT count(*) AS n FROM subscriber_delivery")[0]["n"] == 1


def test_import_takes_only_lists_whose_consent_covers_transmissions(lenv):
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    rows(pg, "INSERT INTO subscriber (email, status, source, consent_evidence, unsubscribed_at) VALUES "
             "('gone@example.com', 'unsubscribed', 'club66.tv', 'x', now()) RETURNING 1")
    up = lambda form, body: s.post("/staff/audience/import", data={"csrf": csrf(s, "/staff/audience"), "form_name": form},
                                   files={"file": ("export.csv", body, "text/csv")}, follow_redirects=False)
    r = up("signup", "email,created_at\na@example.com,2026-10-01\nb@example.com,2026-10-02\n")
    assert "Held back 2" in urllib.parse.unquote(r.headers["location"])
    assert not rows(pg, "SELECT 1 FROM subscriber WHERE email IN ('a@example.com', 'b@example.com')")
    r = up("live-notify", "email,created_at\nfan1@example.com,2026-09-12\nFAN1@example.com,2026-09-13\nnope\ngone@example.com,2026-09-01\n")
    assert "Imported 1; skipped 3" in urllib.parse.unquote(r.headers["location"])
    got = rows(pg, "SELECT email, status, consent_evidence FROM subscriber ORDER BY email")
    assert [(g["email"], g["status"]) for g in got] == [("fan1@example.com", "confirmed"), ("gone@example.com", "unsubscribed")]
    assert "GET NOTIFIED" in got[0]["consent_evidence"] and "2026-09-12" in got[0]["consent_evidence"]
    assert not mails(outbox, "fan1@example.com")                                       # importing sends nothing
    page = s.get("/staff/audience").text
    assert "held back 2" in page and "imported 1" in page


def test_staff_resources_need_sign_in_and_come_from_configuration(env, pg):
    client, outbox, _ = env
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF], secure_cookies=False,
                     staff_resources=(("Raw uploads (Drive)", "https://drive.google.com/drive/folders/x"), ("Bad", "javascript:alert(1)")))
    c = TestClient(app)
    assert c.get("/staff/resources", follow_redirects=False).status_code == 303
    page = staff_client(c, outbox).get("/staff/resources").text
    assert "Raw uploads (Drive)" in page and "drive.google.com" in page and "javascript:" not in page


# ------------------------------------------------------------------ partner marks (Partner Marks addendum, PM-01..PM-07)
DIRECTOR = "director@club66.test"
GOOD_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><title>+S</title><path d="M0 0h10v10H0z" fill="#000"/></svg>'


@pytest.fixture()
def penv2(env, tmp_path):
    _, outbox, pg = env
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF, DIRECTOR],
                     secure_cookies=False, link_token=LINK, director_emails=(DIRECTOR,))
    c = TestClient(app)
    with __import__("psycopg").connect(pg, autocommit=True) as k:
        k.execute("TRUNCATE placement_metric, delivery_log, placement, disclosure, campaign, sponsor CASCADE")
    return c, outbox, pg


def signed_in(client, outbox, email):
    s = TestClient(client.app)
    s.post("/login", data={"csrf": csrf(s, "/login?staff_login=true"), "email": email, "staff_login": "1"})
    follow_signin(s, link(mails(outbox, email, "staff sign-in")[-1], "session"))
    return s


def test_svg_marks_are_sanitised():
    from club66_sync.partners import clean_svg
    assert "<path" in clean_svg(GOOD_SVG)
    for bad in (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
                b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0" onload="alert(1)"/></svg>',
                b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="http://www.w3.org/1999/xlink"><image x:href="https://evil/x.png"/></svg>',
                b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0" fill="url(https://evil/#a)"/></svg>',
                b'<!DOCTYPE svg [<!ENTITY x "y">]><svg xmlns="http://www.w3.org/2000/svg"/>',
                b'<svg xmlns="http://www.w3.org/2000/svg"><foreignObject/></svg>'):
        with pytest.raises(Exception):
            clean_svg(bad)


def test_partner_mark_off_until_every_approval_then_safe_link_and_measured(penv2):
    client, outbox, pg = penv2
    staff, director = signed_in(client, outbox, STAFF), signed_in(client, outbox, DIRECTOR)
    post = lambda who, path, **d: who.post(path, data={"csrf": csrf(who, "/staff/partners"), **d},
                                           files={"mark": ("m.svg", d.pop("_mark", b""), "image/svg+xml")}, follow_redirects=False)
    post(staff, "/staff/partners/sponsor", name="adsurdam", category="fashion", accessible_name="adsurdam +S",
         relationship="shared ownership", _mark=GOOD_SVG)
    sid = str(rows(pg, "SELECT id FROM sponsor")[0]["id"])
    today = datetime.now(PT_ZONE).date()
    post(staff, "/staff/partners/campaign", sponsor_id=sid, tier="cultural", starts_on=str(today), ends_on=str(today + timedelta(days=30)),
         disclosure="Visual programme supported by adsurdam")
    cid = str(rows(pg, "SELECT id FROM campaign")[0]["id"])
    post(staff, "/staff/partners/placement", campaign_id=cid, surface="website", url="https://surdam.us/",
         accessible_name="adsurdam +S, opens surdam.us", disclosure_text="Visual programme supported by adsurdam", states="upcoming,live,offline")
    post(staff, "/staff/partners/placement", campaign_id=cid, surface="broadcast", disclosure_text="Visual programme supported by", destinations="twitch")
    pid = str(rows(pg, "SELECT id FROM placement WHERE surface = 'website'")[0]["id"])
    anon = TestClient(client.app)
    shown = lambda: anon.get("/public/v1/placements").json()["placements"]
    rows(pg, "UPDATE event SET publish_state = 'published', approved_at = now(), starts_at = now() + interval '2 days' RETURNING 1")
    # Every gate: campaign approval (director only), mark approval (director only), verification, switch.
    assert shown() == []
    post(staff, "/staff/partners/campaign", campaign_id=cid, action="submit")
    r = post(staff, "/staff/partners/campaign", campaign_id=cid, action="approve")
    assert "Only a director" in urllib.parse.unquote(r.headers["location"])
    post(director, "/staff/partners/campaign", campaign_id=cid, action="approve")
    assert shown() == []
    r = post(staff, "/staff/partners/placement", placement_id=pid, action="enable")
    assert "Verify the placement" in urllib.parse.unquote(r.headers["location"])
    post(staff, "/staff/partners/placement", placement_id=pid, action="verify")
    post(staff, "/staff/partners/placement", placement_id=pid, action="enable")
    assert shown() == []                                                                # mark not approved yet
    post(director, "/staff/partners/sponsor", sponsor_id=sid, action="approve_mark")
    p, = shown()
    assert p["disclosure"] == "Visual programme supported by adsurdam" and p["alt"].startswith("adsurdam")
    assert p["href"] == f"https://sync.test/go/{pid}"
    m = anon.get(p["mark"].replace("https://sync.test", ""))
    assert m.status_code == 200 and m.headers["content-type"].startswith("image/svg+xml") and "sandbox" in m.headers["content-security-policy"]
    # Allowlisted redirect only: approved address while eligible; never an address from the request.
    r = anon.get(f"/go/{pid}?url=https://evil.example/", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "https://surdam.us/"
    assert anon.get("/go/00000000-0000-0000-0000-000000000000", follow_redirects=False).headers["location"] == "https://club66.tv/"
    anon.post(f"/public/v1/placements/{pid}/rendered"); anon.post(f"/public/v1/placements/{pid}/rendered?test=1")
    # Suppress is latched; the website stops at once and the link goes home.
    post(staff, "/staff/partners/placement", placement_id=pid, action="suppress")
    assert shown() == [] and anon.get(f"/go/{pid}", follow_redirects=False).headers["location"] == "https://club66.tv/"
    post(staff, "/staff/partners/placement", placement_id=pid, action="resume")
    assert len(shown()) == 1
    # Website on with the broadcast credit off (PM-02): the broadcast placement is not verified or on.
    assert telemetry(client, {"destination": "twitch"}).json()["sponsor"] is None
    bid = str(rows(pg, "SELECT id FROM placement WHERE surface = 'broadcast'")[0]["id"])
    post(staff, "/staff/partners/placement", placement_id=bid, action="verify"); post(staff, "/staff/partners/placement", placement_id=bid, action="enable")
    sp = telemetry(client, {"destination": "twitch"}).json()["sponsor"]
    assert sp["id"] == bid and sp["name"] == "adsurdam" and sp["destinations"] == ["twitch"]
    assert telemetry(client, {"destination": "mixcloud"}).json()["sponsor"] is None     # not permitted there
    # Delivery from the engine's reports: on, then off.
    telemetry(client, {"destination": "twitch", "sponsor_layer": {"id": bid, "since": time.time() - 30}})
    telemetry(client, {"destination": "twitch", "sponsor_layer": {"id": None, "suppressed": True}})
    dl = rows(pg, "SELECT ended_by, extract(epoch FROM off_at - on_at) AS s FROM delivery_log")[0]
    assert dl["ended_by"] == "operator" and 25 < float(dl["s"]) < 60
    # Revoked or expired: off everywhere at once.
    post(staff, "/staff/partners/campaign", campaign_id=cid, action="revoke")
    assert shown() == [] and telemetry(client, {"destination": "twitch"}).json()["sponsor"] is None
    rep = staff.get("/staff/partners/report.csv").text.splitlines()
    web = next(l for l in rep if ",website," in l)
    assert ",1,1,1.0000,,1," in web and web.endswith('"viewers, attention, sales"'), web   # test traffic excluded, counted apart
    assert "not viewers" in rep[0] and "not people" in rep[0]


def test_exclusive_category_conflict_blocks_approval(penv2):
    client, outbox, pg = penv2
    staff, director = signed_in(client, outbox, STAFF), signed_in(client, outbox, DIRECTOR)
    post = lambda who, path, **d: who.post(path, data={"csrf": csrf(who, "/staff/partners"), **d}, follow_redirects=False)
    today = datetime.now(PT_ZONE).date()
    for name in ("Brand A", "Brand B"):
        post(staff, "/staff/partners/sponsor", name=name, category="audio")
    a, b = [str(r["id"]) for r in rows(pg, "SELECT id FROM sponsor ORDER BY name")]
    post(staff, "/staff/partners/campaign", sponsor_id=a, starts_on=str(today), ends_on=str(today + timedelta(days=10)), disclosure="Supported by A", exclusive="1")
    post(staff, "/staff/partners/campaign", sponsor_id=b, starts_on=str(today + timedelta(days=5)), ends_on=str(today + timedelta(days=20)), disclosure="Supported by B")
    ca, cb = [str(r["id"]) for r in rows(pg, "SELECT c.id FROM campaign c JOIN sponsor s ON s.id = c.sponsor_id ORDER BY s.name")]
    for c_ in (ca, cb):
        post(staff, "/staff/partners/campaign", campaign_id=c_, action="submit")
    post(director, "/staff/partners/campaign", campaign_id=ca, action="approve")
    r = post(director, "/staff/partners/campaign", campaign_id=cb, action="approve")
    assert "overlaps an exclusive campaign" in urllib.parse.unquote(r.headers["location"])
    assert rows(pg, "SELECT lifecycle FROM campaign WHERE id = %s", cb)[0]["lifecycle"] == "pending"


# ------------------------------------------------------------------ acquired visuals review in the portal
def test_visual_review_from_portal_relays_decisions_to_engine(lenv):
    client, outbox, pg = lenv
    rows(pg, "DELETE FROM visual_decision RETURNING 1"); rows(pg, "DELETE FROM visual_preview RETURNING 1")
    s = staff_of(client, outbox)
    jpg = base64.b64encode(b"\xff\xd8\xff" + b"0" * 100).decode()
    rev = [{"id": "nebmotion-birdwave", "title": "Birdwave", "credit": "Visuals: Neb Motion", "duration_s": 5.0, "descriptors": ["retro"],
            "photosensitive_safe": True, "photosensitive_check": "max 2.00 flashes/s", "evidence": "Neb Motion licence", "sha256": "dd5c72fe",
            "source": "nebmotion", "item": "80s", "approved": False, "rejected": False},
           {"id": "fixture-strobe", "title": "Strobe", "credit": "Visuals: X", "duration_s": 4.0, "descriptors": [],
            "photosensitive_safe": False, "photosensitive_check": "max 4.88 flashes/s", "evidence": "x", "sha256": "b120",
            "source": "x", "item": "y", "approved": False, "rejected": False}]
    reply = telemetry(client, {"visual_review": rev}).json()
    assert reply["need_previews"] == ["nebmotion-birdwave", "fixture-strobe"] and reply["visual_decisions"] == []
    telemetry(client, {"visual_review": rev, "visual_previews": {"nebmotion-birdwave": jpg, "bad": "not-base64!"}})
    page = s.get("/staff/visuals").text
    assert "Birdwave" in page and "Strobe" not in page.split('class="vg"')[1] and "Approve all 1 that can play" in page
    assert "Failed flash check <b>1</b>" in page and "Flash check FAILED" in s.get("/staff/visuals?show=failed").text
    assert "Birdwave" not in s.get("/staff/visuals?show=all&q=strobe").text.split('class="vg"')[1]
    assert s.get("/staff/visuals/preview/nebmotion-birdwave.jpg").content.startswith(b"\xff\xd8\xff")
    assert TestClient(client.app).get("/staff/visuals/preview/nebmotion-birdwave.jpg").status_code == 404   # staff only
    # Approve all: only the clip that passed the flash check is sent; the strobe never is.
    s.post("/staff/visuals", data={"csrf": csrf(s, "/staff/visuals"), "all_safe": "1"})
    s.post("/staff/visuals", data={"csrf": csrf(s, "/staff/visuals"), "asset": "fixture-strobe", "decision": "approve"})
    dec = telemetry(client, {"visual_review": rev}).json()["visual_decisions"]
    assert [(d["asset"], d["decision"], d["actor"]) for d in dec] == [("nebmotion-birdwave", "approve", STAFF)]
    assert "waiting for the engine to confirm" in s.get("/staff/visuals?show=all").text
    # Several at once: the strobe is refused even when chosen with others.
    r = s.post("/staff/visuals", data={"csrf": csrf(s, "/staff/visuals"), "decision": "approve", "pick": ["fixture-strobe"], "back": "?show=all"},
               follow_redirects=False)
    assert "can+never+be+approved" in r.headers["location"] and r.headers["location"].startswith("/staff/visuals?show=all")
    # The engine confirms: nothing more is sent.
    telemetry(client, {"visual_review": rev, "visual_review_acks": [dec[0]["id"]]})
    assert telemetry(client, {"visual_review": rev}).json()["visual_decisions"] == []
    # Flash policy "warn" on the engine (Director, 20 Dec): it reports the measured strobe as approvable; the portal
    # shows it as flashing, lets it be approved and relays the decision.
    rev[1]["approvable"] = True
    telemetry(client, {"visual_review": rev})
    page = s.get("/staff/visuals").text
    assert "Flashing: may play" in page and "Failed flash check <b>0</b>" in page
    s.post("/staff/visuals", data={"csrf": csrf(s, "/staff/visuals"), "asset": "fixture-strobe", "decision": "approve"})
    dec = telemetry(client, {"visual_review": rev}).json()["visual_decisions"]
    assert [(d["asset"], d["decision"]) for d in dec] == [("fixture-strobe", "approve")]


def test_a_recorded_sets_permissions_come_from_its_upload(lenv):
    """Staff UX review, 20 Dec: the archive page and the cutter's file read only the green-room answers, so a recorded
    set whose upload allowed keeping and publishing showed "No" and would have been withheld."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="prerecorded_mix", email="mix@example.com")
    s = staff_of(client, outbox)
    s.post(f"/staff/registrations/{rid}", data={"csrf": csrf(s, "/staff"), "action": "confirm", "slot": sd("2026-12-18T21:00"),
                                                "email_choice": "1"})
    page = s.get("/staff/archive").text
    assert "Recording not received yet: counts as No" in page
    assert s.get("/staff/archive-permissions.json?event=2026-12-18").json() == {"Kerri Chandler": False}
    rows(pg, "INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, "
             "technical_status, rights_status, rights_live, rights_archive, rights_publish, rights_declared_at, completed_at) "
             "VALUES (%s,'recording',1,'o/1','mix.wav','audio/wav',1000,'received','approved','approved',true,true,true,now(),now()) "
             "RETURNING 1", rid)
    page = s.get("/staff/archive").text
    assert "with their upload" in page and page.count("s-confirmed") >= 2
    assert s.get("/staff/archive-permissions.json?event=2026-12-18").json() == {"Kerri Chandler": True}


def test_archive_permissions_page_is_readable(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    s = staff_of(client, outbox)
    empty = s.get("/staff/archive").text
    assert "No confirmed artists for this show yet" in empty and 'aria-current="page"' in empty   # staff nav stays
    slot = (datetime.now(timezone.utc) + timedelta(hours=1)).astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M")
    s.post(f"/staff/registrations/{rid}", data={"csrf": csrf(s, "/staff"), "action": "confirm", "slot": slot})
    page = s.get("/staff/archive").text
    assert "Kerri Chandler" in page and "Live DJ set, on camera" in page and "Not answered, so not kept" in page and "Artists can change their answer any time" in page
    assert "/staff/archive?event=2026-12-18" in s.get("/staff").text


# ---------------------------------------------------------------- staff operations (UX addendum 03; team brief)
def _staff_client(app, outbox, email):
    s = TestClient(app)
    s.post("/login", data={"csrf": csrf(s, "/login?staff_login=true"), "email": email, "staff_login": "1"})
    follow_signin(s, link(mails(outbox, email, "staff sign-in")[-1], "session"))
    return s


def test_roles_shape_navigation_without_locking_anyone_out(pg, tmp_path):
    outbox = tmp_path / "outbox"
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF, "partner@club66.test"],
                     secure_cookies=False, director_emails=(STAFF,))
    d, p = _staff_client(app, outbox, STAFF), _staff_client(app, outbox, "partner@club66.test")
    # Before any role is assigned, everyone sees everything.
    nav = p.get("/staff/today").text
    assert 'href="/staff/partners"' in nav and 'href="/staff"' in nav and "Emergency" in nav
    # Only a director can assign roles.
    assert "Only a director" in p.get("/staff/team").text
    r = p.post("/staff/team", data={"csrf": csrf(p, "/staff/team"), "partner@club66.test:director": "1"}, follow_redirects=True)
    assert "Only a director can change roles" in r.text
    d.post("/staff/team", data={"csrf": csrf(d, "/staff/team"), f"{STAFF}:director": "1", f"{STAFF}:programming": "1",
                                "partner@club66.test:partnerships": "1", "partner@club66.test:name": "Pat"})
    assert rows(pg, "SELECT roles FROM staff_member WHERE email = 'partner@club66.test'")[0]["roles"] == ["partnerships"]
    page = p.get("/staff/today").text
    main = page.split('class="main"')[1].split("</div>")[0]
    assert 'href="/staff/partners"' in main and 'href="/staff"' not in main      # signups moved to More, not removed
    assert 'href="/staff"' in page.split('class="menu"')[1] and "Emergency" in page
    assert p.get("/staff").status_code == 200                                     # still reachable
    att = page.split('id="att-h"')[1].split("</section>")[0]                          # zero counts fold into one line
    assert "Nothing waiting: placements." in att and "signup" not in att


def test_tracker_milestones_owner_and_activity(env):
    client, outbox, pg = env
    s = _staff_client(client.app, outbox, STAFF)
    s.get("/staff/today")                                                          # the next show gets its milestones
    ms = rows(pg, "SELECT milestone, t_minus, due_at, status FROM staff_task ORDER BY t_minus DESC")
    assert ms[0]["milestone"] == "publish" and len(ms) == 12          # with "Final schedules emailed" (round 19)
    ev = rows(pg, "SELECT id, starts_at, reply_by, recordings_due FROM event WHERE slug = '2026-12-18'")[0]
    due = {m["milestone"]: m["due_at"] for m in ms}
    assert due["show"] == ev["starts_at"]
    # Re-score after round 2: line-up and files follow the show's own deadlines, not T-14 and T-7.
    # Two days after signups close, never after T-1, never before signups close (round-17 review), never after the show.
    assert due["lineup"] == min(max(min(ev["reply_by"] + timedelta(days=2), ev["starts_at"] - timedelta(days=1)), ev["reply_by"]), ev["starts_at"])
    assert due["files"] == min(ev["recordings_due"] + timedelta(days=1), ev["starts_at"] - timedelta(days=1))
    rows(pg, "UPDATE event SET recordings_due = recordings_due - interval '1 day' WHERE id = %s RETURNING 1", ev["id"])
    s.get("/staff/today")
    assert len(rows(pg, "SELECT id FROM staff_task")) == 12                         # never duplicated
    assert rows(pg, "SELECT due_at FROM staff_task WHERE milestone = 'files'")[0]["due_at"] == due["files"] - timedelta(days=1)
    tid = rows(pg, "SELECT id FROM staff_task WHERE milestone = 'lineup'")[0]["id"]
    s.post(f"/staff/tasks/{tid}", data={"csrf": csrf(s, "/staff/tasks"), "due": "2026-12-10", "back": "/staff/tasks"})
    rows(pg, "UPDATE event SET reply_by = reply_by - interval '1 day' WHERE id = %s RETURNING 1", ev["id"])
    s.get("/staff/today")
    assert rows(pg, "SELECT due_at FROM staff_task WHERE id = %s", tid)[0]["due_at"].astimezone(timezone.utc).date().isoformat() == "2026-12-11"   # a hand date stays
    tok = csrf(s, "/staff/tasks")
    s.post(f"/staff/tasks/{tid}", data={"csrf": tok, "owner": STAFF, "back": "/staff/tasks"})
    s.post(f"/staff/tasks/{tid}", data={"csrf": tok, "status": "blocked", "next_action": "Waiting on two replies", "back": "/staff/tasks"})
    t = rows(pg, "SELECT owner_email, status, next_action, updated_by FROM staff_task WHERE id = %s", tid)[0]
    assert (t["owner_email"], t["status"], t["next_action"], t["updated_by"]) == (STAFF, "blocked", "Waiting on two replies", STAFF)
    acts = [a["what"] for a in rows(pg, "SELECT what FROM staff_activity WHERE subject = %s ORDER BY id", f"task:{tid}")]
    assert acts == ["due date", f"owner {STAFF}", "status Blocked, next action"]
    assert "Line-up confirmed" in s.get("/staff/tasks?who=me").text
    assert "Line-up confirmed" in s.get("/staff/today").text                       # Your work
    assert "Line-up confirmed" in s.get("/staff/tasks?show=blocked").text
    assert "Line-up confirmed" not in s.get("/staff/tasks?who=unowned").text
    s.post("/staff/tasks", data={"csrf": tok, "title": "Order gaffer tape", "due": "2026-12-10", "owner": "nobody@x.test"})
    nt = rows(pg, "SELECT owner_email, due_at FROM staff_task WHERE title = 'Order gaffer tape'")[0]
    assert nt["owner_email"] is None and nt["due_at"].astimezone(timezone.utc).date().isoformat() == "2026-12-11"  # 6 pm Pacific
    # Open redirect refused.
    r = s.post(f"/staff/tasks/{tid}", data={"csrf": tok, "status": "done", "back": "https://evil.example/"}, follow_redirects=False)
    assert r.headers["location"].startswith("/staff/tasks")


def test_signup_owner_and_palette_search(env):
    client, outbox, pg = env
    signup(client)
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))
    s = _staff_client(client.app, outbox, STAFF)
    rid = rows(pg, "SELECT id FROM event_registration")[0]["id"]
    s.post(f"/staff/registrations/{rid}/owner", data={"csrf": csrf(s, "/staff"), "owner": "me"})
    assert rows(pg, "SELECT owner_email FROM event_registration")[0]["owner_email"] == STAFF
    res = s.get("/staff/search.json?q=kerri").json()["results"]
    hit = next(r for r in res if r["kind"] == "Signup")
    assert hit["label"] == "Kerri Chandler" and f"sel={rid}" in hit["href"]
    assert any(r["label"] == "Tracker" for r in s.get("/staff/search.json?q=track").json()["results"])
    assert client.get("/staff/search.json?q=kerri").status_code == 403              # artists cannot search staff data
    # Event dates in Pacific: the show starts 03:00 UTC, which is the evening before on the West Coast.
    from zoneinfo import ZoneInfo
    ev = rows(pg, "SELECT title, starts_at FROM event")[0]
    hit = next(r for r in s.get("/staff/search.json?q=" + ev["title"].split()[0]).json()["results"] if r["kind"] == "Event")
    local = ev["starts_at"].astimezone(ZoneInfo("America/Los_Angeles"))
    assert local.date() != ev["starts_at"].astimezone(timezone.utc).date() and hit["detail"] == local.strftime("%a %-d %b %Y")


def test_signups_list_search_filters_next_step_and_activity(env):
    client, outbox, pg = env
    signup(client, email="kerri@example.com", name="Kerri Chandler")
    signup(client, email="aisha@example.com", name="Aisha Devi", genres="Experimental")
    for m in mails(outbox):
        if "verify" in m["text"]:
            client.get(link(m, "verify"))
    s = _staff_client(client.app, outbox, STAFF)
    ids = {r["stage_name"]: str(r["id"]) for r in rows(pg, "SELECT id, stage_name FROM event_registration")}
    page = s.get("/staff?q=aisha").text
    lst = page.split('class="list"')[1].split("</ul>")[0]
    assert "Aisha Devi" in lst and "Kerri Chandler" not in lst and "1 signup matching" in page and "Clear filters" in page
    assert "Kerri Chandler" not in s.get("/staff?kind=vj").text.split('class="list"')[1].split("</ul>")[0]
    # Selected signup: one next step, the rest under More actions.
    d = s.get(f"/staff?sel={ids['Kerri Chandler']}").text
    nxt = d.split('class="next"')[1]
    assert "Confirm Kerri Chandler" in nxt and "Email Kerri Chandler their time" in nxt and "More actions" in nxt
    r = s.post(f"/staff/registrations/{ids['Kerri Chandler']}", data={"csrf": csrf(s, "/staff"), "action": "confirm",
               "slot": sd("2026-12-18T19:00")}, follow_redirects=False)
    assert f"sel={ids['Kerri Chandler']}" in r.headers["location"] and "done=Confirmed" in r.headers["location"]
    d = s.get(r.headers["location"]).text
    assert "Confirmed: email sent" in d and "confirmed for " + (_date(2026, 12, 18) + _td(days=SHIFT_DAYS)).strftime('%A %-d %B %Y') + ", 7:00 PM PST" in d
    assert "Ready for the show" in d.split('class="next"')[1] or "connect" in d.split('class="next"')[1]
    # Owner filter.
    s.post(f"/staff/registrations/{ids['Aisha Devi']}/owner", data={"csrf": csrf(s, "/staff"), "owner": "me"})
    mine = s.get("/staff?owner=me").text.split('class="list"')[1].split("</ul>")[0]
    assert "Aisha Devi" in mine and "Kerri Chandler" not in mine


def test_milestones_check_themselves_and_reopen(env):
    client, outbox, pg = env
    s = _staff_client(client.app, outbox, STAFF)
    s.get("/staff/today")
    st = lambda k: rows(pg, "SELECT status, updated_by FROM staff_task WHERE milestone = %s", k)[0]
    assert st("graphics")["status"] == "done"                 # station default graphics
    assert st("files")["status"] == "todo"                    # nobody confirmed yet: nothing counts as checked
    assert st("lineup")["status"] == "todo"
    rows(pg, "UPDATE event SET publish_state = 'published', approved_at = now(), approved_by = 'x' WHERE slug = '2026-12-18' RETURNING 1")
    s.get("/staff/today")
    assert st("publish") == {"status": "done", "updated_by": "system"}
    assert "done automatically: published on club66.tv" in [a["what"] for a in rows(pg, "SELECT what FROM staff_activity")]
    rows(pg, "UPDATE event SET publish_state = 'withdrawn' WHERE slug = '2026-12-18' RETURNING 1")
    s.get("/staff/tasks")
    assert st("publish")["status"] == "todo"                  # reopened: no longer true
    # A person's "done" is never undone by the system.
    tid = rows(pg, "SELECT id FROM staff_task WHERE milestone = 'publish'")[0]["id"]
    s.post(f"/staff/tasks/{tid}", data={"csrf": csrf(s, "/staff/tasks"), "status": "done", "back": "/staff/tasks"})
    s.get("/staff/today")
    assert st("publish") == {"status": "done", "updated_by": STAFF}


def test_permanent_registration_calendar(env):
    """Artist Sync spec 03 (director, 5 Dec): /join lists open sessions from the event record, nothing else."""
    client, outbox, pg = env
    import psycopg
    with psycopg.connect(pg, autocommit=True) as c:
        for slug, title, days, state, deadline_days, fmts in (
                ("2027-01-22", "JANUARY", 47, "open", 30, None),
                ("2027-02-19", "FEBRUARY", 75, "open", 60, ["prerecorded_mix", "vj_recorded"]),
                ("2027-03-26", "MARCH", 110, "unpublished", 100, None),
                ("2027-04-23", "APRIL", 140, "closed", 130, None),
                ("2027-05-21", "MAY", 170, "withdrawn", 160, None),
                ("2027-06-18", "JUNE (DEADLINE PASSED)", 200, "open", -1, None)):
            c.execute("INSERT INTO event (slug, title, starts_at, reply_by, registration_state, registration_open, registration_formats) "
                      "VALUES (%s, %s, now() + %s * interval '1 day', now() + %s * interval '1 day', %s, %s, %s)",
                      (slug, title, days, deadline_days, state, state == "open", fmts))
    page = client.get("/join").text
    lst = page.split('aria-label="Sessions open for signup"')[1].split("</ul>")[0]
    assert all(t in lst for t in ("TWO YEARS", "JANUARY", "FEBRUARY")) and lst.index("TWO YEARS") < lst.index("JANUARY") < lst.index("FEBRUARY")
    assert not any(t in page for t in ("MARCH", "APRIL", "MAY", "DEADLINE PASSED"))       # unpublished, closed, withdrawn, past deadline
    assert 'data-utc=' in lst and "end of day Pacific" in lst and '<dd class="lead-local"><span class="pt">' in lst and 'class="local deadline-local" data-utc=' in lst and 'href="/join/2027-01-22"' in lst
    assert "Kerri" not in page                                                             # never the line-up
    assert client.get("/", follow_redirects=False).headers["location"] == "/join"
    # December 18's own link is unchanged; unpublished and closed events take no registrations.
    assert "Sign up" in client.get("/join/2026-12-18").text
    assert "is closed" in client.get("/join/2027-03-26").text and "is closed" in client.get("/join/2027-05-21").text
    # Formats are per event: February offers recorded formats only, and a live format is refused there.
    feb = client.get("/join/2027-02-19").text
    assert 'value="prerecorded_mix"' in feb and 'value="live_av_set"' not in feb
    r = client.post("/join/2027-02-19", data=dict(csrf=csrf(client, "/join/2027-02-19"), stage_name="X", email="x@example.com",
                                                  format="live_av_set", requested_minutes="60"))
    assert r.status_code == 422
    # Verified application, then the same profile reused for another session, with independent registrations.
    signup(client)
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))                  # confirms and signs the artist in
    jan = client.get("/join/2027-01-22").text
    assert 'value="Kerri Chandler"' in jan and "Filled in from your last signup" in jan
    r = client.post("/join/2027-01-22", data=dict(csrf=csrf(client, "/join/2027-01-22"), stage_name="Kerri Chandler",
                    email="kerri@example.com", city="Berlin", tz="Europe/Berlin", format="live_audio_set", requested_minutes="60"),
                    follow_redirects=False)
    assert r.headers["location"].startswith("/me")
    regs = rows(pg, "SELECT e.slug, r.status FROM event_registration r JOIN event e ON e.id = r.event_id ORDER BY e.starts_at")
    assert [(x["slug"], x["status"]) for x in regs] == [("2026-12-18", "registered"), ("2027-01-22", "registered")]
    assert "You've signed up" in client.get("/join").text
    # No duplicate: applying again updates the same registration.
    client.post("/join/2027-01-22", data=dict(csrf=csrf(client, "/join/2027-01-22"), stage_name="Kerri C", email="kerri@example.com",
                format="live_audio_set", requested_minutes="60"))
    assert len(rows(pg, "SELECT id FROM event_registration WHERE lower(email) = 'kerri@example.com'")) == 2


def test_future_invitation_list_is_its_own_consent(env):
    client, outbox, pg = env
    rows(pg, "UPDATE event SET registration_state = 'closed', registration_open = false RETURNING 1")
    page = client.get("/join").text
    assert "No sessions are open for signup right now" in page
    tok = csrf(client, "/join")
    client.post("/join/interest", data={"csrf": tok, "email": "new@example.com"})                 # no consent tick: nothing
    assert not rows(pg, "SELECT id FROM invite_interest")
    r = client.post("/join/interest", data={"csrf": tok, "email": "new@example.com", "consent": "1"}, follow_redirects=False)
    assert r.headers["location"] == "/join?sent=1#future", r.headers["location"]
    i = rows(pg, "SELECT id, status FROM invite_interest")[0]
    assert i["status"] == "pending" and not rows(pg, "SELECT id FROM subscriber")                 # never the audience list
    confirm = re.search(r"https://sync\.test(/join/interest/confirm/\S+)", mails(outbox, "new@example.com")[0]["text"]).group(1)
    client.get(confirm)
    assert rows(pg, "SELECT status FROM invite_interest")[0]["status"] == "confirmed"
    assert client.get(confirm.replace("confirm/", "confirm/x")).status_code in (400, 404)
    # Staff open January and tell them once.
    rows(pg, "INSERT INTO event (slug, title, starts_at, reply_by, registration_state, registration_open) "
             "VALUES ('2027-01-22', 'JANUARY', now() + interval '47 days', now() + interval '30 days', 'open', true) RETURNING 1")
    s = _staff_client(client.app, outbox, STAFF)
    for _ in range(2):
        s.post("/staff/events/2027-01-22/invite-interested", data={"csrf": csrf(s, "/staff/events/2027-01-22")})
    inv = mails(outbox, "new@example.com", "Signup open: JANUARY")
    assert len(inv) == 1 and "Stop these emails" in inv[0]["text"]


def test_portal_ships_its_own_typeface(env):
    client, _, _ = env
    page = client.get("/join/2026-12-18").text
    assert '/fonts/inter.css' in page and "--font:'Helvetica Neue','Inter'" in page + shared(client)
    css = client.get("/fonts/inter.css")
    assert css.status_code == 200 and "unicode-range" in css.text and "inter-cyrillic-400-normal.woff2" in css.text
    f = client.get("/fonts/inter-latin-400-normal.woff2")
    assert f.status_code == 200 and f.content[:4] == b"wOF2" and "max-age" in f.headers["cache-control"]
    assert client.get("/fonts/../app.py").status_code == 404 and client.get("/fonts/LICENSE-inter.txt").status_code == 404


def test_event_studio_graphics_take_and_rollback(env):
    client, outbox, pg = env
    s = _staff_client(client.app, outbox, STAFF)
    tok = csrf(s, "/staff/events/2026-12-18")
    s.post("/staff/graphics", data={"csrf": tok, "event": "2026-12-18", "name": "Two Years", "card_label": "Now playing",
                                     "sub_line": "First", "intermission": "Back soon", "accent": "ink", "auto_card_s": "20"})
    pid = str(rows(pg, "SELECT id FROM graphics_package")[0]["id"])
    for rev, sub in ((1, None), (2, "Second")):
        if sub:
            s.post("/staff/graphics", data={"csrf": tok, "event": "2026-12-18", "package_id": pid, "card_label": "Now playing",
                                             "sub_line": sub, "intermission": "Back soon", "accent": "ink", "auto_card_s": "20"})
        s.post("/staff/graphics", data={"csrf": tok, "event": "2026-12-18", "package_id": pid, "revision": str(rev), "action": "approve"})
    s.post("/staff/graphics", data={"csrf": tok, "event": "2026-12-18", "package_id": pid, "revision": "2", "action": "take"})
    assert rows(pg, "SELECT graphics_revision FROM event WHERE slug = '2026-12-18'")[0]["graphics_revision"] == 2
    page = s.get("/staff/events/2026-12-18/graphics").text                      # the Graphics tab (amendment 01)
    assert "Roll back to r1" in page and "Chosen" in page
    r = s.post("/staff/graphics", data={"csrf": tok, "event": "2026-12-18", "package_id": pid, "revision": "1", "action": "take"},
               follow_redirects=False)
    assert "rolled+back" in r.headers["location"].replace("%20", "+") or "rolled back" in r.headers["location"]
    assert rows(pg, "SELECT graphics_revision FROM event WHERE slug = '2026-12-18'")[0]["graphics_revision"] == 1
    hist = rows(pg, "SELECT history FROM event WHERE slug = '2026-12-18'")[0]["history"]
    assert any("rolled back to revision 1" in (h.get("what") or "") for h in hist)
    # An unapproved revision can never be taken.
    s.post("/staff/graphics", data={"csrf": tok, "event": "2026-12-18", "package_id": pid, "card_label": "x", "sub_line": "Third",
                                     "intermission": "y", "accent": "ink", "auto_card_s": "20"})
    s.post("/staff/graphics", data={"csrf": tok, "event": "2026-12-18", "package_id": pid, "revision": "3", "action": "take"})
    assert rows(pg, "SELECT graphics_revision FROM event WHERE slug = '2026-12-18'")[0]["graphics_revision"] == 1


def test_discovered_visuals_are_never_playable_and_shortlisting_asks_the_creator(lenv):
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    disc = [{"key": "youtube:abcDEF12345", "source": "beeple", "title": "Everydays 4000", "published": "2026-11-30T10:00:00Z",
             "preview": "https://www.youtube.com/watch?v=abcDEF12345"},
            {"key": "youtube:zzzZZZ99999", "source": "beeple", "title": "Spiral", "published": "2026-10-01T10:00:00Z",
             "preview": "https://www.youtube.com/watch?v=zzzZZZ99999"}]
    telemetry(client, {"visual_review": [], "visual_discovery": disc})
    page = s.get("/staff/visuals").text
    assert "Discovered <b>2</b>" in page
    d = s.get("/staff/visuals?show=discovered").text
    assert "Everydays 4000" in d and "Watch on YouTube" in d and "nothing here is downloaded".lower() in d.lower()
    assert 'name="decision" value="approve"' not in d                     # nothing to approve or play
    tok = csrf(s, "/staff/visuals?show=discovered")
    s.post("/staff/visuals/discovery", data={"csrf": tok, "key": "youtube:abcDEF12345", "decision": "shortlisted"})
    s.post("/staff/visuals/discovery", data={"csrf": tok, "key": "youtube:zzzZZZ99999", "decision": "dismissed"})
    t = rows(pg, "SELECT title, role FROM staff_task WHERE milestone IS NULL")
    assert len(t) == 1 and "Everydays 4000" in t[0]["title"] and t[0]["role"] == "visuals"
    assert "Discovered <b>0</b>" in s.get("/staff/visuals").text
    s.post("/staff/visuals/discovery", data={"csrf": tok, "key": "youtube:zzzZZZ99999", "decision": "undo"})
    assert "Discovered <b>1</b>" in s.get("/staff/visuals").text
    # An item the engine never reported cannot be decided.
    s.post("/staff/visuals/discovery", data={"csrf": tok, "key": "youtube:notreported1", "decision": "shortlisted"})
    assert len(rows(pg, "SELECT key FROM visual_discovery_decision")) == 1


def test_staff_add_artist_is_private_duplicate_safe_and_requires_verification(env):
    client, outbox, pg = env
    path = "/staff/add-artist"
    event = "2026-12-18"
    assert client.get(path, params={"event": event}, follow_redirects=False).status_code == 303
    s = staff_client(client, outbox)
    assert "+ Add artist" in s.get("/staff").text
    assert "+ Add artist" in s.get("/staff/programme").text
    tok = csrf(s, path + "?event=" + event)
    data = dict(csrf=tok, event=event, stage_name="Manual Artist", email="manual@example.com",
                format="live_audio_set", requested_minutes="60", staff_note="Private outreach note")
    assert client.post(path, data=data, follow_redirects=False).status_code == 303
    assert s.post(path, data={**data, "csrf": "bad"}, follow_redirects=False).status_code == 303
    assert not rows(pg, "SELECT id FROM event_registration")
    rows(pg, "UPDATE event SET registration_open=false WHERE slug=%s RETURNING id", event)
    r = s.post(path, data=data, follow_redirects=False)
    assert r.status_code == 303
    reg = rows(pg, "SELECT * FROM event_registration")[0]
    rid = reg["id"]
    assert reg["status"] == "pending_verification" and reg["verified_at"] is None and reg["artist_id"] is None
    assert reg["owner_email"] == STAFF and reg["staff_note"] == "Private outreach note"
    assert not mails(outbox, "manual@example.com")
    assert "staff-added registration" in s.get(r.headers["location"]).text
    duplicate = s.post(path, data={**data, "email": "MANUAL@example.com", "stage_name": "Overwrite"}, follow_redirects=False)
    assert duplicate.status_code == 303
    assert rows(pg, "SELECT stage_name FROM event_registration") == [{"stage_name": "Manual Artist"}]
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T19:00")})
    assert rows(pg, "SELECT status FROM event_registration")[0]["status"] == "pending_verification"
    for _ in range(2):
        s.post(f"/staff/registrations/{rid}/send-verification", data={"csrf": tok})
    invites = mails(outbox, "manual@example.com")
    assert len(invites) == 1
    client.get(link(invites[0], "verify"))
    assert rows(pg, "SELECT status FROM event_registration")[0]["status"] == "registered"
    assert "Private outreach note" not in client.get("/me").text
    assert "Manual Artist" in s.get("/staff/programme").text
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T19:00")})
    assert rows(pg, "SELECT status, staff_note FROM event_registration")[0] == {"status": "confirmed", "staff_note": "Private outreach note"}


def test_staff_add_previously_verified_artist_and_validate_vj_rights(env):
    client, outbox, pg = env
    signup(client)
    client.get(link(mails(outbox, "kerri@example.com")[0], "verify"))
    rows(pg, "INSERT INTO event (slug,title,starts_at,reply_by) VALUES ('manual-test','Manual test',now()+interval '10 days',now()+interval '3 days') RETURNING id")
    s = staff_client(client, outbox)
    path = "/staff/add-artist"
    tok = csrf(s, path + "?event=manual-test")
    data = dict(csrf=tok, event="manual-test", stage_name="Kerri", email="KERRI@example.com",
                format="live_audio_set", requested_minutes="60", invite="1")
    before = len(mails(outbox, "kerri@example.com"))
    assert s.post(path, data=data, follow_redirects=False).status_code == 303
    reg = rows(pg, "SELECT r.* FROM event_registration r JOIN event e ON e.id=r.event_id WHERE e.slug='manual-test'")[0]
    assert reg["status"] == "registered" and reg["verified_at"] and reg["artist_id"]
    assert len(mails(outbox, "kerri@example.com")) == before
    vj = {**data, "stage_name": "Manual VJ", "email": "manualvj@example.com", "format": "vj_live"}
    assert s.post(path, data=vj).status_code == 422
    assert not rows(pg, "SELECT id FROM event_registration WHERE email='manualvj@example.com'")
    assert s.post(path, data={**vj, "rights_ok": "1"}, follow_redirects=False).status_code == 303
    assert len(mails(outbox, "manualvj@example.com")) == 1
    assert rows(pg, "SELECT visual_rights_ok_at FROM event_registration WHERE email='manualvj@example.com'")[0]["visual_rights_ok_at"]


def test_running_order_preview_atomic_swap_and_stale_rejection(lenv):
    client,outbox,pg=lenv
    s=staff_of(client,outbox)
    ev=str(rows(pg,"SELECT id FROM event")[0]["id"])
    D=sd("2026-12-18T")
    slot(s,ev,"music",D+"19:00",D+"19:45","file:a")
    slot(s,ev,"music",D+"20:00",D+"21:00","file:b")
    slot(s,ev,"visual",D+"19:00",D+"21:00","visual:auto")
    original=rows(pg,"SELECT id,lane,source,starts_at,ends_at,revision FROM programme_slot ORDER BY lane,starts_at")
    sel=str(original[0]["id"])
    form={"csrf":csrf(s,"/staff/programme"),"event_id":ev,"lane":"music","selected":sel,
          "operation":"down","minutes":"60","timing":"keep","why":"Artist availability"}
    url="/staff/programme/running-order"
    preview=s.post(url,data={**form,"action":"preview"})
    assert preview.status_code==200,preview.text
    assert "Confirm revision" in preview.text
    expected=re.search(r'name="expected" value="([a-f0-9]{64})"',preview.text).group(1)
    assert rows(pg,"SELECT id,lane,source,starts_at,ends_at,revision FROM programme_slot ORDER BY lane,starts_at")==original
    result=s.post(url,data={**form,"action":"apply","expected":expected},follow_redirects=False)
    assert result.status_code==303 and "error" not in result.headers["location"],result.headers["location"]
    after=rows(pg,"SELECT id,lane,source,starts_at,ends_at,revision FROM programme_slot ORDER BY lane,starts_at")
    assert [x["source"] for x in after[:2]]==["file:b","file:a"]
    assert after[2]==original[2]
    assert all(x["revision"]==2 for x in after[:2])
    stale=s.post(url,data={**form,"action":"apply","expected":expected},follow_redirects=False)
    assert "changed" in urllib.parse.unquote(stale.headers["location"])
    assert rows(pg,"SELECT id,lane,source,starts_at,ends_at,revision FROM programme_slot ORDER BY lane,starts_at")==after


def test_staff_assisted_submission_requires_evidence_and_remains_pending(senv):
    client,outbox,pg,store=senv
    client.app.state.pg=pg
    rid=verified(client,outbox)
    s=staff_of(client,outbox)
    path=f"/staff/registrations/{rid}/submit"
    assert "Staff-assisted files" in s.get(path).text
    tok=csrf(s,path)
    body={"kind":"recording","filename":"staff.wav","size":1024,"rights_live":True}
    endpoint=f"/staff/registrations/{rid}/uploads"
    assert s.post(endpoint,json=body,headers={"x-csrf":tok}).status_code==422
    body.update(permission_evidence="Artist written permission email",asset_provenance="Direct from contributor",
                destination_scope="Twitch DJ Program",staff_attestation=True)
    assert client.post(endpoint,json=body,headers={"x-csrf":csrf(client,"/me")}).status_code==403
    r=s.post(endpoint,json=body,headers={"x-csrf":tok})
    assert r.status_code==200,r.text
    up=r.json()
    upload_chunks(s,up["url"],b"a"*1024,256)
    assert s.post(f"/staff/uploads/{up['id']}/complete",headers={"x-csrf":tok}).json()["ok"]
    sub,=rows(pg,"SELECT * FROM upload")
    assert sub["staff_uploaded_by"]==STAFF and sub["rights_declared_at"] is None
    assert sub["technical_status"]=="pending" and sub["rights_status"]=="pending"
    assert sub["destination_scope"]=="Twitch DJ Program" and sub["md5"]
    s.post(f"/staff/submissions/{up['id']}",data={"csrf":tok,"action":"rights:approved"})
    assert rows(pg,"SELECT rights_status FROM upload")[0]["rights_status"]=="pending"
    s.post(f"/staff/registrations/{rid}/tracklist",data={"csrf":tok,"tracklist":"00:00 Artist - Track"})
    assert rows(pg,"SELECT tracklist_text FROM event_registration")[0]["tracklist_text"]=="00:00 Artist - Track"


def test_manual_continuity_plan_no_automatic_standby_and_stale_revision(lenv):
    client,outbox,pg=lenv
    s=staff_of(client,outbox)
    path="/staff/events/2026-12-18/continuity"
    assert "Continuity &amp; Fallback" in s.get(path).text
    tok=csrf(s,path)
    body={"csrf":tok,"action":"notes","expected_revision":"0","station_notes":"Station slate and approved intermission"}
    assert s.post(path,data={**body,"mode":"auto"}).status_code==422
    assert not rows(pg,"SELECT * FROM event_continuity")
    r=s.post(path,data=body,follow_redirects=False)
    assert r.status_code==303
    row,=rows(pg,"SELECT * FROM event_continuity")
    assert row["mode"]=="manual" and row["revision"]==1
    assert "changed" in urllib.parse.unquote(s.post(path,data=body,follow_redirects=False).headers["location"])
    assert rows(pg,"SELECT revision FROM event_continuity")[0]["revision"]==1
    assert not rows(pg,"SELECT * FROM event_standby")



def test_standby_replacement_is_atomic_and_planning_only(lenv, monkeypatch):
    client,outbox,pg=lenv
    # Separate confirmed artists with valid slots and one current recording each.
    def recording(n):
        artist=TestClient(client.app)
        rid=verified(artist,outbox,email=f"standby{n}@example.com")
        rows(pg,"UPDATE event_registration SET status='confirmed',slot_starts_at=now()+%s*interval '1 hour' WHERE id=%s RETURNING id",n,rid)
        return str(rows(pg,"INSERT INTO upload(registration_id,kind,version,object_name,filename,content_type,size_bytes,"
                           "status,technical_status,rights_status,rights_live,completed_at) "
                           "VALUES (%s,'recording',1,%s,%s,'audio/wav',1024,'received','approved','approved',true,now()) RETURNING id",
                           rid,f"standby-{n}",f"standby-{n}.wav")[0]["id"])
    old,new,other=recording(1),recording(2),recording(3)
    monkeypatch.setattr(client.app.state,"fresh_telemetry",lambda: {"sources": {
        "file:a":{"audio":True,"label":"A"},"file:b":{"audio":True,"label":"B"},"file:c":{"audio":True,"label":"C"}}})
    s=staff_of(client,outbox)
    path="/staff/events/2026-12-18/continuity"
    tok=csrf(s,path)
    base={"csrf":tok,"mode":"manual","destination_scope":"Twitch"}
    def save(**kw):
        return s.post(path,data={**base,**kw},follow_redirects=False)
    assert save(action="add",expected_revision=0,upload_id=old,source_id="file:a",priority=1).status_code==303
    assert save(action="add",expected_revision=1,upload_id=other,source_id="file:c",priority=2).status_code==303
    roster=rows(pg,"SELECT * FROM event_standby ORDER BY priority")
    assert len(roster)==2
    entry=str(roster[0]["id"])
    body={"action":"replace","expected_revision":2,"standby_id":entry,"upload_id":new,"source_id":"file:b","priority":1}
    # A collision or an unknown source must preserve both entries and the revision.
    for change in ({"priority":2},{"source_id":"file:unreported"},{"expected_revision":1},{"standby_id":"00000000-0000-0000-0000-000000000000"}):
        assert save(**{**body,**change}).status_code==303
        assert rows(pg,"SELECT * FROM event_standby ORDER BY priority")==roster
        assert rows(pg,"SELECT revision FROM event_continuity")[0]["revision"]==2
    assert save(**body).status_code==303
    after=rows(pg,"SELECT * FROM event_standby ORDER BY priority")
    assert str(after[0]["id"])==entry and str(after[0]["upload_id"])==new and after[0]["source_id"]=="file:b"
    assert after[1]==roster[1]
    assert rows(pg,"SELECT revision FROM event_continuity")[0]["revision"]==3
    assert "revision 3: replace" in rows(pg,"SELECT what FROM staff_activity ORDER BY id DESC LIMIT 1")[0]["what"]


def test_staff_edit_artist_details_preserves_identity_and_rejects_stale(env):
    client,outbox,pg=env
    signup(client)
    client.get(link(mails(outbox,"kerri@example.com")[0],"verify"))
    reg,=rows(pg,"SELECT * FROM event_registration")
    s=staff_client(client,outbox)
    path=f"/staff/registrations/{reg['id']}/edit"
    form={"csrf":csrf(s,path),"expected":reg["updated_at"].isoformat(),"stage_name":"Updated name","city":"Los Angeles",
          "availability":"After 8 PM","staff_note":"Private","requested_minutes":str(reg["requested_minutes"])}
    assert client.post(path,data=form,follow_redirects=False).status_code==303
    assert s.post(path,data=form,follow_redirects=False).status_code==303
    updated,=rows(pg,"SELECT * FROM event_registration")
    assert updated["stage_name"]=="Updated name" and updated["email"]==reg["email"] and updated["verified_at"]==reg["verified_at"]
    assert updated["staff_note"]=="Private"
    stale=s.post(path,data={**form,"stage_name":"Stale"},follow_redirects=False)
    assert "changed" in stale.headers["location"]
    assert rows(pg,"SELECT stage_name FROM event_registration")[0]["stage_name"]=="Updated name"


def test_staff_edit_format_within_family_releases_live_input_and_refuses_when_scheduled(lenv):
    # Director, 11 Dec: staff correct a registration's format (the MTHD case: live audio -> prerecorded mix) themselves.
    client,outbox,pg=lenv
    rid=verified(client,outbox,fmt="live_audio_set")
    rows(pg,"UPDATE event_registration SET ingest_input='live/artist-a',test_until=now()+interval '1 hour' WHERE id=%s RETURNING id",rid)
    s=staff_of(client,outbox)
    path=f"/staff/registrations/{rid}/edit"
    page=s.get(path)
    assert page.status_code==200 and 'name="format"' in page.text
    assert "Prerecorded mix" in page.text and "Live VJ feed" not in page.text       # music entries see music formats only
    def form(**kw):
        reg,=rows(pg,"SELECT * FROM event_registration WHERE id=%s",rid)
        return {"csrf":csrf(s,path),"expected":reg["updated_at"].isoformat(),"stage_name":reg["stage_name"],"city":reg["city"] or "",
                "availability":reg["availability"] or "","staff_note":reg["staff_note"] or "",
                "requested_minutes":str(reg["requested_minutes"]),**kw}
    # music -> visual is refused, nothing changes
    bad=s.post(path,data=form(format="vj_live"),follow_redirects=False)
    assert bad.status_code==422 and "cannot be switched" in bad.text
    assert rows(pg,"SELECT format FROM event_registration WHERE id=%s",rid)[0]["format"]=="live_audio_set"
    # scheduled: refused until it is out of the running order
    ev,=rows(pg,"SELECT id FROM event WHERE slug='2026-12-18'")
    rows(pg,"INSERT INTO programme_slot(event_id,lane,starts_at,ends_at,source,registration_id,updated_by) "
            "VALUES (%s,'music',now()+interval '1 day',now()+interval '1 day 1 hour','live/artist-a',%s,'test') RETURNING id",ev["id"],rid)
    sched=s.post(path,data=form(format="prerecorded_mix"),follow_redirects=False)
    assert sched.status_code==422 and "running order" in sched.text
    assert rows(pg,"SELECT format FROM event_registration WHERE id=%s",rid)[0]["format"]=="live_audio_set"
    rows(pg,"UPDATE programme_slot SET status='cancelled' RETURNING id")
    # the correction: live audio -> prerecorded mix, the live connection is released, the change is recorded
    ok=s.post(path,data=form(format="prerecorded_mix"),follow_redirects=False)
    assert ok.status_code==303 and "saved" in ok.headers["location"]
    reg,=rows(pg,"SELECT * FROM event_registration WHERE id=%s",rid)
    assert reg["format"]=="prerecorded_mix" and reg["ingest_input"] is None and reg["test_until"] is None
    assert reg["email"]=="kerri@example.com" and reg["verified_at"] is not None
    what=rows(pg,"SELECT what FROM staff_activity ORDER BY id DESC LIMIT 1")[0]["what"]
    assert "format live_audio_set \u2192 prerecorded_mix (live connection released)" in what
    # a form without the field (an older page) keeps the format
    del_form=form(); del_form.pop("format",None)
    assert s.post(path,data={**del_form,"city":"Oakland"},follow_redirects=False).status_code==303
    assert rows(pg,"SELECT format,city FROM event_registration WHERE id=%s",rid)[0]=={"format":"prerecorded_mix","city":"Oakland"}
    # live -> live keeps a fitting input
    rows(pg,"UPDATE event_registration SET format='live_audio_set',ingest_input='live/artist-b' WHERE id=%s RETURNING id",rid)
    assert s.post(path,data=form(format="live_av_set"),follow_redirects=False).status_code==303
    assert rows(pg,"SELECT ingest_input FROM event_registration WHERE id=%s",rid)[0]["ingest_input"]=="live/artist-b"
    # a stale form changes nothing
    stale=form(format="prerecorded_mix"); stale["expected"]="2000-01-01T00:00:00+00:00"
    s.post(path,data=stale,follow_redirects=False)
    assert rows(pg,"SELECT format FROM event_registration WHERE id=%s",rid)[0]["format"]=="live_av_set"


def test_today_readiness_does_not_treat_artwork_as_recording_or_missing_live_input_as_passed(lenv):
    client,outbox,pg=lenv
    rid=verified(client,outbox,fmt="live_audio_set")
    s=staff_of(client,outbox)
    rows(pg,"UPDATE event_registration SET status='confirmed',slot_starts_at=now()+interval '2 days' WHERE id=%s RETURNING id",rid)
    page=s.get("/staff/today")
    assert page.status_code==200
    # One readiness view (Director, 20 Dec): the timeline with the checks' evidence, and one go / no-go line.
    assert "Transmission readiness" not in page.text and "planning checks" not in page.text
    assert "Before go / no-go" in page.text and 'continuity plan <span class="open">not set</span>' in page.text
    assert "live inputs not all set" in page.text                                   # a live artist with no input
    assert rows(pg,"SELECT status FROM staff_task WHERE milestone='tests'")[0]["status"]!="done"


def test_staff_coordinated_intake_without_email_booking_and_later_verification(env):
    client,outbox,pg=env
    s=staff_client(client,outbox)
    path="/staff/add-artist?event=2026-12-18"
    tok=csrf(s,path)
    before=len(mails(outbox))
    form=dict(csrf=tok,event="2026-12-18",stage_name="No Email Artist",
              format="prerecorded_mix",requested_minutes="60",invite="1")
    assert client.post("/staff/add-artist",data=form,follow_redirects=False).status_code==303
    assert s.post("/staff/add-artist",data={**form,"csrf":"bad"},follow_redirects=False).status_code==303
    assert not rows(pg,"SELECT id FROM event_registration")
    assert s.post("/staff/add-artist",data=form,follow_redirects=False).status_code==303
    reg,=rows(pg,"SELECT * FROM event_registration")
    rid=reg["id"]
    assert reg["staff_coordinated"] and reg["status"]=="registered"
    assert reg["email"] is None and reg["verified_at"] is None and reg["artist_id"] is None
    assert len(mails(outbox))==before and not rows(pg,"SELECT * FROM email_token WHERE purpose='verify'")
    assert "Coordinated by staff" in s.get(f"/staff?event=2026-12-18&sel={rid}").text
    assert "No Email Artist" in s.get("/staff/programme?event=2026-12-18").text
    s.post("/staff/add-artist",data={**form,"stage_name":"no email artist"},follow_redirects=False)
    assert len(rows(pg,"SELECT id FROM event_registration"))==1
    s.post(f"/staff/registrations/{rid}/send-verification",data={"csrf":tok})
    s.post(f"/staff/registrations/{rid}",data={"csrf":tok,"action":"confirm","slot":sd("2026-12-18T19:00")})
    reg,=rows(pg,"SELECT * FROM event_registration")
    assert reg["status"]=="confirmed" and reg["verified_at"] is None
    assert len(mails(outbox))==before
    assert "Staff-assisted files" in s.get(f"/staff/registrations/{rid}/submit").text
    attach=f"/staff/registrations/{rid}/attach-email"
    s.post(attach,data={"csrf":"bad","email":"wrong@example.com"},follow_redirects=False)
    assert rows(pg,"SELECT email FROM event_registration")[0]["email"] is None
    s.post(attach,data={"csrf":tok,"email":"real@example.com"},follow_redirects=False)
    s.post(attach,data={"csrf":tok,"email":"other@example.com"},follow_redirects=False)
    reg,=rows(pg,"SELECT * FROM event_registration")
    assert reg["email"]=="real@example.com" and reg["verified_at"] is None and reg["status"]=="confirmed"
    assert len(mails(outbox))==before
    # A public signup for the attached contact cannot replace the staff-managed record.
    other=TestClient(client.app)
    signup(other,email="real@example.com",name="Overwrite")
    assert rows(pg,"SELECT stage_name FROM event_registration")[0]["stage_name"]=="No Email Artist"
    assert "No Email Artist" not in other.get("/me").text
    invitation=mails(outbox,"real@example.com")[0]
    assert other.get(link(invitation,"verify")).status_code==200
    reg,=rows(pg,"SELECT * FROM event_registration")
    assert reg["verified_at"] and reg["artist_id"] and reg["status"]=="confirmed"
    assert "No Email Artist" in other.get("/me").text


def test_staff_coordinated_live_settings_private_and_no_automatic_archive(lenv):
    client,outbox,pg=lenv
    s=staff_of(client,outbox)
    path="/staff/add-artist?event=2026-12-18"
    tok=csrf(s,path)
    s.post("/staff/add-artist",data=dict(csrf=tok,event="2026-12-18",stage_name="Staff live",
           format="live_audio_set",requested_minutes="60",staff_coordinated="1"))
    reg,=rows(pg,"SELECT * FROM event_registration")
    rid=reg["id"]
    before=len(mails(outbox))
    settings=f"/staff/registrations/{rid}/connection-settings"
    assert client.get(settings,follow_redirects=False).status_code==303
    assert "srt://" not in s.get(settings).text
    s.post(f"/staff/registrations/{rid}/live",data={"csrf":tok,"action":"input:live/artist-a"})
    assigned=rows(pg,"SELECT ingest_input FROM event_registration")[0]["ingest_input"]
    assert assigned
    page=s.get(settings)
    assert page.status_code==200 and "srt://" in page.text and page.headers["cache-control"]=="no-store"
    s.post(f"/staff/registrations/{rid}/live",data={"csrf":tok,"action":"test"})
    assert len(mails(outbox))==before
    reg,=rows(pg,"SELECT * FROM event_registration")
    assert reg["test_until"] and not reg["live_archive_ok"] and not reg["live_publish_ok"]


def test_staff_coordinated_full_upload_programme_and_rollback_guard(senv):
    import psycopg
    client,outbox,pg,store=senv
    client.app.state.pg=pg
    s=staff_of(client,outbox)
    tok=csrf(s,"/staff/add-artist?event=2026-12-18")
    form=dict(csrf=tok,event="2026-12-18",stage_name="Staff mix",format="prerecorded_mix",
              requested_minutes="60",staff_coordinated="1")
    s.post("/staff/add-artist",data=form,follow_redirects=False)
    reg,=rows(pg,"SELECT * FROM event_registration")
    rid=reg["id"]
    endpoint=f"/staff/registrations/{rid}/uploads"
    data=dict(kind="recording",filename="staff.wav",size=1024,rights_live=True)
    assert s.post(endpoint,json=data,headers={"x-csrf":tok}).status_code==422
    data.update(permission_evidence="Synthetic test permission",asset_provenance="Synthetic fixture",
                destination_scope="Twitch",staff_attestation=True)
    before=len(mails(outbox))
    up=s.post(endpoint,json=data,headers={"x-csrf":tok})
    assert up.status_code==200,up.text
    up=up.json()
    upload_chunks(s,up["url"],b"a"*1024,256)
    assert s.post(f"/staff/uploads/{up['id']}/complete",headers={"x-csrf":tok}).json()["ok"]
    sub,=rows(pg,"SELECT * FROM upload")
    assert sub["staff_uploaded_by"]==STAFF and sub["rights_declared_at"] is None
    assert sub["technical_status"]==sub["rights_status"]=="pending"
    assert len(mails(outbox))==before+1 and all(m["to"]==STAFF for m in mails(outbox))
    s.post(f"/staff/registrations/{rid}/tracklist",data={"csrf":tok,"tracklist":"00:00 Artist - Track"})
    assert rows(pg,"SELECT tracklist_text FROM event_registration")[0]["tracklist_text"]=="00:00 Artist - Track"
    from datetime import datetime,timedelta
    start=(datetime.now(PT_ZONE)+timedelta(days=2)).replace(minute=0,second=0,microsecond=0)
    end=start+timedelta(hours=1)
    with psycopg.connect(pg, autocommit=True) as _c:                    # the show around its slot (round 22)
        _c.execute("UPDATE event SET starts_at=%s, ends_at=NULL WHERE id=%s", (start - timedelta(hours=1), reg["event_id"]))
    s.post(f"/staff/registrations/{rid}",data={"csrf":tok,"action":"confirm","slot":start.strftime("%Y-%m-%dT%H:%M")})
    response=s.post("/staff/programme/slots",data={"csrf":tok,"event_id":str(reg["event_id"]),
                    "lane":"music","start":start.strftime("%Y-%m-%dT%H:%M"),"end":end.strftime("%Y-%m-%dT%H:%M"),
                    "source":"file:staffmix","registration_id":str(rid)},follow_redirects=False)
    assert response.status_code==303 and "error" not in response.headers["location"],response.headers["location"]
    slot,=rows(pg,"SELECT * FROM programme_slot")
    assert slot["registration_id"]==rid
    rollback=(ROOT/"db/rollback/023_staff_coordinated_intake.sql").read_text()
    forward=(ROOT/"db/023_staff_coordinated_intake.sql").read_text()
    # A failed downgrade leaves the row and its assets intact.
    with psycopg.connect(pg,autocommit=True) as c:
        with pytest.raises(psycopg.errors.RaiseException,match="Rollback blocked"):
            c.execute(rollback)
        c.execute("ROLLBACK")
        assert c.execute("SELECT email FROM event_registration WHERE id=%s",(rid,)).fetchone()[0] is None
    # Real verification allows an old-schema downgrade without deleting anything.
    s.post(f"/staff/registrations/{rid}/attach-email",data={"csrf":tok,"email":"realmix@example.com"},follow_redirects=False)
    s.post(f"/staff/registrations/{rid}/send-verification",data={"csrf":tok},follow_redirects=False)
    artist=TestClient(client.app)
    artist.get(link(mails(outbox,"realmix@example.com")[0],"verify"))
    assert rows(pg,"SELECT verified_at FROM event_registration")[0]["verified_at"]
    with psycopg.connect(pg,autocommit=True) as c:
        try:
            c.execute(rollback)
            assert c.execute("SELECT is_nullable FROM information_schema.columns WHERE table_name='event_registration' AND column_name='email'").fetchone()[0]=="NO"
            assert c.execute("SELECT count(*) FROM event_registration WHERE id=%s",(rid,)).fetchone()[0]==1
            assert c.execute("SELECT count(*) FROM upload WHERE registration_id=%s",(rid,)).fetchone()[0]==1
            assert c.execute("SELECT count(*) FROM programme_slot WHERE registration_id=%s",(rid,)).fetchone()[0]==1
        finally:
            c.execute(forward)
            c.execute(forward)  # idempotent reapplication
    assert rows(pg,"SELECT staff_coordinated,status FROM event_registration")[0]=={"staff_coordinated":True,"status":"confirmed"}


def test_staff_coordinated_email_attach_collision_and_role_scope(env):
    client,outbox,pg=env
    signup(client)
    client.get(link(mails(outbox,"kerri@example.com")[0],"verify"))
    s=staff_client(client,outbox)
    tok=csrf(s,"/staff/add-artist?event=2026-12-18")
    form=dict(csrf=tok,event="2026-12-18",stage_name="Other",format="prerecorded_mix",requested_minutes="60")
    s.post("/staff/add-artist",data=form,follow_redirects=False)
    rid=rows(pg,"SELECT id FROM event_registration WHERE email IS NULL")[0]["id"]
    endpoint=f"/staff/registrations/{rid}/attach-email"
    assert "already" in s.post(endpoint,data={"csrf":tok,"email":"KERRI@example.com"},follow_redirects=False).headers["location"]
    assert rows(pg,"SELECT email FROM event_registration WHERE id=%s",rid)[0]["email"] is None
    # An existing public artist session cannot view or attach this record.
    assert client.get(f"/me/registrations/{rid}/submit",follow_redirects=False).status_code==303
    assert client.post(endpoint,data={"csrf":csrf(client,"/me"),"email":"other@example.com"},follow_redirects=False).status_code==303
    rows(pg,"INSERT INTO staff_member(email,roles) VALUES (%s,ARRAY['partnerships']) RETURNING email",STAFF)
    assert s.post("/staff/add-artist",data={**form,"stage_name":"Not authorized"},follow_redirects=False).status_code==303
    assert s.post(endpoint,data={"csrf":tok,"email":"other@example.com"},follow_redirects=False).status_code==303
    assert len(rows(pg,"SELECT id FROM event_registration"))==2
    assert rows(pg,"SELECT email FROM event_registration WHERE id=%s",rid)[0]["email"] is None


def _artist(client, outbox, email, name, minutes="60"):
    c = TestClient(client.app)
    signup(c, email=email, name=name, minutes=minutes)
    c.get(link(mails(outbox, email)[0], "verify"))
    return str(rows(client.app.state.pg, "SELECT id FROM event_registration WHERE email = %s", email)[0]["id"])


def test_staff_running_order_drag_preview_apply_stale_and_email_only_when_asked(lenv):
    client, outbox, pg = lenv
    client.app.state.final_schedule_days = 400      # the schedule is final: the save offers to email (22 Dec rule)
    show = (datetime.now(PT_ZONE) + timedelta(days=5)).replace(hour=19, minute=0, second=0, microsecond=0)
    rows(pg, "UPDATE event SET starts_at = %s RETURNING 1", show)
    ev = str(rows(pg, "SELECT id FROM event")[0]["id"])
    a = _artist(client, outbox, "a@example.com", "Kerri Chandler", "60")
    b = _artist(client, outbox, "b@example.com", "Honey Dijon", "45")
    c3 = _artist(client, outbox, "c@example.com", "Ben UFO", "30")                     # stays "to review"
    rows(pg, "UPDATE event SET reply_by = now() - interval '3 days' RETURNING 1")   # line-up due: final (rounds 19-20)
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    pt = lambda d: d.strftime("%Y-%m-%dT%H:%M")
    for rid in (a, b):   # a placeholder time for both, no email: the order is set in the panel below
        s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": pt(show), "email_choice": "1"})
    slot(s, ev, "music", pt(show + timedelta(hours=2)), pt(show + timedelta(hours=3)), "live/artist-a", reg=a)
    slot(s, ev, "music", pt(show + timedelta(hours=3)), pt(show + timedelta(hours=4)), "file:guest")
    slot(s, ev, "visual", pt(show), pt(show + timedelta(hours=4)), "visual:auto")
    snap = lambda: rows(pg, "SELECT id, lane, status, source, starts_at, ends_at, revision, registration_id "
                            "FROM programme_slot ORDER BY lane, starts_at, id")
    before, visual = snap(), rows(pg, "SELECT * FROM programme_slot WHERE lane = 'visual'")
    a_slot = next(x for x in before if x["registration_id"] and str(x["registration_id"]) == a)

    # One editor, on Programme (Director, 20 Dec); Signups shows the order and the way there.
    signups = s.get("/staff?event=2026-12-18").text
    assert 'draggable="true"' not in signups and "Change it on Programme" in signups
    # The panel lists the show's artists as draggable rows with Up/Down; an unscheduled signup to review starts unticked.
    page = s.get("/staff/programme?event=2026-12-18").text
    music = page.split('id="running-order"')[1].split('id="running-order-visual"')[0]    # the music lane's editor
    assert page.count('id="running-order"') == 1 and music.count('draggable="true"') == 3 and "Move Honey Dijon up" in page
    assert f'name="include" value="{a}" checked' in page and f'name="include" value="{c3}">' in page
    assert f'value="{pt(show)}"' in page and "file:guest" in page

    form = {"csrf": tok, "event_id": ev, "reg": [b, a, c3], "include": [b, a], "start": pt(show), "gap": "15",
            "break_after": "", "break_minutes": "", "why": "Director's order"}
    url = "/staff/programme/order"
    # A planned slot that is not in the order is refused unless staff tick the cancellation box.
    r = s.post(url + "/preview", data=form)
    assert r.status_code == 200 and "cannot be saved" in r.text and "not in the order" in r.text
    assert "Save running order" not in r.text
    form["cancel_missing"] = "1"
    r = s.post(url + "/preview", data=form)
    assert r.status_code == 200 and "Save running order" in r.text, r.text
    assert "file:honey-dijon" in r.text and "live/artist-a" in r.text and "Cancelled" in r.text
    assert "7 PM – 7:45 PM" in r.text and "8 PM – 9 PM" in r.text                   # back to back with a 15 min gap
    assert 'name="notify" value="1" checked>' in r.text                             # the schedule is final: ticked (round 18)
    expected = re.search(r'name="expected" value="([a-f0-9]{64})"', r.text).group(1)
    assert snap() == before                                                         # preview writes nothing

    sent = len(mails(outbox))
    r = s.post(url + "/apply", data={**form, "expected": expected}, follow_redirects=False)
    loc = urllib.parse.unquote_plus(r.headers["location"])
    assert r.status_code == 303 and "ro_error" not in loc and "Running order saved: 1 new, 1 moved, 1 cancelled" in loc, loc
    music = rows(pg, "SELECT * FROM programme_slot WHERE lane = 'music' AND status = 'planned' ORDER BY starts_at")
    assert [(str(x["registration_id"]), x["source"]) for x in music] == [(b, "file:honey-dijon"), (a, "live/artist-a")]
    new, moved = music
    assert new["starts_at"] == show and new["ends_at"] == show + timedelta(minutes=45)
    assert new["contribution"] == "exclusive_recorded" and new["history"][-1]["what"] == "created"
    assert moved["id"] == a_slot["id"] and moved["revision"] == 2 and moved["starts_at"] == show + timedelta(hours=1)
    assert moved["history"][-1]["via"] == "staff_running_order" and moved["history"][-1]["why"] == "Director's order"
    # the artists' own pages follow the running order (Kerri was confirmed for 19:00 and now plays at 20:00)
    times = {str(x["id"]): x["slot_starts_at"] for x in rows(pg, "SELECT id, slot_starts_at FROM event_registration")}
    assert times[a] == show + timedelta(hours=1) and times[b] == show and times[c3] is None
    guest, = rows(pg, "SELECT * FROM programme_slot WHERE source = 'file:guest'")
    assert guest["status"] == "cancelled" and guest["revision"] == 2 and guest["history"][-1]["what"] == "cancelled"
    assert rows(pg, "SELECT * FROM programme_slot WHERE lane = 'visual'") == visual   # the visual lane is untouched
    act, = rows(pg, "SELECT * FROM staff_activity WHERE subject = %s AND what LIKE '%%running order%%'", f"event:{ev}")
    assert act["actor"] == STAFF and "1 new, 1 moved, 1 cancelled" in act["what"]
    assert len(mails(outbox)) == sent                                               # box unticked: nobody emailed
    assert "No artist was emailed" in s.get(r.headers["location"]).text

    # The same preview again is stale: refused, nothing written.
    after = snap()
    r = s.post(url + "/apply", data={**form, "expected": expected}, follow_redirects=False)
    assert "changed since the preview" in urllib.parse.unquote_plus(r.headers["location"])
    assert f"reg={b}" in r.headers["location"]                                      # the order comes back to the panel
    assert snap() == after

    # Swap them and ask for emails: only the confirmed artists whose sets moved are told, once each.
    form = {**form, "reg": [a, b, c3], "include": [a, b]}
    r = s.post(url + "/preview", data=form)
    assert "Emails Kerri Chandler, Honey Dijon" in r.text
    expected = re.search(r'name="expected" value="([a-f0-9]{64})"', r.text).group(1)
    r = s.post(url + "/apply", data={**form, "expected": expected, "notify": "1"}, follow_redirects=False)
    assert "ro_error" not in r.headers["location"]
    for who in ("a@example.com", "b@example.com"):
        m, = mails(outbox, who, "Your set for TWO YEARS: moved")
        assert "your time (Europe/Berlin); " in m["text"] and " Pacific." in m["text"]   # own time first (round 21)
    assert not mails(outbox, "c@example.com", "Your set")

    # Roles: a staff member without a programme role cannot preview or save.
    rows(pg, "INSERT INTO staff_member (email, roles) VALUES (%s, ARRAY['partnerships']) RETURNING email", STAFF)
    assert s.post(url + "/preview", data=form).status_code == 403


def test_lineup_poster_wraps_long_names_keeps_them_whole_and_draws_every_script():
    """Staff UX review, 20 Dec: one long name shrank the whole lineup and was still cut ("...UND RAUMK"), a Japanese name
    drew as empty boxes, and accented capitals touched the line above."""
    from pathlib import Path as P
    from club66_sync import lineup_poster as lp
    long = "Ensemble Nocturne für Elektronische Klangforschung und Raumklang"
    tiers = lp.tiers_from_text(f"Kerri Chandler\nAïsha Devi\n\n{long}\n黒田卓也\n\nLumen")
    assert tiers[1][0] == long                                         # whole: a stage name may be 80 characters
    t1 = lp.MAX_T1
    while t1 > 24 and not lp._fits(tiers, t1):
        t1 -= 2
    lines, _ = lp._layout(tiers, t1)
    assert all(lp._width(line, size) <= lp.RIGHT - lp.LEFT for line, size, _ in lines)
    assert " ".join(l for l, _, _ in lines if l in long.upper() or long.upper().find(l) >= 0).endswith("RAUMKLANG")
    assert t1 >= 80                                                   # wrapping, not shrinking everything (was 24)
    if any(P(f).exists() for f in lp.FALLBACKS[:1] + lp.FALLBACKS[2:]):     # a font with Japanese is installed
        runs = lp._runs("黒田卓也", 60)
        assert all(lp._covers(f, ch) for t, f in runs for ch in t)
    assert lp.LEAD[0] >= 1.0
    assert lp.lineup_poster("CLUB66 — TWO YEARS.", tiers, "25.12.2026").startswith(b"\xff\xd8")


def test_lineup_poster_fills_from_programme_tiers_and_becomes_the_flyer(lenv):
    """Director, 12 Dec: a poster template modelled on TWO YEARS, filled from the programme, tiers set by staff."""
    import io
    from PIL import Image
    from club66_sync.lineup_poster import tiers_from_text, kicker_text, _fits, _layout, MAX_T1
    assert tiers_from_text("A\nB\n\n\nC\n  D  E \n") == [["A", "B"], ["C", "D E"]]
    assert kicker_text("Two Years") == "CLUB66 — TWO YEARS." and kicker_text("Hi!") == "CLUB66 — HI!"
    client, outbox, pg = lenv
    for n, name in enumerate(["Second Act", "First Act"]):
        signup(client, email=f"a{n}@example.com", name=name)
        rows(pg, "UPDATE event_registration SET status='confirmed', verified_at=now(), slot_starts_at=now()+%s*interval '1 hour' "
                 "WHERE stage_name=%s RETURNING 1", 30 - n, name)
    s = staff_of(client, outbox)
    page = s.get("/staff/events/2026-12-18/artwork").text                        # the Artwork tab (amendment 01)
    assert "Lineup poster" in page and "First Act\nSecond Act</textarea>" in page             # running order, one tier
    im = Image.open(io.BytesIO(s.get("/staff/events/2026-12-18/poster.jpg").content))
    assert im.size == (1080, 1350)
    go = lambda **d: urllib.parse.unquote(s.post("/staff/events/2026-12-18/poster", data={"csrf": csrf(s, "/staff/events/2026-12-18"), **d},
                                                 follow_redirects=False).headers["location"])
    assert TestClient(client.app).post("/staff/events/2026-12-18/poster", data={"lineup": "X", "action": "flyer"},
                                       follow_redirects=False).status_code == 303           # not signed in: nothing saved
    assert "saved" in go(lineup="First Act\n\nSecond Act", action="save")
    assert rows(pg, "SELECT poster_lineup FROM event WHERE slug='2026-12-18'")[0]["poster_lineup"] == "First Act\n\nSecond Act"
    assert "at least one name" in go(lineup="\n\n", action="flyer")
    assert "Flyer made" in go(lineup="First Act\n\nSecond Act", action="flyer")
    r = rows(pg, "SELECT flyer_version, flyer_w, flyer_h FROM event WHERE slug='2026-12-18'")[0]
    assert (r["flyer_version"], r["flyer_w"], r["flyer_h"]) == (1, 1080, 1350)
    assert "reset" in go(action="reset") and rows(pg, "SELECT poster_lineup FROM event WHERE slug='2026-12-18'")[0]["poster_lineup"] is None
    # A long name wraps at a space within the title-safe width; the size holds while the block fits (UX review, 20 Dec).
    long = [["A VERY LONG HEADLINER NAME INDEED"], ["SUPPORT"]]
    t1 = MAX_T1
    while not _fits(long, t1):
        t1 -= 2
    lines = _layout(long, t1)[0]
    assert t1 == MAX_T1 and len([l for l in lines if l[1] == t1]) >= 2 and " ".join(l[0] for l in lines if l[1] == t1) == long[0][0]


def test_programme_template_copies_layout_into_new_and_existing_shows(lenv):
    """Director, 12 Dec: new shows start from the last show's programme layout; an existing show can copy one."""
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    ev = rows(pg, "SELECT * FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "UPDATE event SET ends_at = starts_at + interval '8 hours', series = 'CLUB66' WHERE id=%s RETURNING 1", ev["id"])
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, contribution, updated_by) VALUES "
             "(%s,'music',%s - interval '30 minutes',%s,'station:starting','Starting soon','remote_live','t') RETURNING 1",
         ev["id"], ev["starts_at"], ev["starts_at"])
    signup(client, email="art@example.com", name="Artist A")
    rid = rows(pg, "UPDATE event_registration SET status='confirmed', verified_at=now(), slot_starts_at=%s RETURNING id", ev["starts_at"])[0]["id"]
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',%s,%s + interval '1 hour','file:artist-a',%s,'t') RETURNING 1", ev["id"], ev["starts_at"], ev["starts_at"], rid)
    # New show: the layout comes with it; the artist does not.
    s.post("/staff/events/next", data={"csrf": csrf(s, "/staff/programme"), "title": "NEXT"}, follow_redirects=False)
    nx = rows(pg, "SELECT * FROM event WHERE title='NEXT'")[0]
    got = rows(pg, "SELECT source, title, starts_at - %s AS rel, ends_at - starts_at AS len, registration_id FROM programme_slot "
                   "WHERE event_id=%s AND status='planned'", nx["starts_at"], nx["id"])
    assert [(g["source"], g["title"], g["rel"].total_seconds(), g["len"].total_seconds(), g["registration_id"]) for g in got] == \
        [("station:starting", "Starting soon", -1800.0, 1800.0, None)]
    assert (nx["ends_at"] - nx["starts_at"]).total_seconds() == 8 * 3600 and nx["series"] == "CLUB66"
    # Existing show: copy from the Programme page; a second copy is refused for the overlap, nothing doubled.
    rows(pg, "UPDATE programme_slot SET status='cancelled' WHERE event_id=%s RETURNING 1", nx["id"])
    go = lambda: urllib.parse.unquote(s.post("/staff/programme/template", data={"csrf": csrf(s, "/staff/programme"), "event_id": str(nx["id"]),
                                                                           "source_id": str(ev["id"])}, follow_redirects=False).headers["location"])
    assert "error" not in go()
    assert "overlap" in go()
    assert rows(pg, "SELECT count(*) AS n FROM programme_slot WHERE event_id=%s AND status='planned'", nx["id"])[0]["n"] == 1
    assert "Programme template" in s.get(f"/staff/programme?event={nx['slug']}").text


def test_access_log_never_keeps_one_time_link_secrets():
    """uvicorn writes every request path to the journal; sign-in, confirmation and unsubscribe secrets must not be."""
    import logging
    from club66_sync.app import RedactSecrets, install_log_redaction
    f = RedactSecrets()
    def path(p):
        r = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:5", "GET", p, "1.1", 200), None)
        assert f.filter(r)
        return r.args[2]
    assert path("/verify/abcDEF_123-x") == "/verify/[token]"
    assert path("/session/abcDEF?next=/me") == "/session/[token]?next=/me"
    assert path("/join/interest/confirm/1b2c/tokTOK") == "/join/interest/confirm/1b2c/[token]"
    assert path("/s/unsubscribe/5/tok") == "/s/unsubscribe/5/[token]" and path("/s/confirm/5/tok") == "/s/confirm/5/[token]"
    assert path("/staff/search.json?q=kerri@example.com") == "/staff/search.json?[search]"
    assert path("/join/2026-12-18") == "/join/2026-12-18" and path("/me") == "/me"          # everything else as it was
    install_log_redaction(); install_log_redaction()
    assert sum(isinstance(x, RedactSecrets) for x in logging.getLogger("uvicorn.access").filters) == 1


def test_days_to_the_show_are_calendar_days_in_pacific():
    from zoneinfo import ZoneInfo
    from club66_sync.app import days_between
    pt = ZoneInfo("America/Los_Angeles")
    show = datetime(2026, 12, 24, 19, 0, tzinfo=pt)
    assert days_between(datetime(2026, 12, 20, 10, 0, tzinfo=pt), show) == 4        # Sunday morning: Thursday is in 4 days
    assert days_between(datetime(2026, 12, 20, 23, 59, tzinfo=pt), show) == 4
    assert days_between(datetime(2026, 12, 24, 1, 0, tzinfo=pt), show) == 0          # the day itself: today
    assert days_between(datetime(2026, 12, 21, 7, 0, tzinfo=timezone.utc), show) == 4 # 11 PM Sunday Pacific, in UTC


def test_signed_out_artist_page_says_why_and_offers_signup(env):
    client, outbox, pg = env
    r = client.get("/me", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login?to=me"
    page = client.get("/login?to=me").text
    assert "Sign in to see your page" in page and 'href="/join"' in page
    assert "Sign in to see your page" not in client.get("/login").text
    assert 'href="/join"' not in client.get("/login?staff_login=true").text.split("<form")[1]   # staff: no artist signup


def test_artist_home_shows_where_they_are(lenv):
    """Confirmed artists see a short checklist from their record under the next step (re-score 3, 20 Dec)."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-b"})
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now()+interval '2 days' WHERE id=%s RETURNING id", rid)
    check = lambda: client.get("/me").text.split('class="me-check"')[1].split("</ul>")[0]
    page = check()
    assert "start a test in your green room" in page and "Connection details" not in page and ">Slot<" not in page   # only real steps
    assert 'class="optional"' in page and "recording: not kept unless you choose" in page and "live#after" in page                                    # optional, not a to-do
    assert f'href="/me/registrations/{rid}/live"' in page                                                    # each row goes where it is done
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "test"})
    assert "test open until" in check() and "open now" in client.get("/me").text
    client.post(f"/me/registrations/{rid}/live/permissions", data={"csrf": csrf(client, "/me"), "archive": "1"})
    assert "keep, don&#39;t publish" in check() or "keep, don't publish" in check()
    # Not confirmed: no checklist, just the next step.
    rows(pg, "UPDATE event_registration SET status='registered' WHERE id=%s RETURNING id", rid)
    assert 'class="me-check"' not in client.get("/me").text


def test_vj_home_names_the_music_they_play_with(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    ev = rows(pg, "SELECT * FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "UPDATE event_registration SET format='vj_live', status='confirmed', slot_starts_at=%s WHERE id=%s RETURNING 1", ev["starts_at"], rid)
    t0 = ev["starts_at"]
    for title, a, b in (("Guest A", 0, 60), ("Guest B", 60, 120), ("Later", 150, 180)):
        rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by) VALUES "
                 "(%s,'music',%s + make_interval(mins => %s),%s + make_interval(mins => %s),'station:x',%s,'t') RETURNING 1",
             ev["id"], t0, a, t0, b, title)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'visual',%s,%s + interval '90 minutes','live/vj-a',%s,'t') RETURNING 1", ev["id"], t0, t0, rid)
    page = client.get("/me").text
    from club66_sync.app import pt_times
    from datetime import timedelta as td
    line = page.split('class="small me-with">')[1].split("</p>")[0]
    # Only the part of each set inside the VJ's 90 minutes, and a set that goes on afterwards says so (re-score 4).
    assert line.startswith("Music in your slot (Pacific): Guest A " + pt_times(t0, t0 + td(minutes=60)))
    assert "Guest B " + pt_times(t0 + td(minutes=60), t0 + td(minutes=90)) + " (their set runs to " in line
    assert "Later" not in line and "whole slot" not in page


def test_show_night_screen_and_cues_only_in_the_window(lenv):
    """One screen for the evening; cue buttons, and the cues themselves, only while the artist's window is open."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-b"})
    ev = rows(pg, "SELECT * FROM event WHERE slug='2026-12-18'")[0]
    start = rows(pg, "SELECT now() + interval '3 days' AS t")[0]["t"]
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=%s WHERE id=%s RETURNING 1", start, rid)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',%s,%s + interval '1 hour','live/artist-b',%s,'t') RETURNING 1", ev["id"], start, start, rid)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by) VALUES "
             "(%s,'visual',%s,%s + interval '1 hour','visual:collection:calm','Calm loops','t') RETURNING 1", ev["id"], start, start)
    page = s.get("/staff/show?event=2026-12-18").text
    assert "Show night" in page and "Kerri Chandler" in page and "Live · Input B" in page and "Calm loops" in page
    assert "Cues from" in page and 'value="cue:standby"' not in page                    # days before: no cue buttons
    assert "visual:collection" not in page and "live/artist-b" not in page               # no engine names
    # A cue sent outside the window is refused, and says why.
    r = s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "cue:standby", "back": "show"}, follow_redirects=False)
    assert r.headers["location"].startswith("/staff/show?event=2026-12-18") and "Not%20sent" in r.headers["location"]
    assert rows(pg, "SELECT cue FROM event_registration WHERE id=%s", rid)[0]["cue"] is None
    # With a test open, the buttons are there and a cue goes through; the state feed reports it.
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "test", "back": "show"})
    assert 'value="cue:standby"' in s.get("/staff/show?event=2026-12-18").text
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "cue:standby", "back": "show"})
    st = s.get("/staff/show/state.json?event=2026-12-18").json()
    assert st["artists"][rid]["cue"] == {"name": "standby", "acked": False, "needs_ack": True, "auto": False, "paused": False}
    assert client.get("/staff/show", follow_redirects=False).status_code == 303          # artists: no
    assert 'href="/staff/show"' in s.get("/staff/today").text                            # in the staff menu


def test_forget_removes_one_persons_data_and_nothing_else(senv):
    """Deletion on request (privacy notice 05): all of it in one transaction, their files after; others untouched."""
    import psycopg
    from psycopg.rows import dict_row
    from club66_sync import forget
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox)
    data = b"\x89PNG" + bytes(2000)
    r, tok = start(client, rid, kind="artwork", filename="cover.png", size=len(data))
    up = r.json(); upload_chunks(client, up["url"], data, 1024)
    assert client.post(f"/me/uploads/{up['id']}/complete", headers={"x-csrf": tok}).json() == {"ok": True}
    obj = rows(pg, "SELECT object_name FROM upload")[0]["object_name"]
    assert (store.root / obj).exists()
    signup(client, email="other@example.com", name="Other Artist")                    # someone else, who named them as VJ
    rows(pg, "UPDATE event_registration SET vj_name = 'Kerri', vj_email = 'KERRI@example.com' WHERE email = 'other@example.com' RETURNING 1")
    ev = rows(pg, "SELECT id, starts_at FROM event WHERE slug = '2026-12-18'")[0]
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',%s,%s + interval '1 hour','file:kerri-chandler',%s,'t') RETURNING 1", ev["id"], ev["starts_at"], ev["starts_at"], rid)
    rows(pg, "INSERT INTO invite_interest (email, consent_evidence) VALUES ('kerri@example.com', 'test') RETURNING 1")
    rows(pg, "INSERT INTO subscriber (email, source, consent_evidence) VALUES ('Kerri@Example.com', 'test', 'test') RETURNING 1")
    with psycopg.connect(pg, row_factory=dict_row) as c:
        p = forget.plan(c, "Kerri@example.com")
    assert [s["name"] for s in p["signups"]] == ["Kerri Chandler"] and p["files"] == [obj]
    assert (p["interest_list"], p["audience_list"], p["named_as_vj_by_others"], p["programme_slots_unlinked"]) == (1, 1, 1, 1)
    assert rows(pg, "SELECT count(*) AS n FROM event_registration WHERE email = 'kerri@example.com'")[0]["n"] == 1   # plan changes nothing
    with psycopg.connect(pg, row_factory=dict_row) as c:
        with c.transaction():
            done = forget.apply(c, "kerri@example.com")
    assert forget.remove_files(store, done["files"]) == [] and not (store.root / obj).exists()
    n = lambda sql: rows(pg, sql)[0]["n"]
    for sql in ("SELECT count(*) AS n FROM event_registration WHERE lower(email) = 'kerri@example.com'",
                "SELECT count(*) AS n FROM upload",
                "SELECT count(*) AS n FROM artist WHERE lower(email) = 'kerri@example.com'",
                "SELECT count(*) AS n FROM email_token WHERE lower(email) = 'kerri@example.com'",
                "SELECT count(*) AS n FROM web_session WHERE lower(email) = 'kerri@example.com'",
                "SELECT count(*) AS n FROM notification WHERE lower(to_email) = 'kerri@example.com'",
                "SELECT count(*) AS n FROM invite_interest WHERE lower(email) = 'kerri@example.com'",
                "SELECT count(*) AS n FROM subscriber WHERE lower(email) = 'kerri@example.com'",
                f"SELECT count(*) AS n FROM staff_activity WHERE subject = 'registration:{rid}'"):
        assert n(sql) == 0, sql
    other = rows(pg, "SELECT vj_name, vj_email, status FROM event_registration WHERE email = 'other@example.com'")[0]
    assert other["vj_name"] is None and other["vj_email"] is None                       # the other signup stays
    slot = rows(pg, "SELECT registration_id, title FROM programme_slot")[0]
    assert slot == {"registration_id": None, "title": "Removed on request"}             # the past running order stays
    assert client.get("/me", follow_redirects=False).status_code == 303                 # their session is gone too


def test_housekeeping_drops_old_links_and_sessions(env):
    client, outbox, pg = env
    signup(client)
    rows(pg, "INSERT INTO email_token (token_hash, purpose, email, expires_at, used_at) VALUES "
             "('\\x01', 'artist_login', 'a@x.test', now() - interval '40 days', now() - interval '40 days'), "
             "('\\x02', 'artist_login', 'b@x.test', now() - interval '41 days', NULL) RETURNING 1")
    rows(pg, "INSERT INTO web_session (token_hash, kind, email, expires_at) VALUES ('\\x03', 'artist', 'a@x.test', now() - interval '31 days') RETURNING 1")
    before = rows(pg, "SELECT count(*) AS n FROM email_token")[0]["n"]
    r = client.app.state.housekeeping()
    assert r["links"] == 2 and r["sessions"] == 1
    assert rows(pg, "SELECT count(*) AS n FROM email_token")[0]["n"] == before - 2      # the fresh signup link stays


def test_recording_sentence_follows_the_archive_setting(lenv):
    """The green room never says "not kept" while the whole-show recording is kept (privacy inventory, 20 Dec)."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    page = client.get(f"/me/registrations/{rid}/live").text
    assert "The private recording of the whole show is kept" in page and "Privacy inventory" not in page
    client.app.state.templates.globals["archive_programme_days"] = 30                   # the Director's rule switched on
    page = client.get(f"/me/registrations/{rid}/live").text
    assert "The private recording of the whole show is deleted within 30 days" in page and "show is kept" not in page



def test_recording_choice_is_one_of_three_and_a_withdrawal_reaches_staff(lenv):
    """Re-score after round 2: "publish" ticked without "keep" was saved as "don't keep" without a word."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    page = client.get(f"/me/registrations/{rid}/live").text
    assert page.count('name="rec"') == 3 and 'name="publish"' not in page
    tok = csrf(client, f"/me/registrations/{rid}/live")
    client.post(f"/me/registrations/{rid}/live/permissions", data={"csrf": tok, "rec": "publish"})
    assert rows(pg, "SELECT live_archive_ok, live_publish_ok FROM event_registration WHERE id=%s", rid)[0] == {"live_archive_ok": True, "live_publish_ok": True}
    assert 'value="publish" checked' in client.get(f"/me/registrations/{rid}/live").text
    client.post(f"/me/registrations/{rid}/live/permissions", data={"csrf": tok, "archive": "1"})       # a page from before
    assert rows(pg, "SELECT live_publish_ok FROM event_registration WHERE id=%s", rid)[0]["live_publish_ok"] is False
    client.post(f"/me/registrations/{rid}/live/permissions", data={"csrf": tok, "rec": "publish"})
    rows(pg, "INSERT INTO delivery (registration_id, destination, source_kind, archive_object, title, status, url, created_by) VALUES "
             "(%s,'mixcloud','archive','gs://b/sets/x.m4a','Set','published','https://www.mixcloud.com/club66/set/','t') RETURNING id", rid)
    client.post(f"/me/registrations/{rid}/live/permissions", data={"csrf": tok, "rec": "keep"})
    assert mails(outbox, STAFF, "Take down: Kerri Chandler")
    s = staff_of(client, outbox)
    assert "The artist withdrew permission: take it down" in s.get("/staff/publishing").text


def test_publishing_lists_only_files_that_can_be_published(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox)
    s = staff_of(client, outbox)
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '1 day' WHERE id=%s RETURNING 1", rid)
    up = ("INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, technical_status, "
          "rights_status, rights_live, rights_archive, rights_publish, rights_declared_at, completed_at) VALUES "
          "(%s,'recording',%s,%s,%s,'audio/wav',1000,'received',%s,%s,true,true,%s,now(),now()) RETURNING id")
    rows(pg, up, rid, 1, "o/1", "good.wav", "approved", "approved", True)
    rows(pg, up, rid, 2, "o/2", "pending.wav", "approved", "pending", True)
    rows(pg, up, rid, 3, "o/3", "rejected.wav", "rejected", "pending", True)
    page = s.get("/staff/publishing").text
    ready, rest = page.split("Not ready yet")
    assert "good.wav" in ready and "pending.wav" not in ready and "pending.wav" in rest and "rights pending" in rest
    assert "rejected.wav" not in page and "Approved recordings" not in page
    assert '<option value="" selected disabled>Choose a live set</option>' in page


def test_artists_run_their_own_test_and_inputs_are_not_shared(lenv):
    """Self-serve audio check (Director, 20 Dec): no staff needed, never on an input someone else is using."""
    client, outbox, pg = lenv
    other = TestClient(client.app); other.app.state.pg = pg                         # a second artist, signed in separately
    b = verified(other, outbox, fmt="live_audio_set", email="other@example.com")
    a = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    for rid in (a, b):
        s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-b"})   # both on B
    r = client.post(f"/me/registrations/{a}/live/test-start", data={"csrf": csrf(client, "/me")}, follow_redirects=False)
    assert r.headers["location"].endswith("test=started")
    assert len(telemetry(client, {}).json()["grants"]["live/artist-b"]) == 1
    assert "artist started a connection test" in [x["what"] for x in rows(pg, "SELECT what FROM staff_activity WHERE subject = %s", f"registration:{a}")]
    r = other.post(f"/me/registrations/{b}/live/test-start", data={"csrf": csrf(other, "/me")}, follow_redirects=False)
    assert "test=busy&until=" in r.headers["location"]                              # B is in use: refused, says until when
    assert "in use by another artist until" in other.get(r.headers["location"]).text
    for _ in range(2):
        client.post(f"/me/registrations/{a}/live/test-start", data={"csrf": csrf(client, "/me")})
    r = client.post(f"/me/registrations/{a}/live/test-start", data={"csrf": csrf(client, "/me")}, follow_redirects=False)
    assert r.headers["location"].endswith("test=limit")                             # three a day


def test_confirmed_live_artists_get_an_input_by_themselves(lenv):
    client, outbox, pg = lenv
    a = verified(client, outbox, fmt="live_av_set")
    start = rows(pg, "SELECT now() + interval '3 days' AS t")[0]["t"]
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=%s WHERE id=%s RETURNING 1", start, a)
    r = client.post(f"/me/registrations/{a}/live/test-start", data={"csrf": csrf(client, "/me")}, follow_redirects=False)
    assert r.headers["location"].endswith("test=started")
    assert rows(pg, "SELECT ingest_input FROM event_registration WHERE id=%s", a)[0]["ingest_input"] == "live/artist-a"
    assert "input Input A given automatically" in [x["what"] for x in rows(pg, "SELECT what FROM staff_activity")]


def test_soundcheck_passes_by_itself_on_steady_signal(lenv, monkeypatch):
    from club66_sync import live
    monkeypatch.setattr(live, "SOUNDCHECK_HOLD_S", 0)
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-b"})
    client.post(f"/me/registrations/{rid}/live/test-start", data={"csrf": csrf(client, "/me")})
    h = hashlib.sha256(code_in(client.get(f"/me/registrations/{rid}/live").text).encode()).hexdigest()
    report = lambda lv: telemetry(client, {"connected": {"live/artist-b": h}, "on_air": {"video": "x", "audio": "x", "stopped": False},
                                           "inputs": {"live/artist-b": {"audio_live": True, "video_live": False, "level_db": [lv, lv - 3]}}})
    report(-0.2); report(-0.2)                                                       # clipping: not passed
    assert rows(pg, "SELECT soundcheck FROM event_registration WHERE id=%s", rid)[0]["soundcheck"] != "passed"
    report(-14.0); report(-14.0)                                                     # healthy and steady
    assert rows(pg, "SELECT soundcheck FROM event_registration WHERE id=%s", rid)[0]["soundcheck"] == "passed"
    acts = [x["what"] for x in rows(pg, "SELECT what FROM staff_activity WHERE subject=%s", f"registration:{rid}")]
    assert any(a.startswith("soundcheck passed by the system: sound peaking -14 dB") for a in acts)
    assert "Soundcheck passed" in client.get(f"/me/registrations/{rid}/live").text



def test_cues_follow_the_running_order(lenv):
    """Automatic cues (Director, 20 Dec): by the slot's times and the engine's on-air report; forward only; a person's
    cue stands for two minutes; switched off per show. Re-score after round 2: nothing past Connect while we are not
    receiving them, Extend pauses the automation, and nobody on air is told their set is complete."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-b"})
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "UPDATE event SET starts_at = now() + interval '1 hour' WHERE id=%s RETURNING 1", ev["id"])
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at = now() + interval '5 minutes' WHERE id=%s RETURNING 1", rid)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',now() + interval '5 minutes',now() + interval '65 minutes','live/artist-b',%s,'t') RETURNING id", ev["id"], rid)
    cue = lambda: rows(pg, "SELECT cue, cue_by FROM event_registration WHERE id=%s", rid)[0]
    part = lambda: s.get("/staff/show?event=2026-12-18&part=live").text              # what Show night refetches
    telemetry(client, {"on_air": {"video": "safe:slate", "audio": "safe:silence", "stopped": False}})
    assert cue() == {"cue": "connect", "cue_by": "system"}                          # 5 min out, not connected: no Standby
    p = part()
    assert "cue: Connect (automatic)" in p and "<!DOCTYPE" not in p and "On now" not in p
    assert 'class="st warn late"' in p and "cues wait at Connect" in p              # loud: their set is about to start
    assert "<b>Safe slate and silence</b>" in p                                      # the output, from the engine
    h = hashlib.sha256(code_in(client.get(f"/me/registrations/{rid}/live").text).encode()).hexdigest()
    inputs = {"live/artist-b": {"audio_live": True, "level_db": [-12]}}
    connected = {"connected": {"live/artist-b": h}, "on_air": {"video": "x", "audio": "safe:silence", "stopped": False}, "inputs": inputs}
    on_air = {"connected": {"live/artist-b": h}, "on_air": {"video": "x", "audio": "live/artist-b", "stopped": False}, "inputs": inputs}
    telemetry(client, connected)
    assert cue()["cue"] == "standby"                                                 # connected: now Standby
    telemetry(client, on_air)
    assert cue()["cue"] == "on_air"                                                  # the engine has them on air
    assert "sound: Kerri Chandler (Live input B)" in part()
    rows(pg, "UPDATE programme_slot SET starts_at = now() - interval '30 minutes', ends_at = now() + interval '3 minutes' "
             "WHERE registration_id=%s RETURNING 1", rid)
    telemetry(client, on_air)
    assert cue() == {"cue": "5min", "cue_by": "system"}
    rows(pg, "UPDATE programme_slot SET ends_at = now() + interval '30 minutes' WHERE registration_id=%s RETURNING 1", rid)
    telemetry(client, on_air)
    assert cue()["cue"] == "5min"                                                    # never backwards
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "cue:extend"})
    rows(pg, "UPDATE event_registration SET cue_at = now() - interval '10 minutes' WHERE id=%s RETURNING 1", rid)
    rows(pg, "UPDATE programme_slot SET ends_at = now() - interval '1 minute' WHERE registration_id=%s RETURNING 1", rid)
    telemetry(client, on_air)
    assert cue() == {"cue": "extend", "cue_by": STAFF}                               # Extend pauses the automation...
    assert "automatic cues paused after Extend" in part()
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "cue:wrap"})
    rows(pg, "UPDATE event_registration SET cue_at = now() - interval '3 minutes' WHERE id=%s RETURNING 1", rid)
    telemetry(client, on_air)
    assert cue()["cue"] == "wrap"                                                    # ...until a person cues; still on air:
    s.post("/staff/show/auto-cues", data={"csrf": tok, "event": "2026-12-18", "on": "0"})   # never "complete" on air
    telemetry(client, connected)
    assert cue()["cue"] == "wrap"                                                    # switched off: nothing sent
    page = s.get("/staff/show?event=2026-12-18").text
    assert "Automatic cues off" in page
    assert "Next by the running order: <b>Complete</b>" in page and 'cue past"' in page     # next named, earlier dimmed
    s.post("/staff/show/auto-cues", data={"csrf": tok, "event": "2026-12-18", "on": "1"})
    telemetry(client, connected)
    assert cue() == {"cue": "complete", "cue_by": "system"}                          # off air after the end: complete


def test_an_artist_who_never_connected_is_not_thanked(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": csrf(s, "/staff"), "action": "input:live/artist-a"})
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "UPDATE event SET starts_at = now() - interval '1 hour' WHERE id=%s RETURNING 1", ev["id"])
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() - interval '40 minutes', cue='connect', cue_by='system', cue_at=now() WHERE id=%s RETURNING 1", rid)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',now() - interval '40 minutes',now() - interval '1 minute','live/artist-a',%s,'t') RETURNING id", ev["id"], rid)
    telemetry(client, {"on_air": {"video": "safe:slate", "audio": "safe:silence", "stopped": False}})
    assert rows(pg, "SELECT cue FROM event_registration WHERE id=%s", rid)[0]["cue"] == "connect"


def test_show_night_names_loops_and_flags_a_slot_longer_than_asked(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox)                                   # a non-live booking on a loops slot
    s = staff_of(client, outbox)
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '1 day', requested_minutes=90 WHERE id=%s RETURNING 1", rid)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'visual',now() + interval '1 day',now() + interval '1 day 125 minutes','visual:collection:calm',%s,'t') RETURNING id", ev["id"], rid)
    p = s.get("/staff/show?event=2026-12-18").text
    assert "Loops: calm" in p and "min slot, asked for 90" in p and "Recorded set" not in p
    assert "<b>Unknown</b>" in p                                                    # no engine report: output unknown


def test_confirming_a_live_artist_gives_them_an_input(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    s = staff_of(client, outbox)
    slot = (datetime.now(timezone.utc) + timedelta(days=2)).astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M")
    s.post(f"/staff/registrations/{rid}", data={"csrf": csrf(s, "/staff"), "action": "confirm", "slot": slot})
    assert rows(pg, "SELECT ingest_input FROM event_registration WHERE id=%s", rid)[0]["ingest_input"] == "live/artist-a"
    m = mails(outbox, "kerri@example.com", "Confirmed")
    assert m and "run your connection test there" in json.dumps(m[-1])



def test_a_sign_in_link_survives_a_mail_scanner(lenv):
    """Round-3 review: opening the link used it up, so a scanner made the artist's first click say "Link expired"."""
    client, outbox, pg = lenv
    verified(client, outbox)
    person = TestClient(client.app)
    person.post("/login", data={"csrf": csrf(person, "/login"), "email": "kerri@example.com"})
    url = link(mails(outbox, "kerri@example.com")[-1], "session")
    scanner = TestClient(client.app)
    assert "Continue" in scanner.get(url).text and "Continue" in scanner.get(url).text   # opened twice: still good
    r = follow_signin(person, url)
    assert r.status_code == 200 and "/me" in str(r.url)
    assert "Link expired" in scanner.get(url).text                                       # used once, by the person
    s = TestClient(client.app)
    s.post("/login", data={"csrf": csrf(s, "/login?staff_login=true"), "email": STAFF, "staff_login": "1"})
    surl = link(mails(outbox, STAFF, "staff sign-in")[-1], "session")
    rows(pg, "UPDATE email_token SET expires_at = now() - interval '1 minute' WHERE email = %s RETURNING 1", STAFF)
    assert 'href="/login?staff_login=true"' in s.get(surl).text                          # staff go back to staff sign-in


def test_a_confirmed_artists_change_of_set_is_a_request(lenv):
    """Round-3 review: a confirmed artist could change format and length until showtime, unreviewed."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days' WHERE id=%s RETURNING 1", rid)
    assert "a change goes to the team as a request" in client.get("/join/2026-12-18").text
    r = signup(client, fmt="live_audio_set", minutes="90")
    assert r.headers["location"] == "/me?updated=2"
    assert rows(pg, "SELECT requested_minutes, status FROM event_registration WHERE id=%s", rid)[0] == {"requested_minutes": 60, "status": "confirmed"}
    assert mails(outbox, STAFF, "Change asked: Kerri Chandler")
    assert any("asked to change after confirmation: length 60 → 90 min" in a["what"] for a in rows(pg, "SELECT what FROM staff_activity"))
    assert "they'll be in touch" in client.get("/me?updated=2").text


def test_event_studio_has_its_own_menu_entry_and_says_not_saved(env):
    client, outbox, pg = env
    s = _staff_client(client.app, outbox, STAFF)
    r = s.get("/staff/events", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/staff/events/")
    page = s.get(r.headers["location"]).text
    nav = page.split('class="staffnav"')[1].split("</nav>")[0]
    assert 'href="/staff/events" aria-current="page"' in nav and 'href="/staff" aria-current' not in nav
    assert 'id="savebar"' in page and page.count('data-save=') == 1          # one save bar per tab, for that tab's form
    for tab in ("graphics", "signup"):
        assert s.get(r.headers["location"] + "/" + tab).text.count('data-save=') == 1
    slug = r.headers["location"].rsplit("/", 1)[1]
    bad = s.post(f"/staff/events/{slug}", data={"csrf": csrf(s, f"/staff/events/{slug}"), "action": "save", "title": ""}, follow_redirects=False)
    assert "Not saved" in urllib.parse.unquote_plus(bad.headers["location"])


def test_a_withdrawn_artists_slot_is_flagged(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "UPDATE event SET starts_at = now() + interval '1 day' WHERE id=%s RETURNING 1", ev["id"])
    rows(pg, "UPDATE event_registration SET status='withdrawn' WHERE id=%s RETURNING 1", rid)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',now() + interval '1 day',now() + interval '1 day 1 hour','live/artist-a',%s,'t') RETURNING id", ev["id"], rid)
    assert "Withdrawn: their slot is still planned" in s.get("/staff/show?event=2026-12-18").text
    assert "withdrawn: remove or replace this slot" in s.get("/staff/programme?event=2026-12-18").text
    assert "planned slot belongs to an artist no longer confirmed" in s.get("/staff/today").text


def test_staff_remind_an_artist_and_vjs_get_a_picture_check(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "input:live/artist-b"})
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now()+interval '3 days' WHERE id=%s RETURNING 1", rid)
    page = s.get(f"/staff?event=2026-12-18&sel={rid}").text
    assert "Waiting for Kerri Chandler" in page and 'value="remind"' in page and "Mark soundcheck passed" not in page
    r = s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "remind"}, follow_redirects=False)
    assert "Reminder%20sent" in r.headers["location"]
    assert len(mails(outbox, "kerri@example.com", "Run your CLUB66 connection test")) == 1
    assert "reminded them to run their connection test" in [x["what"] for x in rows(pg, "SELECT what FROM staff_activity WHERE subject=%s", f"registration:{rid}")]
    again = s.post(f"/staff/registrations/{rid}/live", data={"csrf": tok, "action": "remind"}, follow_redirects=False)
    assert "Already%20reminded%20today" in again.headers["location"]
    assert len(mails(outbox, "kerri@example.com", "Run your CLUB66 connection test")) == 1
    rows(pg, "UPDATE event_registration SET format='vj_live', ingest_input='live/vj-a' WHERE id=%s RETURNING 1", rid)
    room = client.get(f"/me/registrations/{rid}/live").text
    assert "picture check passes by itself" in room and "soundcheck passes by itself" not in room


def test_file_chooser_is_a_real_button(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox)
    page = client.get(f"/me/registrations/{rid}/submit").text
    assert '<button type="button" class="btn ghost pick"' in page and 'tabindex="-1"' in page and "Tick the box above first." in page


def _google_app(pg, outbox, claims_for):
    """An app with Google sign-in on: Google's token endpoint and key set replaced by a local key, so the real
    verification (PyJWT: signature, audience, issuer, expiry) runs on tokens signed here."""
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    seen = {}

    def exchange(cid, secret, code, verifier, redirect_uri):
        seen.update(code=code, verifier=verifier, redirect_uri=redirect_uri)
        claims = {"iss": "https://accounts.google.com", "aud": cid, "sub": "1", "iat": int(time.time()),
                  "exp": int(time.time()) + 300, "nonce": seen["nonce"], **claims_for()}
        return {"id_token": jwt.encode(claims, key, algorithm="RS256")}

    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF],
                     secure_cookies=False, google_client_id="cid.apps", google_client_secret="s3cret",
                     google_hooks={"exchange": exchange, "key_for": lambda tok: key.public_key()})
    return TestClient(app), seen


def _google_round(client, seen, staff=False, next=""):
    r = client.get("/auth/google" + ("?staff=1" if staff else "") + (("?next=" + next) if next else ""), follow_redirects=False)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(r.headers["location"]).query)
    assert q["code_challenge_method"] == ["S256"] and q["scope"] == ["openid email"]
    seen["nonce"] = q["nonce"][0]
    return client.get(f"/auth/google/callback?state={q['state'][0]}&code=abc", follow_redirects=False)


def test_google_sign_in_for_artists_and_staff(env):
    """Director, 21 Dec: "there should be a google sign in option too"."""
    client, outbox, pg = env
    client.app.state.pg = pg
    assert "Continue with Google" not in client.get("/login").text                  # off until configured
    verified(client, outbox)
    who = {"email": "Kerri@Example.com", "email_verified": True}
    g, seen = _google_app(pg, outbox, lambda: who)
    assert "Continue with Google" in g.get("/login").text
    r = _google_round(g, seen)
    assert r.status_code == 303 and r.headers["location"] == "/me"
    assert hashlib.sha256(seen["verifier"].encode()).digest()                       # PKCE verifier went to Google
    assert "TWO YEARS" in g.get("/me").text                                           # her signup, by verified email
    # An address with no signup is signed in and sent to the sessions; from a signup form, back to it, filled in.
    who.update(email="stranger@example.com")
    new = TestClient(g.app)
    assert _google_round(new, seen).headers["location"] == "/join?signed_in=1"
    assert "with no signup yet" in new.get("/join?signed_in=1").text
    assert _google_round(new, seen, next="/join/2026-12-18").headers["location"] == "/join/2026-12-18"
    assert 'value="stranger@example.com"' in new.get("/join/2026-12-18").text
    assert "that address is confirmed, so no link is needed" in new.get("/join/2026-12-18").text
    r = signup(new, email="stranger@example.com", name="Stranger")                      # no email link needed
    assert r.headers["location"] == "/me?updated=3" and "You're signed up" in new.get("/me?updated=3").text
    assert rows(pg, "SELECT status FROM event_registration WHERE email = 'stranger@example.com'")[0]["status"] == "registered"
    assert not mails(outbox, "stranger@example.com", "Confirm")
    assert mails(outbox, "stranger@example.com", "You're signed up") and mails(outbox, STAFF, "New signup: Stranger")   # round 6
    assert rows(pg, "SELECT artist_id FROM event_registration WHERE email = 'stranger@example.com'")[0]["artist_id"]
    nom = "/join/2026-12-18?as=vj&n=" + str(rows(pg, "SELECT id FROM event_registration WHERE email = 'kerri@example.com'")[0]["id"])
    assert _google_round(new, seen, next=urllib.parse.quote(nom, safe="")).headers["location"] == nom   # a VJ's nomination kept
    assert _google_round(TestClient(g.app), seen, next="https://evil.test/").headers["location"] == "/me"   # never elsewhere
    # A signup still waiting for its email link is confirmed by Google, as the link would: staff are told.
    signup(TestClient(g.app), email="late@example.com", name="Late")
    who.update(email="late@example.com")
    _google_round(TestClient(g.app), seen)
    assert rows(pg, "SELECT status FROM event_registration WHERE email = 'late@example.com'")[0]["status"] == "registered"
    assert mails(outbox, STAFF, "New signup: Late")
    who.update(email="kerri@example.com", email_verified=False)
    assert "could not confirm an email" in _google_round(TestClient(g.app), seen).text
    who.update(email=STAFF, email_verified=True)
    s = TestClient(g.app)
    assert _google_round(s, seen, staff=True).headers["location"] == "/staff/today"
    assert s.get("/staff/today").status_code == 200
    who.update(email="kerri@example.com")                                             # an artist is not staff
    assert "not on the CLUB66 staff list" in _google_round(TestClient(g.app), seen, staff=True).text
    # A callback whose state is not this browser's attempt is refused.
    t = TestClient(g.app); t.get("/auth/google", follow_redirects=False)
    assert "expired" in t.get("/auth/google/callback?state=forged&code=abc").text


def test_google_token_checks_are_strict():
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from club66_sync.google_signin import verified_email
    k, other = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
    base = {"iss": "https://accounts.google.com", "aud": "cid", "sub": "1", "iat": int(time.time()), "exp": int(time.time()) + 60,
            "nonce": "n", "email": "a@b.test", "email_verified": True}
    tok = lambda key=k, **kw: jwt.encode({**base, **kw}, key, algorithm="RS256")
    pub = lambda t: k.public_key()
    assert verified_email(tok(), "cid", "n", pub) == "a@b.test"
    assert verified_email(tok(other), "cid", "n", pub) is None                       # someone else's signature
    assert verified_email(tok(aud="x"), "cid", "n", pub) is None                     # for another app
    assert verified_email(tok(iss="https://evil.test"), "cid", "n", pub) is None      # not Google
    assert verified_email(tok(exp=int(time.time()) - 10), "cid", "n", pub) is None    # expired
    assert verified_email(tok(nonce="m"), "cid", "n", pub) is None                    # another attempt's token


def test_a_set_is_not_published_before_it_airs(penv):
    """Round-5 review: a recorded set could be released days before the show; the artist agreed to "after the show"."""
    make, outbox, pg, fake = penv
    client = make()
    rid, uid = approved_recording(client, outbox, pg)
    rows(pg, "UPDATE event SET starts_at = now() + interval '2 days' WHERE slug = '2026-12-18' RETURNING 1")
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days' WHERE id=%s RETURNING 1", rid)
    s = staff_of(client, outbox)
    assert "publishable after the show" in s.get("/staff/publishing").text
    did = prepare(s, uid)
    d = rows(pg, "SELECT publish_at, (SELECT starts_at FROM event WHERE slug='2026-12-18') AS show FROM delivery WHERE id = %s", did)[0]
    assert d["publish_at"] and d["publish_at"] > d["show"]                       # the draft waits for the show
    rows(pg, "UPDATE delivery SET publish_at = NULL WHERE id = %s RETURNING 1", did)
    s.post(f"/staff/deliveries/{did}", data={"csrf": csrf(s, f"/staff/deliveries/{did}"), "action": "release"})
    assert rows(pg, "SELECT status FROM delivery WHERE id = %s", did)[0]["status"] == "draft"   # refused before it airs
    assert "has not aired yet" in s.get(f"/staff/deliveries/{did}").text


def test_today_names_who_is_on_air_and_flags_it_outside_the_running_order(lenv):
    """Round-6 review: Today said "output on air" in green, with no name, while Show night said "not their slot"."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days', ingest_input='live/artist-a' WHERE id=%s RETURNING 1", rid)
    # Round-8 review: inputs are reused between shows. An older signup on the same input must not be named.
    old = verified(TestClient(client.app), outbox, fmt="live_audio_set", email="old@example.com")
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() - interval '30 days', ingest_input='live/artist-a', "
             "stage_name='Last Month' WHERE id=%s RETURNING 1", old)
    h = hashlib.sha256(code_in(client.get(f"/me/registrations/{rid}/live").text).encode()).hexdigest()
    telemetry(client, {"connected": {"live/artist-a": h}, "on_air": {"video": "visual:auto", "audio": "live/artist-a", "stopped": False}})
    page = s.get("/staff/today").text
    assert "Last Month" not in page.split("On air now")[1].split("</div>")[0]
    assert "On air now" in page and "sound: Kerri Chandler (Live input A)" in page and "Outside the running order" in page
    assert "Outside the running order" in s.get("/staff/programme?event=2026-12-18").text                  # the same element
    assert "outside their slot" in s.get(f"/staff?event=2026-12-18&sel={rid}").text                     # and the signup detail
    st = s.get("/staff/emergency/state").json()
    assert st["words"]["sound"] == "Kerri Chandler (Live input A)" and st["words"]["off"] == ["Kerri Chandler"]



def test_decisions_keep_the_queue_and_on_air_artists_are_guarded(lenv):
    """Round-7 review: deciding dropped staff out of their queue; Decline pulled an on-air artist's slot in one press."""
    client, outbox, pg = lenv
    a = verified(client, outbox, email="a@example.com")
    b = verified(TestClient(client.app), outbox, email="b@example.com")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    r = s.post(f"/staff/registrations/{a}", data={"csrf": tok, "action": "waitlist", "view": "review"}, follow_redirects=False)
    loc = r.headers["location"]
    assert "view=review" in loc and f"after={a}" in loc and "sel=" not in loc
    page = s.get(loc).text
    assert f'action="/staff/registrations/{b}"' in page                            # the next one in the queue is open
    # A confirmed artist on air cannot be declined from here.
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '1 day', ingest_input='live/artist-a' WHERE id=%s RETURNING 1", b)
    telemetry(client, {"on_air": {"video": "live/artist-a", "audio": "live/artist-a", "stopped": False}})
    r = s.post(f"/staff/registrations/{b}", data={"csrf": tok, "action": "decline", "sure": "1"}, follow_redirects=False)
    assert "on+air+now" in r.headers["location"] or "on%20air%20now" in r.headers["location"]
    assert rows(pg, "SELECT status FROM event_registration WHERE id=%s", b)[0]["status"] == "confirmed"


def test_replacing_a_file_keeps_the_optional_answers_and_artists_can_cancel(senv):
    client, outbox, pg, store = senv
    client.app.state.pg = pg
    rid = verified(client, outbox)
    data = b"ID3" + bytes(5000)
    r, tok = start(client, rid, kind="recording", filename="mix.mp3", size=len(data), rights_live=True, rights_publish=True)
    upload_chunks(client, r.json()["url"], data, 1 << 20)
    client.post(f"/me/uploads/{r.json()['id']}/complete", headers={"x-csrf": tok})
    rows(pg, "UPDATE upload SET rights_archive = true WHERE id = %s RETURNING 1", r.json()["id"])
    page = client.get(f"/me/registrations/{rid}/submit").text
    assert 'name="rights_archive" checked' in page and 'name="rights_publish" checked' in page   # carried over
    assert 'name="rights_live" checked' not in page and "carry over from your current file" in page
    r2, tok2 = start(client, rid, kind="recording", filename="mix2.mp3", size=len(data), rights_live=True)
    c = client.post(f"/me/uploads/{r2.json()['id']}/cancel", headers={"x-csrf": tok2})
    assert c.status_code == 200 and rows(pg, "SELECT status FROM upload WHERE id = %s", r2.json()["id"])[0]["status"] == "failed"
    assert "Cancel upload" in page


def test_one_show_picker_remembered_across_staff_pages(env):
    """Director, 21 Dec (round-7 review): four ways to switch show, none remembered."""
    client, outbox, pg = env
    rows(pg, "INSERT INTO event (slug, title, starts_at, reply_by, recordings_due) VALUES ('2026-11-20', 'CLUB66 Sessions', "
             "now() - interval '30 days', now() - interval '40 days', now() - interval '35 days') RETURNING id")
    s = _staff_client(client.app, outbox, STAFF)
    for page in ("/staff", "/staff/tasks", "/staff/show", "/staff/programme", "/staff/archive"):
        assert 'class="showpick"' in s.get(page + "?event=2026-12-18").text, page
    s.get("/staff/programme?event=2026-11-20")                                       # chosen once
    r = s.get("/staff/show", follow_redirects=False)
    assert r.status_code == 303 and "event=2026-11-20" in r.headers["location"]       # kept on the next page
    named = s.get("/staff/show?event=2026-12-18", follow_redirects=False)              # a link that names a show wins
    assert named.status_code == 200 and "TWO YEARS" in named.text
    assert s.get("/staff/tasks?event=", follow_redirects=False).status_code == 200      # "All shows" is a choice too


def test_the_visual_lane_reorders_with_the_same_editor(lenv):
    """Director, 21 Dec: one running-order editor for both lanes. Lengths and gaps keep; preview, then apply."""
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    ev = str(rows(pg, "SELECT id FROM event")[0]["id"])
    D = sd("2026-12-18T")
    slot(s, ev, "visual", D + "19:00", D + "19:30", "visual:auto")            # 30 min
    slot(s, ev, "visual", D + "19:40", D + "21:00", "visual:collection:calm")  # 10 min gap, 80 min
    page = s.get("/staff/programme?event=2026-12-18").text
    assert 'id="running-order-visual"' in page and 'name="operation" value="order"' in page
    a, b = [str(x["id"]) for x in rows(pg, "SELECT id FROM programme_slot WHERE lane='visual' ORDER BY starts_at")]
    form = {"csrf": csrf(s, "/staff/programme"), "event_id": ev, "lane": "visual", "selected": f"{b},{a}",
            "operation": "order", "minutes": "60", "timing": "keep", "why": "Loops first"}
    url = "/staff/programme/running-order"
    preview = s.post(url, data={**form, "action": "preview"})
    assert preview.status_code == 200 and "Confirm revision" in preview.text, preview.text[:300]
    expected = re.search(r'name="expected" value="([a-f0-9]{64})"', preview.text).group(1)
    r = s.post(url, data={**form, "action": "apply", "expected": expected}, follow_redirects=False)
    assert "error" not in r.headers["location"], r.headers["location"]
    after = rows(pg, "SELECT source, starts_at, ends_at FROM programme_slot WHERE lane='visual' ORDER BY starts_at")
    assert [x["source"] for x in after] == ["visual:collection:calm", "visual:auto"]
    assert (after[0]["ends_at"] - after[0]["starts_at"]).seconds == 80 * 60                 # lengths kept
    assert (after[1]["starts_at"] - after[0]["ends_at"]).seconds == 10 * 60                 # the gap kept
    bad = s.post(url, data={**form, "selected": a, "action": "preview"}, follow_redirects=False)   # not the lane's slots
    assert "does not match" in urllib.parse.unquote_plus(bad.headers.get("location", "")) or "does not match" in bad.text


def test_publishing_lists_cut_sets_from_the_archive(env, tmp_path):
    """Director, 21 Dec (round-7 review): archived live sets were picked by typing a storage path."""
    _, outbox, pg = env
    store = LocalStorage(tmp_path / "store", "https://sync.test")
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF],
                     secure_cookies=False, storage=store, archive_sets="gs://c66-archive/sets/")
    client = TestClient(app); client.app.state.pg = pg
    rid = verified(client, outbox, fmt="live_audio_set")
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() - interval '1 day', live_archive_ok=true, "
             "live_publish_ok=true WHERE id=%s RETURNING 1", rid)
    for name in ("programme-20261218-01-kerri-chandler.m4a", "programme-20261218-02-someone-else.m4a", "programme-20261218-01-kerri-chandler.mp4"):
        f = store.path("gs://c66-archive/sets/" + name); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"x" * 10)
    s = staff_of(client, outbox)
    page = s.get("/staff/publishing").text
    assert "programme-20261218-01-kerri-chandler.m4a" in page and 'value="gs://c66-archive/sets/programme-20261218-01-kerri-chandler.m4a"' in page
    assert "Not matched to an artist: programme-20261218-02-someone-else.m4a" in page
    assert ".mp4" not in page.split("Archived live sets")[1].split("Other file")[0]          # sound files only
    assert "Other file (enter its storage path)" in page



def test_show_night_says_whether_a_recorded_set_is_ready(lenv):
    """Round-8 review: a recorded set's row said only "Recorded set"."""
    client, outbox, pg = lenv
    rid = verified(client, outbox)
    s = staff_of(client, outbox)
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '1 day' WHERE id=%s RETURNING 1", rid)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',now() + interval '1 day',now() + interval '1 day 1 hour','file:kerri-chandler',%s,'t') RETURNING id", ev["id"], rid)
    assert "No file yet" in s.get("/staff/show?event=2026-12-18").text
    rows(pg, "INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, technical_status, "
             "rights_status, rights_live, rights_declared_at, completed_at) VALUES (%s,'recording',1,'o/x','mix.wav','audio/wav',10,'received',"
             "'approved','approved',true,now(),now()) RETURNING id", rid)
    assert "File approved · v1" in s.get("/staff/show?event=2026-12-18").text


def test_visuals_and_partners_milestones_check_themselves(lenv):
    """Round-9 review: Today called "Visuals cleared" late with no clip waiting and nothing to do."""
    client, outbox, pg = lenv
    rows(pg, "UPDATE visual_decision SET delivered_at = now() WHERE delivered_at IS NULL RETURNING 1")   # earlier tests' leftovers
    rows(pg, "UPDATE placement SET enabled = false WHERE enabled RETURNING 1")
    s = staff_of(client, outbox)
    telemetry(client, {"visual_review": [], "on_air": {"video": "visual:auto", "audio": "station:loop", "stopped": False}})
    s.get("/staff/today")
    st = {r["milestone"]: r for r in rows(pg, "SELECT milestone, status, updated_by FROM staff_task WHERE milestone IN ('visuals','partners')")}
    assert st["visuals"]["status"] == "done" and st["visuals"]["updated_by"] == "system"
    assert st["partners"]["status"] == "done"                                       # no placements: none this show
    telemetry(client, {"visual_review": [{"id": "clip-1"}], "on_air": {"video": "visual:auto", "audio": "station:loop", "stopped": False}})
    s.get("/staff/today")
    assert rows(pg, "SELECT status FROM staff_task WHERE milestone = 'visuals'")[0]["status"] == "todo"   # a clip waits: reopened


def test_one_next_show_action_from_studio_and_programme(env):
    """Round-9 review: Studio's duplicate (+35 days) and Programme's next show (second-to-last Friday) disagreed."""
    client, outbox, pg = env
    s = _staff_client(client.app, outbox, STAFF)
    rows(pg, "UPDATE event SET description='Two years of CLUB66', series='Friday Sessions', edition=4 WHERE slug='2026-12-18' RETURNING 1")
    r = s.post("/staff/events/2026-12-18", data={"csrf": csrf(s, "/staff/events/2026-12-18"), "action": "duplicate"}, follow_redirects=False)
    new_slug = r.headers["location"].split("/staff/events/")[1].split("?")[0]
    made = rows(pg, "SELECT * FROM event WHERE slug=%s", new_slug)[0]
    assert made["description"] == "Two years of CLUB66" and made["edition"] == 5 and made["registration_open"] is False
    assert made["starts_at"].astimezone(PT_ZONE).weekday() == 4                        # a Friday, as Programme's rule
    r2 = s.post("/staff/events/next", data={"csrf": csrf(s, "/staff/programme"), "source": "2026-12-18"}, follow_redirects=False)
    assert "event=" in r2.headers["location"]
    assert rows(pg, "SELECT count(*) AS n FROM event WHERE slug=%s", new_slug)[0]["n"] == 1


# ------------------------------------------------------------------ Event Studio in tabs (amendment CLUB66-ENG-AMD-2026-01)
def test_event_studio_tabs_each_part_its_own_page_and_actions_return_to_their_tab(lenv):
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    base = "/staff/events/2026-12-18"
    want = {"": "Event details", "/artwork": "Lineup poster", "/graphics": "Graphics package", "/signup": "Formats offered",
            "/history": "Every change to this event", "/continuity": "Station continuity"}
    for sub, text in want.items():
        page = s.get(base + sub).text
        tabs = page.split('<nav class="atabs" aria-label="Event Studio">')[1].split("</nav>")[0]
        assert text in page and tabs.count("<a ") == 6, sub
        assert f'href="{base}{sub}" aria-current="page"' in tabs and tabs.count("aria-current") == 1, sub
        assert "Make the next show" in page, sub                                # the state and its actions on every tab
    go = lambda path, **d: urllib.parse.unquote(s.post(path, data={"csrf": csrf(s, base), **d}, follow_redirects=False).headers["location"])
    # Each action returns to the tab it was pressed on, with what happened.
    assert go(base, action="approve", tab="graphics").startswith(base + "/graphics?msg=Approved")
    assert go(base, action="publish", tab="signup").startswith(base + "/signup?msg=Published on club66.tv")
    assert go(base, action="withdraw", tab="continuity").startswith(base + "/continuity?msg=Taken off club66.tv")
    assert go(base, action="approve", tab="../../login").startswith(base + "?msg=Approved")      # an unknown tab: Details
    assert go(base + "/poster", lineup="A", action="save").startswith(base + "/artwork?msg=")
    assert go(base + "/flyer", action="remove").startswith(base + "/artwork?msg=")
    assert go("/staff/graphics", event="2026-12-18", name="", card_label="x", sub_line="y", intermission="z").startswith(base + "/graphics?msg=Graphics not saved")
    assert go(base + "/registration", state="closed", reply_by="2026-12-10", default_set_minutes="60").startswith(base + "/signup?msg=")
    bad = go(base, action="save", title="")
    assert bad.startswith(base + "?msg=Not saved")
    page = s.get(base + "?msg=" + urllib.parse.quote("Not saved: x & y")).text
    assert 'class="notice bad"' in page and "Not saved: x &amp; y" in page     # a failed save carries the warning edge
    # Old links to a section of the one long page are sent to the tab that holds it.
    assert "'graphics-h': 'graphics'" in s.get(base).text and "registration: 'signup'" in s.get(base).text


def test_event_studio_live_preview_uses_the_engines_fill_ins(lenv):
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    rows(pg, "UPDATE event SET series = NULL, edition = 7, starts_at = '2026-12-19 03:00+00' WHERE slug = '2026-12-18' RETURNING 1")
    page = s.get("/staff/events/2026-12-18/graphics").text
    raw = page.split("data-fill='")[1].split("'")[0]
    vals = json.loads(html.unescape(raw))
    assert vals == {"title": "TWO YEARS", "series": "Sessions", "edition": "No. 7", "date": "18.12.2026"}   # Pacific date
    assert json.loads(html.unescape(page.split("data-accents='")[1].split("'")[0]))["red"] == "#e5484d"
    assert "textContent" in page and "innerHTML" not in page.split('id="gform"')[1].split("</script>")[0]   # text only


# ------------------------------------------------------------------ live content first (amendment CLUB66-ENG-AMD-2026-01)
def test_show_night_leads_with_what_is_live_while_the_show_is_on(lenv):
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]
    # Days before: the page as it was. No folds, the picker shown, Master Control's help at the top.
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by) VALUES "
             "(%s,'music',now() + interval '3 days',now() + interval '3 days 1 hour','file:a','Later','t') RETURNING 1", ev["id"])
    rows(pg, "INSERT INTO event (slug, title, starts_at, public_slug, reply_by) VALUES ('2027-01-22','JANUARY',now() + interval '30 days','2027-01-22',now() + interval '20 days') RETURNING 1")
    page = s.get("/staff/show?event=2026-12-18").text
    assert 'class="sn" id="sn"' in page and 'data-showing="0"' in page and '<details class="small pickfold">' not in page
    assert '<details class="small sn-done"' not in page and 'id="showpick"' in page
    assert page.index("How to open Master Control") < page.index('id="live-part"')
    # During the show: two sets finished, one on now, one next.
    rows(pg, "DELETE FROM programme_slot RETURNING 1")
    for a, b, t in (("-3 hours", "-2 hours", "First"), ("-2 hours", "-1 hour", "Second"), ("-1 hour", "+1 hour", "Third"), ("+1 hour", "+2 hours", "Fourth")):
        rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by) VALUES "
                 f"(%s,'music',now() + interval '{a}',now() + interval '{b}','file:x',%s,'t') RETURNING 1", ev["id"], t)
    played = "UPDATE programme_slot SET actual_start = starts_at, actual_end = ends_at WHERE ends_at <= now() RETURNING 1"
    rows(pg, played)                                   # the engine saw the finished sets go out
    page = s.get("/staff/show?event=2026-12-18").text
    assert 'class="sn showing" id="sn"' in page and 'data-showing="1"' in page
    fold = page.split('data-fold="music"')[1].split("</details>")[0]
    assert "2 sets done" in fold and "First" in fold and "Second" in fold and "Third" not in fold
    lane = page.split('id="lane-music"')[1].split("</section>")[0]
    assert lane.index("</details>") < lane.index("Third") < lane.index("Fourth")
    assert '<details class="small pickfold"><summary>Change show</summary>' in page                 # picker folded
    assert page.index("How to open Master Control") > page.index('id="live-part"')                  # help at the end
    part = s.get("/staff/show?event=2026-12-18&part=live").text                                     # the refresh carries it
    assert 'data-showing="1"' in part and 'data-fold="music"' in part
    # Every set finished, half an hour on: the whole lane folds, and the show is still "on" until then.
    for sl in rows(pg, "SELECT id FROM programme_slot ORDER BY starts_at"):     # earliest first: slots may not overlap
        rows(pg, "UPDATE programme_slot SET starts_at = starts_at - interval '2 hours 10 minutes', ends_at = ends_at - interval '2 hours 10 minutes' "
                 "WHERE id = %s RETURNING 1", sl["id"])
    rows(pg, played)
    page = s.get("/staff/show?event=2026-12-18").text
    assert "4 sets done" in page and page.count("<details") == page.count("</details>")
    # Round-13 review: a set the engine never started read "Done" and folded away. It is said, and stays in view.
    rows(pg, "UPDATE programme_slot SET actual_start = NULL, actual_end = NULL WHERE title = 'Second' RETURNING 1")
    page = s.get("/staff/show?event=2026-12-18").text
    fold = page.split('data-fold="music"')[1].split("</details>")[0]
    assert "1 set done" in fold and "First" in fold and "Second" not in fold
    second = page.split('data-name="Second"')[1].split("</li>")[0]
    assert '<span class="tag missed">Not seen on air</span>' in second and "Done" not in second


def test_today_puts_on_air_first_while_something_is_on_air(lenv):
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days', ingest_input='live/artist-a' WHERE id=%s RETURNING 1", rid)
    page = s.get("/staff/today").text
    assert 'aria-label="On air now"' not in page
    h = hashlib.sha256(code_in(client.get(f"/me/registrations/{rid}/live").text).encode()).hexdigest()
    telemetry(client, {"connected": {"live/artist-a": h}, "on_air": {"video": "visual:auto", "audio": "live/artist-a", "stopped": False}})
    page = s.get("/staff/today").text
    assert page.index('aria-label="On air now"') < page.index('<span class="label">Next show</span>') and page.count('aria-label="On air now"') == 1


def test_amendment_01_review_conditions_settle_countdown_and_guards(lenv):
    """Independent review of amendment 01 (Sophia Weiss): a set that has just finished does not fold at once; NEXT
    counts down on its own row; the other lane's next stays; every Studio tab guards unsaved changes and the state
    buttons."""
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]
    for a, b, t in (("-2 hours", "-1 minute", "Just ended"), ("-1 minute", "+1 hour", "On now"), ("+1 hour", "+2 hours", "After")):
        rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by) VALUES "
                 f"(%s,'music',now() + interval '{a}',now() + interval '{b}','file:x',%s,'t') RETURNING 1", ev["id"], t)
    page = s.get("/staff/show?event=2026-12-18").text
    assert 'class="sn showing"' in page and '<details class="small sn-done"' not in page            # one minute: not yet
    rows(pg, "UPDATE programme_slot SET starts_at = starts_at - interval '3 minutes', ends_at = ends_at - interval '3 minutes', "
             "actual_start = starts_at - interval '3 minutes', actual_end = ends_at - interval '3 minutes' "   # seen on air: it folds
             "WHERE title = 'Just ended' RETURNING 1")
    page = s.get("/staff/show?event=2026-12-18").text
    assert "1 set done" in page.split('id="lane-music"')[1].split("</section>")[0]                      # three minutes: folded
    nxt = page.split('class="next"')[1].split("</li>")[0] if 'class="next"' in page else page.split(' next"')[1].split("</li>")[0]
    assert "After" in nxt and 'class="in" data-at="' in nxt                                            # NEXT counts down on its row
    assert 'data-lane="visual"' in page and '<a href="#lane-visual">Visuals</a> next' in page
    for sub in ("", "/artwork", "/graphics", "/signup", "/continuity", "/history"):
        tab = s.get("/staff/events/2026-12-18" + sub).text
        assert 'id="savebar"' in tab and "closest('.st-acts button')" in tab, sub


def test_round_11_review_signup_all_or_nothing_and_a_history_that_says_what_changed(lenv):
    """Round-11 independent review: a signup save with an error saved the valid fields and said "Not saved"; History
    printed "edited" for every save, recorded few fields, and missed signup changes and graphics approvals."""
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    base = "/staff/events/2026-12-18"
    go = lambda path, **d: urllib.parse.unquote_plus(s.post(path, data={"csrf": csrf(s, base), **d}, follow_redirects=False).headers["location"])
    before = rows(pg, "SELECT registration_state, reply_by FROM event WHERE slug='2026-12-18'")[0]
    bad = go(base + "/registration", state="closed", reply_by="2027-06-01", default_set_minutes="60")
    assert "Not saved" in bad
    after = rows(pg, "SELECT registration_state, reply_by FROM event WHERE slug='2026-12-18'")[0]
    assert after == before                                                    # nothing saved, as it says
    assert "Registration closed" in go(base + "/registration", state="closed", default_set_minutes="75")
    ev = rows(pg, "SELECT * FROM event WHERE slug='2026-12-18'")[0]
    save = lambda **d: go(base, **{"action": "save", "title": ev["title"], "public_slug": ev["public_slug"], "series": ev["series"] or "",
                                   "subtitle": ev["subtitle"] or "", "description": ev["description"] or "",
                                   "starts": ev["starts_at"].astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M"), **d})
    assert "nothing had changed" in save()                                    # no change: no history line
    assert "Saved." in save(subtitle="Two years of CLUB66", description="A longer evening.")
    hist = rows(pg, "SELECT history FROM event WHERE slug='2026-12-18'")[0]["history"]
    assert [h["what"] for h in hist][-2:] == ["signup settings", "edited"]
    assert hist[-2]["changed"]["state"][1] == "Closed" and hist[-2]["changed"]["set length"] == ["60 min", "75 min"]
    assert hist[-1]["changed"]["subtitle"] == ["", "Two years of CLUB66"] and hist[-1]["changed"]["description"] == "changed"
    page = s.get(base + "/history").text
    assert "subtitle — → Two years of CLUB66" in page and "description changed" in page and "set length 60 min → 75 min" in page
    # A graphics revision saved and approved goes in the event's history.
    gp = lambda **d: s.post("/staff/graphics", data={"csrf": csrf(s, base), "event": "2026-12-18", **d}, follow_redirects=False)
    gp(name="Two Years", card_label="On air", sub_line="{title}", intermission="Back soon", accent="ink")
    pid = str(rows(pg, "SELECT id FROM graphics_package")[0]["id"])
    gp(action="approve", package_id=pid, revision="1")
    whats = [h["what"] for h in rows(pg, "SELECT history FROM event WHERE slug='2026-12-18'")[0]["history"]]
    assert "graphics revision 1 saved (not approved yet)" in whats and "graphics revision 1 approved for air" in whats
    rows(pg, "UPDATE event SET graphics_package_id = %s, graphics_revision = 1 WHERE slug='2026-12-18' RETURNING 1", pid)
    assert "approved by " + STAFF.split("@")[0] in s.get(base + "/graphics").text           # who approved it (was blank)
    # The preview starts as the form: the chosen revision's sub-line ("{title}"), filled.
    g = s.get(base + "/graphics").text
    assert 'id="pv-s">' + ev["title"] + "<" in g and 'value="{title}"' in g


def test_round_11_rescore_states_said_as_they_are(lenv):
    """Round-11 re-score: "On now" from the schedule with nothing started; planned times only; "Received" as green as
    approved; Late lost on a phone; no test date for live artists; "Cues from 6 PM" with no day; engine names."""
    from club66_sync.app import source_label
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    ev = rows(pg, "SELECT id, starts_at FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "UPDATE event_registration SET status='confirmed', ingest_input='live/artist-a', slot_starts_at=now() + interval '3 days' "
             "WHERE id=%s RETURNING 1", rid)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by) VALUES "
             "(%s,'music',now() - interval '10 minutes',now() + interval '50 minutes','file:x','Opening set','t') RETURNING 1", ev["id"])
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',now() + interval '3 days',now() + interval '3 days 1 hour','live/artist-a',%s,'t') RETURNING 1", ev["id"], rid)
    page = s.get("/staff/show?event=2026-12-18").text
    row = page.split('data-name="Opening set"')[1].split("</li>")[0]
    assert "Due now" in row and "On now" not in row and "started" not in row                      # nothing confirmed it
    rows(pg, "UPDATE programme_slot SET actual_start = now() - interval '9 minutes' WHERE title = 'Opening set' RETURNING 1")
    row = s.get("/staff/show?event=2026-12-18").text.split('data-name="Opening set"')[1].split("</li>")[0]
    assert "On now" in row and "started " in row                                                   # and when it did
    assert re.search(r"Cues from \w{3} \d{1,2} \w{3}, \d", page)                                     # a day when not today
    # The artist is told by when to test (two days before the show, as staff track it).
    me = client.get("/me").text
    assert re.search(r"By \w+ \d{1,2} \w+, \d{1,2}(:\d\d)? [AP]M Pacific</span><span class=\"local deadline-local\"", me)   # own time first (round 18)
    # Files: received and not checked is amber and says so; a new version needed has its own mark.
    rows(pg, "INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, "
             "technical_status, rights_status, rights_live, completed_at) VALUES (%s,'recording',1,'o/x','set.wav','audio/wav',100,"
             "'received','pending','pending',true,now()) RETURNING 1", rid)
    sub = client.get(f"/me/registrations/{rid}/submit").text
    assert 'status s-registered"><span class="dot"></span><span class="have-state">Received: being checked' in sub
    rows(pg, "UPDATE upload SET technical_status = 'rejected' RETURNING 1")
    assert 'status s-blocked"><span class="dot"></span><span class="have-state">New version needed' in client.get(f"/me/registrations/{rid}/submit").text
    # Tracker: Late on the phone line too.
    s.get("/staff/today")
    rows(pg, "UPDATE staff_task SET due_at = now() - interval '1 day', status = 'todo' WHERE id = (SELECT id FROM staff_task LIMIT 1) RETURNING 1")
    assert '<span class="ts-st warn" data-late=1>Late · ' in s.get("/staff/tasks").text
    assert source_label("visual:player") == "Visual loops"


def test_round_11_third_review_live_truth_and_records(lenv):
    """Round-11 third review: stale on-air on most staff pages; a dead input on air read "On air"; a name guessed from the
    open window shown as confirmed; History's bare "edited" on taking back a held edit; continuity changes not in the
    event's history; /join by a date key; Today's graphics item on the wrong tab."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days', ingest_input='live/artist-a' WHERE id=%s RETURNING 1", rid)
    evid = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]["id"]
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',now() + interval '2 days',now() + interval '2 days 1 hour','live/artist-a',%s,'t') RETURNING 1", evid, rid)
    assert TestClient(client.app).get("/staff/on-air").status_code == 403                       # staff only
    h = hashlib.sha256(code_in(client.get(f"/me/registrations/{rid}/live").text).encode()).hexdigest()
    telemetry(client, {"connected": {"live/artist-a": h}, "inputs": {"live/artist-a": {}},
                       "on_air": {"video": "visual:auto", "audio": "live/artist-a", "stopped": False}})
    part = s.get("/staff/on-air?here=today").text
    assert 'id="part-light"' in part and "airlight" in part and 'data-here="today"' in part
    assert "No picture or sound from Kerri Chandler" in part                                     # a dead input says so
    assert "named by their open window" not in part                                              # confirmed by stream code
    st = s.get("/staff/show/state.json?event=2026-12-18").json()["artists"][rid]
    assert st["text"] == "On air · no picture or sound"
    row = s.get("/staff/show?event=2026-12-18").text.split(f'id="r-{rid}"')[1].split("</li>")[0]
    assert '<span class="tag"><span aria-hidden="true">● </span>On air' in row and 'class="st air warn"' in row   # on air, with a symbol
    li = s.get("/staff/show?event=2026-12-18").text.split(f'<li id="r-{rid}"')[1].split(">")[0]
    assert " air" in li
    rows(pg, "UPDATE event SET recordings_due = now() + interval '1 day' WHERE slug='2026-12-18' RETURNING 1")
    join = client.get("/join/2026-12-18").text                                                       # deadlines in their own time, first
    assert '<span class="v lead-local"><span class="pt">' in join and 'class="local deadline-local" data-utc=' in join and "(dl ? 'before ' : '')" in join + shared(client)
    assert 'id="airlight-slot"' in s.get("/staff/today").text and "/staff/on-air?here=" in shared(s)
    # /join by the public link as well as the key; Studio shows the public one.
    pub = rows(pg, "SELECT public_slug FROM event WHERE slug='2026-12-18'")[0]["public_slug"]
    assert client.get(f"/join/{pub}").status_code == 200 and f"/join/{pub}" in s.get("/staff/events/2026-12-18/signup").text
    # History: taking back a held edit is named; continuity changes are in the event's history.
    rows(pg, "UPDATE event SET publish_state='published', approved_at=now() WHERE slug='2026-12-18' RETURNING 1")
    ev = rows(pg, "SELECT * FROM event WHERE slug='2026-12-18'")[0]
    base = dict(csrf=csrf(s, "/staff/events/2026-12-18"), action="save", public_slug=ev["public_slug"], series=ev["series"] or "",
                starts=ev["starts_at"].astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M"))
    s.post("/staff/events/2026-12-18", data={**base, "title": "HELD"}, follow_redirects=False)
    s.post("/staff/events/2026-12-18", data={**base, "title": ev["title"]}, follow_redirects=False)
    hist = rows(pg, "SELECT history FROM event WHERE slug='2026-12-18'")[0]["history"]
    assert hist[-1]["what"] == "edited: back to the published version, nothing held" and hist[-1]["changed"]["title"] == ["HELD", ev["title"]]
    s.post("/staff/events/2026-12-18/continuity", data={"csrf": csrf(s, "/staff/events/2026-12-18/continuity"), "action": "notes",
                                                        "expected_revision": "0", "station_notes": "Loop B at the break"})
    assert rows(pg, "SELECT history FROM event WHERE slug='2026-12-18'")[0]["history"][-1]["what"] == "continuity plan revision 1: notes saved"
    rows(pg, "INSERT INTO graphics_package (name) VALUES ('P') RETURNING 1")
    pid = rows(pg, "SELECT id FROM graphics_package")[0]["id"]
    rows(pg, "INSERT INTO graphics_revision (package_id, revision, spec, created_by) VALUES (%s,1,'{}','x') RETURNING 1", pid)
    assert 'href="/staff/events/2026-12-18/graphics"' in s.get("/staff/today").text



def test_round_12_review_said_as_it_is(lenv):
    """Round-12 review: the artist's On air chip refreshes; Continuity names staged files by their set and asks before
    removing; Programme does not say "nothing scheduled" as if nothing were on; an invited VJ is not asked a set length;
    staff page titles are consistent."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set")
    s = staff_of(client, outbox)
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days', ingest_input='live/artist-a' WHERE id=%s RETURNING 1", rid)
    me = client.get("/me").text
    assert f'data-rid="{rid}"' in me and "/live/status" in me                                     # the chip refreshes
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by) VALUES "
             "(%s,'music',now() + interval '2 days',now() + interval '2 days 1 hour','file:a','Night Mix','t') RETURNING 1", ev["id"])
    rows(pg, "INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, technical_status, "
             "rights_status, rights_live, completed_at) VALUES (%s,'recording',1,'o/r','backup.wav','audio/wav',100,'received','approved','approved',true,now()) RETURNING 1", rid)
    telemetry(client, {"sources": {"file:a": {"label": "Recorded · a", "audio": True}}, "on_air": {"video": "visual:auto", "audio": "safe", "stopped": False}})
    cont = s.get("/staff/events/2026-12-18/continuity").text
    assert "Night Mix&#39;s set in the running order" in cont or "Night Mix's set in the running order" in cont
    assert 'data-save="continuity notes"' in cont and "REVOKED" not in cont
    prog = s.get("/staff/programme?event=2026-12-18").text
    assert "nothing scheduled now" not in prog
    rows(pg, "UPDATE event_registration SET visuals='own_vj', vj_name='Lumen', vj_email='lumen@example.com' WHERE id=%s RETURNING 1", rid)
    vj = client.get(f"/join/2026-12-18?as=vj&n={rid}").text
    assert "Set length, in minutes" not in vj                                                        # follows the musician
    for path in ("/staff/partners", "/staff/audience", "/staff/resources", "/staff/emergency", "/staff/events/2026-12-18"):
        assert "CLUB66 staff</title>" in s.get(path).text, path


def test_show_pages_name_themselves_and_switch_shows(lenv):
    """Round-12 review: Signups, Programme and Event Studio used the show's title as their heading; Event Studio had no
    show switcher."""
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    rows(pg, "INSERT INTO event (slug, title, starts_at, public_slug, reply_by) VALUES ('2027-01-22','JANUARY',now() + interval '30 days','2027-01-22',now() + interval '20 days') RETURNING 1")
    for path, name in (("/staff?event=2026-12-18", "Signups"), ("/staff/programme?event=2026-12-18", "Programme"), ("/staff/events/2026-12-18", "Event Studio")):
        page = s.get(path).text
        assert f"<h1>{name}</h1>" in page and '<div class="showline"><strong>TWO YEARS</strong>' in page and "Change show" in page, path
    r = s.get("/staff/events?event=2027-01-22", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/staff/events/2027-01-22"
    # Its links under the show line stand alone now (no date around them): 24 px targets (round-12 audit).
    page = s.get("/staff/events/2026-12-18").text
    assert '<p class="st-meta"><a href="/staff/programme?event=2026-12-18">Programme</a>' in page and ".st-meta a { display:inline-flex; align-items:center; min-height:24px; }" in page + shared(s)


def test_graphics_preview_fits_without_moving_the_page(lenv):
    """Round-12 audit: on a phone the Graphics tab moved 0.033 as the preview's name shrank to fit and the "cut short"
    note appeared in the paragraph below. The note is said inside the frame, the name's line keeps its height, and the
    name is fitted as soon as the frame is read."""
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    page = s.get("/staff/events/2026-12-18/graphics").text
    frame, card, after = page.index('<div class="frame"'), page.index('<div class="ac"'), page.index('<p class="small">On air a name too long for one line')
    assert frame < page.index('id="pv-cut"') < card                  # inside the frame, over the picture
    assert card < page.index("fitName(n);") < after                  # fitted before the text under it is read
    assert "position:absolute; top:8px" in page and "line-height:max(21px, 3.6cqw)" in page
    assert "document.fonts.ready" in page                            # and again in the real font


def test_cut_sets_are_matched_to_the_show_they_were_cut_from(env, tmp_path):
    """Publishing matched a cut set to an artist by name alone: an artist booked again got last month's set under the
    coming show. A set belongs to the artist's first show that ended after its recording began, never one to come."""
    _, outbox, pg = env
    store = LocalStorage(tmp_path / "store", "https://sync.test")
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF],
                     secure_cookies=False, storage=store, archive_sets="gs://c66-archive/sets/")
    client = TestClient(app); client.app.state.pg = pg
    recent = verified(client, outbox, fmt="live_audio_set")                 # Kerri Chandler, played yesterday
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() - interval '1 day', live_archive_ok=true, "
             "live_publish_ok=true WHERE id=%s RETURNING 1", recent)
    ids = {}
    for slug, title, at in (("2026-11-20", "NOVEMBER", "now() - interval '30 days'"), ("2027-01-22", "JANUARY", "now() + interval '30 days'")):
        ev = rows(pg, f"INSERT INTO event (slug, title, starts_at, public_slug, reply_by) VALUES (%s,%s,{at},%s,{at}) RETURNING id", slug, title, slug)[0]["id"]
        ids[title] = rows(pg, "INSERT INTO event_registration (event_id, email, stage_name, format, requested_minutes, status, slot_starts_at, "
                              f"live_archive_ok, live_publish_ok, verified_at) VALUES (%s,'kerri@example.com','Kerri Chandler','live_audio_set',60,"
                              f"'confirmed',{at},true,true,now()) RETURNING id", ev)[0]["id"]
    stamp = lambda days: (datetime.now(timezone.utc) - timedelta(days=days, hours=1)).strftime("%Y%m%d-%H%M%S")
    old, new = f"programme-{stamp(30)}-01-kerri-chandler.m4a", f"programme-{stamp(1)}-01-kerri-chandler.m4a"
    for name in (old, new):
        f = store.path("gs://c66-archive/sets/" + name); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"x" * 10)
    page = staff_of(client, outbox).get("/staff/publishing").text
    row = lambda rid, name: f'value="{rid}"><input type="hidden" name="archive_object" value="gs://c66-archive/sets/{name}"'
    assert row(ids["NOVEMBER"], old) in page and row(recent, new) in page   # each under the show it was cut from
    assert "NOVEMBER · " in page                                              # with its date: recurring shows share a title
    assert f'value="{ids["JANUARY"]}"><input type="hidden" name="archive_object"' not in page   # never a show to come
    assert recording_began("gs://b/sets/" + old) is not None and recording_began("programme-20261218-01-x.m4a") is None


def test_signups_header_on_a_phone_does_not_repeat_the_list(lenv):
    """Round-12 review: on a phone the Signups header pushed the first signup off the first screen. Where the list gives
    the confirmed artists' times in running order, the running-order summary is left to wider screens."""
    client, outbox, pg = lenv
    rid = verified(client, outbox)
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]["id"]
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days' WHERE id=%s RETURNING 1", rid)
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
             "(%s,'music',now() + interval '2 days',now() + interval '2 days 1 hour','file:kerri-chandler',%s,'t') RETURNING id", ev, rid)
    s = staff_of(client, outbox)
    assert ".ro-sum.in-list { display:none; }" in s.get("/staff?event=2026-12-18&view=all").text
    for view, hidden in (("all", True), ("confirmed", True), ("live", True), ("review", False), ("waiting", False)):
        page = s.get(f"/staff?event=2026-12-18&view={view}").text
        assert ('<p class="ro-sum small in-list">' in page) == hidden and '<span class="label">Running order</span>' in page, view


def test_round_13_review_said_and_shown_as_it_is(lenv):
    """Round-13 review: Tracker's open editor said "Done"; a phone marked the first signup current with nothing open; a
    search counted the queues again ("0 to review" with one waiting); fields under 16 px on phones; Emergency's output
    had no symbol; the green room compared slot times with the phone's clock; eyebrows repeated the heading."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    s = staff_of(client, outbox)
    tasks = s.get("/staff/tasks").text
    assert "b.textContent = open ? 'Close' : 'Edit'" in tasks and "'Done' : 'Edit'" not in tasks
    assert "padding-right:60px" not in tasks and '<span class="thd">' in tasks
    page = s.get("/staff?event=2026-12-18&view=all").text                        # nothing chosen: the first is shown beside
    assert 'aria-current="true" data-auto>' in page and ".list a[data-auto] { background:none; box-shadow:none; }" in page
    assert ' data-auto>' not in s.get(f"/staff?event=2026-12-18&view=all&sel={rid}").text   # chosen: marked everywhere
    found = s.get("/staff?event=2026-12-18&q=nobody-matches-this").text            # a search narrows the list, not the counts
    assert '<b>1</b><span>To review</span>' in found and "0 signups matching" in found
    base = s.get("/staff/today").text
    base += shared(s)
    assert "font-size:max(16px, 1em) !important" in base and "padding:12px 0; min-height:44px; font-size:16px; }" in base
    assert '.att a::after { content:"\\2192"' in base and '<span class="label">CLUB66 staff</span>' in base
    assert "Staff · today" not in base and "code { font-family:var(--font-mono); font-size:max(12px, .92em);" in base   # never under 12 px
    emer = s.get("/staff/emergency").text
    assert "'\\u25cf'" in emer and "'\\u25a0'" in emer and "m.setAttribute('aria-hidden', 'true')" in emer
    assert "<h1>Resources</h1>" in s.get("/staff/resources").text
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days', ingest_input='live/artist-a' WHERE id=%s RETURNING 1", rid)
    green = client.get(f"/me/registrations/{rid}/live").text
    assert 'data-now="' in green and "Date.now() + skew < Date.parse" in green and "r.headers.get('date')" in green
    me = client.get("/me").text
    assert f'id="show-{rid}"' in me


def test_round_14_review_found_where_it_is_looked_for(lenv):
    """Round-14 review: a search on To review found nothing though a confirmed artist matched; the Archive command's
    date-shaped id read as the wrong week; the Graphics preview could not be read; Approve sat under the form that makes
    the next revision; menus did not close on Escape; cue groups had no names; the green room did not say off air."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days', genres='{deep house}' WHERE id=%s RETURNING 1", rid)
    other = TestClient(client.app)
    signup(other, email="waiting@example.com", name="Waiting One")
    other.get(link(mails(outbox, "waiting@example.com")[0], "verify"))
    s = staff_of(client, outbox)
    assert 'aria-current="page"><b>1</b><span>To review</span>' in s.get("/staff?event=2026-12-18").text   # opens on To review
    found = s.get("/staff?event=2026-12-18&view=all&q=house").text                                       # the form searches All
    assert 'id="r-' + str(rid) + '"' in found and '<input type="hidden" name="view" value="all">' in found
    narrowed = s.get("/staff?event=2026-12-18&view=review&q=house").text
    assert "Nothing in this queue matches; 1 in <a" in narrowed
    rows(pg, "UPDATE event SET starts_at = starts_at + interval '7 days' WHERE slug='2026-12-18' RETURNING 1")
    arch = s.get("/staff/archive?event=2026-12-18").text
    assert "<summary>For the archive cutter on the engine server</summary>" in arch and "c66 archive-cut 2026-12-18" in arch   # folded (round 18)
    g = s.get("/staff/events/2026-12-18/graphics").text
    assert '<p class="pv-reads"><span class="label">The card reads</span>' in g and "getElementById('pv-rs')" in g
    s.post("/staff/graphics", data={"csrf": csrf(s, "/staff/events/2026-12-18/graphics"), "event": "2026-12-18", "name": "TWO YEARS",
                                    "card_label": "Now playing", "sub_line": "{title}", "intermission": "Next", "accent": "ink"})
    g = s.get("/staff/events/2026-12-18/graphics").text
    revs = g.split('class="revlist"')[1].split("</ol>")[0]
    assert 'value="approve">Approve r1 for air</button>' in revs and 'value="approve"' not in g.split('id="gform"')[1].split("</section>")[0]
    # A show with no package takes the new one as its choice (nothing changes on air: it is not approved). Once r1 is
    # approved, saving r2 leaves r1 chosen; the form shows r2, which can be approved, then taken.
    pid = str(rows(pg, "SELECT id FROM graphics_package")[0]["id"])
    gp = lambda **d: s.post("/staff/graphics", data={"csrf": csrf(s, "/staff/events/2026-12-18/graphics"), "event": "2026-12-18", **d}, follow_redirects=False)
    gp(action="approve", package_id=pid, revision="1")
    r = gp(package_id=pid, card_label="Up now", sub_line="{title}", intermission="Next", accent="ink")
    assert "approved revision stays on air until you approve and take 2" in urllib.parse.unquote(r.headers["location"])
    assert rows(pg, "SELECT graphics_revision FROM event WHERE slug='2026-12-18'")[0]["graphics_revision"] == 1
    g = s.get("/staff/events/2026-12-18/graphics").text
    assert "Saving makes revision 3" in g and 'value="Up now"' in g
    revs = g.split('class="revlist"')[1].split("</ol>")[0]
    assert 'Approve r2 for air' in revs and 'Approve r1' not in revs
    gp(action="approve", package_id=pid, revision="2")
    assert ">Take r2</button>" in s.get("/staff/events/2026-12-18/graphics").text
    assert "details.pmenu[open], details.mored[open]" in g + shared(s) and "e.key !== 'Escape'" in shared(s)
    rows(pg, "UPDATE event_registration SET test_until = now() + interval '2 hours', ingest_input='live/artist-a' WHERE id=%s RETURNING 1", rid)
    det = s.get(f"/staff?event=2026-12-18&sel={rid}").text                                          # its window open: cues
    assert 'role="group" aria-label="Before the set"' in det and 'aria-pressed="false"' in det
    green = client.get(f"/me/registrations/{rid}/live").text
    assert "\"You're off air.\"" in green


def test_round_15_review_live_state_kept_true_everywhere(lenv):
    """Round-15 review: the header light stayed as loaded on Show night and Emergency, and said nothing for stopped;
    Emergency read a signed-out operator as "engine not reporting"; Today put stopped below the milestones; an expired
    upload session was reused at every try; the revision row broke on a phone."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    s = staff_of(client, outbox)
    telemetry(client, {"on_air": {"video": "safe:slate", "audio": "safe:silence", "stopped": True}})
    today = s.get("/staff/today").text
    assert '<a class="airlight warn" href="/staff/emergency"><span class="dot" aria-hidden="true"></span><span class="t">Output stopped</span></a>' in today
    assert today.index('aria-label="On air now"') < today.index('id="att-h"')                     # stopped first
    assert '<span class="sym" aria-hidden="true">■</span><b>Stopped</b>' in today
    assert "setInterval(upd, own ? 5000 : 15000)" in shared(s) and "stale('signed out')" in shared(s)  # every staff page
    emer = s.get("/staff/emergency").text
    assert "Unknown: you are signed out. Sign in again to use this page" in emer and "r.status === 403" in emer
    sub = s.get("/staff/events/2026-12-18/graphics").text
    assert ".revlist li { grid-template-columns:32px minmax(0, 1fr);" in sub
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days' WHERE id=%s RETURNING 1", rid)
    up = client.get(f"/me/registrations/{rid}/submit").text
    assert "if (e.status !== 404 && e.status !== 410) throw e;" in up and "start the upload afresh" in up and "%) · keep this page open" in up
    assert "can be added (" in s.get("/staff/audience").text
    rows(pg, "INSERT INTO event (slug, title, starts_at, public_slug, reply_by, registration_open) VALUES "
             "('2026-11-20','NOVEMBER',now() - interval '30 days','2026-11-20',now() - interval '40 days',false) RETURNING 1")
    closed = client.get("/join/2026-11-20").text                                   # a past show: no invitation to take part
    assert "An online CLUB66 transmission" in closed and "We'd love you to take part" not in closed and "We&#39;d love you" not in closed


def test_round_16_review_by_hand_said_as_by_hand(lenv):
    """Round-16 review: a soundcheck passed by hand read exactly as one the engine measured and recorded no one; the
    Programme slot form nested two labels; the Files tab counted each file twice; a disabled tile looked selectable; the
    artist's next step gave a date without a time or zone."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '5 days', ingest_input='live/artist-a' WHERE id=%s RETURNING 1", rid)
    me = client.get("/me").text
    assert "Pacific:" in me.split('class="me-next"')[1].split("</div>")[0] or " Pacific" in me.split('class="me-next"')[1].split("</div>")[0]
    assert 'class="local deadline-local" data-utc="' in me.split('class="me-next"')[1].split("</div>")[0]
    s = staff_of(client, outbox)
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": csrf(s, "/staff"), "action": "soundcheck:passed"})
    reg = rows(pg, "SELECT soundcheck, soundcheck_by FROM event_registration WHERE id=%s", rid)[0]
    assert reg["soundcheck"] == "passed" and reg["soundcheck_by"] == STAFF.lower()
    assert rows(pg, "SELECT 1 FROM staff_activity WHERE subject=%s AND what LIKE 'passed their soundcheck by hand%%'", f"registration:{rid}")
    green = client.get(f"/me/registrations/{rid}/live").text
    assert "Marked done by the show team" in green and "You're set for the night" not in green
    assert client.get(f"/me/registrations/{rid}/live/status").json()["by_hand"] is True
    assert "marked done by the show team" in client.get("/me").text
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": csrf(s, "/staff"), "action": "soundcheck:reset"})
    assert rows(pg, "SELECT soundcheck_by FROM event_registration WHERE id=%s", rid)[0]["soundcheck_by"] is None
    prog = s.get("/staff/programme?event=2026-12-18").text
    assert "<label>Contributor\n    <select name=\"registration_id\">" in prog and "<label>Contributor\n    {% if" not in prog
    assert "querySelectorAll('.sub').length" in shared(s)
    ev = rows(pg, "SELECT id FROM event WHERE slug='2026-12-18'")[0]["id"]
    vj = client.get(f"/join/2026-12-18?as=vj&n={rid}").text                         # not a nomination: a plain VJ form
    assert ".tile:has(> input:disabled) { opacity:.45;" in shared(client)


def test_shared_styles_and_scripts_are_cached_files(lenv):
    """Round-16 review: about 60 KB of the same styles and scripts went inline in every page and was never cached. Pages
    link them by a version of their content; the files are kept a year, and a change gets a new address."""
    client, outbox, pg = lenv
    page = client.get("/join").text
    assert "function c66Local(el)" in page                                            # what runs before first paint stays in the page
    for n in ("portal.css", "portal.js"):
        m = re.search(r'/assets/' + re.escape(n) + r'\?v=([0-9a-f]{12})"', page)
        assert m, n
        r = client.get(f"/assets/{n}?v={m.group(1)}")
        assert r.status_code == 200 and "max-age=31536000, immutable" in r.headers["cache-control"]
        assert hashlib.sha256(r.content).hexdigest()[:12] == m.group(1)                 # the version is the content
    assert "<style>\n  :root" not in page and len(page) < 40000                        # no longer inline
    assert client.get("/assets/../app.py").status_code == 404 and client.get("/assets/other.js").status_code == 404


def test_programme_keeps_to_the_programme_and_own_time_reads_as_text(lenv):
    """Round-16 review: Programme held the timeline, running order, slots, a template copy and a second "make the next
    show"; the artist's own time was set as whole mono sentences."""
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    rows(pg, "INSERT INTO event (slug, title, starts_at, public_slug, reply_by) VALUES ('2027-01-22','JANUARY',now() + interval '30 days','2027-01-22',now() + interval '20 days') RETURNING 1")
    prog = s.get("/staff/programme?event=2026-12-18").text
    assert '<details class="setup"><summary>Programme template: copy the layout of another show</summary>' in prog
    assert 'action="/staff/events/next"' not in prog and 'made in <a href="/staff/events/2026-12-18">Event Studio</a>' in prog
    rows(pg, "DELETE FROM event WHERE slug <> '2026-12-18' RETURNING 1")
    import psycopg
    with psycopg.connect(pg, autocommit=True) as c:                                # the per-test reset keeps this show: put it back
        c.execute("CREATE TABLE ev_keep AS SELECT * FROM event WHERE slug = '2026-12-18'")
        c.execute("DELETE FROM event")
        try:
            empty = s.get("/staff/programme").text                                 # no show at all: the first is made here
            assert "<h2>First show</h2>" in empty and "Create the first show" in empty
        finally:
            c.execute("INSERT INTO event SELECT * FROM ev_keep")
            c.execute("DROP TABLE ev_keep")
    assert rows(pg, "SELECT 1 FROM event WHERE slug = '2026-12-18'")
    css = shared(s)
    assert ".local { font-family:var(--font); font-size:14px;" in css and ".tnum, time, .status" in css and ".local, .tnum" not in css


def test_round_17_review_what_airs_and_what_waits_said_true(lenv):
    """Round-17 review: Event Studio said an unapproved choice meant the station default while an older approved revision
    would air; a failed file stayed "to check" for good; the files milestone fell due before the artists' deadline; form
    errors used the on-air red."""
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    gp = lambda **d: s.post("/staff/graphics", data={"csrf": csrf(s, "/staff/events/2026-12-18/graphics"), "event": "2026-12-18", **d}, follow_redirects=False)
    gp(name="TWO YEARS", card_label="Now playing", sub_line="{title}", intermission="Next", accent="ink")
    pid = str(rows(pg, "SELECT id FROM graphics_package")[0]["id"])
    det = s.get("/staff/events/2026-12-18").text
    assert "No revision approved yet: the engine draws the CLUB66 default card." in det
    gp(action="approve", package_id=pid, revision="1")
    gp(package_id=pid, card_label="Up now", sub_line="{title}", intermission="Next", accent="ink")
    rows(pg, "UPDATE event SET graphics_revision = 2 WHERE slug='2026-12-18' RETURNING 1")   # r2 chosen, not approved
    det = s.get("/staff/events/2026-12-18").text
    assert "the engine draws r1 of “TWO YEARS”, the newest approved revision; r2, chosen, takes over once it is approved" in det
    assert "otherwise the engine keeps the CLUB66 default" not in det
    # A file that failed its check, rights not yet reviewed: waiting for a new version, not "to check".
    rid = verified(client, outbox)
    rows(pg, "INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, technical_status, "
             "rights_status, rights_live, rights_declared_at, completed_at) VALUES (%s,'recording',1,'o/x','x.mp4','video/mp4',10,'received',"
             "'rejected','pending',true,now(),now()) RETURNING id", rid)
    page = s.get("/staff?event=2026-12-18&view=all").text
    assert "<b>0</b><span>Files to check</span>" in page and " to check</span>" not in page.split('class="list"')[1]
    # The files milestone never falls before the artists' own deadline.
    from club66_sync.staff_ops import milestone_due
    start = datetime(2026, 12, 27, 3, tzinfo=timezone.utc)
    late_files = {"starts_at": start, "recordings_due": datetime(2026, 12, 26, 7, 59, 59, tzinfo=timezone.utc)}
    assert milestone_due(late_files, "files", 1) == late_files["recordings_due"]
    css = shared(s)
    assert ".errsum { border:2px solid var(--amber);" in css and '[aria-invalid="true"] { border-bottom-color:var(--amber)' in css
    assert 'class="em-link"' in s.get("/staff/resources").text
    live = verified(TestClient(client.app), outbox, fmt="live_audio_set", email="aisha@example.com")   # a live set, no answer yet
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '2 days' WHERE id=%s RETURNING 1", live)
    assert "No answer</span>" in s.get("/staff/archive?event=2026-12-18").text                # not their answer: none given
    assert '<details class="small next-show"><summary>Make the next show</summary>' in det


def test_one_final_schedule_email_not_one_per_change(lenv):
    """Director, 22 Dec: "don't alert the artist on every slot change; maybe a final update x days before the show".
    A first confirmation is emailed; moves before the final point are not; each confirmed artist gets one final
    schedule email; after it, a change is emailed at once. Also: Check your email can send a new link."""
    client, outbox, pg = lenv
    show = (datetime.now(PT_ZONE) + timedelta(days=10)).replace(hour=19, minute=0, second=0, microsecond=0)
    rows(pg, "UPDATE event SET starts_at = %s, recordings_due = %s RETURNING 1", show, show - timedelta(days=4))
    at = lambda h: (show + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M")
    rid = verified(client, outbox, fmt="live_audio_set", email="kerri@example.com")
    late = verified(TestClient(client.app), outbox, fmt="live_audio_set", email="late@example.com")   # booked after the final date
    rows(pg, "UPDATE event SET reply_by = %s RETURNING 1", show - timedelta(days=13))           # signup closed two days ago
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": at(1), "email_choice": "1", "email": "1"})
    first = mails(outbox, "kerri@example.com", "Confirmed")
    assert len(first) == 1 and "Times can still change until" in first[0]["text"]
    # Before the final point: the move form leaves the email unticked, and saving it emails nobody.
    page = s.get(f"/staff?event=2026-12-18&sel={rid}").text
    assert "Artists are not emailed changes until" in page and "the new time now" not in page      # the one rule (round 20)
    r = s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": at(2), "email_choice": "1"}, follow_redirects=False)
    assert "final schedule email on" in urllib.parse.unquote_plus(r.headers["location"])
    assert not mails(outbox, "kerri@example.com", "New time") and len(mails(outbox, "kerri@example.com")) == 3   # verify, signed up, confirmed
    me = TestClient(client.app)
    me.post("/login", data={"csrf": csrf(me, "/login"), "email": "kerri@example.com"})
    follow_signin(me, link(mails(outbox, "kerri@example.com", "sign-in link")[-1], "session"))
    assert "Can change until" in me.get("/me").text
    assert client.app.state.send_final_schedules() == 0                           # not yet
    # The final point: one email with the current time, once.
    rows(pg, "UPDATE notification SET created_at = created_at - interval '2 days' RETURNING 1")   # all sent before it
    client.app.state.final_schedule_days = 11                                      # the final point: yesterday
    assert client.app.state.send_final_schedules() == 1 and client.app.state.send_final_schedules() == 0
    fin, = mails(outbox, "kerri@example.com", "Final schedule")
    assert f"{(show + timedelta(hours=2)).strftime('%-I')}–{(show + timedelta(hours=3)).strftime('%-I %p')} Pacific" in fin["text"] and "connection test is still to do" in fin["text"]
    assert "Your final time: if it changes, we email you." in me.get("/me").text
    # After it, a move is emailed at once (ticked by default), and a late booking is not sent a second, final email.
    assert "Email Kerri Chandler the new time</label>" in s.get(f"/staff?event=2026-12-18&sel={rid}").text
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": at(3), "email_choice": "1", "email": "1"})
    assert len(mails(outbox, "kerri@example.com", "New time")) == 1
    s.post(f"/staff/registrations/{late}", data={"csrf": tok, "action": "confirm", "slot": at(0), "email_choice": "1", "email": "1"})
    assert len(mails(outbox, "late@example.com", "Confirmed")) == 1 and "Times can still change" not in mails(outbox, "late@example.com", "Confirmed")[0]["text"]
    assert client.app.state.send_final_schedules() == 0 and not mails(outbox, "late@example.com", "Final schedule")
    # Check your email: a new link without filling in the form again; the same answer for an unknown address.
    rows(pg, "UPDATE event SET reply_by = %s RETURNING 1", show - timedelta(hours=2))          # signup open again for this part
    a = TestClient(client.app)
    page = signup(a, email="new@example.com", name="New Artist").text
    assert "Email me a new link" in page
    act = re.search(r'action="(/join/[^"]+/resend)"', page).group(1)
    tok2 = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
    r = a.post(act, data={"csrf": tok2, "email": "new@example.com"})
    assert "a new link is on its way" in r.text and len(mails(outbox, "new@example.com", "Confirm")) == 2
    r = a.post(act, data={"csrf": tok2, "email": "nobody@example.com"})
    assert "a new link is on its way" in r.text and not mails(outbox, "nobody@example.com")


def test_round_18_review_one_email_rule_said_and_kept(lenv):
    """Round-18 review: after the final date the defaults differed by page; a slot change could email an artist who was
    only signed up; Signups' copy said the opposite of the defaults; Signups showed problems in red."""
    client, outbox, pg = lenv
    show = (datetime.now(PT_ZONE) + timedelta(days=10)).replace(hour=19, minute=0, second=0, microsecond=0)
    rows(pg, "UPDATE event SET starts_at = %s RETURNING 1", show)
    at = lambda h: (show + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M")
    s = staff_of(client, outbox)
    ev = str(rows(pg, "SELECT id FROM event")[0]["id"])
    signed = verified(client, outbox, fmt="live_audio_set", email="signed@example.com")      # signed up, not confirmed
    rows(pg, "UPDATE event SET reply_by = %s RETURNING 1", show - timedelta(days=13))           # signup closed
    # Before the final date: every form says changes are not emailed until then.
    prog = s.get("/staff/programme?event=2026-12-18").text
    assert "Artists are not emailed changes until" in prog and "The contributor is told" not in prog
    page = s.get(f"/staff?event=2026-12-18&sel={signed}&view=all").text
    assert ".notice.bad { border-color:var(--red); }" not in page and ".rv-rejected { color:var(--amber); }" in page
    # After it: a slot of an artist who is only signed up is never emailed, moved or cancelled.
    client.app.state.final_schedule_days = 11
    assert slot(s, ev, "music", at(0), at(1), "live/artist-a", reg=signed).status_code == 303
    sid = str(rows(pg, "SELECT id FROM programme_slot WHERE registration_id = %s", signed)[0]["id"])
    slot(s, ev, "music", at(1), at(2), "live/artist-a", reg=signed, slot_id=sid, expected_revision="1")
    slot(s, ev, "music", at(1), at(2), "live/artist-a", reg=signed, slot_id=sid, action="cancel", expected_revision="2")
    assert not mails(outbox, "signed@example.com", "Your set")
    prog = s.get("/staff/programme?event=2026-12-18").text
    assert "The schedule is final: a confirmed artist whose time changes or is cancelled is emailed straight away." in prog
    # A confirmed artist after it: Signups says moving emails, with the box ticked.
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=%s WHERE id=%s RETURNING 1", show, signed)
    page = s.get(f"/staff?event=2026-12-18&sel={signed}").text
    assert "The schedule is final: moving emails the new time unless you untick it." in page
    assert 'name="email" value="1" checked> Email' in page
    # An unknown confirmation link is not called expired; recovery pages use the main button.
    r = client.get("/verify/not-a-real-token")
    assert "Link not valid" in r.text and "valid or has expired" in r.text and 'class="btn primary" href="/join"' in r.text


def test_round_19_review_a_confirmed_slot_is_not_cancelled_and_the_final_date_waits_for_signup(lenv):
    """Round-19 review: a cancelled slot kept the artist "booked" at the old time and the final schedule confirmed it;
    the final date could fall while signup was open, and no screen showed it."""
    client, outbox, pg = lenv
    show = (datetime.now(PT_ZONE) + timedelta(days=10)).replace(hour=19, minute=0, second=0, microsecond=0)
    rows(pg, "UPDATE event SET starts_at = %s RETURNING 1", show)
    at = lambda h: (show + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M")
    rid = verified(client, outbox, fmt="live_audio_set", email="kerri@example.com")
    s = staff_of(client, outbox)
    ev = str(rows(pg, "SELECT id FROM event")[0]["id"])
    # The final date never falls before the line-up is due (two days after signup closes, by the day before the show).
    late_close = show - timedelta(days=1, hours=2)
    rows(pg, "UPDATE event SET reply_by = %s RETURNING 1", late_close)
    assert client.app.state.final_schedule_at(rows(pg, "SELECT * FROM event")[0]) == show - timedelta(days=1)
    rows(pg, "UPDATE event SET reply_by = %s RETURNING 1", show - timedelta(days=4))
    assert client.app.state.final_schedule_at(rows(pg, "SELECT * FROM event")[0]) == show - timedelta(days=2)
    rows(pg, "UPDATE event SET reply_by = %s RETURNING 1", show - timedelta(days=13))
    assert client.app.state.final_schedule_at(rows(pg, "SELECT * FROM event")[0]) == show - timedelta(days=3)
    # ...and it is a milestone on Today and the Tracker.
    s.get("/staff/today?event=2026-12-18")
    fin = rows(pg, "SELECT due_at, t_minus FROM staff_task WHERE milestone = 'final'")
    assert len(fin) == 1 and fin[0]["due_at"] == show - timedelta(days=3) and fin[0]["t_minus"] == 3
    # A confirmed artist's only slot is not cancelled from Programme: they would stay "booked" at the old time. The
    # booking ends on Signups (waitlist or decline), which takes the slot out with it.
    s.post(f"/staff/registrations/{rid}", data={"csrf": csrf(s, "/staff"), "action": "confirm", "slot": at(1), "email_choice": "1", "email": "1"})
    assert slot(s, ev, "music", at(1), at(2), "live/artist-a", reg=rid).status_code == 303
    sid = str(rows(pg, "SELECT id FROM programme_slot WHERE registration_id = %s", rid)[0]["id"])
    r = slot(s, ev, "music", at(1), at(2), "live/artist-a", reg=rid, slot_id=sid, action="cancel", expected_revision="1")
    assert "is confirmed for this slot: move it instead" in urllib.parse.unquote_plus(r.headers["location"])
    assert rows(pg, "SELECT status FROM programme_slot WHERE id = %s", sid)[0]["status"] == "planned"
    from club66_sync.programme import order_plan
    planned = [{**rows(pg, "SELECT * FROM programme_slot WHERE id = %s", sid)[0], "registration_status": "confirmed", "stage_name": "Kerri Chandler"}]
    ev_row = rows(pg, "SELECT * FROM event")[0]
    other = {"id": "00000000-0000-0000-0000-000000000001", "stage_name": "Other", "requested_minutes": 30, "status": "confirmed", "format": "live_audio_set"}
    plan = order_plan(ev_row, [other], planned, show + timedelta(hours=3), 0, None, datetime.now(timezone.utc), cancel_missing=True)
    assert any("is confirmed: keep them in the order, or waitlist or decline them" in x for x in plan["refusals"])
    r = s.post(f"/staff/registrations/{rid}", data={"csrf": csrf(s, "/staff"), "action": "waitlist", "sure": "1"}, follow_redirects=False)
    assert rows(pg, "SELECT status FROM programme_slot WHERE id = %s", sid)[0]["status"] == "cancelled", (r.status_code, r.text[:300])
    me = TestClient(client.app)
    me.post("/login", data={"csrf": csrf(me, "/login"), "email": "kerri@example.com"})
    follow_signin(me, link(mails(outbox, "kerri@example.com", "sign-in link")[-1], "session"))
    assert "Your set:" not in me.get("/me").text                                  # waitlisted: no time shown
    client.app.state.final_schedule_days = 11
    rows(pg, "UPDATE notification SET created_at = created_at - interval '2 days' RETURNING 1")
    assert client.app.state.send_final_schedules() == 0 and not mails(outbox, "kerri@example.com", "Final schedule")
    # Email buttons open the artist's page (sign-in only when needed), not the sign-in form.
    assert "https://sync.test/me" in mails(outbox, "kerri@example.com", "Confirmed")[0]["text"]


def test_round_20_review_final_email_in_own_time_and_true_to_the_files(lenv):
    """Round-20 review: the final schedule gave Pacific only and counted artwork (or a rejected file) as the recording;
    the VJ invitation said a musician still in review "is playing"; a long page name under More pushed the menu off."""
    client, outbox, pg = lenv
    from club66_sync.programme import say_times
    a, b = datetime(2026, 12, 27, 3, tzinfo=timezone.utc), datetime(2026, 12, 27, 4, tzinfo=timezone.utc)
    assert say_times(a, b, "Europe/Berlin") == "Sunday 27 December, 4–5 AM your time (Europe/Berlin); Saturday 26 December, 7–8 PM Pacific"
    assert say_times(a, b, "America/Los_Angeles") == "Saturday 26 December, 7–8 PM Pacific"
    show = (datetime.now(PT_ZONE) + timedelta(days=10)).replace(hour=19, minute=0, second=0, microsecond=0)
    rows(pg, "UPDATE event SET starts_at = %s, recordings_due = %s RETURNING 1", show, show - timedelta(days=4))
    rid = verified(client, outbox, fmt="prerecorded_mix", email="kerri@example.com")
    rows(pg, "UPDATE event SET reply_by = %s RETURNING 1", show - timedelta(days=13))
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=%s WHERE id=%s RETURNING 1", show, rid)
    # Artwork only: the recording has not arrived.
    rows(pg, "INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, technical_status, "
             "rights_status, completed_at) VALUES (%s,'artwork',1,'o/a','a.jpg','image/jpeg',10,'received','approved','approved',now()) RETURNING 1", rid)
    client.app.state.final_schedule_days = 11
    assert client.app.state.send_final_schedules() == 1
    fin, = mails(outbox, "kerri@example.com", "Final schedule")
    assert "your time (Europe/Berlin); " in fin["text"] and "Pacific" in fin["text"] and "has not arrived yet" in fin["text"]
    # The VJ invitation implies no booking for a musician still in review.
    s = staff_of(client, outbox)
    rows(pg, "UPDATE event SET reply_by = %s RETURNING 1", show - timedelta(hours=3))
    mus = verified(TestClient(client.app), outbox, fmt="live_audio_set", email="mus@example.com",)
    rows(pg, "UPDATE event_registration SET visuals='own_vj', vj_name='Lumen', vj_email='vj@example.com' WHERE id=%s RETURNING 1", mus)
    s.post(f"/staff/registrations/{mus}/invite-vj", data={"csrf": csrf(s, "/staff")})
    inv = mails(outbox, "vj@example.com")
    assert inv and "Their set isn't confirmed yet." in inv[-1]["text"] and "Signing up isn't a booking" in inv[-1]["text"]
    # Menu: short page names, and the one email rule on Signups before the final date.
    nav = s.get("/staff/archive").text
    assert '<span aria-current="page" title="Archive">Archive</span>' in nav and "<h1>Archive</h1>" in nav
    client.app.state.final_schedule_days = 3
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=%s WHERE id=%s RETURNING 1", show + timedelta(hours=1), mus)
    page = s.get(f"/staff?event=2026-12-18&sel={mus}").text
    assert "the new time now" not in page and "Artists are not emailed changes until" in page


def test_round_21_review_a_released_booking_is_told_and_live_state_is_not_invented(lenv):
    """Round-21 review: waitlisting or declining a confirmed artist sent nothing; the signup Live tab said "receiving"
    for an artist on air with no signal; an invited VJ was offered library loops."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set", email="kerri@example.com")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T20:00"), "email_choice": "1", "email": "1"})
    page = s.get(f"/staff?event=2026-12-18&sel={rid}").text
    assert "Waitlist, decline and back to review email a confirmed artist that their slot is released" in page
    r = s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "decline"})
    assert "is emailed that their slot is released" in r.text                  # said on the confirming step
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "decline", "sure": "1"})
    gone, = mails(outbox, "kerri@example.com", "is released")
    assert "won't be part of this show after all" in gone["text"] and "your time (Europe/Berlin)" in gone["text"]
    # Someone never confirmed is not emailed on decline.
    other = verified(TestClient(client.app), outbox, fmt="live_audio_set", email="other@example.com")
    s.post(f"/staff/registrations/{other}", data={"csrf": tok, "action": "decline"})
    assert not mails(outbox, "other@example.com", "is released")
    # The Live tab: on air with no signal is said as such, with the same words and symbols as Show night.
    rid2 = verified(TestClient(client.app), outbox, fmt="live_audio_set", email="aisha@example.com")
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '1 day', ingest_input='live/artist-b' WHERE id=%s RETURNING 1", rid2)
    telemetry(client, {"on_air": {"video": "live/artist-b", "audio": "live/artist-b", "stopped": False}})
    live = s.get(f"/staff?event=2026-12-18&sel={rid2}&tab=live").text
    assert "ON AIR · receiving" not in live
    # An invited VJ is not offered loops for the library.
    rows(pg, "UPDATE event_registration SET visuals='own_vj', vj_name='Lumen', vj_email='vj@example.com', vj_invited_at=now() WHERE id=%s RETURNING 1", rid2)
    url = f"/join/2026-12-18?as=vj&n={rid2}"
    assert "asked for you as their VJ" in TestClient(client.app).get(url).text
    assert 'value="vj_collection"' not in TestClient(client.app).get(url).text and 'value="vj_collection"' in client.get("/join/2026-12-18").text


def test_round_22_review_the_email_end_is_the_given_length_and_slots_belong_to_their_show(lenv):
    """Round-22 review: the confirmation email ended the set at the length asked, not the length given; the test
    deadline read "any time before the show"; a slot days before its show counted as a set done."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_audio_set", email="kerri@example.com")
    rows(pg, "UPDATE event_registration SET requested_minutes = 30 WHERE id = %s RETURNING 1", rid)
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": sd("2026-12-18T20:00"), "minutes": "60",
                                                "email_choice": "1", "email": "1"})
    conf, = mails(outbox, "kerri@example.com", "Confirmed")
    assert "8–9 PM Pacific" in conf["text"], conf["text"]                      # 60 minutes given, not the 30 asked
    assert "run your connection test there by " in conf["text"] and "(two days before the show)" in conf["text"]
    # A slot belongs to its show: seven hours before it (the window opens six hours before) is refused, on any day.
    ev = rows(pg, "SELECT * FROM event")[0]
    early = (ev["starts_at"] - timedelta(hours=7)).astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M")
    early_end = (ev["starts_at"] - timedelta(hours=6, minutes=30)).astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M")
    r = slot(s, str(ev["id"]), "music", early, early_end, "file:warmup")
    assert "A slot belongs to its show" in urllib.parse.unquote_plus(r.headers["location"])


def test_vj_music_monitor_grant_and_mediamtx_check(env):
    """CLUB66-ADD-VJ-AUDIO-2026-V1: only a confirmed live VJ, in their open window, gets a listening grant; MediaMTX asks
    the portal before every publish and read; nothing but WebRTC listening with a valid grant is admitted (VJA-06)."""
    _, outbox, pg = env
    secret = "vjmon-test-publish-secret-01"
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF],
                     secure_cookies=False, signup_limit=(50, 3600), link_token=LINK, engine_host="34.1.2.3",
                     srt_passphrase="passphrase-123", vjmon_url="https://monitor.test", vjmon_secret=secret)
    client = TestClient(app); client.app.state.pg = pg
    vj_signup(client)
    client.get(link(mails(outbox, "lumen@example.com")[0], "verify"))
    rid = str(rows(pg, "SELECT id FROM event_registration WHERE email = 'lumen@example.com'")[0]["id"])
    rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=now() + interval '3 days', ingest_input='live/vj-a' "
             "WHERE id=%s RETURNING 1", rid)
    me = TestClient(app)
    me.post("/login", data={"csrf": csrf(me, "/login"), "email": "lumen@example.com"})
    follow_signin(me, link(mails(outbox, "lumen@example.com", "sign-in link")[-1], "session"))
    room = me.get(f"/me/registrations/{rid}/live")
    assert "Music monitor" in room.text and 'id="vjm-join" disabled' in room.text            # no window open yet
    assert all(t in room.text for t in ("From your VJ software into OBS", "Window Capture", "Syphon Client", "Spout2 Capture"))
    assert "https://monitor.test" in room.headers["content-security-policy"]
    tok = re.search(r'data-csrf="([^"]+)"', room.text).group(1)
    # §06: no right recorded, no music, even inside a window; the page says the producer allows it.
    rows(pg, "UPDATE event_registration SET test_until = now() + interval '30 minutes' WHERE id=%s RETURNING 1", rid)
    assert "Not switched on for you yet" in me.get(f"/me/registrations/{rid}/live").text
    r = me.post(f"/me/registrations/{rid}/live/monitor", data={"csrf": tok})
    assert r.status_code == 403 and "Not switched on for you yet" in r.json()["error"]
    assert me.get(f"/me/registrations/{rid}/live/monitor").json() == {"open": False, "reason": r.json()["error"]}
    # Staff allow it, on the signup's Live tab; who and when are kept.
    s = staff_of(client, outbox)
    staff_page = s.get(f"/staff?event=2026-12-18&sel={rid}").text
    assert "Allow the music monitor" in staff_page and "Not allowed yet" in staff_page
    stok = csrf(s, f"/staff?event=2026-12-18&sel={rid}")
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": stok, "action": "monitor:allow"})
    assert rows(pg, "SELECT monitor_right, monitor_right_by FROM event_registration WHERE id=%s", rid)[0] == {"monitor_right": "allowed", "monitor_right_by": STAFF}
    assert any(a["what"] == "allowed them the music monitor" for a in rows(pg, "SELECT what FROM staff_activity"))
    # Outside a window it stays shut.
    rows(pg, "UPDATE event_registration SET test_until = NULL WHERE id=%s RETURNING 1", rid)
    r = me.post(f"/me/registrations/{rid}/live/monitor", data={"csrf": tok})
    assert r.status_code == 403 and "Not open now" in r.json()["error"]
    # The connection test window opens: a grant, bound to this VJ, until the window closes.
    rows(pg, "UPDATE event_registration SET test_until = now() + interval '30 minutes' WHERE id=%s RETURNING 1", rid)
    assert me.get(f"/me/registrations/{rid}/live/monitor").json()["open"] is True
    assert 'id="vjm-join" disabled' not in me.get(f"/me/registrations/{rid}/live").text
    g = me.post(f"/me/registrations/{rid}/live/monitor", data={"csrf": tok}).json()
    assert g["url"] == f"https://monitor.test/vjmon/live/whep?vj={rid}" and g["token"].startswith(rid + ".")
    auth = lambda **b: client.post("/internal/vjmon/auth", json={"path": "vjmon/live", "query": f"vj={rid}", **b}).status_code
    assert auth(action="read", protocol="webrtc", token=g["token"]) == 200
    assert auth(action="read", protocol="rtsp", token=g["token"]) == 401                     # listening is WebRTC only
    assert auth(action="read", protocol="webrtc", token=g["token"][:-2] + "00") == 401       # tampered
    assert auth(action="read", protocol="webrtc", token="") == 401
    # The session's label must be the grant's own signup, or the engine could not close it on Stop (review, 24 Dec).
    assert auth(action="read", protocol="webrtc", token=g["token"], query="vj=11111111-2222-3333-4444-555555555555") == 401
    assert auth(action="read", protocol="webrtc", token=g["token"], query="") == 401
    assert auth(action="publish", protocol="srt", user="engine", password=secret) == 200
    assert auth(action="publish", protocol="srt", user="engine", password="wrong") == 401
    assert client.post("/internal/vjmon/auth", json={"path": "other", "action": "read", "protocol": "webrtc", "token": g["token"]}).status_code == 401
    # The engine is told who may be listening, to close anyone else's open session; only it may use MediaMTX's API.
    vl = telemetry(client, {"inputs": {}}).json()["vjmon"]
    assert g["url"].endswith("?vj=" + rid) and [x["id"] for x in vl] == [rid]
    assert 0 < vl[0]["until"] - time.time() <= 31 * 60          # the window's end, for the engine's own clock
    # What the engine reports reaches staff: listening now, on the signup and on Show night (VJA-07).
    ev = rows(pg, "SELECT id, starts_at FROM event WHERE slug = '2026-12-18'")[0]
    rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) "
             "VALUES (%s, 'visual', %s, %s + interval '1 hour', 'live/vj-a', %s, 'test') RETURNING id", ev["id"], ev["starts_at"], ev["starts_at"], rid)
    telemetry(client, {"inputs": {}, "vj_monitor": {"running": True, "muted": False, "listening": [rid], "kbps": 128}})
    assert "listening now" in s.get(f"/staff?event=2026-12-18&sel={rid}").text
    assert "music monitor listening" in s.get("/staff/show?event=2026-12-18").text
    # The operator's Stop (§03): the engine is told at once; the grant no longer admits; the page says why.
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": stok, "action": "monitor:stop", "back": "show"})
    assert telemetry(client, {"inputs": {}}).json()["vjmon"] == []
    assert auth(action="read", protocol="webrtc", token=g["token"]) == 401
    assert me.get(f"/me/registrations/{rid}/live/monitor").json() == {"open": False, "reason": "Stopped by the producer."}
    assert "Allow the music monitor" in s.get("/staff/show?event=2026-12-18").text
    s.post(f"/staff/registrations/{rid}/live", data={"csrf": stok, "action": "monitor:allow"})
    assert auth(action="api", user="engine", password=secret) == 200 and auth(action="api", user="engine", password="x") == 401
    assert auth(action="api", user="", password="") == 401
    # Revoked by the record: declined, or the window closed, the same grant no longer admits.
    rows(pg, "UPDATE event_registration SET test_until = now() - interval '1 minute' WHERE id=%s RETURNING 1", rid)
    assert auth(action="read", protocol="webrtc", token=g["token"]) == 401
    assert telemetry(client, {"inputs": {}}).json()["vjmon"] == []          # so the engine closes her open session
    rows(pg, "UPDATE event_registration SET test_until = now() + interval '30 minutes', status = 'declined' WHERE id=%s RETURNING 1", rid)
    assert auth(action="read", protocol="webrtc", token=g["token"]) == 401
    # A musician is not given the monitor (picture contributors only), and a portal without it says so.
    assert any(r_["what"] == "music monitor joined" for r_ in rows(pg, "SELECT what FROM staff_activity"))
    plain = TestClient(create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF], secure_cookies=False))
    assert plain.post("/internal/vjmon/auth", json={"path": "vjmon/live", "action": "publish", "user": "engine", "password": secret}).status_code == 401


def test_mode_c_recorded_collaboration_private_listening_and_made_for(env, tmp_path):
    """CLUB66-ADD-VJ-AUDIO-2026-V1 §04 Mode C, §06, VJA-06: only with the musician's permission, only the approved
    revision that would air, only to the VJ paired with their set, until the show ends, with seeking, logged, never a
    download; the VJ's video names the mix revision and start it was made for, and a new mix asks for a timing check."""
    from club66_sync.storage import LocalStorage
    _, outbox, pg = env
    store = LocalStorage(tmp_path / "store", "https://sync.test")
    app = create_app(pg, Mailer("CLUB66 <sync@club66.tv>", outbox=outbox), "https://sync.test", [STAFF],
                     secure_cookies=False, signup_limit=(50, 3600), link_token=LINK, storage=store)
    client = TestClient(app); client.app.state.pg = pg

    def person(email, name, fmt):
        r = vj_signup(client, email=email, name=name, fmt=fmt) if fmt.startswith("vj_") else signup(client, email=email, name=name, fmt=fmt)
        assert mails(outbox, email), (r.status_code, re.findall(r'<li[^>]*>([^<]{3,120})</li>|class="err"[^>]*>([^<]+)<', r.text)[:6])
        client.get(link(mails(outbox, email)[0], "verify"))
        rid = str(rows(pg, "SELECT id FROM event_registration WHERE email = %s", email)[0]["id"])
        rows(pg, "UPDATE event_registration SET status='confirmed', slot_starts_at=(SELECT starts_at FROM event WHERE slug='2026-12-18') "
                 "WHERE id=%s RETURNING 1", rid)
        me = TestClient(app)
        me.post("/login", data={"csrf": csrf(me, "/login"), "email": email})
        follow_signin(me, link(mails(outbox, email, "sign-in link")[-1], "session"))
        return rid, me
    mid, musician = person("mix@example.com", "Mix Artist", "prerecorded_mix")
    vid, vj = person("lumen@example.com", "Lumen", "vj_recorded")
    oid, other = person("other@example.com", "Other VJ", "vj_recorded")       # a VJ on another slot
    ev = rows(pg, "SELECT id, starts_at FROM event WHERE slug = '2026-12-18'")[0]
    slot = ("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) "
            "VALUES (%s, %s, %s + %s * interval '1 minute', %s + %s * interval '1 minute', %s, %s, 'test') RETURNING id")
    rows(pg, slot, ev["id"], "music", ev["starts_at"], 0, ev["starts_at"], 60, "file:set1", mid)
    rows(pg, slot, ev["id"], "visual", ev["starts_at"], 0, ev["starts_at"], 60, "visual:auto", vid)
    rows(pg, slot, ev["id"], "visual", ev["starts_at"], 120, ev["starts_at"], 180, "visual:auto", oid)
    up = ("INSERT INTO upload (registration_id, kind, version, object_name, filename, content_type, size_bytes, status, technical_status, "
          "rights_status, rights_live, rights_declared_at, completed_at, check_status, check_facts) VALUES "
          "(%s,'recording',%s,%s,%s,%s,%s,'received',%s,%s,true,now(),now(),'ok',%s::jsonb) RETURNING id")
    audio = b"RIFF" + bytes(range(256)) * 400
    store.path("mix/1.wav").parent.mkdir(parents=True, exist_ok=True); store.path("mix/1.wav").write_bytes(audio)
    store.path("mix/2.wav").write_bytes(audio[::-1])
    m1 = str(rows(pg, up, mid, 1, "mix/1.wav", "mix-v1.wav", "audio/wav", len(audio), "approved", "approved", '{"duration_s": 600}')[0]["id"])

    page = lambda c, rid: c.get(f"/me/registrations/{rid}/submit").text
    get = lambda c, rid, uid, **h: c.get(f"/me/registrations/{rid}/reference/{uid}", headers=h)
    # Not shared: the VJ is told, with the alternative; the file is refused.
    assert "hasn't shared their mix" in page(vj, vid) and "Mix Artist" in page(vj, vid)
    assert get(vj, vid, m1).status_code == 403
    # The musician shares it, on their files page; who is paired is named; it's off until then.
    mp = page(musician, mid)
    assert "Share with the VJ on your set" in mp and "Paired with your set: Lumen" in mp and 'name="share" value="on" checked' not in mp
    musician.post(f"/me/registrations/{mid}/reference", data={"csrf": csrf(musician, f"/me/registrations/{mid}/submit"), "share": "on"})
    assert rows(pg, "SELECT reference_ok_at IS NOT NULL AS on FROM event_registration WHERE id=%s", mid)[0]["on"]
    # The paired VJ listens, with seeking; private, not cached, logged once an hour.
    assert f'/me/registrations/{vid}/reference/{m1}' in page(vj, vid) and 'controlslist="nodownload"' in page(vj, vid)
    r = get(vj, vid, m1, range="bytes=4-103")
    assert r.status_code == 206 and r.content == audio[4:104] and r.headers["content-range"] == f"bytes 4-103/{len(audio)}"
    assert r.headers["cache-control"] == "private, no-store" and r.headers["content-disposition"] == "inline"
    full = get(vj, vid, m1)                                   # no Range: the whole file, 200 (RFC 9110; review, 24 Dec)
    assert full.status_code == 200 and full.content == audio and "content-range" not in full.headers
    odd = get(vj, vid, m1, range="bytes=500-100")             # a range it does not understand: ignored, the whole file
    assert odd.status_code == 200 and odd.content == audio
    tail = get(vj, vid, m1, range="bytes=-10")
    assert tail.status_code == 206 and tail.content == audio[-10:]
    assert get(vj, vid, m1, range=f"bytes={len(audio) + 5}-").status_code == 416
    logged = rows(pg, "SELECT what FROM staff_activity WHERE subject = %s AND what LIKE 'listened%%'", f"registration:{vid}")
    assert [l["what"] for l in logged] == ["listened to Mix Artist's mix (revision 1) to prepare"]
    # Nobody else: not the VJ on another slot, not the musician through the VJ's address, not signed out.
    assert get(other, oid, m1).status_code == 403 and get(musician, vid, m1).status_code == 403
    assert TestClient(app).get(f"/me/registrations/{vid}/reference/{m1}").status_code == 403
    # The VJ's video names the revision and start; the lengths are checked (590 s from 0:10 of a 600 s mix: matches).
    rows(pg, up, vid, 1, "vj/1.mp4", "visuals.mp4", "video/mp4", 1000, "pending", "pending", '{"duration_s": 590}')
    vjtok = csrf(vj, f"/me/registrations/{vid}/submit")
    bad = vj.post(f"/me/registrations/{vid}/made-for", data={"csrf": vjtok, "mix": m1, "start": "ten"}, follow_redirects=False)
    assert "minutes:seconds" in urllib.parse.unquote_plus(bad.headers["location"])
    vj.post(f"/me/registrations/{vid}/made-for", data={"csrf": vjtok, "mix": m1, "start": "0:10"})
    vp = page(vj, vid)
    assert "Made for <b>Mix Artist</b>'s mix, revision 1, starting at 0:10" in vp and "Length matches the mix" in vp
    s = staff_of(client, outbox)
    assert "Made for Mix Artist's mix, revision 1, from 0:10 · length matches" in s.get(f"/staff?event=2026-12-18&sel={vid}").text
    assert "Mix shared with the VJ on their set: yes" in s.get(f"/staff?event=2026-12-18&sel={mid}").text
    # A new mix in review: the approved one still plays, and the VJ is told a new one is coming.
    m2 = str(rows(pg, up, mid, 2, "mix/2.wav", "mix-v2.wav", "audio/wav", len(audio), "approved", "pending", '{"duration_s": 605}')[0]["id"])
    assert "a new version is being reviewed" in page(vj, vid) and get(vj, vid, m2).status_code == 403
    # Approved: the new revision replaces it at once; the old one is refused; the video asks for a timing check.
    rows(pg, "UPDATE upload SET rights_status = 'approved' WHERE id = %s RETURNING 1", m2)
    assert get(vj, vid, m1).status_code == 403 and get(vj, vid, m2, range="bytes=0-9").content == audio[::-1][:10]
    vp = page(vj, vid)
    assert "Their mix is now revision 2" in vp and "It fits revision 2: save" in vp
    assert "their mix is now revision 2: timing not checked against it" in s.get(f"/staff?event=2026-12-18&sel={vid}").text
    # The musician withdraws: refused at once.
    musician.post(f"/me/registrations/{mid}/reference", data={"csrf": csrf(musician, f"/me/registrations/{mid}/submit")})
    assert get(vj, vid, m2).status_code == 403 and "hasn't shared their mix" in page(vj, vid)
    # Shared again, but the show is over: refused.
    musician.post(f"/me/registrations/{mid}/reference", data={"csrf": csrf(musician, f"/me/registrations/{mid}/submit"), "share": "on"})
    assert get(vj, vid, m2).status_code == 200
    rows(pg, "UPDATE event SET ends_at = now() - interval '1 minute', starts_at = now() - interval '2 hours' WHERE id = %s RETURNING 1", ev["id"])
    assert get(vj, vid, m2).status_code == 403


def test_programme_shows_what_aired_against_the_plan(lenv, monkeypatch):
    """UX addendum 03, Programming: the timeline says what was seen on air against the plan. A set is on air only while
    the engine carries it and its source is on the bus; its end is the last time it was seen, written once its time is
    over, so the last set of a lane, or one before a gap, no longer reads as running over for good (review, 24 Dec)."""
    import time as _t
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    ev = rows(pg, "SELECT * FROM event WHERE slug='2026-12-18'")[0]
    rows(pg, "DELETE FROM programme_slot WHERE event_id=%s RETURNING 1", ev["id"])
    def ins(title, a, b, a0=None, a1=None, lane="music", src="station:loop"):
        return str(rows(pg,
            "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, updated_by, actual_start, actual_end) VALUES "
            "(%s,%s, now() + %s * interval '1 minute', now() + %s * interval '1 minute', %s, %s, 't', "
            "now() + %s * interval '1 minute', now() + %s * interval '1 minute') RETURNING id", ev["id"], lane, a, b, src, title, a0, a1)[0]["id"])
    ins("Opening", -120, -60, -115, -60)                     # seen 5 min late
    ins("Missed set", -60, -20)                               # never seen
    long_id = ins("Long set", -20, -3, -20, None)             # still on: Extend in Manual ...
    next_id = ins("Next set", -3, 40, src="file:next")        # ... into this one
    old_id = ins(None, -100, -80, -100, None, lane="visual", src="visual:auto")   # open, never seen by this process
    on = lambda bus: {"stopped": False, "audio": bus, "video": "visual:player"}
    held = {"music": {"applied": f"{long_id}:1", "held": "engine in Manual", "current": {"id": next_id}}}
    telemetry(client, {"timeline": held, "on_air": on("station:loop")})
    seen_at = _t.time()
    page = s.get("/staff/programme?event=2026-12-18").text
    assert "started 5 min late" in page and "not seen on air" in page and "running 3 min over" in page
    assert "Music: Long set is running 3 min into Next set" in page and "not on air yet: engine in Manual" in page
    assert page.count(" · ON AIR") == 1 and 'class="act on"' in page
    assert "end not seen" in page and 'class="act unseen"' in page and "Visuals: " not in page   # the old visual slot: no claim
    assert '<span class="axis-tz">Pacific</span>' in page
    # The Director puts the next set on: the long set is closed at its last sighting, not at "now".
    _t.sleep(1.2)
    nxt = {"id": next_id, "source": "file:next", "rev": 1}
    telemetry(client, {"timeline": {"music": {"current": nxt, "applied": f"{next_id}:1", "confirmed": f"{next_id}:1"}},
                       "on_air": on("file:next")})
    got = rows(pg, "SELECT extract(epoch FROM actual_end) AS e FROM programme_slot WHERE id = %s", long_id)[0]["e"]
    assert got is not None and abs(float(got) - seen_at) < 1.0
    assert rows(pg, "SELECT actual_start FROM programme_slot WHERE id = %s", next_id)[0]["actual_start"] is not None
    page = s.get("/staff/programme?event=2026-12-18").text
    assert "Music: Long set ran 3 min into Next set" in page and "ran 3 min over" in page and "not on air yet" not in page
    # A set before a gap: closed when the engine moves on, at its last sighting; nothing said about running over.
    vis = ins("Lumen", -10, 5, -10, None, lane="visual", src="visual:collection:calm")
    telemetry(client, {"timeline": {"visual": {"applied": f"{vis}:1"}}, "on_air": on("x")})
    rows(pg, "UPDATE programme_slot SET ends_at = now() - interval '1 second' WHERE id = %s RETURNING 1", vis)
    # One report without it (a 2 s Safe slate, a Kill and Allow) does not end it: it may still be running over
    # (desktop review, 26 Dec). Gone a while, it is ended at its last sighting; seen again, it is reopened.
    import club66_sync.programme as programme_mod
    monkeypatch.setattr(programme_mod, "END_UNSEEN_S", 0.5)
    telemetry(client, {"timeline": {"visual": {"applied": "gap:none"}}, "on_air": on("x")})     # same bus, but a gap
    assert rows(pg, "SELECT actual_end FROM programme_slot WHERE id = %s", vis)[0]["actual_end"] is None
    page = s.get("/staff/programme?event=2026-12-18").text
    assert page.count("end not seen") >= 2                             # the timeline and the list say it the same way
    _t.sleep(0.6)
    telemetry(client, {"timeline": {"visual": {"applied": "gap:none"}}, "on_air": on("x")})
    gap = rows(pg, "SELECT extract(epoch FROM actual_end - ends_at) AS d FROM programme_slot WHERE id = %s", vis)[0]["d"]
    assert gap is not None and abs(float(gap)) < 2                     # closed, at its last sighting
    page = s.get("/staff/programme?event=2026-12-18").text
    assert "Lumen" in page and "min over" not in page.split("Lumen", 1)[1].split("</a>", 1)[0]
    telemetry(client, {"timeline": {"visual": {"applied": f"{vis}:1"}}, "on_air": on("x")})     # back on air
    assert rows(pg, "SELECT actual_end FROM programme_slot WHERE id = %s", vis)[0]["actual_end"] is None
    assert "· ON AIR" in s.get("/staff/programme?event=2026-12-18").text.split("Lumen", 1)[1].split("</a>", 1)[0]
    # Never seen by this process (it restarted): left open, said as such, not "over", even when the next visual slot
    # starts (it was given the next start as its end).
    assert rows(pg, "SELECT actual_end FROM programme_slot WHERE id = %s", old_id)[0]["actual_end"] is None
    vis2 = ins("Later", 0, 30, lane="visual", src="visual:collection:calm")
    rows(pg, "UPDATE programme_slot SET starts_at = now() - interval '1 second' WHERE id = %s RETURNING 1", vis2)
    cur = {"id": vis2, "source": "visual:collection:calm", "rev": 1}
    telemetry(client, {"timeline": {"visual": {"current": cur, "applied": f"{vis2}:1", "confirmed": f"{vis2}:1"}}, "on_air": on("visual:player")})
    assert rows(pg, "SELECT actual_start FROM programme_slot WHERE id = %s", vis2)[0]["actual_start"] is not None
    assert rows(pg, "SELECT actual_end FROM programme_slot WHERE id = %s", old_id)[0]["actual_end"] is None
    # Without fresh reports from the engine a set whose time has come is not "not on air yet".
    app = client.app
    app.state.live["at"] = 0
    page = s.get("/staff/programme?event=2026-12-18").text
    assert "not on air yet" not in page


def test_lineup_poster_comes_square_and_as_a_story(lenv):
    """Design Direction 07: square and vertical social formats, from the same saved lineup; the post (4:5) unchanged."""
    import io as _io
    from PIL import Image as _Image
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    url = "/staff/events/2026-12-18/poster.jpg"
    sizes = {f: _Image.open(_io.BytesIO(s.get(url + f"?format={f}").content)).size for f in ("post", "square", "story")}
    assert sizes == {"post": (1080, 1350), "square": (1080, 1080), "story": (1080, 1920)}
    assert s.get(url).content == s.get(url + "?format=post").content           # the poster as before
    assert s.get(url + "?format=banner").status_code == 404
    art = s.get("/staff/events/2026-12-18/artwork").text
    for f, name in (("square", "square-1080x1080"), ("story", "story-1080x1920")):
        assert f'poster.jpg?format={f}&amp;v=' in art and f'download="2026-12-18-{name}.jpg"' in art
    assert art.count('class="btn sm ghost" href="/staff/events/2026-12-18/poster.jpg?format=') == 3   # tappable
    assert client.get(url + "?format=story").status_code == 403                 # staff only
    assert "Too many names to fit" not in art


def test_a_lineup_too_long_for_a_poster_never_runs_into_its_footer(lenv):
    """Desktop review, 26 Dec: the size stopped shrinking at 24 px and about 26 names ran into Square's footer, with no
    warning. Now the last names show as "+ N more", every line stays above the footer, and Event Studio says so."""
    from club66_sync.lineup_poster import FORMATS, _layout, fit, tiers_from_text
    tiers = tiers_from_text("\n".join(f"Artist Number {i}" for i in range(60)))
    for f, (_, _, foot_y, top, bottom) in FORMATS.items():
        drawn, t1, cut = fit(tiers, f)
        lines, height = _layout(drawn, t1)
        assert top + height <= bottom < foot_y, f                               # clear of the footer
        assert cut > 0 and drawn[-1][-1] == f"+ {cut} more" and sum(map(len, drawn)) - 1 + cut == 60, f
    assert fit(tiers_from_text("One\nTwo"), "square")[2] == 0                   # a short lineup is untouched
    client, outbox, pg = lenv
    s = staff_of(client, outbox)
    rows(pg, "UPDATE event SET poster_lineup = %s WHERE slug = '2026-12-18' RETURNING 1", "\n".join(f"Artist Number {i}" for i in range(60)))
    art = s.get("/staff/events/2026-12-18/artwork").text
    assert "Too many names to fit: Post leaves out the last" in art and "Square leaves out the last" in art


def test_a_guest_allows_their_picture_to_be_mixed_and_the_engine_is_told(lenv):
    """Smart VJ review PB-3: mixing a live picture in the Visual Booth needs the guest's own, explicit permission to
    combine and change it, not playback rights alone. Off unless given; withdrawn at once; logged; staff see it; the
    engine gets it on the grant. Audio-only sets have no picture and are never asked."""
    client, outbox, pg = lenv
    rid = verified(client, outbox, fmt="live_av_set")
    s = staff_of(client, outbox)
    tok = csrf(s, "/staff")
    slot = (datetime.now(timezone.utc) + timedelta(hours=1)).astimezone(PT_ZONE).strftime("%Y-%m-%dT%H:%M")
    s.post(f"/staff/registrations/{rid}", data={"csrf": tok, "action": "confirm", "slot": slot})
    page = client.get(f"/me/registrations/{rid}/live").text
    assert "Your picture in the mix" in page and "not mixed unless you allow it" in page and 'name="mix" value="on">' in page
    g = telemetry(client, {"inputs": {}}).json()["grants"]["live/artist-a"]
    assert g[0]["mix"] is False                                                 # nothing given: never mixed
    mix = lambda on, who=client: who.post(f"/me/registrations/{rid}/live/mix", follow_redirects=False,
                                          data={"csrf": csrf(client, f"/me/registrations/{rid}/live"), **({"mix": "on"} if on else {})})
    r = mix(True)
    assert r.status_code == 303 and r.headers["location"].endswith("/live?mix_saved=on#mix")
    page = client.get(f"/me/registrations/{rid}/live?mix_saved=on").text
    assert "Saved: CLUB66 may mix your picture." in page and 'name="mix" value="on" checked' in page
    # "During my set" means the set (desktop review, 26 Dec): not the soundcheck hour before it, nor the gap between
    # two slots, but yes while it runs and while it is still seen on air past its planned end.
    grant = lambda body=None: telemetry(client, body or {"inputs": {}}).json()["grants"]["live/artist-a"][0]["mix"]
    assert grant() is False                                                     # allowed, but the set starts in an hour
    rows(pg, "UPDATE event_registration SET slot_starts_at = now() - interval '5 minutes' WHERE id = %s RETURNING 1", rid)
    assert grant() is True                                                      # its confirmed time, no running order yet
    ev = rows(pg, "SELECT event_id FROM event_registration WHERE id = %s", rid)[0]["event_id"]
    slot_at = lambda a, b: rows(pg, "INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, updated_by) VALUES "
                                    "(%s, 'music', now() + %s * interval '1 minute', now() + %s * interval '1 minute', 'live/artist-a', %s, 'test') "
                                    "RETURNING id", ev, a, b, rid)[0]["id"]
    at = lambda sid, a, b: rows(pg, "UPDATE programme_slot SET starts_at = now() + %s * interval '1 minute', ends_at = now() + %s * interval '1 minute', "
                                    "revision = revision + 1 WHERE id = %s RETURNING id, source, revision", a, b, sid)[0]
    first_slot = slot_at(5, 55)
    assert grant() is False                                                     # the running order says it starts in 5 min
    at(first_slot, -5, 55)
    assert grant() is True                                                      # during the set
    at(first_slot, -40, -10)
    second = slot_at(20, 50)
    assert grant() is False                                                     # between two slots
    from club66_sync.programme import on_bus_as
    over = at(first_slot, -40, -2)
    running = {"inputs": {}, "timeline": {"music": {"applied": f"{over['id']}:{over['revision']}"}},
               "on_air": {"stopped": False, "audio": on_bus_as("music", over["source"])}}
    assert grant(running) is True                                               # running over, still seen on air
    assert grant() is False                                                     # past its end and not on air: over
    rows(pg, "DELETE FROM programme_slot WHERE id = %s RETURNING 1", second)
    at(first_slot, -5, 55)
    assert grant() is True
    detail = s.get(f"/staff?sel={rid}").text
    assert "<dt>Mixing</dt><dd>Allowed by the artist, " in detail
    first = rows(pg, "SELECT picture_mix_ok_at FROM event_registration WHERE id=%s", rid)[0]["picture_mix_ok_at"]
    mix(True)                                                                   # saving again keeps the first time
    assert rows(pg, "SELECT picture_mix_ok_at FROM event_registration WHERE id=%s", rid)[0]["picture_mix_ok_at"] == first
    mix(False)                                                                  # withdrawn: the next report says so
    assert telemetry(client, {"inputs": {}}).json()["grants"]["live/artist-a"][0]["mix"] is False
    assert "Not allowed: shown only as they send it" in s.get(f"/staff?sel={rid}").text
    logged = [r_["what"] for r_ in rows(pg, "SELECT what FROM staff_activity WHERE subject = %s ORDER BY at", f"registration:{rid}")]
    assert "let CLUB66 mix their live picture in the Visual Booth" in logged and "stopped CLUB66 mixing their live picture" in logged
    # Another signed-in artist, with a good token of their own, cannot set it (review, 25 Dec: an anonymous client
    # with a bad token proved nothing).
    other = TestClient(client.app)
    other.app.state.pg = pg
    verified(other, outbox, fmt="live_av_set", email="someone@example.com")    # signed in as another artist
    tok = csrf(other, "/me")
    r = other.post(f"/me/registrations/{rid}/live/mix", data={"csrf": tok, "mix": "on"}, follow_redirects=False)
    assert r.headers["location"] == "/login"
    assert rows(pg, "SELECT picture_mix_ok_at FROM event_registration WHERE id=%s", rid)[0]["picture_mix_ok_at"] is None
    # Given, then the set becomes audio-only: the grant says no at once, and the permission is gone for good (a
    # database rule on every update), so it never comes back when the format does.
    mix(True)
    assert telemetry(client, {"inputs": {}}).json()["grants"]["live/artist-a"][0]["mix"] is True
    rows(pg, "UPDATE event_registration SET format = 'live_audio_set' WHERE id = %s RETURNING 1", rid)
    assert telemetry(client, {"inputs": {}}).json()["grants"]["live/artist-a"][0]["mix"] is False
    assert "Your picture in the mix" not in client.get(f"/me/registrations/{rid}/live").text
    rows(pg, "UPDATE event_registration SET format = 'live_av_set' WHERE id = %s RETURNING 1", rid)
    assert rows(pg, "SELECT picture_mix_ok_at FROM event_registration WHERE id=%s", rid)[0]["picture_mix_ok_at"] is None
    mix(True)                                                                   # and a withdrawn signup loses it too
    rows(pg, "UPDATE event_registration SET status = 'withdrawn' WHERE id = %s RETURNING 1", rid)
    assert rows(pg, "SELECT picture_mix_ok_at FROM event_registration WHERE id=%s", rid)[0]["picture_mix_ok_at"] is None
    # So does a booking released to review or waitlisted (desktop review, 26 Dec): confirmed again later, for another
    # time, the guest is asked again.
    for st in ("registered", "waitlist"):
        rows(pg, "UPDATE event_registration SET status = 'confirmed' WHERE id = %s RETURNING 1", rid)
        mix(True)
        assert rows(pg, "SELECT picture_mix_ok_at FROM event_registration WHERE id=%s", rid)[0]["picture_mix_ok_at"] is not None
        rows(pg, "UPDATE event_registration SET status = %s WHERE id = %s RETURNING 1", st, rid)
        assert rows(pg, "SELECT picture_mix_ok_at FROM event_registration WHERE id=%s", rid)[0]["picture_mix_ok_at"] is None, st
