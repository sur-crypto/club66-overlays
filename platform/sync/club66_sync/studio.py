"""Event Studio: one event record, its public details and its graphics package
(Public Experience, Event Studio & C66 Console Audit addendum 03, 04).

Staff create, duplicate, edit, approve and publish events. Draft details never leave the portal; the
public API only serves published events. Graphics packages are values, never HTML or script: text lines
(with a few template variables), a colour role from a fixed palette and timing. Every save is a new
revision and an event pins one, so an approved look cannot change under a live show. The engine
receives the current event's approved package with its telemetry and caches it.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from psycopg.types.json import Jsonb

FLYER_MAX = 15 * 1024 * 1024


def prepare_flyer(data: bytes) -> tuple[bytes, bytes, int, int]:
    """Validate and re-encode an uploaded flyer. Returns (flyer JPEG, 1200x630 share JPEG, width, height)."""
    import io
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 60_000_000                      # refuse decompression bombs
    try:
        im = Image.open(io.BytesIO(data))
        if im.format not in ("JPEG", "PNG", "WEBP"):
            raise ValueError("use a JPEG, PNG or WebP image")
        im.load()
    except (OSError, Image.DecompressionBombError) as e:
        raise ValueError("not a readable image") from e
    im = ImageOps.exif_transpose(im)
    if min(im.size) < 400:
        raise ValueError("at least 400 pixels on each side, please")
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        ground = Image.new("RGB", im.size, (5, 5, 5))
        ground.paste(im, mask=im.getchannel("A"))
        im = ground
    im = im.convert("RGB")
    im.thumbnail((2000, 2000), Image.LANCZOS)
    out = io.BytesIO(); im.save(out, "JPEG", quality=88, optimize=True, progressive=True)
    # Share image: the whole flyer on the site's black, centred (a portrait flyer is never cropped).
    share = Image.new("RGB", (1200, 630), (5, 5, 5))
    fit = im.copy(); fit.thumbnail((1200, 630), Image.LANCZOS)
    share.paste(fit, ((1200 - fit.width) // 2, (630 - fit.height) // 2))
    so = io.BytesIO(); share.save(so, "JPEG", quality=86, optimize=True)
    return out.getvalue(), so.getvalue(), im.width, im.height


PT = ZoneInfo("America/Los_Angeles")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")
ACCENTS = {"ink": "#e9e4da", "red": "#e5484d", "amber": "#e6a23c", "green": "#4cc38a", "blue": "#6aa7ff"}
DEFAULT_SPEC = {"card_label": "Now playing", "sub_line": "Club66 · {series} · club66.tv", "accent": "ink",
                "auto_card_s": 20, "intermission": "Next set loading"}
VARS = re.compile(r"\{(title|series|edition|date)\}")
EVENT_WINDOW = timedelta(hours=4)          # when an event has no end time


def clean_spec(form: dict) -> tuple[dict, list[str]]:
    """Validate a package spec. Plain text only; unknown template variables are refused."""
    errs, out = [], {}
    for k, n in (("card_label", 24), ("sub_line", 120), ("intermission", 80)):
        v = " ".join(str(form.get(k, DEFAULT_SPEC[k])).split())
        if not v or len(v) > n:
            errs.append(f"{k.replace('_', ' ')}: 1 to {n} characters")
        if re.search(r"[<>]", v):
            errs.append(f"{k.replace('_', ' ')}: no < or > (text only)")
        if re.search(r"\{(?!(title|series|edition|date)\})[^}]*\}", v):
            errs.append(f"{k.replace('_', ' ')}: only {{title}}, {{series}}, {{edition}} and {{date}} can be filled in")
        out[k] = v
    out["accent"] = form.get("accent") if form.get("accent") in ACCENTS else "ink"
    try:
        out["auto_card_s"] = max(0, min(60, int(form.get("auto_card_s", 20))))
    except (TypeError, ValueError):
        errs.append("card time: whole seconds, 0 to 60")
        out["auto_card_s"] = 20
    return out, errs


def fill(text: str, ev) -> str:
    """Template variables from the event record; missing values leave no stray separators."""
    vals = {"title": ev["title"] or "", "series": ev.get("series") or "Sessions",
            "edition": f"No. {ev['edition']}" if ev.get("edition") else "",
            "date": ev["starts_at"].astimezone(PT).strftime("%-d %B %Y")}
    s = VARS.sub(lambda m: vals[m.group(1)], text)
    return re.sub(r"(\s*·\s*){2,}", " · ", s).strip(" ·")


def engine_package(c) -> dict | None:
    """The approved package for the event on now (or starting within 2 hours), for the engine."""
    # The newest approved revision up to the one the event points at: a saved but unapproved correction
    # never reaches air, and never knocks the event back to the station default mid-show either.
    ev = c.execute("SELECT e.*, r.spec, r.revision AS rev FROM event e JOIN LATERAL ("
                   "  SELECT * FROM graphics_revision g WHERE g.package_id = e.graphics_package_id AND g.revision <= e.graphics_revision "
                   "  AND g.approved_at IS NOT NULL ORDER BY g.revision DESC LIMIT 1) r ON true "
                   "WHERE e.publish_state IN ('approved', 'published') "
                   "AND e.starts_at < now() + interval '2 hours' AND coalesce(e.ends_at, e.starts_at + interval '4 hours') > now() "
                   "ORDER BY e.starts_at LIMIT 1").fetchone()
    if not ev:
        return None
    spec = {**DEFAULT_SPEC, **(ev["spec"] or {})}
    return {"id": f"{ev['graphics_package_id']}:{ev['rev']}:{ev['revision']}", "event": ev["public_slug"],
            "card_label": spec["card_label"], "card_sub": fill(spec["sub_line"], ev), "accent": spec["accent"],
            "auto_card_s": spec["auto_card_s"], "intermission": fill(spec["intermission"], ev)}


def add_studio_routes(app, h) -> None:
    """h: db, render, csrf_ok, staff_viewer."""

    def back(slug, msg=""):
        return RedirectResponse(f"/staff/events/{slug}" + (f"?msg={msg}" if msg else ""), status_code=303)

    def log(c, ev_id, who, what, extra=None):
        c.execute("UPDATE event SET history = history || %s::jsonb, revision = revision + 1 WHERE id = %s",
                  (json.dumps([{"at": datetime.now(timezone.utc).isoformat(), "by": who, "what": what, **(extra or {})}]), ev_id))

    @app.get("/staff/events/{slug}")
    def studio(request: Request, slug: str, msg: str = ""):
        if not h.staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            ev = c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()
            if not ev:
                return RedirectResponse("/staff/programme", status_code=303)
            pkgs = c.execute("SELECT p.id, p.name, p.kind, r.revision, r.spec, r.approved_at, r.created_by, r.created_at "
                             "FROM graphics_package p JOIN graphics_revision r ON r.package_id = p.id "
                             "ORDER BY p.name, r.revision DESC").fetchall()
            current = next((p for p in pkgs if ev["graphics_package_id"] == p["id"] and ev["graphics_revision"] == p["revision"]), None)
            ic = request.app.state.interest_counts(c, ev["id"]) if hasattr(request.app.state, "interest_counts") else None
            regs = c.execute("SELECT count(*) AS n FROM event_registration WHERE event_id = %s AND status <> 'pending_verification'",
                             (ev["id"],)).fetchone()["n"]
        preview = None
        if current:
            spec = {**DEFAULT_SPEC, **current["spec"]}
            preview = {"label": spec["card_label"], "sub": fill(spec["sub_line"], ev), "accent": ACCENTS[spec["accent"]],
                       "intermission": fill(spec["intermission"], ev)}
        t = request.app.state.fresh_telemetry() if hasattr(request.app.state, "fresh_telemetry") else None
        on_air = (t or {}).get("package") or None       # what the engine reports it is drawing with: {"id": "pkg:rev:eventrev"}
        on_air_rev = None
        if on_air and on_air.get("id"):
            pid, _, rest = on_air["id"].partition(":")
            on_air_rev = (pid, int(rest.split(":")[0])) if rest.split(":")[0].isdigit() else None
        return h.render(request, "studio.html", ev=ev, pkgs=pkgs, current=current, preview=preview, msg=msg, interest=ic, nregs=regs,
                        engine=bool(t), on_air_rev=on_air_rev,
                        reg_states=[("unpublished", "Not published"), ("open", "Open"), ("closed", "Closed"), ("withdrawn", "Withdrawn")],
                        now=datetime.now(timezone.utc),
                        accents=ACCENTS, default_spec=DEFAULT_SPEC)

    @app.post("/staff/events/{slug}")
    def studio_save(request: Request, slug: str, csrf: str = Form(""), action: str = Form("save"),
                    title: str = Form(""), subtitle: str = Form(""), series: str = Form(""), edition: str = Form(""),
                    description: str = Form(""), public_slug: str = Form(""), starts: str = Form(""), ends: str = Form(""),
                    package: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            ev = c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()
            if not ev:
                return RedirectResponse("/staff/programme", status_code=303)
            if action == "save":
                try:
                    s = datetime.fromisoformat(starts).replace(tzinfo=PT) if starts else ev["starts_at"]
                    e = datetime.fromisoformat(ends).replace(tzinfo=PT) if ends else None
                except ValueError:
                    return back(slug, "Check the start and end.")
                ps = (public_slug or ev["public_slug"]).strip().lower()
                if not SLUG.match(ps):
                    return back(slug, "Public link: lowercase letters, digits and hyphens.")
                if e and e <= s:
                    return back(slug, "The end must be after the start.")
                if not 1 <= len(title.strip()) <= 80:
                    return back(slug, "Title: 1 to 80 characters.")
                if c.execute("SELECT 1 FROM event WHERE public_slug = %s AND id <> %s", (ps, ev["id"])).fetchone():
                    return back(slug, "That public link is already used by another event.")
                pkg_id, pkg_rev = None, None
                if package:
                    pid, _, rev = package.partition(":")
                    if UUID.fullmatch(pid) and rev.isdigit() and c.execute(
                            "SELECT 1 FROM graphics_revision WHERE package_id = %s AND revision = %s", (pid, int(rev))).fetchone():
                        pkg_id, pkg_rev = pid, int(rev)
                changed = {k: str(ev[k]) for k, nv in (("title", title.strip()), ("public_slug", ps), ("starts_at", s))
                           if ev[k] != nv}
                # A published event edited stays published only for details; its time or link moving needs re-approval.
                state = ev["publish_state"]
                if state in ("approved", "published") and ({"starts_at", "public_slug"} & set(changed)):
                    state = "draft"
                c.execute("UPDATE event SET title=%s, subtitle=%s, series=%s, edition=%s, description=%s, public_slug=%s, "
                          "starts_at=%s, ends_at=%s, graphics_package_id=%s, graphics_revision=%s, publish_state=%s, "
                          "approved_at = CASE WHEN %s = 'draft' THEN NULL ELSE approved_at END WHERE id=%s",
                          (title.strip(), subtitle.strip()[:120] or None, series.strip()[:80] or None,
                           int(edition) if edition.isdigit() and int(edition) > 0 else None, description.strip()[:2000] or None,
                           ps, s, e, pkg_id, pkg_rev, state, state, ev["id"]))
                log(c, ev["id"], v["email"], "edited", {"changed": changed} if changed else None)
                return back(slug, "Saved." + (" Time or link changed: approve and publish again." if state != ev["publish_state"] else ""))
            if action == "approve" and ev["publish_state"] in ("draft", "withdrawn"):
                c.execute("UPDATE event SET publish_state='approved', approved_by=%s, approved_at=now() WHERE id=%s", (v["email"], ev["id"]))
                log(c, ev["id"], v["email"], "approved")
            elif action == "publish" and ev["publish_state"] == "approved":
                c.execute("UPDATE event SET publish_state='published', published_at=now() WHERE id=%s", (ev["id"],))
                log(c, ev["id"], v["email"], "published")
            elif action == "withdraw" and ev["publish_state"] in ("approved", "published"):
                c.execute("UPDATE event SET publish_state='withdrawn' WHERE id=%s", (ev["id"],))
                log(c, ev["id"], v["email"], "withdrawn")
            elif action == "duplicate":
                # Copies details and the graphics package; never publication, approval, people or campaigns.
                new_slug = (ev["starts_at"] + timedelta(days=35)).astimezone(PT).strftime("%Y-%m-%d")
                n = 1
                while c.execute("SELECT 1 FROM event WHERE slug = %s OR public_slug = %s", (new_slug, new_slug)).fetchone():
                    n += 1
                    new_slug = f"{(ev['starts_at'] + timedelta(days=35)).astimezone(PT).strftime('%Y-%m-%d')}-{n}"
                c.execute("INSERT INTO event (slug, public_slug, title, subtitle, series, edition, description, starts_at, ends_at, "
                          "reply_by, recordings_due, default_set_minutes, registration_open, graphics_package_id, graphics_revision, history) "
                          "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,false,%s,%s,%s)",
                          (new_slug, new_slug, ev["title"], ev["subtitle"], ev["series"], (ev["edition"] or 0) + 1 if ev["edition"] else None,
                           ev["description"], ev["starts_at"] + timedelta(days=35),
                           ev["ends_at"] + timedelta(days=35) if ev["ends_at"] else None, ev["reply_by"] + timedelta(days=35),
                           ev["recordings_due"] + timedelta(days=35) if ev["recordings_due"] else None, ev["default_set_minutes"],
                           ev["graphics_package_id"], ev["graphics_revision"],
                           json.dumps([{"at": datetime.now(timezone.utc).isoformat(), "by": v["email"], "what": f"duplicated from {slug}"}])))
                return back(new_slug, "Duplicated: check the date, then approve and publish.")
        return back(slug)

    @app.post("/staff/events/{slug}/flyer")
    async def flyer_save(request: Request, slug: str, csrf: str = Form(""), action: str = Form("upload"),
                         flyer: UploadFile = File(None)):
        """Upload or replace the event's flyer, or remove it. Re-encoded here (no metadata, at most 2000 px), with a
        1200x630 share image made from it. A published event shows the new one at once, at a new address."""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            ev = c.execute("SELECT id, flyer_version FROM event WHERE slug = %s", (slug,)).fetchone()
            if not ev:
                return RedirectResponse("/staff/programme", status_code=303)
            if action == "remove":
                c.execute("UPDATE event SET flyer = NULL, flyer_share = NULL, flyer_version = 0 WHERE id = %s", (ev["id"],))
                log(c, ev["id"], v["email"], "flyer removed")
                return back(slug, "Flyer removed.")
            data = await flyer.read(FLYER_MAX + 1) if flyer and flyer.filename else b""
            if not data:
                return back(slug, "Choose an image first.")
            if len(data) > FLYER_MAX:
                return back(slug, "That image is over 15 MB.")
            try:
                full, share, w, hh = prepare_flyer(data)
            except ValueError as e:
                return back(slug, f"Flyer refused: {e}.")
            c.execute("UPDATE event SET flyer = %s, flyer_share = %s, flyer_version = flyer_version + 1, flyer_w = %s, flyer_h = %s "
                      "WHERE id = %s", (full, share, w, hh, ev["id"]))
            log(c, ev["id"], v["email"], "flyer replaced" if ev["flyer_version"] else "flyer added", {"size": f"{w}x{hh}"})
        return back(slug, "Flyer saved. club66.tv and share links use it now.")

    @app.get("/staff/events/{slug}/flyer.jpg")
    def flyer_preview(request: Request, slug: str, kind: str = "flyer"):
        if not h.staff_viewer(request):
            return Response(status_code=403)
        with h.db() as c:
            r = c.execute(f"SELECT {'flyer_share' if kind == 'share' else 'flyer'} AS img FROM event WHERE slug = %s", (slug,)).fetchone()
        if not r or not r["img"]:
            return Response(status_code=404)
        return Response(bytes(r["img"]), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})

    @app.post("/staff/graphics")
    def package_save(request: Request, csrf: str = Form(""), package_id: str = Form(""), name: str = Form(""),
                     kind: str = Form("bespoke"), card_label: str = Form(""), sub_line: str = Form(""),
                     intermission: str = Form(""), accent: str = Form("ink"), auto_card_s: str = Form("20"),
                     action: str = Form("save"), revision: str = Form(""), event: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        ret = (lambda m: back(event, m)) if event else (lambda m: RedirectResponse("/staff/programme", status_code=303))
        with h.db() as c:
            if action == "take" and UUID.fullmatch(package_id) and revision.isdigit() and event:
                # Take an approved revision for the event: the newest goes on air, an older one is a rollback.
                ok_rev = c.execute("SELECT revision FROM graphics_revision WHERE package_id = %s AND revision = %s AND approved_at IS NOT NULL",
                                   (package_id, int(revision))).fetchone()
                ev = c.execute("SELECT id, graphics_package_id, graphics_revision FROM event WHERE slug = %s", (event,)).fetchone()
                if not ok_rev or not ev:
                    return ret("Only an approved revision can be taken.")
                older = str(ev["graphics_package_id"]) == package_id and ev["graphics_revision"] and int(revision) < ev["graphics_revision"]
                c.execute("UPDATE event SET graphics_package_id = %s, graphics_revision = %s WHERE id = %s", (package_id, int(revision), ev["id"]))
                log(c, ev["id"], v["email"], f"graphics {'rolled back to' if older else 'took'} revision {revision}")
                return ret(f"Graphics {'rolled back to' if older else 'set to'} revision {revision}. The engine picks it up within seconds when the show is within two hours.")
            if action == "approve" and UUID.fullmatch(package_id) and revision.isdigit():
                c.execute("UPDATE graphics_revision SET approved_by=%s, approved_at=now() WHERE package_id=%s AND revision=%s "
                          "AND approved_at IS NULL", (v["email"], package_id, int(revision)))
                return ret(f"Graphics revision {revision} approved.")
            spec, errs = clean_spec(dict(card_label=card_label, sub_line=sub_line, intermission=intermission,
                                         accent=accent, auto_card_s=auto_card_s))
            if errs:
                return ret("Graphics not saved: " + "; ".join(errs))
            if not UUID.fullmatch(package_id or ""):
                if not 1 <= len(name.strip()) <= 80:
                    return ret("Graphics not saved: give the package a name.")
                package_id = str(c.execute("INSERT INTO graphics_package (name, kind) VALUES (%s,%s) RETURNING id",
                                           (name.strip(), "standard" if kind == "standard" else "bespoke")).fetchone()["id"])
            rev = c.execute("SELECT coalesce(max(revision), 0) + 1 AS n FROM graphics_revision WHERE package_id = %s",
                            (package_id,)).fetchone()["n"]
            c.execute("INSERT INTO graphics_revision (package_id, revision, spec, created_by) VALUES (%s,%s,%s,%s)",
                      (package_id, rev, Jsonb(spec), v["email"]))
        return ret(f"Graphics saved as revision {rev}; approve it before it can go on air.")

    app.state.engine_package = engine_package
