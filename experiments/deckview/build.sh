#!/usr/bin/env bash
# Assemble the experiment outside the 2D Blood workspace. No downloads.
set -euo pipefail
usage() {
    echo 'usage: bash build.sh NEW_OUTPUT_DIRECTORY | --check | --bench' >&2
    exit 2
}
[[ $# == 1 ]] || usage
case $1 in
    --check|--bench) mode=$1 ;;
    -*|'') usage ;;
    *)
        mode=build
        out=$1
        [[ $out == /* ]] || out="$(pwd -P)/$out"
        [[ ! -e "$out" && ! -L "$out" ]] || { echo 'Output already exists' >&2; exit 2; }
        ;;
esac
cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
export BLOOD_WASM_LD
BLOOD_WASM_LD=$(command -v wasm-ld)
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 210 "${queue[@]}" "$@"; }
mkdir -p "$HOME/.cache"
work=$(mktemp -d "$HOME/.cache/deckview.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
bin="$work/bin"
for package in ../../camera3d ../../geometry3d ../assets3d ../gantryart ../deckview; do
    mkdir "$work/${package##*/}"
    cp "$package/"*.blood "$work/${package##*/}/"
done
# The standalone asset package inherits the workspace pin.
sed -i '/^    toolchain: "0.0.25"$/d' "$work/assets3d/package.blood"
echo 'Workspace { toolchain: "0.0.25", members: ["camera3d", "geometry3d", "assets3d", "gantryart", "deckview"] }' > "$work/workspace.blood"
bash ../assets3d/stage.sh "$bin"
cd "$work/deckview"
if [[ $mode == --check ]]; then
    run blood check
    run blood lint
    run blood test --engine native --dev
    run blood test --engine native --release
    run blood test --engine native --release --guard
fi
run blood build deckview --release --emit cdylib --emit-header "$bin/deck.h" -o "$bin/deck.so"
run blood build deckview --release --emit cdylib --target wasm32-unknown-unknown -o "$bin/deck.wasm"
python3 -B "$here/../gantryart/pack_viewer.py" deckview "$bin"
run cc -std=c11 -O2 -Wall -Wextra -Werror -I"$bin" "$here/host.c" -L"$bin" \
    -l:deck.so -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,'$ORIGIN' -lm -o "$bin/deckview"
if [[ $mode == build ]]; then
    mkdir -- "$out"
    cp "$bin"/{deckview,deck.so,deckview.html,beacon.pack,original.pack,NOTICES.txt} "$out/"
    exit
fi
run python3 -E -B "$here/verify.py" "$bin"
export SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1
if [[ $mode == --bench ]]; then
    run python3 -E -B "$here/bench.py" "$bin"
    for name in original beacon; do
        run "$bin/deckview" --bench "$bin/$name.pack"
    done
    script=browser_bench.py
else
    script=play_test.py
fi
timeout 560 "${queue[@]}" uv run --offline --no-project --with playwright python -E -B "$here/$script" "$bin"
