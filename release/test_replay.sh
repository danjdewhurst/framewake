#!/usr/bin/env bash
# Inspect complete game state in temporary packages, without adding public
# accessors to the engine or changing the shipped player and Wasm exports.
set -euo pipefail
unset CDPATH
[[ $(blood --version) == 'blood 0.0.25 '* ]]
root=$(cd "$(dirname "$0")/.." && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/framewake-replay.XXXXXXXX")
work=$(cd -- "$work" && pwd -P)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/src"
cd "$work/src"
export BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1 XDG_CACHE_HOME=$work/cache TMPDIR=$work
BLOOD_WASM_LD=${BLOOD_WASM_LD:-$(command -v wasm-ld)}
export BLOOD_WASM_LD
mkdir engine game native wasm
cp "$root"/engine/*.blood "$root"/release/replay/identities.blood engine/
cp "$root"/starter/game/*.blood "$root"/release/replay/{observe,exercise}.blood game/
cp "$root"/release/replay/native.blood native/
cp "$root"/release/replay/wasm.blood wasm/
cat > workspace.blood <<'BLOOD'
Workspace {
    toolchain: "0.0.25"
    members: ["engine", "game", "native", "wasm"]
}
BLOOD
cat > native/package.blood <<'BLOOD'
Package {
    name: "flightcheck"
    entry: "flightcheck.main"
    deps: [Dep { name: "game" }]
    caps: [.Env, .Stdio]
}
BLOOD
cat > wasm/package.blood <<'BLOOD'
Package {
    name: "flightwasm"
    deps: [Dep { name: "game" }]
    caps: []
    ffi: Ffi { symbols: ["fly_check"] }
}
BLOOD
for package in framewake game flightcheck flightwasm; do
    blood check "$package"
    blood lint "$package"
done
# Blood creates the worker pool when the process starts. A missing test
# is an error for -k in the pinned compiler.
for width in 2 4; do
    for mode in dev release guarded; do
        flags=("--$mode")
        if [[ $mode == guarded ]]; then flags=(--release --guard); fi
        echo "Native movement, $width workers, $mode"
        BLOOD_THREADS=$width blood test framewake --engine native "${flags[@]}" \
            -k 'parallel movement follows every headless tick across display rates, stalls and seeks'
    done
done
for mode in dev release; do
    blood build flightcheck.main "--$mode" -o "$work/$mode"
    blood build flightwasm "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
cd "$work"
timeout 120 node "$root/release/replay/compare.mjs"
