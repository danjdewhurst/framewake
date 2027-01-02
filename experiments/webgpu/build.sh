#!/usr/bin/env bash
# Build one offline page that draws the same frames with WebGL 2 and WebGPU.
set -euo pipefail
verify=false
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/webgpu/build.sh [--check] NEW_DIRECTORY' >&2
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
src=experiments/webgpu
work=$(mktemp -d "$(dirname "$out")/.webgpu.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work"/{bin,src}
members=
for p in engine controller3d scene3d stage3d camera3d geometry3d effects3d lighting3d \
         experiments/{gantry,gantryart,skyhook,skyview,lighting,webgpu}; do
    name=${p##*/}
    mkdir "$work/src/$name"
    cp "$p"/*.blood "$work/src/$name/"
    members+="${members:+, }\"$name\""
done
echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > "$work/src/workspace.blood"
echo '{"affine":["gantry.SceneIds","skyhook.Runs"]}' > "$work/src/blood-lint.json"
(
    cd "$work/src"
    if $verify; then
        run_bounded blood check --all-errors --frozen
        run_bounded blood lint --all-errors --frozen
        run_bounded blood test twin --engine native --frozen --dev
        run_bounded blood test twin --engine native --frozen --release
    fi
    # Import the device interface from the driver that the page picks.
    sed -i '/ffi: Ffi/s/\["twin_\*"\]/["twin_*"], common: Link { ld_flags: ["--allow-undefined"] }/' webgpu/package.blood
    run_bounded blood build twin --release --frozen --target wasm32-unknown-unknown \
        --emit cdylib -o "$work/twin.wasm"
)
run_bounded bash experiments/viewerpack/build.sh webgpu "$work"
if $verify; then
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    timeout 1200 "${queue[@]}" "${python[@]}" "$src/verify.py" "$work/bin"
fi
mv -T -n -- "$work/bin" "$out"
[[ ! -e $work/bin ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/webgpu.html offline.\n' "$out"
