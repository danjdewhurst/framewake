#!/usr/bin/env bash
set -euo pipefail
if [[ $# == 2 && ( $1 == --web || $1 == --both ) && -n $2 ]]; then
    mode=${1#--}
    out=$2
    [[ $out == /* ]] || out="$(pwd -P)/$out"
    [[ ! -e "$out" && ! -L "$out" ]] || { echo "Output already exists" >&2; exit 2; }
elif [[ $# == 1 && $1 == --check ]]; then
    mode=check
else
    echo "usage: bash build.sh (--web | --both) NEW_OUTPUT_DIRECTORY | --check" >&2
    exit 2
fi
cd "$(dirname "$0")"
here=$PWD
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
export BLOOD_WASM_LD
BLOOD_WASM_LD=$(command -v wasm-ld)
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 210 "${queue[@]}" "$@"; }
mkdir -p "$HOME/.cache"
work=$(mktemp -d "$HOME/.cache/jumpview.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
bin="$work/bin"
bash ../deckjump/stage.sh "$work" jumpview
cd "$work/jumpview"
if [[ $mode == check ]]; then
    run blood check
    run blood lint
    run blood test --engine native --dev
    run blood test --engine native --release
    run blood test --engine native --release --guard
fi
run blood build jumpview --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/jump.wasm"
python3 -EB "$here/../gantryart/pack_viewer.py" jumpview "$bin"
if [[ $mode != web ]]; then
    run blood build jumpview --release --emit cdylib --emit-header "$bin/jump.h" -o "$bin/jump.so"
    run cc -std=c11 -O2 -Wall -Wextra -Werror -I"$bin" "$here/host.c" -L"$bin" \
        -l:jump.so -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,'$ORIGIN' -lm -o "$bin/jumpview"
fi
if [[ $mode != check ]]; then
    mkdir -- "$out"
    cp "$bin"/{jumpview.html,NOTICES.txt,original.pack,visual.pack,trial.pack} "$out/"
    if [[ $mode == both ]]; then cp "$bin"/{jumpview,jump.so} "$out/"; fi
    exit 0
fi

(cd "$work/headless" && run blood build yardcli.main --release -o "$bin/yardcli")
(cd "$work/cli" && run blood build deckcli.main --release -o "$bin/deckcli")
cd "$bin"
run ./deckcli --record original.pack > original.gscn
for name in visual trial; do
    run ./deckcli --revise original.gscn "$name.pack" > "$name.gscn"
done
run ./yardcli --move-jump trial.gscn 0 1 > later.gscn
for name in original visual trial later; do
    run ./yardcli --observe "$name.gscn" > "$name.gobs"
done
cd "$here"
run python3 -EB proof/native.py "$bin"
run python3 -EB proof/frames.py "$bin"
run python3 -EB proof/readings.py "$bin"
run node proof/frames.mjs "$bin"
timeout 360 "${queue[@]}" uv run --offline --no-project --with playwright python -EB proof/play_test.py "$bin"
