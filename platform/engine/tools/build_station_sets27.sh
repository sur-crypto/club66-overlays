#!/bin/bash
# Station screens for the 2027 looks (Fog, Window, Spectrum): Starting soon, Intermission and End screen, from the
# design system in engine/station/sets (sets.html through shoot.cjs and film.py), beside the standard and red files.
#   bash platform/engine/tools/build_station_sets27.sh '<edition, e.g. #024>' '<date, e.g. 22.01.2027>' [looks...]
# The words are the event's (the edition and its date), never invented: pass them from the event record.
# Each screen is one phrase: 24 s, 12 bars at 120 BPM, with the screen's role (sets.html: PHRASE). It is rendered with
# the film pass (distortion and weave only while something moves, halation off the ink, falloff, dither; no grain: it
# makes the 168 s files 130 MB or more and the programme's encoder spends its bitrate on it), BT.709 converted and
# tagged, a keyframe every 2 s, and repeated by stream copy to 168 s, the length of the standard screens.
# Sound: the approved station bed alone (station/voice/make_bed.py), never the TWO YEARS voice ("celebrating two
# years" is that event's line; a voice for another edition needs its own approved lines). The bed plays at about
# -32 LUFS on air, as under the voice: mastered to -41 LUFS, it gets the engine's leveller's +9 dB maximum
# (loudness.MAX_GAIN). Then: the photosensitivity check on each file, and the manifest's "looks" entries.
set -euo pipefail
NUM="${1:?edition, e.g. #024}"; DATE="${2:?date, e.g. 22.01.2027}"; shift 2
LOOKS=("$@"); [ ${#LOOKS[@]} -eq 0 ] && LOOKS=(fog window spectrum)
HERE="$(cd "$(dirname "$0")" && pwd)"; SETS="$HERE/../station/sets"; ASSETS="$HERE/../assets"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
PY="${PYTHON:-python3.12}"
# the bed, written through the shim beside this script (the one soundfile call it makes: a float WAV)
PYTHONPATH="$HERE/shim" "$PY" "$HERE/../station/voice/make_bed.py" "$WORK/bed.wav"
I0=$(ffmpeg -nostdin -i "$WORK/bed.wav" -af ebur128 -f null - 2>&1 | awk '/Integrated loudness:/{f=1} f&&/I:/{print $2; exit}')
ffmpeg -nostdin -v error -y -i "$WORK/bed.wav" -af "volume=$(python3 -c "print(round(-41 - ($I0), 2))")dB" -c:a aac -b:a 128k -ar 48000 -ac 2 "$WORK/bed.m4a"
echo "bed: $I0 LUFS made, mastered to -41 LUFS" 
enc() { python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1"; }
for look in "${LOOKS[@]}"; do
  case "$look" in fog) set=A;; window) set=B;; spectrum) set=C;; *) echo "unknown look $look" >&2; exit 2;; esac
  for pair in starting:starting intermission:loop end:end; do
    screen="${pair%%:*}"; base="${pair##*:}"
    node "$SETS/shoot.cjs" "set=$set&screen=$screen&num=$(enc "$NUM")&date=$(enc "$DATE")" 24 30 6 \
      | python3 "$SETS/film.py" --grain 0 --station --crf 20 --out "$WORK/$base-$look.24s.mp4"
    ffmpeg -nostdin -v error -y -stream_loop 6 -i "$WORK/$base-$look.24s.mp4" -i "$WORK/bed.m4a" \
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
        "source": f"engine/station/sets/sets.html via tools/build_station_sets27.sh ({num}, {date}): 24 s phrases with the "
                  f"film pass, x7 by stream copy; the station bed alone (no voice), -41 LUFS; BT.709, tagged; "
                  f"photosafe max {worst:.2f} flashes/s",
        "station": files}
    print(look, "max flashes/s", worst)
(assets / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
PY
