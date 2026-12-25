"""Permanent registration calendar (Artist Sync spec 03, director's instruction of 5 December 2026).

/join lists the future sessions whose registration staff have opened and whose deadline has not passed, from the
event record itself (never a second calendar). Each event's registration is unpublished, open, closed or withdrawn on
its own; only the date, title, deadline and formats are shown, never the line-up. Applying goes to the event's own
/join/{slug} form, so December 18's link and workflow are unchanged. When nothing is open, an honest empty state
offers a separately consented "tell me about future sessions" list (double opt-in, one-click unsubscribe), which is
used for nothing else.
"""

from __future__ import annotations

import hashlib
import json
import hmac
import re
from datetime import datetime, time as dtime, timezone

from fastapi import Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

# Short names for the listing (the form itself keeps the full descriptions).
SHORT = {"live_av_set": "live on camera", "live_audio_set": "live audio only", "prerecorded_mix": "prerecorded mix",
         "original_productions": "original productions", "cleared_av_performance": "recorded audiovisual performance",
         "vj_live": "live VJ feed", "vj_recorded": "recorded visual performance", "vj_collection": "visual loops"}
STATES = [("unpublished", "Not published"), ("open", "Open"), ("closed", "Closed"), ("withdrawn", "Withdrawn")]
UUID = re.compile(r"^[0-9a-f-]{36}$")
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")


def add_registration_routes(app, h) -> None:
    """h: db, render, csrf_ok, staff_viewer, viewer, notify, base_url, secret, limiter, client_ip, formats (dict), pt (tz)."""

    def listed(c):
        return c.execute("SELECT * FROM event WHERE registration_state = 'open' AND registration_open AND reply_by > now() "
                         "AND starts_at > now() ORDER BY starts_at").fetchall()

    @app.get("/join")
    def calendar(request: Request):
        v = h.viewer(request)
        with h.db() as c:
            evs = listed(c)
            mine = {}
            if v and v["kind"] == "artist":
                for r in c.execute("SELECT event_id, status FROM event_registration WHERE lower(email) = lower(%s)", (v["email"],)).fetchall():
                    mine[r["event_id"]] = r["status"]
        offered = {}
        for e in evs:
            allowed = [f for f in (e["registration_formats"] or list(h.formats)) if f in h.formats]
            offered[e["id"]] = {"Music": [SHORT[f] for f in allowed if not f.startswith("vj_")],
                                "Visuals": [SHORT[f] for f in allowed if f.startswith("vj_")]}
        return h.render(request, "join_list.html", evs=evs, offered=offered, mine=mine, sent=request.query_params.get("sent"),
                        signed_in=request.query_params.get("signed_in") == "1")

    # ------------------------------------------------------------------ future invitations (own consent, own list)
    def token(iid, purpose):
        return hmac.new(h.secret.encode(), f"invite:{purpose}:{iid}".encode(), hashlib.sha256).hexdigest()[:32]

    def link(iid, purpose):
        return f"{h.base_url}/join/interest/{purpose}/{iid}/{token(iid, purpose)}"

    def valid(iid, purpose, tok):
        return bool(UUID.fullmatch(iid or "")) and hmac.compare_digest(token(iid, purpose), tok or "")

    @app.post("/join/interest")
    def interest(request: Request, csrf: str = Form(""), email: str = Form(""), consent: str = Form(""), website: str = Form("")):
        if not h.csrf_ok(request, csrf):
            return RedirectResponse("/join", status_code=303)
        email = email.strip()
        if website:                                   # honeypot
            return RedirectResponse("/join?sent=1", status_code=303)
        if not EMAIL.match(email) or len(email) > 254 or not consent:
            return RedirectResponse("/join?sent=invalid#future", status_code=303)
        if not (h.limiter.allow(f"interest:{h.client_ip(request)}", 5, 3600) and h.limiter.allow(f"interest:{email.lower()}", 2, 3600)):
            return RedirectResponse("/join?sent=1", status_code=303)
        with h.db() as c:
            row = c.execute("INSERT INTO invite_interest (email, consent_evidence) VALUES (%s, %s) ON CONFLICT ((lower(email))) "
                            "DO UPDATE SET status = CASE WHEN invite_interest.status = 'unsubscribed' THEN 'pending' ELSE invite_interest.status END "
                            "RETURNING id, status",
                            (email, f"ticked 'Email me when CLUB66 opens signup for a future session' on /join, "
                                    f"{datetime.now(timezone.utc).isoformat()}")).fetchone()
            if row["status"] == "pending":
                h.notify(c, f"interest-confirm:{row['id']}:{int(datetime.now().timestamp() // 3600)}", "interest_confirm", email,
                         "Confirm: tell me about future CLUB66 sessions", "Confirm your email",
                         ["You asked CLUB66 to email you when signup opens for a future session.",
                          "Confirm with the button below. We'll use this address for that and nothing else, and every email has a one-click way out.",
                          "If this wasn't you, ignore this email: nothing will be sent."],
                         ("Confirm", link(row["id"], "confirm")))
        return RedirectResponse("/join?sent=1#future", status_code=303)

    def page(title, lines, button=None, status=200):
        body = "".join(f"<p>{l}</p>" for l in lines)
        form = f'<form method="post"><button type="submit">{button}</button></form>' if button else ""
        return HTMLResponse(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} · CLUB66</title>
<style>body{{background:#060606;color:#e9e4da;font:16px/1.5 Helvetica Neue,Helvetica,Arial,sans-serif;max-width:520px;margin:0 auto;padding:40px 22px}}
h1{{font-weight:300;letter-spacing:.1em;text-transform:uppercase;font-size:24px}}p{{color:rgba(233,228,218,.78)}}
button{{min-height:48px;padding:0 20px;background:#e9e4da;color:#0a0a0a;border:0;font:inherit;letter-spacing:.14em;text-transform:uppercase;cursor:pointer}}
a{{color:#e9e4da}}:focus-visible{{outline:2px solid #e9e4da;outline-offset:2px}}</style></head>
<body><p style="letter-spacing:.3em;font-size:12px">CLUB66</p><h1>{title}</h1>{body}{form}
<p><a href="/join">Sessions open for signup</a></p></body></html>""", status)

    @app.get("/join/interest/{purpose}/{iid}/{tok}")
    def interest_link(purpose: str, iid: str, tok: str):
        if purpose not in ("confirm", "unsubscribe") or not valid(iid, purpose, tok):
            return page("Link not valid", ["This link is not valid or has been changed."], status=400)
        if purpose == "confirm":
            with h.db() as c:
                c.execute("UPDATE invite_interest SET status = 'confirmed', confirmed_at = coalesce(confirmed_at, now()) "
                          "WHERE id = %s AND status = 'pending'", (iid,))
            return page("Confirmed", ["We'll email you when signup opens for a future CLUB66 session. Nothing else."])
        return page("Stop these emails?", ["You'll get no more emails about future sessions."], "Unsubscribe")

    @app.post("/join/interest/unsubscribe/{iid}/{tok}")
    def interest_unsubscribe(iid: str, tok: str):
        # RFC 8058 one-click: the mail client posts here directly.
        if not valid(iid, "unsubscribe", tok):
            return page("Link not valid", ["This link is not valid or has been changed."], status=400)
        with h.db() as c:
            c.execute("UPDATE invite_interest SET status = 'unsubscribed', unsubscribed_at = now() WHERE id = %s", (iid,))
        return page("Unsubscribed", ["You'll get no more emails about future sessions."])

    # ------------------------------------------------------------------ staff: registration per event
    @app.post("/staff/events/{slug}/registration")
    async def registration_save(request: Request, slug: str):
        v = h.staff_viewer(request)
        form = await request.form()
        if not v or not h.csrf_ok(request, form.get("csrf", "")):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        state = form.get("state", "")
        fmts = [f for f in form.getlist("formats") if f in h.formats]
        errors = []
        with h.db() as c:
            ev = c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()
            if not ev:
                return RedirectResponse("/staff", status_code=303)
            reply_by = _day_end(form.get("reply_by", ""), h.pt) or ev["reply_by"]
            due = _day_end(form.get("recordings_due", ""), h.pt) if form.get("recordings_due") else None
            try:
                minutes = int(form.get("default_set_minutes") or ev["default_set_minutes"])
                assert 15 <= minutes <= 240
            except (ValueError, AssertionError):
                minutes = ev["default_set_minutes"]; errors.append("set length must be 15 to 240 minutes")
            if reply_by > ev["starts_at"]:
                errors.append("the signup deadline must be before the show"); reply_by = ev["reply_by"]
            if due and due > ev["starts_at"]:
                errors.append("recorded files must be due before the show"); due = ev["recordings_due"]
            elif due and due < reply_by:
                errors.append("recorded files are due after signups close (artists are confirmed first)"); due = ev["recordings_due"]
            if state not in dict(STATES):
                state = ev["registration_state"]
            if not fmts:
                fmts = ev["registration_formats"] or list(h.formats)
            # All or nothing (round-11 review: the valid fields were saved and the page said "Not saved").
            if errors:
                msg = "Not saved: " + "; ".join(errors)
                return RedirectResponse(f"/staff/events/{slug}/signup?msg={msg.replace(' ', '+')}", status_code=303)
            new_fmts = None if set(fmts) == set(h.formats) else fmts
            day = lambda d: d.astimezone(h.pt).strftime("%a %-d %b") if d else "none"
            label = dict(STATES)
            diff = {k: [a, b] for k, a, b in (
                ("state", label.get(ev["registration_state"], ev["registration_state"]), label[state]),
                ("sign up by", day(ev["reply_by"]), day(reply_by)), ("files due", day(ev["recordings_due"]), day(due)),
                ("set length", f"{ev['default_set_minutes']} min", f"{minutes} min"),
                ("formats", "all" if not ev["registration_formats"] else ", ".join(ev["registration_formats"]),
                 "all" if not new_fmts else ", ".join(new_fmts))) if a != b}
            c.execute("UPDATE event SET registration_state = %s, registration_open = %s, reply_by = %s, recordings_due = %s, "
                      "default_set_minutes = %s, registration_formats = %s WHERE id = %s",
                      (state, state == "open", reply_by, due, minutes, new_fmts, ev["id"]))
            c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)",
                      (v["email"], f"event:{ev['id']}", f"registration {dict(STATES)[state].lower()}"))
            if diff:          # the event's own history, as Event Studio shows it (no revision bump: nothing public moved)
                c.execute("UPDATE event SET history = history || %s::jsonb WHERE id = %s",
                          (json.dumps([{"at": datetime.now(timezone.utc).isoformat(), "by": v["email"], "what": "signup settings", "changed": diff}]), ev["id"]))
        msg = f"Registration {dict(STATES)[state].lower()}"
        return RedirectResponse(f"/staff/events/{slug}/signup?msg={msg.replace(' ', '+')}", status_code=303)

    @app.post("/staff/events/{slug}/invite-interested")
    def invite_interested(request: Request, slug: str, csrf: str = Form("")):
        """Tell the people who asked about future sessions that this one is open. Once per person per event."""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        n = 0
        with h.db() as c:
            ev = c.execute("SELECT * FROM event WHERE slug = %s AND registration_state = 'open' AND reply_by > now()", (slug,)).fetchone()
            if ev:
                for p in c.execute("SELECT i.* FROM invite_interest i WHERE i.status = 'confirmed' AND NOT EXISTS "
                                   "(SELECT 1 FROM invite_interest_sent s WHERE s.interest_id = i.id AND s.event_id = %s)", (ev["id"],)).fetchall():
                    c.execute("INSERT INTO invite_interest_sent (interest_id, event_id, sent_by) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                              (p["id"], ev["id"], v["email"]))
                    if h.notify(c, f"interest-invite:{p['id']}:{ev['id']}", "interest_invite", p["email"],
                                f"Signup open: {ev['title']}", f"{ev['title']} is open for signup",
                                [f"{ev['title']}: {h.fmt_pt(ev['starts_at'])}. Sign up by {h.fmt_day_pt(ev['reply_by'])} (Pacific).",
                                 "Registering is not a booking: we confirm slots by email.",
                                 f"You're getting this because you asked to hear about future CLUB66 sessions. Stop these emails: {link(p['id'], 'unsubscribe')}"],
                                ("See the session and register", f"{h.base_url}/join"),
                                headers={"List-Unsubscribe": f"<{link(p['id'], 'unsubscribe')}>",
                                         "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}):
                        n += 1
        return RedirectResponse(f"/staff/events/{slug}/signup?msg=Invitation+sent+to+{n}+{'person' if n == 1 else 'people'}", status_code=303)

    def interest_counts(c, ev_id=None):
        r = c.execute("SELECT count(*) FILTER (WHERE status = 'confirmed') AS confirmed, "
                      "count(*) FILTER (WHERE status = 'pending') AS pending FROM invite_interest").fetchone()
        sent = c.execute("SELECT count(*) AS n FROM invite_interest_sent WHERE event_id = %s", (ev_id,)).fetchone()["n"] if ev_id else 0
        return {**r, "sent": sent}

    app.state.interest_counts = interest_counts


def _day_end(s: str, pt):
    """YYYY-MM-DD from a form, as the end of that day in Pacific time; None if empty or invalid."""
    try:
        d = datetime.strptime((s or "").strip(), "%Y-%m-%d")
    except ValueError:
        return None
    return datetime.combine(d.date(), dtime(23, 59, 59), tzinfo=pt)
