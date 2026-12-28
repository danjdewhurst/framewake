#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
here=$PWD
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
[[ "$(blood --version)" == 'blood 0.0.25 '* ]]
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then
    "$HOME/.local/bin/aiq" status
    queue=("$HOME/.local/bin/aiq" run --)
fi
run() { timeout 180 "${queue[@]}" "$@"; }
mkdir -p "$HOME/.cache"
work=$(mktemp -d "$HOME/.cache/physics3d.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work"/{controller3d,baseline}
cp *.blood "$work/baseline/"
cp ../../controller3d/*.blood "$work/controller3d/"
# Reuse the controller's canonical trace layout. Only visibility changes in scratch.
sed -i 's/^priv fn write_trace(/pub fn write_trace(/' "$work/controller3d/trace.blood"
echo 'Workspace { toolchain: "0.0.25", members: ["controller3d", "baseline"] }' > "$work/workspace.blood"
cd "$work/baseline"
run blood check
run blood lint
for mode in dev release; do
    run blood test --engine native "--$mode"
    run blood build baseline "--$mode" --emit cdylib -o "$work/$mode.so"
    run blood build baseline "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
run uv run --offline --no-project --with playwright python -B "$here/verify.py" "$work"
