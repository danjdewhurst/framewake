#!/bin/bash
set -euo pipefail
unset CDPATH
# shellcheck source=release/paths.sh
source "$(dirname -- "$0")/../paths.sh"
framewake_anchor_paths
cd -P -- "$(dirname -- "$0")"
export BLOOD_OFFLINE=1
work=$(mktemp -d "${TMPDIR:-/tmp}/framewake-archive.XXXXXXXX")
work=$(cd "$work" && pwd -P)
trap 'rm -rf -- "$work"' EXIT
timeout 180 blood build releasepack.main --release --frozen -o "$work/releasepack"
(cd ../checks && timeout 180 blood build packcheck.main --dev --frozen -o "$work/packcheck")
(cd "$work" && PATH='' ./packcheck)
