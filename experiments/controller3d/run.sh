#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_OFFLINE=1
case "$(blood --version)" in
    'blood 0.0.25 '*) ;;
    *) echo "Expected Blood 0.0.25" >&2; exit 1 ;;
esac
queue=()
if command -v aiq >/dev/null; then queue=(aiq run --); fi
mkdir -p "$HOME/.cache"
work=$(mktemp -d "$HOME/.cache/controller3d.XXXXXXXX")
trap 'rm -rf "$work"' EXIT

"${queue[@]}" blood check
"${queue[@]}" blood lint
node --check wasm.mjs
for mode in dev release; do
    "${queue[@]}" blood test --engine native "--$mode"
    "${queue[@]}" blood build controller3d "--$mode" --emit cdylib -o "$work/$mode.so"
    "${queue[@]}" blood build controller3d "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
"${queue[@]}" python3 -B compare.py "$work"
