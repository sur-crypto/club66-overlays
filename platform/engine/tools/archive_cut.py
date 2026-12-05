"""Cut per-set files from an archived broadcast, only for artists who gave archive permission.

    python3 platform/engine/tools/archive_cut.py <programme-*.flv> <out dir> --allow permissions.json [--min-seconds 30]

permissions.json: {"Artist name": true, ...}; names match the artist names on the engine's inputs
(case-insensitive). Anyone not listed as true is withheld: their set is not cut, only noted in the
manifest. The programme recording itself stays private; publication is a separate, later release.

Sets are spans where one artist's input is the programme's sound, from the engine's own event log
(programme-*.segments.jsonl beside the recording); cuts are copies (no re-encode) and start on the
nearest keyframe, so a set may begin up to 2 s early. Each set gives an MP4 (picture and sound) and an
M4A (sound only), with a SHA-256 in manifest.json, plus what aired in it: visuals, kills, dumps.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


def spans(events: list[dict], end_s: float) -> list[dict]:
    """Contiguous spans of programme sound from one non-safe source, with what happened in them."""
    out, cur = [], None
    for e in events:
        if "audio" not in e:
            if cur is not None and e.get("event") in ("dump", "kill_source", "stop_all_output"):
                cur["incidents"].append({"at": e["file_s"], "event": e["event"]})
            continue
        src = None if e.get("stopped") or e["audio"].startswith("safe:") or e["audio"].startswith("station:") else e["audio"]
        key = (src, e.get("artist"))
        if cur is not None and e.get("event") in ("kill_source", "stop_all_output") and cur["source"] in (e.get("source"), src, None) \
                or cur is not None and e.get("event") == "stop_all_output":
            cur["incidents"].append({"at": e["file_s"], "event": e["event"]})   # what ended (or interrupted) the set
        if cur is not None and (cur["source"], cur["artist"]) != key:
            cur["end"] = e["file_s"]
            out.append(cur)
            cur = None
        if cur is not None:
            if e.get("visual") and e["visual"] not in cur["visuals"]:
                cur["visuals"].append(e["visual"])
        elif src is not None:
            cur = {"source": src, "artist": e.get("artist"), "start": e["file_s"], "visuals": [e["visual"]] if e.get("visual") else [],
                   "incidents": []}
    if cur is not None:
        cur["end"] = end_s
        out.append(cur)
    return out


def duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("recording")
    ap.add_argument("out")
    ap.add_argument("--allow", required=True, help="JSON: {artist name: true} for those who gave archive permission")
    ap.add_argument("--min-seconds", type=float, default=30)
    a = ap.parse_args(argv)
    rec = Path(a.recording)
    log = rec.with_name(rec.stem + ".segments.jsonl")
    events = [json.loads(l) for l in log.read_text().splitlines() if l.strip()]
    allow = {k.strip().lower() for k, v in json.loads(Path(a.allow).read_text()).items() if v is True}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    total = duration(rec)
    manifest = {"recording": rec.name, "recording_sha256": sha256(rec), "duration_s": round(total, 2), "sets": []}
    n = 0
    for sp in spans(events, total):
        length = sp["end"] - sp["start"]
        entry = {"artist": sp["artist"], "source": sp["source"], "start_s": round(sp["start"], 2), "end_s": round(sp["end"], 2),
                 "duration_s": round(length, 2), "visuals": sp["visuals"], "incidents": sp["incidents"]}
        if length < a.min_seconds:
            entry["status"] = "skipped: shorter than %g s" % a.min_seconds
        elif not sp["artist"] or sp["artist"].strip().lower() not in allow:
            entry["status"] = "withheld: no archive permission recorded"
        else:
            n += 1
            slug = re.sub(r"[^a-z0-9]+", "-", sp["artist"].lower()).strip("-") or "set"
            files = {}
            for ext, extra in (("mp4", ["-c", "copy", "-movflags", "+faststart"]), ("m4a", ["-vn", "-c:a", "copy"])):
                f = out / f"{rec.stem}-{n:02d}-{slug}.{ext}"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{sp['start']:.3f}", "-to", f"{sp['end']:.3f}",
                                "-i", str(rec), *extra, str(f)], check=True)
                files[ext] = {"file": f.name, "sha256": sha256(f), "duration_s": round(duration(f), 2)}
            entry.update(status="kept", files=files)
        manifest["sets"].append(entry)
    (out / f"{rec.stem}.manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({s["artist"] or s["source"]: s["status"] for s in manifest["sets"]}, indent=2))


if __name__ == "__main__":
    main()
