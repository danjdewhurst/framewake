#!/usr/bin/env bash
# Use the same Blood scene, shaders and recording in both offline hosts.
set -euo pipefail
verify=false
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/tideglass/build.sh [--check] NEW_DIRECTORY' >&2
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
run_bounded() { timeout 300 "${queue[@]}" "$@"; }
src=experiments/tideglass
work=$(mktemp -d "$(dirname "$out")/.tideglass.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work"/{bin,src}
members=
for p in engine controller3d scene3d stage3d camera3d geometry3d effects3d lighting3d \
         experiments/{skyhook,tideglass}; do
    name=${p##*/}
    mkdir "$work/src/$name"
    cp "$p"/*.blood "$work/src/$name/"
    members+="${members:+, }\"$name\""
done
echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > "$work/src/workspace.blood"
echo '{"affine":["skyhook.Runs"]}' > "$work/src/blood-lint.json"
bin="$work/bin"
build_pair() {
    local name=$1
    run_bounded blood build tideglass --release --frozen --emit staticlib \
        --emit-header "$work/$name.h" -o "$work/$name.a"
    # In Wasm only, import the device interface from the embedded WebGL driver.
    cp tideglass/package.blood "$work/native.blood"
    sed -i '/ffi: Ffi/s/\["tide_\*"\]/["tide_*"], common: Link { ld_flags: ["--allow-undefined"] }/' tideglass/package.blood
    run_bounded blood build tideglass --release --frozen --target wasm32-unknown-unknown \
        --emit cdylib -o "$work/$name.wasm"
    mv "$work/native.blood" tideglass/package.blood
}
if $verify; then cp "$src/check/device.blood" "$work/src/tideglass/"; fi
(
    cd "$work/src"
    if $verify; then
        run_bounded blood check --all-errors --frozen
        run_bounded blood lint --all-errors --frozen
        test_packages=(effects3d lighting3d skyhook tideglass)
        run_bounded blood test "${test_packages[@]}" --engine native --frozen --dev
        run_bounded blood test "${test_packages[@]}" --engine native --frozen --release
        run_bounded blood test "${test_packages[@]}" --engine native --frozen --release --guard
        build_pair device
        rm tideglass/device.blood
    fi
    build_pair tideglass
)
run_bounded cc -std=c11 -O2 -Wall -Wextra -Werror -isystem experiments/gantry -I"$work" \
    "$src/route.c" effects3d/gl.c "$work/tideglass.a" -l:libGL.so.1 -l:libSDL2-2.0.so.0 -lm -lpthread -ldl -o "$bin/route"
run_bounded bash experiments/viewerpack/build.sh tideglass "$work"
if $verify; then
    run_bounded cc -std=c11 -O2 -Wall -Wextra -Werror -isystem experiments/gantry -I"$work" \
        "$src/check/device.c" effects3d/gl.c "$work/device.a" -Wl,--wrap=fwfx_redraw \
        -l:libGL.so.1 -l:libSDL2-2.0.so.0 -lm -lpthread -ldl -o "$work/device"
    unset DISPLAY
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run_bounded "${python[@]}" "$src/verify.py" "$bin"
fi
mv -T -n -- "$bin" "$out"
[[ ! -e $bin ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/tideglass.html offline.\n' "$out"
