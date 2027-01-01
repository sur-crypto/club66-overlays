"""Public and municipal camera feeds as visual material (CLUB66-SPEC-GEO-VISUAL-2026 V0.2).

Director, 24 Dec: Phase 1 (recorded clips) and Phase 3 (near-live refresh) approved for development. Nothing here
admits a source: a camera source plays only once it is an approved source in sources.json with recorded rights
evidence, and every capture waits for a person to look at it. No standing approval for camera pictures.

    python -m club66_engine.acquire run --library assets/visuals/library.json          # Phase 1: one capture per item
    python -m club66_engine.cameras live --library assets/visuals/library.json         # Phase 3: near-live refresh
    python -m club66_engine.cameras status --library assets/visuals/library.json

Adapters (sources.json "adapter"), all through acquire.fetch (HTTPS, approved hosts and, on a shared host, the
operator's own path, checked on every redirect; byte and time limits):

    hls_clip        a live (or recorded) HLS stream: 15-30 s taken at the live edge, segment by segment
                    (Caltrans: H.264 1280x720).
    camera_still    a camera still, held on screen for a few seconds (Caltrans 320x260 stills, DGT, UK OGL stills).
    camera_file     a short file the operator publishes: a clip (TfL JamCam, about 10 s) or the operator's own
                    time-lapse (HPWREN, USGS). item "media": "clip" | "timelapse".
    still_sequence  CLUB66's own time-lapse from one camera's stills, collected by the near-live worker over a
                    window. Only where the grant allows a time-lapse to be made ("timelapse" in grant.transform).

The grant must allow commercial use (grant.commercial: true; for rights CLUB66 is treated as commercial, Director,
24 Dec), and says what may
be done with the pictures (grant.transform, default none, so nothing):
    record      keep the operator's stream or files and show them later, unchanged (needed for clips, files,
                operator time-lapses)
    still_hold  show a still for a few seconds
    timelapse   make a time-lapse from the camera's stills
    process     artistic processing (the booth, offline renderers); recorded as rights.process for the booth

Every capture records where and when: the camera, the territory, the capture window and how that time is known
(the stream's own clock, the server's Last-Modified, or our fetch time, then marked approximate). It is never labelled
as anything it is not: the engine shows "Recorded", "Still", "Time-lapse" or, for a near-live capture, how many
minutes old it is, and a near-live capture past its freshness ceiling (grant.max_age_s, default 30 min) cannot air.

Picture checks before anything is added: a black picture (a camera at night keeps its lights: highlights, not
just a mean, decide), a flat single-colour picture (dead feed or a "camera unavailable" card), the operator's own
placeholder (by checksum, camera.placeholders), a frozen stream (frames identical), a still that has not changed
or is older than the ceiling, a camera the operator lists as out of service.
"""

from __future__ import annotations

import argparse
import email.utils
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .acquire import LOCAL_ONLY, Manifest, Refused, Worker, audit, fetch, now_iso, probe, sha256

ADAPTERS = ("hls_clip", "camera_still", "camera_file", "still_sequence")
TRANSFORMS = {"record": "keeping and showing the operator's footage", "still_hold": "showing a held still",
              "timelapse": "making a time-lapse from its stills", "process": "artistic processing",
              "crop": "cropping the operator's picture"}
TZ = {"CA": "America/Los_Angeles", "UK": "Europe/London", "IB": "Europe/Madrid", "ES": "Europe/Madrid"}
LIM = {"playlist_bytes": 512 * 1024, "segment_bytes": 16 * 1024 ** 2, "clip_bytes": 160 * 1024 ** 2, "max_segments": 60,
       "max_polls": 12, "capture_wall_s": 150, "still_bytes": 8 * 1024 ** 2, "file_bytes": 200 * 1024 ** 2,
       "clip_s": (4, 60), "still_s": (4, 20), "refresh_s": 60, "max_age_s": 1800, "frames": 1000,
       "segment_deadline_s": 30, "file_deadline_s": 120, "skew_s": 120, "min_free_bytes": 2 * 1024 ** 3}
DEFAULT_SECONDS = {"clip": 20, "still": 8}


# ------------------------------------------------------------------ small helpers
def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _http_time(v: str) -> datetime | None:
    try:
        t = email.utils.parsedate_to_datetime(v) if v else None
    except (TypeError, ValueError):
        return None
    return t.astimezone(timezone.utc) if t and t.tzinfo else None


def parse_time(v) -> datetime | None:
    """An ISO time with its zone; anything else (no zone, malformed, missing) is None: a time we cannot place is not
    guessed (the engine fails closed on it the same way)."""
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def needs(src: dict, what: str) -> None:
    """The grant must allow it (default deny)."""
    if what not in ((src.get("grant") or {}).get("transform") or []):
        raise Refused(f"the grant for {src['id']} does not allow {TRANSFORMS[what]}")


def crop_for(src: dict, item: dict) -> dict | None:
    """The part of the operator's picture that is kept, as fractions of its frame: {"x", "y", "w", "h"} (the item's
    crop, else the camera's). It takes off what an operator stamps on its pictures, such as an emblem or a caption
    strip (NOAA's GOES imagery); our own caption names the source. Cropping changes the picture, so the grant must
    allow it ("crop"). At least half of each dimension is kept: a crop never turns a view into a detail of it."""
    c = item.get("crop") or (src.get("camera") or {}).get("crop")
    if not c:
        return None
    try:
        x, y, w, h = (float(c.get(k, d)) for k, d in (("x", 0), ("y", 0), ("w", 1), ("h", 1)))
    except (AttributeError, TypeError, ValueError):
        raise Refused(f"the crop for {src['id']} is not four fractions (x, y, w, h)") from None
    if not (0 <= x <= 0.5 and 0 <= y <= 0.5 and 0.5 <= w <= 1 and 0.5 <= h <= 1 and x + w <= 1.000001 and y + h <= 1.000001):
        raise Refused(f"the crop for {src['id']} must keep at least half of each dimension, inside the frame")
    needs(src, "crop")
    return {"x": x, "y": y, "w": w, "h": h}


def _crop_vf(box: dict | None) -> str:
    """ffmpeg's crop for a box (even sizes, for 4:2:0), as the head of a filter chain; empty without one."""
    if not box:
        return ""
    return (f"crop=trunc(iw*{box['w']:.6f}/2)*2:trunc(ih*{box['h']:.6f}/2)*2:"
            f"trunc(iw*{box['x']:.6f}):trunc(ih*{box['y']:.6f}),")


def _crop_clip(path: Path, box: dict, td: Path) -> Path:
    out = td / "cropped.mp4"
    _ff([*LOCAL_ONLY, "-i", str(path), "-vf", _crop_vf(box) + "format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "18", "-an", str(out)], timeout=300)
    return out


def max_age_s(src: dict) -> int:
    v = (src.get("grant") or {}).get("max_age_s") or (src.get("camera") or {}).get("max_age_s") or LIM["max_age_s"]
    return max(60, min(int(v), 24 * 3600))


def _seconds(item: dict, media: str) -> int:
    lo, hi = LIM["clip_s"] if media == "clip" else LIM["still_s"]
    return max(lo, min(hi, int(item.get("seconds") or DEFAULT_SECONDS.get(media, 20))))


def _ff(args: list[str], timeout: int = 300) -> None:
    threads = ["-threads", os.environ["C66_FFMPEG_THREADS"]] if os.environ.get("C66_FFMPEG_THREADS", "").isdigit() else []
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *threads, *args], capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise Refused(f"could not assemble the capture: {r.stderr.strip()[-160:]}")


# ------------------------------------------------------------------ picture checks
def frame_stats(path: Path, frames: int = 6, image: bool = False) -> list[dict]:
    """Grey 64x36 samples spread over the capture: mean, spread, 99th percentile (highlights), share of the most
    common level (flatness), and the frame itself (to compare frames)."""
    dur = 0.0 if image else probe(path)["duration_s"]
    if not image and dur > 60:
        frames = 12                                        # a long capture: more samples, still spread over all of it
    vf = "scale=64:36,format=gray" if image else f"fps={max(0.0005, frames / max(1.0, dur)):.6f},scale=64:36,format=gray"
    raw = subprocess.run(["ffmpeg", "-v", "error", *LOCAL_ONLY, "-i", str(path), "-vf", vf, "-frames:v", str(1 if image else frames),
                          "-f", "rawvideo", "-"], capture_output=True, timeout=120).stdout
    out = []
    for i in range(0, len(raw) - 2303, 2304):
        px = raw[i:i + 2304]
        s = sorted(px)
        mean = sum(px) / 2304 / 255
        sd = (sum((p / 255 - mean) ** 2 for p in px) / 2304) ** 0.5
        med = s[1152]
        flat = sum(1 for p in px if abs(p - med) <= 5) / 2304
        out.append({"mean": mean, "sd": sd, "p99": s[int(2304 * 0.99)] / 255, "median": med / 255, "flat": flat, "px": px})
    if not out:
        raise Refused("no picture could be read from the capture")
    return out


def picture_problem(stats: list[dict]) -> str | None:
    """Why this picture should not be used, or None. Conservative: a person still looks at every capture."""
    if all(f["mean"] < 0.035 and f["p99"] < 0.10 for f in stats):
        return "black picture: the camera is dark or off (a night scene keeps its lights)"
    # Flat: one level almost everywhere, and not dark (a night street is mostly one dark level too, with its lights).
    if all(f["flat"] >= 0.90 and f.get("median", f["mean"]) >= 0.10 for f in stats):
        return "a flat, single-colour picture: a dead feed or the operator's 'camera unavailable' card"
    if len(stats) >= 3:
        first, last = stats[0]["px"], stats[-1]["px"]
        if sum(abs(a - b) for a, b in zip(first, last)) / 2304 / 255 < 0.001 and \
                all(sum(abs(a - b) for a, b in zip(first, f["px"])) == 0 for f in stats[1:]):
            return "the stream shows one unchanging frame (a frozen camera)"
    return None


def _check_picture(path: Path, src: dict, image: bool = False) -> None:
    placeholders = set((src.get("camera") or {}).get("placeholders") or [])
    if placeholders and sha256(path) in placeholders:
        raise Refused("the operator's own 'camera unavailable' picture")
    why = picture_problem(frame_stats(path, image=image))
    if why:
        raise Refused(why)


# ------------------------------------------------------------------ HLS
def _playlist(url: str, allowed: list[str], td: Path, loopback: bool):
    import m3u8
    f = td / f"pl-{time.monotonic_ns()}.m3u8"
    facts = fetch(url, f, allowed, LIM["playlist_bytes"], loopback)
    text = f.read_text(errors="replace")
    f.unlink(missing_ok=True)
    if not text.lstrip().startswith("#EXTM3U"):
        raise Refused("not an HLS playlist")
    # Every address in the playlist is resolved against the playlist's own final address (after redirects), by the
    # standard rules (RFC 3986), not by the parser's base guess: "chunklist.m3u8" beside ".../CCTV-1.stream/playlist.m3u8"
    # is ".../CCTV-1.stream/chunklist.m3u8" (independent review, 24 Dec).
    return m3u8.loads(text), facts["final_url"], time.time()


def _abs(final: str, uri: str | None) -> str | None:
    return urllib.parse.urljoin(final, uri) if uri else None


def _media_playlist(src: dict, item: dict, td: Path, loopback: bool):
    allowed = src["delivery_hosts"]
    pl, final, at = _playlist(item["url"], allowed, td, loopback)
    if pl.is_variant:
        # The best rendition the engine uses: at most 1080 lines and 8 Mb/s.
        ok = [p for p in pl.playlists if (p.stream_info.resolution or (0, 0))[1] <= 1080
              and (p.stream_info.bandwidth or 0) <= 8_000_000]
        if not ok:
            raise Refused("no rendition at or under 1080p and 8 Mb/s")
        choice = max(ok, key=lambda p: (p.stream_info.bandwidth or 0))
        pl, final, at = _playlist(_abs(final, choice.uri), allowed, td, loopback)
        if pl.is_variant:
            raise Refused("nested variant playlists")
    return pl, final, at


def _refuse_unsupported(pl) -> None:
    for k in pl.keys or []:
        if k is not None and (k.method or "NONE").upper() != "NONE":
            raise Refused("encrypted stream (EXT-X-KEY): not captured")
    for s in pl.segments:
        if s.byterange:
            raise Refused("byte-range segments are not supported")


def _stop_if(abort) -> None:
    if abort is not None and abort():
        raise Refused("stopped: camera feeds switched off")


def capture_hls(src: dict, item: dict, td: Path, loopback: bool = False, abort=None) -> tuple[Path, dict]:
    """A continuous run of segments from the live edge (or the start of a recorded stream), about `seconds` long."""
    want = _seconds(item, "clip")
    started = time.monotonic()
    pl, final, at = _media_playlist(src, item, td, loopback)
    _refuse_unsupported(pl)
    target = float(pl.target_duration or 6)
    if target > 20:
        raise Refused(f"segments of {target:.0f} s are too long for a short capture")
    got: dict[int, dict] = {}                 # media sequence -> segment facts
    seq0 = int(pl.media_sequence or 0)
    polls = 0

    def take(pl, fetched_at, final):
        segs = list(pl.segments)
        seq = int(pl.media_sequence or 0)
        if not pl.is_endlist:                 # live: start far enough back from the edge for one capture
            acc, start = 0.0, len(segs)
            while start > 0 and acc < want:
                start -= 1
                acc += float(segs[start].duration or 0)
        else:
            start = 0
        for i, s in enumerate(segs):
            n = seq + i
            if i < start or n in got:
                continue
            d = float(s.duration or 0)
            if not 0 < d <= target * 1.5 + 0.5:
                raise Refused(f"segment {n} lasts {d:.1f} s against a target of {target:.0f} s")
            pdt = getattr(s, "current_program_date_time", None) or s.program_date_time
            got[n] = {"uri": _abs(final, s.uri), "dur": d, "disc": bool(s.discontinuity), "pdt": pdt, "seen": fetched_at,
                      "map": _abs(final, getattr(getattr(s, "init_section", None), "uri", None))}

    take(pl, at, final)
    while sum(g["dur"] for g in got.values()) < want and not pl.is_endlist:
        polls += 1
        if polls > LIM["max_polls"] or time.monotonic() - started > LIM["capture_wall_s"]:
            break
        for _ in range(int(min(target, 10) * 4)):
            time.sleep(0.25)
            _stop_if(abort)
        pl, final, at = _media_playlist(src, item, td, loopback)
        _refuse_unsupported(pl)
        take(pl, at, final)
    if not got:
        raise Refused("the playlist lists no segments")
    # The longest unbroken run (a discontinuity starts a new one), from its start up to `want` seconds.
    runs, cur = [], []
    for n in sorted(got):
        if cur and (n != cur[-1] + 1 or got[n]["disc"]):
            runs.append(cur); cur = []
        cur.append(n)
    runs.append(cur)
    run = max(runs, key=lambda r: sum(got[n]["dur"] for n in r))
    total, use = 0.0, []
    for n in run:
        if total >= want:
            break
        use.append(n); total += got[n]["dur"]
    if total < LIM["clip_s"][0]:
        raise Refused(f"only {total:.1f} s of unbroken stream (the stream broke up or stalled)")
    if len(use) > LIM["max_segments"]:
        raise Refused("too many segments for one capture")
    size, files, init = 0, [], None
    for n in use:
        g = got[n]
        _stop_if(abort)
        if g["map"] and init is None:               # fMP4: its initialisation section, once
            init = td / "init.mp4"
            fetch(g["map"], init, src["delivery_hosts"], LIM["segment_bytes"], loopback,
                  deadline_s=LIM["segment_deadline_s"], abort=abort)
        fs = td / f"seg-{n:012d}.{'m4s' if g['map'] else 'ts'}"
        r = fetch(g["uri"], fs, src["delivery_hosts"], LIM["segment_bytes"], loopback,
                  deadline_s=LIM["segment_deadline_s"], abort=abort)
        size += r["bytes"]
        if size > item.get("max_bytes", LIM["clip_bytes"]):
            raise Refused("capture passed its byte limit")
        files.append(fs)
    out = td / "capture.mp4"
    if init is not None:                            # fragments after their init section: one file as published
        with out.open("wb") as fo:
            for f in (init, *files):
                fo.write(f.read_bytes())
    else:
        # The concat demuxer re-times each segment after the one before (a camera's encoder restarting, or a
        # timestamp wrap, would otherwise make a clip of no readable length); names are ours, local files only.
        lst = td / "segments.txt"
        lst.write_text("".join(f"file '{f.name}'\n" for f in files))
        _ff([*LOCAL_ONLY, "-f", "concat", "-safe", "0", "-i", str(lst), "-map", "0:v:0", "-an", "-c", "copy", str(out)], timeout=120)
    first, last = got[use[0]], got[use[-1]]
    seen = datetime.fromtimestamp(last["seen"], timezone.utc)          # the live edge when we saw its last segment
    pdt_end = first["pdt"].astimezone(timezone.utc) + timedelta(seconds=total) if first["pdt"] else None
    if pdt_end is not None and pdt_end > seen + timedelta(seconds=LIM["skew_s"]):
        # The stream's clock is ahead of ours (a camera in another zone stamped as UTC, a wrong clock): never trusted for
        # a "minutes ago" line (independent review, 24 Dec). Our own fetch time, marked approximate, instead.
        pdt_end = None
        skew_note = " (the stream's clock was ahead of ours)"
    else:
        skew_note = ""
    if pdt_end is not None and (pl.is_endlist or pdt_end >= seen - timedelta(seconds=LIM["skew_s"] + 3 * target)):
        start, end, src_t, approx = pdt_end - timedelta(seconds=total), pdt_end, "the stream's own clock (program date-time)", False
    elif pl.is_endlist:
        raise Refused("a recorded stream with no usable program date-time: its capture time is unknown")
    else:
        end, src_t, approx = seen, "our fetch time" + (skew_note or (" (the stream's clock was behind ours)" if pdt_end else "")), True
        start = end - timedelta(seconds=total)
    return out, {"from": start, "to": end, "time_source": src_t, "approximate": approx, "segments": len(use),
                 "seconds": round(total, 2), "bytes": size, "playlist": final, "fetched": seen}


# ------------------------------------------------------------------ stills and files
def fetch_still(src: dict, item: dict, td: Path, loopback: bool = False, previous: dict | None = None, abort=None) -> tuple[Path, dict]:
    f = td / "still"
    facts = fetch(item["url"], f, src["delivery_hosts"], item.get("max_bytes", LIM["still_bytes"]), loopback,
                  deadline_s=LIM["segment_deadline_s"], abort=abort)
    r = subprocess.run(["ffprobe", "-v", "error", *LOCAL_ONLY, "-print_format", "json", "-show_streams", str(f)],
                       capture_output=True, text=True, timeout=30)
    try:
        st = json.loads(r.stdout or "{}").get("streams") or []
    except ValueError:
        st = []
    if r.returncode or not st or st[0].get("codec_name") not in ("mjpeg", "png", "webp"):
        raise Refused("not a camera still (JPEG, PNG or WebP)")
    lm = _http_time(facts.get("last_modified", ""))
    now = datetime.now(timezone.utc)
    when, src_t, approx = (lm, "the server's Last-Modified", False) if lm else (now, "our fetch time", True)
    if lm and lm > now + timedelta(minutes=5):
        raise Refused("the still is dated in the future: its time cannot be trusted")
    age = (now - when).total_seconds()
    if age > max_age_s(src):
        raise Refused(f"stale: the camera has not updated for {age / 60:.0f} min (limit {max_age_s(src) // 60} min)")
    if previous and previous.get("sha256") == facts["sha256"]:
        raise Refused(f"the camera has not updated since {previous.get('at', 'the last capture')} (the same still)")
    ext = {"mjpeg": ".jpg", "png": ".png", "webp": ".webp"}[st[0]["codec_name"]]
    f = f.rename(td / f"still{ext}")
    return f, {"from": when, "to": when, "time_source": src_t, "approximate": approx, "sha256": facts["sha256"],
               "width": st[0].get("width"), "height": st[0].get("height"), "fetched": now}


def still_to_clip(still: Path, seconds: int, out: Path, box: dict | None = None) -> None:
    """A still held for `seconds`, cropped if the source says so, fitted inside 1920x1080 (never upscaled). Two frames
    a second: the library's normalise makes it the engine's 30 fps (acquire.normalise), so the 600 identical frames
    of a 20 s hold are encoded once there, not twice (31 Dec: a 2400 px GOES hold cost 39 s of CPU here at 30 fps)."""
    _ff([*LOCAL_ONLY, "-loop", "1", "-framerate", "2", "-t", str(seconds), "-i", str(still), "-vf",
         _crop_vf(box) + "scale='min(1920,iw)':'min(1080,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,"
         "format=yuv420p", "-r", "2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-tune", "stillimage", "-an", str(out)],
        timeout=120)


def fetch_file(src: dict, item: dict, td: Path, loopback: bool = False, abort=None) -> tuple[Path, dict]:
    media = item.get("media", "clip")
    if media == "timelapse" and bool(item.get("window_from")) != bool(item.get("window_to")):
        raise Refused("give an operator time-lapse's window whole (from and to, with their zone), or neither")
    f = td / "file"
    facts = fetch(item["url"], f, src["delivery_hosts"], item.get("max_bytes", LIM["file_bytes"]), loopback,
                  deadline_s=LIM["file_deadline_s"], abort=abort)
    info = probe(f)
    lm = _http_time(facts.get("last_modified", ""))
    now = datetime.now(timezone.utc)
    if lm and lm > now + timedelta(minutes=5):
        raise Refused("the file is dated in the future: its time cannot be trusted")
    if media == "timelapse":
        start, end = parse_time(item.get("window_from")), parse_time(item.get("window_to"))
        if item.get("window_from") and not (start and end and start < end <= now + timedelta(minutes=5)):
            raise Refused("the time-lapse window is not a valid past window with its time zone")
        if not (start and end):
            if not lm:
                raise Refused("an operator time-lapse with no window and no Last-Modified: its time is unknown")
            end = lm
            start = end - timedelta(seconds=int(item.get("window_s") or 3 * 3600))
        src_t = "the item's window" if item.get("window_from") else "the server's Last-Modified and the stated window"
        approx = not item.get("window_from")
    else:
        end = lm or now
        start = end - timedelta(seconds=info["duration_s"])
        src_t, approx = ("the server's Last-Modified", False) if lm else ("our fetch time", True)
        age = (now - end).total_seconds()
        if age > max_age_s(src):
            raise Refused(f"stale: the operator's clip is {age / 60:.0f} min old (limit {max_age_s(src) // 60} min)")
    return f.rename(td / "file.mp4"), {"from": start, "to": end, "time_source": src_t, "approximate": approx, "fetched": now}


def assemble_timelapse(frames: list[Path], fps: int, out: Path, td: Path, box: dict | None = None) -> None:
    """Frames in time order -> one clip at `fps`. Frames are copied to a numbered sequence first (no globbing of
    names we did not choose)."""
    seq = td / "seq"
    seq.mkdir(exist_ok=True)
    for i, f in enumerate(frames):
        shutil.copy(f, seq / f"{i:05d}.jpg")
    _ff([*LOCAL_ONLY, "-framerate", str(fps), "-i", str(seq / "%05d.jpg"), "-vf",
         _crop_vf(box) + "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an", str(out)],
        timeout=300)


# ------------------------------------------------------------------ one capture into the library
def camera_facts(src: dict, item: dict, media: str, near_live: bool, cap: dict) -> dict:
    near_live = near_live and media in ("clip", "still")      # a time-lapse is never "near-live", whatever the item says
    terr = str(item.get("territory") or (src.get("camera") or {}).get("territory") or "").upper()
    # The ceiling runs from when it was filmed, and never past when we fetched it plus the ceiling (a clock that runs
    # ahead cannot stretch it).
    fresh = None
    if near_live:
        fresh = cap["to"] + timedelta(seconds=max_age_s(src))
        if cap.get("fetched"):
            fresh = min(fresh, cap["fetched"] + timedelta(seconds=max_age_s(src)))
    cam = {"source": src["id"], "item": item["id"], "camera_id": str(item.get("camera_id") or item["id"])[:60],
           "place": str(item.get("title") or item["id"])[:80], "territory": terr,
           "tz": str(item.get("tz") or TZ.get(terr, "UTC")), "operator": src["creator"],
           "credit": str((src.get("grant") or {}).get("credit") or src.get("credit") or src["creator"])[:80],
           "media": media, "freshness": "near-live" if near_live else "recorded",
           "captured_from": _iso(cap["from"]), "captured_to": _iso(cap["to"]),
           "time_source": cap["time_source"], "approximate": bool(cap["approximate"]),
           "fresh_until": _iso(fresh) if fresh else None,
           "title": f"{item.get('title') or item['id']} · {cap['to'].astimezone(timezone.utc).strftime('%d %b %H:%M')} UTC"[:80],
           "slug": f"{item['id']}-{cap['to'].astimezone(timezone.utc).strftime('%Y%m%dt%H%M%S')}".lower(),
           "capture_facts": {k: (v if not isinstance(v, datetime) else _iso(v)) for k, v in cap.items()}}
    return cam


def check_disk(base: Path) -> None:
    """A capture needs room: below LIM["min_free_bytes"] free on the library's disk, nothing is fetched (a full disk
    would fail mid-write, and the show's own recordings share that disk)."""
    free = shutil.disk_usage(base).free
    if free < LIM["min_free_bytes"]:
        raise Refused(f"disk low: {free / 1024 ** 3:.1f} GB free (captures need {LIM['min_free_bytes'] / 1024 ** 3:.0f} GB)")


def check_item(src: dict, item: dict) -> None:
    if item.get("in_service") is False:
        raise Refused("the operator lists this camera as out of service")
    if src.get("status") != "approved_source":
        raise Refused(f"{src['id']} is not an approved source")
    # For rights, CLUB66 is treated as commercial (Director, 24 Dec: assume commercial, though it is not run as a
    # business; the safe reading with sponsors and partner credits on air). A camera grant must say commercial use is
    # allowed; unset means no (default deny): a non-commercial licence (ALERTCalifornia's CC BY-NC-ND, HPWREN's) needs a
    # licence first.
    if (src.get("grant") or {}).get("commercial") is not True:
        raise Refused(f"the grant for {src['id']} does not allow commercial use (CLUB66 is treated as commercial)")


def capture(w: Worker, src: dict, item: dict, near_live: bool = False, previous: dict | None = None, abort=None) -> tuple[int, int, dict]:
    """One capture from one camera item into the library (awaiting review). Returns (added, duplicates, facts)."""
    check_item(src, item)
    check_disk(w.base)
    adapter = src.get("adapter")
    box = crop_for(src, item)
    with tempfile.TemporaryDirectory(prefix="c66cam") as td:
        td = Path(td)
        if adapter == "hls_clip":
            needs(src, "record")
            path, cap = capture_hls(src, item, td, w.test_loopback, abort)
            media = "clip"
            if box:
                path = _crop_clip(path, box, td)
            _check_picture(path, src)
        elif adapter == "camera_still":
            needs(src, "still_hold")
            still, cap = fetch_still(src, item, td, w.test_loopback, previous, abort)
            _check_picture(still, src, image=True)
            path, media = td / "held.mp4", "still"
            still_to_clip(still, _seconds(item, "still"), path, box)
        elif adapter == "camera_file":
            needs(src, "record")
            path, cap = fetch_file(src, item, td, w.test_loopback, abort)
            media = item.get("media", "clip")
            if media not in ("clip", "timelapse"):
                raise Refused(f"unknown media {media!r}")
            if box:
                path = _crop_clip(path, box, td)
            _check_picture(path, src)
        else:
            raise Refused(f"{adapter} is assembled by the near-live worker, not captured on its own")
        _stop_if(abort)
        facts = {"sha256": sha256(path), "bytes": path.stat().st_size, "hops": ["camera"] + (["crop"] if box else [])}
        cam = camera_facts(src, item, media, near_live, {**cap, **({"crop": box} if box else {})})
        r = w.add_clip(src, item, path, facts, camera=cam)
    audit(w.base, {"source": src["id"], "item": item["id"], "result": f"camera {r}", "media": media,
                   "freshness": cam["freshness"], "captured_to": cam["captured_to"], "time_source": cam["time_source"]})
    return int(r == "added"), int(r == "duplicate"), cap


def timelapse_from_frames(w: Worker, src: dict, item: dict, frames: list[tuple[datetime, Path]], near_live: bool) -> str:
    """CLUB66's own time-lapse from collected stills of one camera (grant must allow it)."""
    needs(src, "timelapse")
    check_item(src, item)
    box = crop_for(src, item)
    fps = max(4, min(30, int(item.get("fps") or 8)))
    frames = sorted(frames)
    if len(frames) < max(6, int(item.get("min_frames") or 24)):
        raise Refused(f"only {len(frames)} stills collected: not enough for a time-lapse")
    with tempfile.TemporaryDirectory(prefix="c66tl") as td:
        td = Path(td)
        out = td / "timelapse.mp4"
        assemble_timelapse([p for _, p in frames], fps, out, td, box)
        _check_picture(out, src)
        approx = any(str(p.stem).endswith("-a") for _, p in frames)
        cap = {"from": frames[0][0], "to": frames[-1][0],
               "time_source": "each still's Last-Modified" + (" (some by our fetch time)" if approx else ""),
               "approximate": approx, "stills": len(frames), "fps": fps, **({"crop": box} if box else {})}
        cam = camera_facts(src, item, "timelapse", False, cap)      # a time-lapse is never "near-live"
        facts = {"sha256": sha256(out), "bytes": out.stat().st_size, "hops": ["camera stills"] + (["crop"] if box else [])}
        r = w.add_clip(src, item, out, facts, camera=cam)
    audit(w.base, {"source": src["id"], "item": item["id"], "result": f"time-lapse {r}", "stills": len(frames)})
    return r


# ------------------------------------------------------------------ Phase 3: near-live refresh
def cameras_switched_on(base: Path) -> bool:
    """The camera switch, read exactly as the engine reads it (visuals.cameras_switched_on): Master Control writes it
    into rotation.json, the library can set the default, and anything unreadable or invalid means off."""
    from .visuals import cameras_switched_on as engine_switch
    return engine_switch(base)


class LiveWorker:
    """Near-live refresh for camera items marked "near_live": each one captured every refresh_s (never more often
    than LIM["refresh_s"]), one at a time; a failing camera backs off (doubling, up to 30 min); captures wait for
    review like any other; approving one retires the older captures of that camera (acquire.review). Retention keeps
    the newest `keep` per camera and removes rejected, replaced and too-old captures (never what the engine is
    playing or has queued). Its own byte budget. The camera switch stops all fetching at once."""

    CPU_WINDOW_S = 600

    def __init__(self, library: Path, engine_state_url: str | None = None, budget_bytes: int = 2 * 1024 ** 3,
                 keep: int = 3, test_loopback: bool = False, log=print, clock=time.time, cpu_budget: float = 0.25):
        self.w = Worker(library, engine_state_url=engine_state_url, test_loopback=test_loopback, budget_bytes=10 ** 15, log=log)
        self.base = library.parent
        self.lib = library
        self.dir = self.base / "cameras"
        self.dir.mkdir(exist_ok=True)
        self.state_path = self.dir / "state.json"
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {"items": {}}
        self.budget, self.keep, self.log, self.clock = budget_bytes, keep, log, clock
        # Its own CPU ceiling, as a share of one core averaged over CPU_WINDOW_S (soak, 24 Dec: unthrottled, five
        # near-live cameras every minute took 0.96 of a core). Over it, captures wait their turn; nothing is skipped
        # for good, and the show keeps the processor.
        self.cpu_budget = cpu_budget
        # (monotonic time, CPU seconds) per capture. Kept in state.json by wall time, so a restart (or a "once" run)
        # still sees the last 10 minutes; a clock step cannot stretch the window (independent review, 24 Dec).
        off = time.monotonic() - time.time()
        self._cpu: list[tuple[float, float]] = [(w + off, c) for w, c in self.state.get("cpu", [])
                                                if isinstance(w, (int, float)) and isinstance(c, (int, float))]

    @staticmethod
    def _cpu_now() -> float:
        import resource
        r = resource.getrusage(resource.RUSAGE_CHILDREN)       # every ffmpeg / ffprobe it ran, once finished
        return time.thread_time() + r.ru_utime + r.ru_stime

    def cpu_share(self) -> float:
        t = time.monotonic()
        self._cpu = [(m, c) for m, c in self._cpu if t - m < self.CPU_WINDOW_S]
        return sum(c for _, c in self._cpu) / self.CPU_WINDOW_S

    def save(self):
        off = time.time() - time.monotonic()
        self.state["cpu"] = [(round(m + off, 1), round(c, 2)) for m, c in self._cpu if time.monotonic() - m < self.CPU_WINDOW_S]
        try:
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, indent=2))
            os.replace(tmp, self.state_path)
        except OSError as e:        # a full disk must not stop the worker (it pauses captures on low disk anyway)
            self.log(f"camera state not saved: {e}")

    def items(self) -> list[tuple[dict, dict]]:
        self.w.registry = json.loads(self.w.sources_path.read_text())
        # Held stills never air unless the library turns them on (Director, 1 Jan 2027), so they are not fetched either;
        # a time-lapse's stills (still_sequence) are, since the time-lapse moves.
        try:
            stills = (json.loads(self.w.lib_path.read_text()).get("programme") or {}).get("stills") == "on"
        except (OSError, ValueError):
            stills = False
        return [(s, i) for s in self.w.registry["sources"] if s.get("adapter") in ADAPTERS and s.get("status") == "approved_source"
                and (stills or s.get("adapter") != "camera_still")
                for i in s.get("items", []) if i.get("near_live")]

    def tick(self) -> dict:
        now = self.clock()
        rep = {"switch": "on", "captured": 0, "failed": [], "removed": 0, "frames": 0, "timelapses": 0}
        if not cameras_switched_on(self.base):
            rep["switch"] = "off"
            rep["removed"] = self.retain(time.time())     # ceilings are wall-clock times
            return rep
        try:
            check_disk(self.base)                     # low disk pauses the round; no camera is counted as failing
        except Refused as e:
            rep["paused"] = str(e)
            rep["removed"] = self.retain(time.time())
            return rep
        off = lambda: not cameras_switched_on(self.base)
        # Most overdue first: a camera that had to wait goes before one that was just captured, so under the CPU
        # ceiling every camera gets its turn (independent review, 24 Dec: a fixed order starved the last ones).
        keyed = [(src, item, f"{src['id']}:{item['id']}") for src, item in self.items()]
        keyed.sort(key=lambda x: self.state["items"].get(x[2], {}).get("next_due", 0))
        for src, item, key in keyed:
            st = self.state["items"].setdefault(key, {"next_due": 0, "failures": 0})
            if now < st["next_due"]:
                continue
            if self.cpu_share() >= self.cpu_budget:
                rep["deferred"] = rep.get("deferred", 0) + 1     # over its CPU ceiling: waits for the next round
                st.setdefault("deferred_since", now_iso())
                continue
            st.pop("deferred_since", None)
            try:
                refresh = max(LIM["refresh_s"], int(item.get("refresh_s") or (src.get("camera") or {}).get("refresh_s") or 120))
            except (TypeError, ValueError):
                refresh = 120
            # Saved before the attempt: a crash or a kill mid-capture never brings the same camera straight back.
            st["last_try"] = now
            st["next_due"] = now + min(1800, refresh * 2 ** min(st.get("failures", 0) + 1, 6))
            self.save()
            c0 = self._cpu_now()
            try:
                if src["adapter"] == "still_sequence":
                    rep["frames"] += self.collect_frame(src, item, st)
                    rep["timelapses"] += self.maybe_timelapse(src, item, st)
                else:
                    prev = st.get("last") if src["adapter"] == "camera_still" else None
                    added, _, cap = capture(self.w, src, item, near_live=True, previous=prev, abort=off)
                    rep["captured"] += added
                    if cap.get("sha256"):
                        st["last"] = {"sha256": cap["sha256"], "at": _iso(cap["to"])}
                st.update(failures=0, last_ok=now_iso(), last_error="")
                st["next_due"] = now + refresh * random.uniform(0.9, 1.1)
            except Exception as e:   # noqa: BLE001 - one camera's bad answer (or bad registry entry) must not stop the worker
                st["failures"] = st.get("failures", 0) + 1
                st["last_error"] = f"{type(e).__name__}: {str(e)[:160]}" if not isinstance(e, Refused) else str(e)[:200]
                st["next_due"] = now + min(1800, refresh * 2 ** min(st["failures"], 6)) * random.uniform(0.9, 1.1)
                rep["failed"].append(f"{key}: {st['last_error']}")
                audit(self.base, {"source": src["id"], "item": item["id"], "result": "camera failed", "why": st["last_error"],
                                  "failures": st["failures"]})
            self._cpu.append((time.monotonic(), max(0.0, self._cpu_now() - c0)))
            self.save()
            if not cameras_switched_on(self.base):      # switched off mid-round: stop at once
                rep["switch"] = "off"
                break
        rep["removed"] = self.retain(time.time())     # ceilings are wall-clock times
        return rep

    # -- still_sequence: frames for CLUB66's own time-lapse
    def collect_frame(self, src: dict, item: dict, st: dict) -> int:
        needs(src, "timelapse")
        check_item(src, item)
        check_disk(self.base)
        fd = self.dir / "frames" / re.sub(r"[^a-z0-9-]", "-", f"{src['id']}-{item['id']}".lower())
        fd.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="c66fr") as td:
            still, cap = fetch_still(src, item, Path(td), self.w.test_loopback, st.get("last"),
                                     abort=lambda: not cameras_switched_on(self.base))
            _check_picture(still, src, image=True)
            # The frame's time in its name; "-a" when it is our fetch time (the time-lapse is then marked approximate).
            name = cap["to"].astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ("-a" if cap["approximate"] else "") + ".jpg"
            if still.suffix != ".jpg":
                _ff([*LOCAL_ONLY, "-i", str(still), str(fd / name)], timeout=30)
            else:
                shutil.copy(still, fd / name)
        st["last"] = {"sha256": cap["sha256"], "at": _iso(cap["to"])}
        frames = sorted(fd.glob("*.jpg"))
        for f in frames[:-LIM["frames"]]:
            f.unlink()
        return 1

    def maybe_timelapse(self, src: dict, item: dict, st: dict) -> int:
        fd = self.dir / "frames" / re.sub(r"[^a-z0-9-]", "-", f"{src['id']}-{item['id']}".lower())
        window = max(600, int(item.get("window_s") or 3600))
        frames = []
        for f in sorted(fd.glob("*.jpg")):
            try:
                frames.append((datetime.strptime(f.stem.removesuffix("-a"), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc), f))
            except ValueError:
                f.unlink()
        frames.sort()
        if not frames or (frames[-1][0] - frames[0][0]).total_seconds() < window:
            return 0
        if len(frames) < max(6, int(item.get("min_frames") or 24)):
            # A sparse window (the camera skipped updates or was down): not a failure; slide the window on.
            for t_, f in frames:
                if (frames[-1][0] - t_).total_seconds() >= window:
                    f.unlink(missing_ok=True)
            return 0
        r = timelapse_from_frames(self.w, src, item, frames, near_live=False)
        for _, f in frames:                 # the window is used: start the next one
            f.unlink(missing_ok=True)
        return int(r == "added")

    # -- retention, expiry and budget
    def _engine_pins(self) -> set[str] | None:
        """What the engine is playing and has queued, or None when it cannot be asked."""
        if not self.w.engine_state_url:
            return set()
        try:
            import urllib.request
            with urllib.request.urlopen(self.w.engine_state_url, timeout=3) as r:
                v = json.loads(r.read()).get("visuals") or {}
            return {(x.get("id") if isinstance(x, dict) else x) for x in (v.get("current"), v.get("next")) if x}
        except (OSError, ValueError):
            return None

    def retain(self, now: float) -> int:
        """Near-live captures: removed when rejected, replaced or past their ceiling; otherwise the newest `keep` per
        camera, never counting against them the newest approved one (the camera's picture on air stays until another
        is approved), and within the byte budget. Never what the engine is playing or has queued; when the engine
        cannot be asked, only what cannot be on air (unapproved, rejected, replaced, too old). Decided under the
        library lock, on the file as it is then."""
        pins = self._engine_pins()
        t_now = datetime.fromtimestamp(now, timezone.utc)
        dropped: dict[str, dict] = {}

        def decide(doc):
            cams = {aid: a for aid, a in doc["assets"].items() if (a.get("camera") or {}).get("freshness") == "near-live"}
            gone = lambda a: a.get("rejected") or a.get("superseded") or not (parse_time(a["camera"].get("fresh_until")) or t_now) > t_now
            drop = {aid for aid, a in cams.items() if gone(a)}
            protect = set()
            by_cam: dict[str, list] = {}
            for aid, a in cams.items():
                if aid not in drop:
                    by_cam.setdefault(f"{a['camera'].get('source')}:{a['camera'].get('camera_id')}", []).append(
                        (parse_time(a["camera"].get("captured_to")) or t_now, aid))
            for lst in by_cam.values():
                lst.sort(reverse=True)
                approved = [aid for _, aid in lst if cams[aid].get("approved")]
                if approved:
                    protect.add(approved[0])
                others = [aid for _, aid in lst if aid not in protect]
                drop |= set(others[max(0, self.keep - len(protect & {aid for _, aid in lst})):])
            size = lambda aid: (self.base / cams[aid]["file"]).stat().st_size if (self.base / cams[aid]["file"]).exists() else 0
            used = sum(size(aid) for aid in cams if aid not in drop)
            for _, aid in sorted(((parse_time(cams[a]["camera"].get("captured_to")) or t_now), a) for a in cams if a not in drop | protect):
                if used <= self.budget:
                    break
                used -= size(aid)
                drop.add(aid)
            if pins is None:      # the engine cannot be asked: nothing that could be on air
                drop = {aid for aid in drop if not cams[aid].get("approved") or gone(cams[aid])}
            else:
                drop -= pins
            for aid in drop:
                dropped[aid] = doc["assets"].pop(aid)
            return len(drop)
        n = Manifest.update(self.lib, decide)
        for aid, a in dropped.items():
            for p in (self.base / a["file"], self.base / "previews" / f"{aid}.jpg", self.base / "previews" / f"{aid}-sheet.jpg"):
                p.unlink(missing_ok=True)
            audit(self.base, {"asset": aid, "result": "camera capture removed",
                              "why": "rejected" if a.get("rejected") else "replaced" if a.get("superseded")
                              else "too old for near-live, or over the keep / byte limit"})
        return n

    def run(self, stop=lambda: False, idle_s: float = 5.0) -> None:
        while not stop():
            rep = self.tick()
            if rep["captured"] or rep["failed"] or rep["removed"] or rep["timelapses"] or rep.get("deferred") or rep.get("paused"):
                self.log(json.dumps(rep))
            time.sleep(idle_s)


def limit_resources(memory_bytes: int = 2 * 1024 ** 3, file_bytes: int = 512 * 1024 ** 2) -> None:
    """Keep the refresh worker small beside the show: lower priority, one encoder thread, a memory ceiling and a
    largest-file ceiling (inherited by every ffmpeg it starts). The systemd unit adds a CPU quota."""
    import resource
    try:
        os.nice(10)
    except OSError:
        pass
    os.environ.setdefault("C66_FFMPEG_THREADS", "1")
    for lim, v in ((resource.RLIMIT_AS, memory_bytes), (resource.RLIMIT_FSIZE, file_bytes)):
        try:
            soft, hard = resource.getrlimit(lim)
            resource.setrlimit(lim, (min(v, hard) if hard != resource.RLIM_INFINITY else v, hard))
        except (ValueError, OSError):
            pass


def status(library: Path) -> dict:
    base = library.parent
    st_p = base / "cameras" / "state.json"
    st = json.loads(st_p.read_text()) if st_p.exists() else {"items": {}}
    doc = Manifest(library).doc
    caps = [{"id": aid, "camera": a["camera"].get("camera_id"), "media": a["camera"].get("media"),
             "freshness": a["camera"].get("freshness"), "captured_to": a["camera"].get("captured_to"),
             "approved": a.get("approved") is True, "superseded": a.get("superseded") is True}
            for aid, a in doc["assets"].items() if a.get("camera")]
    return {"switch": "on" if cameras_switched_on(base) else "off", "items": st["items"], "captures": caps}


def main(argv=None):
    p = argparse.ArgumentParser(description="CLUB66 camera feeds (near-live refresh)")
    p.add_argument("command", choices=["live", "once", "status"])
    p.add_argument("--library", required=True)
    p.add_argument("--engine", default="http://127.0.0.1:8700/state", help="engine state URL (keeps current and next)")
    p.add_argument("--budget-gb", type=float, default=2)
    p.add_argument("--keep", type=int, default=3)
    p.add_argument("--cpu-budget", type=float, default=0.25, help="share of one core, averaged over 10 min")
    p.add_argument("--test-loopback", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    lib = Path(a.library).resolve()
    if a.command == "status":
        print(json.dumps(status(lib), indent=2))
        return
    limit_resources()
    lw = LiveWorker(lib, engine_state_url=a.engine or None, budget_bytes=int(a.budget_gb * 1024 ** 3), keep=a.keep,
                    test_loopback=a.test_loopback, cpu_budget=max(0.05, min(1.0, a.cpu_budget)))
    if a.command == "once":
        print(json.dumps(lw.tick(), indent=2))
        return
    lw.run()


if __name__ == "__main__":
    sys.exit(main())
