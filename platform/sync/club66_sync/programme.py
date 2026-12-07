"""Programme: independent music and visual timelines for a show (VJ scheduling addendum 02, 06).

Staff plan music and visual slots on two lanes of the same clock. Within a lane slots never overlap
(the database refuses); editing a slot in one lane never changes the other. Every change is a new
revision with who, when and why, and the contributor is told when their slot moves or is cancelled.
The engine receives the upcoming schedule with its telemetry and reports which slot it actually
carried out on each lane, which becomes the slot's actual start and end.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import psycopg
from fastapi import Form, Request
from fastapi.responses import JSONResponse, RedirectResponse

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

    def record_actuals(c, timeline: dict | None) -> None:
        """The engine says which slot each lane carried out: that is when the slot actually started."""
        for lane in ("music", "visual"):
            cur = ((timeline or {}).get(lane) or {}).get("current")
            applied = ((timeline or {}).get(lane) or {}).get("applied") or ""
            if cur and applied.startswith(cur["id"]) and UUID.fullmatch(cur["id"]):
                c.execute("UPDATE programme_slot SET actual_start = coalesce(actual_start, now()) WHERE id = %s", (cur["id"],))
                c.execute("UPDATE programme_slot SET actual_end = coalesce(actual_end, now()) WHERE lane = %s AND id <> %s "
                          "AND actual_start IS NOT NULL AND actual_end IS NULL AND event_id = "
                          "(SELECT event_id FROM programme_slot WHERE id = %s)", (lane, cur["id"], cur["id"]))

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

    def tell(c, slot_id, what: str):
        r = c.execute("SELECT s.*, r.email, r.stage_name, e.title AS event_title FROM programme_slot s "
                      "JOIN event_registration r ON r.id = s.registration_id JOIN event e ON e.id = s.event_id "
                      "WHERE s.id = %s", (slot_id,)).fetchone()
        if not r:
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

    @app.post("/staff/programme/slots")
    def slot_save(request: Request, csrf: str = Form(""), event_id: str = Form(""), slot_id: str = Form(""),
                  lane: str = Form(""), start: str = Form(""), end: str = Form(""), source: str = Form(""),
                  registration_id: str = Form(""), title: str = Form(""), action: str = Form("save"), why: str = Form(""),
                  contribution: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            ev = c.execute("SELECT * FROM event WHERE id = %s", (event_id,)).fetchone() if UUID.fullmatch(event_id) else None
            if not ev:
                return _redirect("/staff/programme")
            back = f"/staff/programme?event={ev['slug']}"
            entry = {"at": datetime.now(timezone.utc).isoformat(), "by": v["email"], "why": why.strip()[:200] or None}
            if action == "cancel" and UUID.fullmatch(slot_id):
                c.execute("UPDATE programme_slot SET status = 'cancelled', revision = revision + 1, updated_by = %s, updated_at = now(), "
                          "history = history || %s::jsonb WHERE id = %s AND event_id = %s",
                          (v["email"], json.dumps([{**entry, "what": "cancelled"}]), slot_id, event_id))
                tell(c, slot_id, "cancelled")
                return _redirect(back)
            s, e = parse_pt(start), parse_pt(end)
            if lane not in ("music", "visual") or not s or not e or e <= s:
                return _redirect(back + "&error=" + "Check the lane, start and end.")
            if not valid_source(lane, source.strip()):
                return _redirect(back + "&error=" + "Choose a source that fits this lane.")
            reg = registration_id if UUID.fullmatch(registration_id or "") else None
            contrib = contribution if contribution in CONTRIBUTIONS else infer_contribution(source.strip())
            if contrib.endswith("_recorded") and source.strip().startswith("live/"):
                return _redirect(back + "&error=" + "A recorded set plays from a file: choose its recorded source, or mark the slot live.")
            try:
                if UUID.fullmatch(slot_id):
                    old = c.execute("SELECT * FROM programme_slot WHERE id = %s AND event_id = %s", (slot_id, event_id)).fetchone()
                    if not old or old["lane"] != lane:
                        return _redirect(back + "&error=" + "A slot keeps its lane; cancel it and add a new one instead.")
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
