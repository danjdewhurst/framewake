#!/usr/bin/env bash
# Build Setpiece: the studio page, the Linux player and both example projects.
set -euo pipefail
verify=false
tests=false
parent=
work=
clean() {
    [[ -z $work ]] || rm -rf -- "$work"
    [[ -z $parent ]] || rm -rf -- "$parent"
}
trap clean EXIT
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
# What needs no screen: the tests, and every call of the Wasm module without a device.
if [[ ${1:-} == --regression && $# == 1 ]]; then
    tests=true
    mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
    parent=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/setpiece.XXXXXXXX")
    set -- "$parent/build"
fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/setpiece/build.sh [--check] NEW_DIRECTORY | --regression' >&2
    exit 2
fi
out=$(realpath -m -- "$1")
cd "$(dirname "$0")"
[[ $(blood --version) == 'blood 0.0.25 '* ]] || { echo 'Expected Blood 0.0.25' >&2; exit 1; }
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 300 "${queue[@]}" "$@"; }
work=$(mktemp -d "$(dirname "$out")/.setpiece.XXXXXXXX")
mkdir "$work"/{bin,check}
bash stage.sh "$work/src"
(
    cd "$work/src"
    if $verify || $tests; then
        run blood check --all-errors --frozen
        run blood lint --all-errors --frozen
        run blood test layout3d causeway swift setpiece --engine native --frozen
        run blood test layout3d causeway swift setpiece --engine native --release --frozen
    fi
    run blood build setpiece --release --frozen --emit staticlib --emit-header "$work/setpiece.h" -o "$work/setpiece.a"
    # Only Wasm takes the device as imports. Linux finds it in the last link.
    sed -i '/ffi: Ffi/s/\["piece_\*"\]/["piece_*"], common: Link { ld_flags: ["--allow-undefined"] }/' experiments/setpiece/view/package.blood
    run blood build setpiece --release --frozen --emit cdylib --target wasm32-unknown-unknown -o "$work/setpiece.wasm"
)
packed() { gzip -9nc "$1" | base64 -w 0; }
fill() { # PAGE STYLE SCRIPT...
    local page=$1 style=$2 line
    shift 2
    while IFS= read -r line; do
        case $line in
            '/* STYLE */') cat "$style" ;;
            '/* BUNDLE */')
                printf 'const MODULE="%s"\n' "$(packed "$work/setpiece.wasm")"
                if [[ -e $work/game.html ]]; then printf 'const PLAYER="%s"\n' "$(packed "$work/game.html")"; fi
                cat ../../effects3d/gl.mjs wasm.mjs play.mjs "$@" ;;
            *) printf '%s\n' "$line" ;;
        esac
    done < "$page"
}
fill game.html /dev/null game.mjs > "$work/player"
mv "$work/player" "$work/game.html"
fill index.html studio.css studio.mjs > "$work/bin/setpiece.html"
run cc -std=c11 -O2 -Wall -Wextra -Werror -isystem ../gantry -I"$work" host.c ../../effects3d/gl.c "$work/setpiece.a" \
    -l:libGL.so.1 -l:libSDL2-2.0.so.0 -lm -lpthread -ldl -o "$work/bin/setpiece"
"$work/bin/setpiece" --example causeway "$work/bin/causeway.scene3d.json"
"$work/bin/setpiece" --example swift "$work/bin/swift.scene3d.json"
if $tests; then
    cat ../../effects3d/gl.mjs wasm.mjs rules.mjs > "$work/rules.mjs"
    run "$work/bin/setpiece" --play "$work/bin/causeway.scene3d.json" > "$work/causeway.run"
    run "$work/bin/setpiece" --play "$work/bin/swift.scene3d.json" > "$work/swift.run"
    run node "$work/rules.mjs" "$work"
    exit
fi
if $verify; then
    { printf '<!doctype html>\n<canvas width="640" height="400"></canvas>\n<script type="module">\n'; fill <(printf '/* BUNDLE */\n') /dev/null check.mjs; printf '</script>\n'; } > "$work/check.html"
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run "${python[@]}" verify.py "$work"
fi
mv -T -n -- "$work/bin" "$out"
[[ ! -e "$work/bin" ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/setpiece.html, or run %s/setpiece %s/causeway.scene3d.json.\n' "$out" "$out" "$out"
