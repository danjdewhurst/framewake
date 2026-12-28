#!/usr/bin/env bash
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo "usage: $0 /absolute/rapier-cache" >&2; exit 2; }
cd "$(dirname "$0")"
src=$PWD
lib=$1/build/release/librapier3d_ffi.so
include=$1/ffi/bindings/c/include
[[ "$(blood --version)" == "blood 0.0.25 "* ]]
work=$(mktemp -d "$HOME/.cache/framewake-rapier-native.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cp ../{package,probe}.blood "$work/"
cd "$work"
export BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_OFFLINE=1
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then
    queue=("$HOME/.local/bin/aiq" run --)
fi
sandbox=(bwrap --unshare-all --die-with-parent --clearenv --ro-bind /usr /usr
    --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin
    --setenv BLOOD_THREADS 2 --setenv BLOOD_JOBS 2 --setenv BLOOD_OFFLINE 1)
sha256sum "$lib"
cc --version | head -n 1
"${queue[@]}" blood check
"${queue[@]}" blood lint
for mode in dev release; do
    echo "$mode policy"
    "${queue[@]}" timeout 60 "${sandbox[@]}" --tmpfs /tmp --dev /dev --proc /proc \
        --ro-bind "$(dirname "$(readlink -f "$(command -v blood)")")" /blood \
        --setenv PATH /blood:/usr/bin --setenv HOME /tmp --ro-bind "$work" /src \
        --chdir /src blood test --engine native "--$mode"
    /usr/bin/time -f 'Blood %e s %M KiB' "${queue[@]}" blood build rapierprobe "--$mode" \
        --emit cdylib --emit-header policy.h -o libpolicy.so
    /usr/bin/time -f 'C %e s %M KiB' "${queue[@]}" cc -std=c11 -Wall -Wextra -Werror -O3 \
        -I. -I"$include" "$src/probe.c" -L. -lpolicy -L"$(dirname "$lib")" -lrapier3d_ffi -o probe
    wc -c probe libpolicy.so "$lib"
    /usr/bin/time -f 'suite %e s' "${queue[@]}" timeout 180 "${sandbox[@]}" \
        --ro-bind "$lib" /app/librapier3d_ffi.so --ro-bind "$work/libpolicy.so" /app/libpolicy.so \
        --ro-bind "$work/probe" /app/probe --setenv LD_LIBRARY_PATH /app /app/probe > "$mode.trace"
    sha256sum "$mode.trace"
done
cmp dev.trace release.trace
echo 'All 3600 native rows and trial rows through first support loss match across policy modes.'
