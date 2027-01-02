#!/usr/bin/env bash
# Build the quay for Linux and as one offline page. Blender is not needed.
set -euo pipefail
verify=false
numbers=false
# What this run made, and removes. Nothing of these comes from outside.
parent=
work=
clean() {
    [[ -z $work ]] || rm -rf -- "$work"
    [[ -z $parent ]] || rm -rf -- "$parent"
}
trap clean EXIT
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
# Everything that needs no screen: the sockets, and both hosts tick by tick.
if [[ ${1:-} == --regression && $# == 1 ]]; then
    verify=true
    numbers=true
    mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
    parent=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/porters.XXXXXXXX")
    set -- "$parent/build"
fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/porters/build.sh [--check] NEW_DIRECTORY | --regression' >&2
    exit 2
fi
out=$(realpath -m -- "$1")
cd "$(dirname "$0")/../.."
[[ $(blood --version) == 'blood 0.0.25 '* ]] || { echo 'Expected Blood 0.0.25' >&2; exit 1; }
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 300 "${queue[@]}" "$@"; }
src=experiments/porters
work=$(mktemp -d "$(dirname "$out")/.porters.XXXXXXXX")
mkdir "$work"/{bin,src}
members=
for p in inspection clips scene3d camera3d geometry3d gltf3d gltf3d/publish rig3d rig3d/tool "$src"; do
    mkdir -p "$work/src/$p"
    cp "$p"/*.blood "$work/src/$p/"
    members+="${members:+, }\"$p\""
done
echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > "$work/src/workspace.blood"
(
    cd "$work/src"
    if $verify; then
        run blood check --all-errors --frozen
        run blood lint --all-errors --frozen
        run blood test rig3d --engine native --frozen
        run blood test rig3d --engine native --release --frozen
    fi
    run blood build rig.main --release --frozen -o "$work/bin/rig"
    run blood build porters --release --frozen --emit cdylib --emit-header "$work/por.h" -o "$work/bin/por.so"
    run blood build porters --release --frozen --emit cdylib --target wasm32-unknown-unknown -o "$work/por.wasm"
)
"$work/bin/rig" build rig3d/lamplighter.glb "$work/bin/lamplighter.fwc" > "$work/first.report"
# The ferryman has the clips of the lamplighter.
"$work/bin/rig" fit rig3d/lamplighter.glb rig3d/ferryman.glb rig3d/ferryman.json "$work/bin/ferryman.fwc" > "$work/second.report"
cp "$src"/*.json "$work/bin/"
if $verify; then
    run node "$src/trace.mjs" "$work/por.wasm" "$work/bin" "$work/wasm.trace" rig3d
    run python3 -IB "$src/verify.py" "$work/bin" "$work/wasm.trace" --numbers
fi
if $numbers; then exit; fi
# The page and the window hold the same bytes of all five files.
cp "$work/bin/lamplighter.fwc" "$work/first.pack"
cp "$work/bin/ferryman.fwc" "$work/second.pack"
cp "$src/lamplighter.sockets.json" "$work/sockets1.pack"
cp "$src/ferryman.sockets.json" "$work/sockets2.pack"
cp "$src/wares.json" "$work/items.pack"
run bash experiments/viewerpack/build.sh porters "$work"
run cc -std=c11 -O2 -Wall -Wextra -Werror -I"$work" "$src/host.c" -L"$work/bin" \
    -l:por.so -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,'$ORIGIN' -o "$work/bin/porters"
cp "$work"/{porters.html,NOTICES.txt} "$work/bin/"
if $verify; then
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run "${python[@]}" "$src/verify.py" "$work/bin"
fi
mv -T -n -- "$work/bin" "$out"
[[ ! -e "$work/bin" ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/porters.html, or run %s/porters.\n' "$out" "$out"
