#!/usr/bin/env bash
set -euo pipefail
if [[ $# == 2 && $1 == --web && -n $2 && ! -e $2 && ! -L $2 ]]; then
    out=$(realpath -m -- "$2")
elif [[ $# != 1 || $1 != --check ]]; then
    echo 'Usage: bash build.sh --web NEW_DIRECTORY | --check' >&2
    exit 2
fi
cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
export BLOOD_WASM_LD
BLOOD_WASM_LD=$(command -v wasm-ld)
cache=${XDG_CACHE_HOME:-$HOME/.cache}
mkdir -p "$cache"
work=$(mktemp -d "$cache/studio3d.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
members=''
for package in ../../engine ../../controller3d ../../scene3d ../../stage3d ../../camera3d ../../geometry3d ../assets3d ../deckview ../gantryart ../studio3d; do
    name=${package##*/}
    mkdir "$work/$name"
    cp "$package"/*.blood "$work/$name/"
    members+="${members:+, }\"$name\""
done
# Compile Relay unchanged with the Studio authoring module and manifest.
cp ../relay/{game,player,game_tests}.blood "$work/studio3d/"
sed -i '/^    toolchain: "0.0.25"$/d' "$work/assets3d/package.blood"
printf 'Workspace { toolchain: "0.0.25", members: [%s] }\n' "$members" > "$work/workspace.blood"
cd "$work/studio3d"
if [[ $1 == --check ]]; then
    blood check
    blood lint
    blood test relay --engine native
    blood test relay --engine native --release
    blood build relay --release --emit cdylib -o "$work/studio.so"
fi
blood build relay --release --target wasm32-unknown-unknown --emit cdylib -o "$work/studio.wasm"
{
    cat "$here/../gantryart/viewer.mjs"
    for shader in vert frag; do
        printf 'const %s = `#define JUMP_SCENE\n' "$shader"
        cat "$here/../gantryart/$shader.glsl"
        echo '`'
    done
    cat "$here/common.js"
} > "$work/shared.js"
{
    cat "$here/game.html"
    echo '<script type="module">'
    echo 'const wasm="__WASM__"'
    cat "$work/shared.js" "$here/game.js"
    echo '</script>'
} > "$work/game.html"
{
    cat "$here/index.html"
    echo '<script type="module">'
    printf 'const gameTemplate="'
    base64 -w0 "$work/game.html"
    echo '"'
    printf 'const wasm="'
    base64 -w0 "$work/studio.wasm"
    echo '"'
    cat "$work/shared.js" "$here/studio.js"
    echo '</script>'
} > "$work/studio3d.html"
if [[ $1 == --web ]]; then
    compiler=$(dirname "$(readlink -f "$(command -v blood)")")
    {
        cat "$here/../../LICENSE"
        for file in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do
            printf '\n\nBlood 0.0.25 / %s\n\n' "$file"
            cat "$compiler/$file"
        done
    } > "$work/NOTICES.txt"
    mkdir -- "$out"
    cp "$work/studio3d.html" "$work/NOTICES.txt" "$out/"
else
    (cd "$here/../assets3d/importer" && blood build glb.main --release -o "$work/glb")
    for file in original visual trial; do
        "$work/glb" "$here/../assets3d/fixtures/$file.glb" "$work/$file.pack"
    done
    uv run --offline --no-project --with playwright python -EB "$here/verify.py" "$work"
fi
