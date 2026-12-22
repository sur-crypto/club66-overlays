"""Staff operations: roles, a role-aware Today page, the shared tracker with T-minus milestones, task ownership
on signups and a search endpoint for the command palette (UX addendum 03; team brief).

Roles decide what each person sees first and what is in their navigation. They are not a lock: every staff member
can still open every staff page (the sensitive approvals keep their own checks, e.g. partner campaigns need a
director), and Emergency is always one tap away for everyone. Until any role has been assigned, everyone has every
role, so a fresh install never locks anyone out.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import Form, Request
from fastapi.responses import JSONResponse, RedirectResponse

ROLES = [("director", "Director"), ("programming", "Programming"), ("broadcast", "Broadcast"),
         ("partnerships", "Partnerships"), ("visuals", "Visuals")]
ROLE_NAMES = dict(ROLES)

# Every staff destination, once. Navigation shows the viewer's role set; the rest sit under More and in the palette.
PAGES = [
    ("/staff/today", "Today", set(ROLE_NAMES)),
    ("/staff", "Signups", {"director", "programming"}),
    ("/staff/programme", "Programme", {"director", "programming", "broadcast", "visuals"}),
    ("/staff/events", "Event Studio", {"director", "programming"}),
    ("/staff/show", "Show night", {"director", "programming", "broadcast"}),
    ("/staff/tasks", "Tracker", set(ROLE_NAMES)),
    ("/staff/visuals", "Visuals review", {"visuals", "director"}),   # not the Programme lane (round 18)
    ("/staff/partners", "Partners", {"partnerships", "director"}),
    ("/staff/publishing", "Publishing", {"programming", "director"}),
    ("/staff/archive", "Archive", {"programming", "director"}),   # as its heading; short, so More never pushes the menu off (round 20)
    ("/staff/audience", "Audience", {"partnerships", "director"}),
    ("/staff/resources", "Resources", {"broadcast", "programming"}),   # not "Crew" (a list of people); short beside More (round 21)
    ("/staff/team", "Team", {"director"}),
    # Master Control is the engine's own console, opened through a Cloud Shell tunnel and never public; the entry
    # says how to open it (re-score 3, 20 Dec: pages pointed to it and nothing led there).
    ("/staff/resources#master-control", "Master Control", {"broadcast", "director"}),
]

# T-minus milestones for a show (team brief). Days before the show; negative = after. Owner by role.
MILESTONES = [
    ("publish", 21, "programming", "Event published on club66.tv", "Approve and publish the event record in Event Studio"),
    ("lineup", 14, "programming", "Line-up confirmed", "Confirm, waitlist or decline everyone in To review"),
    ("graphics", 10, "director", "Graphics approved", "Approve the event's graphics revision"),
    ("files", 7, "programming", "Recorded sets received and checked", "Clear Files to check; chase anything missing"),
    ("visuals", 5, "visuals", "Visuals cleared for the show", "Review acquired clips; check VJ imagery clearance"),
    ("partners", 3, "partnerships", "Partner placements verified, or none this show", "Verify placements or mark none"),
    # The day artists get their one final schedule email (round-19 review: no screen showed it). Dated by
    # final_schedule_at; done by itself once every confirmed artist with a time has been sent theirs.
    ("final", 3, "programming", "Final schedules emailed to artists", "Give every confirmed artist a time before this date; the emails go by themselves"),
    ("tests", 2, "broadcast", "Connection tests, soundchecks and picture checks", "Artists test themselves; remind anyone not passed by now"),
    ("gonogo", 1, "director", "Rehearsal and go / no-go", "Run the rehearsal; record the go / no-go decision"),
    ("show", 0, "broadcast", "Master Control and Emergency page open", "Master Control open; Emergency page open on a phone"),
    ("archive", -1, "programming", "Archive and publishing", "Check permissions; publish the sets cleared for it"),
    ("report", -2, "director", "Edition report", "What aired, incidents, audience, what to change next time"),
]
# Milestones dated from the show's own deadlines rather than a fixed count of days (re-score after round 2: the line-up
# was due at T-14 and files at T-7 while new shows close signups at T-9 and want files at T-4, so both were always late).
FROM_DEADLINE = {"lineup": ("reply_by", timedelta(days=2)), "files": ("recordings_due", timedelta(days=1))}


def milestone_due(ev, key: str, days: int) -> datetime:
    col = FROM_DEADLINE.get(key)
    if col and ev.get(col[0]):           # never after go / no-go (T-1): round-3 review saw them land on show day
        due = min(ev[col[0]] + col[1], ev["starts_at"] - timedelta(days=1))
        # ...and never before the artists' own deadline (round-17 review: files due the day before the show made
        # "received and checked" late five hours before they were due), nor after the show starts.
        return min(max(due, ev[col[0]]), ev["starts_at"])
    return ev["starts_at"] - timedelta(days=days)


STATUSES = [("todo", "To do"), ("doing", "Doing"), ("blocked", "Blocked"), ("done", "Done")]
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}$")


def add_staff_ops_routes(app, h) -> None:
    """h: db, render, csrf_ok, staff_viewer, staff (set of allowed staff emails), directors (set), telemetry()."""

    # ------------------------------------------------------------------ roles
    def roles_of(c, email: str) -> set[str]:
        email = email.lower()
        assigned = c.execute("SELECT count(*) AS n FROM staff_member WHERE roles <> '{}'").fetchone()["n"]
        if not assigned:
            return set(ROLE_NAMES)                    # nobody assigned yet: everyone sees everything
        row = c.execute("SELECT roles FROM staff_member WHERE email = %s", (email,)).fetchone()
        roles = set(row["roles"]) if row else set()
        if email in h.directors:
            roles.add("director")
        return roles or {"programming"}               # a staff member with no role still gets a working home

    def can_manage_team(c, email: str) -> bool:
        """Directors named on the server, or given the Director role here. Only when neither exists may anyone set
        roles (first setup). The "everyone sees everything" default never counts as being a director."""
        email = email.lower()
        if email in h.directors:
            return True
        explicit = c.execute("SELECT email FROM staff_member WHERE 'director' = ANY(roles)").fetchall()
        if any(r["email"] == email for r in explicit):
            return True
        return not explicit and not h.directors

    def nav_for(email: str) -> dict:
        with h.db() as c:
            roles = roles_of(c, email)
        # At most seven in the bar (in PAGES order, most used first); the rest go to More, never off the edge.
        mine = [(href, label) for href, label, who in PAGES if who & roles]
        main, overflow = mine[:7], mine[7:]
        more = overflow + [(href, label) for href, label, who in PAGES if not who & roles]
        return {"main": main, "more": more, "roles": sorted(roles, key=lambda r: list(ROLE_NAMES).index(r))}

    app.state.staff_nav = nav_for

    def staff_list(c):
        rows = {r["email"]: r for r in c.execute("SELECT * FROM staff_member").fetchall()}
        out = []
        for e in sorted(h.staff | set(rows)):
            r = rows.get(e) or {}
            out.append({"email": e, "name": r.get("name") or e.split("@")[0], "roles": r.get("roles") or [],
                        "active": e in h.staff})
        return out

    def log(c, actor, subject, what):
        c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)", (actor, subject, what[:300]))

    def default_owner(c, role):
        r = c.execute("SELECT email FROM staff_member WHERE %s = ANY(roles) ORDER BY email LIMIT 1", (role,)).fetchone()
        return r["email"] if r else None

    def ensure_milestones(c, ev, actor) -> int:
        made = 0
        for key, days, role, title, nxt in MILESTONES:
            due = h.final_schedule_at(ev) if key == "final" and hasattr(h, "final_schedule_at") else milestone_due(ev, key, days)
            owner = None if key == "final" else default_owner(c, role)       # automatic: nobody's task
            dated = key in FROM_DEADLINE or key == "final"
            t_minus = round((ev["starts_at"] - due).total_seconds() / 86400) if dated else days
            cur = c.execute("INSERT INTO staff_task (event_id, title, next_action, owner_email, role, due_at, milestone, t_minus, created_by) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (event_id, milestone) DO NOTHING RETURNING id",
                            (ev["id"], title, nxt, owner, role, due, key, t_minus, actor))
            made += cur.rowcount
            if dated:                                      # follow the show's deadlines when they change, not a hand date
                c.execute("UPDATE staff_task SET due_at = %s, t_minus = %s WHERE event_id = %s AND milestone = %s "
                          "AND NOT due_by_hand AND status <> 'done' AND due_at IS DISTINCT FROM %s",
                          (due, t_minus, ev["id"], key, due))
        if made:
            log(c, actor, f"event:{ev['id']}", f"added {made} show milestones")
        return made

    # ------------------------------------------------------------------ milestones that check themselves
    AUTO = {"publish", "lineup", "graphics", "files", "tests", "visuals", "partners", "final"}

    def auto_state(c, ev) -> dict[str, str | None]:
        """For milestones the system can check: a reason string when met, None when not."""
        regs = c.execute("SELECT r.id, r.status, r.format, r.ingest_input, r.soundcheck FROM event_registration r WHERE r.event_id = %s",
                         (ev["id"],)).fetchall()
        confirmed = [r for r in regs if r["status"] == "confirmed"]
        out = {"publish": "published on club66.tv" if ev["publish_state"] == "published" else None,
               "lineup": f"{len(confirmed)} confirmed, nobody left to review" if confirmed and not any(r["status"] == "registered" for r in regs) else None}
        if ev["graphics_package_id"]:
            ok = c.execute("SELECT approved_at FROM graphics_revision WHERE package_id = %s AND revision = %s",
                           (ev["graphics_package_id"], ev["graphics_revision"])).fetchone()
            out["graphics"] = "pinned revision approved" if ok and ok["approved_at"] else None
        else:
            out["graphics"] = "station default graphics (already approved)"
        from .app import RECORDED
        from .live import LIVE_FORMATS
        rec = [r for r in confirmed if r["format"] in RECORDED]
        good = {u["registration_id"] for u in c.execute(
            "SELECT DISTINCT registration_id FROM upload WHERE registration_id = ANY(%s) AND status = 'received' "
            "AND kind='recording' AND rights_live AND technical_status = 'approved' AND rights_status = 'approved'", ([r["id"] for r in rec],)).fetchall()} if rec else set()
        out["files"] = (f"{len(rec)} recorded {'set' if len(rec) == 1 else 'sets'} approved" if rec else "no recorded sets") \
            if all(r["id"] in good for r in rec) else None
        live = [r for r in confirmed if r["format"] in LIVE_FORMATS]
        out["tests"] = (f"{len(live)} live {'check' if len(live) == 1 else 'checks'} passed (soundchecks and picture checks)" if live else "no live inputs booked") \
            if all(r["ingest_input"] and r["soundcheck"] == "passed" for r in live) else None
        # Visuals and partners check themselves too (round-9 review: Today called them late with nothing to do).
        # Visuals: every confirmed VJ has confirmed their imagery rights, no review decision waits to reach the engine,
        # and the engine reports no clip waiting for review (unknown while it is off: then not met).
        vjs = c.execute("SELECT count(*) FILTER (WHERE visual_rights_ok_at IS NULL) AS missing FROM event_registration "
                        "WHERE event_id = %s AND status = 'confirmed' AND format::text LIKE 'vj%%'", (ev["id"],)).fetchone()["missing"]
        undelivered = c.execute("SELECT count(*) AS n FROM visual_decision WHERE delivered_at IS NULL").fetchone()["n"]
        tel = h.telemetry()
        waiting = None if tel is None else sum(1 for r in tel.get("visual_review") or [] if not r.get("approved") and not r.get("rejected"))
        out["visuals"] = "no clips waiting; VJ imagery confirmed" if waiting == 0 and not vjs and not undelivered else None
        # Partners: no switched-on placement for this show still needs verifying (none at all is "none this show").
        show_end = ev.get("ends_at") or ev["starts_at"] + timedelta(hours=6)
        pl = c.execute("SELECT count(*) AS n, count(*) FILTER (WHERE verified_at IS NULL) AS unverified FROM placement "
                       "WHERE enabled AND (starts_at IS NULL OR starts_at <= %s) AND (ends_at IS NULL OR ends_at >= %s)",
                       (show_end, ev["starts_at"])).fetchone()
        out["partners"] = (f"{pl['n']} {'placement' if pl['n'] == 1 else 'placements'} verified" if pl["n"] else "no partner placements this show") \
            if not pl["unverified"] else None
        # Final schedules: due date passed and every confirmed artist who can be emailed has a time and was sent it
        # (theirs, or a confirmation or change sent after that date). Not met while someone has no time.
        out["final"] = None
        if hasattr(h, "final_schedule_at") and datetime.now(timezone.utc) >= h.final_schedule_at(ev) and confirmed:
            left = c.execute(
                "SELECT count(*) AS n FROM event_registration r WHERE r.event_id = %s AND r.status = 'confirmed' "
                "AND NOT (r.staff_coordinated AND r.verified_at IS NULL) AND NOT EXISTS (SELECT 1 FROM notification n "
                "WHERE n.registration_id = r.id AND n.status = 'sent' AND (n.dedupe_key = 'final-schedule:' || r.id::text "
                "OR (n.kind IN ('confirmed', 'slot_changed') AND n.created_at >= %s)))",
                (ev["id"], h.final_schedule_at(ev))).fetchone()["n"]
            out["final"] = None if left else f"{len(confirmed)} final {'schedule' if len(confirmed) == 1 else 'schedules'} sent"
        if not out["lineup"]:            # "nothing to check" only counts once the line-up is settled
            out["files"] = out["tests"] = None
        return out

    def sync_milestones(c, ev) -> None:
        state = auto_state(c, ev)
        for t in c.execute("SELECT id, milestone, status, updated_by FROM staff_task WHERE event_id = %s AND milestone = ANY(%s)",
                           (ev["id"], list(AUTO))).fetchall():
            why = state.get(t["milestone"])
            if why and t["status"] != "done":
                c.execute("UPDATE staff_task SET status = 'done', updated_by = 'system', updated_at = now() WHERE id = %s", (t["id"],))
                log(c, "system", f"task:{t['id']}", f"done automatically: {why}")
            elif not why and t["status"] == "done" and t["updated_by"] == "system":
                c.execute("UPDATE staff_task SET status = 'todo', updated_at = now() WHERE id = %s", (t["id"],))
                log(c, "system", f"task:{t['id']}", "reopened automatically: no longer true")

    # ------------------------------------------------------------------ Today
    @app.get("/staff/today")
    def today(request: Request):
        v = h.staff_viewer(request)
        if not v:
            return RedirectResponse("/login?staff_login=true", status_code=303)
        me = v["email"].lower()
        now = datetime.now(timezone.utc)
        with h.db() as c:
            roles = roles_of(c, me)
            # The show staff are working on: a show stays here after it airs until its post-show milestones (archive and
            # publishing, the edition report) are done, up to 14 days; otherwise the next show (staff UX review, 20 Dec:
            # it dropped 12 h after the start, so the T+1 and T+2 milestones never appeared).
            ev = c.execute("SELECT e.* FROM event e WHERE e.starts_at > now() - interval '12 hours' "
                           "OR (e.starts_at > now() - interval '14 days' AND (e.starts_at > now() - interval '3 days' "
                           "OR EXISTS (SELECT 1 FROM staff_task t WHERE t.event_id = e.id AND t.milestone IN ('archive', 'report') "
                           "AND t.status <> 'done'))) ORDER BY e.starts_at LIMIT 1").fetchone()
            if ev:
                ensure_milestones(c, ev, "system")
                sync_milestones(c, ev)
            mine = c.execute("SELECT t.*, e.title AS event_title, e.slug FROM staff_task t LEFT JOIN event e ON e.id = t.event_id "
                             "WHERE t.owner_email = %s AND t.status <> 'done' ORDER BY t.due_at NULLS LAST LIMIT 30", (me,)).fetchall()
            milestones = c.execute("SELECT * FROM staff_task WHERE event_id = %s AND milestone IS NOT NULL ORDER BY t_minus DESC",
                                   (ev["id"],)).fetchall() if ev else []
            # By date, and on the same date in the milestones' own order (line-up and files before go / no-go).
            rank = {k: i for i, (k, *_) in enumerate(MILESTONES)}
            milestones.sort(key=lambda m: (m["due_at"], rank.get(m["milestone"], 99)))
            # The final schedules go by themselves: never "a task with no owner" (round-20 review).
            unowned = c.execute("SELECT count(*) AS n FROM staff_task WHERE owner_email IS NULL AND status <> 'done' "
                                "AND milestone IS DISTINCT FROM 'final' "
                                "AND role = ANY(%s)", (list(roles),)).fetchone()["n"]
            q = {}
            readiness = None
            if ev:
                regs = c.execute("SELECT status, format, owner_email, soundcheck, ingest_input FROM event_registration WHERE event_id = %s",
                                 (ev["id"],)).fetchall()
                q["review"] = sum(1 for r in regs if r["status"] == "registered")
                q["my_signups"] = sum(1 for r in regs if r["owner_email"] == me and r["status"] in ("registered", "waitlist"))
                q["unowned_review"] = sum(1 for r in regs if r["status"] == "registered" and not r["owner_email"])
                q["live"] = sum(1 for r in regs if r["status"] == "confirmed" and r["ingest_input"])
                q["no_soundcheck"] = sum(1 for r in regs if r["status"] == "confirmed" and r["ingest_input"] and r["soundcheck"] != "passed")
                q["gone_slots"] = c.execute("SELECT count(*) AS n FROM programme_slot s JOIN event_registration r ON r.id = s.registration_id "
                                            "WHERE s.event_id = %s AND s.status = 'planned' AND r.status <> 'confirmed'", (ev["id"],)).fetchone()["n"]
                q["files"] = c.execute("SELECT count(*) AS n FROM upload u JOIN event_registration r ON r.id = u.registration_id "
                                       "WHERE r.event_id = %s AND u.status = 'received' AND (u.technical_status = 'pending' "
                                       "OR (u.rights_status = 'pending' AND u.technical_status <> 'rejected'))", (ev["id"],)).fetchone()["n"]   # as Signups' queue
                q["event_state"] = ev["publish_state"]
                checks=auto_state(c,ev)
                policy=c.execute("SELECT revision FROM event_continuity WHERE event_id=%s",(ev["id"],)).fetchone()
                roster=c.execute("SELECT count(*) AS total,count(*) FILTER(WHERE u.status='received' AND u.technical_status='approved' "
                                 "AND u.rights_status='approved' AND u.rights_live AND r.status='confirmed') AS current "
                                 "FROM event_standby b JOIN upload u ON u.id=b.upload_id JOIN event_registration r ON r.id=u.registration_id WHERE b.event_id=%s",
                                 (ev["id"],)).fetchone()
                planned=c.execute("SELECT count(*) AS n FROM programme_slot WHERE event_id=%s AND status='planned' AND lane='music'",(ev["id"],)).fetchone()["n"]
                readiness={"checks":checks,"policy_revision":policy["revision"] if policy else None,
                           "standby_total":roster["total"],"standby_current":roster["current"],"planned":planned,
                           "rehearsal_done":any(m["milestone"]=="gonogo" and m["status"]=="done" for m in milestones)}

            q["graphics_pending"] = c.execute("SELECT count(*) AS n FROM graphics_revision WHERE approved_at IS NULL").fetchone()["n"]
            q["campaigns_pending"] = c.execute("SELECT count(*) AS n FROM campaign WHERE lifecycle = 'pending'").fetchone()["n"]
            q["placements_unverified"] = c.execute("SELECT count(*) AS n FROM placement WHERE verified_by IS NULL").fetchone()["n"]
            q["visuals_pending"] = c.execute("SELECT count(*) AS n FROM visual_decision WHERE delivered_at IS NULL").fetchone()["n"]
        t = h.telemetry()
        review_items = [r for r in (t or {}).get("visual_review") or [] if not r.get("approved") and not r.get("rejected")]
        q["clips_to_review"] = len(review_items)
        q["engine"] = bool(t)
        oa = (t or {}).get("on_air") or {}       # the output in the Emergency page's words (round-3 review: Today said
        q["output"] = None if not t else "stopped" if oa.get("stopped") else (   # "Engine reporting" in green while the
            "on air: safe slate and silence" if str(oa.get("video") or "").startswith("safe")  # output was the safe slate)
            and str(oa.get("audio") or "safe").startswith("safe") else "on air")
        return h.render(request, "today.html", roles=roles, role_names=ROLE_NAMES,
                        role_labels=[label for k, label in ROLES if k in roles], ev=ev, mine=mine, milestones=milestones,
                        q=q, unowned=unowned, now=now, statuses=dict(STATUSES), readiness=readiness)

    # ------------------------------------------------------------------ tracker
    @app.get("/staff/tasks")
    def tasks(request: Request, show: str = "open", who: str = "all", event: str | None = None):
        v = h.staff_viewer(request)
        if not v:
            return RedirectResponse("/login?staff_login=true", status_code=303)
        me = v["email"].lower()
        with h.db() as c:
            evs = c.execute("SELECT id, slug, title, starts_at FROM event ORDER BY starts_at DESC LIMIT 12").fetchall()
            ev = next((e for e in evs if e["slug"] == event), None)
            for e in c.execute("SELECT * FROM event WHERE id IN (SELECT DISTINCT event_id FROM staff_task WHERE milestone IS NOT NULL) "
                               "AND starts_at > now() - interval '3 days'").fetchall():
                sync_milestones(c, e)
            where, args = ["true"], []
            if show == "open":
                where.append("t.status <> 'done'")
            elif show == "overdue":
                where.append("t.status <> 'done' AND t.due_at < now()")
            elif show == "blocked":
                where.append("t.status = 'blocked'")
            if who == "me":
                where.append("t.owner_email = %s"); args.append(me)
            elif who == "unowned":
                where.append("t.owner_email IS NULL AND t.milestone IS DISTINCT FROM 'final'")
            if ev:
                where.append("t.event_id = %s"); args.append(ev["id"])
            rows = c.execute("SELECT t.*, e.title AS event_title, e.slug, (SELECT a.at FROM staff_activity a WHERE a.subject = 'task:' || t.id "
                             "ORDER BY a.at DESC LIMIT 1) AS last_at FROM staff_task t LEFT JOIN event e ON e.id = t.event_id "
                             f"WHERE {' AND '.join(where)} ORDER BY (t.status = 'done'), t.due_at NULLS LAST, t.created_at LIMIT 300", args).fetchall()
            people = staff_list(c)
        keep = "&".join(f"{k}={v}" for k, v in request.query_params.items() if k != "msg")
        return h.render(request, "tasks.html", auto=AUTO, rows=rows, show=show, who=who, ev=ev, evs=evs, people=people,
                        request_path="/staff/tasks" + ("?" + keep if keep else ""),
                        statuses=STATUSES, role_names=ROLE_NAMES, now=datetime.now(timezone.utc), msg=request.query_params.get("msg"))

    @app.post("/staff/tasks")
    def task_create(request: Request, csrf: str = Form(""), title: str = Form(""), event: str = Form(""),
                    owner: str = Form(""), due: str = Form(""), next_action: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        title = title.strip()[:160]
        if not title:
            return RedirectResponse("/staff/tasks?msg=Give+the+task+a+title", status_code=303)
        with h.db() as c:
            ev = c.execute("SELECT id FROM event WHERE slug = %s", (event,)).fetchone() if event else None
            due_at = _pt_date(due)
            row = c.execute("INSERT INTO staff_task (event_id, title, next_action, owner_email, due_at, created_by) "
                            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                            (ev["id"] if ev else None, title, next_action.strip()[:300] or None,
                             owner.lower() if owner.lower() in h.staff else None, due_at, v["email"])).fetchone()
            log(c, v["email"], f"task:{row['id']}", "created")
        return RedirectResponse(f"/staff/tasks?msg=Task+added#t-{row['id']}", status_code=303)

    @app.post("/staff/tasks/{tid}")
    def task_update(request: Request, tid: str, csrf: str = Form(""), status: str = Form(""), owner: str = Form("-"),
                    due: str = Form("-"), next_action: str = Form("-"), back: str = Form("/staff/tasks")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf) or not re.fullmatch(r"[0-9a-f-]{36}", tid):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        back = back if back.startswith("/staff") and "//" not in back else "/staff/tasks"
        changes = []
        with h.db() as c:
            t = c.execute("SELECT * FROM staff_task WHERE id = %s", (tid,)).fetchone()
            if not t:
                return RedirectResponse(back, status_code=303)
            if status in dict(STATUSES) and status != t["status"]:
                c.execute("UPDATE staff_task SET status = %s WHERE id = %s", (status, tid)); changes.append(f"status {dict(STATUSES)[status]}")
            if owner != "-":
                o = owner.lower() if owner.lower() in h.staff else None
                if o != t["owner_email"]:
                    c.execute("UPDATE staff_task SET owner_email = %s WHERE id = %s", (o, tid)); changes.append(f"owner {o or 'nobody'}")
            if due != "-":
                d = _pt_date(due)
                if d != t["due_at"]:
                    c.execute("UPDATE staff_task SET due_at = %s, due_by_hand = true WHERE id = %s", (d, tid)); changes.append("due date")
            if next_action != "-" and next_action.strip() != (t["next_action"] or ""):
                c.execute("UPDATE staff_task SET next_action = %s WHERE id = %s", (next_action.strip()[:300] or None, tid)); changes.append("next action")
            if changes:
                c.execute("UPDATE staff_task SET updated_by = %s, updated_at = now() WHERE id = %s", (v["email"], tid))
                log(c, v["email"], f"task:{tid}", ", ".join(changes))
        sep = "&" if "?" in back else "?"
        return RedirectResponse(f"{back}{sep}msg=Saved#t-{tid}" if changes else back, status_code=303)

    @app.post("/staff/events/{slug}/milestones")
    def add_milestones(request: Request, slug: str, csrf: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            ev = c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()
            n = ensure_milestones(c, ev, v["email"]) if ev else 0
        return RedirectResponse(f"/staff/tasks?event={slug}&msg={n}+milestones+added", status_code=303)

    # ------------------------------------------------------------------ ownership of signups
    @app.post("/staff/registrations/{rid}/owner")
    def reg_owner(request: Request, rid: str, csrf: str = Form(""), owner: str = Form(""), back: str = Form("/staff")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf) or not re.fullmatch(r"[0-9a-f-]{36}", rid):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        o = v["email"].lower() if owner == "me" else (owner.lower() if owner.lower() in h.staff else None)
        with h.db() as c:
            c.execute("UPDATE event_registration SET owner_email = %s WHERE id = %s", (o, rid))
            log(c, v["email"], f"registration:{rid}", f"owner {o or 'nobody'}")
        back = back if back.startswith("/staff") and "//" not in back else "/staff"
        return RedirectResponse(back, status_code=303)

    # ------------------------------------------------------------------ team (roles)
    @app.get("/staff/team")
    def team(request: Request):
        v = h.staff_viewer(request)
        if not v:
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            people = staff_list(c)
            can = can_manage_team(c, v["email"])
            bootstrap = not c.execute("SELECT count(*) AS n FROM staff_member WHERE roles <> '{}'").fetchone()["n"]
        return h.render(request, "team.html", people=people, roles=ROLES, can=can, bootstrap=bootstrap,
                        directors=h.directors, msg=request.query_params.get("msg"))

    @app.post("/staff/team")
    async def team_save(request: Request):
        v = h.staff_viewer(request)
        form = await request.form()
        if not v or not h.csrf_ok(request, form.get("csrf", "")):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            if not can_manage_team(c, v["email"]):
                return RedirectResponse("/staff/team?msg=Only+a+director+can+change+roles", status_code=303)
            for p in staff_list(c):
                e = p["email"]
                roles = [r for r, _ in ROLES if form.get(f"{e}:{r}")]
                name = (form.get(f"{e}:name") or "").strip()[:80] or None
                c.execute("INSERT INTO staff_member (email, name, roles, updated_by) VALUES (%s, %s, %s, %s) ON CONFLICT (email) "
                          "DO UPDATE SET name = EXCLUDED.name, roles = EXCLUDED.roles, updated_by = EXCLUDED.updated_by, updated_at = now()",
                          (e, name, roles, v["email"]))
            log(c, v["email"], "team", "roles updated")
        return RedirectResponse("/staff/team?msg=Roles+saved", status_code=303)

    # ------------------------------------------------------------------ search (command palette)
    @app.get("/staff/search.json")
    def search(request: Request, q: str = ""):
        v = h.staff_viewer(request)
        if not v:
            return JSONResponse({"error": "sign in"}, 403)
        q = q.strip()[:80]
        out = [{"kind": "Page", "label": label, "href": href} for href, label, _ in PAGES + [("/staff/emergency", "Emergency", set())]
               if not q or q.lower() in label.lower()]
        if len(q) >= 2:
            like = f"%{q}%"
            with h.db() as c:
                for r in c.execute("SELECT r.id, r.stage_name, r.status, e.slug, e.title FROM event_registration r JOIN event e ON e.id = r.event_id "
                                   "WHERE r.stage_name ILIKE %s OR r.email ILIKE %s OR r.vj_name ILIKE %s ORDER BY e.starts_at DESC, r.stage_name LIMIT 8",
                                   (like, like, like)).fetchall():
                    out.append({"kind": "Signup", "label": r["stage_name"], "detail": f"{r['title']} · {r['status'].replace('_', ' ')}",
                                "href": f"/staff?event={r['slug']}&sel={r['id']}"})
                for e in c.execute("SELECT slug, title, starts_at FROM event WHERE title ILIKE %s OR slug ILIKE %s ORDER BY starts_at DESC LIMIT 5",
                                   (like, like)).fetchall():
                    out.append({"kind": "Event", "label": e["title"], "detail": _pt_short(e["starts_at"]),
                                "href": f"/staff/events/{e['slug']}"})
                for t in c.execute("SELECT id, title FROM staff_task WHERE title ILIKE %s AND status <> 'done' ORDER BY due_at NULLS LAST LIMIT 5",
                                   (like,)).fetchall():
                    out.append({"kind": "Task", "label": t["title"], "href": f"/staff/tasks#t-{t['id']}"})
        return JSONResponse({"results": out[:20]})

    app.state.ensure_milestones = ensure_milestones
    app.state.staff_roles_of = roles_of


def _pt_short(d) -> str:
    """Staff's short date, in Pacific like every other date on the portal: "Fri 18 Dec 2026". Search used the
    stored UTC date, so a 7 PM show read as the next day (re-score follow-up, 20 Dec)."""
    from zoneinfo import ZoneInfo
    return d.astimezone(ZoneInfo("America/Los_Angeles")).strftime("%a %-d %b %Y")


def _pt_date(s: str):
    """A date (YYYY-MM-DD) from a form, as end of that day in Pacific time; empty or bad = None."""
    from zoneinfo import ZoneInfo
    try:
        d = datetime.strptime(s.strip(), "%Y-%m-%d")
    except (ValueError, AttributeError):
        return None
    return d.replace(hour=18, tzinfo=ZoneInfo("America/Los_Angeles"))
