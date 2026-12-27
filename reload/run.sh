#!/usr/bin/env bash
set -euo pipefail
mode=${1:---dev}
if [[ $mode != --dev && $mode != --release || $# -gt 2 || ${2:---verify} != --verify ]]; then
    echo "usage: $0 [--dev|--release] [--verify]" >&2
    exit 2
fi
[[ $(uname -s) == Linux && $(getconf LONG_BIT) == 64 ]] || {
    echo 'This example requires 64-bit Linux.' >&2
    exit 1
}

cd "$(dirname "$0")"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
# Blood requires real member directories below one workspace root.
cp workspace.in "$stage/workspace.blood"
for package in ../engine host motion cruise sprint decline invalid missing wrong; do
    mkdir "$stage/${package##*/}"
    cp "$package"/*.blood "$stage/${package##*/}/"
done
(
    cd "$stage"
    blood check
    blood lint
    blood test reload --engine native "$mode"
    for name in cruise sprint decline invalid missing wrong; do
        state=motion.Step
        if [[ $name == wrong ]]; then state=wrong.Step; fi
        blood build "$name.step" "$mode" --emit dylib --state-type "$state" -o "$name.so"
    done
    blood build reload.main "$mode" --export-rt --state-type motion.Step -o runner
    cp cruise.so.state-abi.json absent.so.state-abi.json
    cp cruise.so orphan.so
    timeout 10s ./runner | tee flight.txt
    if [[ ${2:-} == --verify ]]; then
        grep -Fxq 'First difference at boundary 3 (Field.PositionX) | cruise (20, 9) | sprint (23, 9) | resumed (23, 10)' flight.txt
    fi
)
