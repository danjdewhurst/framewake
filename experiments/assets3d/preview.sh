#!/usr/bin/env bash
# Assemble the standalone preview outside the engine workspace.
set -euo pipefail
check=0
if [[ ${1:-} == --check ]]; then check=1; shift; fi
[[ $# == 1 && $1 == /* && $1 != */ ]] || { echo "usage: bash preview.sh [--check] NEW_ABSOLUTE_EXECUTABLE" >&2; exit 2; }
out=$1
[[ ! -e "$out" && ! -L "$out" ]] || { echo "Output already exists" >&2; exit 2; }
cd "$(dirname "$0")"
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
work=$(mktemp -d "$(dirname "$out")/.preview.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
for package in ../../engine ../../draw ../assets3d preview; do
    mkdir "$work/${package##*/}"
    cp "$package/"*.blood "$work/${package##*/}/"
done
# The staged asset package inherits the workspace pin.
sed -i '/^    toolchain: "0.0.25"$/d' "$work/assets3d/package.blood"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "draw", "assets3d", "preview"] }' > "$work/workspace.blood"
cd "$work/preview"
blood_cmd() { timeout 210 "${queue[@]}" blood "$@"; }
if ((check)); then
    blood_cmd check
    blood_cmd lint
    blood_cmd test --engine native --dev
    blood_cmd test --engine native --release
    blood_cmd test --engine native --release --guard
fi
blood_cmd build preview.main --release -o "$work/asset-preview"
# The private staging directory is on the destination filesystem. Never
# replace a path created while we were building.
ln -T -- "$work/asset-preview" "$out"
