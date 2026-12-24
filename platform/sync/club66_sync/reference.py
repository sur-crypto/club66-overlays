"""Mode C, recorded collaboration (CLUB66-ADD-VJ-AUDIO-2026-V1 §04, §06; VJA-06).

Where the musician grants permission, the VJ on their set may listen privately to the specific approved revision of
their recorded mix, to prepare visuals in advance. The VJ's recorded visual names the mix revision it was made for and
where in the mix it starts; its length is checked against the mix, and a new approved mix flags it for a timing check.

- Pairing: a VJ's visual slot linked to (slot_link) or overlapping a recorded-music slot in the same show's running
  order. Nothing else pairs them.
- Permission: the musician's own, on their files page (event_registration.reference_ok_at); off unless given; they can
  withdraw it at any time. Staff approval of the mix (technical and rights) is required too: only the approved revision
  that would air is ever offered, never a file still in review.
- Access: streamed through the portal to the signed-in VJ, with seeking (HTTP Range), until the show ends. Not a
  download link, nor a public or reusable address; every listen is logged on the VJ's signup (at most once an hour per
  revision). Private listening is not a download, archive or publishing grant.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import Form, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response, StreamingResponse

MUSIC_RECORDED = ("prerecorded_mix", "original_productions")
VJ_PREP = ("vj_live", "vj_recorded")
TOLERANCE_S = 2.0              # a video within 2 s of the mix (from its start offset) matches
SHOW_END = "COALESCE(e.ends_at, e.starts_at + interval '12 hours')"
CHUNK = 256 * 1024
MAX_RANGE = 8 * 1024 * 1024    # one response at most 8 MB: the browser asks again as it plays


def approved_mix(c, musician_id):
    """The revision that would air: the newest received recording with both approvals (a newer file in review does not
    replace it until it passes)."""
    return c.execute("SELECT * FROM upload WHERE registration_id = %s AND kind = 'recording' AND status = 'received' "
                     "AND technical_status = 'approved' AND rights_status = 'approved' ORDER BY version DESC LIMIT 1",
                     (musician_id,)).fetchone()


def _newer_in_review(c, musician_id, version) -> bool:
    return bool(c.execute("SELECT 1 FROM upload WHERE registration_id = %s AND kind = 'recording' AND status = 'received' "
                          "AND version > %s AND NOT (technical_status = 'approved' AND rights_status = 'approved') "
                          "AND technical_status <> 'rejected' AND rights_status <> 'rejected'", (musician_id, version)).fetchone())


def _pairs(c, lane_mine: str, reg_id, other_formats) -> list:
    other = "music" if lane_mine == "visual" else "visual"
    return c.execute(
        "SELECT DISTINCT ON (r.id) r.id, r.stage_name, r.format, r.status, r.reference_ok_at, o.starts_at, o.ends_at, "
        f"{SHOW_END} AS show_end FROM programme_slot m "
        "JOIN programme_slot o ON o.event_id = m.event_id AND o.lane = %s AND o.status = 'planned' "
        " AND (EXISTS (SELECT 1 FROM slot_link l WHERE (l.visual_slot, l.music_slot) IN ((m.id, o.id), (o.id, m.id))) "
        "      OR (o.starts_at < m.ends_at AND m.starts_at < o.ends_at)) "
        "JOIN event_registration r ON r.id = o.registration_id JOIN event e ON e.id = m.event_id "
        "WHERE m.lane = %s AND m.status = 'planned' AND m.registration_id = %s AND r.format = ANY(%s) AND r.status = 'confirmed' "
        "ORDER BY r.id, o.starts_at", (other, lane_mine, reg_id, list(other_formats))).fetchall()


def pairs_for_vj(c, vj_id) -> list:
    return sorted(_pairs(c, "visual", vj_id, MUSIC_RECORDED), key=lambda p: p["starts_at"])


def pairs_for_musician(c, musician_id) -> list:
    return sorted(_pairs(c, "music", musician_id, VJ_PREP), key=lambda p: p["starts_at"])


def reference_view(c, vj_reg, now=None) -> list[dict]:
    """For the VJ's page: each paired mix, and whether they can listen to it now, and if not why."""
    now = now or datetime.now(timezone.utc)
    if not vj_reg or vj_reg["format"] not in VJ_PREP or vj_reg["status"] != "confirmed":
        return []
    out = []
    for p in pairs_for_vj(c, vj_reg["id"]):
        mix = approved_mix(c, p["id"])
        if now >= p["show_end"]:
            state = "over"
        elif not p["reference_ok_at"]:
            state = "not_shared"
        elif not mix:
            state = "not_approved"
        else:
            state = "ready"
        out.append({"name": p["stage_name"], "starts_at": p["starts_at"], "ends_at": p["ends_at"], "until": p["show_end"],
                    "state": state, "mix": mix if state == "ready" else None,
                    "newer": bool(mix) and state == "ready" and _newer_in_review(c, p["id"], mix["version"]),
                    "musician_id": p["id"]})
    return out


def made_for_view(c, vj_upload) -> dict | None:
    """What the VJ's recorded visual says it was made for, and whether that still holds."""
    if not vj_upload or not vj_upload.get("made_for_upload_id"):
        return None
    mix = c.execute("SELECT u.*, r.stage_name FROM upload u JOIN event_registration r ON r.id = u.registration_id WHERE u.id = %s",
                    (vj_upload["made_for_upload_id"],)).fetchone()
    if not mix:
        return None
    current = approved_mix(c, mix["registration_id"])
    offset = float(vj_upload.get("start_offset_s") or 0)
    vd = (vj_upload.get("check_facts") or {}).get("duration_s")
    md = (mix.get("check_facts") or {}).get("duration_s")
    length = None
    if vd and md:
        diff = round(float(vd) - (float(md) - offset), 1)
        length = {"ok": abs(diff) <= TOLERANCE_S, "diff": diff}
    return {"name": mix["stage_name"], "version": mix["version"], "offset": offset, "length": length,
            "current_version": current["version"] if current else None,
            "stale": bool(current) and current["id"] != mix["id"]}


def clock(seconds) -> str:
    s = int(round(float(seconds or 0)))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def _offset(text: str) -> float | None:
    """'1:02:03', '2:05' or '125' as seconds; None if not a time."""
    m = re.fullmatch(r"\s*(?:(\d{1,2}):)?(?:(\d{1,3}):)?(\d{1,5})(?:\.(\d))?\s*", text or "")
    if not m:
        return None
    parts = [int(x) for x in m.group(1, 2, 3) if x is not None]
    secs = 0
    for p in parts:
        secs = secs * 60 + p
    return secs + (int(m.group(4)) / 10 if m.group(4) else 0)


def add_reference_routes(app, h):
    """h: db, csrf_ok, own_registration, storage, latest_submissions."""

    @app.post("/me/registrations/{rid}/reference")
    def share(request: Request, rid: str, csrf: str = Form(""), share: str = Form("")):
        """The musician's permission: on, or withdrawn."""
        with h.db() as c:
            reg = h.own_registration(c, request, rid)
            if not reg or not h.csrf_ok(request, csrf):
                return RedirectResponse("/login", status_code=303)
            if reg["format"] not in MUSIC_RECORDED:
                return RedirectResponse(f"/me/registrations/{rid}/submit", status_code=303)
            on = share == "on"
            c.execute("UPDATE event_registration SET reference_ok_at = CASE WHEN %s THEN COALESCE(reference_ok_at, now()) END WHERE id = %s",
                      (on, rid))
            c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)", (reg["email"], f"registration:{rid}",
                      "let the VJ on their set listen to their approved mix, to prepare" if on else "stopped sharing their mix with the VJ"))
        return RedirectResponse(f"/me/registrations/{rid}/submit?saved={'shared' if on else 'unshared'}#share", status_code=303)

    @app.get("/me/registrations/{rid}/reference/{uid}")
    def listen(request: Request, rid: str, uid: str):
        """The approved mix, for the paired VJ only, with seeking; refused in plain words otherwise."""
        if not re.fullmatch(r"[0-9a-f-]{36}", uid or "") or h.storage is None:
            return PlainTextResponse("Not available.", 404)
        now = datetime.now(timezone.utc)
        with h.db() as c:
            vj = h.own_registration(c, request, rid)
            item = next((x for x in reference_view(c, vj, now) if x["state"] == "ready" and str(x["mix"]["id"]) == uid), None)
            if not item:
                return PlainTextResponse("Not shared with you now.", 403)
            mix = item["mix"]
            subject, what = f"registration:{rid}", f"listened to {item['name']}'s mix (revision {mix['version']}) to prepare"
            if not c.execute("SELECT 1 FROM staff_activity WHERE subject = %s AND what = %s AND at > now() - interval '1 hour'",
                             (subject, what)).fetchone():
                c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)", (vj["email"], subject, what))
        size = int(mix["size_bytes"])
        # RFC 9110 ranges (independent review, 24 Dec): one valid range gets 206 (at most MAX_RANGE of it; the browser
        # asks again); a range past the end, 416; no Range, or one this does not understand, the whole file with 200.
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("range", "").strip())
        start, end, partial = 0, size - 1, False
        if m and (m.group(1) or m.group(2)) and size > 0:
            if m.group(1):
                a_, b_ = int(m.group(1)), (int(m.group(2)) if m.group(2) else None)
                if b_ is None or a_ <= b_:
                    if a_ >= size:
                        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
                    start, end, partial = a_, min(b_ if b_ is not None else size - 1, size - 1), True
            elif int(m.group(2)) > 0:
                start, end, partial = max(0, size - int(m.group(2))), size - 1, True
        if partial:
            end = min(end, start + MAX_RANGE - 1)
        common = {"Accept-Ranges": "bytes", "Cache-Control": "private, no-store", "Content-Disposition": "inline",
                  "X-Content-Type-Options": "nosniff"}
        if size == 0:
            return Response(b"", status_code=200, media_type=mix["content_type"], headers=common)
        stream = h.storage.open_range(mix["object_name"], start, end)

        def body():
            try:
                while True:
                    b = stream.read(CHUNK)
                    if not b:
                        break
                    yield b
            finally:
                stream.close()
        headers = {**common, "Content-Length": str(end - start + 1)}
        if partial:
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        return StreamingResponse(body(), status_code=206 if partial else 200, media_type=mix["content_type"], headers=headers)

    @app.post("/me/registrations/{rid}/made-for")
    def made_for(request: Request, rid: str, csrf: str = Form(""), mix: str = Form(""), start: str = Form("0")):
        """The VJ's recorded visual: which mix revision it was made for and where in the mix it starts."""
        with h.db() as c:
            vj = h.own_registration(c, request, rid)
            if not vj or not h.csrf_ok(request, csrf):
                return RedirectResponse("/login", status_code=303)
            back = f"/me/registrations/{rid}/submit"
            item = next((x for x in reference_view(c, vj) if x["state"] == "ready" and str(x["mix"]["id"]) == mix), None)
            up = h.latest_submissions(c, rid).get("recording")
            off = _offset(start)
            if vj["format"] != "vj_recorded" or not item or not up or off is None:
                why = ("upload your video first" if not up else "choose a mix that is shared with you" if not item
                       else "write the start as minutes:seconds, for example 0:00 or 1:30")
                return RedirectResponse(f"{back}?saved=madefor-error:{why}#made-for", status_code=303)
            c.execute("UPDATE upload SET made_for_upload_id = %s, start_offset_s = %s WHERE id = %s", (item["mix"]["id"], off, up["id"]))
            c.execute("INSERT INTO staff_activity (actor, subject, what) VALUES (%s, %s, %s)", (vj["email"], f"registration:{rid}",
                      f"said their video was made for {item['name']}'s mix (revision {item['mix']['version']}), from {clock(off)}"))
        return RedirectResponse(f"{back}?saved=madefor#made-for", status_code=303)
