#!/usr/bin/env bash
# Called by the offline builders with their private staging directory.
set -euo pipefail
app=$1
out=$2
shift 2
cd "$(dirname "$0")"
compiler=$(dirname "$(readlink -f "$(command -v blood)")")
timeout 300 blood build viewerpack.main --release --db "${VIEWERPACK_DB:-$out/viewerpack-db}" -o "$out/viewerpack-tool"
timeout 30 "$out/viewerpack-tool" "$app" "$PWD/../$app" "$out" "$compiler" "$@"
