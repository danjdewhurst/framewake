#!/usr/bin/env bash
# Build the offline jump tools outside the engine's 2D workspace.
set -euo pipefail
if [[ $# == 2 && $1 == --headless && -n $2 ]]; then
    mode=build
    out=$2
    [[ $out == /* ]] || out="$(pwd -P)/$out"
    [[ ! -e "$out" && ! -L "$out" ]] || { echo "Output already exists" >&2; exit 2; }
elif [[ $# == 1 && $1 == --check ]]; then
    mode=check
else
    echo "usage: bash build.sh --headless NEW_OUTPUT_DIRECTORY | --check" >&2
    exit 2
fi

cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 210 "${queue[@]}" "$@"; }
mkdir -p "$HOME/.cache"
work=$(mktemp -d "$HOME/.cache/deckjump.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
bin="$work/bin"
mkdir "$bin"
for package in ../../engine ../controller3d ../gantry ../gantry/headless ../assets3d ../deckjump cli; do
    mkdir "$work/${package##*/}"
    cp "$package"/*.blood "$work/${package##*/}/"
done
# As in Gantry, import the scene store without its standalone benchmark.
mkdir "$work/scene3d"
cp ../scene3d/{world,world_tests}.blood "$work/scene3d/"
echo 'Package { name: "scene3d", deps: [], caps: [] }' > "$work/scene3d/package.blood"
sed -i '/^    toolchain: "0.0.25"$/d' "$work/assets3d/package.blood"
cp ../gantry/blood-lint.json "$work/"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "controller3d", "scene3d", "gantry", "headless", "assets3d", "deckjump", "cli"] }' > "$work/workspace.blood"

cp ../assets3d/fixtures/{*.glb,grid.png} "$bin/"
for name in original visual trial beacon; do
    python3 -B ../assets3d/convert.py "$bin/$name.glb" "$bin/$name.pack"
done
(cd "$bin" && sha256sum -c "$here/../assets3d/fixtures/SHA256SUMS")
(cd "$work/headless" && run blood build yardcli.main --release -o "$bin/yardcli")
(cd "$work/cli" && run blood build deckcli.main --release -o "$bin/deckcli")
if [[ $mode == build ]]; then
    mkdir -- "$out"
    cp "$bin"/{yardcli,deckcli,*.pack} "$out/"
    exit 0
fi

# The test ABI verifies native recordings and every seek on both targets.
cp proof/verify.blood "$work/deckjump/"
cd "$work/deckjump"
sed -i '/^    caps: /a\    ffi: Ffi { symbols: ["jump_*"] }' package.blood
run blood check
run blood lint
run blood test --engine native --dev
run blood test --engine native --release
run blood test --engine native --release --guard
run blood build deckjump --release --emit cdylib -o "$bin/jump.so"
export BLOOD_WASM_LD
BLOOD_WASM_LD=$(command -v wasm-ld)
run blood build deckjump --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/jump.wasm"
cd "$here"
run python3 -EB proof/check.py "$bin"
run node proof/verify.mjs "$bin"
