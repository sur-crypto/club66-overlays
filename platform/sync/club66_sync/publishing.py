"""Destination publishing: Mixcloud (brief 08A), automated where possible, operator-assisted otherwise.

Every Mixcloud release starts from the same approved material and ends in the same delivery record:
- Automated: with an access token for the CLUB66 Mixcloud account (Secret Manager), the portal uploads
  through Mixcloud's API, streaming the file from private storage. Each delivery uploads at most once
  (unique per item; the destination's key is kept); transient failures retry with backoff; a permanent
  failure or exhausted retries hands the item to the operator path with the error shown. A release
  time uses Mixcloud's own scheduling on a Pro account, otherwise the portal holds the item until then.
- Operator-assisted: the portal prepares the package (audio, artwork, title, description, tags,
  tracklist with times) and a checklist; the operator uploads it on Mixcloud and pastes the link
  back; the portal checks it against Mixcloud's public API and records the delivery the same way.

Nothing is released without: the artist's own publish permission, staff sound and rights approval
(recordings) or the artist's live-set archive and publish permission (archived sets), and a
tracklist that meets Mixcloud's licensing rule. The artist sees one status and the link.
"""

from __future__ import annotations

import collections
import http.client
import json
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Form, Request
from fastapi.responses import JSONResponse, RedirectResponse
from psycopg.types.json import Jsonb
from zoneinfo import ZoneInfo


def recording_began(name: str) -> datetime | None:
    """When the archive recording a cut set came from began, from the cut tool's file name
    (programme-YYYYMMDD-HHMMSS-<nn>-<artist>.m4a, UTC: engine/club66_engine/archive.py, engine/tools/archive_cut.py)."""
    m = re.search(r"programme-(\d{8})-(\d{6})-\d+-", name.rsplit("/", 1)[-1])
    if not m:
        return None
    try:
        return datetime.strptime(m[1] + m[2], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


PT = ZoneInfo("America/Los_Angeles")

MAX_TAGS = 5
# Mixcloud's licensing rules change and differ by territory: nothing here is hard-coded as fact
# (development direction 07). A limit on tracks per artist is enforced only when configured
# (SYNC_MIXCLOUD_MAX_PER_ARTIST, after someone verifies Mixcloud's current terms); otherwise a run of
# tracks by one artist is shown as advice to check.
ADVISE_PER_ARTIST = 4
RETRIES = 5


class Permanent(Exception):
    pass


class Transient(Exception):
    pass


# Who agreed to keep and publish a set: a live artist answers in the green room; a recorded set's rights were declared
# with its upload. One reading for the archive page and the cutter's file (staff UX review, 20 Dec: the archive page
# showed recorded artists as "No" though their upload allowed it, and the cutter would have withheld their sets).
RECORDED = {"prerecorded_mix", "original_productions", "cleared_av_performance", "vj_recorded", "vj_collection"}   # as app.RECORDED
PERMISSION_SQL = ("SELECT r.id, r.stage_name, r.format, r.live_archive_ok, r.live_publish_ok, r.live_permissions_at, "
                  "u.rights_archive AS up_archive, u.rights_publish AS up_publish, u.rights_declared_at AS up_at "
                  "FROM event_registration r JOIN event e ON e.id = r.event_id "
                  "LEFT JOIN LATERAL (SELECT rights_archive, rights_publish, rights_declared_at FROM upload "
                  "WHERE registration_id = r.id AND kind = 'recording' AND status = 'received' AND rights_status <> 'rejected' "
                  "ORDER BY version DESC LIMIT 1) u ON true "
                  "WHERE e.slug = %s AND r.status = 'confirmed' ORDER BY r.slot_starts_at NULLS LAST, r.stage_name")


def permission(r) -> dict:
    if r["format"] in RECORDED:
        if r["up_at"] is None:
            return {"keep": False, "publish": False, "answered": None, "how": "recording not received yet: counts as No"}
        return {"keep": bool(r["up_archive"]), "publish": bool(r["up_publish"] and r["up_archive"]), "answered": r["up_at"],
                "how": "with their upload"}
    return {"keep": bool(r["live_archive_ok"]), "publish": bool(r["live_publish_ok"] and r["live_archive_ok"]),
            "answered": r["live_permissions_at"], "how": "in their green room" if r["live_permissions_at"] else "not answered, so not kept"}


def secs(at: str | None) -> int | None:
    if not at:
        return None
    parts = [int(p) for p in at.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def tracklist_problems(sections: list[dict], max_per_artist: int = 0) -> list[str]:
    """Blocking problems. With max_per_artist 0 the per-artist rule is advice only (see tracklist_advice)."""
    if not sections:
        return ["A tracklist is needed before release (expansion brief 08A)."]
    out = []
    counts = collections.Counter((s.get("artist") or "").strip().lower() for s in sections)
    for artist, n in counts.items():
        if artist and max_per_artist and n > max_per_artist:
            out.append(f"{n} tracks by {artist.title()}: the configured Mixcloud limit is {max_per_artist} by one artist per show.")
    if any(not (s.get("artist") and s.get("title")) for s in sections):
        out.append("Every track needs an artist and a title.")
    return out


def tracklist_advice(sections: list[dict], max_per_artist: int = 0) -> list[str]:
    """Things to check, not blockers: unverified licensing guidance and missing times."""
    out = []
    if not max_per_artist:
        counts = collections.Counter((s.get("artist") or "").strip().lower() for s in sections)
        for artist, n in counts.items():
            if artist and n > ADVISE_PER_ARTIST:
                out.append(f"{n} tracks by {artist.title()}: check Mixcloud's current licensing terms for tracks per artist "
                           "before release (no limit is configured).")
    times = [secs(s.get("at")) for s in sections]
    if any(t is None for t in times):
        out.append("Some tracks have no start time; Mixcloud shows them better with times.")
    elif times != sorted(times):
        out.append("Start times are not in order.")
    return out


class Mixcloud:
    """Minimal Mixcloud API client: streaming upload and public lookup."""

    def __init__(self, token: str | None, account: str | None, pro: bool = False,
                 api: str = "https://api.mixcloud.com", max_per_artist: int = 0):
        self.max_per_artist = max_per_artist
        self.token, self.account, self.pro = token, (account or "").strip("/").lower() or None, pro
        self.api = api.rstrip("/")

    @property
    def automated(self) -> bool:
        return bool(self.token)

    def lookup(self, url: str) -> dict:
        """Public data for a show URL; raises Permanent if it is not a show on our account."""
        m = re.fullmatch(r"https://(?:www\.)?mixcloud\.com/([^/\s]+)/([^/\s]+)/?", url.strip())
        if not m:
            raise Permanent("That is not a Mixcloud show link (https://www.mixcloud.com/<account>/<show>/).")
        user, slug = m.group(1).lower(), m.group(2)
        if self.account and user != self.account:
            raise Permanent(f"That show is on the {user} account, not {self.account}.")
        try:
            with urllib.request.urlopen(f"{self.api}/{user}/{slug}/", timeout=10) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise Permanent("Mixcloud doesn't know that show (yet). Check the link, or wait until it has finished processing.")
            raise Transient(f"Mixcloud lookup failed: HTTP {e.code}")
        except (urllib.error.URLError, OSError) as e:
            raise Transient(f"Mixcloud lookup failed: {e}")
        return {"key": data.get("key") or f"/{user}/{slug}/", "url": data.get("url") or url, "name": data.get("name")}

    def upload(self, fields: list[tuple[str, str]], audio: tuple, picture: tuple | None) -> dict:
        """fields: [(name, value)]; audio/picture: (filename, content_type, size, open_stream()). Streams the body."""
        boundary = "c66" + secrets.token_hex(16)
        parts: list = []
        for k, v in fields:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        files = [("mp3", audio)] + ([("picture", picture)] if picture else [])
        for name, (filename, ctype, size, opener) in files:
            head = (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                    f"Content-Type: {ctype}\r\n\r\n").encode()
            parts.append((head, size, opener))
        tail = f"--{boundary}--\r\n".encode()
        length = sum(len(p) if isinstance(p, bytes) else len(p[0]) + p[1] + 2 for p in parts) + len(tail)
        u = urllib.parse.urlsplit(f"{self.api}/upload/?access_token={urllib.parse.quote(self.token)}")
        conn = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.netloc, timeout=120)
        try:
            conn.putrequest("POST", f"{u.path}?{u.query}")
            conn.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
            conn.putheader("Content-Length", str(length))
            conn.putheader("User-Agent", "club66-sync")
            conn.endheaders()
            for p in parts:
                if isinstance(p, bytes):
                    conn.send(p)
                    continue
                head, size, opener = p
                conn.send(head)
                sent = 0
                with opener() as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        conn.send(chunk)
                        sent += len(chunk)
                if sent != size:
                    raise Transient(f"read {sent} of {size} bytes from storage")
                conn.send(b"\r\n")
            conn.send(tail)
            r = conn.getresponse()
            body = r.read()
        except (OSError, http.client.HTTPException) as e:
            raise Transient(f"upload interrupted: {e}")
        finally:
            conn.close()
        try:
            data = json.loads(body or b"{}")
        except ValueError:
            data = {}
        if r.status >= 500 or r.status == 429 or (data.get("error") or {}).get("type") == "RateLimitException":
            raise Transient(f"Mixcloud busy: HTTP {r.status}")
        if r.status >= 400 or not (data.get("result") or {}).get("success"):
            msg = (data.get("error") or {}).get("message") or (data.get("result") or {}).get("message") or body[:200]
            raise Permanent(f"Mixcloud refused the upload: {msg}")
        key = data["result"].get("key")
        return {"key": key, "url": f"https://www.mixcloud.com{key}" if key else None}


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def add_publishing_routes(app, h) -> None:
    """h: db, render, csrf_ok, viewer, staff_viewer, notify, base_url, staff, storage, mixcloud."""
    mc: Mixcloud = h.mixcloud

    def log_entry(c, did, what, who, **extra):
        c.execute("UPDATE delivery SET log = log || %s::jsonb, updated_at = now() WHERE id = %s",
                  (json.dumps([{"at": datetime.now(timezone.utc).isoformat(), "what": what, "who": who, **extra}]), did))

    def load(c, did):
        if not re.fullmatch(r"[0-9a-f-]{36}", did or ""):
            return None
        return c.execute(
            "SELECT d.*, r.stage_name, r.email, r.genres, r.tracklist, r.live_archive_ok, r.live_publish_ok, "
            "e.title AS event_title, e.slug, e.starts_at, (SELECT coalesce(max(s.ends_at), e.ends_at, e.starts_at + interval '4 hours') FROM programme_slot s WHERE s.registration_id = r.id AND s.status = 'planned') AS aired_at, "
            "u.object_name, u.filename, u.size_bytes, u.content_type, u.status AS upload_status, u.technical_status, "
            "u.rights_status, u.rights_publish, u.check_status, "
            "a.object_name AS art_object, a.filename AS art_filename, a.size_bytes AS art_size, a.content_type AS art_type "
            "FROM delivery d JOIN event_registration r ON r.id = d.registration_id JOIN event e ON e.id = r.event_id "
            "LEFT JOIN upload u ON u.id = d.upload_id LEFT JOIN upload a ON a.id = d.artwork_upload_id WHERE d.id = %s",
            (did,)).fetchone()

    def blockers(d) -> list[str]:
        out = []
        # Round-5 review: a recorded set could be released days before the show; the artist agreed to publishing
        # "after the show". Not before their set has aired, unless it is scheduled for after it.
        aired = d.get("aired_at")
        if aired and datetime.now(timezone.utc) < aired and not (d.get("publish_at") and d["publish_at"] >= aired):
            out.append("The set has not aired yet: the artist agreed to publishing after the show. Schedule it for after "
                       + aired.astimezone(PT).strftime("%a %-d %b, %-I:%M %p").replace(":00 ", " ") + " Pacific, or wait.")
        if d["source_kind"] == "upload":
            if d["upload_status"] != "received":
                out.append("The recording has been replaced or is not complete: start from the current version.")
            if d["technical_status"] != "approved":
                out.append("Sound is not approved yet.")
            if d["rights_status"] != "approved":
                out.append("Rights are not approved yet.")
            if not d["rights_publish"]:
                out.append("The artist has not given permission to publish this recording.")
            if d["check_status"] == "fail":
                out.append("The automatic check failed for this file.")
        else:
            if not (d["live_archive_ok"] and d["live_publish_ok"]):
                out.append("The artist has not given permission to keep and publish their live set.")
        out += tracklist_problems(d["sections"], mc.max_per_artist)
        return out

    def notify_artist(c, d, url):
        h.notify(c, f"published:{d['id']}", "published", d["email"], f"Your set is on Mixcloud",
                 "Your set is published", [f"{d['stage_name']}, your set from {d['event_title']} is now on Mixcloud:", url,
                                           "Thank you for playing CLUB66."], ("Listen", url), d["registration_id"])

    # ---------------------------------------------------------------- worker: automated uploads
    def run_pending(limit: int = 2) -> int:
        if not mc.automated:
            return 0
        n = 0
        with h.db() as c:
            due = c.execute("SELECT id FROM delivery WHERE status IN ('queued', 'scheduled') AND path = 'automated' "
                            "AND coalesce(next_attempt_at, now()) <= now() "
                            "AND (status = 'queued' OR publish_at IS NULL OR publish_at <= now() + interval '0 s' OR %s) "
                            "ORDER BY released_at LIMIT %s", (mc.pro, limit)).fetchall()
        for row in due:
            with h.db() as c:
                # Claim it: only one worker, once.
                d = c.execute("UPDATE delivery SET status = 'uploading', attempts = attempts + 1, updated_at = now() "
                              "WHERE id = %s AND status IN ('queued', 'scheduled') RETURNING id", (row["id"],)).fetchone()
                if not d:
                    continue
                d = load(c, str(row["id"]))
            problems = blockers(d)
            if problems:
                with h.db() as c:
                    c.execute("UPDATE delivery SET status = 'needs_operator', error = %s WHERE id = %s",
                              ("Blocked: " + " ".join(problems), d["id"]))
                    log_entry(c, d["id"], "blocked at upload", "automatic", problems=problems)
                continue
            try:
                res = upload(d)
            except Transient as e:
                with h.db() as c:
                    if d["attempts"] >= RETRIES:
                        c.execute("UPDATE delivery SET status = 'needs_operator', error = %s WHERE id = %s",
                                  (f"Automatic upload failed {d['attempts']} times ({e}); publish it by hand.", d["id"]))
                    else:
                        c.execute("UPDATE delivery SET status = 'queued', error = %s, next_attempt_at = now() + %s WHERE id = %s",
                                  (str(e), timedelta(seconds=min(3600, 60 * 2 ** (d["attempts"] - 1))), d["id"]))
                    log_entry(c, d["id"], "upload attempt failed", "automatic", error=str(e))
                continue
            except Permanent as e:
                with h.db() as c:
                    c.execute("UPDATE delivery SET status = 'needs_operator', error = %s WHERE id = %s", (str(e), d["id"]))
                    log_entry(c, d["id"], "upload refused", "automatic", error=str(e))
                continue
            with h.db() as c:
                c.execute("UPDATE delivery SET status = 'published', url = %s, external_key = %s, published_at = now(), error = NULL "
                          "WHERE id = %s", (res["url"], res["key"], d["id"]))
                log_entry(c, d["id"], "published", "automatic", url=res["url"])
                notify_artist(c, d, res["url"])
            n += 1
        return n

    def upload(d) -> dict:
        fields = [("name", d["title"])]
        if d["description"]:
            fields.append(("description", d["description"]))
        for i, t in enumerate(d["tags"][:MAX_TAGS]):
            fields.append((f"tags-{i}-tag", t))
        for i, s in enumerate(d["sections"]):
            fields += [(f"sections-{i}-artist", s.get("artist") or ""), (f"sections-{i}-song", s.get("title") or "")]
            if secs(s.get("at")) is not None:
                fields.append((f"sections-{i}-start_time", str(secs(s.get("at")))))
        if d["publish_at"] and mc.pro:
            fields.append(("publish_date", d["publish_at"].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
        if d["source_kind"] == "upload":
            audio = (d["filename"], d["content_type"], d["size_bytes"], lambda: h.storage.open_stream(d["object_name"]))
        else:
            size = h.storage.size_of(d["archive_object"])
            audio = (d["archive_object"].rsplit("/", 1)[-1], "audio/mp4", size, lambda: h.storage.open_stream(d["archive_object"]))
        pic = ((d["art_filename"], d["art_type"], d["art_size"], lambda: h.storage.open_stream(d["art_object"]))
               if d["art_object"] else None)
        return mc.upload(fields, audio, pic)

    app.state.run_publishing = run_pending

    # ---------------------------------------------------------------- staff
    def staff_only(request: Request):
        return h.staff_viewer(request)

    @app.get("/staff/publishing")
    def publishing_home(request: Request):
        if not staff_only(request):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            recs = c.execute(
                "SELECT u.id, u.filename, u.version, u.technical_status, u.rights_status, u.rights_publish, r.stage_name, "
                "e.title AS event_title, (SELECT d.id FROM delivery d WHERE d.upload_id = u.id AND d.status <> 'withdrawn' LIMIT 1) AS delivery_id, "
                "(SELECT coalesce(max(s.ends_at), e.ends_at, e.starts_at + interval '4 hours') FROM programme_slot s WHERE s.registration_id = r.id AND s.status = 'planned') AS aired_at "
                "FROM upload u JOIN event_registration r ON r.id = u.registration_id JOIN event e ON e.id = r.event_id "
                "WHERE u.kind = 'recording' AND u.status = 'received' AND r.status = 'confirmed' "
                "AND u.technical_status <> 'rejected' AND u.rights_status <> 'rejected' "
                "ORDER BY e.starts_at DESC, r.stage_name").fetchall()
            live = c.execute("SELECT r.id, r.stage_name, r.live_archive_ok, r.live_publish_ok, e.title AS event_title, "
                             "e.starts_at AS show_at, coalesce(r.slot_starts_at, e.starts_at) AS set_at, coalesce(e.ends_at, e.starts_at + interval '6 hours') AS show_end "
                             "FROM event_registration r "
                             "JOIN event e ON e.id = r.event_id WHERE r.format IN ('live_av_set', 'live_audio_set') "
                             "AND r.status = 'confirmed' ORDER BY e.starts_at DESC, r.stage_name").fetchall()
            deliveries = c.execute("SELECT d.*, r.stage_name, CASE WHEN d.source_kind = 'archive' THEN r.live_archive_ok AND r.live_publish_ok "
                                   "ELSE coalesce(u.rights_publish, false) END AS allowed FROM delivery d "
                                   "JOIN event_registration r ON r.id = d.registration_id LEFT JOIN upload u ON u.id = d.upload_id "
                                   "ORDER BY d.created_at DESC LIMIT 200").fetchall()
        # Re-score after round 2: "Approved recordings" listed a waitlisted artist's rejected file with a "Prepare
        # draft" button. Ready means both checks approved and the artist's permission; the rest say what is missing;
        # rejected files and artists not confirmed are not listed.
        # Cut sets in the archive, matched to artists by the cut tool's own naming (<recording>-<nn>-<set slug>.m4a):
        # picked from a list instead of a typed storage path (Director, 21 Dec, round-7 review). Off unless the
        # archive bucket is configured and the portal may list it.
        cut, unmatched, listing = {}, [], None
        if getattr(h, "archive_sets", None) and hasattr(h.storage, "list_objects"):
            from .programme import set_slug
            try:
                listing = [o for o in h.storage.list_objects(h.archive_sets) if o["name"].endswith(".m4a")]
            except Exception:
                listing = None                             # said on the page; the typed path still works
            now = datetime.now(timezone.utc)
            for o in listing or []:
                # A set is cut from a show that has happened, so never matched to a booking still to come (an artist
                # who plays again would otherwise get last month's set under the coming show). The file name carries
                # when the recording began (UTC): the set is from the artist's first show that ended after that.
                mine = [r for r in live if set_slug(r["stage_name"]) and r["set_at"] <= now
                        and o["name"].endswith("-" + set_slug(r["stage_name"]) + ".m4a")]
                began = recording_began(o["name"])
                if began:
                    mine = sorted((r for r in mine if r["show_end"] >= began), key=lambda r: r["set_at"])
                who = mine[0] if mine else None              # without a time in the name: the latest aired booking
                (cut.setdefault(str(who["id"]), []) if who else unmatched).append({**o, "file": o["name"].rsplit("/", 1)[-1]})
        ok = lambda u: u["technical_status"] == "approved" and u["rights_status"] == "approved" and u["rights_publish"]
        return h.render(request, "publishing.html", ready=[u for u in recs if ok(u)], waiting=[u for u in recs if not ok(u)],
                        now=datetime.now(timezone.utc), cut=cut, unmatched=unmatched, listing=listing,
                        archive_sets=getattr(h, "archive_sets", None),
                        live=live, deliveries=deliveries, automated=mc.automated, account=mc.account)

    @app.post("/staff/publishing/new")
    def new_delivery(request: Request, csrf: str = Form(""), upload_id: str = Form(""), registration_id: str = Form(""),
                     archive_object: str = Form("")):
        v = staff_only(request)
        if not v or not h.csrf_ok(request, csrf):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            if upload_id:
                src = c.execute("SELECT u.id, u.registration_id FROM upload u WHERE u.id = %s AND u.kind = 'recording' "
                                "AND u.status = 'received'", (upload_id,)).fetchone() if re.fullmatch(r"[0-9a-f-]{36}", upload_id) else None
                if not src:
                    return _redirect("/staff/publishing")
                rid = src["registration_id"]
            else:
                if not (re.fullmatch(r"[0-9a-f-]{36}", registration_id) and re.fullmatch(r"gs://[a-z0-9._-]+/[^\s]+\.(m4a|mp4|mp3)", archive_object)):
                    return _redirect("/staff/publishing")
                rid = registration_id
            reg = c.execute("SELECT r.*, e.title AS event_title, e.starts_at FROM event_registration r JOIN event e ON e.id = r.event_id "
                            "WHERE r.id = %s", (rid,)).fetchone()
            existing = c.execute("SELECT id FROM delivery WHERE destination = 'mixcloud' AND status <> 'withdrawn' AND "
                                 "coalesce(upload_id::text, archive_object) = %s", (upload_id or archive_object,)).fetchone()
            if existing:
                return _redirect(f"/staff/deliveries/{existing['id']}")
            art = c.execute("SELECT id FROM upload WHERE registration_id = %s AND kind = 'artwork' AND status = 'received' "
                            "ORDER BY version DESC LIMIT 1", (rid,)).fetchone()
            when = reg["starts_at"].astimezone(PT).strftime("%B %Y")          # Pacific with daylight time, not a fixed -8
            did = c.execute(
                "INSERT INTO delivery (registration_id, destination, source_kind, upload_id, archive_object, artwork_upload_id, "
                "title, description, tags, sections, created_by, publish_at) VALUES (%s,'mixcloud',%s,%s,%s,%s,%s,%s,%s,%s,%s, "
                # a draft made before the set airs is scheduled for just after it
                "(SELECT CASE WHEN x.t > now() THEN x.t END FROM (SELECT coalesce(max(s.ends_at), e.ends_at, e.starts_at + interval '4 hours') AS t "
                " FROM event_registration r JOIN event e ON e.id = r.event_id LEFT JOIN programme_slot s ON s.registration_id = r.id "
                " AND s.status = 'planned' WHERE r.id = %s GROUP BY e.ends_at, e.starts_at) x)) RETURNING id",
                (rid, "upload" if upload_id else "archive", upload_id or None, archive_object or None, art["id"] if art else None,
                 f"{reg['stage_name']} · CLUB66 {reg['event_title']}"[:100],
                 f"{reg['stage_name']} for CLUB66 {reg['event_title']}, {when}. club66.tv",
                 Jsonb([g for g in (reg["genres"] or [])][:MAX_TAGS]), Jsonb(reg["tracklist"] or []), v["email"], rid)).fetchone()["id"]
            log_entry(c, did, "draft created", v["email"])
        return _redirect(f"/staff/deliveries/{did}")

    @app.get("/staff/deliveries/{did}")
    def delivery_page(request: Request, did: str, package: int = 0):
        if not staff_only(request):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            d = load(c, did)
        if not d:
            return _redirect("/staff/publishing")
        files = {"audio": h.storage.staff_url(d["object_name"]) if d["object_name"] else
                 f"https://storage.cloud.google.com/{d['archive_object'][5:]}" if d["archive_object"] else None,
                 "artwork": h.storage.staff_url(d["art_object"]) if d["art_object"] else None}
        return h.render(request, "delivery.html", d=d, blockers=blockers(d), tl_problems=tracklist_problems(d["sections"], mc.max_per_artist) + tracklist_advice(d["sections"], mc.max_per_artist),
                        automated=mc.automated, pro=mc.pro, account=mc.account, files=files, package=bool(package), secs=secs)

    @app.post("/staff/deliveries/{did}")
    def delivery_action(request: Request, did: str, csrf: str = Form(""), action: str = Form(""), title: str = Form(""),
                        description: str = Form(""), tags: str = Form(""), publish_at: str = Form(""), url: str = Form("")):
        v = staff_only(request)
        if not v or not h.csrf_ok(request, csrf):
            return _redirect("/login?staff_login=true")
        back = _redirect(f"/staff/deliveries/{did}")
        with h.db() as c:
            d = load(c, did)
            if not d:
                return _redirect("/staff/publishing")
            editable = d["status"] in ("draft", "needs_operator", "failed")
            if action == "save" and editable:
                tag_list = [t.strip()[:40] for t in tags.split(",") if t.strip()][:MAX_TAGS]
                try:
                    when = datetime.fromisoformat(publish_at).replace(tzinfo=PT) if publish_at else None
                except ValueError:
                    when = d["publish_at"]
                c.execute("UPDATE delivery SET title = %s, description = %s, tags = %s, publish_at = %s, "
                          "sections = (SELECT coalesce(tracklist, '[]'::jsonb) FROM event_registration WHERE id = %s) WHERE id = %s",
                          (title.strip()[:100] or d["title"], description.strip()[:1000] or None, Jsonb(tag_list), when,
                           d["registration_id"], did))
                log_entry(c, did, "edited", v["email"])
            elif action in ("release", "operator") and editable:
                problems = blockers(d)
                if problems:
                    return back
                if action == "release" and mc.automated:
                    held = d["publish_at"] and d["publish_at"] > datetime.now(timezone.utc) and not mc.pro
                    c.execute("UPDATE delivery SET status = %s, path = 'automated', released_by = %s, released_at = now(), "
                              "error = NULL, next_attempt_at = %s WHERE id = %s",
                              ("scheduled" if held else "queued", v["email"], d["publish_at"] if held else None, did))
                    log_entry(c, did, "released for automatic upload", v["email"])
                else:
                    c.execute("UPDATE delivery SET status = 'needs_operator', path = 'operator', released_by = %s, "
                              "released_at = now() WHERE id = %s", (v["email"], did))
                    log_entry(c, did, "released for operator upload", v["email"])
            elif action == "published" and d["status"] in ("needs_operator", "failed", "draft"):
                if blockers(d):
                    return back
                try:
                    found = mc.lookup(url)
                except (Permanent, Transient) as e:
                    c.execute("UPDATE delivery SET error = %s WHERE id = %s", (str(e), did))
                    return back
                c.execute("UPDATE delivery SET status = 'published', path = 'operator', url = %s, external_key = %s, "
                          "published_at = now(), error = NULL, released_by = coalesce(released_by, %s), "
                          "released_at = coalesce(released_at, now()) WHERE id = %s",
                          (found["url"], found["key"], v["email"], did))
                log_entry(c, did, "published by operator", v["email"], url=found["url"])
                notify_artist(c, d, found["url"])
            elif action == "withdraw" and d["status"] != "withdrawn":
                c.execute("UPDATE delivery SET status = 'withdrawn' WHERE id = %s", (did,))
                log_entry(c, did, "withdrawn", v["email"],
                          note="Remove it on Mixcloud too if it was published." if d["status"] == "published" else None)
        return back

    @app.get("/staff/archive-permissions.json")
    def archive_permissions(request: Request, event: str = ""):
        """For engine/tools/archive_cut.py --allow: which live artists gave archive permission."""
        if not staff_only(request):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            rows = c.execute(PERMISSION_SQL, (event,)).fetchall()
        return JSONResponse({r["stage_name"]: permission(r)["keep"] for r in rows})

    @app.get("/staff/archive")
    def archive_page(request: Request, event: str = ""):
        """Who may be kept and published after the show: the readable version of the permissions file."""
        if not staff_only(request):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            evs = c.execute("SELECT slug, title, starts_at FROM event ORDER BY starts_at DESC").fetchall()
            ev = next((e for e in evs if e["slug"] == event), evs[0] if evs else None)
            rows = [{**r, **permission(r)} for r in c.execute(PERMISSION_SQL, (ev["slug"],)).fetchall()] if ev else []
        ended = bool(ev and ev["starts_at"] < datetime.now(timezone.utc))
        return h.render(request, "archive.html", ev=ev, evs=evs, rows=rows, ended=ended)

    # ---------------------------------------------------------------- artist
    @app.post("/me/registrations/{rid}/live/permissions")
    def live_permissions(request: Request, rid: str, csrf: str = Form(""), rec: str = Form(""), archive: str = Form(""),
                         publish: str = Form("")):
        v = h.viewer(request)
        if not v or v["kind"] != "artist" or not h.csrf_ok(request, csrf) or not re.fullmatch(r"[0-9a-f-]{36}", rid):
            return _redirect("/login")
        # One choice of three (re-score after round 2: ticking "publish" without "keep" was saved as "don't keep",
        # silently). Pages opened before the change still send the two boxes.
        if rec not in ("none", "keep", "publish"):
            rec = "publish" if archive == "1" and publish == "1" else "keep" if archive == "1" else "none"
        keep, pub = rec != "none", rec == "publish"
        with h.db() as c:
            done = c.execute("UPDATE event_registration SET live_archive_ok = %s, live_publish_ok = %s, live_permissions_at = now() "
                             "WHERE id = %s AND lower(email) = lower(%s) AND (NOT staff_coordinated OR verified_at IS NOT NULL) "
                             "RETURNING id, stage_name", (keep, pub, rid, v["email"])).fetchone()
            if done:
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                          (v["email"], f"registration:{rid}", "artist set recording: " + ("keep and publish" if pub else
                                                                                         "keep, don't publish" if keep else "don't keep")))
                # The answer can change any time. A set not yet out is blocked at upload; one already published has
                # to be taken down by a person: tell staff, and Publishing marks it.
                if not pub:
                    for d in c.execute("SELECT id, url FROM delivery WHERE registration_id = %s AND source_kind = 'archive' "
                                       "AND status = 'published'", (rid,)).fetchall():
                        c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES ('system',%s,%s)",
                                  (f"registration:{rid}", "published live set needs taking down: the artist withdrew permission"))
                        for s_ in sorted(h.staff):
                            h.notify(c, f"takedown:{d['id']}:{s_}", "staff_takedown", s_, f"Take down: {done['stage_name']}",
                                     "Permission withdrawn",
                                     [f"{done['stage_name']} no longer allows their live set to be published. It is on Mixcloud now:",
                                      d["url"] or "(no link recorded)", "Take it down there, then mark it withdrawn in Publishing."],
                                     ("Open in Publishing", f"{h.base_url}/staff/deliveries/{d['id']}"), rid)
        return _redirect(f"/me/registrations/{rid}/live?saved=permissions")
