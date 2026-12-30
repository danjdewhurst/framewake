#!/usr/bin/env bash
# Experimental player only. The stable workspace never needs a browser or Wasm linker.
set -euo pipefail
if [[ $# == 2 && ( $1 == --web || $1 == --cli ) && -n $2 ]]; then
    out=$2
    [[ $out == /* ]] || out="$(pwd -P)/$out"
    [[ ! -e $out && ! -L $out ]] || { echo "Output already exists" >&2; exit 2; }
elif [[ $# != 1 || $1 != --check ]]; then
    echo "usage: bash build.sh --web NEW_DIRECTORY | --cli NEW_DIRECTORY | --check" >&2
    exit 2
fi
cd "$(dirname "$0")"
here=$(pwd -P)
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
cache=${XDG_CACHE_HOME:-$HOME/.cache}
[[ $cache == /* ]] || cache=$HOME/.cache
mkdir -p "$cache"
work=$(mktemp -d "$cache/bloodrush.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
for p in ../../engine ../../sound ../../controller3d ../../camera3d ../../geometry3d ../material3d ../bloodrush; do
    mkdir "$work/${p##*/}"
    cp "$p"/*.blood "$work/${p##*/}/"
done
mkdir "$work/trials"
cp "$here"/trials/*.blood "$work/trials/"
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "sound", "controller3d", "camera3d", "geometry3d", "material3d", "bloodrush", "trials"] }' > workspace.blood
if [[ $1 == --cli ]]; then
    timeout 300 blood build trials.main --release -o ./trials-tool
    mkdir -- "$out"
    cp ./trials-tool "$out/trials"
    exit 0
fi
if [[ $1 == --check ]]; then
    # The offline tools have separate packages and capabilities.
    mkdir viewerpack pick
    cp "$here"/tools/*.blood pick/
    cp "$here"/../viewerpack/*.blood viewerpack/
    # One workspace run covers the player, material3d and trials.
    for package in bloodrush viewerpack pick; do
        cd "$work/$package"
        timeout 300 blood check
        timeout 300 blood lint
        timeout 300 blood test --engine native
        timeout 300 blood test --engine native --release
        timeout 300 blood test --engine native --release --guard
    done
    cd "$work"
    timeout 300 blood build trials.main --release -o ./trials-tool
fi
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
timeout 300 blood build bloodrush --release --target wasm32-unknown-unknown --emit cdylib -o rush.wasm
bash "$here/../viewerpack/build.sh" bloodrush "$work"
if [[ $1 == --web ]]; then
    mkdir -- "$out"
    cp bloodrush.html NOTICES.txt "$out/"
else
    timeout 90 node "$here/replay_test.mjs" rush.wasm
    timeout 90 node "$here/controls_test.mjs" rush.wasm
    timeout 90 node "$here/tape_test.mjs" rush.wasm ./trials-tool
fi
