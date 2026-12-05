"""CLUB66 Artist Sync: event signup, verified passwordless accounts and staff review.

Rules from CLUB66-SPEC-SYNC-2026-V1 §03 that this enforces:
- Registration is not booking: a signup is only "registered" after its email is verified,
  and only staff can confirm a slot. Nothing here issues ingest credentials.
- One registration per person per event (case-insensitive email); resubmitting updates it.
- An unverified visitor cannot change a verified registration: they are sent a sign-in link.
- Links expire and are single-use; only their hashes are stored. Signups are rate-limited.
- No artist can see another artist's data; staff access is limited to an allowlist.
- Every email has a dedupe key, so retries never send the same message twice.
"""

from __future__ import annotations

import collections
import csv
import hashlib
import io
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones

import psycopg
from psycopg.types.json import Jsonb
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape
from psycopg.rows import dict_row

from .mail import Mailer, message

PT = ZoneInfo("America/Los_Angeles")
# Contribution types (brief 02A). Artists choose what they'll contribute, never a platform:
# CLUB66 decides distribution from the rights matrix. Labels are artist-facing.
FORMATS = {
    "live_av_set": "Live DJ set, on camera",
    "live_audio_set": "Live DJ set, audio only (we add the visuals)",
    "prerecorded_mix": "Prerecorded mix (WAV or MP3)",
    "original_productions": "Original productions (your own music)",
    "cleared_av_performance": "Recorded audiovisual performance you're cleared to share",
}
RECORDED = {"prerecorded_mix", "original_productions", "cleared_av_performance"}   # delivered as files
# Visual preference and VJ nomination (Visual Programming addendum 04, 06). A nomination grants nothing.
VISUALS = {
    "club66": "CLUB66 takes care of the visuals",
    "own_visuals": "I'll send my own visuals",
    "own_vj": "I'm bringing a VJ",
}
MAX_GENRES = 8


def csv_cell(v):
    """Neutralise spreadsheet formulas in artist-supplied text (CSV injection)."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def parse_genres(raw: str) -> list[str]:
    """Free-form genre/style tags in the artist's own words: split on commas, trimmed, deduplicated."""
    seen, out = set(), []
    for t in raw.split(","):
        t = " ".join(t.split())
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out
DURATIONS = [30, 45, 60, 90, 120]
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
TOKEN_TTL = {"verify": timedelta(hours=48), "artist_login": timedelta(minutes=30), "staff_login": timedelta(minutes=15)}
SESSION_TTL = {"artist": timedelta(days=30), "staff": timedelta(hours=12)}
TEMPLATES = Path(__file__).resolve().parent / "templates"


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


class RateLimiter:
    """Sliding-window limits kept in memory (one process serves the portal)."""

    def __init__(self):
        self._hits: dict[str, collections.deque] = collections.defaultdict(collections.deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_s: float) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True


def fmt_pt(dt: datetime | None) -> str:
    if dt is None:
        return ""
    d = dt.astimezone(PT)
    return d.strftime("%A %-d %B %Y, %-I:%M %p ") + ("PST" if d.dst() == timedelta(0) else "PDT")


def fmt_day_pt(dt: datetime) -> str:
    return dt.astimezone(PT).strftime("%A %-d %B")


def create_app(dsn: str, mailer: Mailer, base_url: str, staff_emails: list[str],
               secure_cookies: bool = True, signup_limit: tuple[int, int] = (8, 3600)) -> FastAPI:
    app = FastAPI(title="CLUB66 Artist Sync", docs_url=None, redoc_url=None, openapi_url=None)
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))
    env.filters["pt"] = fmt_pt
    env.filters["day_pt"] = fmt_day_pt
    env.filters["pt_input"] = lambda d: d.astimezone(PT).strftime("%Y-%m-%dT%H:%M") if d else ""
    env.filters["iso"] = lambda d: d.astimezone(timezone.utc).isoformat() if d else ""
    env.globals.update(visuals=VISUALS, recorded=RECORDED, max_genres=MAX_GENRES)
    limiter = RateLimiter()
    staff = {e.strip().lower() for e in staff_emails if e.strip()}
    base_url = base_url.rstrip("/")

    def db():
        return psycopg.connect(dsn, row_factory=dict_row, autocommit=True)

    # ------------------------------------------------------------------ rendering + CSRF
    def render(request: Request, name: str, status: int = 200, **ctx) -> HTMLResponse:
        csrf = request.cookies.get("c66_csrf") or secrets.token_urlsafe(24)
        html = env.get_template(name).render(csrf=csrf, viewer=_viewer(request), **ctx)
        resp = HTMLResponse(html, status_code=status)
        resp.set_cookie("c66_csrf", csrf, httponly=True, samesite="lax", secure=secure_cookies, max_age=86400)
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                   "script-src 'self' 'unsafe-inline'; img-src 'self' data:; form-action 'self'")
        return resp

    def csrf_ok(request: Request, token: str) -> bool:
        c = request.cookies.get("c66_csrf")
        return bool(c) and secrets.compare_digest(c, token or "")

    def client_ip(request: Request) -> str:
        # Behind Caddy on the same host: trust its X-Forwarded-For only from loopback.
        if request.client and request.client.host in ("127.0.0.1", "::1"):
            fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            if fwd:
                return fwd
        return request.client.host if request.client else "unknown"

    # ------------------------------------------------------------------ sessions + tokens
    def _viewer(request: Request) -> dict | None:
        tok = request.cookies.get("c66_s")
        if not tok:
            return None
        with db() as c:
            row = c.execute("SELECT kind, email FROM web_session WHERE token_hash = %s AND expires_at > now()",
                            (_hash(tok),)).fetchone()
        return row

    def new_token(c, purpose: str, email: str, registration_id=None) -> str:
        tok = secrets.token_urlsafe(32)
        c.execute("INSERT INTO email_token (token_hash, purpose, email, registration_id, expires_at) "
                  "VALUES (%s, %s, %s, %s, now() + %s)", (_hash(tok), purpose, email, registration_id, TOKEN_TTL[purpose]))
        return tok

    def use_token(c, tok: str, purpose: str) -> dict | None:
        """Single use: the token is marked used in the same statement that reads it."""
        return c.execute("UPDATE email_token SET used_at = now() WHERE token_hash = %s AND purpose = %s "
                         "AND used_at IS NULL AND expires_at > now() RETURNING email, registration_id",
                         (_hash(tok), purpose)).fetchone()

    def start_session(resp: Response, c, kind: str, email: str):
        tok = secrets.token_urlsafe(32)
        c.execute("INSERT INTO web_session (token_hash, kind, email, expires_at) VALUES (%s, %s, %s, now() + %s)",
                  (_hash(tok), kind, email, SESSION_TTL[kind]))
        resp.set_cookie("c66_s", tok, httponly=True, samesite="lax", secure=secure_cookies,
                        max_age=int(SESSION_TTL[kind].total_seconds()))

    # ------------------------------------------------------------------ notifications
    def notify(c, key: str, kind: str, to: str, subject: str, title: str, paras: list[str],
               button: tuple[str, str] | None = None, registration_id=None) -> bool:
        """Send at most once per dedupe key; a failed send may be retried, a sent one never repeats."""
        row = c.execute(
            "INSERT INTO notification (dedupe_key, kind, to_email, registration_id, status) "
            "VALUES (%s, %s, %s, %s, 'skipped') "
            "ON CONFLICT (dedupe_key) DO UPDATE SET attempts = notification.attempts + 1, updated_at = now() "
            "WHERE notification.status = 'failed' RETURNING id", (key, kind, to, registration_id)).fetchone()
        if row is None:
            return False                                   # already sent: never twice
        text, html_body = message(title, paras, button)
        try:
            pid = mailer.send(to, subject, text, html_body)
            c.execute("UPDATE notification SET status = 'sent', provider_id = %s, error = NULL, updated_at = now() "
                      "WHERE id = %s", (pid, row["id"]))
            return True
        except Exception as e:  # recorded, shown to staff, retryable
            c.execute("UPDATE notification SET status = 'failed', error = %s, updated_at = now() WHERE id = %s",
                      (str(e)[:500], row["id"]))
            return False

    def event_by_slug(c, slug: str):
        return c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()

    def open_for_signup(ev) -> bool:
        return ev["registration_open"] and datetime.now(timezone.utc) <= ev["reply_by"]

    # ------------------------------------------------------------------ public pages
    @app.get("/logo.png")
    def logo():
        return Response((Path(__file__).resolve().parent / "static" / "logo.png").read_bytes(), media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/healthz", response_class=PlainTextResponse)
    def healthz():
        with db() as c:
            c.execute("SELECT 1")
        return "ok"

    @app.get("/")
    def home(request: Request):
        with db() as c:
            ev = c.execute("SELECT * FROM event WHERE registration_open AND reply_by > now() "
                           "ORDER BY starts_at LIMIT 1").fetchone()
        if ev:
            return RedirectResponse(f"/join/{ev['slug']}", status_code=303)
        return render(request, "message.html", title="CLUB66", lines=["No transmission is open for signup right now."])

    @app.get("/join/{slug}")
    def join_form(request: Request, slug: str):
        with db() as c:
            ev = event_by_slug(c, slug)
            if not ev:
                return render(request, "message.html", 404, title="Not found", lines=["This signup link is not valid."])
            prefill = None
            v = _viewer(request)
            if v and v["kind"] == "artist":
                prefill = c.execute("SELECT * FROM event_registration WHERE event_id = %s AND lower(email) = lower(%s)",
                                    (ev["id"], v["email"])).fetchone()
        return render(request, "join.html", ev=ev, formats=FORMATS, durations=DURATIONS, open=open_for_signup(ev),
                      prefill=prefill, errors={}, form={})

    @app.post("/join/{slug}")
    def join_submit(request: Request, slug: str, csrf: str = Form(""), stage_name: str = Form(""),
                    email: str = Form(""), city: str = Form(""), tz: str = Form(""), social_link: str = Form(""),
                    format: str = Form(""), requested_minutes: str = Form("60"), availability: str = Form(""),
                    notes: str = Form(""), website: str = Form(""), genres: str = Form(""),
                    visuals: str = Form("club66"), vj_name: str = Form(""), vj_email: str = Form("")):
        if not csrf_ok(request, csrf):
            return render(request, "message.html", 400, title="Please try again",
                          lines=["Your session expired before the form was sent. Reload the page and submit again."])
        form = dict(stage_name=stage_name.strip(), email=email.strip(), city=city.strip(), tz=tz.strip(),
                    social_link=social_link.strip(), format=format, requested_minutes=requested_minutes,
                    availability=availability.strip(), notes=notes.strip(), genres=genres.strip(),
                    visuals=visuals, vj_name=vj_name.strip(), vj_email=vj_email.strip())
        with db() as c:
            ev = event_by_slug(c, slug)
            if not ev:
                return render(request, "message.html", 404, title="Not found", lines=["This signup link is not valid."])
            if not open_for_signup(ev):
                return render(request, "join.html", ev=ev, formats=FORMATS, durations=DURATIONS, open=False,
                              prefill=None, errors={}, form=form)
            if website:                       # honeypot field, hidden from people
                return render(request, "check_email.html", ev=ev, email=form["email"])
            errors = {}
            if not 1 <= len(form["stage_name"]) <= 80:
                errors["stage_name"] = "Enter the name you want on screen (up to 80 characters)."
            if not EMAIL_RE.match(form["email"]) or len(form["email"]) > 254:
                errors["email"] = "Enter a valid email address."
            if len(form["city"]) > 80:
                errors["city"] = "Keep this under 80 characters."
            if form["social_link"] and (not re.match(r"^https?://", form["social_link"]) or len(form["social_link"]) > 200):
                errors["social_link"] = "Use a full link starting with https://"
            if form["format"] not in FORMATS:
                errors["format"] = "Choose what you'll contribute."
            tags = parse_genres(form["genres"])
            if len(tags) > MAX_GENRES or any(len(t) > 40 for t in tags):
                errors["genres"] = f"Up to {MAX_GENRES} short tags, separated by commas."
            if form["visuals"] not in VISUALS:
                errors["visuals"] = "Choose how you'd like the visuals handled."
            if form["visuals"] == "own_vj":
                if len(form["vj_name"]) > 80:
                    errors["vj_name"] = "Keep this under 80 characters."
                if form["vj_email"] and (not EMAIL_RE.match(form["vj_email"]) or len(form["vj_email"]) > 254):
                    errors["vj_email"] = "Enter a valid email address for your VJ, or leave it blank."
                if form["vj_email"] and form["vj_email"].lower() == form["email"].lower():
                    errors["vj_email"] = "Your VJ needs their own email address."
            else:
                form["vj_name"] = form["vj_email"] = ""
            try:
                minutes = int(form["requested_minutes"])
                assert minutes in DURATIONS
            except (ValueError, AssertionError):
                errors["requested_minutes"] = "Choose a set length."
                minutes = ev["default_set_minutes"]
            if len(form["availability"]) > 300 or len(form["notes"]) > 1000:
                errors["notes"] = "That's longer than we can take here; keep it brief."
            tzname = form["tz"] if form["tz"] in available_timezones() else None
            if errors:
                return render(request, "join.html", 422, ev=ev, formats=FORMATS, durations=DURATIONS, open=True,
                              prefill=None, errors=errors, form=form)
            ip = client_ip(request)
            if not (limiter.allow(f"ip:{ip}", *signup_limit) and limiter.allow(f"email:{form['email'].lower()}", 3, 600)):
                return render(request, "message.html", 429, title="Slow down",
                              lines=["Too many signups from here in a short time. Wait a few minutes and try again."])

            v = _viewer(request)
            signed_in_as_them = bool(v and v["kind"] == "artist" and v["email"].lower() == form["email"].lower())
            existing = c.execute("SELECT * FROM event_registration WHERE event_id = %s AND lower(email) = lower(%s)",
                                 (ev["id"], form["email"])).fetchone()
            fields = (form["stage_name"], form["city"] or None, tzname, form["social_link"] or None, form["format"],
                      minutes, form["availability"] or None, form["notes"] or None, tags, form["visuals"],
                      form["vj_name"] or None, form["vj_email"] or None)

            if existing and existing["status"] != "pending_verification" and not signed_in_as_them:
                # Someone typed a verified artist's email: change nothing, send that artist a sign-in link.
                tok = new_token(c, "artist_login", existing["email"])
                notify(c, f"login:{tok[:16]}", "artist_login", existing["email"], "Your CLUB66 sign-in link",
                       "You're already registered",
                       [f"Someone (probably you) submitted the {ev['title']} signup again with this email.",
                        "To change your details, sign in with this link. It works once, for 30 minutes."],
                       ("Sign in", f"{base_url}/session/{tok}"), existing["id"])
                return render(request, "check_email.html", ev=ev, email=form["email"], already=True)

            if existing:
                c.execute("UPDATE event_registration SET stage_name=%s, city=%s, timezone=%s, social_link=%s, format=%s, "
                          "requested_minutes=%s, availability=%s, notes=%s, genres=%s, visuals=%s, vj_name=%s, vj_email=%s, "
                          "updated_at=now(), "
                          "status = CASE WHEN status IN ('withdrawn','declined') THEN 'registered' ELSE status END "
                          "WHERE id=%s", (*fields, existing["id"]))
                reg_id = existing["id"]
                if signed_in_as_them:
                    for s in sorted(staff):   # at most one notice per artist per 5 minutes of edits
                        notify(c, f"staff-updated:{reg_id}:{s}:{int(time.time() // 300)}", "staff_updated", s,
                               f"Updated: {form['stage_name']}", "Registration updated",
                               [f"{form['stage_name']} changed their {ev['title']} details."],
                               ("Open staff view", f"{base_url}/staff"), reg_id)
                    return RedirectResponse("/me?updated=1", status_code=303)
            else:
                reg_id = c.execute(
                    "INSERT INTO event_registration (event_id, email, stage_name, city, timezone, social_link, format, "
                    "requested_minutes, availability, notes, genres, visuals, vj_name, vj_email) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    (ev["id"], form["email"], *fields)).fetchone()["id"]

            if signed_in_as_them:
                c.execute("UPDATE event_registration SET status='registered', verified_at=coalesce(verified_at, now()) "
                          "WHERE id=%s AND status='pending_verification'", (reg_id,))
                return RedirectResponse("/me?updated=1", status_code=303)
            tok = new_token(c, "verify", form["email"], reg_id)
            notify(c, f"verify:{reg_id}:{tok[:16]}", "verify", form["email"], f"Confirm your {ev['title']} signup",
                   "Confirm your email",
                   [f"Thanks for signing up for {ev['title']}, {fmt_pt(ev['starts_at'])}.",
                    "Confirm this is your email to complete your signup. The link works once and expires in 48 hours.",
                    "Signing up is not a booking yet: we'll confirm your slot by email."],
                   ("Confirm my email", f"{base_url}/verify/{tok}"), reg_id)
        return render(request, "check_email.html", ev=ev, email=form["email"])

    @app.get("/verify/{tok}")
    def verify(request: Request, tok: str):
        with db() as c:
            t = use_token(c, tok, "verify")
            if not t:
                return render(request, "message.html", 400, title="Link expired",
                              lines=["This confirmation link has already been used or has expired.",
                                     "Submit the signup form again to get a new one."])
            reg = c.execute("SELECT r.*, e.title, e.starts_at, e.slug FROM event_registration r JOIN event e ON e.id = r.event_id "
                            "WHERE r.id = %s", (t["registration_id"],)).fetchone()
            artist = c.execute("SELECT id FROM artist WHERE lower(email) = lower(%s)", (reg["email"],)).fetchone()
            if artist is None:
                links = {"social": reg["social_link"]} if reg["social_link"] else {}
                artist = c.execute("INSERT INTO artist (display_name, email, location, timezone, links, stage) "
                                   "VALUES (%s, %s, %s, %s, %s, 'interested') RETURNING id",
                                   (reg["stage_name"], reg["email"], reg["city"], reg["timezone"],
                                    Jsonb(links))).fetchone()
            c.execute("UPDATE event_registration SET artist_id = %s, verified_at = coalesce(verified_at, now()), "
                      "status = CASE WHEN status = 'pending_verification' THEN 'registered' ELSE status END, updated_at = now() "
                      "WHERE id = %s", (artist["id"], reg["id"]))
            notify(c, f"receipt:{reg['id']}", "receipt", reg["email"], f"You're signed up for {reg['title']}",
                   f"You're signed up for {reg['title']}",
                   [f"{reg['title']}: {fmt_pt(reg['starts_at'])}.",
                    f"We have you down as {reg['stage_name']}, {FORMATS[reg['format']].lower()}, about {reg['requested_minutes']} minutes.",
                    "This is not a booking yet. We'll email you when your slot is confirmed, with the time and what to prepare.",
                    "You can change your details or withdraw at any time from your page."],
                   ("Your CLUB66 page", f"{base_url}/login"), reg["id"])
            for s in sorted(staff):
                notify(c, f"staff-new:{reg['id']}:{s}", "staff_new", s, f"New signup: {reg['stage_name']}",
                       f"New signup for {reg['title']}",
                       [f"{reg['stage_name']} ({reg['email']}), {reg['city'] or 'city not given'}.",
                        f"{FORMATS[reg['format']]}, {reg['requested_minutes']} minutes.",
                        f"Visuals: {VISUALS[reg['visuals']]}"
                        + (f" ({reg['vj_name'] or 'name not given'}{', ' + reg['vj_email'] if reg['vj_email'] else ''};"
                           " nomination only, not approved)" if reg['visuals'] == 'own_vj' else "") + ".",
                        f"Availability: {reg['availability'] or 'not given'}."],
                       ("Review signups", f"{base_url}/staff"), reg["id"])
            resp = render(request, "verified.html", reg=reg, formats=FORMATS)
            start_session(resp, c, "artist", reg["email"])
        return resp

    # ------------------------------------------------------------------ artist sign-in and page
    @app.get("/login")
    def login_form(request: Request, staff_login: bool = False):
        return render(request, "login.html", staff_login=staff_login)

    @app.post("/login")
    def login_send(request: Request, csrf: str = Form(""), email: str = Form(""), staff_login: str = Form("")):
        if not csrf_ok(request, csrf):
            return render(request, "message.html", 400, title="Please try again", lines=["Reload the page and try again."])
        email = email.strip()
        is_staff = staff_login == "1"
        if EMAIL_RE.match(email) and limiter.allow(f"login:{email.lower()}", 3, 900) \
                and limiter.allow(f"loginip:{client_ip(request)}", 10, 900):
            with db() as c:
                if is_staff and email.lower() in staff:
                    tok = new_token(c, "staff_login", email)
                    notify(c, f"staff-login:{tok[:16]}", "staff_login", email, "CLUB66 staff sign-in", "Staff sign-in",
                           ["Use this link to open the CLUB66 signup review. It works once, for 15 minutes."],
                           ("Open staff view", f"{base_url}/session/{tok}?staff=1"))
                elif not is_staff and c.execute("SELECT 1 FROM artist WHERE lower(email) = lower(%s)", (email,)).fetchone():
                    tok = new_token(c, "artist_login", email)
                    notify(c, f"login:{tok[:16]}", "artist_login", email, "Your CLUB66 sign-in link", "Sign in to CLUB66",
                           ["Use this link to see and change your CLUB66 signups. It works once, for 30 minutes."],
                           ("Sign in", f"{base_url}/session/{tok}"))
        # Same answer whether or not the address is known, so this page reveals nothing.
        return render(request, "message.html", title="Check your email",
                      lines=[f"If {email} has a CLUB66 account, a sign-in link is on its way.",
                             "It can take a minute. Check your spam folder too."])

    @app.get("/session/{tok}")
    def session(request: Request, tok: str, staff: int = 0):
        purpose = "staff_login" if staff else "artist_login"
        with db() as c:
            t = use_token(c, tok, purpose)
            if not t:
                return render(request, "message.html", 400, title="Link expired",
                              lines=["This sign-in link has already been used or has expired.", "Request a new one."])
            resp = RedirectResponse("/staff" if staff else "/me", status_code=303)
            start_session(resp, c, "staff" if staff else "artist", t["email"])
        return resp

    @app.post("/logout")
    def logout(request: Request, csrf: str = Form("")):
        tok = request.cookies.get("c66_s")
        if tok and csrf_ok(request, csrf):
            with db() as c:
                c.execute("DELETE FROM web_session WHERE token_hash = %s", (_hash(tok),))
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie("c66_s")
        return resp

    @app.get("/me")
    def me(request: Request, updated: int = 0):
        v = _viewer(request)
        if not v or v["kind"] != "artist":
            return RedirectResponse("/login", status_code=303)
        with db() as c:
            regs = c.execute("SELECT r.*, e.title, e.slug, e.starts_at, e.recordings_due FROM event_registration r "
                             "JOIN event e ON e.id = r.event_id WHERE lower(r.email) = lower(%s) ORDER BY e.starts_at",
                             (v["email"],)).fetchall()
        return render(request, "me.html", regs=regs, formats=FORMATS, updated=updated, email=v["email"])

    @app.post("/me/registrations/{rid}/withdraw")
    def withdraw(request: Request, rid: str, csrf: str = Form("")):
        v = _viewer(request)
        if not v or v["kind"] != "artist" or not csrf_ok(request, csrf):
            return RedirectResponse("/login", status_code=303)
        with db() as c:
            # The email match is the access check: an artist can only touch their own registration.
            reg = c.execute("UPDATE event_registration SET status = 'withdrawn', updated_at = now() WHERE id = %s "
                            "AND lower(email) = lower(%s) AND status <> 'withdrawn' RETURNING id, stage_name",
                            (rid, v["email"])).fetchone()
            if reg:
                for s in sorted(staff):
                    notify(c, f"staff-withdrawn:{rid}:{s}", "staff_withdrawn", s, f"Withdrawn: {reg['stage_name']}",
                           "Artist withdrew", [f"{reg['stage_name']} withdrew their signup."],
                           ("Open staff view", f"{base_url}/staff"), rid)
        return RedirectResponse("/me", status_code=303)

    # ------------------------------------------------------------------ staff
    def staff_viewer(request: Request):
        v = _viewer(request)
        return v if v and v["kind"] == "staff" and v["email"].lower() in staff else None

    @app.get("/staff")
    def staff_home(request: Request, event: str | None = None):
        if not staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with db() as c:
            evs = c.execute("SELECT * FROM event ORDER BY starts_at DESC").fetchall()
            ev = next((e for e in evs if e["slug"] == event), evs[0] if evs else None)
            regs = c.execute(
                "SELECT r.*, (SELECT string_agg(n.kind || ':' || n.status, ' ') FROM notification n "
                "WHERE n.registration_id = r.id AND n.status = 'failed') AS failed_mail "
                "FROM event_registration r WHERE r.event_id = %s ORDER BY "
                "array_position(ARRAY['confirmed','registered','waitlist','pending_verification','declined','withdrawn']::registration_status[], r.status), "
                "r.slot_starts_at NULLS LAST, r.created_at", (ev["id"],)).fetchall() if ev else []
            counts = collections.Counter(r["status"] for r in regs)
        return render(request, "staff.html", ev=ev, evs=evs, regs=regs, formats=FORMATS, counts=counts)

    @app.post("/staff/registrations/{rid}")
    def staff_action(request: Request, rid: str, csrf: str = Form(""), action: str = Form(""),
                     slot: str = Form(""), staff_note: str = Form("")):
        sv = staff_viewer(request)
        if not sv or not csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with db() as c:
            reg = c.execute("SELECT r.*, e.title, e.slug, e.starts_at, e.recordings_due FROM event_registration r "
                            "JOIN event e ON e.id = r.event_id WHERE r.id = %s", (rid,)).fetchone()
            if not reg or reg["status"] == "pending_verification":
                return RedirectResponse("/staff", status_code=303)       # unverified signups cannot be booked
            note = staff_note.strip()[:500] or None
            if action == "confirm":
                try:
                    slot_at = datetime.fromisoformat(slot).replace(tzinfo=PT)   # staff enter Pacific time
                except ValueError:
                    return RedirectResponse(f"/staff?event={reg['slug']}&error=slot", status_code=303)
                c.execute("UPDATE event_registration SET status='confirmed', slot_starts_at=%s, staff_note=%s, updated_at=now() "
                          "WHERE id=%s", (slot_at, note, rid))
                c.execute("UPDATE artist SET stage = 'confirmed' WHERE id = %s AND stage IN ('discovered','contacted','interested')",
                          (reg["artist_id"],))
                prep = ("Send your recording by " + fmt_day_pt(reg["recordings_due"]) + " (end of day Pacific)."
                        if reg["format"] in RECORDED and reg["recordings_due"] else
                        "We'll send streaming settings and book a short connection test with you.")
                notify(c, f"confirmed:{rid}:{slot_at.isoformat()}", "confirmed", reg["email"],
                       f"Confirmed: {reg['title']}, {fmt_pt(slot_at)}", "You're confirmed",
                       [f"{reg['stage_name']}, you're confirmed for {reg['title']}.",
                        f"Your set starts {fmt_pt(slot_at)}. Your page shows it in your own time zone.", prep],
                       ("Your CLUB66 page", f"{base_url}/login"), rid)
            elif action in ("waitlist", "decline", "registered"):
                status = {"waitlist": "waitlist", "decline": "declined", "registered": "registered"}[action]
                c.execute("UPDATE event_registration SET status=%s, slot_starts_at = CASE WHEN %s = 'registered' "
                          "THEN NULL ELSE slot_starts_at END, staff_note=%s, updated_at=now() WHERE id=%s",
                          (status, status, note, rid))
        return RedirectResponse(f"/staff?event={reg['slug']}", status_code=303)

    @app.get("/staff/export.csv")
    def staff_export(request: Request, event: str):
        if not staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with db() as c:
            rows = c.execute("SELECT r.stage_name, r.email, r.city, r.timezone, r.social_link, r.format, r.requested_minutes, "
                             "r.genres, r.visuals, r.vj_name, r.vj_email, "
                             "r.availability, r.notes, r.status, r.slot_starts_at, r.created_at, r.verified_at "
                             "FROM event_registration r JOIN event e ON e.id = r.event_id WHERE e.slug = %s "
                             "ORDER BY r.created_at", (event,)).fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["stage_name", "email", "city", "timezone", "social_link", "contribution", "requested_minutes",
                    "genres", "visuals", "nominated_vj", "nominated_vj_email",
                    "availability", "notes", "status", "slot_pacific", "signed_up_utc", "verified_utc"])
        for r in rows:
            w.writerow([csv_cell(v) for v in (
                r["stage_name"], r["email"], r["city"], r["timezone"], r["social_link"], r["format"],
                r["requested_minutes"], ", ".join(r["genres"]), r["visuals"], r["vj_name"], r["vj_email"],
                r["availability"], r["notes"], r["status"], fmt_pt(r["slot_starts_at"]),
                r["created_at"].isoformat(), r["verified_at"].isoformat() if r["verified_at"] else "")])
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="club66-signups-{event}.csv"'})

    return app


def app_from_env() -> FastAPI:
    from .mail import from_env
    return create_app(
        dsn=os.environ["SYNC_DATABASE_URL"],
        mailer=from_env(),
        base_url=os.environ.get("SYNC_BASE_URL", "https://sync.club66.tv"),
        staff_emails=os.environ.get("SYNC_STAFF_EMAILS", "").split(","),
        secure_cookies=os.environ.get("SYNC_INSECURE_COOKIES") != "1",
    )
