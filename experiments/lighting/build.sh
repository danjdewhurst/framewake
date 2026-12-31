#!/usr/bin/env bash
# Build the offline Studio tool and a fixed-size Linux replay host.
set -euo pipefail
verify=false
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/lighting/build.sh [--check] NEW_DIRECTORY' >&2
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
src=experiments/lighting
work=$(mktemp -d "$(dirname "$out")/.lighting.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work"/{bin,src}
members=
for p in engine controller3d scene3d stage3d camera3d geometry3d renderer3d effects3d lighting3d \
         experiments/{gantry,gantryart,skyhook,skyview,lighting}; do
    name=${p##*/}
    mkdir "$work/src/$name"
    cp "$p"/*.blood "$work/src/$name/"
    members+="${members:+, }\"$name\""
done
echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > "$work/src/workspace.blood"
echo '{"affine":["gantry.SceneIds","skyhook.Runs"]}' > "$work/src/blood-lint.json"
bin="$work/bin"
(
    cd "$work/src"
    if $verify; then
        run_bounded blood check --all-errors --frozen
        run_bounded blood lint --all-errors --frozen
        test_packages=(geometry3d effects3d lighting3d gantryart skyview relight)
        run_bounded blood test "${test_packages[@]}" --engine native --frozen --dev
        run_bounded blood test "${test_packages[@]}" --engine native --frozen --release
        run_bounded blood test "${test_packages[@]}" --engine native --frozen --release --guard
    fi
    run_bounded blood build relight --release --frozen --emit staticlib \
        --emit-header "$work/relight.h" -o "$work/relight.a"
    # In Wasm only, import the device interface from the embedded WebGL driver.
    sed -i '/ffi: Ffi/s/\["light_\*"\]/["light_*"], common: Link { ld_flags: ["--allow-undefined"] }/' lighting/package.blood
    run_bounded blood build relight --release --frozen --target wasm32-unknown-unknown \
        --emit cdylib -o "$work/relight.wasm"
)
run_bounded cc -std=c11 -O2 -Wall -Wextra -Werror -isystem experiments/gantry -I"$work" \
    "$src/route.c" effects3d/gl.c "$work/relight.a" -l:libGL.so.1 -l:libSDL2-2.0.so.0 -lm -lpthread -ldl -o "$bin/route"
run_bounded bash experiments/viewerpack/build.sh lighting "$work"
if $verify; then
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run_bounded "${python[@]}" "$src/verify.py" "$bin"
fi
mv -T -n -- "$bin" "$out"
[[ ! -e $bin ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/lighting.html offline.\n' "$out"
