#!/usr/bin/env bash
set -euo pipefail
mode=run
if [[ $# == 1 && $1 == --check ]]; then
    mode=check
elif [[ $# == 2 && $1 == --build ]]; then
    mode=build
    [[ ! -e $2 && ! -L $2 ]] || { echo "Output exists" >&2; exit 2; }
    out=$(realpath -m -- "$2")
fi
cd "$(dirname "$0")"
here=$PWD
[[ "$(blood --version)" == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
run() { timeout 240 "${queue[@]}" "$@"; }
cache=${XDG_CACHE_HOME:-$HOME/.cache}
mkdir -p "$cache"
work=$(mktemp -d "$cache/skyhook.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/bin"
for package in ../../engine ../../controller3d ../../scene3d ../../stage3d ../skyhook headless; do
    mkdir "$work/${package##*/}"
    cp "$package"/*.blood "$work/${package##*/}/"
done
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "controller3d", "scene3d", "stage3d", "skyhook", "headless"] }' > "$work/workspace.blood"
cp blood-lint.json "$work/"
cd "$work/headless"
bin="$work/bin"
run blood build skyhookcli.main --release -o "$bin/skyhook" >&2
if [[ $mode == build ]]; then
    mkdir -- "$out"
    cp "$bin/skyhook" "$out/"
    exit 0
elif [[ $mode == run ]]; then
    "$bin/skyhook" "$@"
    exit 0
fi

run blood check
run blood lint
"$bin/skyhook" > "$work/default"
for line in 'Original (grace=3) fell at 304.' 'Left platform 11 on input 261.' \
            'Trial (grace=4) docked at 351.' 'First actor change at 262. First position change at 266.' \
            'jump=missed  buffer=3' 'jump=launched  buffer=0' 'Original is paused at 266.'; do
    grep -Fq "$line" "$work/default"
done
"$bin/skyhook" 264 3 265 > "$work/early"
grep -Fq 'Original (grace=3) docked at 351.' "$work/early"
grep -Fq 'Actor states agree.' "$work/early"
"$bin/skyhook" 265 4 347 > "$work/tail"
grep -Fq 'Original has no boundary 347.' "$work/tail"
grep -Fq 'dwell=4/8' "$work/tail"
"$bin/skyhook" --shift-lift 261 5 266 > "$work/moved"
for line in 'Original (grace=3) fell at 304.' 'Trial (grace=3) docked at 351.' \
            'Shifted lift 11 by 5 cm on X before input 261.' 'Left platform 11 on input 261.' \
            'First lift change at 262. First actor change at 262. First position change at 262.' \
            'Trial left platform 11 on input 262.' 'jump=missed  buffer=3' \
            'jump=launched  buffer=0' 'Original is paused at 266.'; do
    grep -Fq "$line" "$work/moved"
done
"$bin/skyhook" --shift-lift 260 4 351 > "$work/dock"
grep -Fq 'First lift change at 261. First actor change at 262.' "$work/dock"
grep -Fq 'Original has no boundary 351.' "$work/dock"
grep -Fq 'dwell=8/8' "$work/dock"
grep -Fq 'Original is paused at 304.' "$work/dock"
"$bin/skyhook" --shift-lift 261 3 262 > "$work/short"
grep -Fq 'First lift change at 262. Actor states agree.' "$work/short"
"$bin/skyhook" --shift-lift 0 -190 304 > "$work/away"
grep -Fq 'First lift change at 1. First actor change at 241.' "$work/away"
grep -Fq 'Trial has no boundary 304.' "$work/away"
reject() {
    if "$bin/skyhook" "$@" > "$work/out" 2> "$work/err"; then exit 1; fi
    [[ ! -s "$work/out" ]]
    grep -q '^Usage: skyhook' "$work/err"
}
reject 265 4 352
reject 360 4 0
reject 265 9 0
reject 265 4
reject oops 4 0
reject --shift-lift 304 5 304
reject --shift-lift 262 5 266  # The rider already intersects the shifted lift.
reject --shift-lift 261 0 0
reject --shift-lift 261 +5 0
reject --shift-lift 261 1.5 0
reject --shift-lift 261 -5965233 0
reject --shift-lift 261 5965232 0  # Offset fits, but the far end leaves the grid.
reject --shift-lift 261 5 352
reject --shift-lift 261 5
reject --shift-lift 261 5 0 extra

cd "$work/skyhook"
cp "$here/proof/capture.blood" .
run blood check
run blood lint
run blood test --engine native --dev
run blood test --engine native --release
run blood test --engine native --release --guard
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
run blood build skyhook --release --emit cdylib -o "$bin/skyhook.so"
run blood build skyhook --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/skyhook.wasm"
run uv run --offline --no-project --with playwright python -E -B "$here/verify.py" "$bin"
