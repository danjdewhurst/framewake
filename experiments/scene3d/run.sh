#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_OFFLINE=1
case "$(blood --version)" in
    'blood 0.0.25 '*) blood --version ;;
    *) echo 'Expected Blood 0.0.25' >&2; exit 1 ;;
esac
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then
    "$HOME/.local/bin/aiq" status
    queue=("$HOME/.local/bin/aiq" run --)
fi
cache="${XDG_CACHE_HOME:-$HOME/.cache}"
mkdir -p "$cache"
work=$(mktemp -d "$cache/scene3d.XXXXXX")
trap 'rm -rf "$work"' EXIT
run() { timeout 120 "${queue[@]}" "$@"; }
run blood check
run blood lint
node --check wasm.mjs
for mode in dev release; do
    run blood test --engine native "--$mode"
    run blood build scene3d "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
    timeout 30 node wasm.mjs "$work/$mode.wasm"
done
run blood build scene3d.main --release -o "$work/bench"
run "$work/bench" > "$work/samples"
python3 -B summarize.py < "$work/samples"
