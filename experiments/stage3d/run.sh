#!/usr/bin/env bash
# Exercise the collision stage without a game, renderer or the 2D engine.
set -euo pipefail
cd "$(dirname "$0")"
[[ "$(blood --version)" == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 180 "${queue[@]}" "$@"; }

cache=${XDG_CACHE_HOME:-$HOME/.cache}
mkdir -p "$cache"
work=$(mktemp -d "$cache/stage3d.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work"/{controller3d,scene3d,stage3d}
cp ../../controller3d/*.blood "$work/controller3d/"
# Only the world store is needed from the standalone scene benchmark.
cp ../scene3d/{world,world_tests}.blood "$work/scene3d/"
echo 'Package { name: "scene3d", deps: [], caps: [] }' > "$work/scene3d/package.blood"
cp ./*.blood "$work/stage3d/"
echo 'Workspace { toolchain: "0.0.25", members: ["controller3d", "scene3d", "stage3d"] }' > "$work/workspace.blood"
cd "$work/stage3d"
run blood check
run blood lint
run blood test --engine native --dev
run blood test --engine native --release
run blood test --engine native --release --guard
