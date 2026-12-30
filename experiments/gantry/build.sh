#!/usr/bin/env bash
# Build a self-contained browser game, a Linux SDL host and a headless tool.
set -euo pipefail
if [[ $# == 2 && ( $1 == --headless || $1 == --display-test ) ]]; then
    mode=${1#--}
    shift
elif [[ $# == 1 && $1 != --headless && $1 != --display-test ]]; then
    mode=build
    case $1 in
        --regression|--check|--bench|--intervals) mode=$1 ;;
    esac
else
    echo "usage: bash build.sh [--headless | --display-test] NEW_OUTPUT_DIRECTORY | --regression | --check | --bench | --intervals" >&2
    exit 2
fi
if [[ $mode == build || $mode == headless || $mode == display-test ]]; then
    [[ ! -e "$1" && ! -L "$1" ]] || { echo "Output already exists" >&2; exit 2; }
    out=$(realpath -m -- "$1")
fi
cd "$(dirname "$0")"
here=$PWD
[[ "$(blood --version)" == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then
    queue=("$HOME/.local/bin/aiq" run --)
fi
run() { timeout 200 "${queue[@]}" "$@"; }
mkdir -p "$HOME/.cache"
work=$(mktemp -d "$HOME/.cache/gantry.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work"/{ws,art,bin}
bin="$work/bin"
for package in ../../engine ../../controller3d ../../scene3d ../../stage3d ../gantry headless; do
    mkdir "$work/ws/${package##*/}"
    cp "$package"/*.blood "$work/ws/${package##*/}/"
done
cp blood-lint.json "$work/ws/"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "controller3d", "scene3d", "stage3d", "gantry", "headless"] }' > "$work/ws/workspace.blood"
build_cli() {
    (cd "$work/ws/headless" && run blood build yardcli.main --release -o "$bin/yardcli")
}
if [[ $mode == headless ]]; then
    build_cli
    mkdir -- "$out"
    cp "$bin/yardcli" "$out/"
    exit 0
fi
BLOOD_WASM_LD=$(command -v wasm-ld)
export BLOOD_WASM_LD
if [[ $mode == --regression ]]; then
    build_cli
    (
        cd "$work/ws/gantry"
        run blood check
        run blood lint
        run blood test --engine native --dev
        run blood test --engine native --release
        run blood build gantry --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/yard.wasm"
    )
    cp samples/win.gtry "$bin/"
    run "$bin/yardcli" --record-scene 12 3 > "$bin/held.gscn"
    cmp samples/held.gscn "$bin/held.gscn"
    run "$bin/yardcli" --retry "$bin/held.gscn" 4 > "$bin/delivery.gscn"
    # Pin complete v1 observation streams from 263abf9, including intermediate
    # courier, contact and collider words. A format change needs explicit review.
    for name in held delivery; do
        run "$bin/yardcli" --observe "$bin/$name.gscn" > "$bin/$name.gobs"
    done
    (cd "$bin" && sha256sum --check <<'HASHES'
5f2a15ed3958412044f9900a36f31c54476978eb008baa377f8c4fc3429c0bcb  held.gobs
55cd982785d9d69e69e282d9be6ce24de5907c5acd5c6a51e33827ebe8f2c9b6  delivery.gobs
HASHES
    )
    run node bench/display_playback_test.mjs "$bin"
    run node bench/soak.mjs "$bin"
    run python3 -B bench/display_report_test.py
    exit 0
fi
# The geometry library is a separate Wasm instance with no world access.
mkdir "$work/art"/{camera3d,geometry3d,gantryart}
cp ../../camera3d/*.blood "$work/art/camera3d/"
cp ../../geometry3d/*.blood "$work/art/geometry3d/"
cp ../gantryart/*.blood "$work/art/gantryart/"
echo 'Workspace { toolchain: "0.0.25", members: ["camera3d", "geometry3d", "gantryart"] }' > "$work/art/workspace.blood"
build() {
    run blood build "$1" --release --emit cdylib --emit-header "$bin/$2.h" -o "$bin/$2.so"
    run blood build "$1" --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/$2.wasm"
}
browser() {
    timeout 600 "${queue[@]}" uv run --offline --no-project --with playwright python -E -B "$@"
}
observation_checks() {
    cp "$here"/bench/{observation,exchange,interval_fixture,observed_host}.blood "$1/"
}
# Only the private comparison builds inspect scene origins and spawn ordinals.
install_stage_probe() { cp "$here/bench/stage_probe.blood" "$1/stage3d/"; }
if [[ $mode == --intervals ]]; then
    # Vary only the existing constant in private copies. The benchmark
    # checks the compiled value and checkpoint count before every pass.
    install_stage_probe "$work/ws"
    cp bench/{stages,observation,interval_fixture,intervals}.blood "$work/ws/gantry/"
    cd "$work/ws/gantry"
    run blood check
    run blood lint
    run blood test --engine native --release
    cp ../engine/replay.blood "$work/default.blood"
    grep -qx 'pub const REPLAY_INTERVAL: u64 = 120' "$work/default.blood"
    for gap in 120 30 60 240; do
        sed "s/^pub const REPLAY_INTERVAL: u64 = 120$/pub const REPLAY_INTERVAL: u64 = $gap/" \
            "$work/default.blood" > ../engine/replay.blood
        build gantry "$gap"
    done
    browser "$here/bench/intervals.py" "$bin"
    exit 0
fi
if [[ $mode == --check ]]; then
    cd "$work/ws/headless"
    run blood check
    run blood lint
    # Blood discovers all six workspace members from the gantry directory.
    for package in "$work/ws/gantry" "$work/art/gantryart"; do
        cd "$package"
        run blood check
        run blood lint
        run blood test --engine native --dev
        run blood test --engine native --release
        run blood test --engine native --release --guard
    done
fi
cd "$work/ws/gantry"
build gantry yard
if [[ $mode != display-test ]]; then build_cli; fi
cd "$work/art/gantryart"
build gantryart art
cd "$here"
build_host() {
    local name=$1
    shift
    run cc -std=c11 -O2 -Wall -Wextra -Werror "$@" -I"$bin" host.c -L"$bin" \
        -l:yard.so -l:art.so -l:libSDL2-2.0.so.0 -l:libGL.so.1 \
        -Wl,-rpath,'$ORIGIN' -lm -o "$bin/$name"
}
case $mode in
    display-test) pages=display ;;
    --check) pages=both ;;
    *) pages=game ;;
esac
run bash "$here/../viewerpack/build.sh" gantry "$bin" "$pages"
if [[ $pages != game ]]; then
    build_host gantry-display -DGANTRY_DISPLAY_PROBE
fi
if [[ $mode == display-test ]]; then
    mkdir -- "$out"
    cp "$bin"/{gantry-display,art.so,yard.so,display.html} bench/{display_report.py,DISPLAY.md} "$out/"
    echo "Display test built in $out"
    exit 0
fi
build_host gantry

if [[ $mode == build ]]; then
    mkdir -- "$out"
    cp "$bin"/{gantry,art.so,yard.so,yardcli,gantry.html} "$out/"
    echo "Gantry built in $out"
    exit 0
fi

export SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1
"$bin/yardcli" --record 3 > "$bin/fall.gtry"
"$bin/yardcli" --retry "$bin/fall.gtry" 4 > "$bin/win.gtry"
cmp "$bin/fall.gtry" samples/fall.gtry
cmp "$bin/win.gtry" samples/win.gtry
if [[ $mode == --check ]]; then
    run "$bin/yardcli"
    run "$bin/yardcli" --hold-lift 12
    run "$bin/yardcli" --record-scene 12 3 > "$bin/held.gscn"
    cmp "$bin/held.gscn" samples/held.gscn
    run "$bin/yardcli" --move-jump "$bin/fall.gtry" 36 35 > "$bin/early.gtry"
    run "$bin/yardcli" --move-jump "$bin/held.gscn" 36 35 > "$bin/early.gscn"
    run "$bin/yardcli" --retry "$bin/held.gscn" 4 > "$bin/delivered.gscn"
    run "$bin/yardcli" --edit "$bin/delivered.gscn" 120 remove 16 > "$bin/cut.gscn"
    run "$bin/yardcli" --edit "$bin/win.gtry" 0 remove 2 > "$bin/missing.gscn"
    run "$bin/yardcli" --edit "$bin/win.gtry" 0 remove 16 > "$bin/empty-cell.gscn"
    run "$bin/yardcli" --edit "$bin/fall.gtry" 32 shift-cm 2 -150 -50 0 > "$bin/catch.gscn"
    run python3 -B bench/observed_cli.py "$bin"
    run python3 -B bench/drive.py "$bin/yardcli"
    run python3 -B bench/compare_player.py "$bin"
    run "$bin/gantry" --test-scene --open "$bin/held.gscn" --save "$bin/linux.gscn"
    cmp "$bin/linux.gscn" "$bin/delivered.gscn"
    run "$bin/gantry" --test --save "$bin/linux.gtry" --open "$bin/fall.gtry"
    cmp "$bin/linux.gtry" "$bin/win.gtry"
    run node test.mjs "$bin"
    run node --test bench/display_timer_test.mjs
    run node bench/display_playback_test.mjs "$bin"
    run python3 -B bench/display_report_test.py
    if run "$bin/gantry-display" --bench > "$bin/refused" 2>"$bin/usage"; then exit 1; fi
    grep -Fx 'usage: gantry-display --display-probe | --display-1080p | --soak-1080p SECONDS' "$bin/usage"
    test ! -s "$bin/refused"
    run "$bin/gantry-display" --display-probe > "$bin/display.json"
    run python3 -B bench/display_report.py "$bin/display.json"
    run python3 -B bench/soak_test.py "$bin/gantry-display"
    browser bench/display_test.py "$bin"

    # Change both revision numbers in a private release build. An old
    # recording must fail to load while its captured observations still
    # explain what changed. Keep every original input and tool intact.
    mkdir "$work/revised"
    for package in engine controller3d scene3d stage3d gantry headless; do
        mkdir "$work/revised/$package"
        cp "$work/ws/$package"/*.blood "$work/revised/$package/"
    done
    cp "$work/ws"/{workspace.blood,blood-lint.json} "$work/revised/"
    cd "$work/revised/headless"
    sed -i 's/pub jump_speed: i32 = 216000/pub jump_speed: i32 = 216600/' ../controller3d/controller.blood
    sed -i 's/deck(15, 1261, 1358, -17, 42, 12)/deck(15, 1261, 1359, -17, 42, 12)/' ../gantry/course.blood
    sed -i -E 's/^const (SIMULATION|COURSE): u32 = 1$/const \1: u32 = 2/' ../gantry/tape.blood
    run blood build yardcli.main --release -o "$bin/yardcli-next"
    cd ../gantry
    install_stage_probe "$work/revised"
    observation_checks .
    run blood build gantry --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/bench-next.wasm"
    cd "$here"
    browser play_test.py "$bin"
    run "$bin/gantry" --test --open "$bin/browser.gtry"
    run "$bin/gantry" --test --open "$bin/browser.gscn"
    run "$bin/gantry" --test --open "$bin/browser-catch.gscn" > "$bin/catch.log"
    grep -Fx 'Imported grace 3 controls 1286 end 1286 result DELIVERED cell mask 31' "$bin/catch.log"
else
    run "$bin/gantry" --bench
    cp bench/measure.blood "$work/ws/gantry/"
fi

# Keep measurement exports outside the two game builds.
install_stage_probe "$work/ws"
cp bench/stages.blood "$work/ws/gantry/"
if [[ $mode == --check ]]; then
    observation_checks "$work/ws/gantry"
else
    cp bench/{observation,exchange}.blood "$work/ws/gantry/"
fi
cd "$work/ws/gantry"
run blood check
run blood lint
if [[ $mode == --check ]]; then
    # The full manual recording budget lives in the private interval fixture.
    run blood test --engine native --release --guard
fi
run blood build gantry --release --emit cdylib -o "$bin/bench.so"
run blood build gantry --release --target wasm32-unknown-unknown --emit cdylib -o "$bin/bench.wasm"
cd "$here"
browser bench/stages.py "$bin/bench.so" "$bin/bench.wasm"
browser bench/exchange.py "$bin"
if [[ $mode == --check ]]; then
    browser bench/observations.py "$bin"
fi
if [[ $mode == --bench ]]; then
    browser bench/measure.py "$bin/bench.so" "$bin/bench.wasm"
    browser bench/frames.py "$bin"
fi
