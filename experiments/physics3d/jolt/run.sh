#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=${1:?absolute prepared cache path}
[[ "$work" == /* && -f "$work/emconfig" && "$(blood --version)" == "blood 0.0.25 "* ]]
export BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_OFFLINE=1
queued() {
    if command -v aiq >/dev/null; then aiq run -- "$@"; else "$@"; fi
}
node --check chrome.mjs
mkdir -p "$work/policy"
for f in probe.blood package.blood; do
    if [[ -f ../rapier/$f ]]; then
        cp "../rapier/$f" "$work/policy/$f"
    else
        git show "1440986fdf80223dd4ee102352d4ab5dec788b3c:experiments/physics3d/rapier/$f" > "$work/policy/$f"
    fi
done
(
    cd "$work/policy"
    queued blood check
    queued blood lint
)
for mode in release dev; do
    opt=-O3 suffix=
    if [[ $mode == dev ]]; then opt=-O0 suffix=-dev; fi
    mkdir -p "$work/native$suffix"
    (
        cd "$work/policy"
        queued blood test --engine native "--$mode"
        queued blood build rapierprobe "--$mode" --emit cdylib \
            --emit-header "$work/policy.h" -o "$work/native$suffix/libpolicy.so"
        queued blood build rapierprobe "--$mode" --emit cdylib \
            --target wasm32-unknown-unknown -o "$work/policy.wasm"
    )
    for platform in native web; do
        target=$platform$suffix
        queued bash isolate.sh "$work" /usr/bin/time -f 'build %e s %M KiB' \
            timeout 600 make -s -j2 -f /src/Makefile "target=$target" "opt=$opt"
    done
    for variant in serial workers chrome; do
        echo "$mode $variant"
        if [[ $variant == chrome ]]; then
            queued env -i PATH="$PATH" HOME="$work/home" timeout 180 \
                "$(node -p process.execPath)" chrome.mjs "$work" "web$suffix"
        else
            args=()
            if [[ $variant == workers ]]; then args=(workers); fi
            queued bash isolate.sh "$work" /usr/bin/time -f 'suite %e s %M KiB' \
                timeout 180 "native$suffix/probe" "${args[@]}"
        fi
        if [[ $mode/$variant == release/serial ]]; then
            cp "$work/trace.bin" "$work/reference.bin"
        else
            cmp "$work/reference.bin" "$work/trace.bin"
        fi
    done
    wc -c "$work/native$suffix/probe" "$work/native$suffix/libpolicy.so" "$work/policy.wasm" "$work/web$suffix.html"
done
sha256sum "$work/reference.bin"
