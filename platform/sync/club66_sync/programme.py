"""Programme: independent music and visual timelines for a show (VJ scheduling addendum 02, 06).

Staff plan music and visual slots on two lanes of the same clock. Within a lane slots never overlap
(the database refuses); editing a slot in one lane never changes the other. Every change is a new
revision with who, when and why, and the contributor is told when their slot moves or is cancelled.
The engine receives the upcoming schedule with its telemetry and reports which slot it actually
carried out on each lane, which becomes the slot's actual start and end.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import psycopg
from fastapi import Form, Request
from fastapi.responses import JSONResponse, RedirectResponse
from urllib.parse import urlencode

PT = ZoneInfo("America/Los_Angeles")
UUID = re.compile(r"[0-9a-f-]{36}")
VISUAL_SPECIAL = re.compile(r"^visual:(auto|signal|collection:[A-Za-z0-9_-]{1,40})$")
CONTRIBUTIONS = {"local_live": "Live in the room", "remote_live": "Live (remote)",
                 "exclusive_recorded": "Recorded for CLUB66", "archive_recorded": "From the archive"}
PUBLIC_LABEL = {"local_live": "Live", "remote_live": "Live", "exclusive_recorded": "Recorded", "archive_recorded": "Archive"}


def infer_contribution(source: str) -> str:
    """Default when staff do not choose: a live input is remote live, a file is a recording made for CLUB66."""
    return "remote_live" if source.startswith("live/") else "exclusive_recorded" if source.startswith("file:") else "remote_live"


SOURCE = re.compile(r"^[a-z]+[:/][A-Za-z0-9_.:/-]{1,100}$")


def second_to_last_friday(year: int, month: int) -> int:
    """Day of the month of its second-to-last Friday (the CLUB66 cadence, spec V2 01)."""
    import calendar
    fridays = [d for d, wd in calendar.Calendar().itermonthdays2(year, month) if d and wd == 4]
    return fridays[-2]


def next_show(after: datetime) -> datetime:
    """The next second-to-last Friday at 19:00 Pacific strictly after `after`."""
    y, m = after.astimezone(PT).year, after.astimezone(PT).month
    for _ in range(14):
        start = datetime(y, m, second_to_last_friday(y, m), 19, 0, tzinfo=PT)
        if start > after:
            return start
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    raise ValueError("no show date found")


def _redirect(url):
    return RedirectResponse(url, status_code=303)



def running_order_plan(event, slots, selected, operation, minutes, timing, now):
    """Pure preview. Preserve contribution identity and gaps; never move a started slot."""
    ordered = sorted(slots, key=lambda r: (r["starts_at"], str(r["id"])))
    by_id = {str(r["id"]): r for r in ordered}
    if selected not in by_id or operation not in ("up", "down", "resize"):
        raise ValueError("Choose an existing slot and operation.")
    i = next(i for i,r in enumerate(ordered) if str(r["id"]) == selected)
    def locked(r):
        return r["actual_start"] is not None or r["actual_end"] is not None or r["starts_at"] <= now + timedelta(minutes=1)
    if locked(ordered[i]):
        raise ValueError("Started, completed and imminent slots are locked.")
    times = {str(r["id"]): (r["starts_at"], r["ends_at"]) for r in ordered}
    if operation in ("up", "down"):
        j = i + (-1 if operation == "up" else 1)
        if not 0 <= j < len(ordered) or locked(ordered[j]):
            raise ValueError("There is no editable adjacent slot.")
        first, second = sorted((i,j))
        a,b = ordered[first],ordered[second]
        da,db = a["ends_at"]-a["starts_at"], b["ends_at"]-b["starts_at"]
        gap = b["starts_at"]-a["ends_at"]
        start = a["starts_at"]
        times[str(b["id"])] = (start,start+db)
        start2 = start+db+gap
        times[str(a["id"])] = (start2,start2+da)
    else:
        if timing not in ("keep","ripple") or not 5 <= minutes <= 360:
            raise ValueError("Choose a duration from 5 to 360 minutes and a timing policy.")
        row = ordered[i]
        end = row["starts_at"]+timedelta(minutes=minutes)
        delta = end-row["ends_at"]
        times[selected] = (row["starts_at"],end)
        if timing == "ripple":
            for r in ordered[i+1:]:
                if locked(r):
                    raise ValueError("A following slot is locked.")
                times[str(r["id"])] = (r["starts_at"]+delta,r["ends_at"]+delta)
    planned = sorted(((key,*value) for key,value in times.items()),key=lambda x:x[1])
    ceiling = event.get("ends_at") or max(r["ends_at"] for r in ordered)
    changes = []
    for n,(key,start,end) in enumerate(planned):
        if end <= start or (n and start < planned[n-1][2]):
            raise ValueError("The revised order overlaps another slot. Choose ripple or a shorter duration.")
        r = by_id[key]
        if times[key] != (r["starts_at"],r["ends_at"]):
            if locked(r) or start <= now+timedelta(minutes=1):
                raise ValueError("A changed slot is locked or too close to transmission.")
            if start < event["starts_at"] or end > ceiling:
                raise ValueError("The revised slot exceeds the event window. Extend the event separately first.")
            if r.get("registration_id") and (r.get("registration_event") != event["id"] or r.get("registration_status") != "confirmed"):
                raise ValueError("Changed contributor slots require a confirmed registration for this event.")
            changes.append({"id":key,"name":r.get("title") or r.get("stage_name") or r["source"],
                            "old_start":r["starts_at"],"old_end":r["ends_at"],"start":start,"end":end,
                            "revision":r["revision"]})
    if not changes:
        raise ValueError("No changes to save.")
    return changes


def running_order_revision(event, rows, lane):
    # All rows on this lane, including actuals and source identity; a stale preview is refused.
    fields = ("id","revision","starts_at","ends_at","actual_start","actual_end","source","registration_id","registration_status","registration_event","title")
    snapshot = [str(event["id"]),lane,str(event["starts_at"]),str(event.get("ends_at")),
                [[str(r.get(k)) for k in fields] for r in rows]]
    return hashlib.sha256(json.dumps(snapshot,separators=(",",":")).encode()).hexdigest()

def add_programme_routes(app, h) -> None:
    """h: db, render, csrf_ok, staff_viewer, notify, base_url, telemetry()."""

    def schedule(c) -> list[dict]:
        rows = c.execute(
            "SELECT s.id, s.lane, s.starts_at, s.ends_at, s.source, s.revision, s.contribution, coalesce(s.title, r.stage_name) AS name, "
            "r.stage_name AS contributor "
            "FROM programme_slot s LEFT JOIN event_registration r ON r.id = s.registration_id "
            "WHERE s.status = 'planned' AND s.ends_at > now() - interval '1 hour' AND s.starts_at < now() + interval '24 hours' "
            "ORDER BY s.starts_at").fetchall()
        return [{"id": str(r["id"]), "lane": r["lane"], "start": r["starts_at"].timestamp(), "end": r["ends_at"].timestamp(),
                 "source": r["source"], "rev": r["revision"], "name": r["name"],
                 "format": r["contribution"] or infer_contribution(r["source"]),
                 # The visuals credit names the contributor booked on a visual slot (addendum 06).
                 "credit": r["contributor"] if r["lane"] == "visual" else None} for r in rows]

    def record_actuals(c, timeline: dict | None, on_air: dict | None = None) -> None:
        """Record observed selection only, not attempted schedule keys or delivery proof.

        Older engines lack positive acknowledgement; leave history unverified rather
        than infer airtime. This records the observation time, not frame-exact airtime.
        """
        if not isinstance(timeline, dict) or not isinstance(on_air, dict) or on_air.get("stopped") is not False:
            return
        for lane, bus in (("music", "audio"), ("visual", "video")):
            state = timeline.get(lane)
            if not isinstance(state, dict) or state.get("held"):
                continue
            cur = state.get("current")
            if not isinstance(cur, dict) or not isinstance(cur.get("id"), str) or not UUID.fullmatch(cur["id"]):
                continue
            revision = cur.get("rev")
            if type(revision) is not int or revision < 1:
                continue
            key = f"{cur['id']}:{revision}"
            if state.get("confirmed") != key or state.get("applied") != key:
                continue
            row = c.execute("SELECT id, event_id, source FROM programme_slot WHERE id=%s AND lane=%s "
                            "AND revision=%s AND status='planned' AND starts_at <= now() AND ends_at > now() FOR UPDATE",
                            (cur["id"], lane, revision)).fetchone()
            if not row or row["source"] != cur.get("source"):
                continue
            expected = row["source"]
            if lane == "visual" and (expected == "visual:auto" or expected.startswith("visual:collection:")):
                expected = "visual:player"
            if on_air.get(bus) != expected:
                continue
            c.execute("UPDATE programme_slot SET actual_start=coalesce(actual_start, now()) WHERE id=%s", (row["id"],))
            c.execute("UPDATE programme_slot SET actual_end=coalesce(actual_end, now()) WHERE lane=%s AND id<>%s "
                      "AND actual_start IS NOT NULL AND actual_end IS NULL AND event_id=%s",
                      (lane, row["id"], row["event_id"]))

    app.state.programme_schedule = schedule
    app.state.programme_actuals = record_actuals

    def parse_pt(v: str) -> datetime | None:
        try:
            return datetime.fromisoformat(v).replace(tzinfo=PT) if v else None
        except ValueError:
            return None

    def valid_source(lane: str, src: str) -> bool:
        if lane == "visual" and VISUAL_SPECIAL.match(src):
            return True
        return bool(SOURCE.match(src)) and not src.startswith("visual:") and not src.startswith("safe")

    def tell(c, slot_id, what: str, expected_revision=None):
        r = c.execute("SELECT s.*, r.email, r.stage_name, e.title AS event_title FROM programme_slot s "
                      "JOIN event_registration r ON r.id = s.registration_id JOIN event e ON e.id = s.event_id "
                      "WHERE s.id = %s", (slot_id,)).fetchone()
        if not r or (expected_revision is not None and r["revision"] != expected_revision):
            return
        lane = "set" if r["lane"] == "music" else "visual slot"
        start = r["starts_at"].astimezone(PT).strftime("%A %-d %B, %-I:%M %p")
        end = r["ends_at"].astimezone(PT).strftime("%-I:%M %p PT")
        body = ([f"{r['stage_name']}, your {lane} for {r['event_title']} has been cancelled."] if what == "cancelled" else
                [f"{r['stage_name']}, your {lane} for {r['event_title']} is now {start} to {end}.",
                 "Your page shows it in your own time zone."])
        h.notify(c, f"slot:{slot_id}:{r['revision']}", "slot_changed", r["email"],
                 f"Your {lane} for {r['event_title']}: {what}", f"Your {lane} has {'been cancelled' if what == 'cancelled' else 'moved'}",
                 body, ("Your CLUB66 page", f"{h.base_url}/login"), r["registration_id"])

    @app.get("/staff/programme")
    def programme_page(request: Request, event: str | None = None, error: str = ""):
        if not h.staff_viewer(request):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            evs = c.execute("SELECT * FROM event ORDER BY starts_at DESC").fetchall()
            ev = next((e for e in evs if e["slug"] == event), evs[0] if evs else None)
            slots = c.execute("SELECT s.*, r.stage_name FROM programme_slot s LEFT JOIN event_registration r ON r.id = s.registration_id "
                              "WHERE s.event_id = %s AND s.status = 'planned' ORDER BY s.starts_at", (ev["id"],)).fetchall() if ev else []
            people = c.execute("SELECT id, stage_name, format, visuals, ingest_input FROM event_registration WHERE event_id = %s "
                               "AND status IN ('confirmed', 'registered') ORDER BY stage_name", (ev["id"],)).fetchall() if ev else []
        t = h.telemetry() or {}
        start = min([s["starts_at"] for s in slots] + ([ev["starts_at"]] if ev else []), default=None)
        end = max([s["ends_at"] for s in slots] + ([ev["starts_at"] + timedelta(hours=3)] if ev else []), default=None)
        return h.render(request, "programme.html", ev=ev, evs=evs, slots=slots, people=people, error=error,
                        contributions=CONTRIBUTIONS,
                        sources=t.get("sources") or {}, collections=t.get("collections") or [], timeline=t.get("timeline"),
                        span=(start, end), now=datetime.now(timezone.utc))


    @app.post("/staff/programme/running-order")
    def running_order(request: Request, csrf: str = Form(""), event_id: str = Form(""), lane: str = Form(""),
                      selected: str = Form(""), operation: str = Form(""), minutes: int = Form(60),
                      timing: str = Form("keep"), why: str = Form(""), expected: str = Form(""),
                      action: str = Form("preview")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request,csrf):
            return _redirect("/login?staff_login=true")
        roles = set(app.state.staff_nav(v["email"])["roles"]) if hasattr(app.state,"staff_nav") else set()
        allowed = {"director","programming","broadcast"} | ({"visuals"} if lane=="visual" else set())
        if not roles & allowed:
            return JSONResponse({"error":"Programme editing requires an authorized staff role."},403)
        if lane not in ("music","visual") or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",event_id):
            return JSONResponse({"error":"Choose an event and lane."},422)
        if action not in ("preview","apply"):
            return JSONResponse({"error":"Unknown action."},422)
        moved=[]
        with h.db() as c:
            try:
                with c.transaction():
                    ev=c.execute("SELECT * FROM event WHERE id=%s FOR UPDATE",(event_id,)).fetchone()
                    if not ev:
                        return JSONResponse({"error":"Event not found."},404)
                    back="/staff/programme?"+urlencode({"event":ev["slug"]})
                    rows=c.execute("SELECT s.*,r.stage_name,r.status AS registration_status,r.event_id AS registration_event "
                                   "FROM programme_slot s LEFT JOIN event_registration r ON r.id=s.registration_id "
                                   "WHERE s.event_id=%s AND s.lane=%s AND s.status='planned' ORDER BY s.starts_at,s.id FOR UPDATE OF s",
                                   (event_id,lane)).fetchall()
                    rev=running_order_revision(ev,rows,lane)
                    fields={"event_id":event_id,"lane":lane,"selected":selected,"operation":operation,"minutes":minutes,"timing":timing,"why":why.strip()[:200]}
                    preview_key=hashlib.sha256(json.dumps([rev,fields],sort_keys=True,separators=(",",":")).encode()).hexdigest()
                    if action=="apply" and expected!=preview_key:
                        raise ValueError("The running order or proposed change changed. Preview again before saving.")
                    changes=running_order_plan(ev,rows,selected,operation,minutes,timing,datetime.now(timezone.utc))
                    if action=="preview":
                        return h.render(request,"running_order_preview.html",ev=ev,changes=changes,fields=fields,expected=preview_key,back=back)
                    if not why.strip():
                        raise ValueError("Enter a reason for the schedule revision.")
                    # The immediate exclusion constraint prevents swaps by ordinary UPDATEs.
                    # Temporarily withdraw only affected rows INSIDE this transaction: no external
                    # reader can observe a gap, and every restored row must pass the constraint.
                    ids=[x["id"] for x in changes]
                    c.execute("UPDATE programme_slot SET status='cancelled' WHERE id=ANY(%s::uuid[])",(ids,))
                    now=datetime.now(timezone.utc)
                    for change in changes:
                        if change["start"]<=now+timedelta(minutes=1):
                            raise ValueError("The change is too close to transmission. Use manual continuity.")
                        history={"at":now.isoformat(),"by":v["email"],"what":"running_order_revision","why":why.strip()[:200],
                                 "from":[change["old_start"].isoformat(),change["old_end"].isoformat()],"revision":rev}
                        c.execute("UPDATE programme_slot SET status='planned',starts_at=%s,ends_at=%s,revision=revision+1,"
                                  "updated_by=%s,updated_at=now(),history=history||%s::jsonb WHERE id=%s",
                                  (change["start"],change["end"],v["email"],json.dumps([history]),change["id"]))
                        moved.append((change["id"],change["revision"]+1))
                    c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                              (v["email"],f"event:{event_id}",f"{lane} running order revised: {len(moved)} slots"))
            except (ValueError,psycopg.errors.ExclusionViolation) as exc:
                return _redirect(back+"&"+urlencode({"error":str(exc) if isinstance(exc,ValueError) else "Overlap detected; no changes saved."}))
            # Side effects occur only after successful commit, using the existing revision dedupe.
            for sid, revision in moved:
                tell(c,sid,"moved",revision)
        return _redirect(back)

    @app.post("/staff/programme/slots")
    def slot_save(request: Request, csrf: str = Form(""), event_id: str = Form(""), slot_id: str = Form(""),
                  lane: str = Form(""), start: str = Form(""), end: str = Form(""), source: str = Form(""),
                  registration_id: str = Form(""), title: str = Form(""), action: str = Form("save"), why: str = Form(""),
                  contribution: str = Form(""), expected_revision: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return _redirect("/login?staff_login=true")
        roles = set(app.state.staff_nav(v["email"])["roles"]) if hasattr(app.state,"staff_nav") else set()
        if not roles & ({"director","programming","broadcast"} | ({"visuals"} if lane=="visual" else set())):
            return JSONResponse({"error":"Programme editing requires an authorized staff role."},403)
        with h.db() as c, c.transaction():
            ev = c.execute("SELECT * FROM event WHERE id = %s FOR UPDATE", (event_id,)).fetchone() if UUID.fullmatch(event_id) else None
            if not ev:
                return _redirect("/staff/programme")
            back = f"/staff/programme?event={ev['slug']}"
            entry = {"at": datetime.now(timezone.utc).isoformat(), "by": v["email"], "why": why.strip()[:200] or None}
            old = None
            if slot_id:
                if not UUID.fullmatch(slot_id):
                    return _redirect(back+"&error=Invalid+slot.")
                old = c.execute("SELECT * FROM programme_slot WHERE id=%s AND event_id=%s FOR UPDATE",(slot_id,event_id)).fetchone()
                if not old or old["lane"] != lane or old["status"] != "planned":
                    return _redirect(back+"&error=Slot+not+available+in+this+lane.")
                if old["actual_start"] or old["actual_end"] or old["starts_at"] <= datetime.now(timezone.utc)+timedelta(minutes=1):
                    return _redirect(back+"&error=Started+completed+and+imminent+slots+are+locked.")
                if expected_revision != str(old["revision"]):
                    return _redirect(back+"&error=Slot+changed.+Reload+before+editing.")
            if action == "cancel" and old:
                c.execute("UPDATE programme_slot SET status = 'cancelled', revision = revision + 1, updated_by = %s, updated_at = now(), "
                          "history = history || %s::jsonb WHERE id = %s AND event_id = %s",
                          (v["email"], json.dumps([{**entry, "what": "cancelled"}]), slot_id, event_id))
                tell(c, slot_id, "cancelled")
                return _redirect(back)
            s, e = parse_pt(start), parse_pt(end)
            if lane not in ("music", "visual") or not s or not e or e <= s or s <= datetime.now(timezone.utc)+timedelta(minutes=1):
                return _redirect(back + "&error=" + "Check the lane, start and end.")
            if not valid_source(lane, source.strip()):
                return _redirect(back + "&error=" + "Choose a source that fits this lane.")
            reg = registration_id if UUID.fullmatch(registration_id or "") else None
            if registration_id and (not reg or not c.execute("SELECT 1 FROM event_registration WHERE id=%s AND event_id=%s AND status IN ('registered','confirmed')",(reg,event_id)).fetchone()):
                return _redirect(back+"&error=Contributor+must+belong+to+this+event.")
            contrib = contribution if contribution in CONTRIBUTIONS else infer_contribution(source.strip())
            if contrib.endswith("_recorded") and source.strip().startswith("live/"):
                return _redirect(back + "&error=" + "A recorded set plays from a file: choose its recorded source, or mark the slot live.")
            try:
                with c.transaction():
                    if UUID.fullmatch(slot_id):
                        c.execute("UPDATE programme_slot SET starts_at = %s, ends_at = %s, source = %s, registration_id = %s, title = %s, "
                                  "contribution = %s, revision = revision + 1, updated_by = %s, updated_at = now(), history = history || %s::jsonb WHERE id = %s",
                                  (s, e, source.strip(), reg, title.strip() or None, contrib, v["email"],
                                   json.dumps([{**entry, "what": "changed", "from": [old["starts_at"].isoformat(), old["ends_at"].isoformat(), old["source"]]}]),
                                  slot_id))
                        if (old["starts_at"], old["ends_at"]) != (s, e):
                            tell(c, slot_id, "moved")
                    else:
                        c.execute("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, title, contribution, updated_by, history) "
                                  "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", (event_id, lane, s, e, source.strip(), reg, title.strip() or None, contrib,
                                                                          v["email"], json.dumps([{**entry, "what": "created"}])))
            except psycopg.errors.ExclusionViolation:
                return _redirect(back + "&error=" + f"That overlaps another {lane} slot. Slots in one lane cannot overlap.")
        return _redirect(back)

    @app.post("/staff/events/next")
    def create_next_show(request: Request, csrf: str = Form(""), title: str = Form("")):
        """Create the next monthly show: second-to-last Friday, 19:00 Pacific; replies 9 days before,
        recordings 4 days before (both end of day Pacific). Dates can be changed afterwards."""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            last = c.execute("SELECT max(starts_at) AS t FROM event").fetchone()["t"]
            start = next_show(max(last or datetime.now(timezone.utc), datetime.now(timezone.utc)))
            day_end = lambda d: datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=PT)
            slug = start.strftime("%Y-%m-%d")
            # New editions start with registration unpublished: staff open it in Event Studio when ready.
            c.execute("INSERT INTO event (slug, title, starts_at, reply_by, recordings_due) VALUES (%s, %s, %s, %s, %s) "
                      "ON CONFLICT (slug) DO NOTHING",
                      (slug, title.strip()[:80] or "CLUB66 Sessions", start, day_end(start - timedelta(days=9)),
                       day_end(start - timedelta(days=4))))
        return _redirect(f"/staff/programme?event={slug}")

    @app.get("/staff/programme/state")
    def programme_state(request: Request):
        if not h.staff_viewer(request):
            return JSONResponse({"error": "sign in"}, 403)
        t = h.telemetry() or {}
        return JSONResponse({"engine": bool(t), "timeline": t.get("timeline"), "on_air": t.get("on_air")})
