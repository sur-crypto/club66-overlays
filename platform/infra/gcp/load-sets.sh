#!/usr/bin/env bash
# Load the show's recorded sets onto the engine, from the running order (audit §35: no path from uploads to the engine).
# Run in Cloud Shell from a tools checkout (the Director's account reads the private submissions bucket).
#
#   bash platform/infra/gcp/load-sets.sh plan   <event-slug> [renders-dir]
#   bash platform/infra/gcp/load-sets.sh load   <event-slug> [renders-dir] [--drop-mocks] [--apply]
#   bash platform/infra/gcp/load-sets.sh verify <event-slug>
#
# plan    read-only: every planned music slot that plays file:<name>, and the file it would get (the artist's latest
#         received recording with sound AND rights approved, or an Engineering render <name>.<ext> in renders-dir).
# load    refuses unless the plan is complete. Each file streams from storage straight to the engine (nothing is kept
#         in Cloud Shell); its size and MD5 are checked against storage on the engine, which records its SHA-256.
#         Without --apply it stops there and prints the settings change. With --apply: files go to
#         /var/lib/club66/media (owner club66, 0640), /etc/club66/engine.env is backed up and its --file entries for
#         these names are replaced (--drop-mocks also removes the dry-run mock-* sets), and sets.json records what was
#         loaded. NOTHING IS RESTARTED: the engine reads the new sets at the planned restart before doors (runbook;
#         launched detached, E-10). Never run next to a live show.
# verify  after that restart: every set is an engine source.
set -euo pipefail
CMD="${1:-}"; SLUG="${2:-}"; shift 2 || true
[[ "$CMD" =~ ^(plan|load|verify)$ && "$SLUG" =~ ^[a-z0-9-]{1,60}$ ]] || { sed -n '2,20p' "$0"; exit 2; }
RENDERS=""; APPLY=0; DROP=""
for a in "$@"; do
  case "$a" in
    --apply) APPLY=1 ;;
    --drop-mocks) DROP="--drop-mocks" ;;
    *) [ -d "$a" ] || { echo "renders-dir $a is not a folder"; exit 2; }; RENDERS="$(cd "$a" && pwd)" ;;
  esac
done
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"; ENGINE=club66-engine; SYNC=club66-sync
BUCKET="${BUCKET:-${PROJECT}-sync-submissions}"
TOOLS="$(cd "$(dirname "$0")/../../tools" && pwd)"
WORK="$HOME/c66-sets/$SLUG"; mkdir -p "$WORK"; cd "$WORK"
# A remote script must not read the rest of this one from stdin (audit §33): give it </dev/null unless it is fed.
on()  { gcloud compute ssh "$1" --zone="$ZONE" --project="$PROJECT" --quiet --command="$2" </dev/null; }
feed() { gcloud compute ssh "$1" --zone="$ZONE" --project="$PROJECT" --quiet --command="$2"; }

rows() {   # the running order's file slots with each artist's latest received recording, as JSON
  feed "$SYNC" "sudo -u postgres psql -d club66 -At -v ON_ERROR_STOP=1 -v slug='$SLUG'" <<'SQL' > rows.json
SELECT coalesce(json_agg(x ORDER BY x.starts_at), '[]') FROM (
  SELECT s.id AS slot_id, s.source, to_char(s.starts_at AT TIME ZONE 'America/Los_Angeles', 'YYYY-MM-DD HH24:MI') AS starts_at,
         r.stage_name, r.status AS reg_status, u.id AS upload_id, u.object_name, u.filename, u.size_bytes, u.version,
         u.technical_status, u.rights_status
  FROM programme_slot s JOIN event e ON e.id = s.event_id
  LEFT JOIN event_registration r ON r.id = s.registration_id
  LEFT JOIN LATERAL (SELECT * FROM upload WHERE registration_id = r.id AND kind = 'recording' AND status = 'received'
                     ORDER BY version DESC LIMIT 1) u ON true
  WHERE e.slug = :'slug' AND s.lane = 'music' AND s.status = 'planned' AND s.source LIKE 'file:%') x;
SQL
  python3 -c 'import json,sys; json.load(open("rows.json"))' || { echo "portal query failed (rows.json)"; exit 1; }
}

case "$CMD" in
plan)
  rows
  python3 "$TOOLS/set_loader.py" plan rows.json ${RENDERS:+--renders "$RENDERS"}
  ;;
load)
  rows
  python3 "$TOOLS/set_loader.py" plan rows.json ${RENDERS:+--renders "$RENDERS"} \
    || { echo; echo "Refused: the plan is not complete. Fix the running order or the approvals, then run again."; exit 1; }
  stage="/tmp/c66-sets-$(date -u +%Y%m%dT%H%M%SZ)"
  on "$ENGINE" "mkdir -p $stage && chmod 700 $stage"
  # Stream each file to the engine and collect what storage says it must be (size, MD5).
  python3 - "$BUCKET" > expect.tsv <<'PY'
import json, subprocess, sys
for e in json.load(open("entries.json")):
    if e["origin"] == "upload":
        d = json.loads(subprocess.run(["gcloud", "storage", "objects", "describe", f"gs://{sys.argv[1]}/{e['object_name']}",
                                       "--format=json"], check=True, capture_output=True, text=True).stdout)
        size = int(d.get("size") or d.get("size_bytes") or 0)
        if size != e["size_bytes"]:
            sys.exit(f"{e['name']}: storage holds {size} bytes, the portal recorded {e['size_bytes']}")
        print("\t".join([e["name"] + e["ext"], str(size), d.get("md5_hash") or d.get("md5Hash") or "-", "upload", e["object_name"]]))
    else:
        import os
        print("\t".join([e["name"] + e["ext"], str(os.path.getsize(e["path"])), "-", "render", e["path"]]))
PY
  while IFS=$'\t' read -r file size _md5 origin from; do
    echo "streaming $file ($size bytes, $origin)"
    if [ "$origin" = upload ]; then
      gcloud storage cat "gs://$BUCKET/$from" | feed "$ENGINE" "cat > $stage/$file"
    else
      feed "$ENGINE" "cat > $stage/$file" < "$from"
    fi
  done < expect.tsv
  gcloud compute scp --zone="$ZONE" --project="$PROJECT" --quiet expect.tsv entries.json "$TOOLS/set_loader.py" "$ENGINE:$stage/"
  feed "$ENGINE" "sudo env STAGE=$stage APPLY=$APPLY DROP='$DROP' SLUG=$SLUG BY='${USER:-director}' ${SETS_TEST_ENV:-} python3 -" <<'PY'
import base64, datetime, hashlib, json, os, re, shutil, sys
stage, apply = os.environ["STAGE"], os.environ["APPLY"] == "1"
sys.path.insert(0, stage)
from set_loader import engine_args, media_path
MEDIA = os.environ.get("SETS_MEDIA") or "/var/lib/club66/media"     # overridable only for the loader's own test
entries = json.load(open(f"{stage}/entries.json"))
expect = {l.split("\t")[0]: l.rstrip("\n").split("\t") for l in open(f"{stage}/expect.tsv") if l.strip()}
bad, record = [], []
for e in entries:
    f = f"{stage}/{e['name']}{e['ext']}"
    _, size, md5, origin, src = expect[e["name"] + e["ext"]]
    h256, h5, n = hashlib.sha256(), hashlib.md5(), 0
    with open(f, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h256.update(chunk); h5.update(chunk); n += len(chunk)
    if n != int(size):
        bad.append(f"{e['name']}: {n} bytes arrived, {size} expected"); continue
    if md5 != "-" and base64.b64encode(h5.digest()).decode() != md5:
        bad.append(f"{e['name']}: MD5 differs from storage"); continue
    record.append({"name": e["name"], "file": media_path(e, MEDIA), "sha256": h256.hexdigest(), "bytes": n, "origin": origin,
                   "from": src, "artist": e["artist"], "upload_id": e.get("upload_id"), "version": e.get("version")})
    print(f"  checked {e['name']}{e['ext']}: {n} bytes, sha256 {h256.hexdigest()[:16]}…")
if bad:
    print("Refused, nothing installed:\n  " + "\n  ".join(bad)); sys.exit(1)
envf = os.environ.get("ENGINE_ENV") or "/etc/club66/engine.env"
lines = open(envf).read().splitlines()
cur = next((l.split("=", 1)[1] for l in lines if l.startswith("CLUB66_ENGINE_ARGS=")), "")
new = engine_args(cur.strip().strip('"').strip("'"), entries, os.environ.get("DROP") == "--drop-mocks", MEDIA)
print(f"\nCLUB66_ENGINE_ARGS now:  {cur or '(empty)'}\nCLUB66_ENGINE_ARGS after: {new}")
if not apply:
    print("\nDry run: nothing installed, settings unchanged. Run again with --apply."); sys.exit(0)
ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
shutil.copy2(envf, f"{envf}.pre-sets-{ts}")
os.makedirs(MEDIA, exist_ok=True)
for r, e in zip(record, entries):
    dest = r["file"]
    shutil.copyfile(f"{stage}/{e['name']}{e['ext']}", dest + ".part")
    try:
        shutil.chown(dest + ".part", "club66", "club66")
    except (LookupError, PermissionError):
        pass
    os.chmod(dest + ".part", 0o640); os.replace(dest + ".part", dest)
    if hashlib.sha256(open(dest, "rb").read()).hexdigest() != r["sha256"]:
        sys.exit(f"{dest}: SHA-256 changed during install; settings NOT changed (backup {envf}.pre-sets-{ts})")
out = [l for l in lines if not l.startswith("CLUB66_ENGINE_ARGS=")] + [f"CLUB66_ENGINE_ARGS={new}"]
st = os.stat(envf)
open(envf + ".new", "w").write("\n".join(out) + "\n")
os.chmod(envf + ".new", st.st_mode & 0o7777); os.chown(envf + ".new", st.st_uid, st.st_gid); os.replace(envf + ".new", envf)
book = f"{MEDIA}/sets.json"
doc = json.load(open(book)) if os.path.exists(book) else {"loads": []}
doc["loads"].append({"at": ts, "by": os.environ.get("BY"), "event": os.environ["SLUG"], "sets": record})
json.dump(doc, open(book, "w"), indent=1)
shutil.rmtree(stage, ignore_errors=True)
print(f"\nInstalled {len(record)} sets; settings backup {envf}.pre-sets-{ts}; record {book}.")
print("The engine reads them at its next planned restart (runbook, detached). Then: load-sets.sh verify " + os.environ["SLUG"])
PY
  [ "$APPLY" = 1 ] || on "$ENGINE" "rm -rf $stage"
  ;;
verify)
  rows
  python3 "$TOOLS/set_loader.py" plan rows.json ${RENDERS:+--renders "$RENDERS"} >/dev/null || true
  on "$ENGINE" "curl -s --max-time 5 http://127.0.0.1:8700/state" > state.json
  python3 "$TOOLS/set_loader.py" verify state.json entries.json
  ;;
esac
