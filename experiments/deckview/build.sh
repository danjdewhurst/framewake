#!/usr/bin/env bash
# Assemble the experiment outside the 2D Blood workspace. No downloads.
set -euo pipefail
if [[ $# != 1 || ( $1 != --check && $1 != --bench ) ]]; then
    echo 'usage: bash build.sh --check | --bench' >&2
    exit 2
fi
mode=$1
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
mkdir "$bin"
for package in assets3d gantryart deckview; do
    mkdir "$work/$package"
    cp "../$package/"*.blood "$work/$package/"
done
# The two standalone packages inherit the workspace pin when built together.
sed -i '/^    toolchain: "0.0.25"$/d' "$work"/{assets3d,gantryart}/package.blood
echo 'Workspace { toolchain: "0.0.25", members: ["assets3d", "gantryart", "deckview"] }' > "$work/workspace.blood"
cp ../assets3d/fixtures/{*.glb,grid.png} "$bin/"
for name in original visual trial beacon; do
    python3 -B ../assets3d/convert.py "$bin/$name.glb" "$bin/$name.pack"
done
(cd "$bin" && sha256sum -c "$here/../assets3d/fixtures/SHA256SUMS")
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
run python3 -B "$here/verify.py" "$bin"
if [[ $mode == --bench ]]; then
    run python3 -B "$here/bench.py" "$bin"
fi
