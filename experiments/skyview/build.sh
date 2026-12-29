#!/usr/bin/env bash
# Build inside an empty workspace. Publish only a finished player.
set -euo pipefail
if [[ $# == 2 && ( $1 == --web || $1 == --linux ) && -n $2 ]]; then
    out=$2
    [[ $out == /* ]] || out="$(pwd -P)/$out"
    [[ ! -e "$out" && ! -L "$out" ]] || { echo "Output already exists" >&2; exit 2; }
elif [[ $# != 1 || $1 != --check ]]; then
    echo "usage: bash build.sh --web NEW_DIRECTORY | --linux NEW_DIRECTORY | --check" >&2
    exit 2
fi
cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
run() { timeout 300 "$@"; }
cache=${XDG_CACHE_HOME:-$HOME/.cache}
[[ $cache == /* ]] || cache=$HOME/.cache
mkdir -p "$cache"
work=$(mktemp -d "$cache/skyview.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
bin="$work/bin"
mkdir "$bin"
for p in ../../engine ../../controller3d ../../scene3d ../../stage3d ../../camera3d ../../geometry3d ../skyhook ../skyview; do
    mkdir "$work/${p##*/}"
    cp "$p"/*.blood "$work/${p##*/}/"
done
cp ../skyhook/blood-lint.json "$work/"
members='"engine", "controller3d", "scene3d", "stage3d", "camera3d", "geometry3d", "skyhook", "skyview"'
workspace() {
    printf 'Workspace { toolchain: "0.0.25", members: [%s] }\n' "$members" > "$work/workspace.blood"
}
publish() {
    mkdir -- "$out"
    cp "$bin/$1" "$bin/NOTICES.txt" "$out/"
}
workspace
cd "$work/skyview"
packer="$here/../gantryart/pack_viewer.py"
if [[ $1 == --linux ]]; then
    python3 -IB "$packer" skyview "$bin" --native
else
    BLOOD_WASM_LD=$(command -v wasm-ld)
    export BLOOD_WASM_LD
    run blood build skyview --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/sky.wasm"
    python3 -IB "$packer" skyview "$bin"
    if [[ $1 == --web ]]; then publish skyview.html; exit 0; fi
    run blood build skyview --release --emit cdylib -o "$bin/sky.so"
fi

members+=', "skyport"'
workspace
mkdir "$work/skyport"
cd "$work/skyport"
cp "$here"/native/*.blood "$here/native/device.c" "$bin/sky_assets.h" .
cp "$here"/../gantry/{platform,scene_gl,hud_gl}.h .
# Blood's Link.libs accepts library names. Use local GNU linker scripts
# for the runtime sonames so SDK headers and system symlinks are optional.
mkdir native
printf 'INPUT ( libSDL2-2.0.so.0 )\n' > native/libSDL2.so
printf 'INPUT ( libGL.so.1 )\n' > native/libGL.so
run blood build --release -o "$bin/skyhook-player"
if [[ $1 == --linux ]]; then publish skyhook-player; exit 0; fi

run blood check
run blood lint
run blood test --engine native --dev
run blood test --engine native --release
run blood test --engine native --release --guard
(
    unset DISPLAY
    export SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1
    run "$bin/skyhook-player" --smoke
    cp "$here/native/probe.c" .
    cc -std=c11 -fPIC -Wall -Wextra -Werror -fsyntax-only device.c probe.c
    sed -i 's/"device.c"/"probe.c"/' package.blood
    run blood build --release -o "$bin/probe"
    mkdir "$work/shots"
    cd "$work/shots"
    timeout 30 "$bin/probe"
    for image in undo restored sample; do cmp miss.ppm "$image.ppm"; done
    for image in resumed cancel delayed; do cmp paused.ppm "$image.ppm"; done
    cmp released.ppm minimized.ppm
    for image in paused practice; do
        if cmp -s released.ppm "$image.ppm"; then echo "Wrong input before minimize" >&2; exit 1; fi
    done
    for image in grace lift dock rider practice; do
        test -s "$image.ppm"
        if cmp -s miss.ppm "$image.ppm"; then echo "Missing change in $image" >&2; exit 1; fi
    done
    for image in reset small help; do test -s "$image.ppm"; done
)
for proof in verify_player verify_viewer; do
    input=$bin
    if [[ $proof == verify_viewer ]]; then input="$bin/skyview.html"; fi
    run uv run --offline --no-project --with playwright python -EB "$here/$proof.py" "$input"
done
