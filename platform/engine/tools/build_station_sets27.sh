#!/bin/bash
# Station screens for the 2027 looks (Fog, Window, Spectrum): Starting soon, Intermission and End screen, from the
# design system in engine/station/sets (sets.html through shoot.cjs and film.py), beside the standard and red files.
#   bash platform/engine/tools/build_station_sets27.sh '<edition, e.g. #024>' '<date, e.g. 22.01.2027>' [looks...]
# The words are the event's (the edition and its date), never invented: pass them from the event record.
# Each screen is one 8 s loop (two moves of two bars at 120 BPM), rendered with the film pass (weave, halation,
# falloff; no grain: it makes the 168 s files 130 MB or more and the programme's encoder spends its bitrate on it),
# BT.709 converted and tagged, a keyframe every 2 s; repeated by stream copy to 168 s, the length of the standard
# screens, and given the standard screen's own sound (the approved station voice and bed), so a look changes only the
# picture. Then: the photosensitivity check on each file, and the manifest's "looks" entries.
set -euo pipefail
NUM="${1:?edition, e.g. #024}"; DATE="${2:?date, e.g. 22.01.2027}"; shift 2
LOOKS=("$@"); [ ${#LOOKS[@]} -eq 0 ] && LOOKS=(fog window spectrum)
HERE="$(cd "$(dirname "$0")" && pwd)"; SETS="$HERE/../station/sets"; ASSETS="$HERE/../assets"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
enc() { python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1"; }
for look in "${LOOKS[@]}"; do
  case "$look" in fog) set=A;; window) set=B;; spectrum) set=C;; *) echo "unknown look $look" >&2; exit 2;; esac
  for pair in starting:starting intermission:loop end:end; do
    screen="${pair%%:*}"; base="${pair##*:}"
    node "$SETS/shoot.cjs" "set=$set&screen=$screen&num=$(enc "$NUM")&date=$(enc "$DATE")" 8 30 8 \
      | python3 "$SETS/film.py" --grain 0 --station --crf 20 --out "$WORK/$base-$look.8s.mp4"
    ffmpeg -nostdin -v error -y -stream_loop 20 -i "$WORK/$base-$look.8s.mp4" -i "$ASSETS/$base.mp4" \
      -map 0:v:0 -map 1:a:0 -c copy -t 168 -movflags +faststart "$ASSETS/$base-$look.mp4"
    echo "$base-$look.mp4 $(du -h "$ASSETS/$base-$look.mp4" | cut -f1)"
  done
done
python3 - "$ASSETS" "$NUM" "$DATE" "${LOOKS[@]}" <<'PY'
import json, sys
from pathlib import Path
assets, num, date, looks = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4:]
sys.path.insert(0, str(assets.parent))
from club66_engine import photosafe
m = json.loads((assets / "manifest.json").read_text())
for look in looks:
    files = {sid: f"{base}-{look}.mp4" for sid, base in (("station:starting", "starting"), ("station:loop", "loop"), ("station:end", "end"))}
    worst = max(photosafe.analyse(assets / f, seconds=168)["flashes_per_s"] for f in files.values())
    if worst >= 3:
        sys.exit(f"{look}: {worst} flashes a second: not added")
    m.setdefault("looks", {})[look] = {
        "source": f"engine/station/sets/sets.html via tools/build_station_sets27.sh ({num}, {date}): 8 s loops with the "
                  f"film pass, x21 by stream copy, the standard screens' sound; BT.709, tagged; photosafe max {worst:.2f} flashes/s",
        "station": files}
    print(look, "max flashes/s", worst)
(assets / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
PY
