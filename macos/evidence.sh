#!/usr/bin/env bash
# Write what a run of the same recordings gives. Do it on two systems and compare the folders with diff -r.
# usage: bash macos/evidence.sh TOOLS NEW_FOLDER [RECORDING...]
set -euo pipefail
[[ $# -ge 2 ]] || { echo "usage: bash macos/evidence.sh TOOLS NEW_FOLDER [RECORDING...]" >&2; exit 2; }
tools=$1 out=$2
shift 2
mkdir "$out"
"$tools/wake" demo > "$out/demo.json"
for file in "$out/demo.json" "$@"; do
    name=$(basename "$file" .json)
    # The archive has the whole world at each boundary.
    "$tools/wake" archive "$file" > "$out/$name.timeline"
    "$tools/wake" observe "$file" > "$out/$name.observe.json"
    "$tools/wake" audio "$file" > "$out/$name.wav"
done
"$tools/wake" set "$out/demo.json" jump_speed 5 > "$out/lower.json"
"$tools/wake" compare-all "$out/demo.json" "$out/lower.json" > "$out/lower.compare.json"
for boundary in 0 100 200 341; do "$tools/wake" frame "$out/demo.json" $boundary > "$out/demo-$boundary.png"; done
"$tools/firefly-headless" --demo > "$out/firefly.json"
"$tools/firefly-headless" > "$out/firefly.txt"
