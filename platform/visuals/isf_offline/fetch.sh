#!/usr/bin/env bash
# Pinned ISF renderer (interactive-shader-format 2.8.1, ISC) and the VIDVOX ISF-Files shaders Marcus inspected
# (commit 395072d, MIT; git blob IDs verified). Nothing installed or executed here.
set -euo pipefail
cd "$(dirname "$0")"
curl -sSfo isf.tgz https://registry.npmjs.org/interactive-shader-format/-/interactive-shader-format-2.8.1.tgz
echo "b9b465afe2a4dbe64edcbc70f5da846e7fd64735b44cc0a95fc7011ddab8e3d8  isf.tgz" | shasum -a 256 -c - >/dev/null || { echo "DIGEST MISMATCH" >&2; exit 1; }
tar -xzf isf.tgz package/dist/build.js && mv package/dist/build.js site/isf.js && rm -rf package isf.tgz
C=395072d48b3ce7351ccb20a5fda54470591324df
while IFS='|' read -r name blob; do
  url="https://raw.githubusercontent.com/Vidvox/ISF-Files/$C/$( [ "$name" = LICENSE ] && echo LICENSE || echo "ISF/${name// /%20}")"
  out="site/$name"; [ "$name" = LICENSE ] && out=LICENSE-ISF-Files.txt
  curl -sSfo "$out" "$url"
  [ "$(git hash-object "$out")" = "$blob" ] || { echo "BLOB MISMATCH: $name" >&2; rm -f "$out"; exit 1; }
  echo "ok $name"
done <<'LIST'
LICENSE|ab602974d200aa6849e6ad8220951ef9a78d9f08
Chromatic Aberration.fs|56368a0faa8ce4a96998667dc1811cc32240e675
Circular Feedback Mask.fs|baab2494ea7d86defbb0e26ba7b2d0948b0ad4f5
Channel Slide.fs|a26fac7257c37bbab2a401445a7e7eb6cc21e476
LIST
# Candidates for the studies' FX looks (28 Dec): same pinned commit, blob IDs recorded, NOT yet inspected or admitted
# (Marcus to inspect; Sophia rules). Fetched only with CANDIDATES=1. Bloom and Glow need their companion .vs files.
if [ "${CANDIDATES:-}" = 1 ]; then
while IFS='|' read -r name blob; do
  out="site/$name"
  curl -sSfo "$out" "https://raw.githubusercontent.com/Vidvox/ISF-Files/$C/ISF/${name// /%20}"
  [ "$(git hash-object "$out")" = "$blob" ] || { echo "BLOB MISMATCH: $name" >&2; rm -f "$out"; exit 1; }
  echo "ok (candidate) $name"
done <<'LIST'
Bloom.fs|7b6a87104bee88e2047f2fa9432d29d65072fa03
Bloom.vs|3c9a24ee79163011392eb93e68e85576dad15019
Glow.fs|272455bf5a495dd969d0cec9c74b846f5558b3c9
Glow.vs|cd97f0c144e83825f2a1dc1968f262a3e503bc7e
Mirror.fs|cb83d2fced800a1aab8e6b5f5793d5c350ef9b52
Bump Distortion.fs|88a3815010417001db513ff52cd0fdbccfa4a532
Chroma Zoom.fs|0f846db9b7f31d8df801673e98a1a3c78fe66353
LIST
fi
