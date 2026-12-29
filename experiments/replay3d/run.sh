#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
here=$PWD
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
[[ "$(blood --version)" == 'blood 0.0.25 '* ]]
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then
    "$HOME/.local/bin/aiq" status
    queue=("$HOME/.local/bin/aiq" run --)
fi
run() { timeout 180 "${queue[@]}" "$@"; }
mkdir -p "$HOME/.cache"
work=$(mktemp -d "$HOME/.cache/replay3d.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/replay3d"
cp blood-lint.json "$work/"
cp *.blood "$work/replay3d/"
for package in ../../engine ../../controller3d ../scene3d; do
    mkdir "$work/${package##*/}"
    cp "$package"/*.blood "$work/${package##*/}/"
done
# Workspace members inherit the pinned toolchain.
sed -i "/toolchain:/d" "$work/scene3d/package.blood"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "controller3d", "scene3d", "replay3d"] }' > "$work/workspace.blood"
cd "$work/replay3d"
bash -n "$here/run.sh"
run blood check
run blood lint
run blood test replay3d --engine native --dev
run blood test replay3d --engine native --release
build() {
    run blood build replay3d --release --emit cdylib -o "$work/$1.so"
    run blood build replay3d --release --emit cdylib --target wasm32-unknown-unknown -o "$work/$1.wasm"
}
build 120
for interval in 30 60 240; do
    # Only the temporary engine copy changes. r3_new verifies the compiled value.
    sed "s/^pub const REPLAY_INTERVAL: u64 = 120$/pub const REPLAY_INTERVAL: u64 = $interval/" \
        "$here/../../engine/replay.blood" > "$work/engine/replay.blood"
    build "$interval"
done
run uv run --offline --with playwright python -B "$here/verify.py" "$work"
