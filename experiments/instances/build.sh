#!/bin/sh
set -eu
cd "$(dirname "$0")"
export BLOOD_THREADS=2
export BLOOD_WASM_LD="${BLOOD_WASM_LD:-$(command -v wasm-ld)}"
mkdir -p target
blood build instances --release --emit cdylib --emit-header target/tiles.h -o target/tiles.so
blood build instances --release --target wasm32-unknown-unknown --emit cdylib -o target/tiles.wasm
bash ../viewerpack/probe.sh instances tiles.wasm instances.html
cc -std=c11 -O2 -Wall -Wextra -Werror -Itarget native.c -Ltarget -l:tiles.so \
    -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,'$ORIGIN' -o target/instances
