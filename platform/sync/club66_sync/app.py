"""CLUB66 Artist Sync: event signup, verified passwordless accounts and staff review.

Rules from CLUB66-SPEC-SYNC-2026-V1 §03 that this enforces:
- Public registration requires verified email; an explicitly staff-coordinated entry
  can enter staff review without an account or email verification. Only staff can confirm
  a slot. Staff coordination is not artist identity or rights verification.
- One registration per person per event (case-insensitive email); resubmitting updates it.
- An unverified visitor cannot change a verified registration: they are sent a sign-in link.
- Links expire and are single-use; only their hashes are stored. Signups are rate-limited.
- No artist can see another artist's data; staff access is limited to an allowlist.
- Every email has a dedupe key, so retries never send the same message twice.
- Submissions (brief 05): files go from the artist's browser straight to private storage in
  resumable chunks; the portal checks what arrived (size, checksum). Content types come from
  the extension, object names never contain the artist's filename, and an artist can only
  upload to their own registration. Every recording carries the artist's rights declaration;
  technical and rights approval by staff are separate.
"""

from __future__ import annotations

import collections
import csv
import hashlib
import io
import logging
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones
from urllib.parse import urlencode

import psycopg
from psycopg.types.json import Jsonb
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape
from psycopg.rows import dict_row

from .mail import Mailer, message
from .storage import CHUNK, StorageError

PT = ZoneInfo("America/Los_Angeles")
# Contribution types (brief 02A). Artists choose what they'll contribute, never a platform:
# CLUB66 decides distribution from the rights matrix. Labels are artist-facing.
FORMATS = {
    "live_av_set": "Live DJ set, on camera",
    "live_audio_set": "Live DJ set, audio only (we add the visuals)",
    "prerecorded_mix": "Prerecorded mix (audio file)",
    "original_productions": "Original productions (your own music)",
    "cleared_av_performance": "Recorded audiovisual performance you're cleared to share",
    # Guest VJs (Visual Programming addendum 06): picture only, never sound.
    "vj_live": "Live VJ feed (picture only; we carry the music)",
    "vj_recorded": "Recorded visual performance (video file, no sound needed)",
    "vj_collection": "Visual loops for the CLUB66 library",
}
VJ_FORMATS = {"vj_live", "vj_recorded", "vj_collection"}
MUSIC_FORMATS = set(FORMATS) - VJ_FORMATS
RECORDED = {"prerecorded_mix", "original_productions", "cleared_av_performance", "vj_recorded", "vj_collection"}   # delivered as files
# Visual preference and VJ nomination (Visual Programming addendum 04, 06). A nomination grants nothing.
VISUALS = {
    "club66": "CLUB66 takes care of the visuals",
    "own_visuals": "I'll send my own visuals",
    "own_vj": "I'm bringing a VJ",
}
MAX_GENRES = 8
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


# Submissions (brief 05). Types come from the extension; the browser's claim is ignored.
AUDIO_TYPES = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".flac": "audio/flac", ".aif": "audio/aiff",
               ".aiff": "audio/aiff"}
VIDEO_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime"}
IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
MAX_BYTES = {"recording": 4 * 1024 ** 3, "artwork": 20 * 1024 ** 2}
SUBMIT_STATUSES = ("registered", "confirmed", "waitlist")
TRACK_RE = re.compile(r"^\s*(?:\d+[.)]\s+)?(?:\[?(?P<at>\d{1,2}:\d{2}(?::\d{2})?)\]?\s*[-\u2013\u2014.]?\s+)?"
                      r"(?P<artist>.+?)\s+[-\u2013\u2014]\s+(?P<title>.+?)"
                      r"(?:\s*[\[(](?P<label>[^\])]+)[\])])?\s*$")


def allowed_types(kind: str, contribution: str) -> dict[str, str]:
    if kind == "artwork":
        return IMAGE_TYPES
    return VIDEO_TYPES if contribution == "cleared_av_performance" or contribution in VJ_FORMATS else AUDIO_TYPES


def parse_tracklist(text: str) -> tuple[list[dict], list[str]]:
    """'00:00 Artist - Title [Label]' per line (time, numbering and label optional).
    Returns the parsed rows and the lines that could not be read."""
    rows, bad = [], []
    for line in text.splitlines():
        if not line.strip():
            continue
        m = TRACK_RE.match(line)
        if not m:
            bad.append(line.strip())
            continue
        rows.append({k: (v.strip() if v else None) for k, v in m.groupdict().items()})
    return rows, bad


def pt_times(a, b) -> str:
    """Just the times of a span, as pt_span writes them: "7:00–8:00 PM", "11:30 PM–12:30 AM"."""
    a, b = a.astimezone(PT), b.astimezone(PT)
    t = lambda d, ap: d.strftime("%-I:%M") + (d.strftime(" %p") if ap else "")
    return f"{t(a, a.strftime('%p') != b.strftime('%p'))}\u2060–\u2060{t(b, True)}".replace(" ", "\u00a0")   # never breaks inside a time


def pt_span(a, b) -> str:
    """A set's time as people say it: "Friday 18 December 2026, 7:00–8:00 PM PST" (one zone, at the end), or
    "…, 11:30 PM–12:30 AM PST" across midnight or noon. Design pass, 20 Dec: was "7:00 PM PST–8 PM"."""
    a, b = a.astimezone(PT), b.astimezone(PT)
    day = a.strftime("%A %-d %B %Y")
    t = lambda d, ap: d.strftime("%-I:%M") + (d.strftime(" %p") if ap else "")
    same = a.strftime("%p") == b.strftime("%p")
    return f"{day}, " + f"{t(a, not same)}\u2060–\u2060{t(b, True)} {b.strftime('%Z')}".replace(" ", "\u00a0")   # the times stay on one line


def fmt_bytes(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024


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

    def prune(self, older_than_s: float = 86400) -> int:
        """Forget keys (addresses and emails) with no hit in the last day; they were kept until a restart before."""
        now = time.monotonic()
        with self._lock:
            gone = [k for k, q in self._hits.items() if not q or now - q[-1] > older_than_s]
            for k in gone:
                del self._hits[k]
        return len(gone)


def housekeeping(c) -> dict:
    """Personal data the portal no longer needs (privacy notice, 20 Dec): sign-in and confirmation links 30 days
    after they were used or expired, and sign-in sessions 30 days after they expired."""
    t = c.execute("DELETE FROM email_token WHERE coalesce(used_at, expires_at) < now() - interval '30 days'").rowcount
    s = c.execute("DELETE FROM web_session WHERE expires_at < now() - interval '30 days'").rowcount
    return {"links": t, "sessions": s}


def fmt_pt(dt: datetime | None) -> str:
    if dt is None:
        return ""
    d = dt.astimezone(PT)
    return d.strftime("%A %-d %B %Y, %-I:%M %p ") + ("PST" if d.dst() == timedelta(0) else "PDT")


LIVE_REG_FORMATS = {"live_av_set", "live_audio_set", "vj_live"}


def next_step(r, sb: dict, ls: dict | None = None) -> dict:
    """The one thing an artist should do next for this show, worked out from their state (artist UX review, 20 Dec:
    the page listed nine equal rows and never said). text, and the main button (href, label) when there is one."""
    from .live import LIVE_FORMATS
    st, vj, own = r["status"], r["format"] in VJ_FORMATS, f"/me/registrations/{r['id']}"
    if st == "pending_verification":
        return {"text": "Confirm your email: open the link we sent you. It works once, for 48 hours."}
    if st == "registered":
        return {"text": "Nothing to do now. We'll email you when your slot is confirmed, with the time and what to prepare."}
    if st == "waitlist":
        return {"text": "You're on the waiting list. We'll email you if a slot opens."}
    if st == "declined":
        return {"text": "Not this time. Thank you for signing up."}
    if st == "withdrawn":
        return {"text": "You withdrew from this show.", "href": f"/join/{r['slug']}", "label": "Sign up again"}
    if r["format"] in RECORDED:
        what, up = ("video" if vj else "recording"), sb.get("recording")
        due = f" by {fmt_day_pt(r['recordings_due'])} (end of day Pacific)" if r.get("recordings_due") else ""
        if not up:
            return {"text": f"Send your {what}{due}.", "href": f"{own}/submit", "label": f"Send your {what}"}
        if up["technical_status"] == "rejected" or up.get("check_status") == "fail":
            why = "; ".join(up.get("check_problems") or []) or "it didn't pass our checks"
            return {"text": f"Your {what} needs a new version: {why}", "href": f"{own}/submit", "label": "Send a new version"}
        if up["technical_status"] == "pending" or up["rights_status"] == "pending":
            return {"text": f"We have your {what} and are checking it. We'll email you if anything needs changing."}
        if not vj and not r.get("tracklist"):
            return {"text": f"Your {what} is approved. Add your tracklist so we can credit every track.",
                    "href": f"{own}/submit", "label": "Add your tracklist"}
        return {"text": f"Nothing else needed: your {what} is approved for the show."}
    if r["format"] in LIVE_FORMATS:
        if not r.get("ingest_input"):
            return {"text": "We'll send your connection details before the show. Nothing to do yet."}
        ls = ls or {}                     # what the engine says now (round-5 review: the page said "connect when it
        if ls.get("on_air"):              # opens" while the artist was on air)
            if ls.get("window") != "show":    # on air outside their slot, e.g. during a test (round-10 review)
                ahead = datetime.now(timezone.utc) < (r.get("slot_starts_at") or r["starts_at"])
                return {"text": f"You're on air now, {'ahead of' if ahead else 'after'} your slot. If you didn't expect this, stop streaming in OBS: the show team sees it too.",
                        "href": f"{own}/live", "label": "Open the green room"}
            return {"text": "You're on air now.", "href": f"{own}/live", "label": "Open the green room"}
        if ls.get("connected"):
            return {"text": "You're connected: we receive you. Your cues appear in the green room.", "href": f"{own}/live",
                    "label": "Open the green room"}
        if ls.get("window") == "show":
            return {"text": "Your connection is open: start streaming from OBS now.", "href": f"{own}/live", "label": "Open the green room"}
        if r.get("soundcheck") != "passed":
            now = datetime.now(timezone.utc)
            if r.get("test_until") and r["test_until"] > now:
                return {"text": "Your connection test is open now: start streaming from OBS.", "href": f"{own}/live", "label": "Open the green room"}
            # By when (round-11 re-score: staff track the date, artists were never told it): two days before the
            # show, as the staff milestone "Connection tests, soundchecks and picture checks".
            by = r["starts_at"] - timedelta(days=2) if r.get("starts_at") else None
            # With its time and zone, and the artist's own time beside it (round-16 review: a bare "by Thu 24 Dec").
            # The deadline under the sentence, own time first and Pacific under it, as every artist time (round-18 review).
            ahead = bool(by and by > now)
            when = "" if ahead else (" as soon as you can, before your set" if by else " before the show")
            return {"text": f"Set up OBS and run your connection test{when}: it takes a few minutes, and your "
                            + ("picture check" if vj else "soundcheck") + " passes by itself.",
                    "href": f"{own}/live", "label": "Open the green room", "at": by if ahead else None,
                    "at_pt": f"By {by.astimezone(PT).strftime('%A %-d %B, %-I:%M %p').replace(':00 ', ' ')} Pacific" if ahead else ""}
        if r.get("soundcheck_by"):
            return {"text": "The show team marked your " + ("picture check" if vj else "soundcheck") + " as done. A test from your own "
                            "setup is still the surest check: you can run one in the green room any time.",
                    "href": f"{own}/live", "label": "Open the green room"}
        return {"text": ("Picture check" if vj else "Soundcheck") + " passed. On the night, connect from the green room when it opens.",
                "href": f"{own}/live", "label": "Open the green room"}
    return {"text": "You're confirmed."}


def checklist(r, sb: dict, now: datetime) -> list[tuple]:
    """What a confirmed artist still has to do, and what is done, as (state, item, detail, page): state is "done",
    "todo" or "optional"; page is where it is done ("files" or "live"). Only real steps: being confirmed is the badge,
    and having connection details is not an achievement (Director's round, 20 Dec)."""
    from .live import LIVE_FORMATS
    if r["status"] != "confirmed":
        return []
    vj, out = r["format"] in VJ_FORMATS, []
    if r["format"] in RECORDED:
        up, what = sb.get("recording"), ("Video" if vj else "Recording")
        if not up:
            out.append(("todo", what, "not sent yet" + (f", due {fmt_day_pt(r['recordings_due'])}" if r.get("recordings_due") else ""), "files"))
        elif up["technical_status"] == "rejected" or up.get("check_status") == "fail":
            out.append(("todo", what, "needs a new version", "files"))
        elif up["technical_status"] == "approved" and up["rights_status"] == "approved":
            out.append(("done", what, "approved", "files"))
        else:
            out.append(("todo", what, "received, we're checking it", "files"))
        if not vj:
            out.append(("done" if r.get("tracklist") else "todo", "Tracklist",
                        f"{len(r['tracklist'])} tracks" if r.get("tracklist") else "not added yet", "files"))
    if r["format"] in LIVE_FORMATS:
        chk = "Picture check" if vj else "Soundcheck"         # a VJ sends no sound (round-2 review)
        if not r.get("ingest_input"):
            out.append(("todo", "Connection", "we'll set it up before the show", "live"))
        elif r.get("soundcheck") == "passed":
            out.append(("done", chk, "marked done by the show team" if r.get("soundcheck_by") else "passed", "live"))
        elif r.get("test_until") and r["test_until"] > now:
            out.append(("todo", chk, f"test open until {r['test_until'].astimezone(PT).strftime('%-I:%M %p')} Pacific: stream to pass", "live"))
        else:
            out.append(("todo", chk, "start a test in your green room", "live"))
        if r.get("live_permissions_at"):
            out.append(("done", "After the show", "keep and publish" if r.get("live_publish_ok") else
                        "keep, don't publish" if r.get("live_archive_ok") else "don't keep", "live"))
        else:
            out.append(("optional", "After the show", "recording: not kept unless you choose", "live"))
    return out


def source_label(src: str | None) -> str:
    """What a programme source is, in words, for staff pages (re-score 4, 20 Dec: engine names such as
    "visual:collection:calm" and "file:set-…" were the main text). The engine name stays in a title attribute."""
    s = str(src or "")
    names = {"live/artist-a": "Live input A", "live/artist-b": "Live input B", "live/vj-a": "VJ input A", "live/vj-b": "VJ input B",
             "visual:auto": "Automatic visuals", "visual:player": "Visual loops", "safe": "Safe slate", "safe:slate": "Safe slate", "safe:silence": "Silence", "station:loop": "Station loop", "station:starting": "Starting screen"}
    if s in names:
        return names[s]
    if s.startswith("file:"):
        return "Recorded set"
    if s.startswith("visual:collection:"):
        return "Loops: " + s.split(":", 2)[2].replace("-", " ").replace("_", " ")
    if s.startswith("station:"):
        return "Station: " + s.split(":", 1)[1].replace("-", " ")
    if s.startswith("visual:"):
        return "Visuals: " + s.split(":", 1)[1].replace("-", " ")
    return s or "No source"


def days_between(a: datetime, b: datetime) -> int:
    """Calendar days from a to b as people count them in Pacific: Thursday is "in 4 days" from Sunday whatever the
    hour (re-score 3, 20 Dec: rounding fractional days up said "in 5 days" while the T−5 milestone was late)."""
    return (b.astimezone(PT).date() - a.astimezone(PT).date()).days


def _say_start(dt: datetime, tz: str | None) -> str:
    """A show's start for an artist's email: their own time first, then Pacific (the same words as the other emails)."""
    from .programme import say_times
    return say_times(dt, None, tz)


def fmt_day_pt(dt: datetime) -> str:
    return dt.astimezone(PT).strftime("%A %-d %B")


# One-time links carry their secret in the path, and uvicorn's access log writes every path to the journal. Keep
# the route and drop the secret; staff search terms (names, emails) go too (privacy inventory, 20 Dec).
_SECRET_IN_PATH = re.compile(r"^(/verify/|/session/|/join/interest/[a-z]+/[^/?#]+/|/s/(?:confirm|unsubscribe)/[^/?#]+/)[^/?#]+")
_SEARCH_QUERY = re.compile(r"^(/staff/search\.json)\?.*$")


class RedactSecrets(logging.Filter):
    """For the "uvicorn.access" logger: its record args are (client, method, path with query, http version, status)."""

    def filter(self, record: logging.LogRecord) -> bool:
        a = record.args
        if isinstance(a, tuple) and len(a) >= 3 and isinstance(a[2], str):
            path = _SEARCH_QUERY.sub(r"\1?[search]", _SECRET_IN_PATH.sub(r"\1[token]", a[2]))
            if path != a[2]:
                record.args = (*a[:2], path, *a[3:])
        return True


def install_log_redaction() -> None:
    lg = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, RedactSecrets) for f in lg.filters):
        lg.addFilter(RedactSecrets())


def create_app(dsn: str, mailer: Mailer, base_url: str, staff_emails: list[str],
               secure_cookies: bool = True, signup_limit: tuple[int, int] = (8, 3600), storage=None,
               check_interval_s: float = 0, link_token: str | None = None, engine_host: str | None = None,
               srt_passphrase: str | None = None, mixcloud_token: str | None = None, mixcloud_account: str | None = None,
               mixcloud_pro: bool = False, mixcloud_api: str = "https://api.mixcloud.com",
               publish_interval_s: float = 0, mixcloud_max_per_artist: int = 0,
               public_origins: tuple[str, ...] = ("https://club66.tv", "https://www.club66.tv"),
               google_client_id: str | None = None, google_client_secret: str | None = None, google_hooks: dict | None = None,
               archive_sets: str | None = None,
               reminder_interval_s: float = 0, staff_resources: tuple[tuple[str, str], ...] = (),
               director_emails: tuple[str, ...] = (), housekeeping_interval_s: float = 0, final_schedule_days: float = 3,
               archive_programme_days: int | None = None, vjmon_url: str | None = None,
               vjmon_secret: str | None = None) -> FastAPI:
    app = FastAPI(title="CLUB66 Artist Sync", docs_url=None, redoc_url=None, openapi_url=None)
    install_log_redaction()
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))
    app_env = env                                    # tests and tools read the template settings through app.state
    env.filters["pt"] = fmt_pt
    env.filters["day_pt"] = fmt_day_pt
    env.filters["minute_ceil"] = lambda d: d + timedelta(seconds=1) if d and d.second == 59 else d   # 23:59:59 -> the next day's 0:00
    # A deadline as stored: "end of day" only when it is the end of the Pacific day (round-19 review: always said).
    env.filters["due_pt"] = lambda d: (fmt_day_pt(d) + (", end of day Pacific" if d.astimezone(PT).strftime("%H:%M") == "23:59"
                                       else ", " + d.astimezone(PT).strftime("%-I:%M %p").replace(":00 ", " ") + " Pacific")) if d else ""
    # Query string from the current filters with some values changed (links keep search and filters as they are).
    # The shared styles and scripts, as files a browser keeps (round-16 review: about 60 KB inline on every page was
    # never cached). Versioned by their content, so a change is fetched at once and the rest is kept a year.
    ASSETS = {n: (Path(__file__).resolve().parent / "static" / n).read_bytes() for n in ("portal.css", "portal-head.js", "portal.js")}
    env.globals["asset_v"] = {n: hashlib.sha256(b).hexdigest()[:12] for n, b in ASSETS.items()}
    # The few lines that must run before the first paint (own-time lines filled as the page is read) stay in the page:
    # a file there would be one more blocking request on a first visit (round-16 audit: median phone LCP 550 to 960 ms).
    env.globals["portal_head_js"] = ASSETS["portal-head.js"].decode()
    # When an artist's time becomes final: one email then with their schedule, and a change after it is emailed at once;
    # before it, changes show on their page only (Director, 22 Dec: "don't alert the artist on every slot change").
    app.state.final_schedule_days = final_schedule_days
    def final_schedule_at(ev) -> datetime:
        """ev: the show (or a row with its starts_at and reply_by). SYNC_FINAL_SCHEDULE_DAYS before it, but never before
        the line-up is due (the "Line-up confirmed" milestone: two days after signup closes, by the day before the show;
        round-19 and round-20 reviews: a "final" schedule went out while the line-up was still being decided), and at
        the latest an hour before the show."""
        from .staff_ops import milestone_due
        starts = ev["starts_at"]
        due = starts - timedelta(days=app.state.final_schedule_days)
        if ev.get("reply_by"):
            due = max(due, milestone_due(ev, "lineup", 14))
        return min(due, starts - timedelta(hours=1))
    app.state.final_schedule_at = final_schedule_at
    env.globals["final_schedule_at"] = final_schedule_at
    env.globals["final_days"] = lambda: app.state.final_schedule_days
    env.globals["schedule_final"] = lambda ev: datetime.now(timezone.utc) >= final_schedule_at(ev)
    env.globals["show_over"] = lambda starts_at: datetime.now(timezone.utc) >= starts_at
    env.globals["qs"] = lambda keep, **kw: "?" + __import__("urllib.parse").parse.urlencode(
        {k: v for k, v in {**keep, **kw}.items() if v not in ("", None, "all") or k == "view" and v != "all"})
    env.filters["pt_dom"] = lambda d: d.astimezone(PT).strftime("%-d")
    env.filters["pt_mon"] = lambda d: d.astimezone(PT).strftime("%a · %B %Y")
    env.filters["pt_date"] = lambda d: d.astimezone(PT).strftime("%Y-%m-%d")
    env.filters["pt_input"] = lambda d: d.astimezone(PT).strftime("%Y-%m-%dT%H:%M") if d else ""
    env.filters["iso"] = lambda d: d.astimezone(timezone.utc).isoformat() if d else ""
    env.globals.update(visuals=VISUALS, recorded=RECORDED, max_genres=MAX_GENRES, vj_formats=VJ_FORMATS, formats=FORMATS)
    env.filters["bytes"] = fmt_bytes
    env.filters["pt_time"] = lambda d: d.astimezone(PT).strftime("%-I:%M %p").replace(":00 ", " ") if d else ""
    env.globals["days_between"] = days_between
    env.globals["archive_programme_days"] = archive_programme_days
    env.globals["google_signin"] = bool(google_client_id and google_client_secret)   # Sign in with Google is configured
    env.globals["on_air_now"] = lambda: app.state.on_air_now() if hasattr(app.state, "on_air_now") else {"state": "unknown", "who": []}
    env.filters["source_label"] = source_label
    env.filters["day_short"] = lambda d: d.astimezone(PT).strftime("%a %-d %b") if d else ""   # "Thu 10 Dec", for tight rows
    # A stored ISO timestamp (event history) as staff read dates: "Sun 20 Dec 2026, 9:41 AM" Pacific.
    env.filters["iso_pt"] = lambda v: (lambda d: d.astimezone(PT).strftime("%a %-d %b %Y, %-I:%M %p"))(
        datetime.fromisoformat(str(v).replace("Z", "+00:00"))) if v else ""
    env.globals["pt_span"] = pt_span
    env.globals["pt_times"] = pt_times
    env.filters["ts_pt"] = lambda t: datetime.fromtimestamp(t, PT).strftime("%-I:%M").replace(":00", "") + \
        datetime.fromtimestamp(t, PT).strftime(" %p")          # "7 PM", as every other time (round-8 review: "7 pm")
    # The VJ music monitor's WHEP endpoint (MediaMTX), when configured: the green room offers it the WebRTC session.
    vjmon_origin = "/".join((vjmon_url or "").split("/")[:3]) if vjmon_url else ""
    connect_src = " ".join(["'self'", *(storage.upload_hosts if storage else []), *([vjmon_origin] if vjmon_origin else [])])
    limiter = RateLimiter()
    staff = {e.strip().lower() for e in staff_emails if e.strip()}
    base_url = base_url.rstrip("/")

    def db():
        return psycopg.connect(dsn, row_factory=dict_row, autocommit=True)

    # ------------------------------------------------------------------ rendering + CSRF
    # The show chosen on one staff page stays chosen on the others for this browser session (Director, 21 Dec,
    # round-7 review: four ways to switch show, none remembered). A link that names a show always wins.
    SHOW_PAGES = {"/staff", "/staff/tasks", "/staff/show", "/staff/programme", "/staff/archive"}

    @app.middleware("http")
    async def remember_show(request: Request, call_next):
        path = request.url.path
        if request.method != "GET" or path not in SHOW_PAGES:
            return await call_next(request)
        ev = request.query_params.get("event")
        kept = request.cookies.get("c66_show", "")
        if ev is None and not request.query_params.get("sel") and re.fullmatch(r"[a-z0-9-]{1,80}", kept or ""):
            return RedirectResponse(path + "?" + urlencode([("event", kept), *request.query_params.multi_items()]), status_code=303)
        resp = await call_next(request)
        if ev and re.fullmatch(r"[a-z0-9-]{1,80}", ev) and ev != kept:
            resp.set_cookie("c66_show", ev, httponly=True, samesite="lax", secure=secure_cookies)   # this session only
        return resp

    def render(request: Request, name: str, status: int = 200, **ctx) -> HTMLResponse:
        csrf = request.cookies.get("c66_csrf") or secrets.token_urlsafe(24)
        viewer = _viewer(request)
        snav = None
        if viewer and viewer["kind"] == "staff" and viewer["email"].lower() in staff and hasattr(app.state, "staff_nav"):
            snav = app.state.staff_nav(viewer["email"])
        html = env.get_template(name).render(csrf=csrf, viewer=viewer, path=request.url.path, snav=snav, base_url=base_url, **ctx)
        resp = HTMLResponse(html, status_code=status)
        resp.set_cookie("c66_csrf", csrf, httponly=True, samesite="lax", secure=secure_cookies, max_age=86400)
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                   f"script-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src {connect_src}; "
                                                   "form-action 'self'")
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
               button: tuple[str, str] | None = None, registration_id=None, headers: dict | None = None) -> bool:
        """Send at most once per dedupe key; a failed send may be retried, a sent one never repeats."""
        # No invented recipient or automatic artist messages to an unverified staff contact.
        if not to:
            return False
        if registration_id and kind != "verify" and c.execute(
                "SELECT 1 FROM event_registration WHERE id=%s AND staff_coordinated "
                "AND verified_at IS NULL AND lower(email)=lower(%s)", (registration_id, to)).fetchone():
            return False
        row = c.execute(
            "INSERT INTO notification (dedupe_key, kind, to_email, registration_id, status) "
            "VALUES (%s, %s, %s, %s, 'skipped') "
            "ON CONFLICT (dedupe_key) DO UPDATE SET attempts = notification.attempts + 1, updated_at = now() "
            "WHERE notification.status = 'failed' RETURNING id", (key, kind, to, registration_id)).fetchone()
        if row is None:
            return False                                   # already sent: never twice
        text, html_body = message(title, paras, button)
        try:
            pid = mailer.send(to, subject, text, html_body, headers) if headers else mailer.send(to, subject, text, html_body)
            c.execute("UPDATE notification SET status = 'sent', provider_id = %s, error = NULL, updated_at = now() "
                      "WHERE id = %s", (pid, row["id"]))
            return True
        except Exception as e:  # recorded, shown to staff, retryable
            c.execute("UPDATE notification SET status = 'failed', error = %s, updated_at = now() WHERE id = %s",
                      (str(e)[:500], row["id"]))
            return False

    def event_by_slug(c, slug: str):
        """By its key, or by its public link (round-11 re-score: the key is the date the show was made for, so a moved
        show's /join/2026-12-18 read as the wrong date; the public link reads as the show)."""
        return c.execute("SELECT * FROM event WHERE slug = %s OR public_slug = %s ORDER BY (slug = %s) DESC LIMIT 1",
                         (slug, slug, slug)).fetchone()

    def open_for_signup(ev) -> bool:
        now = datetime.now(timezone.utc)
        return ev["registration_open"] and ev.get("registration_state", "open") == "open" and now <= ev["reply_by"] and now < ev["starts_at"]

    def editing_own(ev, reg) -> bool:
        """A signed-in artist changing their own, still active signup for this show: allowed after the signup deadline
        (when artists are confirmed) until the show starts (artist UX review, 20 Dec: "Change details" said closed)."""
        return bool(reg and reg["event_id"] == ev["id"] and reg["status"] in ("registered", "confirmed", "waitlist")
                    and datetime.now(timezone.utc) < ev["starts_at"])

    def offered_formats(ev) -> dict:
        """The formats this event takes (staff choose per event; all by default)."""
        allowed = ev.get("registration_formats") or list(FORMATS)
        return {k: v for k, v in FORMATS.items() if k in allowed}

    # ------------------------------------------------------------------ public pages
    @app.get("/logo.png")
    def logo():
        return Response((Path(__file__).resolve().parent / "static" / "logo.png").read_bytes(), media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/icon.png")
    def icon():
        """Home-screen and link-preview icon: the white wordmark on black (the bare logo.png is white on transparent,
        which previews draw as an outline)."""
        from .share_image import app_icon
        return Response(app_icon(180), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/join/{slug}/share.jpg")
    def join_share(slug: str):
        """Link preview for a signup link: the event's flyer once there is one, else a CLUB66 card with the date.

        The flyer only while the signup is open or the event is published: a flyer can be the lineup poster, with
        confirmed artists' names, and must not be reachable from a guessable, date-like address before the event
        is public (privacy inventory, 20 Dec). Otherwise the card shows what the signup page itself shows."""
        from .share_image import share_card
        with db() as c:
            ev = event_by_slug(c, slug)
        if not ev:
            return Response(status_code=404)
        if ev["flyer_share"] and (open_for_signup(ev) or ev["publish_state"] == "published"):
            return Response(bytes(ev["flyer_share"]), media_type="image/jpeg", headers={"Cache-Control": "public, max-age=600"})
        when = ev["starts_at"].astimezone(ZoneInfo("America/Los_Angeles")).strftime("%a %d.%m.%Y · %H:%M PT")
        return Response(share_card(ev["title"], "Artist signup", when), media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=600"})

    @app.get("/assets/{name}")
    def asset(name: str):
        if name not in ASSETS:
            return Response(status_code=404)
        return Response(ASSETS[name], media_type="text/css" if name.endswith(".css") else "text/javascript",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})

    FONT_DIR = Path(__file__).resolve().parent / "static" / "fonts"

    @app.get("/fonts/{name}")
    def font(name: str):
        """Self-hosted typeface (OFL): the same letterforms on every phone and computer."""
        if not re.fullmatch(r"(inter|jetbrains-mono)-[a-z-]+-[0-9]{3}-normal\.woff2|inter\.css", name) or not (FONT_DIR / name).is_file():
            return Response(status_code=404)
        return Response((FONT_DIR / name).read_bytes(), media_type="text/css" if name.endswith(".css") else "font/woff2",
                        headers={"Cache-Control": "public, max-age=2592000"})

    @app.get("/healthz", response_class=PlainTextResponse)
    def healthz():
        with db() as c:
            c.execute("SELECT 1")
        return "ok"

    @app.get("/")
    def home(request: Request):
        return RedirectResponse("/join", status_code=303)      # the permanent registration calendar

    # ------------------------------------------------------------------ permanent registration calendar (/join; registered before /join/{slug} so /join/interest is not taken for an event)
    from types import SimpleNamespace
    from .registration import add_registration_routes
    add_registration_routes(app, SimpleNamespace(
        db=db, render=render, csrf_ok=csrf_ok, staff_viewer=lambda r: staff_viewer(r), viewer=_viewer, notify=notify,
        base_url=base_url, secret=link_token or secrets.token_hex(32), limiter=limiter, client_ip=client_ip, formats=FORMATS,
        pt=PT, fmt_pt=fmt_pt, fmt_day_pt=fmt_day_pt))

    def masked(email: str) -> str:
        """l•••@example.com: enough for the invitee to know which address, not enough to read it (round-14 review)."""
        local, _, domain = email.partition("@")
        return (local[:1] + "\u2022\u2022\u2022@" + domain) if domain else ""

    def invitation_to(c, nominated: str, event_id) -> str | None:
        """The address a VJ invitation went to (lowercased), if the musician's signup still asks for that VJ."""
        r = c.execute("SELECT lower(vj_email) AS to_ FROM event_registration WHERE id = %s AND event_id = %s "
                      "AND visuals = 'own_vj' AND vj_email IS NOT NULL", (nominated, event_id)).fetchone()
        return r["to_"] if r else None

    @app.get("/join/{slug}")
    def join_form(request: Request, slug: str):
        with db() as c:
            ev = event_by_slug(c, slug)
            if not ev:
                return render(request, "message.html", 404, title="Not found", lines=["This signup link is not valid."],
                              action=("/join", "See sessions open for signup"))
            prefill = None
            v = _viewer(request)
            if v and v["kind"] == "artist":
                # This event's registration, or else the artist's most recent one: one profile reused across events.
                prefill = c.execute("SELECT * FROM event_registration WHERE event_id = %s AND lower(email) = lower(%s) "
                                    "AND (NOT staff_coordinated OR verified_at IS NOT NULL)",
                                    (ev["id"], v["email"])).fetchone() or \
                    c.execute("SELECT * FROM event_registration WHERE lower(email) = lower(%s) AND status <> 'pending_verification' "
                              "AND (NOT staff_coordinated OR verified_at IS NOT NULL) "
                              "ORDER BY updated_at DESC NULLS LAST, created_at DESC LIMIT 1", (v["email"],)).fetchone()
        nom = request.query_params.get("n", "")
        to = None
        if UUID_RE.fullmatch(nom or ""):
            with db() as c:                             # an invitation that no longer applies: a plain VJ signup
                to = invitation_to(c, nom, ev["id"])
                nom = nom if to else ""
        form = {"role": "visual", "nominated": nom} if request.query_params.get("as") == "vj" and UUID_RE.fullmatch(nom or "") else \
            ({"role": "visual"} if request.query_params.get("as") == "vj" else {})
        if v and v["kind"] == "artist" and not prefill:
            form = {**form, "email": v["email"]}       # signed in (e.g. with Google): their proven address
        if to and form.get("nominated"):
            form = {**form, "invited": masked(to)}     # which address, without showing it to whoever has the link
        if prefill and prefill["event_id"] != ev["id"] and prefill["format"] not in offered_formats(ev):
            prefill = {**prefill, "format": None}       # that format is not offered this time
        return render(request, "join.html", ev=ev, formats=offered_formats(ev), durations=DURATIONS,
                      open=open_for_signup(ev) or editing_own(ev, prefill), prefill=prefill, errors={}, form=form)

    @app.post("/join/{slug}")
    def join_submit(request: Request, slug: str, csrf: str = Form(""), stage_name: str = Form(""),
                    email: str = Form(""), city: str = Form(""), tz: str = Form(""), social_link: str = Form(""),
                    format: str = Form(""), requested_minutes: str = Form("60"), availability: str = Form(""),
                    notes: str = Form(""), website: str = Form(""), genres: str = Form(""),
                    visuals: str = Form("club66"), vj_name: str = Form(""), vj_email: str = Form(""),
                    role: str = Form("music"), reel_link: str = Form(""), visual_tools: str = Form(""),
                    rights_ok: str = Form(""), nominated: str = Form("")):
        if not csrf_ok(request, csrf):
            return render(request, "message.html", 400, title="Please try again",
                          lines=["Your session expired before the form was sent. Reload the page and submit again."])
        form = dict(stage_name=stage_name.strip(), email=email.strip(), city=city.strip(), tz=tz.strip(),
                    social_link=social_link.strip(), format=format, requested_minutes=requested_minutes,
                    availability=availability.strip(), notes=notes.strip(), genres=genres.strip(),
                    visuals=visuals, vj_name=vj_name.strip(), vj_email=vj_email.strip(),
                    role="visual" if role == "visual" else "music", reel_link=reel_link.strip(),
                    visual_tools=visual_tools.strip(), rights_ok=bool(rights_ok), nominated=nominated.strip())
        with db() as c:
            ev = event_by_slug(c, slug)
            if not ev:
                return render(request, "message.html", 404, title="Not found", lines=["This signup link is not valid."],
                              action=("/join", "See sessions open for signup"))
            v0 = _viewer(request)
            own = c.execute("SELECT * FROM event_registration WHERE event_id = %s AND lower(email) = lower(%s)",
                            (ev["id"], v0["email"])).fetchone() if v0 and v0["kind"] == "artist" else None
            if not open_for_signup(ev) and not (editing_own(ev, own) and own["email"].lower() == form["email"].lower()):
                return render(request, "join.html", ev=ev, formats=offered_formats(ev), durations=DURATIONS, open=False,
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
            if form["format"] not in (VJ_FORMATS if form["role"] == "visual" else MUSIC_FORMATS) or form["format"] not in offered_formats(ev):
                errors["format"] = "Choose what you'll contribute."
            if form["role"] == "visual":
                # A VJ contributes picture only: the music questions do not apply to them.
                form.update(visuals="club66", vj_name="", vj_email="")
                if form["reel_link"] and (not re.match(r"^https?://", form["reel_link"]) or len(form["reel_link"]) > 200):
                    errors["reel_link"] = "Use a full link starting with https://"
                if len(form["visual_tools"]) > 200:
                    errors["visual_tools"] = "Keep this under 200 characters."
                if not form["rights_ok"]:
                    errors["rights_ok"] = "We can only show imagery you made or are cleared to use."
            else:
                form.update(reel_link="", visual_tools="", rights_ok=False)
                if form["format"] == "cleared_av_performance":
                    form.update(visuals="club66", vj_name="", vj_email="")      # it has its own picture: no visuals question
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
            if form["role"] == "visual" and UUID_RE.fullmatch(form["nominated"] or ""):
                # Round-13 review: an invited VJ who used another address was signed up unlinked, with no word.
                to = invitation_to(c, form["nominated"], ev["id"])
                if not to:
                    form["nominated"] = ""
                    errors["requested_minutes"] = ("The invitation that brought you here no longer applies. "
                                                   "Choose a set length to sign up on your own.")
                else:
                    form["invited"] = masked(to)
                if to and to != form["email"].lower() and "email" not in errors:
                    errors["email"] = (f"This invitation was sent to another address ({masked(to)}). Sign up with that "
                                       "one, so we can link you to the set of the musician who asked for you.")
                    form["invite_elsewhere"] = True             # the way on, under the field (not a second error)
            tzname = form["tz"] if form["tz"] in available_timezones() else None
            if errors:
                return render(request, "join.html", 422, ev=ev, formats=offered_formats(ev), durations=DURATIONS, open=True,
                              prefill=None, errors=errors, form=form)
            ip = client_ip(request)
            if not (limiter.allow(f"ip:{ip}", *signup_limit) and limiter.allow(f"email:{form['email'].lower()}", 3, 600)):
                return render(request, "message.html", 429, title="Slow down",
                              lines=["Too many signups from here in a short time. Wait a few minutes and try again."])

            v = _viewer(request)
            signed_in_as_them = bool(v and v["kind"] == "artist" and v["email"].lower() == form["email"].lower())
            existing = c.execute("SELECT * FROM event_registration WHERE event_id = %s AND lower(email) = lower(%s)",
                                 (ev["id"], form["email"])).fetchone()
            nominator = None
            if form["role"] == "visual" and UUID_RE.fullmatch(form["nominated"] or ""):
                # The link to the musician who nominated them is made only for the email they nominated.
                n = c.execute("SELECT id FROM event_registration WHERE id = %s AND event_id = %s AND visuals = 'own_vj' "
                              "AND lower(vj_email) = lower(%s)", (form["nominated"], ev["id"], form["email"])).fetchone()
                nominator = n and n["id"]
            fields = (form["stage_name"], form["city"] or None, tzname, form["social_link"] or None, form["format"],
                      minutes, form["availability"] or None, form["notes"] or None, tags, form["visuals"],
                      form["vj_name"] or None, form["vj_email"] or None, form["reel_link"] or None,
                      form["visual_tools"] or None, form["rights_ok"])

            if existing and existing["staff_coordinated"] and not existing["verified_at"]:
                # An attached contact cannot overwrite a staff-managed record or gain a session
                # by submitting the public form. Verify the exact email first.
                tok = new_token(c, "verify", existing["email"], existing["id"])
                notify(c, f"verify:{existing['id']}:{tok[:16]}", "verify", existing["email"],
                       f"Confirm your {ev['title']} signup", "Confirm your email",
                       ["CLUB66 staff is coordinating your contribution. Confirm your email to access your page."],
                       ("Confirm my email", f"{base_url}/verify/{tok}"), existing["id"])
                return render(request, "check_email.html", ev=ev, email=form["email"])
            if existing and existing["status"] != "pending_verification" and not signed_in_as_them:
                # Someone typed a verified artist's email: change nothing, send that artist a sign-in link.
                tok = new_token(c, "artist_login", existing["email"])
                notify(c, f"login:{tok[:16]}", "artist_login", existing["email"], "Your CLUB66 sign-in link",
                       "You're already registered",
                       [f"Someone (probably you) submitted the {ev['title']} signup again with this email.",
                        "To change your details, sign in with this link. It works once, for 30 minutes."],
                       ("Sign in", f"{base_url}/session/{tok}"), existing["id"])
                return render(request, "check_email.html", ev=ev, email=form["email"], already=True)

            asked = ""
            if existing and existing["status"] == "confirmed" and (form["format"], minutes) != (existing["format"], existing["requested_minutes"]):
                # Round-3 review: a confirmed artist could change format and length until showtime with nobody
                # reviewing it, while their slot and input stayed as they were. The confirmed set stands; the change
                # goes to the team as a request.
                asked = "; ".join(x for x in (
                    f"format {FORMATS.get(existing['format'], existing['format'])} → {FORMATS.get(form['format'], form['format'])}"
                    if form["format"] != existing["format"] else "",
                    f"length {existing['requested_minutes']} → {minutes} min" if minutes != existing["requested_minutes"] else "") if x)
                fields = fields[:4] + (existing["format"], existing["requested_minutes"]) + fields[6:]
            if existing:
                c.execute("UPDATE event_registration SET stage_name=%s, city=%s, timezone=%s, social_link=%s, format=%s, "
                          "requested_minutes=%s, availability=%s, notes=%s, genres=%s, visuals=%s, vj_name=%s, vj_email=%s, "
                          "reel_link=%s, visual_tools=%s, visual_rights_ok_at = CASE WHEN %s THEN coalesce(visual_rights_ok_at, now()) END, "
                          "nominated_by = coalesce(%s, nominated_by), updated_at=now(), "
                          "status = CASE WHEN status IN ('withdrawn','declined') THEN 'registered' ELSE status END "
                          "WHERE id=%s", (*fields, nominator, existing["id"]))
                reg_id = existing["id"]
                if asked:
                    c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                              (form["email"], f"registration:{reg_id}", f"asked to change after confirmation: {asked}"[:300]))
                if signed_in_as_them:
                    for s in sorted(staff):   # at most one notice per artist per 5 minutes of edits; a request always
                        notify(c, (f"staff-asked:{reg_id}:{s}:{_hash(asked).hex()[:12]}" if asked else
                                   f"staff-updated:{reg_id}:{s}:{int(time.time() // 300)}"), "staff_updated", s,
                               (f"Change asked: {form['stage_name']}" if asked else f"Updated: {form['stage_name']}"),
                               "Change asked after confirmation" if asked else "Registration updated",
                               [f"{form['stage_name']} asked to change their confirmed {ev['title']} set: {asked}. "
                                "Their confirmed set stands until you change it." if asked else
                                f"{form['stage_name']} changed their {ev['title']} details."],
                               ("Open staff view", f"{base_url}/staff?event={ev['slug']}&sel={reg_id}"), reg_id)
                    return RedirectResponse("/me?updated=" + ("2" if asked else "1"), status_code=303)
            else:
                reg_id = c.execute(
                    "INSERT INTO event_registration (event_id, email, stage_name, city, timezone, social_link, format, "
                    "requested_minutes, availability, notes, genres, visuals, vj_name, vj_email, reel_link, visual_tools, "
                    "visual_rights_ok_at, nominated_by) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, CASE WHEN %s THEN now() END, %s) RETURNING id",
                    (ev["id"], form["email"], *fields, nominator)).fetchone()["id"]

            if signed_in_as_them:
                # Their address is already proven (signed in by email link or Google): confirm the signup with the same
                # steps as the link, so the artist gets the receipt and staff are told (round-6 review: a new signup
                # after Google was only marked registered).
                reg = c.execute("SELECT r.*, e.title, e.starts_at, e.slug FROM event_registration r JOIN event e ON e.id = r.event_id "
                                "WHERE r.id = %s", (reg_id,)).fetchone()
                confirm_signup(c, reg)
                return RedirectResponse("/me?updated=3", status_code=303)
            tok = new_token(c, "verify", form["email"], reg_id)
            notify(c, f"verify:{reg_id}:{tok[:16]}", "verify", form["email"], f"Confirm your {ev['title']} signup",
                   "Confirm your email",
                   [f"Thanks for signing up for {ev['title']}, {_say_start(ev['starts_at'], tzname)}.",   # own time first (round 22)
                    "Confirm this is your email to complete your signup. The link works once and expires in 48 hours.",
                    "Signing up is not a booking yet: we'll confirm your slot by email."],
                   ("Confirm my email", f"{base_url}/verify/{tok}"), reg_id)
        return render(request, "check_email.html", ev=ev, email=form["email"])

    def confirm_signup(c, reg) -> None:
        """A signup's email is proven (the emailed link, or Google): make or find the artist, mark the signup confirmed,
        send the receipt and tell staff. Used by /verify and by Sign in with Google (round-5 review: the two differed)."""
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
               [f"{reg['title']}: {_say_start(reg['starts_at'], reg.get('timezone'))}.",
                f"We have you down as {reg['stage_name']}, {FORMATS[reg['format']].lower()}, about {reg['requested_minutes']} minutes.",
                ("Your slot is already coordinated by CLUB66 staff." if reg["status"] == "confirmed" else
                 "This is not a booking yet. We'll email you when your slot is confirmed, with the time and what to prepare."),
                "You can change your details or withdraw at any time from your page."],
               ("Your CLUB66 page", f"{base_url}/me"), reg["id"])
        for s in sorted(staff):
            notify(c, f"staff-new:{reg['id']}:{s}", "staff_new", s, f"New signup: {reg['stage_name']}",
                   f"New signup for {reg['title']}",
                   [f"{reg['stage_name']} ({reg['email']}), {reg['city'] or 'city not given'}.",
                    f"{FORMATS[reg['format']]}, {reg['requested_minutes']} minutes.",
                    (f"Guest VJ. Reel: {reg['reel_link'] or 'not given'}; tools: {reg['visual_tools'] or 'not given'}."
                     + (" Nominated by a musician on this show." if reg["nominated_by"] else "")
                     if reg["format"] in VJ_FORMATS else
                     f"Visuals: {VISUALS[reg['visuals']]}"
                     + (f" ({reg['vj_name'] or 'name not given'}{', ' + reg['vj_email'] if reg['vj_email'] else ''};"
                        " nomination only, not approved)" if reg['visuals'] == 'own_vj' else "") + "."),
                    f"Availability: {reg['availability'] or 'not given'}."],
                   ("Review signups", f"{base_url}/staff"), reg["id"])

    @app.post("/join/{slug}/resend")
    def join_resend(request: Request, slug: str, csrf: str = Form(""), email: str = Form("")):
        """A new confirmation link from "Check your email" (round-17 review: the only way was the whole form again). Sent
        only for a signup to this show still waiting for that address, one every ten minutes; the page says the same
        whatever happened, so it reveals nothing about who signed up."""
        email = email.strip()
        with db() as c:
            ev = event_by_slug(c, slug)
            if not ev:
                return RedirectResponse("/join", status_code=303)
            if csrf_ok(request, csrf) and EMAIL_RE.match(email) and limiter.allow(f"resend:{email.lower()}", 3, 3600) \
                    and limiter.allow(f"resendip:{client_ip(request)}", 10, 3600):
                reg = c.execute("SELECT id, email FROM event_registration WHERE event_id = %s AND lower(email) = lower(%s) "
                                "AND status = 'pending_verification'", (ev["id"], email)).fetchone()
                if reg:
                    new = new_token(c, "verify", reg["email"], reg["id"])
                    notify(c, f"verify-resend:{reg['id']}:{int(time.time() // 600)}", "verify", reg["email"],
                           f"Confirm your {ev['title']} signup", "Confirm your email",
                           [f"Here is a new link to confirm your signup for {ev['title']}, {fmt_pt(ev['starts_at'])}.",
                            "The link works once and expires in 48 hours."],
                           ("Confirm my email", f"{base_url}/verify/{new}"), reg["id"])
        return render(request, "check_email.html", ev=ev, email=email, resent=True)

    @app.post("/verify/{tok}/again")
    def verify_again(request: Request, tok: str, csrf: str = Form("")):
        """A new confirmation link for the signup an expired one was for: at most one an hour, to the same address."""
        if not csrf_ok(request, csrf):
            return RedirectResponse(f"/verify/{tok}", status_code=303)
        with db() as c:
            old_t = c.execute("SELECT t.email, r.id, r.status, r.email AS reg_email, e.title, e.starts_at FROM email_token t "
                              "JOIN event_registration r ON r.id = t.registration_id JOIN event e ON e.id = r.event_id "
                              "WHERE t.token_hash = %s AND t.purpose = 'verify'", (_hash(tok),)).fetchone()
            if old_t and old_t["status"] == "pending_verification" and (old_t["reg_email"] or "").lower() == old_t["email"].lower():
                new = new_token(c, "verify", old_t["email"], old_t["id"])
                notify(c, f"verify-again:{old_t['id']}:{int(time.time() // 3600)}", "verify", old_t["email"],
                       f"Confirm your {old_t['title']} signup", "Confirm your email",
                       [f"Here is a new link to confirm your signup for {old_t['title']}, {fmt_pt(old_t['starts_at'])}.",
                        "The link works once and expires in 48 hours."],
                       ("Confirm my email", f"{base_url}/verify/{new}"), old_t["id"])
        # The same answer whatever happened, so the page reveals nothing about the signup.
        return render(request, "message.html", title="Check your email",
                      lines=["If that signup still needs confirming, a new link is on its way. It can take a minute; "
                             "check your spam folder too."])

    @app.get("/verify/{tok}")
    def verify(request: Request, tok: str):
        with db() as c:
            t = use_token(c, tok, "verify")
            if not t:
                # Mail scanners often open a link before the person does: a used link for a signup that is already
                # confirmed says so and offers sign-in, instead of "sign up again" (artist UX review, 20 Dec).
                seen = c.execute("SELECT t.used_at, t.expires_at, r.verified_at FROM email_token t LEFT JOIN event_registration r "
                                 "ON r.id = t.registration_id WHERE t.token_hash = %s AND t.purpose = 'verify'", (_hash(tok),)).fetchone()
                if seen and seen["verified_at"]:
                    return render(request, "message.html", 200, title="Already confirmed",
                                  lines=["Your email is already confirmed: you're signed up.",
                                         "Sign in to see your page or change your details."], action=("/login", "Sign in"))
                if seen:                       # round-3 review: offer a new link here, not "sign up again"
                    return render(request, "message.html", 400, title="Link expired",
                                  lines=["This confirmation link has expired. Your signup and details are kept: we can email "
                                         "you a new link."], post=(f"/verify/{tok}/again", "Email me a new link"))
                # A link with no record here (round-18 review: "expired... your details are kept" for one never sent).
                return render(request, "message.html", 400, title="Link not valid",
                              lines=["This confirmation link isn't valid or has expired. If you signed up, sign up again with the "
                                     "same email: we send a new link and keep your details."], action=("/join", "See sessions open for signup"))
            reg = c.execute("SELECT r.*, e.title, e.starts_at, e.slug FROM event_registration r JOIN event e ON e.id = r.event_id "
                            "WHERE r.id = %s", (t["registration_id"],)).fetchone()
            if not reg or not reg["email"] or reg["email"].lower() != t["email"].lower():
                return render(request, "message.html", 400, title="Link expired",
                              lines=["This link no longer matches the registration's email."], action=("/login", "Sign in"))
            confirm_signup(c, reg)
            resp = render(request, "verified.html", reg=reg, formats=FORMATS)
            start_session(resp, c, "artist", reg["email"])
        return resp

    # ------------------------------------------------------------------ artist sign-in and page
    @app.get("/login")
    def login_form(request: Request, staff_login: bool = False, to: str = ""):
        return render(request, "login.html", staff_login=staff_login, to_me=to == "me")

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

    # Opening a sign-in link shows a Continue button; only pressing it uses the link (round-3 review: mail scanners
    # open links before the person does, and the GET used it up, so the artist's first click said "Link expired").
    # An expired staff link leads back to the staff sign-in, not the artists' form.
    def link_expired(request: Request, staff: int):
        return render(request, "message.html", 400, title="Link expired",
                      lines=["This sign-in link has already been used or has expired. Links work once, for a short time."],
                      action=("/login?staff_login=true" if staff else "/login", "Send me a new sign-in link"))

    @app.get("/session/{tok}")
    def session_page(request: Request, tok: str, staff: int = 0):
        purpose = "staff_login" if staff else "artist_login"
        with db() as c:
            live = c.execute("SELECT 1 FROM email_token WHERE token_hash = %s AND purpose = %s AND used_at IS NULL "
                             "AND expires_at > now()", (_hash(tok), purpose)).fetchone()
        if not live:
            return link_expired(request, staff)
        return render(request, "message.html", title="Sign in to CLUB66" + (" staff" if staff else ""),
                      lines=["Press Continue to sign in on this device."],
                      post=(f"/session/{tok}" + ("?staff=1" if staff else ""), "Continue"))

    @app.post("/session/{tok}")
    def session(request: Request, tok: str, staff: int = 0, csrf: str = Form("")):
        purpose = "staff_login" if staff else "artist_login"
        if not csrf_ok(request, csrf):
            return RedirectResponse(f"/session/{tok}" + ("?staff=1" if staff else ""), status_code=303)
        with db() as c:
            t = use_token(c, tok, purpose)
            if not t:
                return link_expired(request, staff)
            resp = RedirectResponse("/staff/today" if staff else "/me", status_code=303)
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
            return RedirectResponse("/login?to=me", status_code=303)
        with db() as c:
            regs = c.execute("SELECT r.*, e.title, e.slug, e.starts_at, e.recordings_due, e.reply_by FROM event_registration r "
                             "JOIN event e ON e.id = r.event_id WHERE lower(r.email) = lower(%s) "
                             "AND (NOT r.staff_coordinated OR r.verified_at IS NOT NULL) ORDER BY e.starts_at",
                             (v["email"],)).fetchall()
            subs = {r["id"]: latest_submissions(c, r["id"]) for r in regs}
            pubs = collections.defaultdict(list)
            if regs:
                for d in c.execute("SELECT registration_id, status, url, publish_at FROM delivery WHERE registration_id = ANY(%s) "
                                   "AND status IN ('published', 'scheduled', 'queued', 'uploading', 'needs_operator')",
                                   ([r["id"] for r in regs],)).fetchall():
                    pubs[d["registration_id"]].append(d)
            # The set's real times from the running order, and for a VJ the musicians they play with.
            slots, with_whom = {}, collections.defaultdict(list)
            if regs:
                for s_ in c.execute("SELECT registration_id, event_id, lane, starts_at, ends_at FROM programme_slot "
                                    "WHERE registration_id = ANY(%s) AND status = 'planned' ORDER BY starts_at",
                                    ([r["id"] for r in regs],)).fetchall():
                    slots.setdefault(s_["registration_id"], s_)
                for r in regs:
                    s_ = slots.get(r["id"])
                    if r["format"] in VJ_FORMATS and s_ and r["status"] == "confirmed":
                        with_whom[r["id"]] = c.execute(
                            "SELECT coalesce(g.stage_name, p.title) AS name, p.starts_at, p.ends_at FROM programme_slot p "
                            "LEFT JOIN event_registration g ON g.id = p.registration_id WHERE p.event_id = %s AND p.lane = 'music' "
                            "AND p.status = 'planned' AND p.starts_at < %s AND p.ends_at > %s ORDER BY p.starts_at",
                            (s_["event_id"], s_["ends_at"], s_["starts_at"])).fetchall()
        now = datetime.now(timezone.utc)
        live_now = {}
        if hasattr(app.state, "live_status"):
            for r in regs:
                if r["format"] in LIVE_REG_FORMATS and r["ingest_input"]:
                    s_ = slots.get(r["id"])
                    try:
                        live_now[r["id"]] = app.state.live_status({**r, "prog_start": s_["starts_at"] if s_ else None,
                                                                   "prog_end": s_["ends_at"] if s_ else None})
                    except Exception:      # the page still works without the engine's view
                        live_now[r["id"]] = None
        nexts = {r["id"]: next_step(r, subs[r["id"]], live_now.get(r["id"])) for r in regs}
        checks = {r["id"]: checklist(r, subs[r["id"]], now) for r in regs}
        return render(request, "me.html", regs=regs, formats=FORMATS, updated=updated, email=v["email"], subs=subs, pubs=pubs,
                      live_now=live_now,
                      submit_statuses=SUBMIT_STATUSES, nexts=nexts, checks=checks, slots=slots, with_whom=with_whom)

    @app.post("/me/registrations/{rid}/withdraw")
    def withdraw(request: Request, rid: str, csrf: str = Form("")):
        v = _viewer(request)
        if not v or v["kind"] != "artist" or not csrf_ok(request, csrf):
            return RedirectResponse("/login", status_code=303)
        with db() as c:
            # The email match is the access check: an artist can only touch their own registration.
            reg = c.execute("UPDATE event_registration SET status = 'withdrawn', updated_at = now() WHERE id = %s "
                            "AND lower(email) = lower(%s) AND (NOT staff_coordinated OR verified_at IS NOT NULL) "
                            "AND status <> 'withdrawn' RETURNING id, stage_name",
                            (rid, v["email"])).fetchone()
            if reg:
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                          (v["email"], f"registration:{rid}", "artist withdrew"))
                for s in sorted(staff):
                    notify(c, f"staff-withdrawn:{rid}:{s}", "staff_withdrawn", s, f"Withdrawn: {reg['stage_name']}",
                           "Artist withdrew", [f"{reg['stage_name']} withdrew their signup."],
                           ("Open staff view", f"{base_url}/staff"), rid)
        return RedirectResponse("/me", status_code=303)

    # ------------------------------------------------------------------ submissions (brief 05)
    def own_registration(c, request: Request, rid: str):
        v = _viewer(request)
        if not v or v["kind"] != "artist":
            return None
        if not re.fullmatch(r"[0-9a-f-]{36}", rid or ""):
            return None
        return c.execute("SELECT r.*, e.title, e.slug, e.starts_at, e.recordings_due FROM event_registration r "
                         "JOIN event e ON e.id = r.event_id WHERE r.id = %s AND lower(r.email) = lower(%s) "
                         "AND (NOT r.staff_coordinated OR r.verified_at IS NOT NULL)",
                         (rid, v["email"])).fetchone()

    def staff_file_viewer(request):
        v = staff_viewer(request)
        if not v:
            return None
        return v if set(app.state.staff_nav(v["email"])["roles"]) & {"director", "programming"} else None

    def submission_registration(c, request, rid):
        if request.url.path.startswith("/staff/"):
            if not staff_file_viewer(request) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", rid):
                return None
            return c.execute("SELECT r.*, e.title, e.slug, e.starts_at, e.recordings_due FROM event_registration r "
                             "JOIN event e ON e.id=r.event_id WHERE r.id=%s", (rid,)).fetchone()
        return own_registration(c, request, rid)

    def latest_submissions(c, rid) -> dict:
        rows = c.execute("SELECT DISTINCT ON (kind) * FROM upload WHERE registration_id = %s "
                         "AND status = 'received' ORDER BY kind, version DESC", (rid,)).fetchall()
        return {r["kind"]: r for r in rows}

    def json_csrf_ok(request: Request) -> bool:
        return csrf_ok(request, request.headers.get("x-csrf", ""))

    @app.get("/staff/registrations/{rid}/submit")
    @app.get("/me/registrations/{rid}/submit")
    def submit_page(request: Request, rid: str, saved: str = ""):
        assisted = request.url.path.startswith("/staff/")
        with db() as c:
            reg = submission_registration(c, request, rid)
            if not reg:
                return RedirectResponse("/login", status_code=303)
            subs = latest_submissions(c, rid)
            from .reference import MUSIC_RECORDED, VJ_PREP, clock, made_for_view, pairs_for_musician, reference_view
            collab_ctx = {"ref": reference_view(c, reg) if reg["format"] in VJ_PREP and not assisted else [],
                          "share_vjs": pairs_for_musician(c, reg["id"]) if reg["format"] in MUSIC_RECORDED else [],
                          "made_for": made_for_view(c, subs.get("recording")) if reg["format"] == "vj_recorded" else None,
                          "clock": clock, "music_recorded": MUSIC_RECORDED}
        return render(request, "submit.html", reg=reg, subs=subs, formats=FORMATS, saved=saved, **collab_ctx,
                      storage_ready=storage is not None, chunk=CHUNK,
                      types={k: sorted(allowed_types(k, reg["format"])) for k in ("recording", "artwork")},
                      max_bytes=MAX_BYTES, open_for_files=reg["status"] in SUBMIT_STATUSES,
                      assisted=assisted, upload_prefix="/staff" if assisted else "/me",
                      upload_session_scope=_hash(staff_file_viewer(request)["email"]).hex()[:16] if assisted else "artist")

    from .reference import add_reference_routes
    add_reference_routes(app, SimpleNamespace(db=db, csrf_ok=csrf_ok, own_registration=own_registration, storage=storage,
                                              latest_submissions=latest_submissions))

    @app.post("/staff/registrations/{rid}/uploads")
    @app.post("/me/registrations/{rid}/uploads")
    async def start_upload(request: Request, rid: str):
        if not json_csrf_ok(request):
            return JSONResponse({"error": "Your session expired. Reload the page."}, 403)
        if storage is None:
            return JSONResponse({"error": "Uploads are not available yet."}, 503)
        try:
            body = await request.json()
            kind, filename, size = body["kind"], str(body["filename"])[:200], int(body["size"])
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"error": "Bad request."}, 400)
        assisted = request.url.path.startswith("/staff/")
        actor = staff_file_viewer(request) if assisted else None
        with db() as c, c.transaction():
            reg = submission_registration(c, request, rid)
            if not reg or (assisted and not actor):
                return JSONResponse({"error": "Sign in again."}, 403)
            locked = c.execute("SELECT status FROM event_registration WHERE id=%s FOR UPDATE",(rid,)).fetchone()
            if not locked or locked["status"] not in SUBMIT_STATUSES:
                return JSONResponse({"error": "This signup is not open for files."}, 409)
            if not isinstance(kind,str) or kind not in MAX_BYTES or not filename:
                return JSONResponse({"error": "Bad request."}, 400)
            types = allowed_types(kind, reg["format"])
            ext = Path(filename).suffix.lower()
            if ext not in types:
                return JSONResponse({"error": "Use " + ", ".join(sorted(t.lstrip('.').upper() for t in types)) + "."}, 422)
            if not 0 < size <= MAX_BYTES[kind]:
                return JSONResponse({"error": f"Files up to {fmt_bytes(MAX_BYTES[kind])}."}, 422)
            rights = {k: body.get(k) is True for k in ("rights_live", "rights_archive", "rights_publish")}
            evidence = provenance = destinations = None
            if assisted:
                evidence = str(body.get("permission_evidence") or "").strip()
                provenance = str(body.get("asset_provenance") or "").strip()
                destinations = str(body.get("destination_scope") or "").strip()
                if not (8 <= len(evidence) <= 2000 and 3 <= len(provenance) <= 500 and 2 <= len(destinations) <= 500
                        and body.get("staff_attestation") is True and rights["rights_live"]):
                    return JSONResponse({"error": "Record actual contributor permission, provenance and permitted destinations before uploading."}, 422)
            if kind == "recording" and not rights["rights_live"]:
                return JSONResponse({"error": "Please confirm you have the rights to share this recording."}, 422)
            if not limiter.allow(f"upload:{rid}", 20, 3600):
                return JSONResponse({"error": "Too many uploads in a short time. Try again later."}, 429)
            version = c.execute("SELECT coalesce(max(version), 0) + 1 AS v FROM upload "
                                "WHERE registration_id = %s AND kind = %s", (rid, kind)).fetchone()["v"]
            sid = c.execute("SELECT gen_random_uuid() AS id").fetchone()["id"]
            name = f"events/{reg['slug']}/{rid}/{kind}-v{version}-{str(sid)[:8]}{ext}"
            try:
                url = storage.start_upload(name, types[ext], size, {"registration": rid, "kind": kind,
                                                                    "version": str(version)})
            except (StorageError, OSError) as e:
                return JSONResponse({"error": "Storage is not reachable right now; try again shortly.",
                                     "detail": str(e)[:200]}, 502)
            c.execute("INSERT INTO upload (id, registration_id, kind, version, object_name, filename, content_type, "
                      "size_bytes, rights_live, rights_archive, rights_publish, rights_declared_at, "
                      "staff_uploaded_by, permission_evidence, asset_provenance, destination_scope) "
                      "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, CASE WHEN %s THEN now() END,%s,%s,%s,%s)",
                      (sid, rid, kind, version, name, filename, types[ext], size, rights["rights_live"],
                       rights["rights_archive"], rights["rights_publish"], kind == "recording" and not assisted,
                       actor["email"] if actor else None, evidence, provenance, destinations))
            if assisted:
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                          (actor["email"], f"registration:{rid}", f"staff began {kind} upload v{version}; permission recorded"))
        return JSONResponse({"id": str(sid), "url": url, "chunk": CHUNK})

    @app.post("/staff/uploads/{sid}/complete")
    @app.post("/me/uploads/{sid}/complete")
    def complete_upload(request: Request, sid: str):
        if not json_csrf_ok(request):
            return JSONResponse({"error": "Your session expired. Reload the page."}, 403)
        assisted = request.url.path.startswith("/staff/")
        v = staff_file_viewer(request) if assisted else _viewer(request)
        if not v or (not assisted and v["kind"] != "artist") or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", sid):
            return JSONResponse({"error": "Sign in again."}, 403)
        if storage is None:
            return JSONResponse({"error": "Uploads are not available yet."}, 503)
        with db() as c, c.transaction():
            owner = c.execute("SELECT r.id,r.status FROM event_registration r JOIN upload u ON u.registration_id=r.id "
                              "WHERE u.id=%s AND " + ("u.staff_uploaded_by=%s" if assisted else "lower(r.email)=lower(%s) AND (NOT r.staff_coordinated OR r.verified_at IS NOT NULL) AND u.staff_uploaded_by IS NULL") +
                              " FOR UPDATE OF r", (sid,v["email"])).fetchone()
            if not owner:
                return JSONResponse({"error": "Not found."}, 404)
            sub = c.execute("SELECT s.*, r.stage_name, r.email, r.id AS rid, e.title FROM upload s "
                            "JOIN event_registration r ON r.id = s.registration_id JOIN event e ON e.id = r.event_id "
                            "WHERE s.id=%s FOR UPDATE OF s", (sid,)).fetchone()
            if sub["status"] == "received":
                return JSONResponse({"ok": True})
            if sub["status"] != "uploading" or owner["status"] not in SUBMIT_STATUSES:
                return JSONResponse({"error": "This upload is no longer open."},409)
            if c.execute("SELECT 1 FROM upload WHERE registration_id=%s AND kind=%s AND version>%s AND status='received'",
                         (sub["rid"],sub["kind"],sub["version"])).fetchone():
                c.execute("UPDATE upload SET status='failed' WHERE id=%s",(sid,))
                return JSONResponse({"error": "A newer version has arrived."},409)
            try:
                st = storage.stat(sub["object_name"])
            except (StorageError, OSError):
                return JSONResponse({"error": "Could not check the upload; try again."}, 502)
            if st is None:
                return JSONResponse({"error": "The upload has not finished."}, 409)
            if st["size"] != sub["size_bytes"]:
                c.execute("UPDATE upload SET status = 'failed' WHERE id = %s", (sid,))
                return JSONResponse({"error": "The file arrived incomplete. Please upload it again."}, 422)
            c.execute("UPDATE upload SET status = 'superseded' WHERE registration_id = %s AND kind = %s "
                      "AND status = 'received' AND id <> %s", (sub["rid"], sub["kind"], sid))
            c.execute("UPDATE upload SET status = 'received', md5 = %s, crc32c = %s, completed_at = now() "
                      "WHERE id = %s", (st.get("md5"), st.get("crc32c"), sid))
            what = "recording" if sub["kind"] == "recording" else "artwork"
            c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                      (v["email"] if assisted else sub["email"], f"registration:{sub['rid']}",
                       f"staff completed {what} upload v{sub['version']}" if assisted else f"artist sent {what} v{sub['version']}"))
        with db() as c:
            notify(c, f"received:{sid}", "submission_receipt", sub["email"], f"We've got your {what}",
                   f"Your {what} arrived",
                   [f"Thanks, {sub['stage_name']}. We've received {sub['filename']} ({fmt_bytes(sub['size_bytes'])}) "
                    f"for {sub['title']}.",
                    "We'll check it and let you know if anything needs changing. You can replace it from your page "
                    "at any time before the show."],
                   ("Your CLUB66 page", f"{base_url}/me"), sub["rid"])
            for s_ in sorted(staff):
                notify(c, f"staff-received:{sid}:{s_}", "staff_submission", s_,
                       f"New {what}: {sub['stage_name']} (v{sub['version']})", f"New {what} to review",
                       [f"{'Staff uploaded for ' if assisted else ''}{sub['stage_name']}{': ' if assisted else ' sent '}{sub['filename']} ({fmt_bytes(sub['size_bytes'])}), version "
                        f"{sub['version']}, for {sub['title']}.",
                        "It needs technical and rights approval before it can air."],
                       ("Review", f"{base_url}/staff"), sub["rid"])
        return JSONResponse({"ok": True})

    @app.post("/staff/registrations/{rid}/tracklist")
    @app.post("/me/registrations/{rid}/tracklist")
    def save_tracklist(request: Request, rid: str, csrf: str = Form(""), tracklist: str = Form("")):
        assisted = request.url.path.startswith("/staff/")
        prefix = "/staff" if assisted else "/me"
        actor = staff_file_viewer(request) if assisted else None
        if not csrf_ok(request, csrf):
            return RedirectResponse(f"{prefix}/registrations/{rid}/submit", status_code=303)
        text = tracklist.strip()[:20000]
        rows, bad = parse_tracklist(text)
        with db() as c, c.transaction():
            reg = submission_registration(c, request, rid)
            if not reg:
                return RedirectResponse("/login", status_code=303)
            if assisted and (not actor or reg["status"] not in SUBMIT_STATUSES):
                return RedirectResponse(f"{prefix}/registrations/{rid}/submit",status_code=303)
            c.execute("UPDATE event_registration SET tracklist_text = %s, tracklist = %s, tracklist_updated_at = now() "
                      "WHERE id = %s", (text or None, Jsonb(rows) if text else None, rid))
            c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                      (actor["email"] if assisted else reg["email"], f"registration:{rid}",
                       "staff updated tracklist" if assisted else "artist updated tracklist"))
        return RedirectResponse(f"{prefix}/registrations/{rid}/submit?saved=tracklist" + ("-partial" if bad else ""),
                                status_code=303)

    @app.post("/staff/uploads/{sid}/cancel")
    def staff_cancel_upload(request: Request, sid: str):
        v = staff_file_viewer(request)
        if not v or not json_csrf_ok(request) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",sid):
            return JSONResponse({"error":"Sign in again."},403)
        with db() as c,c.transaction():
            sub=c.execute("UPDATE upload SET status='failed' WHERE id=%s AND status='uploading' AND staff_uploaded_by=%s "
                          "RETURNING registration_id",(sid,v["email"])).fetchone()
            if not sub:
                return JSONResponse({"error":"Upload is not open."},409)
            c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                      (v["email"],f"registration:{sub['registration_id']}","staff cancelled incomplete upload"))
        return JSONResponse({"ok":True})

    @app.post("/me/uploads/{sid}/cancel")
    def artist_cancel_upload(request: Request, sid: str):
        """An artist stops their own upload while it is in progress (round-7 review: files of up to 4 GB, and only staff
        could cancel). The current file, if any, is untouched."""
        v = _viewer(request)
        if not v or v["kind"] != "artist" or not json_csrf_ok(request) or \
                not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", sid):
            return JSONResponse({"error": "Sign in again."}, 403)
        with db() as c, c.transaction():
            sub = c.execute("UPDATE upload u SET status = 'failed' FROM event_registration r WHERE u.id = %s AND u.status = 'uploading' "
                            "AND u.staff_uploaded_by IS NULL AND r.id = u.registration_id AND lower(r.email) = lower(%s) "
                            "RETURNING u.registration_id", (sid, v["email"])).fetchone()
            if not sub:
                return JSONResponse({"error": "Upload is not open."}, 409)
        return JSONResponse({"ok": True})

    # ------------------------------------------------------------------ automatic checks (brief 05)
    def run_pending_checks(limit: int = 5) -> int:
        """Check uploads that arrived and have not been checked yet. Returns how many were checked."""
        from .checks import check
        if storage is None:
            return 0
        done = 0
        with db() as c:
            todo = c.execute("SELECT u.*, r.requested_minutes, r.stage_name, r.email, r.id AS rid, r.format, e.title FROM upload u "
                             "JOIN event_registration r ON r.id = u.registration_id JOIN event e ON e.id = r.event_id "
                             "WHERE u.status = 'received' AND u.check_status IS NULL ORDER BY u.completed_at LIMIT %s",
                             (limit,)).fetchall()
        for u in todo:
            try:
                src, token = storage.reader(u["object_name"])
                res = check(u["kind"], src, token, u["requested_minutes"] if u["kind"] == "recording" else None,
                            picture_only=u["kind"] == "recording" and u["format"] in VJ_FORMATS)
            except Exception as e:                      # recorded and shown; staff can still listen and decide
                res = {"status": "error", "problems": [f"Automatic check could not run: {str(e)[:200]}"], "facts": {}}
            with db() as c:
                c.execute("UPDATE upload SET check_status = %s, check_problems = %s, check_facts = %s, checked_at = now() "
                          "WHERE id = %s", (res["status"], Jsonb(res["problems"]), Jsonb(res["facts"]), u["id"]))
                what = "recording" if u["kind"] == "recording" else "artwork"
                if res["status"] in ("warn", "fail"):
                    notify(c, f"check:{u['id']}", "upload_check", u["email"],
                           f"About your {what} for {u['title']}", f"We checked your {what}",
                           [f"Thanks, {u['stage_name']}. Our automatic check of {u['filename']} found:",
                            *[f"• {p}" for p in res["problems"]],
                            ("Please upload a new version from your page." if res["status"] == "fail" else
                             "If any of this is intentional, there's nothing to do. Otherwise you can upload a new "
                             "version from your page before the deadline.")],
                           ("Your CLUB66 page", f"{base_url}/me"), u["rid"])
                for s_ in sorted(staff):
                    if res["status"] != "ok":
                        notify(c, f"staff-check:{u['id']}:{s_}", "staff_upload_check", s_,
                               f"Check {res['status']}: {u['stage_name']} {what} v{u['version']}",
                               f"Automatic check: {res['status']}", [f"{u['stage_name']}, {u['filename']}:",
                                                                     *[f"• {p}" for p in res["problems"]]],
                               ("Review", f"{base_url}/staff"), u["rid"])
            done += 1
        return done

    app.state.templates = app_env
    app.state.run_checks = run_pending_checks
    def run_housekeeping() -> dict:
        with db() as c:
            r = housekeeping(c)
        r["rate_limit_keys"] = limiter.prune()
        return r
    app.state.housekeeping = run_housekeeping
    if housekeeping_interval_s:
        @app.on_event("startup")
        def _start_housekeeping():
            def loop():
                while True:
                    try:
                        app.state.housekeeping()
                    except Exception as e:        # keep the portal serving whatever happens here
                        print(f"housekeeping: {e}", flush=True)
                    time.sleep(housekeeping_interval_s)
            threading.Thread(target=loop, daemon=True, name="housekeeping").start()
    if check_interval_s and storage is not None:
        @app.on_event("startup")
        def _start_checker():
            def loop():
                while True:
                    try:
                        if run_pending_checks() == 0:
                            time.sleep(check_interval_s)
                    except Exception as e:        # keep the portal serving whatever happens here
                        print(f"upload checks: {e}", flush=True)
                        time.sleep(check_interval_s)
            threading.Thread(target=loop, daemon=True, name="upload-checks").start()

    if storage is not None and storage.kind == "local":
        @app.put("/dev-upload/{tok}")
        async def dev_upload(request: Request, tok: str):
            status, headers = storage.receive(tok, request.headers.get("content-range", ""), await request.body())
            return Response(status_code=status, headers=headers)

        @app.get("/staff/dev-file/{name:path}")
        def dev_file(request: Request, name: str):
            if not staff_viewer(request):
                return RedirectResponse("/login?staff_login=true", status_code=303)
            p = storage.path(name)
            return Response(p.read_bytes(), media_type="application/octet-stream") if p.exists() else Response(status_code=404)

    # ------------------------------------------------------------------ live connections (spec 04)
    from types import SimpleNamespace
    from .live import CUES, INPUT_LABEL, INPUTS, LIVE_FORMATS, PROG as LIVE_PROG, add_live_routes, inputs_for
    add_live_routes(app, SimpleNamespace(
        db=db, render=render, csrf_ok=csrf_ok, viewer=_viewer, staff_viewer=lambda r: staff_viewer(r),
        notify=notify, base_url=base_url, staff=staff, link_token=link_token, engine_host=engine_host,
        passphrase=srt_passphrase, vjmon_url=vjmon_url, vjmon_secret=vjmon_secret))
    env.globals.update(live_formats=LIVE_FORMATS, inputs=INPUT_LABEL, cues=CUES, inputs_for=inputs_for,
                       monitor_on=bool(vjmon_url and vjmon_secret))

    # ------------------------------------------------------------------ programme timelines (VJ addendum 02)
    from .programme import add_programme_routes, order_panel
    add_programme_routes(app, SimpleNamespace(db=db, render=render, csrf_ok=csrf_ok, staff_viewer=lambda r: staff_viewer(r),
                                              notify=notify, base_url=base_url, telemetry=lambda: app.state.fresh_telemetry(),
                                              final_schedule_at=final_schedule_at))
    if reminder_interval_s:
        @app.on_event("startup")
        def _start_final_schedules():
            def loop():
                while True:
                    try:
                        app.state.send_final_schedules()
                    except Exception as e:        # keep the portal serving whatever happens here
                        print(f"final schedules: {e}", flush=True)
                    time.sleep(reminder_interval_s)
            threading.Thread(target=loop, daemon=True, name="final-schedules").start()

    # ------------------------------------------------------------------ Event Studio and public API (experience addendum)
    from .studio import add_studio_routes
    from .public import add_public_routes
    add_studio_routes(app, SimpleNamespace(db=db, render=render, csrf_ok=csrf_ok, staff_viewer=lambda r: staff_viewer(r)))

    def _public_telemetry():
        st = app.state.live
        t = app.state.fresh_telemetry()
        return (t, time.time() - st["at"]) if t else (None, None)
    add_public_routes(app, SimpleNamespace(db=db, limiter=limiter, client_ip=client_ip, telemetry=_public_telemetry,
                                           origins=set(public_origins), base_url=base_url))

    # ------------------------------------------------------------------ audience notifications (experience addendum 07)
    from .mail import message as mail_message
    from .subscribers import add_subscriber_routes
    add_subscriber_routes(app, SimpleNamespace(
        db=db, render=render, csrf_ok=csrf_ok, staff_viewer=lambda r: staff_viewer(r), mailer=mailer, message=mail_message,
        base_url=base_url, secret=link_token or secrets.token_hex(32), limiter=limiter, client_ip=client_ip,
        origins=set(public_origins), interval_s=reminder_interval_s))

    # ------------------------------------------------------------------ partner marks (Partner Marks addendum; default OFF)
    from .partners import add_partner_routes
    add_partner_routes(app, SimpleNamespace(
        db=db, render=render, csrf_ok=csrf_ok, staff_viewer=lambda r: staff_viewer(r),
        directors={d.strip().lower() for d in director_emails if d.strip()}, base_url=base_url, limiter=limiter,
        client_ip=client_ip, station_state=lambda: app.state.public_state(), origins=set(public_origins)))

    # ------------------------------------------------------------------ acquired-visuals review (Remote Visual Sources 06)
    from .visual_review import add_visual_review_routes
    add_visual_review_routes(app, SimpleNamespace(db=db, render=render, csrf_ok=csrf_ok, staff_viewer=lambda r: staff_viewer(r),
                                                  telemetry=lambda: app.state.fresh_telemetry()))

    # ------------------------------------------------------------------ staff operations: roles, Today, tracker, palette
    from .staff_ops import add_staff_ops_routes
    add_staff_ops_routes(app, SimpleNamespace(
        db=db, render=render, csrf_ok=csrf_ok, staff_viewer=lambda r: staff_viewer(r), staff=staff,
        directors={d.strip().lower() for d in director_emails if d.strip()}, telemetry=lambda: app.state.fresh_telemetry(),
        final_schedule_at=final_schedule_at))

    # ------------------------------------------------------------------ staff resources (replaces the crew page's links)
    @app.get("/staff/resources")
    def staff_resources_page(request: Request):
        """The crew links (Drive uploads, Notion wiki, Are.na, shop admin) behind real staff sign-in. The
        addresses come from server configuration, not from public page source."""
        if not staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        return render(request, "resources.html", resources=[(l, u) for l, u in staff_resources if u.startswith("https://")])

    # ------------------------------------------------------------------ publishing (brief 08A)
    from .publishing import Mixcloud, add_publishing_routes
    mixcloud = Mixcloud(mixcloud_token, mixcloud_account, mixcloud_pro, mixcloud_api, mixcloud_max_per_artist)
    from .google_signin import add_google_routes
    add_google_routes(app, SimpleNamespace(db=db, render=render, base_url=base_url, staff=staff, start_session=start_session,
                                           confirm_signup=confirm_signup,
                                           secure_cookies=secure_cookies, client_id=google_client_id,
                                           client_secret=google_client_secret, **(google_hooks or {})))
    add_publishing_routes(app, SimpleNamespace(
        db=db, render=render, csrf_ok=csrf_ok, viewer=_viewer, staff_viewer=lambda r: staff_viewer(r), notify=notify,
        base_url=base_url, staff=staff, storage=storage, mixcloud=mixcloud, archive_sets=archive_sets))
    if publish_interval_s:
        @app.on_event("startup")
        def _start_publisher():
            def loop():
                while True:
                    try:
                        if app.state.run_publishing() == 0:
                            time.sleep(publish_interval_s)
                    except Exception as e:
                        print(f"publishing: {e}", flush=True)
                        time.sleep(publish_interval_s)
            threading.Thread(target=loop, daemon=True, name="publisher").start()

    # ------------------------------------------------------------------ staff
    def staff_viewer(request: Request):
        v = _viewer(request)
        return v if v and v["kind"] == "staff" and v["email"].lower() in staff else None

    QUEUES = [("review", "To review"), ("files", "Files to check"), ("live", "Live sets"), ("confirmed", "Confirmed"),
              ("waiting", "Waiting"), ("out", "Out"), ("all", "All")]

    def queues_of(r, files) -> set[str]:
        """Which staff task queues a registration is in (a row can be in several)."""
        q = {"all"}
        st = r["status"]
        if st == "registered":
            q.add("review")
        if st == "confirmed":
            q.add("confirmed")
            if r["format"] in LIVE_FORMATS:
                q.add("live")
        if st in ("waitlist", "pending_verification"):
            q.add("waiting")
        if st in ("declined", "withdrawn"):
            q.add("out")
        # To check: its sound check is waiting, or its rights are on a file that has not failed (round-17 review: a file
        # that failed and awaits a new version stayed in the queue for good while its rights were unreviewed).
        if any(f["technical_status"] == "pending" or (f["rights_status"] == "pending" and f["technical_status"] != "rejected") for f in files):
            q.add("files")
        return q

    @app.get("/staff")
    def staff_home(request: Request, event: str | None = None, view: str = "all", q: str = "", kind: str = "all",
                   owner: str = "all", sel: str | None = None):
        if not staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with db() as c:
            evs = c.execute("SELECT * FROM event ORDER BY starts_at DESC").fetchall()
            ev = next((e for e in evs if e["slug"] == event), evs[0] if evs else None)
            regs = c.execute(
                "SELECT r.*, " + LIVE_PROG + ", (SELECT string_agg(n.kind || ':' || n.status, ' ') FROM notification n "
                "WHERE n.registration_id = r.id AND n.status = 'failed') AS failed_mail, "
                "(SELECT string_agg(v.stage_name, ', ') FROM event_registration v WHERE v.nominated_by = r.id) AS vj_signed_up, "
                "(SELECT m.stage_name FROM event_registration m WHERE m.id = r.nominated_by) AS nominated_by_name "
                "FROM event_registration r WHERE r.event_id = %s ORDER BY "
                "array_position(ARRAY['confirmed','registered','waitlist','pending_verification','declined','withdrawn']::registration_status[], r.status), "
                "r.slot_starts_at NULLS LAST, r.created_at", (ev["id"],)).fetchall() if ev else []
            counts = collections.Counter(r["status"] for r in regs)
            subs = collections.defaultdict(list)
            if regs:
                for s_ in c.execute("SELECT * FROM upload WHERE registration_id = ANY(%s) AND status = 'received' "
                                    "ORDER BY kind DESC, version DESC", ([r["id"] for r in regs],)).fetchall():
                    subs[s_["registration_id"]].append(s_)
        me = staff_viewer(request)["email"].lower()
        member = {r["id"]: queues_of(r, subs.get(r["id"], [])) for r in regs}
        # Search and filters narrow the list; the queue counts stay those of the whole show.
        ql = q.strip().lower()[:80]

        def match(r):
            if ql and not any(ql in (r[k] or "").lower() for k in ("stage_name", "email", "city", "vj_name", "notes", "availability")) \
                    and not any(ql in g.lower() for g in r["genres"] or []):
                return False
            if kind == "music" and r["format"] in VJ_FORMATS or kind == "vj" and r["format"] not in VJ_FORMATS:
                return False
            if owner == "me" and r["owner_email"] != me or owner == "none" and r["owner_email"]:
                return False
            return True
        filtered = [r for r in regs if match(r)]
        qcount = {k: sum(1 for r in regs if k in member[r["id"]]) for k, _ in QUEUES}   # the whole show (round-13 review: a search showed "0 to review")
        view = view if view in dict(QUEUES) else "all"
        if "view" not in request.query_params and not sel and not q.strip() and qcount.get("review"):
            view = "review"          # triage first: signups waiting for a decision (staff UX review, 20 Dec)
        shown = [r for r in filtered if view in member[r["id"]]]
        chosen = next((r for r in regs if str(r["id"]) == sel), None) if sel else None
        after = request.query_params.get("after", "")
        if not chosen and after:                 # just decided: the next signup in this queue, not the one decided
            ids = [str(r["id"]) for r in shown]
            rest = shown[ids.index(after) + 1:] if after in ids else [r for r in shown if str(r["id"]) != after]
            chosen = rest[0] if rest else None
        detail = chosen or (shown[0] if shown and not after else None)
        live = {r["id"]: app.state.live_status(r) for r in ([detail] if detail else []) + shown
                if r["format"] in LIVE_FORMATS and r["ingest_input"]}
        activity, people, placement = [], [], None
        with db() as c:
            if detail:
                activity = c.execute("SELECT at, actor, what FROM staff_activity WHERE subject = %s ORDER BY at DESC LIMIT 12",
                                     (f"registration:{detail['id']}",)).fetchall()
                activity += [{"at": n["created_at"], "actor": "email", "what": f"{n['kind'].replace('_', ' ')} email {n['status']}"}
                             for n in c.execute("SELECT kind, status, created_at FROM notification WHERE registration_id = %s "
                                                "ORDER BY created_at DESC LIMIT 8", (detail["id"],)).fetchall()]
                activity.sort(key=lambda a: a["at"], reverse=True)
            names = {r["email"]: r["name"] for r in c.execute("SELECT email, name FROM staff_member").fetchall()}
            people = [{"email": e, "name": names.get(e) or e.split("@")[0]} for e in sorted(staff)]
            suggest = None
            collab = None                   # Mode C on the Files tab: what a VJ's video was made for; who a mix is shared with
            if detail:
                from .reference import MUSIC_RECORDED, made_for_view, pairs_for_musician
                if detail["format"] == "vj_recorded":
                    up = latest_submissions(c, detail["id"]).get("recording")
                    collab = {"made_for": made_for_view(c, up)} if up else None
                elif detail["format"] in MUSIC_RECORDED:
                    collab = {"shared_at": detail.get("reference_ok_at"), "vjs": [p["stage_name"] for p in pairs_for_musician(c, detail["id"])]}
                from .programme import confirmation_view, first_free
                placement = confirmation_view(c, detail)
                if detail["status"] in ("registered", "waitlist") and ev:
                    suggest = first_free(c, detail, ev["starts_at"], detail["requested_minutes"] or 60)
            # Running order panel: the show's music artists in order, to drag and preview (programme.order_plan).
            ro = order_panel(c, ev, request.query_params, app.state.staff_nav(me)["roles"]) if ev else None
        keep = {"event": ev["slug"] if ev else "", "view": view, "q": q.strip(), "kind": kind, "owner": owner}
        from .live import CUE_ORDER
        return render(request, "staff.html", ev=ev, evs=evs, regs=shown, formats=FORMATS, counts=counts, subs=subs, live=live,
                      cue_order=CUE_ORDER,
                      queues=QUEUES, qcount=qcount, view=view, q=q.strip(), kind=kind, owner=owner, keep=keep,
                      detail=detail, explicit=bool(chosen), activity=activity, people=people, me=me, collab=collab,
                      filtered=len(filtered) != len(regs), matched=len(filtered),
                      done=(request.query_params.get("done") or "") + (" · This queue is clear." if after and not detail else "") or None,
                      error=request.query_params.get("error"), ro=ro, placement=placement, durations=DURATIONS,
                      suggest=suggest, refused=request.query_params.get("refused"),
                      staff_url=storage.staff_url if storage else (lambda n: "#"))


    def staff_registration_back(reg, done: str):
        return RedirectResponse("/staff?" + urlencode({"event": reg["slug"], "sel": str(reg["id"]), "done": done}), status_code=303)

    def staff_send_verification(c, reg, actor: str) -> str:
        if not reg["email"]:
            return "Add the artist's email before sending an invitation."
        if reg["verified_at"] or not (reg["status"] == "pending_verification" or
                (reg["staff_coordinated"] and reg["status"] in SUBMIT_STATUSES)):
            return "Email is already confirmed or registration is no longer pending."
        if not limiter.allow(f"staff-verify:{reg['id']}", 1, 300):
            return "A verification invitation was recently attempted. Try again in five minutes."
        tok = new_token(c, "verify", reg["email"], reg["id"])
        sent = notify(c, f"staff-verify:{reg['id']}:{tok[:16]}", "verify", reg["email"],
                      f"Confirm your {reg['title']} signup", "Confirm your email",
                      [f"CLUB66 staff added your registration for {reg['title']}, {fmt_pt(reg['starts_at'])}.",
                       ("Confirm your email to access your staff-coordinated contribution." if reg["staff_coordinated"] else
                        "Confirm your email to complete your signup. This is not a booking yet."),
                       "The link works once and expires in 48 hours."],
                      ("Confirm my email", f"{base_url}/verify/{tok}"), reg["id"])
        c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)",
                  (actor, f"registration:{reg['id']}", "verification invitation sent" if sent else "verification invitation failed"))
        return "Verification invitation sent." if sent else "Verification invitation failed; check email status."


    def format_choices(c, reg) -> dict:
        """Formats staff may switch this entry to: the same kind of contribution (music stays music, a VJ entry stays
        a VJ entry: their rights and inputs differ) among the formats the event takes, plus the current one."""
        ev = c.execute("SELECT registration_formats FROM event WHERE id=%s", (reg["event_id"],)).fetchone()
        allowed = (ev and ev["registration_formats"]) or list(FORMATS)
        family = VJ_FORMATS if reg["format"] in VJ_FORMATS else MUSIC_FORMATS
        return {k: v for k, v in FORMATS.items() if k in family and (k in allowed or k == reg["format"])}

    @app.get("/staff/registrations/{rid}/edit")
    def staff_edit_artist_page(request: Request,rid: str):
        if not staff_file_viewer(request) or not UUID_RE.fullmatch(rid):
            return RedirectResponse("/staff",status_code=303)
        with db() as c:
            reg=submission_registration(c,request,rid)
            if not reg:
                return RedirectResponse("/staff",status_code=303)
            choices=format_choices(c,reg)
        return render(request,"staff_edit_artist.html",reg=reg,durations=DURATIONS,errors=[],format_choices=choices)

    @app.post("/staff/registrations/{rid}/edit")
    def staff_edit_artist(request: Request,rid: str,csrf: str=Form(""),expected: str=Form(""),
                          stage_name: str=Form(""),city: str=Form(""),availability: str=Form(""),
                          staff_note: str=Form(""),requested_minutes: str=Form("60"),format: str=Form("")):
        v=staff_file_viewer(request)
        if not v or not csrf_ok(request,csrf) or not UUID_RE.fullmatch(rid):
            return RedirectResponse("/login?staff_login=true",status_code=303)
        values={"stage_name":stage_name.strip(),"city":city.strip(),"availability":availability.strip(),"staff_note":staff_note.strip()}
        with db() as c,c.transaction():
            reg=c.execute("SELECT r.*,e.slug,e.title FROM event_registration r JOIN event e ON e.id=r.event_id "
                          "WHERE r.id=%s FOR UPDATE OF r",(rid,)).fetchone()
            if not reg:
                return RedirectResponse("/staff",status_code=303)
            if reg["updated_at"].isoformat()!=expected:
                return staff_registration_back(reg,"Registration changed. Reopen edit form.")
            if reg["status"] in ("declined","withdrawn"):
                return staff_registration_back(reg,"Registration is closed. Return it to review before editing.")
            errors=[]
            if not 1<=len(values["stage_name"])<=80 or len(values["city"])>80 or len(values["availability"])>300 or len(values["staff_note"])>500:
                errors.append("Check name, city, availability and note limits.")
            try:
                minutes=int(requested_minutes)
            except ValueError:
                minutes=0
            if minutes!=reg["requested_minutes"] and (minutes not in DURATIONS or reg["status"]=="confirmed" or
                 c.execute("SELECT 1 FROM programme_slot WHERE registration_id=%s AND status='planned'",(rid,)).fetchone()):
                errors.append("Booked or scheduled contributions must be resized in Programme; otherwise choose an offered duration.")
            if values["stage_name"]!=reg["stage_name"] and c.execute("SELECT 1 FROM programme_slot WHERE registration_id=%s AND actual_start IS NOT NULL AND actual_end IS NULL",(rid,)).fetchone():
                errors.append("Do not rename an on-air contributor.")
            choices=format_choices(c,reg)
            new_format=format or reg["format"]          # a form without the field keeps the format
            if new_format not in choices:
                errors.append("Choose one of the formats offered here. Music and visual entries cannot be switched into "
                              "each other: add a new entry instead.")
            elif new_format!=reg["format"] and c.execute(
                    "SELECT 1 FROM programme_slot WHERE registration_id=%s AND (status='planned' OR "
                    "(actual_start IS NOT NULL AND actual_end IS NULL))",(rid,)).fetchone():
                errors.append("This contribution is in the running order. Take it out in Programme first, change the "
                              "format, then schedule it again.")
            if errors:
                return render(request,"staff_edit_artist.html",422,reg={**reg,**values,"format":new_format if new_format in choices else reg["format"]},
                              durations=DURATIONS,errors=errors,format_choices=choices)
            changed=[k for k,value in values.items() if (reg[k] or "")!=value]
            if minutes!=reg["requested_minutes"]:
                changed.append("requested_minutes")
            release=False
            if new_format!=reg["format"]:
                from .live import LIVE_FORMATS, inputs_for
                # A live connection belongs to a live format and its kind of input: release it if it no longer fits.
                release=bool(reg["ingest_input"]) and (new_format not in LIVE_FORMATS or reg["ingest_input"] not in inputs_for(new_format))
                changed.append(f"format {reg['format']} \u2192 {new_format}" + (" (live connection released)" if release else ""))
            if changed:
                try:
                    with c.transaction():
                        c.execute("UPDATE event_registration SET stage_name=%s,city=%s,availability=%s,staff_note=%s,requested_minutes=%s,format=%s,updated_at=now() WHERE id=%s",
                                  (values["stage_name"],values["city"] or None,values["availability"] or None,values["staff_note"] or None,minutes,new_format,rid))
                        if release:
                            c.execute("UPDATE event_registration SET ingest_input=NULL,test_until=NULL WHERE id=%s",(rid,))
                except psycopg.errors.UniqueViolation:
                    return render(request,"staff_edit_artist.html",422,reg={**reg,**values},durations=DURATIONS,
                                  errors=["That name already has an entry without email. Reconcile the two entries first."],format_choices=choices)
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                          (v["email"],f"registration:{rid}","staff edited: "+", ".join(changed)))
        return staff_registration_back(reg,"Artist details saved.")

    @app.get("/staff/add-artist")
    def staff_add_artist_page(request: Request, event: str):
        if not staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with db() as c:
            ev = event_by_slug(c, event)
        if not ev:
            return RedirectResponse("/staff", status_code=303)
        return render(request, "staff_add_artist.html", ev=ev, formats=offered_formats(ev),
                      durations=DURATIONS, form={"requested_minutes": str(ev["default_set_minutes"])}, errors=[])

    @app.post("/staff/add-artist")
    def staff_add_artist(request: Request, csrf: str = Form(""), event: str = Form(""),
                         stage_name: str = Form(""), email: str = Form(""), format: str = Form(""),
                         requested_minutes: str = Form("60"), city: str = Form(""),
                         availability: str = Form(""), staff_note: str = Form(""),
                         rights_ok: str = Form(""), invite: str = Form(""), staff_coordinated: str = Form("")):
        sv = staff_viewer(request)
        if not sv or not csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        form = dict(stage_name=stage_name.strip(), email=email.strip().lower(), format=format,
                    requested_minutes=requested_minutes, city=city.strip(), availability=availability.strip(),
                    staff_note=staff_note.strip(), rights_ok=rights_ok == "1", invite=invite == "1",
                    staff_coordinated=staff_coordinated == "1" or not email.strip())
        if form["staff_coordinated"] and not staff_file_viewer(request):
            return RedirectResponse("/staff?done=Programming+or+Director+role+required", status_code=303)
        with db() as c:
            ev = event_by_slug(c, event)
            if not ev:
                return RedirectResponse("/staff", status_code=303)
            formats = offered_formats(ev)
            errors = []
            if not 1 <= len(form["stage_name"]) <= 80:
                errors.append("Enter a stage name of up to 80 characters.")
            if form["email"] and (not EMAIL_RE.fullmatch(form["email"]) or len(form["email"]) > 254):
                errors.append("Enter a valid artist email address, or leave it blank for staff coordination.")
            if format not in formats:
                errors.append("Choose a contribution format offered for this event.")
            try:
                minutes = int(requested_minutes)
            except ValueError:
                minutes = 0
            if minutes not in DURATIONS:
                errors.append("Choose a set length.")
            if len(form["city"]) > 80 or len(form["availability"]) > 300 or len(form["staff_note"]) > 500:
                errors.append("Keep city, availability and staff notes within the indicated limits.")
            if format in VJ_FORMATS and not form["rights_ok"]:
                errors.append("For a VJ, record the artist's own imagery clearance before adding the registration.")
            if errors:
                return render(request, "staff_add_artist.html", 422, ev=ev, formats=formats,
                              durations=DURATIONS, form=form, errors=errors)
            # Staff may register someone after public signups close. Do not impersonate the artist
            # or overwrite an existing registration, and do not invent email verification.
            with c.transaction():
                prior = c.execute("SELECT a.id, max(r.verified_at) AS verified_at FROM artist a "
                                  "JOIN event_registration r ON r.artist_id = a.id "
                                  "WHERE lower(a.email) = %s AND lower(r.email) = %s AND r.verified_at IS NOT NULL "
                                  "GROUP BY a.id", (form["email"], form["email"])).fetchone()
                status = "registered" if prior or form["staff_coordinated"] else "pending_verification"
                reg = c.execute(
                    "INSERT INTO event_registration (event_id, artist_id, email, stage_name, city, format, requested_minutes, "
                    "availability, staff_note, owner_email, status, verified_at, visual_rights_ok_at, staff_coordinated) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN now() END,%s) "
                    "ON CONFLICT DO NOTHING RETURNING *",
                    (ev["id"], prior["id"] if prior else None, form["email"] or None, form["stage_name"], form["city"] or None,
                     format, minutes, form["availability"] or None, form["staff_note"] or None,
                     sv["email"].lower(), status, prior["verified_at"] if prior else None,
                     format in VJ_FORMATS and form["rights_ok"], form["staff_coordinated"])).fetchone()
                if not reg:
                    if form["email"]:
                        existing = c.execute("SELECT id FROM event_registration WHERE event_id = %s AND lower(email) = %s",
                                             (ev["id"], form["email"])).fetchone()
                    else:
                        existing = c.execute("SELECT id FROM event_registration WHERE event_id=%s AND email IS NULL "
                                             "AND lower(btrim(stage_name))=lower(btrim(%s))",
                                             (ev["id"], form["stage_name"])).fetchone()
                    if not existing:
                        return RedirectResponse("/staff?done=Entry+conflicted.+Reopen+signups", status_code=303)
                    return staff_registration_back({**existing, "slug": ev["slug"]},
                                                   "Already registered for this event. Existing details were not changed.")
                c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)",
                          (sv["email"], f"registration:{reg['id']}",
                           "staff-added registration; " + ("previously verified email" if prior else "email verification pending")
                           + ("; coordinated by staff" if form["staff_coordinated"] else "")
                           + ("; artist imagery clearance documented by staff" if format in VJ_FORMATS else "")))
            reg = {**reg, "slug": ev["slug"], "title": ev["title"], "starts_at": ev["starts_at"]}
            done = ("Artist added. Coordinated by staff." if form["staff_coordinated"] else
                    "Artist added. Ready for staff review." if prior else "Artist added. Email verification pending.")
            if not prior and form["invite"] and reg["email"]:
                done += " " + staff_send_verification(c, reg, sv["email"])
            return staff_registration_back(reg, done)

    @app.post("/staff/registrations/{rid}/attach-email")
    def staff_attach_email(request: Request, rid: str, csrf: str = Form(""), email: str = Form("")):
        sv = staff_file_viewer(request)
        if not sv or not csrf_ok(request, csrf) or not UUID_RE.fullmatch(rid):
            return RedirectResponse("/staff", status_code=303)
        email = email.strip().lower()
        with db() as c, c.transaction():
            reg = c.execute("SELECT r.*, e.slug FROM event_registration r JOIN event e ON e.id=r.event_id "
                            "WHERE r.id=%s FOR UPDATE OF r", (rid,)).fetchone()
            if not reg or not reg["staff_coordinated"]:
                return RedirectResponse("/staff", status_code=303)
            if reg["email"] or reg["verified_at"] or reg["status"] not in SUBMIT_STATUSES:
                return staff_registration_back(reg, "Email cannot be attached to this registration.")
            if not EMAIL_RE.fullmatch(email) or len(email)>254:
                return staff_registration_back(reg, "Enter the artist's real email address.")
            try:
                with c.transaction():
                    c.execute("UPDATE event_registration SET email=%s, updated_at=now() WHERE id=%s", (email,rid))
            except psycopg.errors.UniqueViolation:
                return staff_registration_back(reg, "That email already has a registration. No records changed.")
            c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                      (sv["email"],f"registration:{rid}","staff attached email; verification pending"))
        return staff_registration_back(reg, "Email added. Send a verification invitation when ready.")

    @app.post("/staff/registrations/{rid}/send-verification")
    def staff_invite_artist(request: Request, rid: str, csrf: str = Form("")):
        sv = staff_viewer(request)
        if not sv or not csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        if not UUID_RE.fullmatch(rid):
            return RedirectResponse("/staff", status_code=303)
        with db() as c:
            reg = c.execute("SELECT r.*, e.slug, e.title, e.starts_at FROM event_registration r "
                            "JOIN event e ON e.id = r.event_id WHERE r.id = %s", (rid,)).fetchone()
            if not reg:
                return RedirectResponse("/staff", status_code=303)
            if reg["format"] in VJ_FORMATS and not reg["visual_rights_ok_at"]:
                return staff_registration_back(reg, "Artist imagery clearance is required first.")
            return staff_registration_back(reg, staff_send_verification(c, reg, sv["email"]))

    @app.post("/staff/registrations/{rid}/invite-vj")
    def staff_invite_vj(request: Request, rid: str, csrf: str = Form("")):
        """Invite the VJ a musician nominated (addendum 06). The invitation is to sign up, nothing more:
        the VJ verifies their own email and is reviewed and confirmed like anyone else."""
        sv = staff_viewer(request)
        if not sv or not csrf_ok(request, csrf) or not UUID_RE.fullmatch(rid):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with db() as c:
            reg = c.execute("SELECT r.*, e.title, e.slug, e.starts_at FROM event_registration r JOIN event e ON e.id = r.event_id "
                            "WHERE r.id = %s AND r.visuals = 'own_vj' AND r.vj_email IS NOT NULL "
                            "AND r.status IN ('registered', 'confirmed', 'waitlist')", (rid,)).fetchone()
            if not reg:
                return RedirectResponse("/staff", status_code=303)
            c.execute("UPDATE event_registration SET vj_invited_at = now() WHERE id = %s", (rid,))
            hello = f"Hi {reg['vj_name']}," if reg["vj_name"] else "Hello,"
            notify(c, f"vj-invite:{rid}:{reg['vj_email'].lower()}:{int(time.time() // 86400)}", "vj_invite", reg["vj_email"],
                   f"{reg['stage_name']} would like you on visuals at {reg['title']}",
                   f"VJ for {reg['stage_name']} at {reg['title']}",
                   # Neither of them is booked by this (round-20 review: "is playing" for a musician still in review).
                   [hello, (f"{reg['stage_name']} is confirmed for {reg['title']} ({fmt_pt(reg['starts_at'])}) and asked for you on visuals."
                            if reg["status"] == "confirmed" else
                            f"{reg['stage_name']} has signed up for {reg['title']} ({fmt_pt(reg['starts_at'])}) and asked for you on "
                            "visuals. Their set isn't confirmed yet."),
                    "If you'd like to take part, sign up with this email address: it takes two minutes. Signing up isn't a "
                    "booking: we confirm your slot and how to connect by email. A live VJ feed is picture only; the music "
                    "comes from the artist.",
                    "If this isn't for you, ignore this email: nothing else will be sent."],
                   ("Sign up as a VJ", f"{base_url}/join/{reg['slug']}?as=vj&n={rid}"), rid)
        return RedirectResponse(f"/staff?event={reg['slug']}&sel={rid}&done=VJ+invited", status_code=303)

    @app.post("/staff/submissions/{sid}")
    def staff_review(request: Request, sid: str, csrf: str = Form(""), action: str = Form(""), note: str = Form("")):
        v = staff_viewer(request)
        if not v or not csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        field, _, verdict = action.partition(":")
        if field not in ("technical", "rights") or verdict not in ("approved", "rejected", "pending") \
                or not re.fullmatch(r"[0-9a-f-]{36}", sid):
            return RedirectResponse("/staff", status_code=303)
        with db() as c:
            if field=="rights" and verdict=="approved":
                origin=c.execute("SELECT staff_uploaded_by,permission_evidence,asset_provenance,destination_scope FROM upload WHERE id=%s",(sid,)).fetchone()
                if origin and origin["staff_uploaded_by"] and (origin["staff_uploaded_by"]==v["email"] or not all(origin[k] for k in ("permission_evidence","asset_provenance","destination_scope"))):
                    return RedirectResponse("/staff?done=Staff-assisted+rights+approval+requires+another+reviewer+and+recorded+permission",status_code=303)
            sub = c.execute(f"UPDATE upload SET {field}_status = %s, review_note = coalesce(nullif(%s, ''), review_note), "
                            "reviewed_by = %s, reviewed_at = now() WHERE id = %s AND status = 'received' "
                            "RETURNING registration_id", (verdict, note.strip()[:500], v["email"], sid)).fetchone()
            slug = c.execute("SELECT e.slug FROM event e JOIN event_registration r ON r.event_id = e.id WHERE r.id = %s",
                             (sub["registration_id"],)).fetchone()["slug"] if sub else ""
            if sub:
                c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)",
                          (v["email"], f"registration:{sub['registration_id']}", f"{'sound' if field == 'technical' else 'rights'} {verdict}"))
        return RedirectResponse(f"/staff?event={slug}&sel={sub['registration_id']}&done=Saved#files" if slug else "/staff", status_code=303)

    @app.post("/staff/registrations/{rid}")
    def staff_action(request: Request, rid: str, csrf: str = Form(""), action: str = Form(""),
                     slot: str = Form(""), staff_note: str = Form(""), minutes: str = Form(""), place: str = Form(""),
                     email_choice: str = Form(""), email: str = Form(""), view: str = Form(""), sure: str = Form("")):
        sv = staff_viewer(request)
        if not sv or not csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        from .programme import booking_clash, place_music_slot, say_times, withdraw_slots
        view = view if view in dict(QUEUES) else ""
        def refused(reg, why):
            return RedirectResponse("/staff?" + urlencode({"event": reg["slug"], "sel": rid, "refused": why,
                                                           **({"view": view} if view else {})}), status_code=303)
        may_schedule = bool(set(app.state.staff_nav(sv["email"])["roles"]) & {"director", "programming", "broadcast"})
        # The panel offers "Email the artist"; a form without that choice: a first confirmation is emailed, a move only
        # once the schedule is final (see final_schedule_at).
        send_email = email == "1" if email_choice == "1" else None
        with db() as c, c.transaction():
            reg = c.execute("SELECT r.*, e.title, e.slug, e.starts_at, e.recordings_due, e.reply_by FROM event_registration r "
                            "JOIN event e ON e.id = r.event_id WHERE r.id = %s FOR UPDATE OF r", (rid,)).fetchone()
            if not reg or reg["status"] == "pending_verification":
                return RedirectResponse("/staff", status_code=303)       # unverified signups cannot be booked
            is_move = reg["status"] == "confirmed"
            quiet_final_passed = lambda ev: datetime.now(timezone.utc) >= final_schedule_at(ev)
            quiet_move = is_move and datetime.now(timezone.utc) < final_schedule_at(reg)
            if send_email is None:
                send_email = not quiet_move
            note = staff_note.strip()[:500] or None
            now = datetime.now(timezone.utc)
            placed, clash = None, None
            # Round-7 review: Decline or Waitlist on a confirmed artist took their slot out of the running order in one
            # press, even while they were on air. On air: refused. Otherwise: one confirmation that says what goes.
            if action in ("waitlist", "decline", "registered") and reg["status"] == "confirmed":
                t = app.state.fresh_telemetry() if hasattr(app.state, "fresh_telemetry") else None
                oa = (t or {}).get("on_air") or {}
                if reg["ingest_input"] and not oa.get("stopped") and reg["ingest_input"] in (oa.get("video"), oa.get("audio")):
                    return refused(reg, f"{reg['stage_name']} is on air now: take them off air in Master Control first.")
                if sure != "1":
                    slots_ = c.execute("SELECT starts_at, ends_at FROM programme_slot WHERE registration_id = %s AND status = 'planned' "
                                       "ORDER BY starts_at", (rid,)).fetchall()
                    word = {"waitlist": "Waitlist", "decline": "Decline", "registered": "Back to review"}[action]
                    return render(request, "message.html", title=f"{word} {reg['stage_name']}?",
                                  lines=[f"{reg['stage_name']} is confirmed for {reg['title']}"
                                         + (": " + ", ".join(f"{fmt_pt(x['starts_at'])}–{x['ends_at'].astimezone(PT).strftime('%-I:%M %p')}" for x in slots_) if slots_ else "") + ".",
                                         ("Their slot comes out of the running order and their live input is freed. " if slots_ else "")
                                         + "Confirming them again later does not put the slot back: place it again on Programme.",
                                         f"{reg['stage_name']} is emailed that their slot is released."],
                                  post=(f"/staff/registrations/{rid}", f"{word}: yes"),
                                  hidden=[("action", action), ("sure", "1"), ("view", view), ("staff_note", staff_note)],
                                  links=[(f"/staff?event={reg['slug']}&sel={rid}" + (f"&view={view}" if view else ""), "No, go back")])
            if action in ("confirm", "place"):
                # Confirming (or moving) can also place the artist in the running order, in the same transaction:
                # if the slot cannot be placed, nothing is saved and nobody is emailed.
                try:
                    slot_at = (reg["slot_starts_at"] if action == "place" and not slot
                               else datetime.fromisoformat(slot).replace(tzinfo=PT))   # staff enter Pacific time
                    if slot_at is None:
                        raise ValueError
                except ValueError:
                    return RedirectResponse(f"/staff?event={reg['slug']}&sel={rid}&error=slot", status_code=303)
                length = int(minutes) if minutes.isdigit() else reg["requested_minutes"]
                if length not in DURATIONS and length != reg["requested_minutes"]:
                    return refused(reg, "Choose one of the offered set lengths.")
                # Every confirmation or placement, in the running order or not: never email a time someone else has.
                # Without an email (a placeholder time, to be arranged in the running order panel) it goes through,
                # and the overlap is named in the result.
                clash = booking_clash(c, reg, slot_at, length)
                if clash and (send_email or action == "place" or place == "1"):
                    return refused(reg, clash)
                if place == "1" or action == "place":
                    if not may_schedule:
                        return refused(reg, "Placing artists in the running order needs the Director, Programming or "
                                            "Broadcast role. Untick “Place in the running order” to confirm only.")
                    try:
                        with c.transaction():
                            placed = place_music_slot(c, reg, slot_at, length, sv["email"], note or "confirmed on the staff page", now)
                    except ValueError as exc:
                        return refused(reg, str(exc))
                    except psycopg.errors.ExclusionViolation:
                        return refused(reg, "That time overlaps another set in the running order. Nothing was saved.")
            if action == "place":
                pass
            elif action == "confirm":
                c.execute("UPDATE event_registration SET status='confirmed', slot_starts_at=%s, staff_note=coalesce(%s, staff_note), updated_at=now() "
                          "WHERE id=%s", (slot_at, note, rid))
                c.execute("UPDATE artist SET stage = 'confirmed' WHERE id = %s AND stage IN ('discovered','contacted','interested')",
                          (reg["artist_id"],))
                from .live import LIVE_FORMATS, PROG
                if reg["format"] in LIVE_FORMATS and not reg["ingest_input"] and hasattr(app.state, "assign_input"):
                    fresh = c.execute("SELECT r.*, " + PROG + "FROM event_registration r WHERE r.id = %s", (rid,)).fetchone()
                    app.state.assign_input(c, fresh)              # an input of their own, no staff step (Director, 20 Dec)
                vj = reg["format"] in VJ_FORMATS
                prep = (("Send your video" if vj else "Send your recording") + " by " + fmt_day_pt(reg["recordings_due"])
                        + " (end of day Pacific)."
                        if reg["format"] in RECORDED and reg["recordings_due"] else
                        "Your green room has your streaming settings: run your connection test there by "
                        + fmt_day_pt(reg["starts_at"] - timedelta(days=2)) + " (two days before the show)."
                        + (" Your feed is picture only; the music comes from the artist on air." if vj else ""))
                if is_move:                                   # a change, said as one, not a second "you're confirmed"
                    sent = send_email and notify(c, f"confirmed:{rid}:{slot_at.isoformat()}", "confirmed", reg["email"],
                           f"New time: {reg['title']}, {fmt_pt(slot_at)}", "Your time has changed",
                           [f"{reg['stage_name']}, your {'visuals' if vj else 'set'} for {reg['title']} is now "
                            f"{say_times(slot_at, slot_at + timedelta(minutes=length), reg.get('timezone'))}."],   # the length given (round 22)
                           ("Your CLUB66 page", f"{base_url}/me"), rid)
                else:
                    sent = send_email and notify(c, f"confirmed:{rid}:{slot_at.isoformat()}", "confirmed", reg["email"],
                           f"Confirmed: {reg['title']}, {fmt_pt(slot_at)}", "You're confirmed",
                           [f"{reg['stage_name']}, you're confirmed for {reg['title']}.",
                            f"Your {'visuals' if vj else 'set'}: {say_times(slot_at, slot_at + timedelta(minutes=length), reg.get('timezone'))}.",
                            prep, (f"Times can still change until {fmt_day_pt(final_schedule_at(reg))}, when we email your "
                                   "final schedule; your page always shows the current one." if not quiet_final_passed(reg)
                                   else "This is your final time. If it changes, we email you.")],
                           ("Your CLUB66 page", f"{base_url}/me"), rid)
            elif action in ("waitlist", "decline", "registered"):
                status = {"waitlist": "waitlist", "decline": "declined", "registered": "registered"}[action]
                had = c.execute("SELECT starts_at, ends_at FROM programme_slot WHERE registration_id = %s AND status = 'planned' "
                                "ORDER BY starts_at LIMIT 1", (rid,)).fetchone()   # its real end, for the email (round 22)
                try:
                    with c.transaction():
                        withdrawn = withdraw_slots(c, rid, sv["email"], f"artist {'waitlisted' if status == 'waitlist' else status}", now)
                except ValueError as exc:
                    return refused(reg, str(exc))
                if withdrawn:
                    placed = {"change": "withdrawn", "count": withdrawn}
                c.execute("UPDATE event_registration SET status=%s, slot_starts_at = CASE WHEN %s = 'registered' "
                          "THEN NULL ELSE slot_starts_at END, staff_note=coalesce(%s, staff_note), updated_at=now() WHERE id=%s",
                          (status, status, note, rid))
                # A booked artist whose booking ends is always told, whatever the date (round-21 review: they were never
                # told and kept preparing). Someone not yet confirmed is not emailed (said on Signups).
                if reg["status"] == "confirmed" and reg["slot_starts_at"]:
                    vj = reg["format"] in VJ_FORMATS
                    when = (say_times(had["starts_at"], had["ends_at"], reg.get("timezone")) if had else
                            say_times(reg["slot_starts_at"], reg["slot_starts_at"] + timedelta(minutes=reg["requested_minutes"]), reg.get("timezone")))
                    lane = "visuals" if vj else "set"
                    body = {"waitlist": [f"{reg['stage_name']}, your {lane} for {reg['title']} ({when}) is released: we can't fit it into "
                                         "this show after all.", "You're on the waitlist: if a slot opens, we email you."],
                            "declined": [f"{reg['stage_name']}, we're sorry: your {lane} for {reg['title']} ({when}) won't be part of this "
                                         "show after all, and the slot is released.", "Thank you for signing up. We hope to have you on a future show."],
                            "registered": [f"{reg['stage_name']}, your {lane} for {reg['title']} ({when}) is released while the show team "
                                           "reviews the line-up again.", "Nothing is booked for now: we email you once it's decided."]}[status]
                    notify(c, f"released:{rid}:{reg['slot_starts_at'].isoformat()}:{status}", "released", reg["email"],
                           f"Your slot at {reg['title']} is released", "Your slot is released", body,
                           ("Your CLUB66 page", f"{base_url}/me"), rid)
            what = {"confirm": (f"moved to {fmt_pt(slot_at)}" if is_move else f"confirmed for {fmt_pt(slot_at)}")
                               + ("" if send_email else " (not emailed: final schedule)" if quiet_move else " (staff chose no email)") if action == "confirm" else "",
                    "place": "placed in the running order" if action == "place" else "", "waitlist": "waitlisted",
                    "decline": "declined", "registered": "back to review"}.get(action)
            if what and placed:
                what += ("; running order: " + (f"{placed['change']} {fmt_pt(placed['start'])}, {(placed['end'] - placed['start']).seconds // 60} min, "
                                                f"plays {placed['source']}" if placed["change"] != "withdrawn"
                                                else f"{placed['count']} slot(s) taken out"))
            if what:
                c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)", (sv["email"], f"registration:{rid}", what))
        final_on = fmt_day_pt(final_schedule_at(reg))
        done = {"confirm": ("Confirmed — coordinated by staff; no email sent" if reg["staff_coordinated"] and not reg["verified_at"]
                            else f"Moved; not emailed now: their page shows it, and the final schedule email on {final_on} tells them"
                            if action == "confirm" and is_move and not send_email and quiet_move
                            else "Moved: email sent" if action == "confirm" and is_move and sent
                            else "Moved; no email sent, as you chose" if action == "confirm" and is_move and not send_email
                            else "Confirmed; no email sent, as you chose" if action == "confirm" and not send_email
                            else "Confirmed: email sent" if action == "confirm" and sent else "Confirmed; check email status"),
                "place": "Placed in the running order",
                "waitlist": "Waitlisted", "decline": "Declined", "registered": "Back to review"}.get(action, "")
        if placed and placed["change"] == "withdrawn":
            done += f". Taken out of the running order ({placed['count']} slot{'s' if placed['count'] > 1 else ''})"
        elif placed:
            done += (f". Running order: {fmt_pt(placed['start'])}, {(placed['end'] - placed['start']).seconds // 60} min, "
                     f"plays {placed['source']}" + (" (unchanged)" if placed["change"] == "unchanged" else ""))
        if clash and action == "confirm":
            done += ". Note: " + clash.split(". Choose")[0] + "; set the order before emailing anyone"
        # Back to the queue the decision was made from, on its next signup (round-7 review: the page fell back to All).
        if view:
            return RedirectResponse("/staff?" + urlencode({"event": reg["slug"], "view": view, "after": rid, "done": done}), status_code=303)
        return RedirectResponse("/staff?" + urlencode({"event": reg["slug"], "sel": rid, "done": done}), status_code=303)

    @app.get("/staff/export.csv")
    def staff_export(request: Request, event: str):
        if not staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with db() as c:
            rows = c.execute("SELECT r.stage_name, r.email, r.city, r.timezone, r.social_link, r.format, r.requested_minutes, "
                             "r.genres, r.visuals, r.vj_name, r.vj_email, r.reel_link, r.visual_tools, r.visual_rights_ok_at, "
                             "(SELECT m.stage_name FROM event_registration m WHERE m.id = r.nominated_by) AS nominated_by, "
                             "r.availability, r.notes, r.status, r.slot_starts_at, r.created_at, r.verified_at "
                             "FROM event_registration r JOIN event e ON e.id = r.event_id WHERE e.slug = %s "
                             "ORDER BY r.created_at", (event,)).fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["stage_name", "email", "city", "timezone", "social_link", "contribution", "requested_minutes",
                    "genres", "visuals", "nominated_vj", "nominated_vj_email", "reel_link", "visual_tools",
                    "imagery_cleared", "vj_nominated_by", "availability", "notes", "status", "slot_pacific", "signed_up_utc", "verified_utc"])
        for r in rows:
            w.writerow([csv_cell(v) for v in (
                r["stage_name"], r["email"], r["city"], r["timezone"], r["social_link"], r["format"],
                r["requested_minutes"], ", ".join(r["genres"]), r["visuals"], r["vj_name"], r["vj_email"],
                r["reel_link"], r["visual_tools"], "yes" if r["visual_rights_ok_at"] else "", r["nominated_by"],
                r["availability"], r["notes"], r["status"], fmt_pt(r["slot_starts_at"]),
                r["created_at"].isoformat(), r["verified_at"].isoformat() if r["verified_at"] else "")])
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="club66-signups-{event}.csv"'})

    # People who follow a broken or old link get a page in the site's own design with a way on; API clients keep JSON.
    from starlette.exceptions import HTTPException as StarletteHTTPException

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if "text/html" not in request.headers.get("accept", "") or request.url.path.startswith(("/public/", "/engine/")):
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))
        if exc.status_code == 404:
            title, lines = "Page not found", ["There's no page at this address. If you typed it, check the spelling; "
                                              "if you followed a link, it may be out of date."]
        elif exc.status_code == 405:
            title, lines = "Page not found", ["This address can't be opened directly."]
        else:
            title, lines = "Something went wrong", ["Please try again in a moment."]
        return render(request, "message.html", exc.status_code, title=title, lines=lines,
                      links=[("/join", "Sessions open for signup"), ("/me", "Your page"), ("https://club66.tv", "club66.tv")])

    return app


def app_from_env() -> FastAPI:
    from .mail import from_env
    return create_app(
        dsn=os.environ["SYNC_DATABASE_URL"],
        mailer=from_env(),
        base_url=os.environ.get("SYNC_BASE_URL", "https://sync.club66.tv"),
        staff_emails=os.environ.get("SYNC_STAFF_EMAILS", "").split(","),
        secure_cookies=os.environ.get("SYNC_INSECURE_COOKIES") != "1",
        storage=storage_from_env(),
        check_interval_s=float(os.environ.get("SYNC_CHECK_INTERVAL_S", "20")),
        link_token=os.environ.get("SYNC_LINK_TOKEN") or None,
        engine_host=os.environ.get("SYNC_ENGINE_HOST") or None,
        srt_passphrase=os.environ.get("SYNC_SRT_PASSPHRASE") or None,
        vjmon_url=os.environ.get("SYNC_VJ_MONITOR_URL") or None,             # e.g. https://monitor.club66.tv (MediaMTX)
        vjmon_secret=os.environ.get("SYNC_VJ_MONITOR_SECRET") or None,       # the engine's publish secret, shared
        mixcloud_token=os.environ.get("SYNC_MIXCLOUD_TOKEN") or None,
        mixcloud_account=os.environ.get("SYNC_MIXCLOUD_ACCOUNT") or None,
        mixcloud_pro=os.environ.get("SYNC_MIXCLOUD_PRO") == "1",
        archive_sets=(f"gs://{os.environ['SYNC_ARCHIVE_BUCKET']}/sets/" if os.environ.get("SYNC_ARCHIVE_BUCKET") else None),
        google_client_id=os.environ.get("SYNC_GOOGLE_CLIENT_ID") or None,
        google_client_secret=os.environ.get("SYNC_GOOGLE_CLIENT_SECRET") or None,
        mixcloud_max_per_artist=int(os.environ.get("SYNC_MIXCLOUD_MAX_PER_ARTIST") or 0),
        publish_interval_s=float(os.environ.get("SYNC_PUBLISH_INTERVAL_S", "30")),
        public_origins=tuple(o.strip() for o in os.environ.get("SYNC_PUBLIC_ORIGINS", "https://club66.tv,https://www.club66.tv").split(",") if o.strip()),
        reminder_interval_s=float(os.environ.get("SYNC_REMINDER_INTERVAL_S", "60")),
        # "Label|https://…;Label|https://…" (kept in the server's env file, never in the repository)
        staff_resources=tuple(tuple(x.split("|", 1)) for x in os.environ.get("SYNC_STAFF_RESOURCES", "").split(";") if "|" in x),
        # Who may approve partner campaigns and marks (the director); none set = nothing can be approved.
        director_emails=tuple(os.environ.get("SYNC_DIRECTOR_EMAILS", "").split(",")),
        housekeeping_interval_s=float(os.environ.get("SYNC_HOUSEKEEPING_S", "21600")),
        final_schedule_days=float(os.environ.get("SYNC_FINAL_SCHEDULE_DAYS") or 3),
        # The same number as the archive bucket's rule (infra/gcp/bootstrap.sh ARCHIVE_PROGRAMME_DAYS); unset = kept.
        archive_programme_days=int(os.environ["SYNC_ARCHIVE_PROGRAMME_DAYS"]) if os.environ.get("SYNC_ARCHIVE_PROGRAMME_DAYS", "").isdigit() else None,
    )


def storage_from_env():
    from .storage import GCSStorage, LocalStorage
    base = os.environ.get("SYNC_BASE_URL", "https://sync.club66.tv")
    if os.environ.get("SYNC_SUBMISSIONS_BUCKET"):
        return GCSStorage(os.environ["SYNC_SUBMISSIONS_BUCKET"], base)
    if os.environ.get("SYNC_LOCAL_STORAGE"):
        return LocalStorage(Path(os.environ["SYNC_LOCAL_STORAGE"]), base)
    return None
