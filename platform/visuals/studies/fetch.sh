#!/usr/bin/env bash
# The pinned ISF renderer (interactive-shader-format 2.8.1, ISC), the same tarball and digest as ../isf_offline.
set -euo pipefail
cd "$(dirname "$0")"
curl -sSfo isf.tgz https://registry.npmjs.org/interactive-shader-format/-/interactive-shader-format-2.8.1.tgz
echo "b9b465afe2a4dbe64edcbc70f5da846e7fd64735b44cc0a95fc7011ddab8e3d8  isf.tgz" | shasum -a 256 -c - >/dev/null || { echo "DIGEST MISMATCH" >&2; exit 1; }
tar -xzf isf.tgz package/dist/build.js && mv package/dist/build.js site/isf.js && rm -rf package isf.tgz
echo "ok site/isf.js"
