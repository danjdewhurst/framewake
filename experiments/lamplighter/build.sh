#!/usr/bin/env bash
# Build the street for Linux and as one offline page. Blender is not needed.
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
# Everything that needs no screen: the importer, and both hosts tick by tick.
if [[ ${1:-} == --regression && $# == 1 ]]; then
    verify=true
    numbers=true
    mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
    parent=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/lamplighter.XXXXXXXX")
    set -- "$parent/build"
fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/lamplighter/build.sh [--check] NEW_DIRECTORY | --regression' >&2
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
src=experiments/lamplighter
work=$(mktemp -d "$(dirname "$out")/.lamplighter.XXXXXXXX")
mkdir "$work"/{bin,src}
members=
for p in inspection clips scene3d camera3d geometry3d gltf3d gltf3d/publish rig3d rig3d/tool rig3d/probe "$src"; do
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
        run blood build rigprobe.main --release --frozen -o "$work/probe"
    fi
    run blood build rig.main --release --frozen -o "$work/bin/rig"
    run blood build lamplighter --release --frozen --emit cdylib --emit-header "$work/lamp.h" -o "$work/bin/lamp.so"
    run blood build lamplighter --release --frozen --emit cdylib --target wasm32-unknown-unknown -o "$work/lamp.wasm"
)
"$work/bin/rig" build rig3d/lamplighter.glb "$work/bin/lamplighter.fwc" > "$work/pack.json"
if $verify; then
    run python3 -IB rig3d/verify.py "$work/bin/rig" "$work/probe"
    run node "$src/trace.mjs" "$work/lamp.wasm" "$work/bin/lamplighter.fwc" "$work/wasm.trace" "$work/pack.json" "$work/bin/rig" rig3d/lamplighter.glb
    run python3 -IB "$src/verify.py" "$work/bin" "$work/wasm.trace" --numbers
fi
if $numbers; then exit; fi
# The page and the window hold the same bytes of the same pack.
cp "$work/bin/lamplighter.fwc" "$work/walker.pack"
run bash experiments/viewerpack/build.sh lamplighter "$work"
run cc -std=c11 -O2 -Wall -Wextra -Werror -I"$work" "$src/host.c" -L"$work/bin" \
    -l:lamp.so -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,'$ORIGIN' -o "$work/bin/lamplighter"
cp "$work"/{lamplighter.html,NOTICES.txt} "$work/bin/"
if $verify; then
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run "${python[@]}" "$src/verify.py" "$work/bin"
fi
mv -T -n -- "$work/bin" "$out"
[[ ! -e "$work/bin" ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/lamplighter.html, or run %s/lamplighter.\n' "$out" "$out"
