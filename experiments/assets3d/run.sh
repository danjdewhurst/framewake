#!/usr/bin/env bash
# Run from this directory with a prepared private cache. No downloads.
set -euo pipefail
cd "$(dirname "$0")"
: "${D:?Set D to your absolute scratch directory}"
[[ "$D" == /* && -d "$D" ]]
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then
    "$HOME/.local/bin/aiq" status
    queue=("$HOME/.local/bin/aiq" run --)
fi
run() { timeout 120 "${queue[@]}" "$@"; }
if [[ $# == 1 && $1 == --regenerate ]]; then
    work=$(mktemp -d "$D/authoring.XXXXXXXX")
    run env -u DISPLAY HOME="$work" XDG_CONFIG_HOME="$work/config" XDG_CACHE_HOME="$work/cache" \
        taskset -c "${CPUS:-0,1}" "$D/author/bin/python" -I -B export.py "$work/generated"
    for file in fixtures/*.glb fixtures/grid.png; do
        cmp "$file" "$work/generated/${file##*/}"
    done
    echo "All four GLBs and grid.png match. Generated copies are in $work/generated"
    exit
elif [[ $# != 0 ]]; then
    echo "usage: bash run.sh [--regenerate]" >&2
    exit 2
fi
[[ -x "$D/venv/bin/python" ]]
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_OFFLINE=1 BLOOD_WASM_LD
BLOOD_WASM_LD=$(command -v wasm-ld)
out="$D/out"
mkdir -p "$out"
run python3 test_convert.py
(cd importer
 run blood check
 run blood lint
 run blood test --engine native --dev
 run blood test --engine native --release
 run blood test --engine native --release --guard
 run blood build glb.main --release -o "$out/glb")
run python3 test_importer.py "$out/glb"
cp fixtures/*.glb fixtures/grid.png "$out/"
for stem in original visual trial beacon; do
    "$out/glb" "$out/$stem.glb" "$out/$stem.pack"
done
sums="$PWD/fixtures/SHA256SUMS"
(cd "$out" && sha256sum -c "$sums")
for dir in . probe; do
    (cd "$dir"
     run blood check
     run blood lint
     run blood test --engine native --dev
     run blood test --engine native --release
     run blood test --engine native --release --guard)
done
(cd probe && time run blood build glbprobe --release --emit cdylib -o "$out/probe.so")
time run blood build assets3d --release --emit cdylib -o "$out/view.so"
time run blood build assets3d --release --emit cdylib --target wasm32-unknown-unknown -o "$out/view.wasm"
run python3 verify.py "$out"
(
    staging=$(mktemp -d "$out/.preview-test.XXXXXXXX")
    trap 'rm -rf "$staging"' EXIT
    bash preview.sh --check "$staging/preview"
    mv -fT -- "$staging/preview" "$out/preview"
)
run python3 test_preview.py "$out"
run "$out/preview" offline "$out"
(
    export VIEWERPACK_DB="$D/viewerpack-db"
    bash viewer.sh --bundle "$out"
    # Use valid inputs so it is the protected output that stops publication.
    locked=$(mktemp -d "$D/page-test.XXXXXXXX")
    trap 'rm -rf "$locked"' EXIT
    cp "$out/"{view.wasm,original.pack,visual.pack} "$locked/"
    printf 'keep' > "$locked/deck.html"
    chmod 0444 "$locked/deck.html"
    if bash viewer.sh --bundle "$locked" 2>"$locked/reason"; then exit 1; fi
    grep -F 'Cannot write ' "$locked/reason"
    [[ $(cat "$locked/deck.html") == keep && $(stat -c %a "$locked/deck.html") == 444 ]]
)
modes=(blood convert validate replace)
if [[ -f "$D/cgltf.h" ]]; then
    echo "e378a21c084bf1f288bb799de827bb26906efb024255f1ecf1705ea13f11c6ec  $D/cgltf.h" | sha256sum -c -
    time run cc -std=c11 -O2 -fPIC -shared -I"$D" probe/cgltf.c -o "$out/cgltf.so" -lm
    modes+=(cgltf)
fi
for mode in "${modes[@]}"; do
    run python3 bench.py "$out" "$mode"
done
for mode in convert validate replace; do
    run python3 bench.py "$out" "$mode" beacon
done
wc -c "$out"/{original.glb,original.pack,beacon.glb,beacon.pack,view.so,view.wasm,deck.html}
run env -u DISPLAY "$D/venv/bin/python" browser.py "$out"
