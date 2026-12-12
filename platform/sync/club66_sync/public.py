"""Read-only public API and share pages for club66.tv (Public Experience addendum 05, 06, 07).

Only published events and their public fields leave here: title, subtitle, series, edition, description,
times, public link and the programme's names and times. Never emails, ingest details, drafts, staff notes or
internal sources. Contributor links appear only with the contributor's consent.

Station state comes from the engine's own telemetry, never from the clock alone:
  live         the engine reports a connected public output (not a private test) within the last 10 s
  starting     an event is due within 15 minutes, or began less than 15 minutes ago, and is not live yet
  interrupted  an event is on, but the output is not confirmed (lost, stopped or stale reports)
  concluded    a published event ended within the last 12 hours
  upcoming     a published event is ahead
  offline      none of these
A stale report is never shown as live (EX-07). Responses are cached briefly and rate limited.
"""

from __future__ import annotations

import html
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

PT = ZoneInfo("America/Los_Angeles")
WINDOW = timedelta(hours=4)
PUBLIC_EVENT_COLS = ("id, slug, public_slug, title, subtitle, series, edition, description, starts_at, ends_at, display_tz, "
                     "published_at, flyer_version, flyer_w, flyer_h")
BASE = ["https://sync.club66.tv"]          # set from the portal's own address when the routes are added


def _iso(d):
    return d.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if d else None


def _end(ev):
    return ev["ends_at"] or ev["starts_at"] + WINDOW


def event_public(ev) -> dict:
    return {"slug": ev["public_slug"], "title": ev["title"], "subtitle": ev["subtitle"], "series": ev["series"],
            "edition": ev["edition"], "description": ev["description"], "starts_at": _iso(ev["starts_at"]),
            "ends_at": _iso(_end(ev)), "timezone": ev["display_tz"],
            "url": f"https://club66.tv/live/{ev['public_slug']}", "calendar": f"/public/v1/events/{ev['public_slug']}.ics",
            **flyer_urls(ev)}


def flyer_urls(ev) -> dict:
    """The flyer and its share image, versioned so a replaced flyer is never served stale."""
    v = ev.get("flyer_version") if hasattr(ev, "get") else None
    if not v:
        return {"image": None, "share_image": None}
    b = f"{BASE[0]}/public/v1/events/{ev['public_slug']}"
    return {"image": f"{b}/flyer.jpg?v={v}", "share_image": f"{b}/share.jpg?v={v}",
            "image_size": [ev.get("flyer_w"), ev.get("flyer_h")]}


def station_state(t: dict | None, t_age: float | None, now_ev, next_ev, last_ev, now: datetime) -> dict:
    out = t and t.get("output") or {}
    on_air = t or {}
    # An engine with several destinations reports public_output only while a public one is connected.
    sending = "outputs" in (t or {}) or out.get("state") == "connected"
    live = bool(t and sending and t.get("public_output") and not (on_air.get("on_air") or {}).get("stopped"))
    if live:
        state = "live"
    elif now_ev and (now < now_ev["starts_at"] + timedelta(minutes=15)):
        state = "starting"
    elif now_ev:
        state = "interrupted"
    elif next_ev and next_ev["starts_at"] - now < timedelta(minutes=15):
        state = "starting"
    elif last_ev and now - _end(last_ev) < timedelta(hours=12):
        state = "concluded"
    elif next_ev:
        state = "upcoming"
    else:
        state = "offline"
    return {"state": state, "live": state == "live",
            "verified_at": _iso(datetime.now(timezone.utc) - timedelta(seconds=t_age)) if t and t_age is not None else None}


from .programme import PUBLIC_LABEL, infer_contribution  # noqa: E402


def add_public_routes(app, h) -> None:
    BASE[0] = h.base_url or BASE[0]
    """h: db, limiter, client_ip, telemetry() -> (body or None, age_s or None), origins (CORS allowlist), base_url."""

    def headers(resp: Response, max_age: int, request: Request):
        resp.headers["Cache-Control"] = f"public, max-age={max_age}, stale-while-revalidate={max_age * 4}"
        origin = request.headers.get("origin")
        if origin and origin in h.origins:
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Vary"] = "Origin"
        return resp

    def limited(request: Request) -> bool:
        return not h.limiter.allow(f"public:{h.client_ip(request)}", 240, 60)

    def events(c):
        now = datetime.now(timezone.utc)
        rows = c.execute(f"SELECT {PUBLIC_EVENT_COLS} FROM event WHERE publish_state = 'published' "
                         "AND starts_at > now() - interval '30 days' ORDER BY starts_at").fetchall()
        now_ev = next((e for e in rows if e["starts_at"] <= now < _end(e)), None)
        next_ev = next((e for e in rows if e["starts_at"] > now), None)
        last_ev = next((e for e in reversed(rows) if _end(e) <= now), None)
        return rows, now_ev, next_ev, last_ev

    def credits(t, live: bool) -> dict:
        """Current music and visual credits, only from what the engine says it is carrying, and only when live."""
        out = {"music": None, "visual": None}
        if not (t and live):
            return out
        for lane in ("music", "visual"):
            cur = ((t.get("timeline") or {}).get(lane) or {}).get("current")
            if cur and cur.get("name"):
                out[lane] = cur.get("credit") or cur["name"] if lane == "visual" else cur["name"]
        if not out["visual"] and t.get("visual_credit"):
            out["visual"] = t["visual_credit"]
        return out

    def programme(c, ev) -> dict:
        rows = c.execute("SELECT s.lane, s.starts_at, s.ends_at, s.actual_start, s.source, s.contribution, coalesce(s.title, r.stage_name) AS name, "
                         "CASE WHEN r.public_profile_ok THEN r.public_link END AS link FROM programme_slot s "
                         "LEFT JOIN event_registration r ON r.id = s.registration_id "
                         "WHERE s.event_id = %s AND s.status = 'planned' ORDER BY s.starts_at", (ev["id"],)).fetchall()
        lanes = {"music": [], "visual": []}
        for r in rows:
            lanes[r["lane"]].append({"name": r["name"] or "CLUB66", "starts_at": _iso(r["starts_at"]), "ends_at": _iso(r["ends_at"]),
                                     "started_at": _iso(r["actual_start"]), "link": r["link"],
                                     # How it is delivered, never which input: Live / Recorded / Archive (Venue addendum 06).
                                     # A station screen (Starting soon, loops) is not a set: no delivery label.
                                     "format": PUBLIC_LABEL[r["contribution"] or infer_contribution(r["source"])]
                                               if r["lane"] == "music" and not r["source"].startswith("station:") else None})
        return lanes

    def current_state() -> str:
        t, age = h.telemetry()
        with h.db() as c:
            _, now_ev, next_ev, last_ev = events(c)
        return station_state(t, age, now_ev, next_ev, last_ev, datetime.now(timezone.utc))["state"]
    app.state.public_state = current_state

    @app.get("/public/v1/station")
    def station(request: Request):
        if limited(request):
            return JSONResponse({"error": "slow down"}, 429)
        t, age = h.telemetry()
        with h.db() as c:
            _, now_ev, next_ev, last_ev = events(c)
        st = station_state(t, age, now_ev, next_ev, last_ev, datetime.now(timezone.utc))
        body = {**st, "server_time": _iso(datetime.now(timezone.utc)), "event": event_public(now_ev) if now_ev else None, "next": event_public(next_ev) if next_ev else None,
                "previous": event_public(last_ev) if last_ev and st["state"] == "concluded" else None,
                "now": credits(t, st["live"]),
                "watch": {"twitch": "https://www.twitch.tv/club66tv", "mixcloud": "https://www.mixcloud.com/live/club66tv/"}}
        return headers(JSONResponse(body), 10, request)

    @app.get("/public/v1/events")
    def list_events(request: Request):
        if limited(request):
            return JSONResponse({"error": "slow down"}, 429)
        with h.db() as c:
            rows, *_ = events(c)
        return headers(JSONResponse({"events": [event_public(e) for e in rows], "server_time": _iso(datetime.now(timezone.utc))}), 60, request)

    @app.get("/public/v1/events/{slug}/{kind}.jpg")
    def flyer_image(request: Request, slug: str, kind: str):
        """The event's flyer (as uploaded, re-encoded) or its 1200x630 share image. Published events only."""
        if kind not in ("flyer", "share") or limited(request):
            return Response(status_code=404)
        col = "flyer" if kind == "flyer" else "flyer_share"
        with h.db() as c:
            r = c.execute(f"SELECT {col} AS img, flyer_version, title, starts_at FROM event WHERE public_slug = %s AND publish_state = 'published'",
                          (slug,)).fetchone()
        if r and not r["img"] and kind == "share":            # no flyer: the CLUB66 card for this transmission
            from .share_image import share_card
            when = r["starts_at"].astimezone(PT).strftime("%a %d.%m.%Y · %H:%M PT")
            return headers(Response(share_card(r["title"], "Live transmission", when), media_type="image/jpeg"), 600, request)
        if not r or not r["img"]:
            return Response(status_code=404)
        resp = Response(bytes(r["img"]), media_type="image/jpeg")
        # The version is in the URL: a new flyer gets a new URL, so this one can be cached for a long time.
        resp.headers["Cache-Control"] = "public, max-age=86400" if request.query_params.get("v") == str(r["flyer_version"]) else "public, max-age=60"
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp

    @app.get("/public/v1/events/{slug}.ics")
    def calendar(request: Request, slug: str):
        with h.db() as c:
            ev = c.execute(f"SELECT {PUBLIC_EVENT_COLS} FROM event WHERE public_slug = %s AND publish_state = 'published'", (slug,)).fetchone()
        if not ev:
            return Response(status_code=404)
        f = lambda d: d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        esc = lambda s: (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
        name = " · ".join(x for x in (ev["series"], ev["title"]) if x)
        body = "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CLUB66//Station//EN", "BEGIN:VEVENT",
                            f"UID:{ev['id']}@club66.tv", f"DTSTAMP:{f(datetime.now(timezone.utc))}",
                            f"DTSTART:{f(ev['starts_at'])}", f"DTEND:{f(_end(ev))}", f"SUMMARY:CLUB66 — {esc(name)}",
                            f"DESCRIPTION:{esc(ev['description'] or 'Live on club66.tv')}",
                            f"URL:https://club66.tv/live/{ev['public_slug']}", "END:VEVENT", "END:VCALENDAR", ""])
        return headers(Response(body, media_type="text/calendar",
                                headers={"Content-Disposition": f'attachment; filename="club66-{slug}.ics"'}), 300, request)

    @app.get("/public/v1/events/{slug}")
    def one_event(request: Request, slug: str):
        if limited(request):
            return JSONResponse({"error": "slow down"}, 429)
        t, age = h.telemetry()
        with h.db() as c:
            ev = c.execute(f"SELECT {PUBLIC_EVENT_COLS} FROM event WHERE public_slug = %s AND publish_state = 'published'", (slug,)).fetchone()
            if not ev:
                return headers(JSONResponse({"error": "not found"}, 404), 30, request)
            prog = programme(c, ev)
        now = datetime.now(timezone.utc)
        on = ev["starts_at"] <= now < _end(ev)
        st = station_state(t, age, ev if on else None, ev if ev["starts_at"] > now else None,
                           ev if _end(ev) <= now else None, now)
        return headers(JSONResponse({**event_public(ev), **st, "programme": prog, "server_time": _iso(now),
                                     "now": credits(t, st["live"]) if on else {"music": None, "visual": None}}), 15, request)

    @app.get("/live/{slug}", response_class=HTMLResponse)
    def share_page(request: Request, slug: str):
        """Stable first-party link for one transmission (club66.tv/live/<slug> proxies here). Server-rendered
        metadata so share previews work; the page itself follows the station state in the browser."""
        with h.db() as c:
            ev = c.execute(f"SELECT {PUBLIC_EVENT_COLS} FROM event WHERE public_slug = %s AND publish_state = 'published'", (slug,)).fetchone()
        if not ev:
            return HTMLResponse("<!DOCTYPE html><title>CLUB66</title><p>This transmission is not available. "
                                "<a href=\"https://club66.tv/\">club66.tv</a></p>", 404)
        e = lambda s: html.escape(s or "", quote=True)
        when = ev["starts_at"].astimezone(PT).strftime("%A %-d %B %Y, %-I:%M %p %Z")
        title = " · ".join(x for x in (ev["series"], ev["title"]) if x)
        desc = ev["description"] or f"{when}. Live on club66.tv."
        url = f"https://club66.tv/live/{ev['public_slug']}"
        fu = flyer_urls(ev)
        og = fu["share_image"] or f"{h.base_url}/public/v1/events/{ev['public_slug']}/share.jpg"
        flyer = (f'<img class="flyer" src="{e(fu["image"])}" alt="{e(ev["title"])}: flyer" width="{fu["image_size"][0]}" '
                 f'height="{fu["image_size"][1]}">') if fu["image"] else ""
        page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CLUB66 — {e(title)}</title><link rel="canonical" href="{e(url)}">
<meta name="description" content="{e(desc)}">
<meta property="og:type" content="website"><meta property="og:site_name" content="CLUB66">
<meta property="og:title" content="CLUB66 — {e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}"><meta property="og:image" content="{e(og)}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="CLUB66 — {e(title)}">
<meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{e(og)}">
<link rel="stylesheet" href="{e(h.base_url)}/public/live.css">
</head><body data-slug="{e(ev['public_slug'])}" data-api="{e(h.base_url)}">
<main class="lv"><a class="home" href="https://club66.tv/">CLUB66.TV</a>
<p class="state" id="state" role="status" aria-live="polite">{e(when)}</p>
<h1>{e(ev['title'])}</h1>{f'<p class="sub">{e(ev["subtitle"])}</p>' if ev['subtitle'] else ''}
<p class="when" data-utc="{e(_iso(ev['starts_at']))}">{e(when)}</p>
<p class="count" id="count" aria-live="off"></p>{flyer}
<div id="now" class="now" hidden></div>
<div class="acts"><a class="watch" id="watch" href="https://www.twitch.tv/club66tv" rel="noopener">Watch on Twitch</a>
<a href="https://www.mixcloud.com/live/club66tv/" rel="noopener">Listen on Mixcloud</a>
<a href="{e(h.base_url)}/public/v1/events/{e(ev['public_slug'])}.ics">Add to calendar</a>
<button type="button" id="share">Share</button></div>
<ol id="prog" class="prog"></ol></main>
<script src="{e(h.base_url)}/public/live.js" defer></script></body></html>"""
        resp = headers(HTMLResponse(page), 60, request)
        # Shown at club66.tv (proxied): only this portal's own script, style and API, nothing inline.
        resp.headers["Content-Security-Policy"] = (f"default-src 'none'; script-src {h.base_url}; style-src {h.base_url}; "
                                                   f"connect-src {h.base_url}; img-src https:; base-uri 'none'; form-action 'none'")
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return resp

    @app.get("/public/live.js")
    def live_js():
        return Response(LIVE_JS, media_type="application/javascript", headers={"Cache-Control": "public, max-age=300"})

    @app.get("/public/live.css")
    def live_css():
        return Response(LIVE_CSS, media_type="text/css", headers={"Cache-Control": "public, max-age=300"})


# The share page's behaviour: follows the station state; text only, never HTML from the API.
LIVE_JS = r"""(function () {
  var b = document.body, api = b.getAttribute('data-api'), slug = b.getAttribute('data-slug');
  var $ = function (id) { return document.getElementById(id); };
  var t = function (iso) { return new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); };
  var words = { live: 'Live now', starting: 'Starting soon', interrupted: 'Transmission interrupted. Stay with us.',
                concluded: 'This transmission has ended', upcoming: 'Upcoming', offline: 'Off air' };
  var w = document.querySelector('.when');
  if (w) w.textContent = new Date(w.getAttribute('data-utc')).toLocaleString([], { weekday: 'long', day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit', timeZoneName: 'short' });
  // Countdown on the station's clock, not the visitor's: the API sends its own time, so a wrong device clock
  // or time zone never shows a different countdown.
  var offset = 0, startsAt = w ? Date.parse(w.getAttribute('data-utc')) : NaN, state = '';
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function countdown() {
    var c = $('count'); if (!c) return;
    var left = Math.floor((startsAt - (Date.now() + offset)) / 1000);
    if (isNaN(left) || left <= 0 || state === 'live' || state === 'concluded') { c.textContent = ''; return; }
    var d = Math.floor(left / 86400), hh = Math.floor(left / 3600) % 24, m = Math.floor(left / 60) % 60, sec = left % 60;
    c.textContent = 'Starts in ' + (d ? d + (d === 1 ? ' day ' : ' days ') : '') + pad(hh) + ':' + pad(m) + ':' + pad(sec);
  }
  setInterval(countdown, 1000);
  function render(e) {
    if (e.server_time) offset = Date.parse(e.server_time) - Date.now();
    if (e.starts_at) startsAt = Date.parse(e.starts_at);
    state = e.state; countdown();
    var st = $('state'); st.textContent = words[e.state] || ''; st.className = 'state s-' + e.state;
    var now = $('now'); now.textContent = '';
    if (e.now && (e.now.music || e.now.visual)) {
      if (e.now.music) { var m = document.createElement('p'); m.textContent = e.now.music; now.appendChild(m); }
      if (e.now.visual) { var v = document.createElement('p'); v.textContent = 'Visuals · ' + e.now.visual; now.appendChild(v); }
      now.hidden = false;
    } else now.hidden = true;
    var ol = $('prog'); ol.textContent = '';
    ['music', 'visual'].forEach(function (lane) {
      (e.programme && e.programme[lane] || []).forEach(function (s) {
        var li = document.createElement('li'); li.className = lane;
        var k = document.createElement('span'); k.className = 'k'; k.textContent = (lane === 'visual' ? 'Visuals · ' : '') + t(s.starts_at) + '–' + t(s.ends_at);   // lineup: time and name only (Director, 12 Dec)
        var n = s.link ? document.createElement('a') : document.createElement('span');
        n.textContent = s.name; if (s.link) { n.href = s.link; n.rel = 'noopener'; }
        li.appendChild(k); li.appendChild(n); ol.appendChild(li);
      });
    });
    $('watch').hidden = e.state === 'concluded';
  }
  function poll() {
    fetch(api + '/public/v1/events/' + encodeURIComponent(slug), { cache: 'no-store' })
      .then(function (r) { return r.json(); }).then(render).catch(function () {});
  }
  $('share').addEventListener('click', function () {
    var url = location.href.split('#')[0];
    if (navigator.share) navigator.share({ title: document.title, url: url }).catch(function () {});
    else if (navigator.clipboard) navigator.clipboard.writeText(url).then(function () { $('share').textContent = 'Link copied'; });
  });
  poll(); setInterval(poll, 15000);
})();
"""

LIVE_CSS = """*{box-sizing:border-box;margin:0;padding:0}
body{background:#050505;color:#e9e4da;font:16px/1.5 'Helvetica Neue',Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}
.lv{max-width:720px;margin:0 auto;padding:32px 22px 64px}
.home{font:12px/1 monospace;letter-spacing:.2em;color:rgba(233,228,218,.72);text-decoration:none;display:inline-flex;align-items:center;min-height:44px}
.state{margin:40px 0 10px;font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:rgba(233,228,218,.72)}
.state.s-live{color:#fff}.state.s-live::before{content:'\\25CF  ';color:#e5484d}
.state.s-interrupted{color:#e6a23c}
h1{font-weight:300;font-size:clamp(30px,7vw,56px);letter-spacing:.1em;text-transform:uppercase;line-height:1.05}
.sub,.when{color:rgba(233,228,218,.72);margin-top:8px;font-variant-numeric:tabular-nums}
.count{margin-top:18px;font:15px/1.2 'JetBrains Mono',ui-monospace,Menlo,monospace;letter-spacing:.08em;text-transform:uppercase;font-variant-numeric:tabular-nums}
.flyer{display:block;width:100%;height:auto;max-width:540px;margin:28px 0 0;border:1px solid rgba(233,228,218,.15)}
.now{margin:22px 0;border-left:2px solid #e9e4da;padding-left:14px}
.acts{display:flex;flex-wrap:wrap;gap:10px;margin:26px 0}
.acts a,.acts button{min-height:44px;display:inline-flex;align-items:center;padding:0 16px;border:1px solid rgba(233,228,218,.3);color:#e9e4da;background:none;font:inherit;font-size:13px;letter-spacing:.12em;text-transform:uppercase;text-decoration:none;cursor:pointer}
.acts .watch{background:#e9e4da;color:#0a0a0a}
:focus-visible{outline:2px solid #e9e4da;outline-offset:2px}
.prog{list-style:none;border-top:1px solid rgba(233,228,218,.12)}
.prog li{display:flex;justify-content:space-between;gap:16px;padding:10px 0;border-bottom:1px solid rgba(233,228,218,.12)}
.prog .k{color:rgba(233,228,218,.72);font-size:13px;font-variant-numeric:tabular-nums}
.prog a{color:#e9e4da}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""
