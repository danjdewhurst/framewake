#!/usr/bin/env bash
# Build to a fresh directory. Do not alter a site's copies or Studio exports.
set -euo pipefail
if [[ $# != 1 || -z $1 || $1 == -* || -e $1 || -L $1 ]]; then
    echo "usage: bash embed/build.sh NEW_DIRECTORY" >&2
    exit 2
fi
out=$(realpath -m -- "$1")
cd "$(dirname "$0")/.."
[[ $(blood --version) == 'blood 0.0.25 '* ]] || { echo 'Expected Blood 0.0.25' >&2; exit 1; }
export BLOOD_OFFLINE=1 BLOOD_JOBS=2 BLOOD_THREADS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
work=$(mktemp -d "$(dirname "$out")/.embed.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
timeout 300 "${queue[@]}" blood build projects --release --frozen --target wasm32-unknown-unknown \
    --emit cdylib -o "$work/projects.wasm"
bash experiments/lookout/build.sh --web "$work/lookout"
timeout 60 "${queue[@]}" node embed/pack.mjs "$work"
mv -T -n -- "$work/site" "$out"
[[ ! -e $work/site ]] || { echo "Output already exists" >&2; exit 1; }
printf 'Open %s/index.html offline. Copy framewake.mjs and NOTICES.txt for your site.\n' "$out"
