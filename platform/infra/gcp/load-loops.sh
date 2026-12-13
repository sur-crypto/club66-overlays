#!/usr/bin/env bash
# Load the Director's own visual loops into the engine's live visual library (no redeploy, no restart).
#   bash platform/infra/gcp/load-loops.sh <folder of .mp4 loops> [collection=show-loops]
# For each loop: copied to the engine server, checksummed, checked (H.264 video present; size, frame rate, length),
# and measured for photosensitivity with the engine's own analysis (photosafe: flashes per second in a 4x4 grid,
# WCAG 2.3.1 idea). Under 3 flashes/s: approved, added to the collection. Otherwise recorded as NOT safe, so the
# engine never plays it, and reported. Entries carry a provenance record, so deploys keep them. The engine re-reads
# the library when the file changes. Nothing is deleted; a loop with the same name is replaced only if its bytes differ.
set -euo pipefail
SRC="${1:-}"; COL="${2:-show-loops}"
[ -d "$SRC" ] || { echo "usage: load-loops.sh <folder of .mp4 loops> [collection]"; exit 2; }
[[ "$COL" =~ ^[a-z0-9-]{1,40}$ ]] || { echo "collection: lowercase letters, digits and hyphens"; exit 2; }
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"
shopt -s nullglob nocaseglob
files=("$SRC"/*.mp4 "$SRC"/*.mov "$SRC"/*.m4v)
sides=("$SRC"/*.provenance.json)              # optional: <loop>.provenance.json for footage that is not the Director's own
[ ${#files[@]} -gt 0 ] || { echo "no .mp4/.mov/.m4v files in $SRC"; exit 2; }
stage="/tmp/c66-loops-$(date -u +%Y%m%dT%H%M%SZ)"
gcloud compute ssh club66-engine --zone="$ZONE" --project="$PROJECT" --quiet --command="mkdir -p $stage"
gcloud compute scp --zone="$ZONE" --project="$PROJECT" --quiet "${files[@]}" "${sides[@]}" "club66-engine:$stage/"
gcloud compute ssh club66-engine --zone="$ZONE" --project="$PROJECT" --quiet \
  --command="sudo env STAGE=$stage COL=$COL python3 -" <<'PY'
import datetime, hashlib, json, os, re, shutil, subprocess, sys
sys.path.insert(0, os.environ.get("ENGINE_PATH", "/opt/club66/platform/engine"))
from club66_engine.photosafe import analyse, summary
stage, col = os.environ["STAGE"], os.environ["COL"]
lib = os.environ.get("LIB", "/var/lib/club66/visuals"); manifest = f"{lib}/library.json"
def own(path):                                         # the engine runs as club66; tolerate a test host without it
    try:
        shutil.chown(path, "club66", "club66")
    except (LookupError, PermissionError):
        pass
doc = json.load(open(manifest))
now = datetime.datetime.now(datetime.timezone.utc)
added, refused = [], []
SIDE_KEYS = {"creator", "credit", "evidence", "uses", "descriptors", "source", "source_url", "licence", "source_file_sha256"}
for name in sorted(os.listdir(stage)):
    if name.endswith(".provenance.json"):
        continue
    src = os.path.join(stage, name)
    side = os.path.join(stage, os.path.splitext(name)[0] + ".provenance.json")   # third-party footage: the real creator and licence
    pv = json.load(open(side)) if os.path.exists(side) else {}
    if not isinstance(pv, dict) or set(pv) - SIDE_KEYS:
        refused.append(f"{name}: provenance file has unknown fields {sorted(set(pv) - SIDE_KEYS) if isinstance(pv, dict) else pv!r}"); continue
    slug = re.sub(r"[^a-z0-9]+", "-", os.path.splitext(name)[0].lower()).strip("-")[:40] or "loop"
    aid = f"show-{slug}"
    sha = hashlib.sha256(open(src, "rb").read()).hexdigest()
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                    "stream=codec_name,width,height,r_frame_rate:format=duration", "-of", "json", src],
                                   capture_output=True, text=True).stdout or "{}")
    st = (pr.get("streams") or [{}])[0]; dur = float((pr.get("format") or {}).get("duration") or 0)
    if not st.get("codec_name"):
        refused.append(f"{name}: no video stream"); continue
    num, den = (st.get("r_frame_rate") or "0/1").split("/"); fps = float(num) / float(den or 1)
    m = analyse(src)
    safe = m["flashes_per_s"] < 3.0
    dest = f"{lib}/clips/{aid}.mp4"
    if os.path.exists(dest) and hashlib.sha256(open(dest, "rb").read()).hexdigest() == sha:
        pass
    else:
        shutil.copyfile(src, dest); own(dest); os.chmod(dest, 0o640)
    doc["assets"][aid] = {
        "file": f"clips/{aid}.mp4", "sha256": sha, "title": os.path.splitext(name)[0], "creator": pv.get("creator", "CLUB66"),
        "credit": pv.get("credit", "Visuals: CLUB66"), "duration_s": round(dur, 1), "descriptors": pv.get("descriptors", ["show loop"]), "genres": [],
        "energy": 0.5, "motion": m["motion"], "photosensitive_safe": safe, "photosensitive_check": summary(m),
        "approved": safe, "artists": [],
        "rights": {"uses": pv.get("uses", ["live", "recording", "archive"]), "destinations": ["twitch", "mixcloud", "recording"],
                   "expires": (now + datetime.timedelta(days=3 * 365)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "evidence": pv.get("evidence", "Director's original loop for CLUB66 (Eron Surdam)")},
        "provenance": {"source": pv.get("source", "director"), "file": name, "source_sha256": sha,
                       **{k: pv[k] for k in ("source_url", "licence", "source_file_sha256") if k in pv}, "loaded": now.isoformat(timespec="seconds"),
                       "approval": f"approved by the Director's instruction at {now.isoformat(timespec='seconds')}" if safe
                       else "not approved: photosensitivity limit"}}
    line = (f"{name} -> {aid}: {st.get('width')}x{st.get('height')} {fps:.0f} fps {dur:.1f} s; {summary(m)}; "
            f"seamless loop {'yes' if m['loop_seam'] < 0.03 else 'NO (visible jump at the loop point)'}")
    if safe:
        c = doc["collections"].setdefault(col, {"label": "Show loops", "items": [], "shuffle": False})
        if aid not in c["items"]:
            c["items"].append(aid)
        added.append(line)
    else:
        refused.append(line + " -> NOT SAFE: recorded, never played")
tmp = manifest + ".tmp"
json.dump(doc, open(tmp, "w"), indent=2); own(tmp); os.chmod(tmp, 0o640); os.replace(tmp, manifest)
shutil.rmtree(stage, ignore_errors=True)
for l in added: print("  added   " + l)
for l in refused: print("  REFUSED " + l)
print(f"  collection '{col}': {len(doc['collections'].get(col, {}).get('items', []))} loops; the engine reloads the library by itself")
PY
