#!/usr/bin/env bash
# Build the offline jump tools outside the engine's 2D workspace.
set -euo pipefail
if [[ $# == 2 && $1 == --headless && -n $2 ]]; then
    mode=build
    out=$2
    [[ $out == /* ]] || out="$(pwd -P)/$out"
    [[ ! -e "$out" && ! -L "$out" ]] || { echo "Output already exists" >&2; exit 2; }
elif [[ $# == 1 && $1 == --check ]]; then
    mode=check
else
    echo "usage: bash build.sh --headless NEW_OUTPUT_DIRECTORY | --check" >&2
    exit 2
fi

cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 210 "${queue[@]}" "$@"; }
mkdir -p "$HOME/.cache"
work=$(mktemp -d "$HOME/.cache/deckjump.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
bin="$work/bin"
bash stage.sh "$work" headless
(cd "$work/headless" && run blood build yardcli.main --release -o "$bin/yardcli")
if [[ $mode == check ]]; then
    (cd "$work/cli" && run blood check && run blood lint)
fi
(cd "$work/cli" && run blood build deckcli.main --release -o "$bin/deckcli")
if [[ $mode == build ]]; then
    mkdir -- "$out"
    cp "$bin"/{yardcli,deckcli,*.pack} "$out/"
    exit 0
fi

# The test ABI verifies native recordings and every seek on both targets.
cp proof/verify.blood "$work/deckjump/"
cd "$work/deckjump"
sed -i '/^    caps: /a\    ffi: Ffi { symbols: ["jump_*"] }' package.blood
run blood check
run blood lint
run blood test --engine native --dev
run blood test --engine native --release
run blood test --engine native --release --guard
run blood build deckjump --release --emit cdylib -o "$bin/jump.so"
export BLOOD_WASM_LD
BLOOD_WASM_LD=$(command -v wasm-ld)
run blood build deckjump --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/jump.wasm"
cd "$here"
run python3 -EB proof/check.py "$bin"
run python3 -EB proof/study.py "$bin"
run node proof/verify.mjs "$bin"
