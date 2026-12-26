"""Programme: independent music and visual timelines for a show (VJ scheduling addendum 02, 06).

Staff plan music and visual slots on two lanes of the same clock. Within a lane slots never overlap
(the database refuses); editing a slot in one lane never changes the other. Every change is a new
revision with who, when and why, and the contributor is told when their slot moves or is cancelled.
The engine receives the upcoming schedule with its telemetry and reports which slot it actually
carried out on each lane, which becomes the slot's actual start and end.
"""

from __future__ import annotations

import collections
import hashlib
import json
import re
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import psycopg
from fastapi import Form, Request
from fastapi.responses import JSONResponse, RedirectResponse
from urllib.parse import quote, urlencode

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


def valid_source(lane: str, src: str) -> bool:
    if lane == "visual" and VISUAL_SPECIAL.match(src):
        return True
    return bool(SOURCE.match(src)) and not src.startswith("visual:") and not src.startswith("safe")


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
    def locked(r):
        return r["actual_start"] is not None or r["actual_end"] is not None or r["starts_at"] <= now + timedelta(minutes=1)
    times = {str(r["id"]): (r["starts_at"], r["ends_at"]) for r in ordered}
    if operation == "order":
        # The whole new order of the movable slots, from the drag editor (Director, 21 Dec: one running-order editor
        # for both lanes). Each slot keeps its length; the gaps between positions stay where they were.
        ids = [x for x in selected.split(",") if x]
        movable = [r for r in ordered if not locked(r)]
        if sorted(ids) != sorted(str(r["id"]) for r in movable):
            raise ValueError("The order does not match this lane's slots now. Reload Programme.")
        gaps = [movable[k + 1]["starts_at"] - movable[k]["ends_at"] for k in range(len(movable) - 1)]
        start = movable[0]["starts_at"] if movable else None
        for k, sid in enumerate(ids):
            r = by_id[sid]
            times[sid] = (start, start + (r["ends_at"] - r["starts_at"]))
            start = times[sid][1] + (gaps[k] if k < len(gaps) else timedelta(0))
        operation = "done"
    elif selected not in by_id or operation not in ("up", "down", "resize"):
        raise ValueError("Choose an existing slot and operation.")
    else:
        i = next(i for i,r in enumerate(ordered) if str(r["id"]) == selected)
        if locked(ordered[i]):
            raise ValueError("Started, completed and imminent slots are locked.")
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
    elif operation == "resize":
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


# ---------------------------------------------------------------- running order from the staff page
# Staff drag the show's artists into order; times flow back to back from a start, with an optional gap
# between sets and an optional intermission. Only the music lane is planned here; the visual lane is never read
# or written. Saving goes through the same discipline as running_order(): preview, then apply with the preview's
# key, inside one transaction, with history on every slot and a staff_activity row.

LOCK_AHEAD = timedelta(minutes=1)            # a slot starting this soon (or already started) never moves
UNBOUNDED_SHOW = timedelta(hours=8)          # without an event end, warn past this long from the start
GAP_MAX, BREAK_MAX = 30, 180
ORDER_ROLES = {"director", "programming", "broadcast"}
VJ_FORMATS = ("vj_live", "vj_recorded", "vj_collection")      # picture-only contributors: never on the music lane
LIVE_SIGNUPS = ("live_av_set", "live_audio_set")
_SLUG_RUN = re.compile(r"[^a-z0-9]+")


def set_slug(stage_name: str) -> str:
    """The name an artist's recorded set is loaded under in the engine, as `file:<slug>`.

    Deterministic, from the stage name alone: lowercase it (Python str.lower()), turn every run of one or more
    characters outside a-z and 0-9 into a single "-", then trim "-" from both ends. Accented and non-Latin
    letters are outside a-z, so "DJ Kóse & Friends!" gives "dj-k-se-friends". A name with no a-z or 0-9 gives
    "", which is not a usable source: the planner refuses it and staff set that artist's source on the
    Programme page instead. Changing this rule renames every future recorded set, so keep it in step with the
    engine's loader.
    """
    return _SLUG_RUN.sub("-", stage_name.lower()).strip("-")


def set_name(reg) -> str:
    """The set name for an artist's new slot: set_slug(stage name), or, when the name has no a-z or 0-9 at all
    ("東京", "Ψ"), "set-" and the first 12 hex digits of their signup id. The fallback never changes for that
    signup, fits the loader's rule (tools/set_loader.py NAME) and cannot be a slug of a Latin name of the same
    shape by accident in practice; a clash would still be refused as two sets sharing one file. Names that gave a
    slug before give the same one now (staff UX re-score, 20 Dec: non-Latin names could not be placed at all)."""
    return set_slug(reg["stage_name"]) or "set-" + str(reg["id"]).replace("-", "")[:12].lower()


def slot_locked(slot, now) -> bool:
    """Started, completed and imminent slots are locked."""
    return (slot.get("actual_start") is not None or slot.get("actual_end") is not None
            or slot["starts_at"] <= now + LOCK_AHEAD)


def confirmation_source(reg) -> tuple[str | None, str | None]:
    """(source, problem) for an artist's music-lane slot placed from the confirmation step.

    The same rules as the running order: a recorded set plays `file:<set_name(reg)>`, the name the engine
    loads it under; a live artist plays the live input staff gave them. Visual-lane slots stay on the Programme
    page."""
    if reg["format"] in VJ_FORMATS:
        return None, "Visual-lane slots are set on the Programme page."
    if reg["format"] in LIVE_SIGNUPS:
        if reg.get("ingest_input"):
            return reg["ingest_input"], None
        return None, (f"{reg['stage_name']} plays live and has no live input yet, so confirming leaves them out of the "
                      "running order. Give them an input under Live connection, then place them.")
    src = f"file:{set_name(reg)}"
    if not valid_source("music", src):
        return None, (f"No engine source name can be made from “{reg['stage_name']}”, so confirming leaves them out of the "
                      "running order. Add their slot on the Programme page.")
    return src, None


def music_slot_of(c, reg_id, lock: bool = False):
    """The artist's planned music slots (normally one)."""
    return c.execute("SELECT * FROM programme_slot WHERE registration_id=%s AND lane='music' AND status='planned' "
                     "ORDER BY starts_at" + (" FOR UPDATE" if lock else ""), (reg_id,)).fetchall()


def place_music_slot(c, reg, start: datetime, minutes: int, actor: str, why: str, now: datetime) -> dict:
    """Create or move the artist's music slot in the running order, inside the caller's transaction.

    Raises ValueError with a staff-facing reason before writing anything when the slot cannot be placed: a time
    that has passed, more than one slot, a started or imminent slot, no usable source, or an overlap (named).
    A slot staff already made keeps its source (they may have set it on the Programme page)."""
    c.execute("SELECT id FROM event WHERE id=%s FOR UPDATE", (reg["event_id"],))
    end = start + timedelta(minutes=minutes)
    own = music_slot_of(c, reg["id"], lock=True)
    if len(own) > 1:
        raise ValueError(f"{reg['stage_name']} has {len(own)} music slots. Arrange them on the Programme page.")
    slot = own[0] if own else None
    if slot and (slot["starts_at"], slot["ends_at"]) == (start, end):
        return {"change": "unchanged", "slot": slot, "start": start, "end": end, "source": slot["source"]}
    if start <= now + LOCK_AHEAD:
        raise ValueError(f"{_pt(start)} has passed or is less than a minute away.")
    if slot and slot_locked(slot, now):
        raise ValueError(f"{reg['stage_name']}'s slot has started, finished or is about to start, so it cannot move.")
    if slot:
        source = slot["source"]
    else:
        source, problem = confirmation_source(reg)
        if problem:
            raise ValueError(problem)
        if source.startswith("file:"):
            twin = c.execute("SELECT coalesce(r.stage_name, s.title, s.source) AS name FROM programme_slot s "
                             "LEFT JOIN event_registration r ON r.id = s.registration_id WHERE s.event_id=%s "
                             "AND s.status='planned' AND s.source=%s LIMIT 1", (reg["event_id"], source)).fetchone()
            if twin:
                raise ValueError(f"{twin['name']}'s set already plays {source}. Two sets cannot share one file name: "
                                 "set this artist's source on the Programme page.")
    clash = c.execute("SELECT s.starts_at, s.ends_at, coalesce(s.title, r.stage_name, s.source) AS name "
                      "FROM programme_slot s LEFT JOIN event_registration r ON r.id = s.registration_id "
                      "WHERE s.event_id=%s AND s.lane='music' AND s.status='planned' "
                      "AND (%s::uuid IS NULL OR s.id <> %s::uuid) AND tstzrange(s.starts_at, s.ends_at) && tstzrange(%s, %s) "
                      "ORDER BY s.starts_at LIMIT 1",
                      (reg["event_id"], slot and slot["id"], slot and slot["id"], start, end)).fetchone()
    if clash:
        raise ValueError(f"{_pt(start)} to {end.astimezone(PT).strftime('%-I:%M %p')} overlaps {clash['name']} "
                         f"({_pt(clash['starts_at'])} to {clash['ends_at'].astimezone(PT).strftime('%-I:%M %p')}). "
                         "Choose another time, or arrange the order in the running order panel.")
    entry = {"at": now.isoformat(), "by": actor, "why": why[:200] or None, "via": "staff_confirmation"}
    if slot:
        c.execute("UPDATE programme_slot SET starts_at=%s, ends_at=%s, revision=revision+1, updated_by=%s, updated_at=now(), "
                  "history=history||%s::jsonb WHERE id=%s",
                  (start, end, actor, json.dumps([{**entry, "what": "moved",
                   "from": [slot["starts_at"].isoformat(), slot["ends_at"].isoformat()]}]), slot["id"]))
        return {"change": "moved", "slot": slot, "start": start, "end": end, "source": source}
    row = c.execute("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, contribution, "
                    "updated_by, history) VALUES (%s,'music',%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                    (reg["event_id"], start, end, source, reg["id"], infer_contribution(source), actor,
                     json.dumps([{**entry, "what": "created"}]))).fetchone()
    return {"change": "created", "slot": row, "start": start, "end": end, "source": source}


def apply_programme_template(c, src, dst, actor: str, now: datetime) -> dict:
    """Give show `dst` the programme layout of show `src` (Director, 12 Dec): every slot with no artist attached
    (Starting soon, station loops, visual-lane screens) at the same time relative to the show's start, plus the
    show's length, series, set length, offered formats and graphics package where `dst` has none yet. Artist slots
    are never copied: they come from confirmations. Raises ValueError, before writing anything, on a slot that would
    start in the past or overlap one `dst` already has."""
    shift = dst["starts_at"] - src["starts_at"]
    rows = c.execute("SELECT * FROM programme_slot WHERE event_id=%s AND status='planned' AND registration_id IS NULL "
                     "ORDER BY starts_at", (src["id"],)).fetchall()
    plan = []
    for r in rows:
        s, e = r["starts_at"] + shift, r["ends_at"] + shift
        if s <= now + LOCK_AHEAD:
            raise ValueError(f"{r['title'] or r['source']} would start at {_pt(s)}, which has passed.")
        clash = c.execute("SELECT coalesce(s.title, r.stage_name, s.source) AS name, s.starts_at FROM programme_slot s "
                          "LEFT JOIN event_registration r ON r.id = s.registration_id WHERE s.event_id=%s AND s.lane=%s "
                          "AND s.status='planned' AND tstzrange(s.starts_at, s.ends_at) && tstzrange(%s, %s) LIMIT 1",
                          (dst["id"], r["lane"], s, e)).fetchone()
        if clash:
            raise ValueError(f"{r['title'] or r['source']} ({_pt(s)}) would overlap {clash['name']} ({_pt(clash['starts_at'])}).")
        plan.append((r, s, e))
    entry = {"at": now.isoformat(), "by": actor, "what": "created", "why": f"programme template from {src['slug']}"}
    for r, s, e in plan:
        c.execute("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, title, contribution, updated_by, history) "
                  "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                  (dst["id"], r["lane"], s, e, r["source"], r["title"], r["contribution"], actor, json.dumps([entry])))
    ends = dst["ends_at"] or (src["ends_at"] + shift if src.get("ends_at") else None)
    pkg = (dst["graphics_package_id"], dst["graphics_revision"]) if dst.get("graphics_package_id") else \
          (src.get("graphics_package_id"), src.get("graphics_revision"))
    c.execute("UPDATE event SET ends_at=%s, series=coalesce(series, %s), registration_formats=coalesce(registration_formats, %s), "
              "default_set_minutes=%s, graphics_package_id=%s, graphics_revision=%s WHERE id=%s",
              (ends, src.get("series"), src.get("registration_formats"), src["default_set_minutes"], pkg[0], pkg[1], dst["id"]))
    return {"slots": len(plan), "ends_at": ends}


def _zone(tz: str | None):
    try:
        return ZoneInfo(tz) if tz and tz != "America/Los_Angeles" else None
    except Exception:
        return None


def _span_in(a: datetime, b: datetime | None, z) -> str:
    t = lambda d: d.strftime("%-I:%M %p").replace(":00 ", " ")
    a = a.astimezone(z)
    if b is None:
        return f"{a.strftime('%A %-d %B')}, {t(a)}"
    b = b.astimezone(z)
    if b.date() != a.date():
        return f"{a.strftime('%A %-d %B')}, {t(a)}–{b.strftime('%A %-d %B')}, {t(b)}"
    first = t(a)[:-3] if a.strftime("%p") == b.strftime("%p") else t(a)     # "7–8 PM", as the artist's page
    return f"{a.strftime('%A %-d %B')}, {first}–{t(b)}"


def say_times(a: datetime, b: datetime | None, tz: str | None) -> str:
    """A time for an artist's email: their own time first, then Pacific, as on their page (round-20 review: the final
    schedule gave Pacific only, a day off for an artist in Berlin). An artist on Pacific time gets one."""
    pt = _span_in(a, b, PT) + " Pacific"
    z = _zone(tz)
    return f"{_span_in(a, b, z)} your time ({tz.replace('_', ' ')}); {pt}" if z else pt


def follow_running_order(c, slot_ids) -> None:
    """A confirmed artist's time follows their running-order slot, so their own page (and later emails) show the time
    the running order gives them, however the slot moved: running order, Programme page or confirmation."""
    ids = [str(i) for i in slot_ids if i]
    if ids:
        c.execute("UPDATE event_registration r SET slot_starts_at = s.starts_at, updated_at = now() FROM programme_slot s "
                  "WHERE s.id = ANY(%s::uuid[]) AND s.registration_id = r.id AND s.status = 'planned' AND r.status = 'confirmed' "
                  "AND (s.lane = 'visual') = (r.format = ANY(%s)) AND r.slot_starts_at IS DISTINCT FROM s.starts_at",
                  (ids, list(VJ_FORMATS)))


def withdraw_slots(c, reg_id, actor: str, why: str, now: datetime) -> int:
    """Cancel the artist's planned slots (both lanes) when they are waitlisted, declined or sent back to review.
    Refuses (ValueError, nothing written) when one has started or is about to: that is a Master Control matter."""
    slots = c.execute("SELECT * FROM programme_slot WHERE registration_id=%s AND status='planned' FOR UPDATE",
                      (reg_id,)).fetchall()
    if any(slot_locked(s, now) for s in slots):
        raise ValueError("Their slot has started or is about to start. Handle it in Master Control first.")
    entry = {"at": now.isoformat(), "by": actor, "why": why[:200] or None, "via": "staff_confirmation"}
    for s in slots:
        c.execute("UPDATE programme_slot SET status='cancelled', revision=revision+1, updated_by=%s, updated_at=now(), "
                  "history=history||%s::jsonb WHERE id=%s",
                  (actor, json.dumps([{**entry, "what": "cancelled",
                   "from": [s["starts_at"].isoformat(), s["ends_at"].isoformat()]}]), s["id"]))
    return len(slots)


def booking_clash(c, reg, start: datetime, minutes: int) -> str | None:
    """Whether [start, start + minutes) collides with anyone else in the same lane: a planned slot in the running
    order, or another confirmed artist whose time is not in the running order yet. Every confirmation is checked,
    placed or not, so nobody is emailed a time someone else already has (staff UX review, 20 Dec)."""
    lane = "visual" if reg["format"] in VJ_FORMATS else "music"
    end = start + timedelta(minutes=minutes)
    hit = c.execute("SELECT s.starts_at, s.ends_at, coalesce(s.title, r.stage_name, s.source) AS name FROM programme_slot s "
                    "LEFT JOIN event_registration r ON r.id = s.registration_id WHERE s.event_id=%s AND s.lane=%s "
                    "AND s.status='planned' AND s.registration_id IS DISTINCT FROM %s "
                    "AND tstzrange(s.starts_at, s.ends_at) && tstzrange(%s, %s) ORDER BY s.starts_at LIMIT 1",
                    (reg["event_id"], lane, reg["id"], start, end)).fetchone()
    if not hit:
        vj = [*VJ_FORMATS]
        hit = c.execute("SELECT r.slot_starts_at AS starts_at, r.slot_starts_at + r.requested_minutes * interval '1 minute' "
                        "AS ends_at, r.stage_name AS name FROM event_registration r WHERE r.event_id=%s AND r.id<>%s "
                        "AND r.status='confirmed' AND r.slot_starts_at IS NOT NULL AND (r.format = ANY(%s)) = %s "
                        "AND NOT EXISTS (SELECT 1 FROM programme_slot s WHERE s.registration_id=r.id AND s.status='planned') "
                        "AND tstzrange(r.slot_starts_at, r.slot_starts_at + r.requested_minutes * interval '1 minute') "
                        "&& tstzrange(%s, %s) ORDER BY r.slot_starts_at LIMIT 1",
                        (reg["event_id"], reg["id"], vj, lane == "visual", start, end)).fetchone()
    if not hit:
        return None
    return (f"{_pt(start)} to {end.astimezone(PT).strftime('%-I:%M %p')} overlaps {hit['name']} "
            f"({_pt(hit['starts_at'])} to {hit['ends_at'].astimezone(PT).strftime('%-I:%M %p')}). Choose another time. "
            "Nothing was saved and nobody was emailed.")


def first_free(c, reg, show_start: datetime, minutes: int) -> datetime:
    """The earliest start from the show's start where a set of this length fits in the artist's lane, around the
    running order and other confirmed artists: the confirm form's default instead of the show start."""
    lane = "visual" if reg["format"] in VJ_FORMATS else "music"
    taken = c.execute("SELECT s.starts_at, s.ends_at FROM programme_slot s WHERE s.event_id=%s AND s.lane=%s "
                      "AND s.status='planned' AND s.registration_id IS DISTINCT FROM %s "
                      "UNION ALL SELECT r.slot_starts_at, r.slot_starts_at + r.requested_minutes * interval '1 minute' "
                      "FROM event_registration r WHERE r.event_id=%s AND r.id<>%s AND r.status='confirmed' "
                      "AND r.slot_starts_at IS NOT NULL AND (r.format = ANY(%s)) = %s "
                      "AND NOT EXISTS (SELECT 1 FROM programme_slot s WHERE s.registration_id=r.id AND s.status='planned') "
                      "ORDER BY 1", (reg["event_id"], lane, reg["id"], reg["event_id"], reg["id"], [*VJ_FORMATS],
                                     lane == "visual")).fetchall()
    at = show_start
    for t in taken:
        if at + timedelta(minutes=minutes) <= t["starts_at"]:
            break
        at = max(at, t["ends_at"])
    return at


def confirmation_view(c, reg) -> dict:
    """What the staff artist panel says about the running order for this artist."""
    if reg["format"] in VJ_FORMATS:
        slots = c.execute("SELECT * FROM programme_slot WHERE registration_id=%s AND status='planned' ORDER BY starts_at",
                          (reg["id"],)).fetchall()
        return {"lane": "visual", "slots": slots, "source": None, "problem": "Visual-lane slots are set on the Programme page.",
                "mismatch": False}
    slots = music_slot_of(c, reg["id"])
    source, problem = (slots[0]["source"], None) if slots else confirmation_source(reg)
    mismatch = bool(slots and reg.get("slot_starts_at") and slots[0]["starts_at"] != reg["slot_starts_at"])
    return {"lane": "music", "slots": slots, "source": source, "problem": problem, "mismatch": mismatch}


def on_bus_as(lane: str, source: str) -> str:
    """What the programme bus reads while a slot's source is on air: collections and automatic visuals play through
    the visual player."""
    return "visual:player" if lane == "visual" and (source == "visual:auto" or source.startswith("visual:collection:")) else source


def carrying(slot, timeline: dict | None, on_air: dict | None) -> bool:
    """Seen on air now: fresh telemetry, output not stopped, the slot's source on its bus and the engine still carrying
    out that slot (its applied key). Not the schedule's "current" slot, which is only the plan (review, 24 Dec)."""
    if not isinstance(on_air, dict) or on_air.get("stopped") is not False:
        return False
    tl = (timeline or {}).get(slot["lane"])
    bus = "audio" if slot["lane"] == "music" else "video"
    return (isinstance(tl, dict) and tl.get("applied") == f"{slot['id']}:{slot.get('revision', 1)}"
            and on_air.get(bus) == on_bus_as(slot["lane"], slot["source"]))


def slot_states(slots, now: datetime, timeline: dict | None, on_air: dict | None = None) -> dict:
    """What happened to each slot against its plan, as the portal saw it, for the Programme timeline (UX addendum 03,
    Programming: actual playhead, overlap and extension, planned vs actual). Keyed by slot id. Built only from facts
    the system holds: the start and end record_actuals wrote from the engine's reports, what is on air now (on_air,
    fresh telemetry or None) and the engine's hold reason for a lane. Times are observations (every 2 s), not frame-exact.
      aired        it was seen on air; actual_from / actual_to
      on           it is on air now (carrying); actual_to is now
      unseen       it started, has no recorded end and is not on air now: its end was not seen (actual_to is its
                   planned end, or now while its time runs); reporting says whether the engine is reporting at all
      late_min     seen starting this many minutes after its planned start
      over_min     ran (or is running, when on) this many minutes past its planned end
      early_min    ended this many minutes before its planned end
      missed       its time has passed and it was never seen on air
      waiting      its time has come and it is not on air yet; held: the engine's reason, if it gives one
      into         it ran into the next slot of its lane by a minute or more: that slot's name, source and start
    A minute either way is not reported (handovers are rarely to the second)."""
    out: dict = {}
    by_lane: dict = {}
    for s_ in slots:
        by_lane.setdefault(s_["lane"], []).append(s_)
    name = lambda r: r.get("title") or r.get("stage_name") or None
    for lane, rows in by_lane.items():
        rows = sorted(rows, key=lambda r: r["starts_at"])
        tl = (timeline or {}).get(lane)
        held = tl.get("held") if isinstance(tl, dict) else None
        for i, r in enumerate(rows):
            st: dict = {"lane": lane, "name": name(r), "source": r.get("source")}
            a0, a1 = r.get("actual_start"), r.get("actual_end")
            if a0 is not None:
                st["aired"] = True
                st["actual_from"] = a0
                if (a0 - r["starts_at"]).total_seconds() > 60:
                    st["late_min"] = int((a0 - r["starts_at"]).total_seconds() // 60)
                if a1 is None and carrying(r, timeline, on_air):
                    st["on"], end = True, now
                elif a1 is None:                                        # its end was not seen: claim no length
                    st["unseen"], st["reporting"] = True, isinstance(on_air, dict)
                    st["actual_to"] = min(r["ends_at"], now)
                    out[r["id"]] = st
                    continue
                else:
                    end = a1
                st["actual_to"] = end
                if (end - r["ends_at"]).total_seconds() > 60:
                    st["over_min"] = int((end - r["ends_at"]).total_seconds() // 60)
                elif a1 is not None and (r["ends_at"] - a1).total_seconds() > 60:
                    st["early_min"] = int((r["ends_at"] - a1).total_seconds() // 60)
                nxt = rows[i + 1] if i + 1 < len(rows) else None
                if nxt is not None and (end - nxt["starts_at"]).total_seconds() > 60:
                    st["into"] = {"name": name(nxt), "source": nxt.get("source"), "starts_at": nxt["starts_at"],
                                  "by_min": int((end - nxt["starts_at"]).total_seconds() // 60)}
            elif r["ends_at"] <= now:
                st["missed"] = True
            elif r["starts_at"] <= now:
                st["waiting"] = True
                if held:
                    st["held"] = str(held)[:120]
            out[r["id"]] = st
    for r in slots:                                       # one wording for the timeline and the slot list
        if r["id"] in out:
            out[r["id"]]["marks"] = slot_marks(out[r["id"]], r, now, isinstance(on_air, dict))
    return out


END_UNSEEN_S = 20.0   # a set gone this long past its planned end is ended, at its last sighting (record_actuals)


def slot_marks(st: dict, r, now: datetime, reporting: bool) -> list[str]:
    """The words for a slot's state, most important first: the timeline shows the first, the slot list all of them,
    so the two never name one state differently (desktop review, 26 Dec). Without fresh reports from the engine, a
    slot whose time has come says so rather than "not on air yet"."""
    if st.get("missed"):
        return ["not seen on air"]
    if st.get("waiting"):
        return ["not on air yet" + (f": {st['held']}" if st.get("held") else "")] if reporting else ["engine not reporting"]
    if st.get("unseen"):
        return [("end not seen" if r["ends_at"] <= now else "not on air now") if reporting else "engine not reporting"]
    out = []
    if st.get("over_min"):
        out.append(f"{'running' if st.get('on') else 'ran'} {st['over_min']} min over")
    if st.get("late_min"):
        out.append(f"started {st['late_min']} min late")
    if st.get("early_min"):
        out.append(f"ended {st['early_min']} min early")
    return out


def _pt(d) -> str:
    return d.astimezone(PT).strftime("%a %-d %b, %-I:%M %p")


def _slot_name(s) -> str:
    return s.get("title") or s.get("stage_name") or s["source"]


def order_plan(event, regs, slots, start, gap, intermission, now, cancel_missing=False) -> dict:
    """Pure plan of the music lane from an ordered list of artists. No database, no clock: `now` is given.

    event: id, starts_at, ends_at (or None). regs: the artists in their new order (id, stage_name,
    requested_minutes; status and format when known). slots: this event's planned music-lane slots (id,
    starts_at, ends_at, source, registration_id, revision, actual_start, actual_end; title and stage_name for
    names). start: aware datetime of the first set. gap: minutes between sets (0-30). intermission: None or
    (after_position, minutes), position counted from 1; the intermission replaces the gap at that boundary.

    An artist who already has a planned music slot keeps that slot (its id, source and length); a new slot
    plays `file:<set_name(reg)>` for the artist's requested minutes. Returns rows (one per artist:
    position, start, end, source, change new|moved|unchanged), cancelled slots, warnings and refusals. Any
    refusal means nothing may be saved.
    """
    warnings: list[str] = []
    refusals: list[str] = []
    out = {"rows": [], "cancelled": [], "warnings": warnings, "refusals": refusals, "start": start, "end": None,
           "intermission": None}
    ids = [str(r["id"]) for r in regs]
    if not regs:
        refusals.append("Put at least one artist in the order.")
    if len(set(ids)) != len(ids):
        refusals.append("An artist appears twice in the order.")
    if not 0 <= gap <= GAP_MAX:
        refusals.append(f"The gap between sets must be 0 to {GAP_MAX} minutes.")
    if intermission:
        after, pause = intermission
        if not 1 <= after < len(regs):
            refusals.append(f"An intermission goes between two sets: after set 1 to {max(len(regs) - 1, 1)}.")
        if not 1 <= pause <= BREAK_MAX:
            refusals.append(f"An intermission lasts 1 to {BREAK_MAX} minutes.")
    start = start.astimezone(timezone.utc)              # absolute arithmetic: sets keep their length across DST
    out["start"] = start
    if start < event["starts_at"]:
        refusals.append(f"The order starts at {_pt(start)}, before the show starts ({_pt(event['starts_at'])}). "
                        "Change the show's start in Event Studio first.")
    if refusals:
        return out

    planned = sorted(slots, key=lambda s: (s["starts_at"], str(s["id"])))
    own: dict[str, dict] = {}
    for s in planned:                                   # an artist keeps their earliest planned music slot
        if s.get("registration_id") is not None:
            own.setdefault(str(s["registration_id"]), s)
    kept = set()
    t = start
    for n, reg in enumerate(regs, 1):
        name = reg["stage_name"]
        if reg.get("status") not in (None, "registered", "confirmed"):
            refusals.append(f"{name} is not registered or confirmed for this show.")
        elif reg.get("status") == "registered":
            warnings.append(f"{name} is not confirmed yet.")
        slot = own.get(str(reg["id"]))
        if slot:
            length = slot["ends_at"] - slot["starts_at"]
            source = slot["source"]
            kept.add(str(slot["id"]))
            change = "unchanged" if (slot["starts_at"], slot["ends_at"]) == (t, t + length) else "moved"
            if int(length.total_seconds() // 60) != reg["requested_minutes"]:
                warnings.append(f"{name}'s slot is {int(length.total_seconds() // 60)} min (requested "
                                f"{reg['requested_minutes']}); the slot's length is kept. Resize it on the Programme page.")
            if change == "moved" and slot_locked(slot, now):
                refusals.append(f"{name}'s slot has started, finished or is about to start, so it cannot move "
                                f"({_pt(slot['starts_at'])} to {_pt(t)}).")
        else:
            length = timedelta(minutes=reg["requested_minutes"])
            source = f"file:{set_name(reg)}"
            change = "new"
            if not valid_source("music", source):
                refusals.append(f"No source name can be made from “{name}”. Add their slot with its source on the "
                                "Programme page first; it is kept from then on.")
            elif reg.get("format") in LIVE_SIGNUPS:
                warnings.append(f"{name} signed up to play live; the new slot plays the recorded set {source}. "
                                "Change its source on the Programme page if they play live.")
        if change != "unchanged" and t <= now + LOCK_AHEAD:
            refusals.append(f"{name} would start at {_pt(t)}, which has passed or is less than a minute away.")
        out["rows"].append({"position": n, "registration_id": str(reg["id"]), "name": name, "status": reg.get("status"),
                            "minutes": int(length.total_seconds() // 60), "start": t, "end": t + length,
                            "source": source, "change": change, "slot_id": str(slot["id"]) if slot else None,
                            "revision": slot["revision"] if slot else None,
                            "old_start": slot["starts_at"] if slot else None, "old_end": slot["ends_at"] if slot else None})
        t = t + length
        if intermission and n == intermission[0]:
            out["intermission"] = {"after": n, "start": t, "end": t + timedelta(minutes=intermission[1])}
            t += timedelta(minutes=intermission[1])
        else:
            t += timedelta(minutes=gap)

    by_source: dict[str, list[dict]] = {}
    for r in out["rows"]:
        by_source.setdefault(r["source"], []).append(r)
    for source, same in by_source.items():
        if len(same) > 1 and any(r["change"] == "new" for r in same):
            refusals.append(f"{' and '.join(r['name'] for r in same)} would all play {source}. Each recorded set "
                            "needs its own name: set one source on the Programme page first.")

    missing = [s for s in planned if str(s["id"]) not in kept]
    if missing and not cancel_missing:
        refusals.append("These planned music slots are not in the order: " +
                        "; ".join(f"{_slot_name(s)} ({_pt(s['starts_at'])})" for s in missing) +
                        ". Add them to the order, or tick “Cancel slots not in the order”.")
    elif missing:
        for s in missing:
            if slot_locked(s, now):
                refusals.append(f"{_slot_name(s)} has started, finished or is about to start, so it cannot be cancelled.")
            elif s.get("registration_status") == "confirmed":
                # A confirmed artist keeps a time: cancelling their slot would leave them "booked" at the old one
                # (round-19 review). Their booking is ended on Signups, which takes the slot out with it.
                refusals.append(f"{_slot_name(s)} is confirmed: keep them in the order, or waitlist or decline them on "
                                "Signups first (that takes their slot out and updates their page).")
            out["cancelled"].append({"slot_id": str(s["id"]), "name": _slot_name(s), "start": s["starts_at"],
                                     "end": s["ends_at"], "source": s["source"], "revision": s["revision"],
                                     "registration_id": str(s["registration_id"]) if s.get("registration_id") else None})

    end = out["rows"][-1]["end"]
    out["end"] = end
    if event.get("ends_at"):
        if end > event["ends_at"]:
            refusals.append(f"The order runs until {_pt(end)}, past the show's end ({_pt(event['ends_at'])}). "
                            "Shorten it, or extend the show in Event Studio first.")
    elif end > start + UNBOUNDED_SHOW:
        hours = (end - start).total_seconds() / 3600
        warnings.append(f"The order runs {hours:.1f} hours, until {_pt(end)}. The show has no end time set.")
    if not refusals and not out["cancelled"] and all(r["change"] == "unchanged" for r in out["rows"]):
        refusals.append("Nothing to save: every set is already at these times.")
    return out


def order_fields(event_id, order, start, gap, intermission, cancel_missing, why) -> dict:
    """The proposed change, as hashed into the preview key."""
    return {"event_id": str(event_id), "lane": "music", "order": [str(i) for i in order],
            "start": start.astimezone(timezone.utc).isoformat() if start else None, "gap": gap,
            "intermission": list(intermission) if intermission else None, "cancel_missing": bool(cancel_missing),
            "why": why}


def order_key(revision: str, regs, fields: dict) -> str:
    """Hash of the music lane's current revision, the artists' details the plan reads, and the proposed change."""
    people = [[str(r["id"]), r["stage_name"], r["requested_minutes"], str(r.get("status")), str(r.get("format")),
               str(r.get("event_id"))] for r in regs]
    return hashlib.sha256(json.dumps([revision, people, fields], sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def order_panel(c, ev, params, roles) -> dict:
    """What the staff page's Running order panel shows: the show's registered and confirmed music artists,
    in their current order (scheduled first, by slot), with any values sent back from a preview."""
    now = datetime.now(timezone.utc)
    regs = c.execute(
        "SELECT r.id, r.stage_name, r.requested_minutes, r.status, r.format, s.id AS slot_id, s.starts_at, s.ends_at, "
        "s.source, s.actual_start, s.actual_end FROM event_registration r LEFT JOIN LATERAL ("
        "  SELECT * FROM programme_slot p WHERE p.registration_id = r.id AND p.event_id = r.event_id AND p.lane = 'music' "
        "  AND p.status = 'planned' ORDER BY p.starts_at, p.id LIMIT 1) s ON true "
        "WHERE r.event_id = %s AND r.status IN ('registered', 'confirmed') AND r.format::text <> ALL(%s) "
        "ORDER BY s.starts_at NULLS LAST, r.slot_starts_at NULLS LAST, r.created_at", (ev["id"], list(VJ_FORMATS))).fetchall()
    listed = {r["id"] for r in regs}
    others = c.execute("SELECT s.starts_at, coalesce(s.title, r.stage_name, s.source) AS name FROM programme_slot s "
                       "LEFT JOIN event_registration r ON r.id = s.registration_id WHERE s.event_id = %s AND s.lane = 'music' "
                       "AND s.status = 'planned' AND (s.registration_id IS NULL OR NOT s.registration_id = ANY(%s::uuid[])) "
                       "ORDER BY s.starts_at", (ev["id"], list(listed))).fetchall()
    sent = [i for i in params.getlist("reg") if UUID.fullmatch(i)]
    if sent:                                              # back from a preview: keep the order staff made
        rank = {i: n for n, i in enumerate(sent)}
        regs.sort(key=lambda r: rank.get(str(r["id"]), len(rank)))
        include = set(params.getlist("include"))
    else:
        include = {str(r["id"]) for r in regs if r["status"] == "confirmed" or r["slot_id"]}
    rows = [{**r, "id": str(r["id"]), "minutes": int((r["ends_at"] - r["starts_at"]).total_seconds() // 60) if r["slot_id"]
             else r["requested_minutes"], "included": str(r["id"]) in include,
             "locked": bool(r["slot_id"]) and slot_locked(r, now)} for r in regs]
    q = params.get
    return {"rows": rows, "others": others, "can": bool(set(roles) & ORDER_ROLES),
            "start": q("start") or ev["starts_at"].astimezone(PT).strftime("%Y-%m-%dT%H:%M"),
            "gap": q("gap") or "0", "break_after": q("break_after") or "", "break_minutes": q("break_minutes") or "",
            "cancel_missing": q("cancel_missing") == "1", "why": (q("why") or "")[:200],
            "error": q("ro_error"), "done": q("ro_done"),
            "open": bool(sent or q("ro_error") or q("ro_done"))}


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

    seen: dict[str, float] = {}       # slot id -> when this portal process last saw the set on air (lost on restart)

    def record_actuals(c, timeline: dict | None, on_air: dict | None = None) -> None:
        """Record observed selection only, not attempted schedule keys or delivery proof.

        Older engines lack positive acknowledgement; leave history unverified rather
        than infer airtime. This records the observation time, not frame-exact airtime.

        A set's end is the last time it was seen on air (`carrying`). It is written once its planned time is over and
        it is no longer seen, or when the next slot of its lane is confirmed. Before, only the second happened, so the
        last slot of a lane, and one before a gap, stayed open for good and read as running over (review, 24 Dec). A
        set never seen by this process (it restarted) keeps no end: the page says its end was not seen.
        """
        if not isinstance(timeline, dict) or not isinstance(on_air, dict):
            return
        now = time.time()
        # Open sets, and sets closed in the last half hour: one seen on air again after a Safe slate, a Kill and
        # Allow or a source cut is reopened, so a set still running over never reads as over (desktop review, 26 Dec).
        for r in c.execute("SELECT id, lane, source, revision, ends_at, actual_end FROM programme_slot WHERE actual_start IS NOT NULL "
                           "AND (actual_end IS NULL OR actual_end > now() - interval '30 minutes') AND status = 'planned'").fetchall():
            sid = str(r["id"])
            if carrying({**r, "id": sid}, timeline, on_air):
                seen[sid] = now
                if r["actual_end"] is not None:
                    c.execute("UPDATE programme_slot SET actual_end = NULL WHERE id = %s", (r["id"],))
            elif (r["actual_end"] is None and sid in seen and r["ends_at"] <= datetime.now(timezone.utc)
                  and now - seen[sid] >= END_UNSEEN_S):     # module value, read each time (tests shorten it)
                # Its end is its last sighting, written once it has been gone a while: a gap of a report or two
                # (a 2 s slate) does not end a set that is still running over.
                c.execute("UPDATE programme_slot SET actual_end = to_timestamp(%s) WHERE id = %s AND actual_end IS NULL",
                          (seen.pop(sid), r["id"]))
        if on_air.get("stopped") is not False:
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
            if on_air.get(bus) != on_bus_as(lane, row["source"]):
                continue
            c.execute("UPDATE programme_slot SET actual_start=coalesce(actual_start, now()) WHERE id=%s", (row["id"],))
            seen[str(row["id"])] = now
            for prev in c.execute("SELECT id FROM programme_slot WHERE lane=%s AND id<>%s AND actual_start IS NOT NULL "
                                  "AND actual_end IS NULL AND event_id=%s", (lane, row["id"], row["event_id"])).fetchall():
                at = seen.pop(str(prev["id"]), None)             # its last sighting
                if at is not None:                               # never seen by this process (it restarted): no end,
                    c.execute("UPDATE programme_slot SET actual_end = coalesce(actual_end, to_timestamp(%s)) "  # not the
                              "WHERE id = %s", (at, prev["id"]))                                                # next start

    app.state.programme_schedule = schedule
    app.state.programme_actuals = record_actuals

    def parse_pt(v: str) -> datetime | None:
        try:
            return datetime.fromisoformat(v).replace(tzinfo=PT) if v else None
        except ValueError:
            return None

    def tell(c, slot_id, what: str, expected_revision=None) -> bool:
        """Email a confirmed artist a change to their slot, once their schedule is final. Before then a change shows on
        their page only, and the final schedule email carries it (Director, 22 Dec: "don't alert the artist on every slot
        change; a final update x days before the show")."""
        r = c.execute("SELECT s.*, r.email, r.stage_name, r.timezone, e.title AS event_title, e.starts_at AS event_starts_at, e.reply_by FROM programme_slot s "
                      "JOIN event_registration r ON r.id = s.registration_id JOIN event e ON e.id = s.event_id "
                      "WHERE s.id = %s AND r.status = 'confirmed'", (slot_id,)).fetchone()   # never imply a booking (round 18)
        if not r or (expected_revision is not None and r["revision"] != expected_revision):
            return False
        if datetime.now(timezone.utc) < h.final_schedule_at({"starts_at": r["event_starts_at"], "reply_by": r["reply_by"]}):
            return False
        lane = "set" if r["lane"] == "music" else "visual slot"
        # Own time first, as the confirmation and final schedule (round-21 review: Pacific only, a day off in Berlin).
        when = say_times(r["starts_at"], r["ends_at"], r.get("timezone"))
        body = ([f"{r['stage_name']}, your {lane} for {r['event_title']} ({when}) has been cancelled.",
                 "Your page shows where you stand; the show team will be in touch."] if what == "cancelled" else
                [f"{r['stage_name']}, your {lane} for {r['event_title']} is now {when}."])
        return h.notify(c, f"slot:{slot_id}:{r['revision']}", "slot_changed", r["email"],
                 f"Your {lane} for {r['event_title']}: {what}",
                 f"Your {lane} has {'been cancelled' if what == 'cancelled' else 'been scheduled' if what == 'scheduled' else 'moved'}",
                 body, ("Your CLUB66 page", f"{h.base_url}/me"), r["registration_id"])

    def send_final_schedules() -> int:
        """Each confirmed artist's final schedule, once per signup, when their show's schedule becomes final
        (final_schedule_at). Not sent to one already told their time since then (a late booking or a move emailed
        after it), nor for a show taken off. Returns how many were sent."""
        now = datetime.now(timezone.utc)
        sent = 0
        with h.db() as c:
            evs = [e for e in c.execute("SELECT * FROM event WHERE starts_at > now() AND starts_at < now() + interval '60 days' "
                                        "AND publish_state <> 'withdrawn'").fetchall() if h.final_schedule_at(e) <= now]
            for ev in evs:
                final_at = h.final_schedule_at(ev)
                regs = c.execute("SELECT r.* FROM event_registration r WHERE r.event_id = %s AND r.status = 'confirmed' "
                                 "AND r.email IS NOT NULL AND NOT EXISTS (SELECT 1 FROM notification n WHERE n.registration_id = r.id "
                                 "AND ((n.dedupe_key = 'final-schedule:' || r.id::text AND n.status <> 'failed') OR (n.kind IN ('confirmed', 'slot_changed') "
                                 "AND n.status = 'sent' AND n.created_at >= %s)))", (ev["id"], final_at)).fetchall()
                for r in regs:
                    vj = r["format"] in VJ_FORMATS
                    slots = c.execute("SELECT starts_at, ends_at FROM programme_slot WHERE registration_id = %s AND status <> 'cancelled' "
                                      "ORDER BY starts_at", (r["id"],)).fetchall()
                    times = [(x["starts_at"], x["ends_at"]) for x in slots] or (
                        [(r["slot_starts_at"], r["slot_starts_at"] + timedelta(minutes=r["requested_minutes"] or 60))] if r["slot_starts_at"] else [])
                    if not times:
                        continue                              # no time to give: staff see them unplaced on Programme
                    say = lambda a, b: say_times(a, b, r.get("timezone"))
                    what = "visuals" if vj else "set"
                    lines = ([f"{r['stage_name']}, here is your final time for {ev['title']}: {say(*times[0])}."] if len(times) == 1 else
                             [f"{r['stage_name']}, here are your final times for {ev['title']}:"] + [f"{say(a, b)}." for a, b in times])
                    if r["format"] in ("live_av_set", "live_audio_set", "vj_live"):
                        if r.get("soundcheck") != "passed":
                            lines.append("Your connection test is still to do: run it from your green room before the show; "
                                         + ("your picture check" if vj else "your soundcheck") + " passes by itself.")
                    else:
                        # The newest recording, by its checks (round-20 review: artwork, or a rejected file, read as arrived).
                        up = c.execute("SELECT technical_status FROM upload WHERE registration_id = %s AND kind = 'recording' "
                                       "AND status = 'received' ORDER BY version DESC LIMIT 1", (r["id"],)).fetchone()
                        thing = "Your video" if vj else "Your recording"
                        if not up:
                            lines.append(thing + " has not arrived yet" + (
                                f": it is due {ev['recordings_due'].astimezone(PT).strftime('%A %-d %B')} (end of day Pacific)."
                                if ev.get("recordings_due") else "."))
                        elif up["technical_status"] == "rejected":
                            lines.append(thing + " did not pass its check: send a new version from Files on your page.")
                    lines.append("If anything changes from now on, we email you.")
                    if h.notify(c, f"final-schedule:{r['id']}", "final_schedule", r["email"],
                                f"Final schedule: {ev['title']}, {_span_in(times[0][0], None, PT)} Pacific", f"Your final {what} time",
                                lines, ("Your CLUB66 page", f"{h.base_url}/me"), r["id"]):
                        sent += 1
                        c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES ('system', %s, %s)",
                                  (f"registration:{r['id']}", "final schedule emailed: " + "; ".join(say(a, b) for a, b in times)))
        return sent

    app.state.send_final_schedules = send_final_schedules

    @app.get("/staff/programme")
    def programme_page(request: Request, event: str | None = None, error: str = ""):
        return _programme_page(request, event, error)

    def _programme_page(request, event, error):
        if not h.staff_viewer(request):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            evs = c.execute("SELECT * FROM event ORDER BY starts_at DESC").fetchall()
            ev = next((e for e in evs if e["slug"] == event), evs[0] if evs else None)
            slots = c.execute("SELECT s.*, r.stage_name, r.status AS registration_status FROM programme_slot s "
                              "LEFT JOIN event_registration r ON r.id = s.registration_id "
                              "WHERE s.event_id = %s AND s.status = 'planned' ORDER BY s.starts_at", (ev["id"],)).fetchall() if ev else []
            people = c.execute("SELECT id, stage_name, format, visuals, ingest_input FROM event_registration WHERE event_id = %s "
                               "AND status IN ('confirmed', 'registered') ORDER BY stage_name", (ev["id"],)).fetchall() if ev else []
            v = h.staff_viewer(request)
            ro = order_panel(c, ev, request.query_params, app.state.staff_nav(v["email"])["roles"]) if ev and hasattr(app.state, "staff_nav") else None
        t = h.telemetry() or {}
        start = min([s["starts_at"] for s in slots] + ([ev["starts_at"]] if ev else []), default=None)
        end = max([s["ends_at"] for s in slots] + ([ev["starts_at"] + timedelta(hours=3)] if ev else []), default=None)
        now = datetime.now(timezone.utc)
        live = slot_states(slots, now, t.get("timeline") or {}, t.get("on_air") if t else None)
        # The span covers what actually aired too (a set that started early or ran over is drawn to its real times).
        ends = [x["actual_to"] for x in live.values() if x.get("actual_to")]
        starts = [x["actual_from"] for x in live.values() if x.get("actual_from")]
        if ends and end:
            end = max([end, *ends])
        if starts and start:
            start = min([start, *starts])
        return h.render(request, "programme.html", ev=ev, evs=evs, slots=slots, people=people, error=error, ro=ro,
                        contributions=CONTRIBUTIONS,
                        sources=t.get("sources") or {}, collections=t.get("collections") or [], timeline=t.get("timeline"),
                        span=(start, end), now=now, live=live,
                        clashes=[x for x in live.values() if x.get("into")])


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

    def staff_order(request: Request, action: str, csrf: str, event_id: str, reg: list[str], include: list[str],
                    start: str, gap: str, break_after: str, break_minutes: str, cancel_missing: str, why: str,
                    expected: str, notify: str):
        """Running order from Programme's editor (music lane only). Preview renders the plan and its key; apply
        re-plans under lock and saves only if the key still matches, so a stale preview is refused."""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return _redirect("/login?staff_login=true")
        roles = set(app.state.staff_nav(v["email"])["roles"]) if hasattr(app.state, "staff_nav") else set()
        if not roles & ORDER_ROLES:
            return JSONResponse({"error": "Programme editing requires an authorized staff role."}, 403)
        if not UUID.fullmatch(event_id):
            return JSONResponse({"error": "Choose an event."}, 422)
        problems = []
        if any(not UUID.fullmatch(i) for i in reg + include):
            problems.append("The order holds an unknown artist. Reload Programme.")
        chosen = set(include)
        order = [i for i in reg if i in chosen and UUID.fullmatch(i)]

        def whole(value: str, default):
            value = (value or "").strip()
            if not value:
                return default
            try:
                return int(value)
            except ValueError:
                return -1                                  # out of every range: the planner refuses it
        g = whole(gap, 0)
        after, pause = whole(break_after, None), whole(break_minutes, None)
        intermission = None
        if after is not None or pause is not None:
            if after is None or pause is None:
                problems.append("For an intermission give both the set it follows and its length.")
            else:
                intermission = (after, pause)
        s = parse_pt(start.strip())
        if s is None:
            problems.append("Choose a start time.")
        cancel = cancel_missing == "1"
        why = why.strip()[:200]
        state = [("reg", i) for i in reg] + [("include", i) for i in include] + [
            ("start", start), ("gap", gap), ("break_after", break_after), ("break_minutes", break_minutes),
            ("cancel_missing", "1" if cancel else ""), ("why", why)]
        sent = []
        with h.db() as c:
            ev = None
            try:
                with c.transaction():
                    ev = c.execute("SELECT * FROM event WHERE id=%s FOR UPDATE", (event_id,)).fetchone()
                    if not ev:
                        return JSONResponse({"error": "Event not found."}, 404)
                    slots = c.execute("SELECT s.*, r.stage_name, r.status AS registration_status, r.event_id AS registration_event "
                                      "FROM programme_slot s LEFT JOIN event_registration r ON r.id=s.registration_id "
                                      "WHERE s.event_id=%s AND s.lane='music' AND s.status='planned' ORDER BY s.starts_at, s.id "
                                      "FOR UPDATE OF s", (event_id,)).fetchall()
                    people = {str(r["id"]): r for r in c.execute(
                        "SELECT id, stage_name, requested_minutes, status, format, event_id FROM event_registration "
                        "WHERE id = ANY(%s::uuid[]) FOR SHARE", (order,)).fetchall()}
                    regs = [people[i] for i in order if i in people and people[i]["event_id"] == ev["id"]
                            and people[i]["format"] not in VJ_FORMATS]
                    if len(regs) != len(order):
                        problems.append("An artist in the order is not on this show's music lane. Reload Programme.")
                    fields = order_fields(ev["id"], [r["id"] for r in regs], s, g, intermission, cancel, why)
                    rev = running_order_revision(ev, slots, "music")
                    key = order_key(rev, regs, fields)
                    if action == "apply" and expected != key:
                        raise ValueError("The running order or the artists changed since the preview. Preview again before saving.")
                    now = datetime.now(timezone.utc)
                    plan = order_plan(ev, regs, slots, s, g, intermission, now, cancel) if s else \
                        {"rows": [], "cancelled": [], "warnings": [], "refusals": [], "start": None, "end": None, "intermission": None}
                    refusals = problems + plan["refusals"]
                    if not why:
                        refusals.append("Enter a reason; it is kept in each slot's history.")
                    by_slot = {str(x["id"]): x for x in slots}
                    status_of = {x["slot_id"]: by_slot[x["slot_id"]]["registration_status"] for x in plan["cancelled"]}
                    if action == "preview":
                        told = [r["name"] for r in plan["rows"] if r["change"] != "unchanged" and r["status"] == "confirmed"] + \
                               [x["name"] for x in plan["cancelled"] if status_of[x["slot_id"]] == "confirmed"]
                        return h.render(request, "running_order_staff_preview.html", ev=ev, plan=plan, refusals=refusals,
                                        warnings=plan["warnings"], expected=key, event_id=event_id, state=state, told=told, why=why,
                                        back="/staff/programme?" + urlencode([("event", ev["slug"])] + state) + "#running-order")
                    if refusals:
                        raise ValueError(refusals[0])
                    moved = [r for r in plan["rows"] if r["change"] == "moved"]
                    new = [r for r in plan["rows"] if r["change"] == "new"]
                    gone = plan["cancelled"]
                    # As in running_order(): the immediate exclusion constraint refuses swaps made by ordinary
                    # UPDATEs, so withdraw the affected rows INSIDE this transaction (no reader sees a gap) and
                    # restore each one at its new time; every restored or inserted row must pass the constraint.
                    withdrawn = [r["slot_id"] for r in moved] + [x["slot_id"] for x in gone]
                    if withdrawn:
                        c.execute("UPDATE programme_slot SET status='cancelled' WHERE id=ANY(%s::uuid[]) AND event_id=%s "
                                  "AND lane='music'", (withdrawn, event_id))
                    entry = {"at": now.isoformat(), "by": v["email"], "why": why, "via": "staff_running_order", "revision": rev}
                    for r in moved:
                        c.execute("UPDATE programme_slot SET status='planned', starts_at=%s, ends_at=%s, revision=revision+1, "
                                  "updated_by=%s, updated_at=now(), history=history||%s::jsonb WHERE id=%s",
                                  (r["start"], r["end"], v["email"], json.dumps([{**entry, "what": "running_order_revision",
                                   "position": r["position"], "from": [r["old_start"].isoformat(), r["old_end"].isoformat()]}]),
                                   r["slot_id"]))
                        sent.append((r["slot_id"], r["revision"] + 1, "moved", r["status"]))
                    for x in gone:
                        c.execute("UPDATE programme_slot SET revision=revision+1, updated_by=%s, updated_at=now(), "
                                  "history=history||%s::jsonb WHERE id=%s",
                                  (v["email"], json.dumps([{**entry, "what": "cancelled", "reason": "not in the running order",
                                   "from": [x["start"].isoformat(), x["end"].isoformat()]}]), x["slot_id"]))
                        sent.append((x["slot_id"], x["revision"] + 1, "cancelled", status_of[x["slot_id"]]))
                    for r in new:
                        row = c.execute("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, "
                                        "contribution, updated_by, history) VALUES (%s,'music',%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                                        (event_id, r["start"], r["end"], r["source"], r["registration_id"],
                                         infer_contribution(r["source"]), v["email"],
                                         json.dumps([{**entry, "what": "created", "position": r["position"]}]))).fetchone()
                        sent.append((str(row["id"]), 1, "scheduled", r["status"]))
                    follow_running_order(c, [sid for sid, _, what, _ in sent if what in ("moved", "scheduled")])
                    c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                              (v["email"], f"event:{event_id}", f"music running order set on Programme: {len(new)} new, "
                               f"{len(moved)} moved, {len(gone)} cancelled · {why}"[:300]))
            except (ValueError, psycopg.errors.ExclusionViolation) as exc:
                msg = str(exc) if isinstance(exc, ValueError) else "Overlap detected; no changes saved."
                return _redirect("/staff/programme?" + urlencode([("event", ev["slug"] if ev else "")] + state + [("ro_error", msg)])
                                 + "#running-order")
            # Emails to artists are an external send: only when staff ticked the box, only after commit, only to
            # confirmed artists, deduplicated per slot revision.
            # Before the schedule is final, tell() sends nothing: the final schedule email carries the times.
            emailed = 0
            if notify == "1":
                for sid, revision, what, status in sent:
                    if status == "confirmed":
                        emailed += bool(tell(c, sid, what, revision))
        counts = collections.Counter(what for _, _, what, _ in sent)
        final_at = h.final_schedule_at(ev)
        done = (f"Running order saved: {counts['scheduled']} new, {counts['moved']} moved, {counts['cancelled']} cancelled. "
                + (f"Artists see it on their pages; their final schedule is emailed {final_at.astimezone(PT).strftime('%A %-d %B')}."
                   if datetime.now(timezone.utc) < final_at else
                   f"{emailed} confirmed artist{'s were' if emailed != 1 else ' was'} emailed their new time." if notify == "1"
                   else "No artist was emailed."))
        return _redirect("/staff/programme?" + urlencode({"event": ev["slug"], "ro_done": done}) + "#running-order")

    @app.post("/staff/programme/order/preview")
    def staff_order_preview(request: Request, csrf: str = Form(""), event_id: str = Form(""), reg: list[str] = Form([]),
                            include: list[str] = Form([]), start: str = Form(""), gap: str = Form("0"),
                            break_after: str = Form(""), break_minutes: str = Form(""), cancel_missing: str = Form(""),
                            why: str = Form("")):
        return staff_order(request, "preview", csrf, event_id, reg, include, start, gap, break_after, break_minutes,
                           cancel_missing, why, "", "")

    @app.post("/staff/programme/order/apply")
    def staff_order_apply(request: Request, csrf: str = Form(""), event_id: str = Form(""), reg: list[str] = Form([]),
                          include: list[str] = Form([]), start: str = Form(""), gap: str = Form("0"),
                          break_after: str = Form(""), break_minutes: str = Form(""), cancel_missing: str = Form(""),
                          why: str = Form(""), expected: str = Form(""), notify: str = Form("")):
        return staff_order(request, "apply", csrf, event_id, reg, include, start, gap, break_after, break_minutes,
                           cancel_missing, why, expected, notify)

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
                # A confirmed artist's only slot in their lane is not cancelled here: they would stay "booked" at the old
                # time (round-19 review). Move it, or end the booking on Signups, which takes the slot out with it.
                if old["registration_id"] and c.execute(
                        "SELECT 1 FROM event_registration r WHERE r.id = %s AND r.status = 'confirmed' AND NOT EXISTS ("
                        "SELECT 1 FROM programme_slot o WHERE o.registration_id = r.id AND o.lane = %s AND o.status = 'planned' "
                        "AND o.id <> %s)", (old["registration_id"], old["lane"], slot_id)).fetchone():
                    return _redirect(back + "&" + urlencode({"error": "This artist is confirmed for this slot: move it instead, or "
                                                             "waitlist or decline them on Signups (that takes the slot out and "
                                                             "updates their page)."}))
                c.execute("UPDATE programme_slot SET status = 'cancelled', revision = revision + 1, updated_by = %s, updated_at = now(), "
                          "history = history || %s::jsonb WHERE id = %s AND event_id = %s",
                          (v["email"], json.dumps([{**entry, "what": "cancelled"}]), slot_id, event_id))
                tell(c, slot_id, "cancelled")
                return _redirect(back)
            s, e = parse_pt(start), parse_pt(end)
            if lane not in ("music", "visual") or not s or not e or e <= s or s <= datetime.now(timezone.utc)+timedelta(minutes=1):
                return _redirect(back + "&error=" + "Check the lane, start and end.")
            # A slot belongs to its show: from six hours before it starts to its end (or twelve hours after its start)
            # (round-22 review: a slot days early counted as a set done and kept Show night "on").
            show_end = ev["ends_at"] or ev["starts_at"] + timedelta(hours=12)
            if s < ev["starts_at"] - timedelta(hours=6) or e > show_end + timedelta(hours=1):
                return _redirect(back + "&" + urlencode({"error": f"A slot belongs to its show: between {_pt(ev['starts_at'] - timedelta(hours=6))} "
                                                                  f"and {_pt(show_end)}."}))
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
                        follow_running_order(c, [slot_id])
                        if (old["starts_at"], old["ends_at"]) != (s, e):
                            tell(c, slot_id, "moved")
                    else:
                        new_id = c.execute("INSERT INTO programme_slot (event_id, lane, starts_at, ends_at, source, registration_id, title, contribution, updated_by, history) "
                                           "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id", (event_id, lane, s, e, source.strip(), reg, title.strip() or None, contrib,
                                                                          v["email"], json.dumps([{**entry, "what": "created"}]))).fetchone()["id"]
                        follow_running_order(c, [new_id])
            except psycopg.errors.ExclusionViolation:
                return _redirect(back + "&error=" + f"That overlaps another {lane} slot. Slots in one lane cannot overlap.")
        return _redirect(back)

    def make_next_show(c, src, title: str, actor: str):
        """The next monthly show, the one way (round-9 review: Event Studio's "Duplicate for next month" added 35 days
        and copied details and graphics; Programme's "Create the next monthly show" used the second-to-last Friday and
        copied the programme layout; from one show they made two different dates). Second-to-last Friday after the
        latest show, 7 PM Pacific; replies 9 days before, recordings 4 days before (end of day Pacific). From `src`:
        details, graphics and the programme layout; never publication, approval, people or campaigns. Returns the new
        show, or None if one already exists on that date."""
        last = c.execute("SELECT max(starts_at) AS t FROM event").fetchone()["t"]
        start = next_show(max(last or datetime.now(timezone.utc), datetime.now(timezone.utc)))
        day_end = lambda d: datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=PT)
        slug = start.strftime("%Y-%m-%d")
        taken = c.execute("SELECT 1 FROM event WHERE public_slug = %s", (slug,)).fetchone()
        src = src or {}
        new = c.execute(
            "INSERT INTO event (slug, public_slug, title, subtitle, series, edition, description, starts_at, reply_by, recordings_due, "
            "default_set_minutes, registration_formats, registration_open, graphics_package_id, graphics_revision, history) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,coalesce(%s, 60),%s,false,%s,%s,%s) ON CONFLICT (slug) DO NOTHING RETURNING *",
            (slug, None if taken else slug, title.strip()[:80] or src.get("title") or "CLUB66 Sessions", src.get("subtitle"), src.get("series"),
             (src["edition"] + 1) if src.get("edition") else None, src.get("description"), start,
             day_end(start - timedelta(days=9)), day_end(start - timedelta(days=4)), src.get("default_set_minutes"),
             src.get("registration_formats"), src.get("graphics_package_id"), src.get("graphics_revision"),
             json.dumps([{"at": datetime.now(timezone.utc).isoformat(), "by": actor,
                          "what": f"next show from {src['slug']}" if src.get("slug") else "next show"}]))).fetchone()
        if new and src.get("id"):              # the new show starts with this show's programme layout
            try:
                with c.transaction():
                    apply_programme_template(c, src, new, actor, datetime.now(timezone.utc))
            except ValueError:
                pass
        return new or c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()
    app.state.make_next_show = make_next_show

    @app.post("/staff/events/next")
    def create_next_show(request: Request, csrf: str = Form(""), title: str = Form(""), source: str = Form("")):
        """Create the next monthly show (make_next_show), from `source` or the latest show."""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return _redirect("/login?staff_login=true")
        with h.db() as c:
            src = (c.execute("SELECT * FROM event WHERE slug = %s", (source,)).fetchone() if source else None) or \
                c.execute("SELECT * FROM event ORDER BY starts_at DESC LIMIT 1").fetchone()
            new = make_next_show(c, src, title, v["email"])
        return _redirect(f"/staff/programme?event={new['slug']}")

    @app.post("/staff/programme/template")
    def programme_template(request: Request, csrf: str = Form(""), event_id: str = Form(""), source_id: str = Form("")):
        """Copy another show's programme layout into this show (Programme page)."""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return _redirect("/login?staff_login=true")
        roles = set(app.state.staff_nav(v["email"])["roles"]) if hasattr(app.state, "staff_nav") else set()
        if not roles & {"director", "programming", "broadcast"}:
            return JSONResponse({"error": "Programme editing requires an authorized staff role."}, 403)
        with h.db() as c:
            dst = c.execute("SELECT * FROM event WHERE id::text=%s", (event_id,)).fetchone()
            src = c.execute("SELECT * FROM event WHERE id::text=%s", (source_id,)).fetchone()
            if not dst or not src or dst["id"] == src["id"]:
                return _redirect("/staff/programme?error=" + quote("Choose another show to copy from."))
            back = "/staff/programme?" + urlencode({"event": dst["slug"]})
            try:
                with c.transaction():
                    done = apply_programme_template(c, src, dst, v["email"], datetime.now(timezone.utc))
                    c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                              (v["email"], f"event:{dst['id']}", f"programme layout copied from {src['slug']}: {done['slots']} slots"))
            except (ValueError, psycopg.errors.ExclusionViolation) as exc:
                return _redirect(back + "&" + urlencode({"error": str(exc) if isinstance(exc, ValueError) else "Overlap detected; nothing copied."}))
        return _redirect(back)

    @app.get("/staff/programme/state")
    def programme_state(request: Request):
        if not h.staff_viewer(request):
            return JSONResponse({"error": "sign in"}, 403)
        t = h.telemetry() or {}
        return JSONResponse({"engine": bool(t), "timeline": t.get("timeline"), "on_air": t.get("on_air")})
