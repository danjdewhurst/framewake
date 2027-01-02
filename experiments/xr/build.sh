#!/usr/bin/env bash
# Build the offline page and the headless replay tool.
set -euo pipefail
verify=false
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/xr/build.sh [--check] NEW_DIRECTORY' >&2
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
src=experiments/xr
work=$(mktemp -d "$(dirname "$out")/.xr.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work"/{bin,src}
for p in engine camera3d geometry3d "$src"; do
    mkdir "$work/src/${p##*/}"
    cp "$p"/*.blood "$work/src/${p##*/}/"
done
mkdir "$work/src/xrreplay"
cp "$src"/replay/*.blood "$work/src/xrreplay/"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "camera3d", "geometry3d", "xr", "xrreplay"] }' > "$work/src/workspace.blood"
(
    cd "$work/src"
    if $verify; then
        run_bounded blood check --all-errors --frozen
        run_bounded blood lint --all-errors --frozen
        run_bounded blood test xr --engine native --frozen --dev
        run_bounded blood test xr --engine native --frozen --release
    fi
    run_bounded blood build xr --release --frozen --target wasm32-unknown-unknown --emit cdylib -o "$work/xr.wasm"
    run_bounded blood build xrreplay.main --release --frozen -o "$work/bin/xrreplay"
)
run_bounded bash experiments/viewerpack/build.sh xr "$work"
if $verify; then
    python=(python3 -IB)
    if ! python3 -IB -c 'import PIL, playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright --with pillow python -IB)
    fi
    timeout 600 "${queue[@]}" "${python[@]}" "$src/verify.py" "$work/bin"
fi
mv -T -n -- "$work/bin" "$out"
[[ ! -e $work/bin ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/xr.html offline.\n' "$out"
