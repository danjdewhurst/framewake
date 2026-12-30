#!/usr/bin/env bash
# Keep this renderer probe outside the release workspace.
set -euo pipefail
shots=()
if [[ $# == 1 && -n $1 && ! -e $1 && ! -L $1 ]]; then
    shots=("$(realpath -m -- "$1")")
elif (( $# )); then
    echo 'Usage: bash experiments/doorway/run.sh [NEW_CAPTURE_DIRECTORY]' >&2
    exit 2
fi
cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]] || { echo 'Expected Blood 0.0.25' >&2; exit 1; }
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD="${BLOOD_WASM_LD:-$(command -v wasm-ld)}"
export BLOOD_WASM_LD
queue=()
if [[ -x $HOME/.local/bin/aiq ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run_probe() { timeout 180 "${queue[@]}" "$@"; }
cache=${XDG_CACHE_HOME:-$HOME/.cache}
[[ $cache == /* ]] || cache=$HOME/.cache
mkdir -p "$cache"
work=$(mktemp -d "$cache/doorway.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
for p in ../../camera3d ../../controller3d ../../geometry3d ../doorway; do
    mkdir "$work/${p##*/}"
    cp "$p"/*.blood "$work/${p##*/}/"
done
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["camera3d", "controller3d", "geometry3d", "doorway"] }' > workspace.blood
run_probe blood check doorway
run_probe blood lint doorway
run_probe blood test doorway --engine native --dev
run_probe blood test doorway --engine native --release
run_probe blood test doorway --engine native --release --guard
run_probe blood build doorway --release --emit cdylib -o "$work/door.so"
run_probe blood build doorway --release --emit cdylib --target wasm32-unknown-unknown -o "$work/door.wasm"
run_probe cc -std=c11 -O2 -Wall -Wextra -Werror -shared -fPIC "$here/device.c" \
    -l:libSDL2-2.0.so.0 -l:libGL.so.1 -o "$work/device.so"
unset DISPLAY
export SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1
run_probe uv run --offline --no-project --with playwright python -EB "$here/verify.py" "$work" "${shots[@]}"
