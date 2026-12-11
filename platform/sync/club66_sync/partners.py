"""Partner marks, placements and commercial delivery (Partner Marks & Commercial Delivery addendum).

Everything is OFF by default and fails closed. A placement shows only when all of these hold at that moment:
- its campaign is approved by a director (SYNC_DIRECTOR_EMAILS) and not paused, revoked or completed;
- the sponsor's current mark revision is approved (website marks);
- production verified the placement (preview, disclosure, destination policy) and switched it on;
- now is inside the campaign dates and the placement window, for that event or series;
- the surface matches, and for broadcast the engine's destination is expressly permitted;
- no operator has suppressed it (latched until resumed), and no exclusive-category conflict exists.

Website: one player-adjacent mark, an ordinary first-party link through /go/<placement>, which redirects only to
that placement's approved HTTPS address while it is eligible (never an address from the request). Broadcast:
a non-clickable credit in the engine's sponsor layer; emergency states remove it. Measurement is aggregate:
rendered marks and clicks per day, test traffic apart, no personal data; broadcast seconds come from the
engine's own reports of the layer being on.
"""

from __future__ import annotations

import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse, Response

PT = ZoneInfo("America/Los_Angeles")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
SVG_NS = "http://www.w3.org/2000/svg"
SVG_TAGS = {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "title", "desc", "defs",
            "linearGradient", "radialGradient", "stop", "clipPath"}
SVG_ATTRS = {"d", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height", "viewBox", "points",
             "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "fill-rule",
             "clip-rule", "opacity", "fill-opacity", "stroke-opacity", "transform", "id", "offset", "stop-color",
             "stop-opacity", "gradientUnits", "gradientTransform", "clip-path", "preserveAspectRatio", "version"}


def clean_svg(raw: bytes) -> str:
    """A vector mark with no script, events, styles, links or external references, re-serialised from an
    allowlist (so comments, processing instructions and anything unknown are dropped). Raises ValueError."""
    if len(raw) > 100_000:
        raise ValueError("the mark is over 100 KB")
    text = raw.decode("utf-8", errors="strict")
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("DOCTYPE and entities are not allowed")
    root = ET.fromstring(text)

    def walk(el, out_parent=None):
        tag = el.tag.split("}")[-1]
        if tag not in SVG_TAGS:
            raise ValueError(f"<{tag}> is not allowed in a mark")
        attrs = {}
        for k, v in el.attrib.items():
            name = k.split("}")[-1]
            if name not in SVG_ATTRS:
                raise ValueError(f"attribute {name} is not allowed")
            if re.search(r"(javascript|data:|https?:|//|expression|@import)", v, re.I) or \
                    ("url(" in v and not re.fullmatch(r"url\(#[A-Za-z][\w-]*\)", v.strip())):
                raise ValueError(f"{name} refers outside the mark")
            attrs[name] = v
        node = ET.Element(f"{{{SVG_NS}}}{tag}", attrs) if out_parent is None else ET.SubElement(out_parent, f"{{{SVG_NS}}}{tag}", attrs)
        if tag in ("title", "desc") and el.text:
            node.text = el.text[:200]
        for ch in el:
            walk(ch, node)
        return node

    if root.tag.split("}")[-1] != "svg":
        raise ValueError("not an SVG")
    ET.register_namespace("", SVG_NS)
    return ET.tostring(walk(root), encoding="unicode")


def eligible(c, surface: str, now: datetime | None = None, destination: str | None = None, state: str | None = None) -> list:
    """Placements that may show on a surface right now (see module docstring). Highest priority first."""
    now = now or datetime.now(timezone.utc)
    rows = c.execute(
        "SELECT p.*, c.sponsor_id, c.exclusive_category, c.disclosure_copy, s.name AS sponsor_name, s.category, "
        "s.accessible_name AS sponsor_alt, s.mark_approved_revision, c.event_ref, c.series_scope "
        "FROM placement p JOIN campaign c ON c.id = p.campaign_id JOIN sponsor s ON s.id = c.sponsor_id "
        "WHERE p.surface = %s AND p.enabled AND p.verified_at IS NOT NULL AND p.suppressed_at IS NULL "
        "AND c.lifecycle = 'approved' AND %s::date BETWEEN c.starts_on AND c.ends_on "
        "AND (p.starts_at IS NULL OR p.starts_at <= %s) AND (p.ends_at IS NULL OR p.ends_at > %s) "
        "ORDER BY p.priority DESC, p.created_at", (surface, now.astimezone(PT).date(), now, now)).fetchall()
    out = []
    for r in rows:
        if r["event_ref"] or r["series_scope"]:
            ev = c.execute("SELECT 1 FROM event WHERE publish_state = 'published' AND starts_at - interval '7 days' <= %s "
                           "AND coalesce(ends_at, starts_at + interval '4 hours') > %s AND (id = %s OR series = %s)",
                           (now, now - timedelta(hours=12), r["event_ref"], r["series_scope"])).fetchone()
            if not ev:
                continue
        if surface == "website" and (not r["mark_approved_revision"] or (state and state not in r["states"])):
            continue
        if surface == "broadcast" and (not destination or not all(d in r["destinations"] for d in destination.split("+"))):
            continue
        out.append(r)
    # Exclusive category: two different sponsors of one exclusive category at once is a conflict: show neither.
    cats = {}
    for r in out:
        if r["exclusive_category"]:
            cats.setdefault(r["category"], set()).add(r["sponsor_id"])
    return [r for r in out if not (r["category"] in cats and len(cats[r["category"]]) > 1)]


def add_partner_routes(app, h) -> None:
    """h: db, render, csrf_ok, staff_viewer, directors, base_url, limiter, client_ip, station_state(), origins."""

    def back(msg=""):
        return RedirectResponse("/staff/partners" + (f"?msg={msg}" if msg else ""), status_code=303)

    def is_director(v) -> bool:
        return bool(v and v["email"].lower() in h.directors)

    def log(c, cid, who, what):
        c.execute("UPDATE campaign SET history = history || %s::jsonb WHERE id = %s",
                  (json.dumps([{"at": datetime.now(timezone.utc).isoformat(), "by": who, "what": what}]), cid))

    def count(c, pid, kind, test):
        c.execute("INSERT INTO placement_metric (placement_id, day, kind, test, n) VALUES (%s, %s, %s, %s, 1) "
                  "ON CONFLICT (placement_id, day, kind, test) DO UPDATE SET n = placement_metric.n + 1",
                  (pid, datetime.now(timezone.utc).date(), kind, test))

    # ---------------------------------------------------------------- public (website surface)
    @app.get("/public/v1/placements")
    def public_placements(request: Request):
        state = h.station_state()
        with h.db() as c:
            rows = eligible(c, "website", state=state)[:1]          # inventory: one supporting mark beside the player
        body = {"placements": [{"id": str(r["id"]), "alt": r["accessible_name"] or r["sponsor_alt"] or r["sponsor_name"],
                                "disclosure": r["disclosure_text"] or r["disclosure_copy"],
                                "mark": f"{h.base_url}/public/v1/marks/{r['sponsor_id']}/{r['mark_approved_revision']}.svg",
                                "href": f"{h.base_url}/go/{r['id']}"} for r in rows]}
        resp = JSONResponse(body, headers={"Cache-Control": "public, max-age=30"})
        if request.headers.get("origin") in h.origins:
            resp.headers["Access-Control-Allow-Origin"] = request.headers["origin"]
        return resp

    @app.get("/public/v1/marks/{sid}/{rev}.svg")
    def mark(sid: str, rev: int):
        with h.db() as c:
            r = c.execute("SELECT mark_svg FROM sponsor WHERE id = %s AND mark_approved_revision = %s AND mark_revision = %s",
                          (sid, rev, rev)).fetchone() if UUID.fullmatch(sid) else None
        if not r or not r["mark_svg"]:
            return Response(status_code=404)
        return Response(r["mark_svg"], media_type="image/svg+xml", headers={
            "Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})

    @app.post("/public/v1/placements/{pid}/rendered")
    def rendered(request: Request, pid: str, test: int = 0):
        if not UUID.fullmatch(pid) or not h.limiter.allow(f"pm:{h.client_ip(request)}:{pid}", 30, 3600):
            return Response(status_code=204)
        with h.db() as c:
            if any(str(r["id"]) == pid for r in eligible(c, "website")):
                count(c, pid, "rendered", bool(test) or bool(h.staff_viewer(request)))
        resp = Response(status_code=204)
        if request.headers.get("origin") in h.origins:
            resp.headers["Access-Control-Allow-Origin"] = request.headers["origin"]
        return resp

    @app.get("/go/{pid}")
    def go(request: Request, pid: str, test: int = 0):
        """Server-side allowlisted redirect: only this placement's approved address, only while it is eligible."""
        target = "https://club66.tv/"
        if UUID.fullmatch(pid):
            with h.db() as c:
                r = next((r for r in eligible(c, "website") if str(r["id"]) == pid), None)
                if r and r["url"]:
                    target = r["url"]
                    if h.limiter.allow(f"click:{h.client_ip(request)}:{pid}", 20, 3600):
                        count(c, pid, "click", bool(test) or bool(h.staff_viewer(request)))
        return RedirectResponse(target, status_code=302, headers={"Referrer-Policy": "strict-origin", "Cache-Control": "no-store"})

    # ---------------------------------------------------------------- engine (broadcast surface)
    def engine_sponsor(c, destination: str | None):
        rows = eligible(c, "broadcast", destination=destination)
        if not rows:
            return None
        r = rows[0]
        ends = [x for x in (r["ends_at"],) if x]
        # The landing page's short domain for the on-air credit ("surdam.us"); the link itself stays off screen.
        from urllib.parse import urlparse
        host = (urlparse(r.get("url") or "").hostname or "").removeprefix("www.")
        return {"id": str(r["id"]), "name": r["sponsor_name"], "disclosure": r["disclosure_text"] or r["disclosure_copy"],
                "destinations": r["destinations"], "until": min(ends).timestamp() if ends else 0, "display_url": host}

    def record_layer(c, t: dict):
        """Delivery log from the engine's own reports: the credit was on air from on_at to off_at."""
        layer = (t or {}).get("sponsor_layer") or {}
        pid = layer.get("id")
        open_row = c.execute("SELECT id, placement_id FROM delivery_log WHERE off_at IS NULL ORDER BY on_at DESC LIMIT 1").fetchone()
        if open_row and str(open_row["placement_id"]) != str(pid):
            c.execute("UPDATE delivery_log SET off_at = now(), ended_by = %s WHERE id = %s",
                      ("operator" if layer.get("suppressed") else "rules", open_row["id"]))
            open_row = None
        if pid and UUID.fullmatch(str(pid)) and not open_row and c.execute("SELECT 1 FROM placement WHERE id = %s", (pid,)).fetchone():
            c.execute("INSERT INTO delivery_log (placement_id, destination, on_at, disclosure_shown) VALUES (%s, %s, "
                      "to_timestamp(%s), true)", (pid, t.get("destination"), float(layer.get("since") or datetime.now().timestamp())))

    app.state.engine_sponsor = engine_sponsor
    app.state.record_sponsor_layer = record_layer

    # ---------------------------------------------------------------- staff
    @app.get("/staff/partners")
    def partners(request: Request, msg: str = ""):
        v = h.staff_viewer(request)
        if not v:
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            sponsors = c.execute("SELECT * FROM sponsor ORDER BY name").fetchall()
            camps = c.execute("SELECT c.*, s.name AS sponsor_name FROM campaign c JOIN sponsor s ON s.id = c.sponsor_id "
                              "ORDER BY c.created_at DESC").fetchall()
            places = c.execute("SELECT p.*, s.name AS sponsor_name, c.lifecycle FROM placement p JOIN campaign c ON c.id = p.campaign_id "
                               "JOIN sponsor s ON s.id = c.sponsor_id ORDER BY p.created_at DESC").fetchall()
            live = {str(r["id"]) for s_ in ("website", "broadcast") for r in eligible(c, s_, destination="twitch")}
            events = c.execute("SELECT id, slug, title FROM event ORDER BY starts_at DESC LIMIT 12").fetchall()
        return h.render(request, "partners.html", sponsors=sponsors, camps=camps, places=places, live=live, msg=msg,
                        director=is_director(v), events=events, directors_configured=bool(h.directors))

    @app.post("/staff/partners/sponsor")
    async def sponsor_save(request: Request, csrf: str = Form(""), sponsor_id: str = Form(""), name: str = Form(""),
                           category: str = Form(""), accessible_name: str = Form(""), relationship: str = Form(""),
                           mark: UploadFile = File(None), action: str = Form("save")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            if action == "approve_mark" and UUID.fullmatch(sponsor_id):
                if not is_director(v):
                    return back("Only a director can approve a mark.")
                c.execute("UPDATE sponsor SET mark_approved_revision = mark_revision, mark_approved_by = %s "
                          "WHERE id = %s AND mark_revision > 0", (v["email"], sponsor_id))
                return back("Mark approved.")
            if not UUID.fullmatch(sponsor_id or ""):
                if not (1 <= len(name.strip()) <= 80 and 1 <= len(category.strip()) <= 40):
                    return back("A partner needs a name and a category.")
                sponsor_id = str(c.execute("INSERT INTO sponsor (name, category, accessible_name, relationship) VALUES (%s,%s,%s,%s) "
                                           "RETURNING id", (name.strip(), category.strip().lower(), accessible_name.strip()[:120] or None,
                                                            relationship.strip()[:200] or None)).fetchone()["id"])
            data = await mark.read() if mark and mark.filename else b""
            if data:
                try:
                    svg = clean_svg(data)
                except (ValueError, ET.ParseError, UnicodeDecodeError) as e:
                    return back(f"Mark refused: {e}.")
                # A new revision is never approved automatically: the website stops showing it until approved.
                c.execute("UPDATE sponsor SET mark_svg = %s, mark_revision = mark_revision + 1 WHERE id = %s", (svg, sponsor_id))
        return back("Saved." + (" The new mark needs a director's approval." if data else ""))

    @app.post("/staff/partners/campaign")
    def campaign_save(request: Request, csrf: str = Form(""), campaign_id: str = Form(""), sponsor_id: str = Form(""),
                      tier: str = Form("cultural"), starts_on: str = Form(""), ends_on: str = Form(""),
                      contract_ref: str = Form(""), exclusive: str = Form(""), disclosure: str = Form(""),
                      event_ref: str = Form(""), series_scope: str = Form(""), editorial_ack: str = Form(""),
                      action: str = Form("save")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            if UUID.fullmatch(campaign_id or "") and action != "save":
                camp = c.execute("SELECT c.*, s.category FROM campaign c JOIN sponsor s ON s.id = c.sponsor_id WHERE c.id = %s",
                                 (campaign_id,)).fetchone()
                if not camp:
                    return back()
                if action == "submit" and camp["lifecycle"] == "draft":
                    c.execute("UPDATE campaign SET lifecycle = 'pending' WHERE id = %s", (campaign_id,))
                elif action in ("approve", "resume") and camp["lifecycle"] in ("pending", "paused"):
                    if not is_director(v):
                        return back("Only a director can approve or resume a campaign.")
                    # Category exclusivity: refuse if another partner in the same category overlaps and either is exclusive.
                    if c.execute("SELECT 1 FROM campaign c2 JOIN sponsor s2 ON s2.id = c2.sponsor_id WHERE c2.id <> %s "
                                 "AND c2.lifecycle = 'approved' AND s2.category = %s AND c2.sponsor_id <> %s "
                                 "AND (c2.exclusive_category OR %s) AND daterange(c2.starts_on, c2.ends_on, '[]') && daterange(%s, %s, '[]')",
                                 (campaign_id, camp["category"], camp["sponsor_id"], camp["exclusive_category"],
                                  camp["starts_on"], camp["ends_on"])).fetchone():
                        return back("Not approved: another partner in this category overlaps an exclusive campaign.")
                    c.execute("UPDATE campaign SET lifecycle = 'approved', status = 'approved', approved_by = %s, approved_at = now() "
                              "WHERE id = %s", (v["email"], campaign_id))
                elif action == "pause" and camp["lifecycle"] == "approved":
                    c.execute("UPDATE campaign SET lifecycle = 'paused' WHERE id = %s", (campaign_id,))
                elif action == "revoke" and camp["lifecycle"] in ("pending", "approved", "paused"):
                    c.execute("UPDATE campaign SET lifecycle = 'revoked', status = 'rejected' WHERE id = %s", (campaign_id,))
                elif action == "complete" and camp["lifecycle"] in ("approved", "paused"):
                    c.execute("UPDATE campaign SET lifecycle = 'completed' WHERE id = %s", (campaign_id,))
                else:
                    return back(f"Can't {action} a campaign that is {camp['lifecycle']}.")
                log(c, campaign_id, v["email"], action)
                return back(f"Campaign: {action} done.")
            try:
                s_, e_ = date.fromisoformat(starts_on), date.fromisoformat(ends_on)
                assert e_ >= s_ and UUID.fullmatch(sponsor_id)
            except (ValueError, AssertionError):
                return back("A campaign needs a partner and valid start and end dates.")
            if not 1 <= len(disclosure.strip()) <= 80:
                return back("A campaign needs its visible disclosure (up to 80 characters), e.g. “Visual programme supported by adsurdam”.")
            cid = c.execute("INSERT INTO campaign (sponsor_id, tier, owner_email, contract_ref, starts_on, ends_on, exclusive_category, "
                            "disclosure_copy, event_ref, series_scope, editorial_ack) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                            (sponsor_id, tier if tier in ("presenting", "programme", "equipment", "cultural", "founding") else "cultural",
                             v["email"], contract_ref.strip()[:80] or None, s_, e_, bool(exclusive), disclosure.strip(),
                             event_ref if UUID.fullmatch(event_ref or "") else None, series_scope.strip()[:80] or None,
                             bool(editorial_ack))).fetchone()["id"]
            log(c, cid, v["email"], "created")
        return back("Campaign created as a draft.")

    @app.post("/staff/partners/placement")
    def placement_save(request: Request, csrf: str = Form(""), placement_id: str = Form(""), campaign_id: str = Form(""),
                       surface: str = Form("website"), url: str = Form(""), accessible_name: str = Form(""),
                       disclosure_text: str = Form(""), starts: str = Form(""), ends: str = Form(""), priority: str = Form("0"),
                       destinations: str = Form(""), states: str = Form("upcoming,live"), action: str = Form("save")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            if UUID.fullmatch(placement_id or "") and action != "save":
                sets = {"verify": ("verified_by = %s, verified_at = now()", (v["email"],)),
                        "enable": ("enabled = true", ()), "disable": ("enabled = false", ()),
                        "suppress": ("suppressed_by = %s, suppressed_at = now()", (v["email"],)),
                        "resume": ("suppressed_by = NULL, suppressed_at = NULL", ())}
                if action not in sets:
                    return back()
                if action == "enable" and not c.execute("SELECT verified_at FROM placement WHERE id = %s", (placement_id,)).fetchone()["verified_at"]:
                    return back("Verify the placement (preview, disclosure, destination policy) before switching it on.")
                c.execute(f"UPDATE placement SET {sets[action][0]} WHERE id = %s", (*sets[action][1], placement_id))
                return back(f"Placement: {action}.")
            if surface not in ("website", "broadcast") or not UUID.fullmatch(campaign_id or ""):
                return back("Choose a campaign and a surface (website or broadcast).")
            if surface == "website" and not re.fullmatch(r"https://[^\s<>\"]{4,300}", url.strip()):
                return back("A website mark needs an approved https:// address.")
            dests = [d for d in re.split(r"[,\s]+", destinations.lower()) if d in ("twitch", "mixcloud", "recording")]
            if surface == "broadcast" and not dests:
                return back("A broadcast credit needs the destinations it is expressly permitted on.")
            sts = [x for x in re.split(r"[,\s]+", states) if x in ("upcoming", "starting", "live", "interrupted", "concluded")]
            try:
                s_ = datetime.fromisoformat(starts).replace(tzinfo=PT) if starts else None
                e_ = datetime.fromisoformat(ends).replace(tzinfo=PT) if ends else None
            except ValueError:
                return back("Check the window.")
            c.execute("INSERT INTO placement (campaign_id, type, surface, url, accessible_name, disclosure_text, starts_at, ends_at, "
                      "priority, destinations, states) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                      (campaign_id, "player_mark" if surface == "website" else "credit", surface,
                       url.strip() if surface == "website" else None, accessible_name.strip()[:120] or None,
                       disclosure_text.strip()[:80], s_, e_, int(priority) if priority.lstrip("-").isdigit() else 0,
                       dests if surface == "broadcast" else [], sts or ["upcoming", "live"]))
        return back("Placement created: off until production verifies and switches it on.")

    @app.get("/staff/partners/report.csv")
    def report(request: Request):
        if not h.staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            rows = c.execute(
                "SELECT p.id, s.name AS partner, p.surface, p.disclosure_text, c.disclosure_copy, "
                "(SELECT coalesce(sum(n), 0) FROM placement_metric m WHERE m.placement_id = p.id AND m.kind = 'rendered' AND NOT m.test) AS rendered, "
                "(SELECT coalesce(sum(n), 0) FROM placement_metric m WHERE m.placement_id = p.id AND m.kind = 'click' AND NOT m.test) AS clicks, "
                "(SELECT coalesce(sum(n), 0) FROM placement_metric m WHERE m.placement_id = p.id AND m.test) AS test_events, "
                "(SELECT coalesce(sum(extract(epoch FROM coalesce(off_at, now()) - on_at)), 0) FROM delivery_log d WHERE d.placement_id = p.id) AS seconds "
                "FROM placement p JOIN campaign c ON c.id = p.campaign_id JOIN sponsor s ON s.id = c.sponsor_id ORDER BY s.name").fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["partner", "surface", "disclosure", "website_marks_rendered (pages that drew the mark; not people, not attention)",
                    "website_clicks", "clicks_per_rendered_mark (only where rendered > 0)", "broadcast_seconds_on_air (engine-reported; not viewers)",
                    "test_events_excluded", "not_measured"])
        for r in rows:
            web = r["surface"] == "website"
            w.writerow([r["partner"], r["surface"], r["disclosure_text"] or r["disclosure_copy"],
                        r["rendered"] if web else "", r["clicks"] if web else "",
                        f"{r['clicks'] / r['rendered']:.4f}" if web and r["rendered"] else "",
                        round(float(r["seconds"])) if not web else "", r["test_events"],
                        "viewers, attention, sales" if web else "viewers of the credit; destination-reported audience not linked"])
        return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="club66-partner-delivery.csv"'})
