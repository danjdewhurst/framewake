#!/usr/bin/env bash
# Build Longshore: the files of its level, the Linux program and one offline page.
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
    parent=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/longshore.XXXXXXXX")
    set -- "$parent/build"
fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/longshore/build.sh [--check] NEW_DIRECTORY | --regression' >&2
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
work=$(mktemp -d "$(dirname "$out")/.longshore.XXXXXXXX")
mkdir "$work"/{bin,check}
bash stage.sh "$work/src"
(
    cd "$work/src"
    if $verify; then
        run blood check --all-errors --frozen
        run blood lint --all-errors --frozen
        run blood test effects3d regions3d shoreview --engine native --frozen
        run blood test effects3d regions3d shoreview --engine native --release --frozen
    fi
    run blood build shorecli.main --release --frozen -o "$work/shoremake"
    run blood build shoreview --release --frozen --emit staticlib --emit-header "$work/longshore.h" -o "$work/longshore.a"
    # Only Wasm takes the device as imports. Linux finds it in the last link.
    sed -i '/ffi: Ffi/s/\["shore_\*"\]/["shore_*"], common: Link { ld_flags: ["--allow-undefined"] }/' experiments/longshore/view/package.blood
    run blood build shoreview --release --frozen --emit cdylib --target wasm32-unknown-unknown -o "$work/longshore.wasm"
)
"$work/shoremake" "$work/bin/level"
if $verify; then
    run cc -std=c11 -O2 -Wall -Wextra -Werror -I"$work" numbers.c "$work/longshore.a" -Wl,--unresolved-symbols=ignore-all -lm -lpthread -ldl -o "$work/numbers"
    run "$work/numbers" "$work/bin/level" > "$work/linux.sums"
    run node numbers.mjs "$work/longshore.wasm" "$work/bin/level" "$work/linux.sums"
fi
if $numbers; then exit; fi
run cc -std=c11 -O2 -Wall -Wextra -Werror -isystem ../gantry -I"$work" host.c ../../effects3d/gl.c "$work/longshore.a" \
    -l:libGL.so.1 -l:libSDL2-2.0.so.0 -lm -lpthread -ldl -o "$work/bin/longshore"
packed() { printf '"'; gzip -9nc "$1" | base64 -w 0; printf '"'; }
script() {
    printf 'const FILES={module:'; packed "$work/longshore.wasm"
    printf ',map:'; packed "$work/bin/level/map.pack"
    printf ',take:'; packed "$work/bin/level/take.pack"
    printf ',packs:['
    for ((i=0;i<96;i++)); do packed "$work/bin/level/$i.pack"; printf ','; done
    printf ']}\n'
    cat ../../effects3d/gl.mjs player.mjs "$@"
}
while IFS= read -r line; do
    case $line in
        '/* STYLE */') cat viewer.css ;;
        '/* BUNDLE */') script viewer.mjs ;;
        *) printf '%s\n' "$line" ;;
    esac
done < index.html > "$work/bin/longshore.html"
if $verify; then
    { printf '<!doctype html>\n<canvas width="640" height="360"></canvas>\n<script type="module">\n'; script check.mjs; printf '</script>\n'; } > "$work/check.html"
    SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=2 run "$work/bin/longshore" --check "$work/check" "$work/bin/level" > "$work/check/rows.jsonl"
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run "${python[@]}" verify.py "$work"
fi
mv -T -n -- "$work/bin" "$out"
[[ ! -e "$work/bin" ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/longshore.html, or run %s/longshore %s/level.\n' "$out" "$out" "$out"
