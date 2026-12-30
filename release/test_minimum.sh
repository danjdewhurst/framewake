#!/usr/bin/env bash
# Keep the 0.39.0 replay pinned. A candidate needs an explicit trusted digest.
set -euo pipefail
usage() {
    echo "usage: $0 SYSROOT ARCHIVE EXTRACTED_KIT_WITH_EDITS" >&2
    echo "       $0 [--2d] --candidate ARCHIVE_SHA256 SYSROOT DOWNLOADS" >&2
    exit 2
}
root=$(cd "$(dirname "$0")/.." && pwd)
source "$root/release/paths.sh"
framewake_anchor_paths
programs=11
if [[ ${1-} == --2d ]]; then programs=10; shift; fi
if [[ ${1-} == --candidate ]]; then
    [[ $# == 4 && $2 =~ ^[a-f0-9]{64}$ ]] || usage
    candidate=true
    digest=$2
    shift 2
    IFS= read -r -d '' downloads < <(realpath -ez -- "$2")
    archive="$downloads/framewake-linux-x86_64.tar.gz"
else
    [[ $# == 3 && $programs == 11 ]] || usage
    candidate=false
    digest=24afaf8ef45ffcdae098dc86ecd292c4077caf819907170dd22719a9516c8c41
    IFS= read -r -d '' archive < <(realpath -ez -- "$2")
    IFS= read -r -d '' edits < <(realpath -ez -- "$3")
fi
IFS= read -r -d '' sysroot < <(realpath -ez -- "$1")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
game="$work/framewake-linux-x86_64"
results="$work/results"
mkdir "$results"
cp -- "$archive" "$work/kit.tar.gz"
[[ $(sha256sum < "$work/kit.tar.gz") == "$digest  -" ]] || {
    echo "Expected Linux archive with SHA-256 $digest" >&2
    exit 1
}
echo "Linux archive SHA-256 $digest"
tar -xzf "$work/kit.tar.gz" -C "$work"
if [[ $programs == 10 && ( -e $game/skyhook || -L $game/skyhook ) ]]; then
    echo "The 2D profile must omit Skyhook" >&2
    exit 1
fi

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
if [[ $programs == 11 ]]; then
    run_min ./skyhook --shift-lift 261 5 266 > "$results/lift.txt"
    grep -Fx 'Original (grace=3) fell at 304.' "$results/lift.txt"
    grep -Fx 'Trial (grace=3) docked at 351.' "$results/lift.txt"
    grep -Fx 'Discarded trial. Original is paused at 266.' "$results/lift.txt"
fi

# Compile the two edited projects on the current host with portable linking.
export BLOOD_OFFLINE=1 BLOOD_CPU=generic BLOOD_DIRECT_LD=0
export BLOOD_CC="$root/release/cc" BLOOD_RELEASE_CC="$root/release/cc"
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
if $candidate; then
    # Recreate the documented experiments from this exact kit. Keep the
    # game examples read-only in /game for the isolated processes.
    run_min ./framewake new /results/my-pond --template minimal
    run_min ./framewake new /results/my-game
    mv "$results/my-pond" "$results/my-game" "$work/"
    (
        cd "$work/my-pond"
        blood build demo.main --release -o "$game/stock"
        run_min ./stock --record > original.mote
        sed -i 's/x: 280, y: 48/x: 284, y: 48/;s/DEMO_TICKS: u64 = 124/DEMO_TICKS: u64 = 126/' game/game.blood
        cp "$downloads/far-lantern.mote" edited.mote
    )
    run_min ./firefly --straight | cmp "$game/glide.json" -
    cp "$downloads/firefly-assist.json" "$game/assist.json"
    run_min ./firefly --show assist.json > "$results/assist.txt"
    grep -Fx '  137 pre-fork traces matched, trace boundaries 1..144, 7 differing, 0 unmatched baseline' "$results/assist.txt"
    grep -Fx '  first change at boundary 138 (after.position.y 104 -> 102), last at 144' "$results/assist.txt"
    run_min ./firefly --record-retry glide.json 137 /results/stock.json
    run_min ./firefly --show /results/stock.json > "$results/stock.txt"
    grep -Fx '  137 pre-fork traces matched, trace boundaries 1..144, 0 differing, 0 unmatched baseline' "$results/stock.txt"
    cp "$game/glide.json" "$work/my-game/original.json"
    sed -i 's/(150, 68, 32)/(150, 68, 48)/' "$work/my-game/game/game.blood"
    printf '{"firefly":1,"inputs":"%s"}\n' "$(printf '%.0s.' {1..279})" > "$work/my-game/longer.json"
else
    run_min ./framewake new /results/project --template minimal
    test -s "$results/project/workspace.blood"
    cp -R "$edits/my-pond" "$edits/my-game" "$work/"
fi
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
    if $candidate; then
        run_min ./headless --straight | cmp longer.json -
    fi
    cp longer.json original.json "$game/"
    "$game/play" --resume original.json 144 --boxes --png > "$results/current.png"
)
run_min ./pond --smoke
run_min ./ponder --record | cmp "$game/edited.mote" -
if $candidate; then
    run_min ./ponder --retry original.mote 124 right right | cmp "$game/edited.mote" -
fi
run_min ./ponder --compare original.mote
run_min ./ponder --compare edited.mote
run_min ./play --replay longer.json --record > "$results/edited.json"
cmp "$game/longer.json" "$results/edited.json"
run_min ./headless --compare-all longer.json /results/edited.json
run_min ./play --resume original.json 144 --boxes --png | cmp "$results/current.png" -
echo "All $programs programs and both local edits passed on the minimum runtime."
