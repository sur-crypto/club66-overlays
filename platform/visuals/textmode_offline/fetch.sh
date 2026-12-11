#!/usr/bin/env bash
# Fetch the pinned upstream libraries (MIT) and verify them before use. Nothing is installed or executed.
set -euo pipefail
cd "$(dirname "$0")"
get() { # name version sha256
  curl -sSfo "$1.tgz" "https://registry.npmjs.org/$1/-/$1-$2.tgz"
  echo "$3  $1.tgz" | shasum -a 256 -c - >/dev/null || { echo "DIGEST MISMATCH: $1 $2" >&2; rm -f "$1.tgz"; exit 1; }
  tar -xzf "$1.tgz" "package/dist/$4" package/LICENSE
  cp "package/dist/$4" site/ && cp package/LICENSE "LICENSE-$1.txt" && rm -rf package "$1.tgz"
  echo "ok $1 $2"
}
get textmode.js 0.19.0 5afd49aaaff42307b2d90b8257e39e95b625410ebcd55ceb3f0d49920f2cbeba textmode.umd.js
get textmode.filters.js 1.3.1 4f6a3f715cb44d70640753837b6734acbe3a4efe27fcfd7a07f3c8622d0337ed textmode.filters.umd.js
