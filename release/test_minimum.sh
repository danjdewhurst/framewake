#!/usr/bin/env bash
# Check the 0.39.0 Linux download and the edits in docs/stability.md.
set -euo pipefail
if [[ $# != 3 ]]; then
    echo "usage: $0 SYSROOT ARCHIVE EXTRACTED_KIT_WITH_EDITS" >&2
    exit 2
fi
root=$(cd "$(dirname "$0")/.." && pwd)
sysroot=$(realpath -e "$1")
archive=$(realpath -e "$2")
edits=$(realpath -e "$3")
digest=24afaf8ef45ffcdae098dc86ecd292c4077caf819907170dd22719a9516c8c41
[[ $(sha256sum < "$archive") == "$digest  -" ]] || {
    echo "Expected the published 0.39.0 Linux archive" >&2
    exit 1
}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
game="$work/framewake-linux-x86_64"
results="$work/results"
mkdir "$results"
tar -xzf "$archive" -C "$work"

# Check the libraries the loader actually resolves inside the sandbox.
gcc --sysroot="$sysroot" -L"$sysroot/lib/x86_64-linux-gnu" \
    -L"$sysroot/usr/lib/x86_64-linux-gnu" -x c - -o "$work/versions" -l:libSDL2-2.0.so.0 <<'EOF'
#include <gnu/libc-version.h>
#include <stdio.h>
#include <string.h>
typedef struct { unsigned char major, minor, patch; } Version;
extern void SDL_GetVersion(Version *);
int main(void) {
    Version v;
    SDL_GetVersion(&v);
    printf("Runtime glibc %s, SDL %u.%u.%u\n", gnu_get_libc_version(), v.major, v.minor, v.patch);
    return strcmp(gnu_get_libc_version(), "2.34") || v.major != 2 || v.minor != 0 || v.patch != 18;
}
EOF
run_min() {
    timeout 40 bwrap --unshare-all --die-with-parent --new-session --clearenv \
        --setenv LC_ALL C --setenv PATH /no-bin --setenv HOME /tmp \
        --setenv SDL_VIDEODRIVER dummy --setenv SDL_AUDIODRIVER dummy \
        --ro-bind "$sysroot/lib" /lib --ro-bind "$sysroot/lib64" /lib64 \
        --ro-bind "$sysroot/usr" /usr --proc /proc --dev /dev --tmpfs /tmp \
        --ro-bind "$game" /game --ro-bind "$work/versions" /versions \
        --bind "$results" /results --chdir /game \
        /lib64/ld-linux-x86-64.so.2 --inhibit-cache \
        --library-path /lib/x86_64-linux-gnu:/usr/lib/x86_64-linux-gnu "$@"
}
run_min /versions
run_min ./windpost-player --smoke --record |cmp "$game/demo.keys" -
run_min ./windpost-player --assets dusk.wpap --smoke --record |cmp "$game/demo.keys" -
run_min ./crossing-player --demo | grep -Fx 'Arrived at boundary 341 | audio true'
run_min ./tidewatch-player --smoke | grep -Fx 'Salt Lock | turn 7 | playing | lanterns 0 | audio true'
run_min ./firefly-player --smoke --png |cmp "$root/docs/firefly.png" -
run_min ./motion --record /results/fall.fwmr
cmp "$results/fall.fwmr" "$game/fall.fwmr"
run_min ./firefly --demo | cmp "$game/climb.json" -
run_min ./post frame repaired.fwtm 58 demo.keys | cmp "$game/jump.png" -
run_min ./wake pair fall.json harbour.json 38 |cmp "$game/jump.fw.json" -
run_min ./logbook frame gull-haven.json 2 default.twap |cmp "$game/gull-haven.png" -
run_min ./skyhook --shift-lift 261 5 266 > "$results/lift.txt"
grep -Fx 'Original (grace=3) fell at 304.' "$results/lift.txt"
grep -Fx 'Trial (grace=3) docked at 351.' "$results/lift.txt"
grep -Fx 'Discarded trial. Original is paused at 266.' "$results/lift.txt"
run_min ./framewake new /results/project --template minimal
test -s "$results/project/workspace.blood"

# Compile the two edited projects on the current host with portable linking.
export BLOOD_OFFLINE=1 BLOOD_CPU=generic BLOOD_DIRECT_LD=0
export BLOOD_CC="$root/release/cc" BLOOD_RELEASE_CC="$root/release/cc"
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
cp -R "$edits/my-pond" "$edits/my-game" "$work/"
(
    cd "$work/my-pond"
    blood build moteplay.main --release -o "$game/pond"
    blood build demo.main --release -o "$game/ponder"
    cp original.mote edited.mote "$game/"
)
(
    cd "$work/my-game"
    blood build play.main --release -o "$game/play"
    blood build headless.main --release -o "$game/headless"
    cp longer.json original.json "$game/"
    "$game/play" --resume original.json 144 --boxes --png > "$results/current.png"
)
run_min ./pond --smoke
run_min ./ponder --record | cmp "$game/edited.mote" -
run_min ./ponder --compare original.mote
run_min ./ponder --compare edited.mote
run_min ./play --replay longer.json --record > "$results/edited.json"
cmp "$game/longer.json" "$results/edited.json"
run_min ./headless --compare-all longer.json /results/edited.json
run_min ./play --resume original.json 144 --boxes --png | cmp "$results/current.png" -
echo 'All 11 programs and both local edits passed on the minimum runtime.'
