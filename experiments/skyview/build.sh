#!/usr/bin/env bash
# Build inside an empty workspace. Publish only a finished offline viewer.
set -euo pipefail
if [[ $# == 2 && $1 == --web && -n $2 ]]; then
    out=$2
    [[ $out == /* ]] || out="$(pwd -P)/$out"
    [[ ! -e "$out" && ! -L "$out" ]] || { echo "Output already exists" >&2; exit 2; }
elif [[ $# != 1 || $1 != --check ]]; then
    echo "usage: bash build.sh --web NEW_DIRECTORY | --check" >&2
    exit 2
fi
cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 300 "${queue[@]}" "$@"; }
cache=${XDG_CACHE_HOME:-$HOME/.cache}
[[ $cache == /* ]] || cache=$HOME/.cache
mkdir -p "$cache"
work=$(mktemp -d "$cache/skyview.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
bin="$work/bin"
mkdir "$bin"
for p in ../../engine ../../controller3d ../../scene3d ../../stage3d ../../camera3d ../../geometry3d ../skyhook ../skyview; do
    mkdir "$work/${p##*/}"
    cp "$p"/*.blood "$work/${p##*/}/"
done
cp ../skyhook/blood-lint.json "$work/"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "controller3d", "scene3d", "stage3d", "camera3d", "geometry3d", "skyhook", "skyview"] }' > "$work/workspace.blood"
cd "$work/skyview"
if [[ $1 == --check ]]; then
    run blood check
    run blood lint
    run blood test --engine native --dev
    run blood test --engine native --release
    run blood test --engine native --release --guard
fi
run blood build skyview --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/sky.wasm"
python3 -IB "$here/../gantryart/pack_viewer.py" skyview "$bin"
if [[ $1 == --web ]]; then
    mkdir -- "$out"
    cp "$bin"/{skyview.html,NOTICES.txt} "$out/"
    exit 0
fi
run blood build skyview --release --emit cdylib -o "$bin/sky.so"
for proof in verify_player verify_viewer; do
    input=$bin
    if [[ $proof == verify_viewer ]]; then input="$bin/skyview.html"; fi
    run uv run --offline --no-project --with playwright python -EB "$here/$proof.py" "$input"
done
