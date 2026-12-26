"""Event Studio: one event record, its public details and its graphics package
(Public Experience, Event Studio & C66 Console Audit addendum 03, 04).

Staff create, duplicate, edit, approve and publish events. Draft details never leave the portal; the
public API only serves published events. Graphics packages are values, never HTML or script: text lines
(with a few template variables), a colour role from a fixed palette and timing. Every save is a new
revision and an event pins one, so an approved look cannot change under a live show. The engine
receives the current event's approved package with its telemetry and caches it.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse, Response, JSONResponse
from urllib.parse import quote, urlencode
import psycopg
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
DEFAULT_SPEC = {"card_label": "Now playing", "sub_line": "{title} · club66.tv", "accent": "ink",
                "auto_card_s": 20, "auto_card_every_s": 0, "upnext_window_s": 0,
                "upnext_every_s": 240, "intermission": "Next set loading"}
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
    try:   # entered in minutes (0 = off), stored in seconds for the engine
        out["auto_card_every_s"] = round(max(0.0, min(30.0, float(form.get("auto_card_every_min", 0) or 0))) * 60)
    except (TypeError, ValueError):
        errs.append("card repeat: minutes, 0 to 30 (0 = only when the set starts)")
        out["auto_card_every_s"] = 0
    try:   # "Up next" bug: in the last N minutes of a set (0 = off), every M minutes
        out["upnext_window_s"] = round(max(0.0, min(60.0, float(form.get("upnext_window_min", 0) or 0))) * 60)
        out["upnext_every_s"] = round(max(0.5, min(30.0, float(form.get("upnext_every_min", 4) or 4))) * 60)
    except (TypeError, ValueError):
        errs.append("up next: minutes (shown in the last 0 to 60 min, every 0.5 to 30 min)")
        out["upnext_window_s"], out["upnext_every_s"] = 0, 240
    return out, errs


def fill_values(ev) -> dict:
    """What each fill-in stands for. The Graphics tab's live preview uses the same values, so it shows what the engine
    will draw (amendment CLUB66-ENG-AMD-2026-01, B1)."""
    return {"title": ev["title"] or "", "series": ev.get("series") or "Sessions",
            "edition": f"No. {ev['edition']}" if ev.get("edition") else "",
            "date": ev["starts_at"].astimezone(PT).strftime("%d.%m.%Y")}   # 18.12.2026, the on-air date format (Director)


def fill(text: str, ev) -> str:
    """Template variables from the event record; missing values leave no stray separators."""
    vals = fill_values(ev)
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
            "auto_card_s": spec["auto_card_s"], "auto_card_every_s": spec["auto_card_every_s"],
            "upnext_window_s": spec["upnext_window_s"], "upnext_every_s": spec["upnext_every_s"],
            "intermission": fill(spec["intermission"], ev)}


def add_studio_routes(app, h) -> None:
    """h: db, render, csrf_ok, staff_viewer."""

    # Event Studio is one page per part of the event, under one tab bar (amendment CLUB66-ENG-AMD-2026-01, A1). Every
    # save and action posts where it always did; it returns to the tab it came from.
    TABS = ("artwork", "graphics", "signup", "history")

    def back(slug, msg="", tab=""):
        where = f"/staff/events/{slug}" + (f"/{tab}" if tab in TABS or tab == "continuity" else "")
        return RedirectResponse(where + (f"?msg={quote(msg, safe='')}" if msg else ""), status_code=303)

    app.state.studio_back = back

    def hold_flyer(c, ev_id, made):
        """A published event's new flyer (made = prepare_flyer's result) or its removal (None), held until published."""
        if made:
            full, share, w, hh = made
            c.execute("UPDATE event SET pending_flyer = %s, pending_flyer_share = %s, pending_flyer_w = %s, pending_flyer_h = %s, "
                      "pending = coalesce(pending, '{}'::jsonb) || '{\"flyer\": \"replace\"}'::jsonb WHERE id = %s", (full, share, w, hh, ev_id))
        else:
            c.execute("UPDATE event SET pending_flyer = NULL, pending_flyer_share = NULL, pending_flyer_w = NULL, pending_flyer_h = NULL, "
                      "pending = coalesce(pending, '{}'::jsonb) || '{\"flyer\": \"remove\"}'::jsonb WHERE id = %s", (ev_id,))

    def log(c, ev_id, who, what, extra=None, bump=True):
        c.execute("UPDATE event SET history = history || %s::jsonb" + (", revision = revision + 1" if bump else "") + " WHERE id = %s",
                  (json.dumps([{"at": datetime.now(timezone.utc).isoformat(), "by": who, "what": what, **(extra or {})}]), ev_id))

    def studio(request: Request, slug: str, msg: str = "", tab: str = "details"):
        if not h.staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            ev = c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()
            if not ev:
                return RedirectResponse("/staff/programme", status_code=303)
            pkgs = c.execute("SELECT p.id, p.name, p.kind, r.revision, r.spec, r.approved_at, r.approved_by, r.created_by, r.created_at "
                             "FROM graphics_package p JOIN graphics_revision r ON r.package_id = p.id "
                             "ORDER BY p.name, r.revision DESC").fetchall()
            current = next((p for p in pkgs if ev["graphics_package_id"] == p["id"] and ev["graphics_revision"] == p["revision"]), None)
            # The form edits the newest revision of the show's package (round-14 review: after saving r3 the form showed
            # the chosen r2 again, and "Saving makes revision 3" was counted from it).
            draft = next((p for p in pkgs if ev["graphics_package_id"] == p["id"]), None)
            # What goes on air, by engine_package's own rule: the newest approved revision up to the chosen one (round-17
            # review: the page said an unapproved choice meant the station default while r1, approved, would air).
            airs = next((p for p in pkgs if ev["graphics_package_id"] == p["id"] and ev["graphics_revision"]
                         and p["revision"] <= ev["graphics_revision"] and p["approved_at"]), None)
            ic = request.app.state.interest_counts(c, ev["id"]) if hasattr(request.app.state, "interest_counts") else None
            regs = c.execute("SELECT count(*) AS n FROM event_registration WHERE event_id = %s AND status <> 'pending_verification'",
                             (ev["id"],)).fetchone()["n"]
            poster_lineup = ev["poster_lineup"] if ev.get("poster_lineup") is not None else poster_default(c, ev)
            prog_end = c.execute("SELECT max(ends_at) AS t FROM programme_slot WHERE event_id = %s AND status = 'planned'",
                                 (ev["id"],)).fetchone()["t"]
            evs = c.execute("SELECT slug, title, starts_at FROM event ORDER BY starts_at DESC LIMIT 12").fetchall()
            # The preview's sample name: this show's longest, so "long names shrink to fit" is shown on a real one.
            longest = c.execute("SELECT stage_name FROM event_registration WHERE event_id = %s AND status = 'confirmed' "
                                "ORDER BY length(stage_name) DESC LIMIT 1", (ev["id"],)).fetchone()
        # A published event's held edits (db/027): the Details form shows them; everything public shows the published.
        fv = dict(ev)
        for k, val in (ev.get("pending") or {}).items():
            fv[k] = datetime.fromisoformat(val) if k in ("starts_at", "ends_at") and val else val
        spec = {**DEFAULT_SPEC, **(draft["spec"] if draft else {})}         # what the Graphics form holds
        preview = {"label": spec["card_label"], "sub": fill(spec["sub_line"], ev), "accent": ACCENTS[spec["accent"]],
                   "intermission": fill(spec["intermission"], ev)}
        t = request.app.state.fresh_telemetry() if hasattr(request.app.state, "fresh_telemetry") else None
        on_air = (t or {}).get("package") or None       # what the engine reports it is drawing with: {"id": "pkg:rev:eventrev"}
        on_air_rev = None
        if on_air and on_air.get("id"):
            pid, _, rest = on_air["id"].partition(":")
            on_air_rev = (pid, int(rest.split(":")[0])) if rest.split(":")[0].isdigit() else None
        poster_v = hashlib.sha1(f"{poster_lineup}|{ev['title']}|{ev['starts_at']}".encode()).hexdigest()[:10]
        poster_cut = {}                                  # format -> names a too-long lineup leaves out of it
        if tab == "artwork" and poster_lineup:
            from .lineup_poster import FORMATS as PF, fit as poster_fit, tiers_from_text
            tiers_ = tiers_from_text(poster_lineup)
            poster_cut = {f: n for f in PF if (n := poster_fit(tiers_, f)[2])}
        return h.render(request, "studio.html", tab=tab, ev=ev, evs=evs, fv=fv, poster_v=poster_v, poster_cut=poster_cut, sample_name=(longest or {}).get("stage_name") or "Ensemble Nocturne für Elektronische Klangforschung", pkgs=pkgs, current=current, draft=draft, airs=airs, preview=preview, msg=msg, interest=ic, nregs=regs, poster_lineup=poster_lineup,
                        prog_end=prog_end, fillvals=fill_values(ev),
                        engine=bool(t), on_air_rev=on_air_rev,
                        reg_states=[("unpublished", "Not published"), ("open", "Open"), ("closed", "Closed"), ("withdrawn", "Withdrawn")],
                        now=datetime.now(timezone.utc),
                        accents=ACCENTS, default_spec=DEFAULT_SPEC)

    @app.get("/staff/events/{slug}")
    def studio_details(request: Request, slug: str, msg: str = ""):
        return studio(request, slug, msg, "details")

    def tab_route(t):
        @app.get(f"/staff/events/{{slug}}/{t}")
        def studio_tab(request: Request, slug: str, msg: str = ""):
            return studio(request, slug, msg, t)
    for t in TABS:
        tab_route(t)


    def continuity_back(slug, msg):
        return RedirectResponse(f"/staff/events/{slug}/continuity?"+urlencode({"msg":msg}),status_code=303)

    def continuity_actor(request):
        v=h.staff_viewer(request)
        if not v:
            return None
        return v if set(app.state.staff_nav(v["email"])["roles"]) & {"director","programming","broadcast"} else None

    # The planning roster is deliberately never consumed by the automatic engine.
    # File identity and destination-specific eligibility still need engine acknowledgment.
    @app.get("/staff/events/{slug}/continuity")
    def continuity_page(request: Request,slug: str,msg: str=""):
        v=continuity_actor(request)
        if not v:
            return RedirectResponse("/login?staff_login=true",status_code=303)
        with h.db() as c:
            ev=c.execute("SELECT * FROM event WHERE slug=%s",(slug,)).fetchone()
            if not ev:
                return RedirectResponse("/staff/programme",status_code=303)
            policy=c.execute("SELECT * FROM event_continuity WHERE event_id=%s",(ev["id"],)).fetchone()
            assets=c.execute("SELECT u.id,u.filename,u.check_facts,r.stage_name FROM upload u JOIN event_registration r ON r.id=u.registration_id "
                             "WHERE r.event_id=%s AND r.status='confirmed' AND u.kind='recording' AND u.status='received' "
                             "AND u.technical_status='approved' AND u.rights_status='approved' AND u.rights_live "
                             "AND left(r.format::text,3) <> 'vj_' ORDER BY r.stage_name,u.version DESC",(ev["id"],)).fetchall()
            standby=c.execute("SELECT b.*,u.filename,u.check_facts,r.stage_name,(r.status='confirmed' AND u.status='received' "
                              "AND u.technical_status='approved' AND u.rights_status='approved' AND u.rights_live) AS eligible "
                              "FROM event_standby b JOIN upload u ON u.id=b.upload_id JOIN event_registration r ON r.id=u.registration_id "
                              "WHERE b.event_id=%s ORDER BY b.priority",(ev["id"],)).fetchall()
        tel=app.state.fresh_telemetry() or {}
        sources={k:v for k,v in tel.get("sources",{}).items() if k.startswith("file:") and v.get("audio")}
        # Each staged file by the set it belongs to (round-12 review: the engine's own name, "Recorded · a", left the
        # operator guessing which file it was when a set fails).
        with h.db() as c:
            src_names={r["source"]:r["name"] for r in c.execute(
                "SELECT s.source, coalesce(g.stage_name, s.title) AS name FROM programme_slot s LEFT JOIN event_registration g ON g.id=s.registration_id "
                "WHERE s.event_id=%s AND s.status='planned' AND s.source LIKE 'file:%%'",(ev["id"],)).fetchall()}
        with h.db() as c:
            evs=c.execute("SELECT slug, title, starts_at FROM event ORDER BY starts_at DESC LIMIT 12").fetchall()
        return h.render(request,"continuity.html",tab="continuity",ev=ev,evs=evs,policy=policy,assets=assets,standby=standby,sources=sources,src_names=src_names,online=bool(tel),msg=msg)

    @app.post("/staff/events/{slug}/continuity")
    def continuity_save(request: Request,slug: str,csrf: str=Form(""),action: str=Form("notes"),
                        expected_revision: int=Form(0),station_notes: str=Form(""),upload_id: str=Form(""),
                        standby_id: str=Form(""),source_id: str=Form(""),priority: int=Form(1),
                        destination_scope: str=Form(""),restrictions: str=Form(""),mode: str=Form("manual")):
        v=continuity_actor(request)
        if not v or not h.csrf_ok(request,csrf):
            return RedirectResponse("/login?staff_login=true",status_code=303)
        if mode!="manual":
            return JSONResponse({"error":"Automatic standby selection is disabled for this pilot."},422)
        if action not in ("notes","add","replace","remove"):
            return JSONResponse({"error":"Unknown action."},422)
        try:
            with h.db() as c,c.transaction():
                ev=c.execute("SELECT id FROM event WHERE slug=%s FOR UPDATE",(slug,)).fetchone()
                if not ev:
                    return JSONResponse({"error":"Event not found."},404)
                policy=c.execute("SELECT revision FROM event_continuity WHERE event_id=%s",(ev["id"],)).fetchone()
                rev=policy["revision"] if policy else 0
                if rev!=expected_revision:
                    raise ValueError("Continuity plan changed. Reload before saving.")
                if action in ("add","replace"):
                    if action=="replace" and not UUID.fullmatch(standby_id):
                        raise ValueError("Choose an existing standby to replace.")
                    if action=="add" and standby_id:
                        raise ValueError("Use Replace to change an existing standby.")
                    if not UUID.fullmatch(upload_id) or not re.fullmatch(r"file:[A-Za-z0-9_.-]{1,100}",source_id) or not 1<=priority<=99 or not 2<=len(destination_scope.strip())<=500 or len(restrictions)>500:
                        raise ValueError("Choose an approved recording, file source, priority and permitted destination.")
                    asset=c.execute("SELECT u.id,u.staff_uploaded_by,u.destination_scope FROM upload u JOIN event_registration r ON r.id=u.registration_id "
                                    "WHERE u.id=%s AND r.event_id=%s AND r.status='confirmed' AND u.kind='recording' AND u.status='received' "
                                    "AND u.technical_status='approved' AND u.rights_status='approved' AND u.rights_live "
                                    "AND left(r.format::text,3) <> 'vj_'",(upload_id,ev["id"])).fetchone()
                    if not asset:
                        raise ValueError("Recording is not cleared for this event.")
                    if asset["staff_uploaded_by"] and destination_scope.strip()!=asset["destination_scope"]:
                        raise ValueError("Use the exact recorded destination scope; resolve rights separately.")
                    tel=app.state.fresh_telemetry() or {}
                    if not tel.get("sources",{}).get(source_id,{}).get("audio"):
                        raise ValueError("File source is not reported by the engine. Stage it first.")
                    if action=="replace":
                        changed=c.execute("UPDATE event_standby SET upload_id=%s,source_id=%s,priority=%s,destination_scope=%s,"
                                          "owner_email=%s,restrictions=%s WHERE id=%s AND event_id=%s RETURNING id",
                                          (upload_id,source_id,priority,destination_scope.strip(),v["email"],restrictions.strip(),standby_id,ev["id"])).fetchone()
                        if not changed:
                            raise ValueError("Standby not found in this event.")
                    else:
                        c.execute("INSERT INTO event_standby(event_id,upload_id,source_id,priority,destination_scope,owner_email,restrictions) "
                                  "VALUES (%s,%s,%s,%s,%s,%s,%s)",(ev["id"],upload_id,source_id,priority,destination_scope.strip(),v["email"],restrictions.strip()))
                elif action=="remove":
                    if not UUID.fullmatch(standby_id) or not c.execute("DELETE FROM event_standby WHERE id=%s AND event_id=%s RETURNING id",(standby_id,ev["id"])).fetchone():
                        raise ValueError("Standby not found.")
                elif len(station_notes)>1000:
                    raise ValueError("Continuity notes must be at most 1000 characters.")
                notes=station_notes.strip() if action=="notes" else None
                c.execute("INSERT INTO event_continuity(event_id,revision,station_notes,updated_by) VALUES (%s,1,coalesce(%s,''),%s) "
                          "ON CONFLICT(event_id) DO UPDATE SET revision=event_continuity.revision+1,station_notes=coalesce(%s,event_continuity.station_notes),"
                          "updated_by=EXCLUDED.updated_by,updated_at=now()",(ev["id"],notes,v["email"],notes))
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",(v["email"],f"event:{ev['id']}",f"manual continuity plan revision {rev+1}: {action}"))
                c.execute("UPDATE event SET history = history || %s::jsonb WHERE id = %s",          # the event's own history too
                          (json.dumps([{"at": datetime.now(timezone.utc).isoformat(), "by": v["email"],
                                        "what": f"continuity plan revision {rev+1}: " + {"notes": "notes saved", "add": "standby added",
                                                "replace": "standby replaced", "remove": "standby removed"}[action]}]), ev["id"]))
        except (ValueError,psycopg.errors.UniqueViolation) as exc:
            return continuity_back(slug,str(exc) if isinstance(exc,ValueError) else "That recording or priority is already assigned.")
        return continuity_back(slug,"Planning revision saved. Manual take only; verify actual source and rights in Master Control.")

    @app.get("/staff/events")
    def studio_home(request: Request, event: str = ""):
        """Event Studio's own menu entry (Director, 21 Dec): the next show's studio, or the latest show's; with ?event=
        (the shared show picker), that show's."""
        if not h.staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        if re.fullmatch(r"[a-z0-9-]{1,61}", event or ""):
            return RedirectResponse(f"/staff/events/{event}", status_code=303)
        with h.db() as c:
            ev = c.execute("SELECT slug FROM event WHERE starts_at > now() - interval '12 hours' ORDER BY starts_at LIMIT 1").fetchone() \
                or c.execute("SELECT slug FROM event ORDER BY starts_at DESC LIMIT 1").fetchone()
        return RedirectResponse(f"/staff/events/{ev['slug']}" if ev else "/staff/programme", status_code=303)

    @app.post("/staff/events/{slug}")
    def studio_save(request: Request, slug: str, csrf: str = Form(""), action: str = Form("save"),
                    title: str = Form(""), subtitle: str = Form(""), series: str = Form(""), edition: str = Form(""),
                    description: str = Form(""), public_slug: str = Form(""), starts: str = Form(""), ends: str = Form(""),
                    package: str = Form(""), tab: str = Form("")):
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
                    return back(slug, "Not saved: check the start and end.")
                ps = (public_slug or ev["public_slug"]).strip().lower()
                if not SLUG.match(ps):
                    return back(slug, "Not saved: public link: lowercase letters, digits and hyphens.")
                if e and e <= s:
                    return back(slug, "Not saved: the end must be after the start.")
                if not 1 <= len(title.strip()) <= 80:
                    return back(slug, "Not saved: title: 1 to 80 characters.")
                if c.execute("SELECT 1 FROM event WHERE public_slug = %s AND id <> %s", (ps, ev["id"])).fetchone():
                    return back(slug, "Not saved: that public link is already used by another event.")
                pkg_id, pkg_rev = None, None
                if package:
                    pid, _, rev = package.partition(":")
                    if UUID.fullmatch(pid) and rev.isdigit() and c.execute(
                            "SELECT 1 FROM graphics_revision WHERE package_id = %s AND revision = %s", (pid, int(rev))).fetchone():
                        pkg_id, pkg_rev = pid, int(rev)
                changed = {k: str(ev[k]) for k, nv in (("title", title.strip()), ("public_slug", ps), ("starts_at", s))
                           if ev[k] != nv}
                # The history says what changed, from and to (round-11 review: four identical "edited" lines; most
                # fields were not recorded). Long text is recorded as changed, not copied.
                when = lambda d: d.astimezone(PT).strftime("%a %-d %b %Y, %-I:%M %p") if d else "none"
                new_ed = int(edition) if edition.isdigit() and int(edition) > 0 else None
                diff = {k: [a, b] for k, a, b in (
                    ("title", ev["title"], title.strip()), ("subtitle", ev["subtitle"] or "", subtitle.strip()[:120]),
                    ("series", ev["series"] or "", series.strip()[:80]), ("edition", ev["edition"], new_ed),
                    ("public link", ev["public_slug"], ps), ("starts", when(ev["starts_at"]), when(s)), ("ends", when(ev["ends_at"]), when(e)),
                    ("graphics", f"r{ev['graphics_revision']}" if ev["graphics_package_id"] else "CLUB66 default",
                     f"r{pkg_rev}" if pkg_id else "CLUB66 default")) if a != b}
                if (ev["description"] or "") != description.strip()[:2000]:
                    diff["description"] = "changed"
                if ev["publish_state"] == "published":
                    # Against what the editor saw (published values with any held edits), so the history says what this
                    # save changed, including taking a held edit back (round-11 re-score: a bare "edited").
                    seen = dict(ev)
                    for k, val in (ev.get("pending") or {}).items():
                        seen[k] = datetime.fromisoformat(val) if k in ("starts_at", "ends_at") and val else val
                    diff = {k: [a, b] for k, a, b in (
                        ("title", seen["title"], title.strip()), ("subtitle", seen["subtitle"] or "", subtitle.strip()[:120]),
                        ("series", seen["series"] or "", series.strip()[:80]), ("edition", seen["edition"], new_ed),
                        ("public link", seen["public_slug"], ps), ("starts", when(seen["starts_at"]), when(s)), ("ends", when(seen["ends_at"]), when(e)),
                        ("graphics", f"r{ev['graphics_revision']}" if ev["graphics_package_id"] else "CLUB66 default",
                         f"r{pkg_rev}" if pkg_id else "CLUB66 default")) if a != b}
                    if (seen["description"] or "") != description.strip()[:2000]:
                        diff["description"] = "changed"
                    # Held, not public (round-11 reviews; addendum 03): club66.tv keeps the published version until
                    # someone publishes the changes. The graphics choice has its own approval and applies now.
                    new = {"title": title.strip(), "subtitle": subtitle.strip()[:120] or None, "series": series.strip()[:80] or None,
                           "edition": new_ed, "description": description.strip()[:2000] or None, "public_slug": ps,
                           "starts_at": s, "ends_at": e}
                    held = {k: (val.isoformat() if isinstance(val, datetime) else val) for k, val in new.items() if val != ev[k]}
                    was = {k: val for k, val in (ev.get("pending") or {}).items() if k != "flyer"}
                    if (ev.get("pending") or {}).get("flyer"):
                        held_all = {**held, "flyer": ev["pending"]["flyer"]}
                    else:
                        held_all = held
                    c.execute("UPDATE event SET pending = %s, graphics_package_id = %s, graphics_revision = %s WHERE id = %s",
                              (Jsonb(held_all) if held_all else None, pkg_id, pkg_rev, ev["id"]))
                    if held == was and "graphics" not in diff:
                        return back(slug, "Saved: nothing had changed.")
                    what = ("edited (held until published)" if held else
                            "edited: back to the published version, nothing held" if was else "edited")
                    log(c, ev["id"], v["email"], what, {"changed": diff} if diff else None, bump=not held)
                    return back(slug, "Saved, not public yet: “Publish changes” puts them on club66.tv." if held else "Saved.")
                # A published event edited stays published only for details; its time or link moving needs re-approval.
                state = ev["publish_state"]
                if state in ("approved", "published") and ({"starts_at", "public_slug"} & set(changed)):
                    state = "draft"
                c.execute("UPDATE event SET title=%s, subtitle=%s, series=%s, edition=%s, description=%s, public_slug=%s, "
                          "starts_at=%s, ends_at=%s, graphics_package_id=%s, graphics_revision=%s, publish_state=%s, pending=NULL, "
                          "approved_at = CASE WHEN %s = 'draft' THEN NULL ELSE approved_at END WHERE id=%s",
                          (title.strip(), subtitle.strip()[:120] or None, series.strip()[:80] or None,
                           int(edition) if edition.isdigit() and int(edition) > 0 else None, description.strip()[:2000] or None,
                           ps, s, e, pkg_id, pkg_rev, state, state, ev["id"]))
                if not diff:
                    return back(slug, "Saved: nothing had changed.")
                log(c, ev["id"], v["email"], "edited", {"changed": diff})
                return back(slug, "Saved." + (" Time or link changed: approve and publish again." if state != ev["publish_state"] else ""))
            if action == "approve" and ev["publish_state"] in ("draft", "withdrawn"):
                c.execute("UPDATE event SET publish_state='approved', approved_by=%s, approved_at=now() WHERE id=%s", (v["email"], ev["id"]))
                log(c, ev["id"], v["email"], "approved")
                return back(slug, "Approved: not public yet. Publish puts it on club66.tv.", tab)
            elif action == "publish" and ev["publish_state"] == "approved":
                c.execute("UPDATE event SET publish_state='published', published_at=now() WHERE id=%s", (ev["id"],))
                log(c, ev["id"], v["email"], "published")
                return back(slug, "Published on club66.tv.", tab)
            elif action == "withdraw" and ev["publish_state"] in ("approved", "published"):
                c.execute("UPDATE event SET publish_state='withdrawn' WHERE id=%s", (ev["id"],))
                log(c, ev["id"], v["email"], "withdrawn")
                return back(slug, "Taken off club66.tv.", tab)
            elif action == "publish_changes" and ev.get("pending"):
                pend = ev["pending"]
                if pend.get("public_slug") and c.execute("SELECT 1 FROM event WHERE public_slug = %s AND id <> %s",
                                                         (pend["public_slug"], ev["id"])).fetchone():
                    return back(slug, "Not published: that public link is now used by another event.", tab)
                cols = [k for k in ("title", "subtitle", "series", "edition", "description", "public_slug", "starts_at", "ends_at") if k in pend]
                c.execute("UPDATE event SET " + ", ".join([f"{k} = %s" for k in cols] + ["pending = NULL"]) + " WHERE id = %s",
                          [*(pend[k] for k in cols), ev["id"]])
                if pend.get("flyer") == "replace":
                    c.execute("UPDATE event SET flyer = pending_flyer, flyer_share = pending_flyer_share, flyer_w = pending_flyer_w, "
                              "flyer_h = pending_flyer_h, flyer_version = flyer_version + 1 WHERE id = %s", (ev["id"],))
                elif pend.get("flyer") == "remove":
                    c.execute("UPDATE event SET flyer = NULL, flyer_share = NULL, flyer_version = 0 WHERE id = %s", (ev["id"],))
                c.execute("UPDATE event SET pending_flyer = NULL, pending_flyer_share = NULL, pending_flyer_w = NULL, pending_flyer_h = NULL "
                          "WHERE id = %s", (ev["id"],))
                log(c, ev["id"], v["email"], "published changes", {"changed": {k: "changed" for k in cols + (["flyer"] if pend.get("flyer") else [])}})
                return back(slug, "Changes published on club66.tv.", tab)
            elif action == "discard_changes" and ev.get("pending"):
                c.execute("UPDATE event SET pending = NULL, pending_flyer = NULL, pending_flyer_share = NULL, pending_flyer_w = NULL, "
                          "pending_flyer_h = NULL WHERE id = %s", (ev["id"],))
                log(c, ev["id"], v["email"], "discarded unpublished changes", None, bump=False)
                return back(slug, "Unpublished changes discarded.", tab)
            elif action == "duplicate":
                # The one next-show action (round-9 review: two with different dates and copies): Programme's.
                new = app.state.make_next_show(c, ev, "", v["email"])
                return back(new["slug"], "Next show made: check the date, then approve and publish.")
        return back(slug, "", tab)

    @app.post("/staff/events/{slug}/flyer")
    async def flyer_save(request: Request, slug: str, csrf: str = Form(""), action: str = Form("upload"),
                         flyer: UploadFile = File(None)):
        """Upload or replace the event's flyer, or remove it. Re-encoded here (no metadata, at most 2000 px), with a
        1200x630 share image made from it. A published event shows the new one at once, at a new address."""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            ev = c.execute("SELECT id, flyer_version, publish_state FROM event WHERE slug = %s", (slug,)).fetchone()
            if not ev:
                return RedirectResponse("/staff/programme", status_code=303)
            if ev["publish_state"] == "published":
                # Held like the Details fields (round-11 fourth review: the flyer went public at once while the rest
                # waited for "Publish changes").
                if action == "remove":
                    hold_flyer(c, ev["id"], None)
                    log(c, ev["id"], v["email"], "flyer removal held until published", None, bump=False)
                    return back(slug, "Saved, not public yet: “Publish changes” takes the flyer off club66.tv.", "artwork")
                data = await flyer.read(FLYER_MAX + 1) if flyer and flyer.filename else b""
                if not data:
                    return back(slug, "Choose an image first.", "artwork")
                if len(data) > FLYER_MAX:
                    return back(slug, "That image is over 15 MB.", "artwork")
                try:
                    made = prepare_flyer(data)
                except ValueError as e:
                    return back(slug, f"Flyer refused: {e}.", "artwork")
                hold_flyer(c, ev["id"], made)
                log(c, ev["id"], v["email"], "flyer held until published", {"size": f"{made[2]}x{made[3]}"}, bump=False)
                return back(slug, "Saved, not public yet: “Publish changes” puts the new flyer on club66.tv.", "artwork")
            if action == "remove":
                c.execute("UPDATE event SET flyer = NULL, flyer_share = NULL, flyer_version = 0 WHERE id = %s", (ev["id"],))
                log(c, ev["id"], v["email"], "flyer removed")
                return back(slug, "Flyer removed.", "artwork")
            data = await flyer.read(FLYER_MAX + 1) if flyer and flyer.filename else b""
            if not data:
                return back(slug, "Choose an image first.", "artwork")
            if len(data) > FLYER_MAX:
                return back(slug, "That image is over 15 MB.", "artwork")
            try:
                full, share, w, hh = prepare_flyer(data)
            except ValueError as e:
                return back(slug, f"Flyer refused: {e}.", "artwork")
            c.execute("UPDATE event SET flyer = %s, flyer_share = %s, flyer_version = flyer_version + 1, flyer_w = %s, flyer_h = %s "
                      "WHERE id = %s", (full, share, w, hh, ev["id"]))
            log(c, ev["id"], v["email"], "flyer replaced" if ev["flyer_version"] else "flyer added", {"size": f"{w}x{hh}"})
        return back(slug, "Flyer saved. club66.tv and share links use it now.", "artwork")

    @app.get("/staff/events/{slug}/flyer.jpg")
    def flyer_preview(request: Request, slug: str, kind: str = "flyer"):
        if not h.staff_viewer(request):
            return Response(status_code=403)
        with h.db() as c:
            col = {"share": "flyer_share", "pending": "pending_flyer"}.get(kind, "flyer")
            r = c.execute(f"SELECT {col} AS img FROM event WHERE slug = %s", (slug,)).fetchone()
        if not r or not r["img"]:
            return Response(status_code=404)
        return Response(bytes(r["img"]), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})

    # ---- lineup poster template (Director, 12 Dec): modelled on the TWO YEARS poster, filled from the programme
    def poster_default(c, ev) -> str:
        """The confirmed artists in running order, one tier: staff then split them into tiers."""
        rows = c.execute("SELECT r.stage_name FROM event_registration r LEFT JOIN programme_slot s ON s.registration_id = r.id "
                         "AND s.lane = 'music' AND s.status = 'planned' WHERE r.event_id = %s AND r.status = 'confirmed' "
                         "ORDER BY s.starts_at NULLS LAST, r.slot_starts_at NULLS LAST, r.stage_name", (ev["id"],)).fetchall()
        seen = []
        for r in rows:
            if r["stage_name"] not in seen:
                seen.append(r["stage_name"])
        return "\n".join(seen)

    def poster_bytes(ev, text, fmt: str = "post") -> bytes:
        from .lineup_poster import footer_text, kicker_text, lineup_poster, tiers_from_text
        return lineup_poster(kicker_text(ev["title"]), tiers_from_text(text),
                             footer_text(ev["starts_at"], ev.get("display_tz") or "America/Los_Angeles"), fmt)

    @app.get("/staff/events/{slug}/poster.jpg")
    def poster_preview(request: Request, slug: str, format: str = "post"):
        if not h.staff_viewer(request):
            return Response(status_code=403)
        with h.db() as c:
            ev = c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()
            if not ev:
                return Response(status_code=404)
            text = ev["poster_lineup"] if ev["poster_lineup"] is not None else poster_default(c, ev)
        from .lineup_poster import FORMATS
        if format not in FORMATS:
            return Response(status_code=404)
        return Response(poster_bytes(ev, text, format), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})

    @app.post("/staff/events/{slug}/poster")
    def poster_save(request: Request, slug: str, csrf: str = Form(""), lineup: str = Form(""), action: str = Form("save")):
        """Save the poster's lineup (tiers), and with action=flyer make the poster the event's flyer."""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        text = "\n".join(line.rstrip() for line in lineup.replace("\r", "").split("\n"))[:4000]
        with h.db() as c:
            ev = c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()
            if not ev:
                return RedirectResponse("/staff/programme", status_code=303)
            if action == "reset":
                c.execute("UPDATE event SET poster_lineup = NULL WHERE id = %s", (ev["id"],))
                return back(slug, "Poster lineup reset to the programme.", "artwork")
            c.execute("UPDATE event SET poster_lineup = %s WHERE id = %s", (text, ev["id"]))
            if action != "flyer":
                log(c, ev["id"], v["email"], "poster lineup saved")
                return back(slug, "Poster lineup saved. The preview shows it.", "artwork")
            from .lineup_poster import tiers_from_text
            if not tiers_from_text(text):
                return back(slug, "Add at least one name before making the flyer.", "artwork")
            made = prepare_flyer(poster_bytes(ev, text))
            if ev["publish_state"] == "published":
                hold_flyer(c, ev["id"], made)
                log(c, ev["id"], v["email"], "flyer from the lineup poster held until published", {"size": f"{made[2]}x{made[3]}"}, bump=False)
                return back(slug, "Saved, not public yet: “Publish changes” puts the poster on club66.tv as the flyer.", "artwork")
            full, share, w, hh = made
            c.execute("UPDATE event SET flyer = %s, flyer_share = %s, flyer_version = flyer_version + 1, flyer_w = %s, flyer_h = %s "
                      "WHERE id = %s", (full, share, w, hh, ev["id"]))
            log(c, ev["id"], v["email"], "flyer made from the lineup poster", {"size": f"{w}x{hh}"})
        return back(slug, "Flyer made from the lineup poster. club66.tv and share links use it now.", "artwork")

    @app.post("/staff/graphics")
    def package_save(request: Request, csrf: str = Form(""), package_id: str = Form(""), name: str = Form(""),
                     kind: str = Form("bespoke"), card_label: str = Form(""), sub_line: str = Form(""),
                     intermission: str = Form(""), accent: str = Form("ink"), auto_card_s: str = Form("20"),
                     auto_card_every_min: str = Form("0"), upnext_window_min: str = Form("0"),
                     upnext_every_min: str = Form("4"),
                     action: str = Form("save"), revision: str = Form(""), event: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        ret = (lambda m: back(event, m, "graphics")) if event else (lambda m: RedirectResponse("/staff/programme", status_code=303))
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
            evrow = c.execute("SELECT id FROM event WHERE slug = %s", (event,)).fetchone() if event else None
            if action == "approve" and UUID.fullmatch(package_id) and revision.isdigit():
                done = c.execute("UPDATE graphics_revision SET approved_by=%s, approved_at=now() WHERE package_id=%s AND revision=%s "
                                 "AND approved_at IS NULL RETURNING 1", (v["email"], package_id, int(revision))).fetchone()
                if done and evrow:       # round-11 review: approvals were in no history
                    log(c, evrow["id"], v["email"], f"graphics revision {revision} approved for air")
                return ret(f"Graphics revision {revision} approved.")
            spec, errs = clean_spec(dict(card_label=card_label, sub_line=sub_line, intermission=intermission,
                                         accent=accent, auto_card_s=auto_card_s,
                                         auto_card_every_min=auto_card_every_min,
                                         upnext_window_min=upnext_window_min, upnext_every_min=upnext_every_min))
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
            chosen = False
            if evrow:
                log(c, evrow["id"], v["email"], f"graphics revision {rev} saved (not approved yet)", None, bump=False)
                # The new revision becomes the show's choice only where that changes nothing on air: the show had no
                # package, or its choice was not approved (the engine draws the station default either way).
                chosen = bool(c.execute(
                    "UPDATE event e SET graphics_package_id = %s, graphics_revision = %s WHERE e.id = %s AND (e.graphics_package_id IS NULL "
                    "OR (e.graphics_package_id = %s AND NOT EXISTS (SELECT 1 FROM graphics_revision r WHERE r.package_id = e.graphics_package_id "
                    "AND r.revision = e.graphics_revision AND r.approved_at IS NOT NULL))) RETURNING 1",
                    (package_id, rev, evrow["id"], package_id)).fetchone())
        return ret(f"Graphics saved as revision {rev}; approve it before it can go on air." if chosen or not evrow else
                   f"Graphics saved as revision {rev}. The approved revision stays on air until you approve and take {rev}.")

    app.state.engine_package = engine_package
