#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_OFFLINE=1
case "$(blood --version)" in
    'blood 0.0.25 '*) blood --version ;;
    *) echo 'Expected Blood 0.0.25' >&2; exit 1 ;;
esac
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then
    "$HOME/.local/bin/aiq" status
    queue=("$HOME/.local/bin/aiq" run --)
fi
cache="${XDG_CACHE_HOME:-$HOME/.cache}"
mkdir -p "$cache"
work=$(mktemp -d "$cache/scene3d.XXXXXX")
trap 'rm -rf "$work"' EXIT
run() { timeout 120 "${queue[@]}" "$@"; }
here=$PWD
node --check wasm.mjs
BLOOD_WASM_LD="${BLOOD_WASM_LD:-$(command -v wasm-ld)}"
export BLOOD_WASM_LD
# Keep the benchmark and host exports outside the reusable package.
mkdir "$work/src"
cp ../../scene3d/*.blood "$work/src/"
cp ./*.blood "$work/src/"
cd "$work/src"
run blood check
run blood lint
# A missing priv on the unchecked helpers would bypass every generation check.
run blood map --sig --in scene3d --limit 1000 --json > "$work/api.json"
python3 -IB - "$work/api.json" <<'CHECK'
import json, sys
from pathlib import Path

entries = json.loads(Path(sys.argv[1]).read_text())["sigs"]
api = {entry["name"].removeprefix("scene3d.") for entry in entries if entry["visibility"] == "pub"}
assert {"Forest.create", "Forest.resolve", "Forest.transform"} <= api
assert not api.intersection({"Visual", "Node", "NodeId", "Forest.new", "Forest.add", "Forest.set_local",
                             "reserve_forest", "add_node", "remove_leaf", "set_local", "show_node", "reparent"})
CHECK
for mode in dev release; do
    run blood test --engine native "--$mode"
    run blood build scene3d "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
    timeout 30 node "$here/wasm.mjs" "$work/$mode.wasm"
done
run blood test --engine native --release --guard
run blood build scene3d.main --release -o "$work/bench"
run "$work/bench" > "$work/samples"
python3 -B "$here/summarize.py" < "$work/samples"
