#!/bin/sh
set -eu
cd "$(dirname "$0")"
export BLOOD_THREADS=2 BLOOD_OFFLINE=1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
blood --version
blood check
blood lint
node --check wasm.mjs
for mode in dev release; do
    blood test --engine native "--$mode"
    blood build coordinates "--$mode" --emit cdylib -o "$work/$mode.so"
    blood build coordinates "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
python3 -B compare.py "$work"
