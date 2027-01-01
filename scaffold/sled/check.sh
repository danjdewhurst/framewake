#!/usr/bin/env bash
# Follow the generated guide in a fresh project, then open its game in a
# Studio page built from this checkout. The page contains no Sled code.
# usage: check.sh [NEW_DIRECTORY_TO_KEEP_THE_RESULTS]
set -euo pipefail
unset CDPATH
keep=${1-}
if [[ $keep ]]; then mkdir -- "$keep"; keep=$(cd -- "$keep" && pwd -P); fi
cd -P -- "$(dirname -- "$0")/../.."
repo=$PWD
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
work=$(cd "$work" && pwd -P)
export BLOOD_OFFLINE=1
unset BLOOD_WASM_LD
blood run scaffoldbuild.main --release -- --2d "$work/framewake"
cd "$work"
env -i PATH= ./framewake new "my sled" --template studio > /dev/null
cd "my sled"
blood check
blood lint
blood test --engine native --release

# Run every shell block in README.md, in order. The suite must report the
# saved failure, so that one command has to exit 1.
awk '/^```/ {inside = $0 == "```sh"; next} inside' README.md |
    sed 's|^target/wake suite run .*|status=0; & \|\| status=$?; test "$status" -eq 1|' > "$work/guide.sh"
grep -q 'test "$status" -eq 1' "$work/guide.sh"
bash -euo pipefail "$work/guide.sh" > "$work/guide.log"
grep -Fx "Verified boundaries 0–65 of sled" "$work/guide.log"

# The project and its exports keep working without the compiler.
cd target
env -i PATH= ./wake studio inspect slick.fwtrial 16 > inspect.json
env -i PATH= ./wake studio export slick.fwtrial 16 evidence > evidence.json
(cd check && env -i PATH= ./play --trace) > trace.jsonl
./parcel export game.fwkit window window.tar
mkdir window
tar -xf window.tar -C window
if [[ -e /usr/lib/x86_64-linux-gnu/libSDL2-2.0.so.0 ]]; then
    (cd window && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ./play --smoke)
else
    echo "SDL2 is not installed. Skipped the window player."
fi
./parcel build ../presets.json page direct.html 2> direct.log && { echo "Built outside the project" >&2; exit 1; }
(cd .. && target/parcel build presets.json page target/direct.html)
cmp sled.html direct.html

# Refuse another project's files by name. Keep the output directory empty.
cd "$repo"
blood build wake.main --release -o "$work/wake"
"$work/wake" studio record mote "$work/mote.fwrn" > /dev/null
refuse() {
    if "$@" > "$work/out" 2> "$work/error"; then echo "Accepted another game" >&2; exit 1; fi
    cat "$work/out" "$work/error" | grep -q "This file belongs to game"
}
refuse "$work/my sled/target/wake" studio inspect "$work/mote.fwrn"
refuse "$work/wake" studio inspect "$work/my sled/target/demo.fwrn"

# One suite can hold cases for several games. This game's tool runs its own
# case and lists the other one as missing.
"$work/wake" suite save "$work/mote.fwrn" "$work/mote.fwcase"
mkdir "$work/mixed"
cp "$work/mote.fwcase" "$work/my sled/target/cases/slick.fwcase" "$work/mixed"
status=0
"$work/my sled/target/wake" suite run "$work/mixed" "$work/my sled/target/mixed" > /dev/null || status=$?
test "$status" -eq 1
cp "$work/mote.fwcase" "$work/my sled/target"

export BLOOD_WASM_LD="${BLOOD_WASM_LD-$(command -v wasm-ld)}"
mkdir -p target
blood build studio --target wasm32-unknown-unknown --emit cdylib --release -o target/studio.wasm
blood run webexport.main -- studio
results="$work/my sled/target"
node scaffold/sled/studio_test.mjs target/framewake.html "$results"
status=0
node tools/suite.mjs "$results/cases" "$work/wasm-report" "$results/sled.wasm" > /dev/null || status=$?
test "$status" -eq 1
diff -r "$results/report" "$work/wasm-report"
if [[ $keep ]]; then cp -R "$results/." "$keep"; fi
echo "The generated project works in the terminal, in Studio and as an export."
