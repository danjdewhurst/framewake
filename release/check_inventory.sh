#!/usr/bin/env bash
# Compare the committed package inventory with the compiler's actual 2D map.
set -euo pipefail
[[ $# == 0 ]] || { echo "usage: bash release/check_inventory.sh" >&2; exit 2; }
unset CDPATH BLOOD_OBJ_CACHE BLOOD_TEST_VM
# shellcheck source=release/paths.sh
source "$(dirname -- "$0")/paths.sh"
framewake_anchor_paths
cd -P -- "$(dirname -- "$0")/.."
export BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1 GIT_NO_LAZY_FETCH=1 GIT_NO_REPLACE_OBJECTS=1

status=$(timeout 120 git status --porcelain --untracked-files=normal)
if [[ -n $status ]]; then echo "Commit changes before testing the release workspace" >&2; exit 1; fi
commit=$(git rev-parse HEAD)
version=$(timeout 120 blood --version)
if [[ $version != 'blood 0.0.25' && $version != 'blood 0.0.25 '* ]]; then
    echo "Expected Blood 0.0.25" >&2
    exit 1
fi
work=$(mktemp -d "${TMPDIR:-/tmp}/framewake-inventory.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
export TMPDIR="$work" XDG_CACHE_HOME="$work"
timeout 120 bash release/source.sh --2d "$commit" "$work/source"
timeout 120 git ls-tree -rz --name-only "$commit" > "$work/tree"
(cd "$work/source" && timeout 120 blood map --json --limit 10000 > "$work/map")
(cd release/checks && timeout 120 blood build inventory.main --dev --frozen -o "$work/inventory")
timeout 10 "$work/inventory" "$work/tree" "$work/map"
