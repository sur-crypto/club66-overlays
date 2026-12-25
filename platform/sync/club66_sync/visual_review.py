"""Acquired-visuals review in the portal (Remote Visual Sources addendum 06).

The engine reports its acquired clips with each telemetry post; staff approve or reject them here from any
browser; the decision goes back to the engine in the telemetry reply and stays pending until the engine
confirms it applied it. Approval never bypasses the engine's own photosensitivity, rights and destination
checks. Previews are small stills the engine sends when asked; clips never leave the engine server.
"""

from __future__ import annotations

import base64
import re

from fastapi import Form, Request
from fastapi.responses import RedirectResponse, Response

ASSET = re.compile(r"^[a-z0-9-]{1,90}$")
DISC_KEY = re.compile(r"^[a-z]+:[A-Za-z0-9_-]{4,40}$")


def may_approve(r: dict) -> bool:
    """Whether a clip may be approved: the engine says so under its flash policy ("warn": a measured flashing clip
    may play, Director 20 Dec). An engine that does not say falls back to the flash check alone."""
    return bool(r.get("approvable", r.get("photosensitive_safe")))


def add_visual_review_routes(app, h) -> None:
    """h: db, render, csrf_ok, staff_viewer, telemetry() -> body or None."""

    def sync(c, body: dict) -> dict:
        """Called with each engine telemetry post: store previews, mark confirmed decisions, return what to send."""
        for aid, b64 in (body.get("visual_previews") or {}).items():
            if ASSET.match(aid):
                try:
                    data = base64.b64decode(b64, validate=True)
                except ValueError:
                    continue
                if data[:3] == b"\xff\xd8\xff" and len(data) <= 200_000:
                    c.execute("INSERT INTO visual_preview (asset_id, jpeg) VALUES (%s, %s) ON CONFLICT (asset_id) DO UPDATE "
                              "SET jpeg = EXCLUDED.jpeg, updated_at = now()", (aid, data))
        acks = [a for a in (body.get("visual_review_acks") or []) if re.fullmatch(r"[0-9a-f-]{36}", str(a))]
        if acks:
            c.execute("UPDATE visual_decision SET delivered_at = coalesce(delivered_at, now()) WHERE id::text = ANY(%s)", (acks,))
        pending = c.execute("SELECT id, asset_id, decision, actor FROM visual_decision WHERE delivered_at IS NULL "
                            "AND created_at > now() - interval '7 days' ORDER BY created_at LIMIT 20").fetchall()
        have = {r["asset_id"] for r in c.execute("SELECT asset_id FROM visual_preview").fetchall()}
        want = [r["id"] for r in body.get("visual_review") or [] if ASSET.match(str(r.get("id", ""))) and r["id"] not in have][:10]
        return {"visual_decisions": [{"id": str(p["id"]), "asset": p["asset_id"], "decision": p["decision"], "actor": p["actor"]}
                                     for p in pending], "need_previews": want}

    app.state.visual_review_sync = sync

    @app.get("/staff/visuals")
    def visuals_page(request: Request, msg: str = "", show: str = "review", q: str = ""):
        if not h.staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        t = h.telemetry()
        rows = (t or {}).get("visual_review") or []
        with h.db() as c:
            pending = {r["asset_id"]: r for r in c.execute(
                "SELECT asset_id, decision, actor, created_at FROM visual_decision WHERE delivered_at IS NULL").fetchall()}
            have = {r["asset_id"] for r in c.execute("SELECT asset_id FROM visual_preview").fetchall()}
        def state(r):
            return "approved" if r.get("approved") else "rejected" if r.get("rejected") else \
                "failed" if not may_approve(r) else "review"
        for r in rows:
            r["may"] = may_approve(r)
        counts = {k: sum(1 for r in rows if state(r) == k) for k in ("review", "approved", "rejected", "failed")}
        counts["all"] = len(rows)
        # Discovered: metadata only from creators' public channels. Never playable; shortlisting asks the creator.
        disc = [d for d in (t or {}).get("visual_discovery") or [] if DISC_KEY.match(str(d.get("key", "")))]
        with h.db() as c:
            dec = {r["key"]: r for r in c.execute("SELECT * FROM visual_discovery_decision").fetchall()}
        for d in disc:
            d["decision"] = dec.get(d["key"])
        counts["discovered"] = sum(1 for d in disc if not d["decision"])
        show = show if show in counts else "review"
        ql = q.strip().lower()[:80]
        shown = [r for r in rows if (show == "all" or state(r) == show) and
                 (not ql or any(ql in str(r.get(k) or "").lower() for k in ("title", "creator", "credit", "source", "item"))
                  or any(ql in d.lower() for d in r.get("descriptors") or []))]
        ql2 = q.strip().lower()
        disc_shown = [d for d in disc if not ql2 or ql2 in (d.get("title") or "").lower() or ql2 in (d.get("source") or "").lower()]
        disc_shown.sort(key=lambda d: (d["decision"] is not None, d.get("published") or ""), reverse=False)
        return h.render(request, "visuals.html", disc=disc_shown, rows=shown, all_rows=rows, pending=pending, have=have, engine=bool(t), msg=msg,
                        show=show, q=q.strip(), counts=counts)

    @app.post("/staff/visuals/discovery")
    def discovery_decide(request: Request, csrf: str = Form(""), key: str = Form(""), decision: str = Form("")):
        """Shortlist (ask the creator for a licence and delivery: a tracker task) or dismiss a discovered item."""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        found = next((d for d in ((h.telemetry() or {}).get("visual_discovery") or []) if d.get("key") == key), None)
        if not DISC_KEY.match(key) or decision not in ("shortlisted", "dismissed", "undo") or (decision != "undo" and not found):
            return RedirectResponse("/staff/visuals?show=discovered", status_code=303)
        with h.db() as c:
            if decision == "undo":
                c.execute("DELETE FROM visual_discovery_decision WHERE key = %s", (key,))
                msg = "Back in the list"
            else:
                task = None
                if decision == "shortlisted":
                    task = c.execute("INSERT INTO staff_task (title, next_action, role, created_by) VALUES (%s, %s, 'visuals', %s) RETURNING id",
                                     (f"Ask {found.get('source')} about “{(found.get('title') or '')[:90]}”"[:160],
                                      "Ask the creator for a licence for online broadcast, and a delivery link; add it as an approved source",
                                      v["email"])).fetchone()["id"]
                c.execute("INSERT INTO visual_discovery_decision (key, decision, title, actor, task_id) VALUES (%s, %s, %s, %s, %s) "
                          "ON CONFLICT (key) DO UPDATE SET decision = EXCLUDED.decision, actor = EXCLUDED.actor, task_id = coalesce(EXCLUDED.task_id, visual_discovery_decision.task_id), at = now()",
                          (key, decision, (found.get("title") or "")[:200], v["email"], task))
                msg = "Shortlisted: a task to ask the creator is in the tracker" if task else "Dismissed"
        return RedirectResponse(f"/staff/visuals?show=discovered&msg={msg.replace(' ', '+')}", status_code=303)

    @app.get("/staff/visuals/preview/{aid}.jpg")
    def preview(request: Request, aid: str):
        if not h.staff_viewer(request) or not ASSET.match(aid):
            return Response(status_code=404)
        with h.db() as c:
            r = c.execute("SELECT jpeg FROM visual_preview WHERE asset_id = %s", (aid,)).fetchone()
        return Response(bytes(r["jpeg"]), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"}) if r \
            else Response(status_code=404)

    @app.post("/staff/visuals")
    async def decide(request: Request):
        form = await request.form()
        csrf, asset, decision, all_safe = (form.get(k, "") for k in ("csrf", "asset", "decision", "all_safe"))
        picked = [a for a in form.getlist("pick") if ASSET.match(a)]     # several chosen on the page
        back = form.get("back", "")
        back = back if back.startswith("?") and "//" not in back else ""
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        t = h.telemetry() or {}
        rows = {r["id"]: r for r in t.get("visual_review") or [] if ASSET.match(str(r.get("id", "")))}
        if all_safe:
            targets = [aid for aid, r in rows.items() if not r.get("approved") and not r.get("rejected") and may_approve(r)]
            decision = "approve"
        elif picked and decision in ("approve", "reject"):
            targets = [a for a in picked if a in rows]
        else:
            targets = [asset] if asset in rows and decision in ("approve", "reject") else []
        if decision == "approve":
            targets = [a for a in targets if may_approve(rows[a])]       # never approve what the flash policy refuses
        with h.db() as c:
            for a in targets:
                c.execute("INSERT INTO visual_decision (asset_id, decision, actor) VALUES (%s, %s, %s)", (a, decision, v["email"]))
        n = len(targets)
        msg = (f"Sent to the engine: {n} {'approval' if decision == 'approve' else 'rejection'}{'s' if n != 1 else ''}" if n else
               "Nothing to send." if not picked else "Nothing sent: clips that failed the flash check can never be approved.")
        sep = "&" if back else "?"
        return RedirectResponse(f"/staff/visuals{back}{sep}msg={msg.replace(' ', '+')}", status_code=303)
