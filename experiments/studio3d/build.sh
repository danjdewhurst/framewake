#!/usr/bin/env bash
set -euo pipefail
if [[ $# == 2 && ( $1 == --web || $1 == --evidence ) && -n $2 && ! -e $2 && ! -L $2 ]]; then
    out=$(realpath -m -- "$2")
elif [[ $# != 1 || ( $1 != --check && $1 != --check-evidence ) ]]; then
    echo 'Usage: bash build.sh (--web | --evidence) NEW_DIRECTORY | --check | --check-evidence' >&2
    exit 2
fi
cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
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
if [[ $1 != --web ]]; then
    mkdir "$work/evidence"
    cp evidence/*.blood "$work/evidence/"
    members+=', "evidence"'
fi
printf 'Workspace { toolchain: "0.0.25", members: [%s] }\n' "$members" > "$work/workspace.blood"
if [[ $1 != --web ]]; then
    # Stable relative paths and sort order. The fingerprint identifies the
    # staged Blood inputs, excluding test files and generated build output.
    build_tool() (
        cd "$work"
        export LC_ALL=C
        fingerprint=$(find . -name '*.blood' ! -name '*_tests.blood' ! -name sources.blood -print0 |
            sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
        printf 'namespace studioevidence\nconst SOURCES: str = "%s"\n' "$fingerprint" > evidence/sources.blood
        blood build studioevidence.main --release -o "$1"
    )
    build_tool "$work/studio-evidence"
    check_evidence() {
        # Build a private second executable after all normal builds. The
        # trial jump moves one grid unit farther on the launch tick.
        sed -i 's/controller3d.Rules { grace }/controller3d.Rules { grace, jump_speed: if grace == 5 { 216060 } else { 216000 } }/' "$work/studio3d/game.blood"
        build_tool "$work/changed"
        python3 -EB "$here/evidence/check.py" "$work"
    }
fi
notices() {
    compiler=$(dirname "$(readlink -f "$(command -v blood)")")
    {
        cat "$here/../../LICENSE"
        for file in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do
            printf '\n\nBlood 0.0.25 / %s\n\n' "$file"
            cat "$compiler/$file"
        done
    } > "$work/NOTICES.txt"
}
if [[ $1 == --evidence ]]; then
    notices
    mkdir -- "$out"
    cp "$work/studio-evidence" "$work/NOTICES.txt" "$out/"
    exit 0
fi
cd "$work/studio3d"
if [[ $1 == --check || $1 == --check-evidence ]]; then
    blood check
    blood lint
    blood test relay --engine native
    blood test relay --engine native --release
    blood test studioevidence --engine native
    blood test studioevidence --engine native --release
    if [[ $1 == --check-evidence ]]; then check_evidence; exit 0; fi
    blood build relay --release --emit cdylib -o "$work/studio.so"
fi
export BLOOD_WASM_LD
BLOOD_WASM_LD=$(command -v wasm-ld)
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
    notices
    mkdir -- "$out"
    cp "$work/studio3d.html" "$work/NOTICES.txt" "$out/"
else
    (cd "$here/../assets3d/importer" && blood build glb.main --release -o "$work/glb")
    for file in original visual trial; do
        "$work/glb" "$here/../assets3d/fixtures/$file.glb" "$work/$file.pack"
    done
    uv run --offline --no-project --with playwright python -EB "$here/verify.py" "$work"
    check_evidence
fi
