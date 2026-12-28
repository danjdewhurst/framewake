#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export BLOOD_THREADS=2
case "$(blood --version)" in
    'blood 0.0.25 '*) ;;
    *) echo "Expected Blood 0.0.25" >&2; exit 1 ;;
esac

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
blood check
blood lint
node --check wasm.mjs
python3 -B test_compare.py
for mode in dev release; do
    blood test --engine native "--$mode"
    blood build numerics "--$mode" --emit cdylib -o "$work/$mode.so"
    blood build numerics "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
python3 -B compare.py "$work"
