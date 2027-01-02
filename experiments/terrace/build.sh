#!/usr/bin/env bash
# Build the garden for Linux and as one offline page.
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
# Everything that needs no screen: the library, and both hosts tick by tick.
if [[ ${1:-} == --regression && $# == 1 ]]; then
    verify=true
    numbers=true
    mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
    parent=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/terrace.XXXXXXXX")
    set -- "$parent/build"
fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/terrace/build.sh [--check] NEW_DIRECTORY | --regression' >&2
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
src=experiments/terrace
work=$(mktemp -d "$(dirname "$out")/.terrace.XXXXXXXX")
mkdir "$work"/{bin,src}
members=
for p in controller3d walk3d camera3d geometry3d "$src"; do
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
        for p in walk3d terrace; do
            run blood test "$p" --engine native --frozen
            run blood test "$p" --engine native --release --frozen
        done
    fi
    run blood build terrace --release --frozen --emit cdylib --emit-header "$work/ter.h" -o "$work/bin/ter.so"
    run blood build terrace --release --frozen --emit cdylib --target wasm32-unknown-unknown -o "$work/ter.wasm"
)
if $verify; then
    run node "$src/trace.mjs" "$work/ter.wasm" "$work/wasm.trace"
    run python3 -IB "$src/verify.py" "$work/bin" "$work/wasm.trace" --numbers
fi
if $numbers; then exit; fi
run bash experiments/viewerpack/build.sh terrace "$work"
run cc -std=c11 -O2 -Wall -Wextra -Werror -I"$work" "$src/host.c" -L"$work/bin" \
    -l:ter.so -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,'$ORIGIN' -o "$work/bin/terrace"
cp "$work"/{terrace.html,NOTICES.txt} "$work/bin/"
if $verify; then
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run "${python[@]}" "$src/verify.py" "$work/bin"
fi
mv -T -n -- "$work/bin" "$out"
[[ ! -e "$work/bin" ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/terrace.html, or run %s/terrace.\n' "$out" "$out"
