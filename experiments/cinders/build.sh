#!/usr/bin/env bash
# Build Cinders for Linux and as one offline page.
set -euo pipefail
verify=false
numbers=false
parent=
work=
clean() {
    [[ -z $work ]] || rm -rf -- "$work"
    [[ -z $parent ]] || rm -rf -- "$parent"
}
trap clean EXIT
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
# What needs no screen: the tests, and the numbers of both builds.
if [[ ${1:-} == --regression && $# == 1 ]]; then
    verify=true
    numbers=true
    mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
    parent=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/cinders.XXXXXXXX")
    set -- "$parent/build"
fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/cinders/build.sh [--check] NEW_DIRECTORY | --regression' >&2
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
work=$(mktemp -d "$(dirname "$out")/.cinders.XXXXXXXX")
mkdir "$work"/{bin,check}
bash stage.sh "$work/src"
(
    cd "$work/src"
    if $verify; then
        run blood check --all-errors --frozen
        run blood lint --all-errors --frozen
        run blood test births particles3d particledraw cinders --engine native --frozen
        run blood test births particles3d particledraw cinders --engine native --release --frozen
    fi
    run blood build cinders --release --frozen --emit staticlib --emit-header "$work/cinders.h" -o "$work/cinders.a"
    # Only Wasm takes the device as imports. Linux finds it in the last link.
    sed -i '/ffi: Ffi/s/\["cinders_\*"\]/["cinders_*"], common: Link { ld_flags: ["--allow-undefined"] }/' experiments/cinders/package.blood
    run blood build cinders --release --frozen --emit cdylib --target wasm32-unknown-unknown -o "$work/cinders.wasm"
)
if $verify; then
    run cc -std=c11 -O2 -Wall -Wextra -Werror -I"$work" numbers.c "$work/cinders.a" -Wl,--unresolved-symbols=ignore-all -lm -lpthread -ldl -o "$work/numbers"
    run "$work/numbers" > "$work/linux.sums"
fi
if $numbers; then
    run node numbers.mjs "$work/cinders.wasm" "$work/linux.sums"
    exit
fi
run cc -std=c11 -O2 -Wall -Wextra -Werror -isystem ../gantry -I"$work" host.c ../../effects3d/gl.c "$work/cinders.a" \
    -l:libGL.so.1 -l:libSDL2-2.0.so.0 -lm -lpthread -ldl -o "$work/bin/cinders"
script() {
    printf 'const encoded="'
    base64 -w 0 "$work/cinders.wasm"
    printf '"\n'
    cat ../../effects3d/gl.mjs player.mjs "$@"
}
while IFS= read -r line; do
    case $line in
        '/* STYLE */') cat viewer.css ;;
        '/* BUNDLE */') script viewer.mjs ;;
        *) printf '%s\n' "$line" ;;
    esac
done < index.html > "$work/bin/cinders.html"
if $verify; then
    { printf '<!doctype html>\n<canvas width="640" height="360"></canvas>\n<script type="module">\n'; script check.mjs; printf '</script>\n'; } > "$work/check.html"
    SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=2 run "$work/bin/cinders" --check "$work/check" > "$work/check/rows.jsonl"
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run "${python[@]}" verify.py "$work"
fi
mv -T -n -- "$work/bin" "$out"
[[ ! -e "$work/bin" ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/cinders.html, or run %s/cinders.\n' "$out" "$out"
