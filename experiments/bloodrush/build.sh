#!/usr/bin/env bash
# Experimental player only. The stable workspace never needs a browser or Wasm linker.
set -euo pipefail
if [[ $# == 2 && $1 == --web && -n $2 ]]; then
    out=$2
    [[ $out == /* ]] || out="$(pwd -P)/$out"
    [[ ! -e $out && ! -L $out ]] || { echo "Output already exists" >&2; exit 2; }
elif [[ $# != 1 || $1 != --check ]]; then
    echo "usage: bash build.sh --web NEW_DIRECTORY | --check" >&2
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
mkdir "$work/rushpack"
cp pack/*.blood "$work/rushpack/"
compiler=$(dirname "$(readlink -f "$(command -v blood)")")
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "sound", "controller3d", "camera3d", "geometry3d", "material3d", "bloodrush", "rushpack"] }' > workspace.blood
if [[ $1 == --check ]]; then
    for package in material3d bloodrush rushpack; do
        timeout 300 blood check "$package"
        timeout 300 blood lint "$package"
        timeout 300 blood test "$package" --engine native
        timeout 300 blood test "$package" --engine native --release
        timeout 300 blood test "$package" --engine native --release --guard
    done
fi
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
timeout 300 blood build bloodrush --release --target wasm32-unknown-unknown --emit cdylib -o rush.wasm
timeout 300 blood build rushpack.main --release -o "$work/rushpack-tool"
timeout 30 "$work/rushpack-tool" "$here" "$work" "$compiler"
if [[ $1 == --web ]]; then
    mkdir -- "$out"
    cp bloodrush.html NOTICES.txt "$out/"
else
    timeout 90 node "$here/replay_test.mjs" rush.wasm
    timeout 90 node "$here/controls_test.mjs" rush.wasm
fi
