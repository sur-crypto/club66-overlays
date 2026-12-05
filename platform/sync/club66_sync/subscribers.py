"""Transmission notifications for the audience (experience addendum 07; EX-08).

One purpose: telling people who asked that a transmission is coming. Nothing else is ever sent to this list
and nobody is enrolled in anything else. Viewing never needs an account.

- New signups (club66.tv or the share page) are pending until the person confirms by email (double opt-in).
- Imports from the existing club66.tv forms take only lists whose consent covers transmission notifications:
  the live overlay's "GET NOTIFIED" form (`live-notify`). The sidebar "JOIN_EMAIL" form (`signup`) did not say what
  it was for, so those addresses are held back and counted, not enrolled.
- Every message carries a one-click unsubscribe (RFC 8058 header and a link). Unsubscribing is final until the
  person signs up again.
- Reminders: the day before and as it starts, once per person, event and kind (delivery log).
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, available_timezones

from fastapi import Form, Request, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

PT = ZoneInfo("America/Los_Angeles")
EMAIL = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
IMPORTABLE = {"live-notify": "Submitted the “GET NOTIFIED” form in the club66.tv live overlay"}
HELD_BACK = {"signup": "The club66.tv sidebar “JOIN_EMAIL” form did not say what it was for"}


def add_subscriber_routes(app, h) -> None:
    """h: db, render, csrf_ok, staff_viewer, mailer, message, base_url, secret, limiter, client_ip, origins."""

    def token(sid, purpose: str) -> str:
        return hmac.new(h.secret.encode(), f"sub:{purpose}:{sid}".encode(), hashlib.sha256).hexdigest()[:32]

    def link(sid, purpose):
        return f"{h.base_url}/s/{purpose}/{sid}/{token(sid, purpose)}"

    def valid(sid, purpose, tok) -> bool:
        return bool(UUID.fullmatch(sid or "")) and hmac.compare_digest(token(sid, purpose), tok or "")

    def page(title, lines, button=None, status=200):
        body = "".join(f"<p>{l}</p>" for l in lines)
        form = (f'<form method="post"><button type="submit">{button}</button></form>') if button else ""
        return HTMLResponse(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>CLUB66 — {title}</title>
<style>body{{background:#060606;color:#e9e4da;font:16px/1.5 Helvetica Neue,Helvetica,Arial,sans-serif;max-width:520px;margin:0 auto;padding:40px 22px}}
h1{{font-weight:300;letter-spacing:.1em;text-transform:uppercase;font-size:24px}}p{{color:rgba(233,228,218,.78)}}
button{{min-height:48px;padding:0 20px;background:#e9e4da;color:#0a0a0a;border:0;font:inherit;letter-spacing:.14em;text-transform:uppercase;cursor:pointer}}
a{{color:#e9e4da}}:focus-visible{{outline:2px solid #e9e4da;outline-offset:2px}}</style></head>
<body><p style="letter-spacing:.3em;font-size:12px">CLUB66</p><h1>{title}</h1>{body}{form}
<p><a href="https://club66.tv/">club66.tv</a></p></body></html>""", status)

    # ---------------------------------------------------------------- public
    @app.post("/public/v1/subscribe")
    async def subscribe(request: Request):
        if not h.limiter.allow(f"sub:{h.client_ip(request)}", 6, 3600):
            return JSONResponse({"error": "slow down"}, 429)
        try:
            data = await request.json() if request.headers.get("content-type", "").startswith("application/json") \
                else dict(await request.form())
        except Exception:
            data = {}
        email = str(data.get("email", "")).strip()
        tz = str(data.get("timezone", ""))
        resp = JSONResponse({"ok": True, "message": "Check your email to confirm."})   # same answer whatever happens
        origin = request.headers.get("origin")
        if origin in h.origins:
            resp.headers["Access-Control-Allow-Origin"] = origin
        if not EMAIL.match(email) or len(email) > 254 or not h.limiter.allow(f"sub-email:{email.lower()}", 2, 3600):
            return resp
        with h.db() as c:
            row = c.execute("INSERT INTO subscriber (email, source, consent_evidence, timezone) VALUES (%s, 'club66.tv', %s, %s) "
                            "ON CONFLICT (lower(email)) DO UPDATE SET status = CASE WHEN subscriber.status = 'unsubscribed' "
                            "THEN 'pending' ELSE subscriber.status END, timezone = coalesce(EXCLUDED.timezone, subscriber.timezone) "
                            "RETURNING id, status, email",
                            (email, f"Asked for transmission notifications on club66.tv, {datetime.now(timezone.utc).isoformat()[:19]}Z",
                             tz if tz in available_timezones() else None)).fetchone()
            if row["status"] == "pending":
                text, html_body = h.message("Confirm transmission notifications",
                                            ["You asked CLUB66 to tell you when a transmission is about to start.",
                                             "Confirm with the button. We'll only email you about transmissions, and every email has a one-click unsubscribe.",
                                             "If this wasn't you, ignore this email: nothing more will be sent."],
                                            ("Confirm", link(row["id"], "confirm")))
                try:
                    h.mailer.send(row["email"], "Confirm CLUB66 transmission notifications", text, html_body)
                except Exception:
                    pass
        return resp

    @app.options("/public/v1/subscribe")
    def subscribe_preflight(request: Request):
        resp = JSONResponse({})
        if request.headers.get("origin") in h.origins:
            resp.headers.update({"Access-Control-Allow-Origin": request.headers["origin"], "Access-Control-Allow-Methods": "POST",
                                 "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "86400"})
        return resp

    @app.get("/s/confirm/{sid}/{tok}")
    def confirm(sid: str, tok: str):
        if not valid(sid, "confirm", tok):
            return page("Link not valid", ["This confirmation link is not valid."], status=400)
        with h.db() as c:
            c.execute("UPDATE subscriber SET status = 'confirmed', confirmed_at = now(), unsubscribed_at = NULL "
                      "WHERE id = %s AND status = 'pending'", (sid,))
        return page("You're on the list", ["We'll email you before each CLUB66 transmission, and nothing else.",
                                           f'You can <a href="{link(sid, "unsubscribe")}">unsubscribe</a> at any time.'])

    @app.get("/s/unsubscribe/{sid}/{tok}")
    def unsubscribe_page(sid: str, tok: str):
        # A GET only shows the button: mail scanners that open links must not unsubscribe people.
        if not valid(sid, "unsubscribe", tok):
            return page("Link not valid", ["This unsubscribe link is not valid."], status=400)
        return page("Unsubscribe", ["Stop transmission notifications from CLUB66?"], button="Unsubscribe")

    @app.post("/s/unsubscribe/{sid}/{tok}")
    def unsubscribe(sid: str, tok: str):
        if not valid(sid, "unsubscribe", tok):
            return page("Link not valid", ["This unsubscribe link is not valid."], status=400)
        with h.db() as c:
            c.execute("UPDATE subscriber SET status = 'unsubscribed', unsubscribed_at = now() WHERE id = %s", (sid,))
        return page("Unsubscribed", ["You won't get any more emails from this list."])

    # ---------------------------------------------------------------- reminders
    def send_due() -> int:
        """Send reminders that are due now; each person, event and kind at most once."""
        sent = 0
        with h.db() as c:
            due = c.execute(
                "SELECT e.*, k.kind FROM event e CROSS JOIN (VALUES ('day_before'), ('starting')) k(kind) "
                "WHERE e.publish_state = 'published' AND ("
                " (k.kind = 'day_before' AND now() BETWEEN e.starts_at - interval '26 hours' AND e.starts_at - interval '20 hours') OR"
                " (k.kind = 'starting' AND now() BETWEEN e.starts_at - interval '30 minutes' AND e.starts_at + interval '10 minutes'))").fetchall()
            for ev in due:
                subs = c.execute("SELECT s.id, s.email, s.timezone FROM subscriber s WHERE s.status = 'confirmed' AND NOT EXISTS ("
                                 "SELECT 1 FROM subscriber_delivery d WHERE d.subscriber_id = s.id AND d.event_id = %s AND d.kind = %s)",
                                 (ev["id"], ev["kind"])).fetchall()
                for s in subs:
                    if not c.execute("INSERT INTO subscriber_delivery (subscriber_id, event_id, kind) VALUES (%s,%s,%s) "
                                     "ON CONFLICT DO NOTHING RETURNING 1", (s["id"], ev["id"], ev["kind"])).fetchone():
                        continue
                    pt = ev["starts_at"].astimezone(PT).strftime("%A %-d %B, %-I:%M %p %Z")
                    local = ""
                    if s["timezone"] and s["timezone"] != "America/Los_Angeles":
                        local = f" ({ev['starts_at'].astimezone(ZoneInfo(s['timezone'])).strftime('%-I:%M %p %Z')} where you are)"
                    name = " · ".join(x for x in (ev["series"], ev["title"]) if x)
                    first = (f"Tomorrow: {name}, {pt}{local}." if ev["kind"] == "day_before" else f"Starting now: {name}.")
                    unsub = link(s["id"], "unsubscribe")
                    text, html_body = h.message(name, [first, "Watch on club66.tv, Twitch or Mixcloud. No account needed.",
                                                       f"Unsubscribe from transmission notifications: {unsub}"],
                                                ("Open", f"https://club66.tv/live/{ev['public_slug']}"))
                    try:
                        pid = h.mailer.send(s["email"], f"CLUB66 — {first.split(':')[0]}: {name}", text, html_body,
                                            headers={"List-Unsubscribe": f"<{unsub}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})
                        c.execute("UPDATE subscriber_delivery SET status = 'sent', provider_id = %s WHERE subscriber_id = %s "
                                  "AND event_id = %s AND kind = %s", (pid, s["id"], ev["id"], ev["kind"]))
                        sent += 1
                    except Exception as e:
                        c.execute("UPDATE subscriber_delivery SET status = 'failed', error = %s WHERE subscriber_id = %s "
                                  "AND event_id = %s AND kind = %s", (str(e)[:300], s["id"], ev["id"], ev["kind"]))
        return sent

    app.state.send_reminders = send_due
    if h.interval_s:
        @app.on_event("startup")
        def _reminders():
            def loop():
                while True:
                    try:
                        send_due()
                    except Exception:
                        pass
                    time.sleep(h.interval_s)
            threading.Thread(target=loop, daemon=True, name="reminders").start()

    # ---------------------------------------------------------------- staff
    @app.get("/staff/audience")
    def audience(request: Request, msg: str = ""):
        if not h.staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            counts = {r["status"]: r["n"] for r in c.execute("SELECT status, count(*) AS n FROM subscriber GROUP BY status")}
            imports = c.execute("SELECT * FROM subscriber_import ORDER BY at DESC LIMIT 10").fetchall()
            log = c.execute("SELECT e.title, d.kind, d.status, count(*) AS n, max(d.at) AS last FROM subscriber_delivery d "
                            "JOIN event e ON e.id = d.event_id GROUP BY e.title, d.kind, d.status ORDER BY last DESC LIMIT 20").fetchall()
        return h.render(request, "audience.html", counts=counts, imports=imports, log=log, msg=msg,
                        importable=IMPORTABLE, held_back=HELD_BACK)

    @app.post("/staff/audience/import")
    async def audience_import(request: Request, csrf: str = Form(""), form_name: str = Form(""), file: UploadFile = File(None)):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        raw = (await file.read())[:5_000_000].decode("utf-8", errors="replace") if file else ""
        rows = list(csv.DictReader(io.StringIO(raw)))
        with h.db() as c:
            if form_name not in IMPORTABLE:
                why = HELD_BACK.get(form_name, "Unknown form: its consent can't be confirmed")
                c.execute("INSERT INTO subscriber_import (form_name, imported, skipped, held_back, note, by_email) VALUES (%s,0,0,%s,%s,%s)",
                          (form_name[:40] or "?", len(rows), why, v["email"]))
                return RedirectResponse(f"/staff/audience?msg=Held back {len(rows)}: {why}. Nobody was added.", status_code=303)
            imported = skipped = 0
            for r in rows:
                email = (r.get("email") or r.get("Email") or "").strip()
                when = (r.get("created_at") or r.get("Date") or "").strip()[:25]
                if not EMAIL.match(email) or len(email) > 254:
                    skipped += 1
                    continue
                got = c.execute("INSERT INTO subscriber (email, status, source, consent_evidence, confirmed_at) "
                                "VALUES (%s, 'confirmed', %s, %s, now()) ON CONFLICT (lower(email)) DO NOTHING RETURNING 1",
                                (email, f"club66.tv {form_name} (Netlify import)", f"{IMPORTABLE[form_name]}{', ' + when if when else ''}")).fetchone()
                imported += 1 if got else 0
                skipped += 0 if got else 1          # duplicates and anyone who already unsubscribed stay as they are
            c.execute("INSERT INTO subscriber_import (form_name, imported, skipped, held_back, note, by_email) VALUES (%s,%s,%s,0,%s,%s)",
                      (form_name, imported, skipped, IMPORTABLE[form_name], v["email"]))
        return RedirectResponse(f"/staff/audience?msg=Imported {imported}; skipped {skipped} (invalid, duplicates or unsubscribed).", status_code=303)
