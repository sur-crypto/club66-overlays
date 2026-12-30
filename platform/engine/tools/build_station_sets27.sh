#!/bin/bash
# Station screens and idents for the 2027 looks (Fog, Window, Spectrum), from the design system in engine/station/sets
# (sets.html through shoot.cjs and film.py), beside the standard and red files.
#   bash platform/engine/tools/build_station_sets27.sh '<edition, e.g. #024>' '<date, e.g. 22.01.2027>' [looks...]
#   COL=violet bash ...      the edition's colour (Fog's core, Spectrum's field): ultramarine (default), violet,
#                            magenta, orange. Never red: CLUB66 red is "red for the last sets".
# The words are the event's (the edition and its date), never invented: pass them from the event record.
#
# Screens: Starting soon, Intermission and End screen per look, and Fog's night versions (look "fog-night", ink ground,
# which the engine plays after midnight). Each is one phrase, 24 s, 12 bars at 120 BPM, with the screen's role
# (sets.html: PHRASE), rendered with the film pass (distortion and weave only while something moves, halation off the
# ink, falloff, dither; no grain: it makes the 168 s files 130 MB or more and the programme's encoder spends its bitrate
# on it), BT.709 converted and tagged, a keyframe every 2 s, and repeated by stream copy to 168 s, the length of the
# standard screens. Sound: the approved station bed alone (station/voice/make_bed.py), never the TWO YEARS voice
# ("celebrating two years" is that event's line). The bed plays at about -32 LUFS on air, as under the voice: mastered
# to -41 LUFS, it gets the engine's leveller's +9 dB maximum (loudness.MAX_GAIN).
#
# Idents: 10 s per look (8 s of motion, then 2 s held on the mark, so the engine's return never shows a restart), with
# the look's own sting (station/voice/make_sting.py), mastered to -29 LUFS (about -20 on air, under the programme).
#
# Then the photosensitivity check on every file, and the manifest's "looks" and "ident" entries.
set -euo pipefail
NUM="${1:?edition, e.g. #024}"; DATE="${2:?date, e.g. 22.01.2027}"; shift 2
LOOKS=("$@"); [ ${#LOOKS[@]} -eq 0 ] && LOOKS=(fog window spectrum)
COL="${COL:-}"
case "$COL" in ""|ultramarine|violet|magenta|orange) ;; *) echo "colour $COL is not on the spectrum" >&2; exit 2;; esac
HERE="$(cd "$(dirname "$0")" && pwd)"; SETS="$HERE/../station/sets"; VOICE="$HERE/../station/voice"; ASSETS="$HERE/../assets"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
PY="${PYTHON:-python3.12}"
enc() { python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1"; }
master() {   # master <in.wav> <LUFS> <out.m4a>
  local i0; i0=$(ffmpeg -nostdin -i "$1" -af ebur128 -f null - 2>&1 | awk '/Integrated loudness:/{f=1} f&&/I:/{print $2; exit}')
  ffmpeg -nostdin -v error -y -i "$1" -af "volume=$(python3 -c "print(round($2 - ($i0), 2))")dB" -c:a aac -b:a 128k -ar 48000 -ac 2 "$3"
}
Q="num=$(enc "$NUM")&date=$(enc "$DATE")${COL:+&col=$COL}"
# the bed, written through the shim beside this script (the one soundfile call it makes: a float WAV)
PYTHONPATH="$HERE/shim" "$PY" "$VOICE/make_bed.py" "$WORK/bed.wav"
master "$WORK/bed.wav" -41 "$WORK/bed.m4a"
screen() {   # screen <set> <look name> <extra query>
  local set="$1" name="$2" extra="$3"
  for pair in starting:starting intermission:loop end:end; do
    local scr="${pair%%:*}" base="${pair##*:}"
    node "$SETS/shoot.cjs" "set=$set&screen=$scr&$Q$extra" 24 30 6 \
      | python3 "$SETS/film.py" --grain 0 --station --crf 20 --out "$WORK/$base-$name.24s.mp4"
    ffmpeg -nostdin -v error -y -stream_loop 6 -i "$WORK/$base-$name.24s.mp4" -i "$WORK/bed.m4a" \
      -map 0:v:0 -map 1:a:0 -c copy -t 168 -movflags +faststart "$ASSETS/$base-$name.mp4"
    echo "$base-$name.mp4 $(du -h "$ASSETS/$base-$name.mp4" | cut -f1)"
  done
}
ident() {    # ident <set> <look name> <extra query>
  local set="$1" name="$2" extra="$3"
  python3 "$VOICE/make_sting.py" "$name" "$WORK/sting-$name.wav"
  master "$WORK/sting-$name.wav" -29 "$WORK/sting-$name.m4a"
  node "$SETS/shoot.cjs" "set=$set&screen=ident&$Q$extra" 10 30 6 \
    | python3 "$SETS/film.py" --grain 0 --station --crf 18 --out "$WORK/ident-$name.mp4"
  ffmpeg -nostdin -v error -y -i "$WORK/ident-$name.mp4" -i "$WORK/sting-$name.m4a" -map 0:v:0 -map 1:a:0 -c copy \
    -t 10 -movflags +faststart "$ASSETS/ident-$name.mp4"
  echo "ident-$name.mp4 $(du -h "$ASSETS/ident-$name.mp4" | cut -f1)"
}
NAMES=()
for look in "${LOOKS[@]}"; do
  case "$look" in fog) set=A;; window) set=B;; spectrum) set=C;; *) echo "unknown look $look" >&2; exit 2;; esac
  screen "$set" "$look" ""; ident "$set" "$look" ""; NAMES+=("$look")
  if [ "$look" = fog ]; then screen A fog-night "&night=1"; ident A fog-night "&night=1"; NAMES+=(fog-night); fi
done
python3 - "$ASSETS" "$NUM" "$DATE" "${COL:-ultramarine}" "${NAMES[@]}" <<'PY'
import json, sys
from pathlib import Path
assets, num, date, col, names = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
sys.path.insert(0, str(assets.parent))
from club66_engine import photosafe
import fcntl
checked = {}
for name in names:                  # the slow part first, outside the lock
    files = {sid: f"{base}-{name}.mp4" for sid, base in (("station:starting", "starting"), ("station:loop", "loop"), ("station:end", "end"))}
    worst = max(photosafe.analyse(assets / f, seconds=168)["flashes_per_s"] for f in [*files.values(), f"ident-{name}.mp4"])
    if worst >= 3:
        sys.exit(f"{name}: {worst} flashes a second: not added")
    checked[name] = (files, worst)
lock = open(assets / ".manifest.lock", "w"); fcntl.flock(lock, fcntl.LOCK_EX)   # two builds at once: one writer at a time
m = json.loads((assets / "manifest.json").read_text())                          # read fresh, under the lock
idents = m.setdefault("ident", {"label": "Ident", "seconds": 8.0, "looks": {}})
for name, (files, worst) in checked.items():
    night = " Fog after midnight: the ink ground (the engine switches to it between 00:00 and 06:00 PT)." if name == "fog-night" else ""
    m.setdefault("looks", {})[name] = {
        "source": f"engine/station/sets/sets.html via tools/build_station_sets27.sh ({num}, {date}, {col}): 24 s phrases with the "
                  f"film pass, x7 by stream copy; the station bed alone (no voice), -41 LUFS; Helvetica Bold (TeX Gyre Heros "
                  f"where Helvetica Neue is not licensed); BT.709, tagged; photosafe max {worst:.2f} flashes/s.{night}",
        "station": files}
    idents["looks"][name] = f"ident-{name}.mp4"
    print(name, "max flashes/s", worst)
idents["file"] = idents["looks"].get("fog") or next(iter(idents["looks"].values()))   # the standard: Fog's
(assets / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
PY
