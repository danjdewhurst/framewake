#!/usr/bin/env bash
# Build the yard and the track for Linux and as one offline page, each with its solver.
set -euo pipefail
verify=false
alone=false
# What this run made, and removes. Nothing of these comes from outside.
parent=
work=
clean() {
    [[ -z $work ]] || rm -rf -- "$work"
    [[ -z $parent ]] || rm -rf -- "$parent"
}
trap clean EXIT
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
# Everything that needs no screen and no solver: the game, on both hosts.
if [[ ${1:-} == --regression && $# == 1 ]]; then
    verify=true
    alone=true
    mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
    parent=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/hoist.XXXXXXXX")
    set -- "$parent" "$parent/build"
fi
if [[ $# != 2 || -z $1 || $1 == -* || ! -d $1 || -z $2 || $2 == -* || -e $2 || -L $2 ]]; then
    echo 'usage: bash experiments/hoist/build.sh [--check] JOLT_CACHE NEW_DIRECTORY | --regression' >&2
    echo 'Make the cache once with: bash experiments/physics3d/jolt/prepare.sh' >&2
    exit 2
fi
cache=$(realpath -- "$1")
out=$(realpath -m -- "$2")
cd "$(dirname "$0")/../.."
[[ $(blood --version) == 'blood 0.0.25 '* ]] || { echo 'Expected Blood 0.0.25' >&2; exit 1; }
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 600 "${queue[@]}" "$@"; }
src=experiments/hoist
work=$(mktemp -d "$(dirname "$out")/.hoist.XXXXXXXX")
mkdir "$work"/{bin,src}
members=
for p in inspection clips scene3d controller3d camera3d geometry3d gltf3d gltf3d/publish rig3d rig3d/tool "$src"; do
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
        run blood test hoist --engine native --frozen
        run blood test hoist --engine native --release --frozen
    fi
    run blood build rig.main --release --frozen -o "$work/rig"
    run blood build hoist --release --frozen --emit cdylib --emit-header "$work/hst.h" -o "$work/bin/hst.so"
    run blood build hoist --release --frozen --emit cdylib --target wasm32-unknown-unknown -o "$work/hst.wasm"
)
# The person of the track is the Lamplighter.
"$work/rig" build rig3d/lamplighter.glb "$work/walker.pack" > "$work/pack.json"
if $verify; then
    run node "$src/alone.mjs" "$work/hst.wasm" "$src/recording.json" "$work/alone.trace"
    run node "$src/track.mjs" "$work/hst.wasm" "$work/walker.pack" "$src/track.json" "$work/track_alone.trace"
    run python3 -IB "$src/verify.py" --alone "$work/bin" "$work/walker.pack" "$work/alone.trace" "$work/track_alone.trace"
fi
if $alone; then exit; fi
# The solver is C++, and both hosts get it from the same sources.
(cd "$src" && run bash ../physics3d/jolt/isolate.sh "$cache" make -s -j4 -f /src/solver.mk)
cp "$cache/hoist/solver.so" "$work/bin/"
cp "$cache/hoist/solver.wasm" "$work/"
# What is in the WebAssembly of the solver: Jolt, and the run time that its compiler adds.
sdk="$cache/sdk/emscripten"
for part in "Jolt Physics 5.5.0|$cache/LICENSE" "Emscripten|$sdk/LICENSE" "musl|$sdk/system/lib/libc/musl/COPYRIGHT" "LLVM libraries|$sdk/system/lib/libcxx/LICENSE.TXT"; do
    printf '\n\n%s\n\n' "${part%%|*}"
    cat "${part#*|}"
done > "$work/solver-license.txt"
if $verify; then
    run node "$src/trace.mjs" "$work/hst.wasm" "$work/solver.wasm" "$work/wasm.trace" "$src/recording.json"
    run node "$src/track.mjs" "$work/hst.wasm" "$work/walker.pack" "$src/track.json" "$work/track.trace" "$work/solver.wasm"
    run python3 -IB "$src/verify.py" --numbers "$work/bin" "$work/walker.pack" "$work/wasm.trace" "$work/track.trace"
fi
run bash experiments/viewerpack/build.sh hoist "$work"
run cc -std=c11 -O2 -Wall -Wextra -Werror -I"$work" -I"$src" "$src/host.c" -L"$work/bin" -lm \
    -l:hst.so -l:solver.so -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,'$ORIGIN' -o "$work/bin/hoist"
cp "$work"/{hoist.html,NOTICES.txt} "$work/bin/"
if $verify; then
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run "${python[@]}" "$src/verify.py" --page "$work/bin" "$work/hst.wasm" "$work/solver.wasm" "$work/walker.pack"
    echo 'The same ticks in Node:'
    run node "$src/cost.mjs" "$work/hst.wasm" "$work/solver.wasm" "$work/walker.pack"
fi
mv -T -n -- "$work/bin" "$out"
[[ ! -e "$work/bin" ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/hoist.html, or run %s/hoist.\n' "$out" "$out"
