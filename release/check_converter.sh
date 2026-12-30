#!/bin/bash
# Exercise the native GLB commands against an extracted converter kit.
set -euo pipefail
if [[ $# != 1 || ! -d $1/fixtures ]]; then
    echo 'usage: bash release/check_converter.sh PATH_TO_KIT' >&2
    exit 2
fi
unset CDPATH
# shellcheck source=release/paths.sh
source "$(dirname -- "$0")/paths.sh"
framewake_anchor_paths
kit=$(realpath -e -- "$1")
cd -P -- "$(dirname -- "$0")/.."
export BLOOD_OFFLINE=1
tracer=$(type -P strace) || { echo 'GLB publication tests require strace' >&2; exit 1; }
work=$(mktemp -d "${TMPDIR:-/tmp}/converter.XXXXXXXX")
work=$(cd -- "$work" && pwd -P)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/case"
cp -R -- "$kit/fixtures" "$work/case/"
ln -s "$(realpath "$tracer")" "$work/strace"
(cd experiments/assets3d/importer && timeout 180 blood build glb.main --release --frozen -o "$work/glb")
(cd release/checks && timeout 180 blood build glbcheck.main --dev --frozen -o "$work/glbcheck")
cd "$work/case"
env -i PATH= TMPDIR=. ../glbcheck
