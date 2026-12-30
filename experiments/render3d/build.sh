#!/bin/sh
set -eu
cd "$(dirname "$0")"
export BLOOD_THREADS=2
export BLOOD_WASM_LD="${BLOOD_WASM_LD:-$(command -v wasm-ld)}"
mkdir -p target
blood build hangar --release --emit cdylib --emit-header target/deck.h -o target/deck.so
blood build hangar --release --target wasm32-unknown-unknown --emit cdylib -o target/deck.wasm
bash ../viewerpack/probe.sh render3d deck.wasm hangar.html
cc -std=c11 -O2 -Wall -Wextra -Werror -Itarget host.c -Ltarget -l:deck.so \
    -l:libSDL2-2.0.so.0 -l:libGL.so.1 -Wl,-rpath,'$ORIGIN' -o target/hangar
