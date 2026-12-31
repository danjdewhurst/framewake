#!/usr/bin/env bash
# Exercise two separate consumers of the same offline generator.
set -euo pipefail
unset CDPATH
cd -P -- "$(dirname -- "$0")/../.."
src=$PWD/scaffold/latch
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
work=$(cd "$work" && pwd -P)
export BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1
blood run scaffoldbuild.main --release -- --2d "$work/framewake"
blood build watchtrace.main --release -o "$work/watchtrace"

for pass in first second; do
    (
        mkdir "$work/$pass"
        cd "$work/$pass"
        env -i PATH= "$work/framewake" new depot --template blank
        cp "$src"/*.blood depot/game/
        export XDG_CACHE_HOME=$PWD/cache
        cd depot
        blood check
        blood lint
        blood test --engine native
        blood test --engine native --release
        blood build game.main --release -o ../latch

        mkdir ../results
        cd ../results
        ../latch record L.G.GL.. 1 > broken.fwrn
        cmp "$src/early.fwrn" broken.fwrn
        ../latch first < broken.fwrn > stop.json
        ../latch explain 2 < broken.fwrn > tick.json
        ../latch trace 2 < broken.fwrn > cause.json
        cmp "$src/cause.json" cause.json
        "$work/watchtrace" changes < cause.json > changes.json
        "$work/watchtrace" follow 3 < cause.json > chain.json
        ../latch try 2 0 < broken.fwrn > fix.fwtrial
        ../latch compare < fix.fwtrial > comparison.json
        ../latch explain 2 < fix.fwtrial > held-tick.json
        ../latch trace 2 < fix.fwtrial > held.json
        "$work/watchtrace" follow 2 < held.json > hold-chain.json
        ../latch frame 3 < broken.fwrn > before.png
        ../latch frame 3 < fix.fwtrial > after.png
        cmp "$src/before.png" before.png
        cmp "$src/after.png" after.png
        ../latch discard < fix.fwtrial > restored.fwrn
        cmp broken.fwrn restored.fwrn
        ../latch try 2 0 < restored.fwrn > accepted.fwtrial
        cmp fix.fwtrial accepted.fwtrial
        ../latch keep < accepted.fwtrial > fixed.fwrn
        cmp "$src/hold.fwrn" fixed.fwrn
        ../latch first < fixed.fwrn > fixed-stop.json
        python3 -IB - <<'PY'
import json
from pathlib import Path


def read(name):
    return json.loads(Path(name + ".json").read_text(encoding="utf-8"))


for name, boundary in (("stop", 3), ("fixed-stop", 5)):
    stop = read(name)
    assert stop["hit"] is True and stop["at"]["boundary"] == boundary
    assert stop["selection"]["stop"] == {"Event": {"kind": 1}}

for name, released in (("tick", True), ("held-tick", False)):
    step = read(name)
    assert (step["tick"], step["input"], step["boundary"]) == (2, 2, 3)
    assert step["decision"]["after"]["open"] is False
    assert step["decision"]["sampled_open"] is released
    assert step["decision"]["released"] is released

comparison = read("comparison")
assert comparison["observed"]["inputs"]["same"] == 8
assert comparison["observed"]["fields"]["first"] == 3
assert comparison["first"] == {
    "before": {"entity": {"birth_run": 1, "serial": 1}, "field": 1, "value": {"U32": {"0": 1}}},
    "after": {"U32": {"0": 0}},
}
PY
        ../latch check < "$src/hold.fwrn"
        ../latch record L.G.GL.. > current.fwrn
        cmp fixed.fwrn current.fwrn
        # Refuse the old rule as a baseline, even though its recording opens.
        status=0
        ../latch check < broken.fwrn > rejected 2> ../error || status=$?
        test "$status" -eq 1
        test ! -s rejected
    )
done
diff -r "$work/first/results" "$work/second/results"
echo "Both fresh projects reproduced the recordings, reports and frames."
