#!/bin/bash
# Flat posters of the 2027 looks (Director, 30 Dec): each look in 4:5 (1080x1350) and 9:16 (1080x1920), from the
# design system's poster mode (station/sets/sets.html, screen=poster), into docs/design/posters/.
#   bash platform/engine/tools/build_posters27.sh '<edition, e.g. #024>' '<date, e.g. 22.01.2027>'   (COL= as the screens)
set -euo pipefail
NUM="${1:?edition}"; DATE="${2:?date}"; COL="${COL:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"; SETS="$HERE/../station/sets"; OUT="$HERE/../../docs/design/posters"
mkdir -p "$OUT"
enc() { python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1"; }
slug=$(echo "$NUM" | tr -cd '0-9A-Za-z')
for pair in A:fog B:window C:spectrum; do
  for size in 1350:4x5 1920:9x16; do
    node "$SETS/poster.cjs" "set=${pair%%:*}&screen=poster&w=1080&h=${size%%:*}&num=$(enc "$NUM")&date=$(enc "$DATE")${COL:+&col=$COL}" \
      "$OUT/$slug-${pair##*:}-${size##*:}.png"
    echo "$slug-${pair##*:}-${size##*:}.png"
  done
done
