#!/usr/bin/env bash
# Station screens with the station voice (Director, 11 Dec): each 14 s screen repeated 12 times (168 s; the picture
# is stream-copied, unchanged) with a new soundtrack: the seamless 168 s bed (make_bed.py) plus the screen's line once
# per cycle, 8 s in. The voice is compressed gently (announcer audio); the whole track gets one fixed gain that puts
# its true peak at -1.5 dBTP, and the engine's leveller then treats it like any file (gain only, -1 dBTP ceiling).
#   build_voice_screens.sh <python with numpy+soundfile> <assets dir> <work dir>
set -euo pipefail
PY="$1"; A="$2"; W="$3"; HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$W"
[ -s "$W/bed.wav" ] || "$PY" "$HERE/make_bed.py" "$W/bed.wav"
for screen in starting loop end; do
  # Voice treated as announcer audio: high-pass, light compression (1.6:1; on air about -15 LUFS once the engine lifts its peaks to -1 dBTP), then mixed over the bed (-21 dB).
  ffmpeg -nostdin -v error -y -i "$W/bed.wav" -i "$HERE/ident-$screen.wav" -filter_complex \
    "[0:a]volume=-21dB[b];[1:a]aresample=48000,highpass=f=80,acompressor=threshold=-18dB:ratio=1.6:attack=10:release=150:makeup=0dB,pan=stereo|c0=c0|c1=c0,adelay=8000|8000,apad=whole_dur=168[v];[b][v]amix=inputs=2:normalize=0:duration=first[m]" \
    -map "[m]" -t 168 -c:a pcm_f32le "$W/mix-$screen.wav"
  # One fixed gain: true peak to -1.5 dBTP (the engine's leveller adds gain only up to its -1 dBTP ceiling).
  TP0=$(ffmpeg -nostdin -i "$W/mix-$screen.wav" -af ebur128=peak=true -f null - 2>&1 | awk '/True peak:/{f=1} f&&/Peak:/{print $2; exit}')
  G=$(python3 -c "print(round(-1.5-($TP0),2))")
  ffmpeg -nostdin -v error -y -i "$W/mix-$screen.wav" -af "volume=${G}dB" -c:a pcm_f32le "$W/track-$screen.wav"
  read IF TP < <(ffmpeg -nostdin -i "$W/track-$screen.wav" -af ebur128=peak=true -f null - 2>&1 | awk '/Integrated loudness:/{f=1} f&&/I:/{i=$2} /True peak:/{g=1} g&&/Peak:/{print i, $2; exit}')
  python3 -c "import sys; sys.exit(0 if float('$TP') <= -1.0 else 1)" || { echo "STOP: $screen true peak $TP dBTP > -1"; exit 1; }
  echo "$screen: ${IF} LUFS integrated, true peak ${TP} dBTP (gain ${G} dB)"
  for look in "" "-red"; do
    src="$A/$screen$look.mp4"; [ -s "$src" ] || continue
    ffmpeg -nostdin -v error -y -stream_loop 11 -i "$src" -i "$W/track-$screen.wav" -map 0:v -map 1:a -c:v copy \
      -c:a aac -b:a 128k -ar 48000 -ac 2 -t 168 -movflags +faststart "$W/$screen$look.mp4"
    echo "  $screen$look.mp4: $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$W/$screen$look.mp4") s, $(stat -c %s "$W/$screen$look.mp4") bytes"
  done
done
