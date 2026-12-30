#!/usr/bin/env bash
# Build the two complete players. Keep probes and their imports out of both.
set -euo pipefail
verify=false
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo "usage: bash experiments/signal/build.sh [--check] NEW_DIRECTORY" >&2
    exit 2
fi
out=$(realpath -m -- "$1")
cd "$(dirname "$0")"
here=$PWD
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
if [[ $(blood --version) != 'blood 0.0.25 '* ]]; then
    echo 'Expected Blood 0.0.25' >&2
    exit 1
fi
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run_bounded() { timeout 300 "${queue[@]}" "$@"; }
work=$(mktemp -d "$(dirname "$out")/.signal.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work"/{bin,player}
bash stage.sh "$work/src"

compile_blood() (
    cd "$work/src"
    if $verify; then
        run_bounded blood check --frozen --all-errors
        run_bounded blood lint --frozen --all-errors
        if [[ $1 == player ]]; then
            run_bounded blood test effects3d signal --engine native --dev --frozen
            run_bounded blood test effects3d signal --engine native --release --frozen
            run_bounded blood test effects3d signal --engine native --release --guard --frozen
        fi
    fi
    local base="$work/$1/signal"
    run_bounded blood build signal --release --frozen --emit staticlib --emit-header "$base.h" -o "$base.a"
    # Only Wasm links the device as imports. Native resolves them at the
    # final link below. Blood 0.0.25 has no wasm-specific Link field.
    sed -i '/ffi: Ffi/s/\["signal_\*"\]/["signal_*"], common: Link { ld_flags: ["--allow-undefined"] }/' signal/package.blood
    run_bounded blood build signal --release --frozen --emit cdylib --target wasm32-unknown-unknown -o "$base.wasm"
)

link_linux() {
    local dir="$work/$1" source=$2 output=$3
    shift 3
    run_bounded cc -std=c11 -Wall -Wextra -Werror -O2 -isystem ../gantry -I"$dir" -I. \
        "$source" ../../effects3d/gl.c "$dir/signal.a" "$@" \
        -l:libGL.so.1 -l:libSDL2-2.0.so.0 -lm -lpthread -ldl -o "$output"
}

compile_blood player
link_linux player host.c "$work/bin/signal"
bash page.sh "$work/player/signal.wasm" > "$work/bin/signal.html"

if $verify; then
    mkdir "$work"/{check,linux}
    cp package.blood check/probe.blood "$work/src/signal/"
    sed -i '/deps: \[/a\        Dep { name: "scene3d" }, Dep { name: "renderer3d" },' "$work/src/signal/package.blood"
    compile_blood check
    flags=()
    for name in gl{Gen,Delete}{VertexArrays,Buffers,Textures,Framebuffers} \
                gl{Create,Delete}{Shader,Program} glTexImage2D glBufferData glCheckFramebufferStatus; do
        flags+=("-Wl,--wrap=$name")
    done
    link_linux check check/linux.c "$work/check/verify" "${flags[@]}"
    (
        cd "$work/linux"
        unset DISPLAY
        export SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=2
        run_bounded "$work/bin/signal" --smoke
        run_bounded "$work/check/verify" > rows.jsonl 2> device.log || { cat device.log >&2; exit 1; }
        cat device.log >&2
    )
    {
        printf '<!doctype html>\n<canvas width="640" height="360"></canvas>\n<script type="module">\nconst encoded="'
        base64 -w 0 "$work/check/signal.wasm"
        printf '"\n'
        cat ../../effects3d/gl.mjs ../gantry/bench/display_timer.mjs player.mjs check/web.mjs
        printf '</script>\n'
    } > "$work/check/verify.html"
    python=(python3 -EB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -EB)
    fi
    run_bounded "${python[@]}" "$here/check/verify.py" "$work"
fi

mv -T -n -- "$work/bin" "$out"
[[ ! -e $work/bin ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Built %s/signal and %s/signal.html\n' "$out" "$out"
