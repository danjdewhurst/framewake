#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 1 || -z $1 || -e $1 || -L $1 ]]; then
    echo "usage: bash experiments/mesh3d/build.sh NEW_DIRECTORY" >&2
    exit 2
fi
out=$(realpath -m -- "$1")
cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 300 "${queue[@]}" "$@"; }

mkdir -p "$HOME/.cache"
work=$(mktemp -d "$HOME/.cache/framewake-mesh.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/bin"
for p in ../../engine ../../controller3d ../../scene3d ../../stage3d ../../camera3d ../../geometry3d \
         ../gantry ../gantryart ../skyhook ../skyview ../mesh3d; do
    mkdir "$work/${p##*/}"
    cp "$p"/*.blood "$work/${p##*/}/"
done
cp adapters/gantry.blood "$work/gantry/mesh_snapshot.blood"
cp adapters/gantryart.blood "$work/gantryart/mesh_frame.blood"
cat > "$work/workspace.blood" <<'WORKSPACE'
Workspace {
    toolchain: "0.0.25"
    members: ["engine", "controller3d", "scene3d", "stage3d", "camera3d", "geometry3d",
              "gantry", "gantryart", "skyhook", "skyview", "mesh3d"]
}
WORKSPACE
echo '{"affine":["gantry.SceneIds","skyhook.Runs"]}' > "$work/blood-lint.json"
cd "$work/mesh3d"
bin=$work/bin
run blood check
run blood lint
run blood test geometry3d mesh3d --engine native --dev
run blood test geometry3d mesh3d --engine native --release
run blood test geometry3d mesh3d --engine native --release --guard
run blood build mesh3d --release --emit cdylib --emit-header "$work/mesh.h" -o "$bin/mesh.so"
run blood build mesh3d --release --target wasm32-unknown-unknown --emit cdylib -o "$work/mesh.wasm"
cd "$here"
python3 -IB pack.py "$work"
cc -std=c11 -Wall -Wextra -Werror -O2 -I"$work" -I../gantry native.c -L"$bin" -l:mesh.so \
    -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,\$ORIGIN -o "$bin/meshes"
mkdir -- "$out"
cp "$bin"/{meshes,mesh.so,meshes.html} "$out/"
