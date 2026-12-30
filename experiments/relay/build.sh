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
export BLOOD_WASM_LD="$(command -v wasm-ld)"
work=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/relay.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
for package in ../../engine ../../controller3d ../../scene3d ../../stage3d ../relay; do
    mkdir "$work/${package##*/}"
    cp "$package"/*.blood "$work/${package##*/}/"
done
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "controller3d", "scene3d", "stage3d", "relay"] }' > "$work/workspace.blood"
cd "$work/relay"
if [[ $1 == --check ]]; then
    blood check
    blood lint
    blood test relay --engine native
    blood test relay --engine native --release
    blood build relay --release --emit cdylib -o "$work/relay.so"
fi
blood build relay --release --target wasm32-unknown-unknown --emit cdylib -o "$work/relay.wasm"
{
    cat "$here/index.html"
    echo '<script type="module">'
    cat "$here/scene.js"
    printf 'const wasm="'
    base64 -w0 "$work/relay.wasm"
    echo '"'
    cat "$here/player.js"
    echo '</script>'
} > "$work/relay.html"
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
    cp "$work/relay.html" "$work/NOTICES.txt" "$out/"
else
    uv run --offline --no-project --with playwright python -EB "$here/verify.py" "$work"
fi
