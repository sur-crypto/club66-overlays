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
