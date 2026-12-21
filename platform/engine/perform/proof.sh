#!/bin/bash
# Run from platform/engine/perform with a fresh private output folder.
set -eu
dest=${1:?Supply a new output directory}
mkdir -- "$dest"
python3 -c "from groove import groove; import sys; sys.stdout.buffer.write(groove())" > "$dest/beat.wav"
for pair in band/two-years-band-black:92 visuals/clips/c66-lattice:91 visuals/clips/c66-spiral:92 band/two-years-band-black:91; do
  ffmpeg -v error -threads 2 -i "../assets/${pair%:*}.mp4" -vf fps=24,scale=768:432 \
    -frames:v "${pair#*:}" -pix_fmt rgb24 -f rawvideo - >> "$dest/source.rgb"
done
node sequence.cjs > "$dest/sequence.json"
LIBGL_ALWAYS_SOFTWARE=1 python3 check_gl.py "$dest" --perform
ffmpeg -loglevel error -f rawvideo -s 768x432 -pixel_format rgb24 -framerate 24 \
  -i "$dest/motion.rgb" -i "$dest/beat.wav" -c:v libx264 -pix_fmt yuv420p \
  -crf 16 -threads 3 -c:a aac -b:a 128k -movflags +faststart "$dest/CLUB66_Analog_06.mp4"
