#!/usr/bin/env bash
# No Blender or optional codecs are needed to run the shipped example.
set -euo pipefail
verify=false
if [[ ${1:-} == --check ]]; then verify=true; shift; fi
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo 'usage: bash experiments/glasshouse/build.sh [--check] NEW_DIRECTORY' >&2
    exit 2
fi
out=$(realpath -m -- "$1")
cd "$(dirname "$0")/../.."
[[ $(blood --version) == 'blood 0.0.25 '* ]] || { echo 'Expected Blood 0.0.25' >&2; exit 1; }
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run_bounded() { timeout 300 "${queue[@]}" "$@"; }
src=experiments/glasshouse
work=$(mktemp -d "$(dirname "$out")/.glasshouse.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work"/{bin,src}
# Isolate the graphics example and apply the Wasm linker option to its
# staged manifest only. The converter itself has no graphics dependency.
members=
for p in engine draw camera3d geometry3d renderer3d scene3d inspection effects3d \
         gltf3d gltf3d/publish scenery3d scenery3d/tool scenery3d/probe "$src"; do
    mkdir -p "$work/src/$p"
    cp "$p"/*.blood "$work/src/$p/"
    members+="${members:+, }\"$p\""
done
echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > "$work/src/workspace.blood"
bin="$work/bin"
(
    cd "$work/src"
    if $verify; then
        run_bounded blood check --all-errors --frozen
        run_bounded blood lint --all-errors --frozen
        run_bounded blood build glasshouse.main --release --frozen -o "$work/probe"
    fi
    run_bounded blood build scenery.main --release --frozen -o "$bin/scenery"
    run_bounded blood build garden --release --frozen --emit staticlib --emit-header "$work/garden.h" -o "$work/garden.a"
    sed -i '/ffi: Ffi/s/\["garden_\*"\]/["garden_*"], common: Link { ld_flags: ["--allow-undefined"] }/' "$src/package.blood"
    run_bounded blood build garden --release --frozen --emit cdylib --target wasm32-unknown-unknown -o "$work/garden.wasm"
)
run_bounded cc -std=c11 -O2 -Wall -Wextra -Werror -isystem experiments/gantry -I"$work" \
    "$src/route.c" effects3d/gl.c "$work/garden.a" -l:libGL.so.1 -l:libSDL2-2.0.so.0 -lm -lpthread -ldl -o "$bin/route"
run_bounded "$bin/scenery" build scenery3d/glasshouse.glb "$bin/garden.fws" zlib mips
"$bin/scenery" inspect "$bin/garden.fws" > "$work/scene.json"
variants=()
if $verify; then
    run_bounded python3 -IB scenery3d/verify.py "$bin/scenery" "$work/probe"
    run_bounded "$bin/scenery" build scenery3d/glasshouse.glb "$bin/raw.fws" raw mips
    variants+=(--check)
fi
run_bounded bash experiments/viewerpack/build.sh glasshouse "$work" "${variants[@]}"
if $verify; then
    python=(python3 -IB)
    if ! python3 -IB -c 'import playwright.sync_api' 2>/dev/null; then
        python=(uv run --offline --no-project --with playwright python -IB)
    fi
    run_bounded "${python[@]}" "$src/verify.py" "$bin"
fi
mv -T -n -- "$bin" "$out"
[[ ! -e $bin ]] || { echo 'Output already exists' >&2; exit 1; }
printf 'Open %s/garden.html offline.\n' "$out"
