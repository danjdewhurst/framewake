#!/usr/bin/env bash
# A small read-only scene and its production spatial queries, runnable offline.
set -euo pipefail
check=false
if [[ ${1:-} == --check ]]; then check=true; shift; fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo "usage: bash experiments/clearance/build.sh [--check] NEW_DIRECTORY" >&2
    exit 2
fi
out=$(realpath -m -- "$1")
cd "$(dirname "$0")/../.."
root=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]] || { echo "Expected Blood 0.0.25" >&2; exit 1; }
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 240 "${queue[@]}" "$@"; }
work=$(mktemp -d "$(dirname "$out")/.clearance.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work"/{src,bin,site}
for package in camera3d geometry3d controller3d experiments/clearance; do
    mkdir "$work/src/${package##*/}"
    cp "$package"/*.blood "$work/src/${package##*/}/"
done
echo 'Workspace { toolchain: "0.0.25", members: ["camera3d","geometry3d","controller3d","clearance"] }' > "$work/src/workspace.blood"
(
    cd "$work/src"
    if $check; then
        run blood check --all-errors
        run blood lint --all-errors
        for package in controller3d clearance; do
            run blood test "$package" --engine native
            run blood test "$package" --engine native --release
            run blood test "$package" --engine native --release --guard
        done
        run blood build clearance --release --emit cdylib -o "$work/bin/yard.so"
    fi
    run blood build clearance --release --emit cdylib --target wasm32-unknown-unknown -o "$work/bin/yard.wasm"
)
run bash experiments/viewerpack/build.sh clearance "$work/bin"
if $check; then
    unset DISPLAY
    run uv run --offline --no-project --with playwright python -IB "$root/experiments/clearance/check.py" "$work/bin"
fi
cp "$work/bin"/{clearance.html,NOTICES.txt} "$work/site/"
mv -T -n -- "$work/site" "$out"
[[ ! -e $work/site ]] || { echo "Output already exists" >&2; exit 1; }
printf 'Open %s/clearance.html offline.\n' "$out"
