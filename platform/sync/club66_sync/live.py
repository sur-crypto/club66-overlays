"""Live connections, connection tests, green room and producer cues (spec 04).

Each confirmed live artist gets their own stream code for the input staff assign them.
The code is derived (HMAC) from the engine-link secret, the registration and a generation
number, so nothing reusable is stored; a new generation withdraws the old code at once.
The engine receives only SHA-256 hashes with the windows in which each code works:
- a connection test window (2 hours) the artist opens from the green room, or staff do, and
- the show window: 2 hours before the artist's slot until 30 minutes after it ends. When staff have
  planned the contributor on the programme (music or visual lane), the window runs from 2 hours before
  their first planned slot to 30 minutes after their last; otherwise from the confirmed slot time.

Guest VJs (Visual Programming addendum 06) use their own inputs, VJ A and VJ B, which carry picture
only: the engine drops any sound at ingest. Musicians and VJs can never be given each other's inputs.

The engine reports what it actually receives every couple of seconds (POST /engine/telemetry,
authenticated with the same secret); the artist's green room shows that, plus on-air state
and the producer's cues. Critical cues ask the artist to acknowledge them.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi import Form, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

LIVE_FORMATS = {"live_av_set", "live_audio_set", "vj_live"}
PICTURE_FORMATS = {"live_av_set", "vj_live"}        # live sets that send a picture: the ones the booth could mix
INPUTS = {"live/artist-a": 9001, "live/artist-b": 9002, "live/vj-a": 9003, "live/vj-b": 9004}
INPUT_LABEL = {"live/artist-a": "Input A", "live/artist-b": "Input B", "live/vj-a": "VJ A", "live/vj-b": "VJ B"}
VJ_INPUTS = {"live/vj-a", "live/vj-b"}


def inputs_for(fmt: str) -> list[str]:
    """The inputs a contributor may be given: VJs only the picture-only VJ inputs, musicians only theirs."""
    return [i for i in INPUTS if (i in VJ_INPUTS) == (fmt == "vj_live")]
TEST_WINDOW = timedelta(hours=2)
# The system passes a soundcheck after this long of steady signal (Director, 20 Dec: "can't a lot of this be system
# automated rather than person"): picture where the format sends one, sound where it sends sound, peaks between
# SOUND_FLOOR_DB and SOUND_CEIL_DB. Staff can still set or undo it.
SOUNDCHECK_HOLD_S = 60
SOUND_FLOOR_DB, SOUND_CEIL_DB = -40.0, -1.0
SELF_TESTS_PER_DAY = 3
# Cues from the running order, in order; the system only ever moves an artist forward through them, and leaves a
# cue a person sent alone for MANUAL_HOLD (Director, 20 Dec).
CUE_ORDER = {"connect": 1, "soundcheck": 1, "standby": 2, "60s": 3, "on_air": 4, "extend": 4.5, "5min": 5, "wrap": 6, "complete": 7}
MANUAL_HOLD = timedelta(minutes=2)
FOLD_SETTLE = timedelta(minutes=2)     # a finished set stays in place this long before it folds
NEEDS_PICTURE = {"live_av_set", "vj_live"}
NEEDS_SOUND = {"live_av_set", "live_audio_set"}
BEFORE_SLOT, AFTER_SLOT = timedelta(hours=2), timedelta(minutes=30)
CUES = {  # name: (artist-facing text, needs acknowledgement)
    "connect": ("Please connect now.", False),
    "soundcheck": ("Soundcheck: play something at your normal level.", False),
    "standby": ("Standby: you're next.", True),
    "60s": ("60 seconds to air.", True),
    "on_air": ("You're on air.", False),
    "5min": ("Five minutes remaining.", True),
    "extend": ("Keep going: we're extending your set.", False),
    "wrap": ("Please wrap up now.", True),
    "complete": ("Thank you, that's the end of your set. You can stop streaming.", False),
}
TELEMETRY_FRESH_S = 10
PROG = ("(SELECT min(s.starts_at) FROM programme_slot s WHERE s.registration_id = r.id AND s.status = 'planned') AS prog_start, "
        "(SELECT max(s.ends_at) FROM programme_slot s WHERE s.registration_id = r.id AND s.status = 'planned') AS prog_end ")


def received(inp: dict) -> tuple[bool, bool]:
    """(picture, sound) received, as the engine judges them: its stale limits include each input's receive-latency
    allowance, and an SRT input's ages pass 2 s for a moment right after connecting although it is healthy. A bare
    age against a flat 2 s is only for an engine that does not send its verdict."""
    va, aa = inp.get("video_age_s"), inp.get("audio_age_s")
    video = inp["video_live"] if "video_live" in inp else va is not None and va < 2
    audio = inp["audio_live"] if "audio_live" in inp else aa is not None and aa < 2
    return bool(video), bool(audio)


def stream_code(secret: str, rid, generation: int) -> str:
    mac = hmac.new(secret.encode(), f"ingest:{rid}:{generation}".encode(), hashlib.sha256).hexdigest()
    return "c66-" + mac[:32]


def windows(reg, now: datetime) -> list[tuple[datetime, datetime, str]]:
    out = []
    if reg["test_until"] and reg["test_until"] > now:
        out.append((now - timedelta(minutes=1), reg["test_until"], "test"))
    if reg["status"] == "confirmed" and reg.get("prog_start"):
        if reg["prog_end"] + AFTER_SLOT > now:
            out.append((reg["prog_start"] - BEFORE_SLOT, reg["prog_end"] + AFTER_SLOT, "show"))
    elif reg["status"] == "confirmed" and reg["slot_starts_at"]:
        end = reg["slot_starts_at"] + timedelta(minutes=reg["requested_minutes"]) + AFTER_SLOT
        if end > now:
            out.append((reg["slot_starts_at"] - BEFORE_SLOT, end, "show"))
    return out


def add_live_routes(app, h: SimpleNamespace) -> None:
    """h: db, render, csrf_ok, viewer, staff_viewer, notify, base_url, staff, link_token, engine_host, passphrase."""
    state = {"telemetry": None, "at": 0.0, "good_since": {}}
    app.state.live = state

    def code_for(reg) -> str | None:
        return stream_code(h.link_token, reg["id"], reg["ingest_generation"]) if h.link_token else None

    def live_regs(c):
        return c.execute("SELECT r.*, e.title, e.starts_at, " + PROG + "FROM event_registration r JOIN event e ON e.id = r.event_id "
                         "WHERE r.format = ANY(%s) AND r.ingest_input IS NOT NULL AND r.status IN ('confirmed', 'registered')",
                         (list(LIVE_FORMATS),)).fetchall()

    def in_set(c, reg, now, timeline, on_air) -> bool:
        """During the guest's own set: inside one of their planned slots, or seen still on air past its end (running
        over). Not their soundcheck or connection test, the two hours before, or the gap between two slots (desktop
        review, 26 Dec: the permission says "during my set")."""
        from .programme import carrying
        slots = c.execute("SELECT id, lane, source, revision, starts_at, ends_at FROM programme_slot "
                          "WHERE registration_id = %s AND status = 'planned'", (reg["id"],)).fetchall()
        if not slots and reg["slot_starts_at"]:            # confirmed with a time but not in the running order yet
            return reg["slot_starts_at"] <= now < reg["slot_starts_at"] + timedelta(minutes=reg["requested_minutes"])
        return any(s["starts_at"] <= now < s["ends_at"] or carrying(s, timeline, on_air) for s in slots)

    def grants(c, timeline=None, on_air=None) -> dict:
        now = datetime.now(timezone.utc)
        out: dict[str, list] = {}
        for reg in live_regs(c):
            # The guest's own permission to mix their picture in the Visual Booth (db/031), only for a confirmed set
            # in a picture format and only while that set runs; absent: never. Sent afresh with every report (2 s).
            mix = (bool(reg.get("picture_mix_ok_at")) and reg["format"] in PICTURE_FORMATS
                   and reg["status"] == "confirmed" and in_set(c, reg, now, timeline, on_air))
            for start, end, kind in windows(reg, now):
                if start - now > timedelta(hours=24):
                    continue
                out.setdefault(reg["ingest_input"], []).append(
                    {"sha256": hashlib.sha256(code_for(reg).encode()).hexdigest(),
                     "from": start.timestamp(), "until": end.timestamp(), "name": reg["stage_name"],
                     "mix": mix and kind == "show"})
        return out

    def profiles(c) -> dict:
        """Confirmed artists' own genre tags, for the engine's automatic visuals (addendum 04, 05)."""
        rows = c.execute("SELECT r.stage_name, r.genres FROM event_registration r JOIN event e ON e.id = r.event_id "
                         "WHERE r.status = 'confirmed' AND e.starts_at > now() - interval '1 day' "
                         "AND cardinality(r.genres) > 0").fetchall()
        return {" ".join(r["stage_name"].lower().split()): {"genres": r["genres"]} for r in rows}

    def conflict(c, reg, sid: str, start: datetime, end: datetime):
        """When another artist's window on input `sid` overlaps [start, end), the end of that window; else None."""
        now = datetime.now(timezone.utc)
        ends = [w[1] for o in live_regs(c) if o["ingest_input"] == sid and o["id"] != reg["id"]
                for w in windows(o, now) if w[0] < end and start < w[1]]
        return max(ends) if ends else None

    def assign_input(c, reg, start: datetime | None = None, end: datetime | None = None) -> str | None:
        """Give a live artist the first input of their kind that no one else needs while theirs is in use (their show
        window, and [start, end) if given): back-to-back live sets end up on different inputs. None when all are taken."""
        now = datetime.now(timezone.utc)
        spans = [(w[0], w[1]) for w in windows({**reg, "ingest_input": "x", "test_until": None}, now)] + ([(start, end)] if start else [])
        for sid in inputs_for(reg["format"]):
            if all(conflict(c, reg, sid, a, b) is None for a, b in spans):
                c.execute("UPDATE event_registration SET ingest_input = %s WHERE id = %s", (sid, reg["id"]))
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES ('system', %s, %s)",
                          (f"registration:{reg['id']}", f"input {INPUT_LABEL.get(sid, sid)} given automatically"))
                return sid
        return None
    app.state.assign_input = assign_input

    def soundcheck_watch(c) -> None:
        """Pass a soundcheck by itself after SOUNDCHECK_HOLD_S of steady signal at a healthy level."""
        now = time.time()
        seen = set()
        for reg in live_regs(c):
            rid = str(reg["id"])
            if reg["soundcheck"] == "passed":
                continue
            ls = live_status(reg)
            lv = max(ls.get("level_db") or [-99.0]) if ls.get("level_db") else None
            ok = bool(ls.get("connected") and (reg["format"] not in NEEDS_PICTURE or ls.get("video"))
                      and (reg["format"] not in NEEDS_SOUND or (ls.get("audio_ok") and lv is not None and SOUND_FLOOR_DB <= lv <= SOUND_CEIL_DB)))
            if not ok:
                continue
            seen.add(rid)
            since = state["good_since"].setdefault(rid, now)
            if now - since >= SOUNDCHECK_HOLD_S:
                c.execute("UPDATE event_registration SET soundcheck = 'passed', soundcheck_by = NULL WHERE id = %s AND soundcheck <> 'passed'", (reg["id"],))
                what = "soundcheck passed by the system: " + ", ".join(
                    x for x in (("picture " + f"{ls['video']['width']}×{ls['video']['height']}") if ls.get("video") else "",
                                (f"sound peaking {lv:.0f} dB") if lv is not None and reg["format"] in NEEDS_SOUND else "") if x)
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES ('system', %s, %s)", (f"registration:{rid}", what))
                state["good_since"].pop(rid, None)
        for rid in list(state["good_since"]):
            if rid not in seen:
                state["good_since"].pop(rid, None)

    def desired_cue(reg, now: datetime, ls: dict) -> str | None:
        """The cue the running order calls for now: by the slot's times, and On air when the engine has them on air.
        Re-score after round 2: nothing past Connect goes to an artist we are not receiving (they were told "Standby"
        and "60 seconds to air" while not connected), and nobody on air is told their set is complete."""
        start, end = reg.get("prog_start"), reg.get("prog_end")
        if not start or not end:
            return None
        on_air, connected = bool(ls.get("on_air")), bool(ls.get("connected") or ls.get("on_air"))
        if now >= end:
            if on_air:
                return "wrap"
            return "complete" if CUE_ORDER.get(reg.get("cue") or "", 0) >= CUE_ORDER["standby"] else None
        if not connected:
            return "connect" if now >= start - BEFORE_SLOT else None
        if now >= end - timedelta(seconds=60):
            return "wrap"
        if now >= end - timedelta(minutes=5):
            return "5min"
        if on_air:
            return "on_air"
        if now >= start - timedelta(seconds=60):
            return "60s"
        if now >= start - timedelta(minutes=10):
            return "standby"
        return None

    def auto_cues(c) -> int:
        """Send each confirmed live artist the cue their slot calls for, on shows with automatic cues on."""
        now = datetime.now(timezone.utc)
        sent = 0
        for reg in c.execute("SELECT r.*, e.title, e.starts_at, " + PROG + "FROM event_registration r JOIN event e ON e.id = r.event_id "
                             "WHERE r.format = ANY(%s) AND r.status = 'confirmed' AND r.ingest_input IS NOT NULL AND e.auto_cues "
                             "AND e.starts_at BETWEEN now() - interval '1 day' AND now() + interval '1 day'",
                             (list(LIVE_FORMATS),)).fetchall():
            if reg["prog_end"] and now >= reg["prog_end"] + timedelta(minutes=30):
                continue                                   # long over: leave it be
            want = desired_cue(reg, now, live_status(reg))
            have = reg["cue"]
            if not want or want == have:
                continue
            if have == "extend" and reg["cue_by"] != "system":
                continue                                   # a person extended the set: the old end no longer holds, so
                                                           # automatic cues wait for the next cue a person sends
            if have and reg["cue_by"] != "system" and reg["cue_at"] and now - reg["cue_at"] < MANUAL_HOLD:
                continue                                   # a person just sent one
            if have and CUE_ORDER.get(want, 0) <= CUE_ORDER.get(have, 0):
                continue                                   # never backwards
            if want == "complete" and not have:
                continue                                   # nothing was ever cued: no "thank you" out of the blue
            c.execute("UPDATE event_registration SET cue = %s, cue_at = now(), cue_ack_at = NULL, cue_by = 'system' WHERE id = %s",
                      (want, reg["id"]))
            sent += 1
        return sent
    app.state.auto_cues = auto_cues

    def fresh_telemetry():
        t = state["telemetry"]
        return t if t and time.time() - state["at"] < TELEMETRY_FRESH_S else None

    def live_status(reg) -> dict:
        """What the engine says about this artist, plus windows and cue."""
        now = datetime.now(timezone.utc)
        wins = windows(reg, now)
        active = [w for w in wins if w[0] <= now < w[1]]
        t = fresh_telemetry()
        since = state["good_since"].get(str(reg["id"]))
        out = {"engine": bool(t), "window": active[0][2] if active else None, "soundcheck": reg.get("soundcheck"), "by_hand": bool(reg.get("soundcheck_by")),
               "checking_s": int(time.time() - since) if since else 0, "hold_s": SOUNDCHECK_HOLD_S,
               "opens_at": min((w[0] for w in wins if w[0] > now), default=None),
               "cue": None, "on_air": False, "receiving": False}
        if reg["format"] == "vj_live" and h.vjmon_secret:          # the music monitor, as the engine reports it (VJA-07)
            vm = (t or {}).get("vj_monitor") or {}
            out["monitor"] = {"right": reg.get("monitor_right"), "engine": bool(vm),
                              "listening": str(reg["id"]) in (vm.get("listening") or []),
                              "sending": bool(vm.get("running")) and not vm.get("muted")}
        if reg["cue"]:
            text, ack = CUES.get(reg["cue"], (reg["cue"], False))
            out["cue"] = {"name": reg["cue"], "text": text, "needs_ack": ack and not reg["cue_ack_at"],
                          "at": reg["cue_at"].isoformat() if reg["cue_at"] else None}
        if out["opens_at"]:
            out["opens_at"] = out["opens_at"].isoformat()
        if t and reg["ingest_input"] and h.link_token:
            sid = reg["ingest_input"]
            mine = t.get("connected", {}).get(sid) == hashlib.sha256(code_for(reg).encode()).hexdigest()
            inp = t.get("inputs", {}).get(sid, {}) if mine else {}
            video_ok, audio_ok = received(inp)
            out.update(connected=mine, receiving=bool(mine and (video_ok or audio_ok)),
                       video=inp.get("video") if video_ok else None,
                       audio_ok=audio_ok, level_db=inp.get("level_db"), srt=inp.get("srt"),
                       on_air=bool(mine and not t["on_air"].get("stopped") and sid in (t["on_air"]["audio"], t["on_air"]["video"])))
        return out

    # ---------------------------------------------------------------- engine
    @app.post("/engine/telemetry")
    async def engine_telemetry(request: Request):
        auth = request.headers.get("authorization", "")
        if not h.link_token or not secrets.compare_digest(auth, "Bearer " + h.link_token):
            return JSONResponse({"error": "unauthorized"}, 401)
        try:
            body = await request.json()
        except ValueError:
            return JSONResponse({"error": "bad request"}, 400)
        state["telemetry"], state["at"] = body, time.time()
        with h.db() as c:
            for job in (soundcheck_watch, auto_cues):
                try:
                    job(c)
                except Exception as e:                # never let it stop the engine's report
                    print(f"{job.__name__}: {e}", flush=True)
            for a in body.get("alerts") or []:          # engine alerts reach staff once each (spec 07)
                if a.get("level") == "critical" or time.time() - float(a.get("since", time.time())) > 60:
                    for s_ in sorted(h.staff):
                        h.notify(c, f"alert:{a.get('key')}:{int(float(a.get('since', 0)))}:{s_}", "engine_alert", s_,
                                 f"CLUB66 alert: {a.get('kind', '').replace('_', ' ')}", "Engine alert",
                                 [str(a.get("message", ""))[:500], "Master Control has the details."], None)
            # Emergency commands: the engine confirms what it did with each; unconfirmed ones older than a
            # minute are never sent (a late Stop could surprise an operator who has already recovered).
            for cid, ack in (body.get("acks") or {}).items():
                if re.fullmatch(r"[0-9a-f-]{36}", cid):
                    c.execute("UPDATE emergency_command SET acked_at = now(), accepted = %s, reason = %s "
                              "WHERE id = %s AND acked_at IS NULL", (bool(ack.get("accepted")), str(ack.get("reason", ""))[:200], cid))
            pending = c.execute("SELECT id, op, actor FROM emergency_command WHERE acked_at IS NULL "
                                "AND created_at > now() - interval '60 seconds' ORDER BY created_at").fetchall()
            if getattr(app.state, "programme_actuals", None):
                app.state.programme_actuals(c, body.get("timeline"), body.get("on_air"))
            sched = app.state.programme_schedule(c) if getattr(app.state, "programme_schedule", None) else []
            pkg = app.state.engine_package(c) if getattr(app.state, "engine_package", None) else None
            sponsor = None
            if getattr(app.state, "engine_sponsor", None):
                app.state.record_sponsor_layer(c, body)
                sponsor = app.state.engine_sponsor(c, body.get("destination"))
            review = app.state.visual_review_sync(c, body) if getattr(app.state, "visual_review_sync", None) else {}
            return JSONResponse({**review, "grants": grants(c, body.get("timeline"), body.get("on_air")), "vjmon": vjmon_allowed(c), "profiles": profiles(c), "at": time.time(), "schedule": sched, "package": pkg, "sponsor": sponsor,
                                 "commands": [{"id": str(p["id"]), "op": p["op"], "actor": p["actor"]} for p in pending]})

    @app.get("/engine/archive-permissions")
    def engine_archive_permissions(request: Request, event: str = ""):
        """Live artists' archive permission for an event, for the archive cutter on the engine server."""
        auth = request.headers.get("authorization", "")
        if not h.link_token or not secrets.compare_digest(auth, "Bearer " + h.link_token):
            return JSONResponse({"error": "unauthorized"}, 401)
        with h.db() as c:
            rows = c.execute("SELECT r.stage_name, r.live_archive_ok FROM event_registration r JOIN event e ON e.id = r.event_id "
                             "WHERE e.slug = %s AND r.status = 'confirmed'", (event,)).fetchall()
        return JSONResponse({r["stage_name"]: bool(r["live_archive_ok"]) for r in rows})

    # ---------------------------------------------------------------- artist
    def own_live(c, request, rid):
        v = h.viewer(request)
        if not v or v["kind"] != "artist" or not re.fullmatch(r"[0-9a-f-]{36}", rid or ""):
            return None
        return c.execute("SELECT r.*, e.title, e.starts_at, " + PROG + "FROM event_registration r JOIN event e ON e.id = r.event_id "
                         "WHERE r.id = %s AND lower(r.email) = lower(%s) AND r.format = ANY(%s) "
                         "AND (NOT r.staff_coordinated OR r.verified_at IS NOT NULL)",
                         (rid, v["email"], list(LIVE_FORMATS))).fetchone()

    # ---------------------------------------------------------------- VJ music monitor (CLUB66-ADD-VJ-AUDIO-2026-V1)
    # The engine publishes the programme music (before the safety delay) to MediaMTX; MediaMTX asks here before anyone
    # publishes or listens. A listener holds a grant: short-lived, signed, bound to one confirmed live VJ and their
    # open window, checked again against the record every time a listening session starts.
    def _grant_key() -> bytes:
        return hashlib.sha256(b"vjmon-grant:" + (h.vjmon_secret or "").encode()).digest()

    def _grant(rid: str, exp: int) -> str:
        sig = hmac.new(_grant_key(), f"{rid}.{exp}".encode(), hashlib.sha256).hexdigest()[:40]
        return f"{rid}.{exp}.{sig}"

    def _grant_ok(token: str):
        try:
            rid, exp, sig = (token or "").split(".")
            if not re.fullmatch(r"[0-9a-f-]{36}", rid) or not exp.isdigit():
                return None
            good = hmac.new(_grant_key(), f"{rid}.{exp}".encode(), hashlib.sha256).hexdigest()[:40]
            return rid if hmac.compare_digest(good, sig) and int(exp) > time.time() else None
        except ValueError:
            return None

    def _monitor_window(reg, now):
        """The open window this VJ may listen in now, if any: their connection test, or their slot and its margins.
        Only with the music monitor right allowed by staff (§06: absent or unknown blocks)."""
        if not (reg and reg["format"] == "vj_live" and reg["status"] == "confirmed" and reg.get("monitor_right") == "allowed"):
            return None
        return next((w for w in windows(reg, now) if w[0] <= now < w[1]), None)

    def vjmon_allowed(c) -> list[dict]:
        """Who may be listening to the music monitor right now, and until when, for the engine to close anyone else's
        open session (§03: revoke on cancellation or expiry, not only at the next start). The engine also closes a
        session at its "until" by its own clock, so a window still ends while the portal is unreachable."""
        if not h.vjmon_secret:
            return []
        now = datetime.now(timezone.utc)
        regs = c.execute("SELECT r.*, e.title, e.starts_at, " + PROG + "FROM event_registration r JOIN event e ON e.id = r.event_id "
                         "WHERE r.format = 'vj_live' AND r.status = 'confirmed' AND e.starts_at > now() - interval '2 days'").fetchall()
        out = []
        for r in regs:
            w = _monitor_window(r, now)
            if w:
                out.append({"id": str(r["id"]), "until": int(w[1].timestamp())})
        return out

    @app.post("/me/registrations/{rid}/live/monitor")
    def monitor_grant(request: Request, rid: str, csrf: str = Form("")):
        if not h.vjmon_url or not h.vjmon_secret:
            return JSONResponse({"error": "The music monitor is not switched on for this show."}, 404)
        if not h.csrf_ok(request, csrf):
            return JSONResponse({"error": "Reload the page and try again."}, 400)
        now = datetime.now(timezone.utc)
        with h.db() as c:
            reg = own_live(c, request, rid)
            w = _monitor_window(reg, now)
            if reg and reg.get("monitor_right") != "allowed":
                return JSONResponse({"error": "Not switched on for you yet: the producer allows it before your test or slot."
                                     if reg.get("monitor_right") is None else "Stopped by the producer.", "opens_at": None}, 403)
            if not w:
                opens = min((x[0] for x in windows(reg, now) if x[0] > now), default=None) if reg else None
                return JSONResponse({"error": "Not open now: it opens with your connection test or your slot.",
                                     "opens_at": opens.isoformat() if opens else None}, 403)
            exp = int(min(w[1], now + timedelta(hours=3)).timestamp())
            c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)",
                      (reg["email"], f"registration:{rid}", "music monitor joined"))
        # ?vj= names the session (not a secret), so the engine can close it if this VJ is no longer allowed.
        return JSONResponse({"url": f"{h.vjmon_url.rstrip('/')}/vjmon/live/whep?vj={rid}", "token": _grant(rid, exp),
                             "until": datetime.fromtimestamp(exp, timezone.utc).isoformat()})

    @app.get("/me/registrations/{rid}/live/monitor")
    def monitor_state(request: Request, rid: str):
        """Whether this VJ may listen now, and why not: the green room asks when its sound stops arriving, to say
        "stopped by the producer" or "your window has closed" rather than a bare "connection lost". Grants nothing."""
        with h.db() as c:
            reg = own_live(c, request, rid)
        if not reg or not h.vjmon_secret:
            return JSONResponse({"open": False, "reason": "The music monitor is not switched on for this show."}, 404 if not reg else 200)
        if reg.get("monitor_right") != "allowed":
            return JSONResponse({"open": False, "reason": "Stopped by the producer." if reg.get("monitor_right") == "stopped"
                                 else "Not switched on for you yet: the producer allows it before your test or slot."})
        if not _monitor_window(reg, datetime.now(timezone.utc)):
            return JSONResponse({"open": False, "reason": "Your window has closed." if reg["status"] == "confirmed" else "Not admitted."})
        return JSONResponse({"open": True, "reason": ""})

    @app.post("/internal/vjmon/auth")
    async def vjmon_auth(request: Request):
        """MediaMTX's question for every publish and read on the monitor path: 200 yes, 401 no."""
        try:
            b = await request.json()
        except Exception:
            return Response(status_code=400)
        if h.vjmon_secret and b.get("action") == "api":            # the engine closing sessions; nobody else
            yes = b.get("user") == "engine" and hmac.compare_digest(str(b.get("password") or ""), h.vjmon_secret)
            return Response(status_code=200 if yes else 401)
        if not h.vjmon_secret or b.get("path") != "vjmon/live":
            return Response(status_code=401)
        if b.get("action") == "publish":
            yes = b.get("user") == "engine" and hmac.compare_digest(str(b.get("password") or ""), h.vjmon_secret)
            return Response(status_code=200 if yes else 401)
        if b.get("action") != "read" or b.get("protocol") != "webrtc":
            return Response(status_code=401)                       # listening is WebRTC only; nothing else
        rid = _grant_ok(b.get("token") or "")
        # The session's ?vj= label must be the grant's own signup: the engine closes sessions by that label, so a
        # session labelled as another VJ would escape Stop (independent review, 24 Dec).
        label = urllib.parse.parse_qs(str(b.get("query") or "")).get("vj")
        if not rid or label != [rid]:
            return Response(status_code=401)
        with h.db() as c:
            reg = c.execute("SELECT r.*, e.title, e.starts_at, " + PROG + "FROM event_registration r JOIN event e ON "
                            "e.id = r.event_id WHERE r.id = %s", (rid,)).fetchone()
            ok = _monitor_window(reg, datetime.now(timezone.utc)) is not None   # still confirmed, still in the window
        return Response(status_code=200 if ok else 401)

    @app.get("/me/registrations/{rid}/live")
    def green_room(request: Request, rid: str, saved: str = "", test: str = "", until: str = "", mix_saved: str = ""):
        with h.db() as c:
            reg = own_live(c, request, rid)
            slots = c.execute("SELECT lane, starts_at, ends_at FROM programme_slot WHERE registration_id = %s "
                              "AND status = 'planned' ORDER BY starts_at", (rid,)).fetchall() if reg else []
            from .reference import clock, reference_view
            ref = reference_view(c, reg) if reg and reg["format"] == "vj_live" else []   # Mode C, to prepare
        if not reg:
            return RedirectResponse("/me", status_code=303)
        code = code_for(reg) if reg["ingest_input"] else None
        server = (f"srt://{h.engine_host}:{INPUTS[reg['ingest_input']]}?streamid={code}&passphrase={h.passphrase}"
                  f"&pbkeylen=16&latency=200000") if code and h.engine_host and h.passphrase else None
        now_ = datetime.now(timezone.utc)
        opens = min((w[0] for w in windows(reg, now_) if w[0] > now_), default=None)
        busy_until = datetime.fromtimestamp(int(until), timezone.utc) if until.isdigit() else None
        return h.render(request, "live.html", reg=reg, server=server, live=live_status(reg), slots=slots, opens=opens,
                        test_flag=test, busy_until=busy_until, can_self_test=reg["status"] == "confirmed" or bool(reg["ingest_input"]),
                        vj=reg["format"] == "vj_live", sound_floor=SOUND_FLOOR_DB, sound_ceil=SOUND_CEIL_DB,
                        input_label=INPUT_LABEL.get(reg["ingest_input"]), request_saved=saved == "permissions",
                        now=datetime.now(timezone.utc), monitor=bool(h.vjmon_url and h.vjmon_secret),
                        monitor_open=_monitor_window(reg, now_) is not None, monitor_right=reg.get("monitor_right"),
                        ref=ref, clock=clock, picture=reg["format"] in PICTURE_FORMATS, mix_saved=mix_saved)

    @app.get("/me/registrations/{rid}/live/status")
    def green_room_status(request: Request, rid: str):
        with h.db() as c:
            reg = own_live(c, request, rid)
        if not reg:
            return JSONResponse({"error": "sign in again"}, 403)
        return JSONResponse(live_status(reg))

    @app.post("/me/registrations/{rid}/live/mix")
    def picture_mix(request: Request, rid: str, csrf: str = Form(""), mix: str = Form("")):
        """The artist's or VJ's own permission to mix their live picture in the Visual Booth: given, or withdrawn.
        Only for live sets that send a picture. Logged, like every permission the guest gives."""
        with h.db() as c:
            reg = own_live(c, request, rid)
            if not reg or not h.csrf_ok(request, csrf):
                return RedirectResponse("/login", status_code=303)
            if reg["format"] not in PICTURE_FORMATS:
                return RedirectResponse(f"/me/registrations/{rid}/live", status_code=303)
            on = mix == "on"
            c.execute("UPDATE event_registration SET picture_mix_ok_at = CASE WHEN %s THEN COALESCE(picture_mix_ok_at, now()) END "
                      "WHERE id = %s", (on, rid))
            c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)", (reg["email"], f"registration:{rid}",
                      "let CLUB66 mix their live picture in the Visual Booth" if on else "stopped CLUB66 mixing their live picture"))
        return RedirectResponse(f"/me/registrations/{rid}/live?mix_saved={'on' if on else 'off'}#mix", status_code=303)

    @app.post("/me/registrations/{rid}/live/ack")
    def ack_cue(request: Request, rid: str, csrf: str = Form("")):
        if not h.csrf_ok(request, csrf):
            return JSONResponse({"error": "reload the page"}, 403)
        with h.db() as c:
            reg = own_live(c, request, rid)
            if reg:
                c.execute("UPDATE event_registration SET cue_ack_at = now() WHERE id = %s AND cue IS NOT NULL", (rid,))
        return JSONResponse({"ok": bool(reg)})

    @app.post("/me/registrations/{rid}/live/test-start")
    def self_test(request: Request, rid: str, csrf: str = Form("")):
        """The artist opens their own two-hour connection test, when their input is free (no staff needed)."""
        if not h.csrf_ok(request, csrf):
            return RedirectResponse(f"/me/registrations/{rid}/live", status_code=303)
        now = datetime.now(timezone.utc)
        end = now + TEST_WINDOW
        with h.db() as c:
            reg = own_live(c, request, rid)
            if not reg or reg["status"] not in ("registered", "confirmed"):
                return RedirectResponse("/me", status_code=303)
            started = c.execute("SELECT count(*) AS n FROM staff_activity WHERE subject = %s AND what = 'artist started a connection test' "
                                "AND at > now() - interval '1 day'", (f"registration:{rid}",)).fetchone()["n"]
            if started >= SELF_TESTS_PER_DAY:
                return RedirectResponse(f"/me/registrations/{rid}/live?test=limit", status_code=303)
            sid = reg["ingest_input"]
            if sid:
                busy = conflict(c, reg, sid, now, end)
                if busy:
                    free = assign_input(c, reg, now, end) if reg["status"] == "confirmed" and not reg["staff_coordinated"] else None
                    if not free:
                        return RedirectResponse(f"/me/registrations/{rid}/live?test=busy&until={int(busy.timestamp())}", status_code=303)
            elif reg["status"] != "confirmed" or not assign_input(c, reg, now, end):
                return RedirectResponse(f"/me/registrations/{rid}/live?test=busy", status_code=303)
            c.execute("UPDATE event_registration SET test_until = %s WHERE id = %s", (end, rid))
            c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,'artist started a connection test')",
                      (reg["email"], f"registration:{rid}"))
        return RedirectResponse(f"/me/registrations/{rid}/live?test=started", status_code=303)

    @app.post("/me/registrations/{rid}/live/test-request")
    def request_test(request: Request, rid: str, csrf: str = Form("")):
        if not h.csrf_ok(request, csrf):
            return RedirectResponse(f"/me/registrations/{rid}/live", status_code=303)
        with h.db() as c:
            reg = own_live(c, request, rid)
            if reg:
                c.execute("UPDATE event_registration SET test_requested_at = now() WHERE id = %s", (rid,))
                for s_ in sorted(h.staff):
                    h.notify(c, f"test-request:{rid}:{s_}:{int(time.time() // 3600)}", "test_request", s_,
                             f"Connection test requested: {reg['stage_name']}", "Connection test requested",
                             [f"{reg['stage_name']} would like a connection test for {reg['title']}.",
                              "Open a test window from the staff page; they'll be emailed."],
                             ("Open staff view", f"{h.base_url}/staff"), rid)
        return RedirectResponse(f"/me/registrations/{rid}/live?requested=1", status_code=303)

    # ---------------------------------------------------------------- staff
    @app.get("/staff/registrations/{rid}/connection-settings")
    def staff_connection_settings(request: Request, rid: str):
        v = h.staff_viewer(request)
        if not v or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", rid) or not (
                set(app.state.staff_nav(v["email"])["roles"]) & {"director","programming","broadcast"}):
            return RedirectResponse("/staff", status_code=303)
        with h.db() as c:
            reg = c.execute("SELECT r.*, e.title, e.slug FROM event_registration r JOIN event e ON e.id=r.event_id "
                            "WHERE r.id=%s AND r.staff_coordinated AND r.status IN ('registered','confirmed') "
                            "AND r.format=ANY(%s)", (rid,list(LIVE_FORMATS))).fetchone()
        if not reg:
            return RedirectResponse("/staff", status_code=303)
        code = code_for(reg) if reg["ingest_input"] in INPUTS else None
        server = (f"srt://{h.engine_host}:{INPUTS[reg['ingest_input']]}?streamid={code}&passphrase={h.passphrase}"
                  f"&pbkeylen=16&latency=200000") if code and h.engine_host and h.passphrase else None
        resp = h.render(request,"staff_connection_settings.html",reg=reg,server=server)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.post("/staff/registrations/{rid}/live")
    def staff_live(request: Request, rid: str, csrf: str = Form(""), action: str = Form(""), back: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf) or not re.fullmatch(r"[0-9a-f-]{36}", rid):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            reg = c.execute("SELECT r.*, e.title, e.slug FROM event_registration r JOIN event e ON e.id = r.event_id "
                            "WHERE r.id = %s AND r.format = ANY(%s)", (rid, list(LIVE_FORMATS))).fetchone()
            if not reg:
                return RedirectResponse("/staff", status_code=303)
            kind, _, arg = action.partition(":")
            done = "Saved"
            if kind == "cue" and not any(w[0] <= datetime.now(timezone.utc) < w[1] for w in windows(reg, datetime.now(timezone.utc))):
                kind, done = "", "Not sent: cues open with their test or two hours before their set"
            if kind == "input" and arg in inputs_for(reg["format"]):
                c.execute("UPDATE event_registration SET ingest_input = %s WHERE id = %s", (arg, rid))
            elif kind == "test" and reg["ingest_input"]:
                c.execute("UPDATE event_registration SET test_until = now() + %s WHERE id = %s", (TEST_WINDOW, rid))
                h.notify(c, f"test-open:{rid}:{int(time.time() // 600)}", "test_open", reg["email"],
                         f"Your CLUB66 connection test is open", "Connection test open",
                         [f"{reg['stage_name']}, your connection test for {reg['title']} is open for the next 2 hours.",
                          "Open your green room for the OBS settings, then start streaming: you'll see what we receive."],
                         ("Open your green room", f"{h.base_url}/me"), rid)
            elif kind == "remind" and reg["email"]:
                key = f"test-remind:{rid}:{int(time.time() // 86400)}"
                if c.execute("SELECT 1 FROM notification WHERE dedupe_key = %s AND status = 'sent'", (key,)).fetchone():
                    kind, done = "", "Already reminded today: one reminder a day"
            if kind == "remind" and reg["email"]:
                sent = h.notify(c, key, "test_remind", reg["email"],
                         "Run your CLUB66 connection test", "Your connection test",
                         [f"{reg['stage_name']}, your connection test for {reg['title']} takes a few minutes.",
                          "Open your green room, set up OBS with the steps there and start your test: your "
                          + ("picture check" if reg["format"] == "vj_live" else "soundcheck") + " passes by itself."],
                         ("Open your green room", f"{h.base_url}/me"), rid)
                if sent:
                    c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,'reminded them to run their connection test')",
                              (v["email"], f"registration:{rid}"))
                failed = not sent and c.execute("SELECT 1 FROM notification WHERE dedupe_key = %s AND status = 'failed'", (key,)).fetchone()
                done = ("Reminder sent" if sent else "Reminder not sent: the email failed (see Email under Overview)" if failed
                        else "Reminder not sent: they haven't confirmed their email address yet")
            elif kind == "test_end":
                c.execute("UPDATE event_registration SET test_until = NULL WHERE id = %s", (rid,))
            elif kind == "soundcheck":
                # By hand it says so, and who (round-16 review: it read exactly as a pass the engine measured, and
                # recorded no one). The engine's own pass clears the name.
                c.execute("UPDATE event_registration SET soundcheck = %s, soundcheck_by = %s WHERE id = %s",
                          ("passed" if arg == "passed" else "not_started", v["email"] if arg == "passed" else None, rid))
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)", (v["email"], f"registration:{rid}",
                          "passed their soundcheck by hand, without a signal measured" if arg == "passed" else "reset their soundcheck"))
            elif kind == "newcode":
                c.execute("UPDATE event_registration SET ingest_generation = ingest_generation + 1 WHERE id = %s", (rid,))
            elif kind == "cue" and arg in CUES:
                c.execute("UPDATE event_registration SET cue = %s, cue_at = now(), cue_ack_at = NULL, cue_by = %s WHERE id = %s",
                          (arg, v["email"], rid))
            elif kind == "monitor" and reg["format"] == "vj_live" and arg in ("allow", "stop"):
                # The music monitor right (§06), and the operator's stop (§03): the engine closes an open session
                # within seconds of the next telemetry reply.
                c.execute("UPDATE event_registration SET monitor_right = %s, monitor_right_by = %s, monitor_right_at = now() WHERE id = %s",
                          ("allowed" if arg == "allow" else "stopped", v["email"], rid))
                c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)", (v["email"], f"registration:{rid}",
                          "allowed them the music monitor" if arg == "allow" else "stopped their music monitor"))
                done = "Music monitor allowed" if arg == "allow" else "Music monitor stopped: their listening ends within seconds"
            elif kind == "cue_clear":
                c.execute("UPDATE event_registration SET cue = NULL, cue_at = NULL, cue_ack_at = NULL WHERE id = %s", (rid,))
        if back == "show":
            return RedirectResponse(f"/staff/show?event={reg['slug']}&done={urllib.parse.quote(done)}#r-{rid}", status_code=303)
        return RedirectResponse(f"/staff?event={reg['slug']}&sel={rid}&done={urllib.parse.quote(done)}#live", status_code=303)

    # ---------------------------------------------------------------- emergency (independent of Master Control)
    @app.get("/staff/emergency")
    def emergency_page(request: Request):
        if not h.staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            recent = c.execute("SELECT * FROM emergency_command ORDER BY created_at DESC LIMIT 8").fetchall()
        t = fresh_telemetry()
        return h.render(request, "emergency.html", t=t, request_sent=request.query_params.get("sent") == "1", age=round(time.time() - state["at"], 1) if state["at"] else None,
                        recent=recent)

    @app.post("/staff/emergency")
    def emergency_command(request: Request, csrf: str = Form(""), op: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        if op in ("stop_all_output", "safe", "dump"):
            with h.db() as c:
                c.execute("INSERT INTO emergency_command (op, actor) VALUES (%s, %s)", (op, v["email"]))
        return RedirectResponse("/staff/emergency?sent=1", status_code=303)

    @app.get("/staff/emergency/state")
    def emergency_state(request: Request):
        if not h.staff_viewer(request):
            return JSONResponse({"error": "sign in"}, 403)
        with h.db() as c:
            last = c.execute("SELECT op, created_at, acked_at, accepted, reason, "
                             "extract(epoch FROM now() - created_at)::float AS age_s FROM emergency_command "
                             "ORDER BY created_at DESC LIMIT 1").fetchone()
        t = fresh_telemetry()
        oan = on_air_now()                          # the same words as every staff page, names included
        return JSONResponse({"engine": bool(t), "age_s": round(time.time() - state["at"], 1) if state["at"] else None,
                             "on_air": t and t.get("on_air"), "alerts": t and t.get("alerts"),
                             "words": {"picture": oan["picture"], "sound": oan["sound"],
                                       "off": [w["stage_name"] for w in oan["who"] if not w["in_slot"]]},
                             "last": last and {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in last.items()}})

    def on_air_now() -> dict:
        """What is going out, in words, for every staff page (round-7 review: Today, Show night, Programme, Emergency and
        the signup detail each said something different). state: unknown | stopped | safe | air; who: the live artists
        on air, each with their input and whether the running order has them now; picture and sound in words."""
        from .app import source_label
        t = fresh_telemetry()
        if not t:
            return {"state": "unknown", "who": [], "picture": "", "sound": ""}
        oa = t.get("on_air") or {}
        video, audio = str(oa.get("video") or ""), str(oa.get("audio") or "")
        if oa.get("stopped"):
            return {"state": "stopped", "who": [], "picture": "", "sound": ""}
        safe = video.startswith("safe") and (audio or "safe").startswith("safe")
        who = []
        ins = sorted({x for x in (video, audio) if x.startswith("live/")})
        if ins:
            # Who is on an input is who the engine says is connected to it: the stream code it reports, as the green
            # room checks (round-8 review: by input alone, a later show's input named last month's artist too).
            # Without a reported code, the signup whose connection window is open now; otherwise nobody by name.
            now = datetime.now(timezone.utc)
            with h.db() as c:
                cands = c.execute("SELECT r.*, (SELECT e.slug FROM event e WHERE e.id = r.event_id) AS slug, " + PROG +
                                  "FROM event_registration r WHERE r.ingest_input = ANY(%s) AND r.status IN ('confirmed', 'registered')",
                                  (ins,)).fetchall()
            for sid in ins:
                mine = [r for r in cands if r["ingest_input"] == sid]
                code = (t.get("connected") or {}).get(sid)
                pick = next((r for r in mine if code and h.link_token and
                             hashlib.sha256(code_for(r).encode()).hexdigest() == code), None)
                guessed = not pick
                if not pick:
                    open_now = [r for r in mine if any(w[0] <= now < w[1] for w in windows(r, now))]
                    pick = open_now[0] if len(open_now) == 1 else None
                if pick:
                    who.append({"id": pick["id"], "stage_name": pick["stage_name"], "ingest_input": sid, "slug": pick["slug"],
                                "label": source_label(sid),
                                "in_slot": bool(pick["prog_start"] and pick["prog_start"] <= now < pick["prog_end"]),
                                # round-11 re-score: a dead input on air read "On air"; a name from the open window
                                # alone was shown as if the engine had confirmed it
                                "quiet": not any(received((t.get("inputs") or {}).get(sid, {}))), "guessed": guessed})
        name = {w["ingest_input"]: f"{w['stage_name']} ({w['label']})" for w in who}
        return {"state": "safe" if safe else "air", "who": who,
                "picture": name.get(video) or source_label(video), "sound": name.get(audio) or source_label(audio)}
    app.state.on_air_now = on_air_now

    @app.get("/staff/on-air")
    def on_air_part(request: Request, here: str = ""):
        """The header's on-air light and the On air element, server-rendered, for every staff page to refresh (round-11
        re-score: outside Show night both were drawn once and went stale)."""
        if not h.staff_viewer(request):
            return JSONResponse({"error": "sign in"}, 403)
        return h.render(request, "_on_air_part.html", here=here[:20])

    # ---------------------------------------------------------------- show night (re-score 4, 20 Dec)
    # One screen for the evening: both lanes in order, what is on now and next, each live artist's connection, test,
    # soundcheck and cue, with the cue buttons only while that artist's window is open. Text only; no engine names.
    def show_event(c, slug: str):
        if slug:
            return c.execute("SELECT * FROM event WHERE slug = %s", (slug,)).fetchone()
        return (c.execute("SELECT * FROM event WHERE starts_at > now() - interval '12 hours' ORDER BY starts_at LIMIT 1").fetchone()
                or c.execute("SELECT * FROM event ORDER BY starts_at DESC LIMIT 1").fetchone())

    def show_rows(c, ev):
        from .app import source_label                  # app imports this module: import at call time
        regs = {r["id"]: r for r in c.execute(
            "SELECT r.*, e.title, e.starts_at, " + PROG + "FROM event_registration r JOIN event e ON e.id = r.event_id "
            "WHERE r.event_id = %s", (ev["id"],)).fetchall()}
        slots = c.execute("SELECT * FROM programme_slot WHERE event_id = %s AND status = 'planned' ORDER BY starts_at, lane",
                          (ev["id"],)).fetchall()
        # A recorded set's readiness: its newest received recording (round-8 review: the row said only "Recorded set").
        files = {u["registration_id"]: u for u in c.execute(
            "SELECT DISTINCT ON (u.registration_id) u.registration_id, u.version, u.technical_status, u.rights_status, u.rights_live "
            "FROM upload u JOIN event_registration r ON r.id = u.registration_id WHERE r.event_id = %s AND u.kind = 'recording' "
            "AND u.status = 'received' ORDER BY u.registration_id, u.version DESC", (ev["id"],)).fetchall()}
        now = datetime.now(timezone.utc)
        rows = []
        for sl in slots:
            reg = regs.get(sl["registration_id"]) if sl["registration_id"] else None
            live = bool(reg and reg["format"] in LIVE_FORMATS and reg["status"] == "confirmed")
            wins = windows(reg, now) if live else []
            open_ = next((w for w in wins if w[0] <= now < w[1]), None)
            ended = sl["actual_end"] is not None or (sl["actual_start"] is None and sl["ends_at"] <= now)
            ls_ = live_status(reg) if live else None
            off_ = bool(live and ls_ and ls_.get("on_air") and not (reg["prog_start"] and reg["prog_start"] <= now < reg["prog_end"]))
            rows.append({"slot": sl, "reg": reg, "live": live, "name": (reg["stage_name"] if reg else None) or sl["title"] or "Station",
                         "how": ("Live · " + INPUT_LABEL.get(reg["ingest_input"], "no input yet") if live else
                                 source_label(sl["source"]) if sl["source"] else "Recorded set" if reg else "Station"),
                         # Round-3 review: a withdrawn or declined artist's slot stayed on the rundown as a normal row.
                         "gone": {"withdrawn": "Withdrawn", "declined": "Declined", "waitlist": "On the waitlist",
                                  "registered": "Not confirmed", "pending_verification": "Not confirmed"}.get(reg["status"]) if reg else None,
                         "asked": reg["requested_minutes"] if reg and reg["requested_minutes"] and abs(
                             (sl["ends_at"] - sl["starts_at"]).total_seconds() / 60 - reg["requested_minutes"]) >= 10 else None,
                         "ls": ls_, "cues_open": bool(open_), "window": open_[2] if open_ else None,
                         # the cue the running order calls for now (round-7 review: eight equal buttons, no "next"); none
                         # while on air outside their slot (round-8 review: "next: You're on air" beside "outside the
                         # running order")
                         "want": None if off_ else (desired_cue(reg, now, ls_) if live else None), "air_off_slot": off_,
                         "file": (lambda u: None if live or not reg or not str(sl["source"] or "").startswith("file:") else
                                  ("No file yet", "warn") if not u else
                                  (f"File approved · v{u['version']}", "ok") if u["technical_status"] == "approved" and u["rights_status"] == "approved" and u["rights_live"] else
                                  (f"File v{u['version']}: " + ("sound and rights being checked" if u["technical_status"] != "rejected" else "needs a new version"), "warn"))(files.get(reg["id"]) if reg else None),
                         "opens_at": min((w[0] for w in wins if w[0] > now), default=None), "ended": ended,
                         # Ended with no start acknowledged by the engine: not "Done" (round-13 review: a no-show read
                         # as done and folded away). Said, and kept in view; only what was seen on air folds.
                         "missed": ended and sl["actual_start"] is None,
                         # Folds into "N sets done" only two minutes after it ended, so the rows do not move at the
                         # moment cues are being pressed (independent review of amendment 01, Q2).
                         "folds": ended and sl["actual_start"] is not None and (sl["actual_end"] or sl["ends_at"]) <= now - FOLD_SETTLE,
                         "now": not ended and (sl["actual_start"] is not None or sl["starts_at"] <= now)})
        for lane in ("music", "visual"):
            # On air already and their set about to start: not "next" (round 6). On air days or hours before it (a test),
            # their set is still the next one in the running order (round-15 review: "next" skipped it).
            early = lambda r: r["ls"] and r["ls"].get("on_air") and r["slot"]["starts_at"] - now <= timedelta(minutes=30)
            nxt = next((r for r in rows if r["slot"]["lane"] == lane and not r["ended"] and not r["now"] and not early(r)), None)
            if nxt:
                nxt["next"] = True
        return rows

    def show_state_of(r) -> dict:
        ls = r["ls"] or {}
        # A symbol beside the words, so states differ by shape as well as colour (brief; round-16 review): ● on air,
        # ◉ receiving, ◐ connected without picture or sound, ○ not connected, ? unknown.
        if not ls.get("engine"):
            text, cls = "Engine not reporting", ""
        elif ls.get("on_air"):
            # The row's red tag already says On air (round-19 review: two markers): this line says the signal.
            text, cls = ("Picture and sound coming in", "air") if ls.get("receiving") else ("On air · no picture or sound", "air warn")
        elif ls.get("receiving"):
            text, cls = "Connected · receiving", "ok"
        elif ls.get("connected"):
            text, cls = "Connected · no picture or sound", "warn"
        elif not r["ended"] and r["slot"]["starts_at"] - timedelta(minutes=10) <= datetime.now(timezone.utc):
            text, cls = "Not connected", "warn late"       # their set is about to start, or has: say it loudly
        elif ls.get("window"):
            text, cls = "Not connected · their window is open", "warn"
        else:
            text, cls = "Not connected", ""
        reg = r["reg"]
        cue = None
        if reg and reg["cue"]:
            cue = {"name": reg["cue"], "acked": bool(reg["cue_ack_at"]), "needs_ack": CUES.get(reg["cue"], ("", False))[1],
                   "auto": reg.get("cue_by") == "system",
                   "paused": reg["cue"] == "extend" and reg.get("cue_by") != "system"}
        sym = "?" if text.startswith("Engine") else "●" if text.startswith("On air") else "◉" if text.endswith("receiving") or text.endswith("coming in") \
            else "◐" if text.startswith("Connected") else "○"
        return {"text": text, "cls": cls, "cue": cue, "late": "late" in cls, "sym": sym, "monitor": ls.get("monitor")}

    def show_is_on(rows, now) -> bool:
        """The show is on (amendment CLUB66-ENG-AMD-2026-01, A3): from an hour before its first set to half an hour
        after its last, or whenever one of its live artists is on air (a test can put one on air off-slot). Show night
        then leads with what is live: the picker folds, finished sets fold, and on a phone the clock joins the title."""
        if any(r["live"] and (r["ls"] or {}).get("on_air") for r in rows):
            return True
        # A slot far from the others (days early) does not stretch the show (round-22 review: an early test slot kept
        # Show night "on" for four days): the window is the sets within a day of the last one to start.
        if rows:
            latest = max(r["slot"]["starts_at"] for r in rows)
            rows = [r for r in rows if r["slot"]["ends_at"] >= latest - timedelta(hours=24)]
        if not rows:
            return False
        first, last = min(r["slot"]["starts_at"] for r in rows), max(r["slot"]["ends_at"] for r in rows)
        return first - timedelta(hours=1) <= now <= last + timedelta(minutes=30)

    @app.get("/staff/show")
    def show_night(request: Request, event: str = "", done: str = "", part: str = ""):
        if not h.staff_viewer(request):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            ev = show_event(c, event)
            rows = show_rows(c, ev) if ev else []
            evs = c.execute("SELECT slug, title, starts_at FROM event ORDER BY starts_at DESC LIMIT 12").fetchall()
        t = fresh_telemetry()
        now = datetime.now(timezone.utc)
        return h.render(request, "_show_live.html" if part == "live" and ev else "show.html", ev=ev, evs=evs, rows=rows, states={str(r["reg"]["id"]): show_state_of(r) for r in rows if r["live"]},
                        t=t, now=now, done=done[:120], cue_texts=CUES, cue_order=CUE_ORDER, showing=show_is_on(rows, now))

    @app.post("/staff/show/auto-cues")
    def show_auto_cues(request: Request, csrf: str = Form(""), event: str = Form(""), on: str = Form("")):
        v = h.staff_viewer(request)
        if not v or not h.csrf_ok(request, csrf):
            return RedirectResponse("/login?staff_login=true", status_code=303)
        with h.db() as c:
            c.execute("UPDATE event SET auto_cues = %s WHERE slug = %s", (on == "1", event))
            c.execute("INSERT INTO staff_activity(actor,subject,what) VALUES (%s,%s,%s)",
                      (v["email"], f"event:{event}", "automatic cues " + ("on" if on == "1" else "off")))
        return RedirectResponse(f"/staff/show?event={urllib.parse.quote(event)}&done=" + urllib.parse.quote(
            "Automatic cues on" if on == "1" else "Automatic cues off: cues are sent by hand"), status_code=303)

    @app.get("/staff/show/state.json")
    def show_night_state(request: Request, event: str = ""):
        if not h.staff_viewer(request):
            return JSONResponse({"error": "sign in"}, 403)
        with h.db() as c:
            ev = show_event(c, event)
            rows = show_rows(c, ev) if ev else []
        t = fresh_telemetry()
        return JSONResponse({"engine": bool(t), "stopped": bool(t and t.get("on_air", {}).get("stopped")),
                             "artists": {str(r["reg"]["id"]): show_state_of(r) for r in rows if r["live"]}})

    app.state.live_status = live_status
    app.state.fresh_telemetry = fresh_telemetry
    app.state.live_grants = grants
