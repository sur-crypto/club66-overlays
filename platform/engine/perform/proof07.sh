#!/bin/bash
# Usage: bash proof07.sh NEW_DIRECTORY first-clip.mp4 second-clip.mp4
set -euo pipefail
dest=${1:?new output folder required}
mkdir -- "$dest"
python3 -c "from groove import groove; import sys; sys.stdout.buffer.write(groove())" > "$dest/beat.wav"
for i in 1 2 3; do
  case "$i" in
    1) src=$2; length=137;;
    2) src=$3; length=115;;
    3) src=../assets/band/two-years-band-black.mp4; length=114;;
  esac
  ffmpeg -v error -stream_loop -1 -threads 2 -i "$src" -an -vf 'fps=24,scale=768:432:force_original_aspect_ratio=increase,crop=768:432' -frames:v "$length" -pix_fmt rgb24 -f rawvideo - >> "$dest/source.rgb"
done
args=$(python3 -c 'import json;from build import PRESETS,PATCHES;print(json.dumps(dict(PATCHES["RECEIVER"],**dict(zip("drive chroma bend syncAmt decay noiseAmt wet".split(),vars(PRESETS["RECEIVER"]).values())))))')
ffmpeg -v error -f rawvideo -s 768x432 -pix_fmt rgb24 -i "$dest/source.rgb" -vf scale=512:288 -pix_fmt rgba -f rawvideo - | node scan.cjs "$args" >"$dest/decoded.rgba"
LIBGL_ALWAYS_SOFTWARE=1 python3 check_gl.py "$dest" --receiver
ffmpeg -loglevel error -f rawvideo -s 768x432 -pixel_format rgb24 -framerate 24 \
  -i "$dest/motion.rgb" -i "$dest/beat.wav" -c:v libx264 -pix_fmt yuv420p \
  -crf 17 -threads 3 -c:a aac -b:a 128k -movflags +faststart "$dest/CLUB66_Analog_07.mp4"
