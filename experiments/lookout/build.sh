#!/usr/bin/env bash
# Compile just the two games, their shared renderer and the offline viewer.
set -euo pipefail
web=false
if [[ ${1:-} == --web ]]; then web=true; shift; fi
if [[ $# -lt 1 || -z $1 || ( $web == true && $1 == --check ) ||
      ( $# != 1 && ( $# != 2 || $1 != --check ) ) ]]; then
    echo "usage: bash build.sh [--web] NEW_DIRECTORY | --check [REFERENCE_SOURCE]" >&2
    exit 2
fi
if [[ $# == 2 ]]; then reference=$(realpath -e -- "$2"); fi
if [[ $1 != --check ]]; then
    out=$(realpath -m -- "$1")
    [[ ! -e $1 && ! -L $1 ]] || { echo "Output already exists" >&2; exit 2; }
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
work=$(mktemp -d "$cache/lookout.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
bin="$work/bin"
mkdir "$bin"
workspace() {
    local src=$1 members="" p name
    shift
    for p in engine sound controller3d camera3d geometry3d scene3d stage3d \
             experiments/{gantry,gantryart,bloodrush,material3d} "$@"; do
        name=${p##*/}
        mkdir "$name"
        cp "$src/$p"/*.blood "$name/"
        members+="${members:+, }\"$name\""
    done
    echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > workspace.blood
}
cd "$work"
workspace "$here/../.." renderer3d experiments/lookout/diorama experiments/lookout \
          experiments/gantry/freightview experiments/bloodrush/foundryview
cp "$here/../gantry/blood-lint.json" .
wasm() {
    run blood build "$1" --release --emit cdylib --target wasm32-unknown-unknown -o "$bin/$2.wasm"
}
compare=()
if [[ $# == 2 ]]; then
    # Both Wasm generations run through the same production JS bridges.
    cmp "$reference/experiments/gantry/engine.mjs" "$here/../gantry/engine.mjs"
    cmp "$reference/experiments/bloodrush/bridge.mjs" "$here/../bloodrush/bridge.mjs"
    mkdir reference
    (
        cd reference
        bin=$PWD
        workspace "$reference"
        for p in gantry gantryart bloodrush; do wasm "$p" "$p"; done
    )
    compare=("$work/reference")
fi
if [[ $1 == --check ]]; then
    for package in diorama freightview foundryview lookout renderer3d; do
        run blood check "$package"
        run blood lint "$package"
        run blood test "$package" --engine native
        run blood test "$package" --engine native --release
        run blood test "$package" --engine native --release --guard
    done
    wasm gantry gantry
    wasm gantryart gantryart
    wasm bloodrush bloodrush
fi
if ! $web; then
    run blood build lookout --release --emit cdylib --emit-header "$bin/look.h" -o "$bin/look.so"
fi
wasm lookout look
run bash "$here/../viewerpack/build.sh" lookout "$bin"
if $web; then
    # Publish the exact module used by the standalone page for local embeds.
    mkdir -- "$out"
    cp "$bin"/{look.wasm,lookout.html,NOTICES.txt} "$out/"
    exit 0
fi
run cc -std=c11 -O2 -Wall -Wextra -Werror -I"$bin" "$here/host.c" -L"$bin" \
    -l:look.so -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,'$ORIGIN' -o "$bin/lookout"
if [[ $1 == --check ]]; then
    run node "$here/recordings.mjs" "$bin" "${compare[@]}"
    run node "$here/frames.mjs" "$bin" "${compare[@]}"
    run uv run --offline --no-project --with playwright python -EB "$here/verify.py" "$bin"
else
    mkdir -- "$out"
    cp "$bin"/{lookout,look.so,lookout.html,NOTICES.txt} "$out/"
fi
