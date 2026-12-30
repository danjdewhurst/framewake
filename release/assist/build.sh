#!/usr/bin/env bash
# Compile only the checked-in rule. Buffer the evidence before writing stdout.
set -euo pipefail
[[ $# == 0 || ( $# == 1 && $1 == --check ) ]] || exit 2
unset CDPATH
source "$(dirname -- "$0")/../paths.sh"
framewake_anchor_paths
cd -P -- "$(dirname -- "$0")/../.."
version=$(blood --version) || { echo "cannot read Blood version" >&2; exit 2; }
[[ $version == 'blood 0.0.25 '* || $version == 'blood 0.0.25' ]] || {
    echo "use Blood 0.0.25" >&2
    exit 2
}
export BLOOD_OFFLINE=1
scratch=$(mktemp -d "${TMPDIR:-/tmp}/firefly-assist.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
export TMPDIR="$scratch" XDG_CACHE_HOME="$scratch/cache"
work="$scratch/workspace"
mkdir "$work"
for source in engine starter/game release/assist; do
    mkdir "$work/${source##*/}"
    cp "$source"/*.blood "$work/${source##*/}/"
done
cp starter/assist.blood.example "$work/game/rule.blood"
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "game", "assist"] }' > workspace.blood
if [[ ${1-} == --check ]]; then
    timeout 180 blood check assist
    timeout 180 blood lint assist
    timeout 180 blood test assist --engine native --dev
    timeout 180 blood test assist --engine native --release
    timeout 180 blood test assist --engine native --release --guard
    exit 0
fi
timeout 180 blood build assist.main --release -o ./record >&2
timeout 10 ./record
