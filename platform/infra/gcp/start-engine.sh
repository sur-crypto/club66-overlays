#!/usr/bin/env bash
# Starts the CLUB66 engine with secrets from Secret Manager. Run by systemd (club66-engine.service).
# Settings come from /etc/club66/engine.env.
set -euo pipefail
set +x  # never trace: this script handles the stream key

here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=secrets.sh
source "$here/secrets.sh"

CLUB66_OPERATOR_TOKEN="$(club66_secret club66-operator-token)"
CLUB66_SRT_PASSPHRASE="$(club66_secret club66-srt-passphrase)"
key="$(club66_secret twitch-stream-key)"
[ -n "$CLUB66_OPERATOR_TOKEN" ] && [ -n "$CLUB66_SRT_PASSPHRASE" ] && [ -n "$key" ] || {
  echo "missing secret: check Secret Manager names and the VM service account's access" >&2
  exit 1
}

# Fail closed: unless explicitly turned off, Twitch receives a bandwidth test that is not broadcast.
if [ "${TWITCH_BANDWIDTH_TEST:-1}" != "0" ]; then
  key="${key}?bandwidthtest=true"
  echo "Twitch output: BANDWIDTH TEST (not public)"
else
  echo "Twitch output: LIVE (public)"
fi
CLUB66_OUTPUT="${TWITCH_SCHEME:-rtmps}://${TWITCH_INGEST:-ingest.global-contribute.live-video.net}:${TWITCH_PORT:-443}/app/${key}"
unset key
export CLUB66_OPERATOR_TOKEN CLUB66_SRT_PASSPHRASE CLUB66_OUTPUT

# A second destination (Mixcloud or YouTube) beside Twitch, only when engine.env names it. It has no private test
# mode: the engine starts it switched off, and it goes public only when an operator switches it on in Master Control.
if [ -n "${SECOND_DESTINATION:-}" ]; then
  CLUB66_OUTPUT_2="$(club66_secret "${SECOND_DESTINATION}-stream-url" 2>/dev/null || true)"
  if [ -n "$CLUB66_OUTPUT_2" ]; then
    export CLUB66_OUTPUT_2
    echo "Second destination: ${SECOND_DESTINATION} (PUBLIC once switched on in Master Control)"
  else
    unset CLUB66_OUTPUT_2
    echo "Second destination ${SECOND_DESTINATION}: secret ${SECOND_DESTINATION}-stream-url not readable; Twitch only" >&2
  fi
fi

# Speaker feed (F-13): private high-fidelity programme audio for CLUB66's own speakers, only when engine.env names a
# port and the passphrase secret is readable (set up with infra/gcp/speaker-feed.sh).
if [ -n "${SPEAKER_FEED_PORT:-}" ]; then
  CLUB66_SPEAKER_PASSPHRASE="$(club66_secret club66-speaker-passphrase 2>/dev/null || true)"
  if [ -n "$CLUB66_SPEAKER_PASSPHRASE" ]; then
    CLUB66_SPEAKER_PORT="$SPEAKER_FEED_PORT"
    export CLUB66_SPEAKER_PORT CLUB66_SPEAKER_PASSPHRASE
    echo "Speaker feed: private SRT on port ${SPEAKER_FEED_PORT}"
  else
    unset CLUB66_SPEAKER_PASSPHRASE
    echo "Speaker feed: secret club66-speaker-passphrase not readable; feed off" >&2
  fi
fi

# Per-artist codes via the Artist Sync portal, when it is set up.
if [ -n "${CLUB66_PORTAL_URL:-}" ]; then
  CLUB66_LINK_TOKEN="$(club66_secret club66-engine-link 2>/dev/null || true)"
  if [ -n "$CLUB66_LINK_TOKEN" ]; then
    export CLUB66_LINK_TOKEN CLUB66_PORTAL_URL
    echo "Artist access: per-artist codes from $CLUB66_PORTAL_URL"
  else
    unset CLUB66_PORTAL_URL CLUB66_LINK_TOKEN
    echo "Artist access: shared passphrase (portal link secret not available yet)"
  fi
fi

cd "$here/../../engine"
# shellcheck disable=SC2086  # CLUB66_ENGINE_ARGS is intentionally word-split
exec /usr/bin/python3 -m club66_engine.playout \
  --srt artist-a=9001 --srt artist-b=9002 --srt-vj vj-a=9003 --srt-vj vj-b=9004 \
  --port 8700 --preset "${X264_PRESET:-veryfast}" \
  --visuals "${CLUB66_VISUALS:-/var/lib/club66/visuals/library.json}" \
  ${CLUB66_ENGINE_ARGS:-}
