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
BLOOD_WASM_LD="${BLOOD_WASM_LD:-$(command -v wasm-ld)}"
export BLOOD_WASM_LD
# Only the comparison build needs the probe exports and the test courses.
mkdir "$work/src"
cp ../../controller3d/*.blood "$work/src/"
mv "$work/src/fixtures_tests.blood" "$work/src/fixtures.blood"
cp package.blood probe.blood probe_tests.blood "$work/src/"
here=$PWD
node --check wasm.mjs
cd "$work/src"
"${queue[@]}" blood check
"${queue[@]}" blood lint
for mode in dev release; do
    "${queue[@]}" blood test --engine native "--$mode"
    "${queue[@]}" blood build controller3d "--$mode" --emit cdylib -o "$work/$mode.so"
    "${queue[@]}" blood build controller3d "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
cd "$here"
"${queue[@]}" python3 -B compare.py "$work"
