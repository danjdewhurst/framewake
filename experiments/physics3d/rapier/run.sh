#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=${1:?Supply an absolute prepared cache path}
[[ "$work" == /* && "$(blood --version)" == "blood 0.0.25 "* ]]
export BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_OFFLINE=1
queue=()
if command -v aiq >/dev/null; then queue=(aiq run --); fi
node --check fixture.mjs
node --check run.mjs
"${queue[@]}" blood check
"${queue[@]}" blood lint
for mode in dev release; do
    "${queue[@]}" blood test --engine native "--$mode"
    /usr/bin/time -f 'build %e s %M KiB' "${queue[@]}" blood build rapierprobe "--$mode" \
        --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
/usr/bin/time -f 'suite %e s %M KiB' "${queue[@]}" env -i PATH="$PATH" HOME="$work/home" \
    GOMAXPROCS=2 timeout 180 node run.mjs "$work"
