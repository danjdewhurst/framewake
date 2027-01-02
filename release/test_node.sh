#!/usr/bin/env bash
# Build the browser modules and command line tools, then run their Node
# suites. The build scripts under experiments run the suites that need an
# experiment's own Wasm. Work in a temporary copy of the tracked
# files, so uncommitted edits count and an existing target stays untouched.
set -euo pipefail
[[ $# == 0 ]] || { echo "usage: bash release/test_node.sh" >&2; exit 2; }
unset CDPATH
# shellcheck source=release/paths.sh
source "$(dirname -- "$0")/paths.sh"
framewake_anchor_paths
cd -P -- "$(dirname -- "$0")/.."
[[ $(blood --version) == 'blood 0.0.25 '* ]] || { echo "Expected Blood 0.0.25" >&2; exit 1; }
(( $(node -p 'parseInt(process.versions.node)') >= 24 )) || { echo "Expected Node.js 24 or later" >&2; exit 1; }
BLOOD_WASM_LD=${BLOOD_WASM_LD:-$(command -v wasm-ld)} || { echo "Expected wasm-ld on PATH" >&2; exit 1; }
export BLOOD_WASM_LD BLOOD_OFFLINE=1 BLOOD_THREADS=1

work=$(mktemp -d "${TMPDIR:-/tmp}/framewake-node.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/src/target"
git ls-files -z | tar --null -T - -cf - | tar -xf - -C "$work/src"
cd "$work/src"

# Run each input line as a command, four at a time. Concurrent compilers
# cannot share a store, so give each lane its own. Print each log in one
# piece and run the whole batch before reporting the commands that failed.
batch() {
    # shellcheck disable=SC2016
    if ! xargs -L1 -P4 --process-slot-var=LANE bash -c '
        log=$(mktemp "$0/log.XXXXXXXX")
        export BLOOD_DB="$0/store.$LANE"
        status=0
        timeout 300 "$@" > "$log" 2>&1 || status=$?
        if (( status )); then
            echo "FAILED ($status): $*" | tee -a "$0/failed" | cat - "$log"
            exit 1
        fi
        echo "ok: $*" | cat - "$log"
    ' "$work"; then
        echo '== Failed commands'
        cat "$work/failed"
        exit 1
    fi
}
wasm() { echo "blood build $2 --target wasm32-unknown-unknown --emit cdylib --release -o target/$1.wasm"; }
native() { echo "blood build $2.main --release -o target/$1"; }

{
    wasm studio studio
    wasm animation animator
    wasm terrain terrain
    wasm inspector inspector
    wasm doors doors
    wasm mix mix
    wasm ledges ledgeweb
    wasm motion motionweb
    wasm mote moteweb
    wasm firefly firefly_web
    wasm windpost postweb
    wasm tidewatch tidewatch_web
    wasm places places
    native wake wake
    native watchtrace watchtrace
    native poses poses
    native terrainctl terrainctl
    native inspect inspect
    native doorway doorway
    native ferry ferry
    native ledges flight.ledges
    native motion flight.terrain
    native mote demo
    native headless headless
    native logbook logbook
} | batch
batch <<'PAGES'
blood run webexport.main -- studio
blood run webexport.main -- terrain
blood run webexport.main -- mix
blood run webexport.main -- check
blood run browsers.main -- --check
PAGES
batch <<'SUITES'
node studio/test.mjs target/studio.wasm target/wake
node studio/build_test.mjs
node studio/project_test.mjs
node studio/frames_test.mjs
node studio/levels_test.mjs
node studio/projects_test.mjs target/wake target/mote target/inspector.wasm
node studio/tools_test.mjs target/places.wasm
node studio/animation/engine_test.mjs
node studio/causes/test.mjs
node studio/terrain/test.mjs
node tools/studio_test.mjs
node tools/suite_test.mjs
node inspector/test.mjs
node ledges/web/test.mjs
node ledges/web/recording_test.mjs
node motion/web/engine_test.mjs
node mix/engine_test.mjs
node mix/transport_test.mjs
node minimal/web/test.mjs
node minimal/web/build_test.mjs
node starter/web/test.mjs target/headless target/firefly.wasm --native-sound
node starter/web/evidence_test.mjs
node starter/web/build_test.mjs
node windpost/web/test.mjs
node windpost/web/build_test.mjs
node tidewatch-web/test.mjs target/logbook
node tidewatch-web/assets_test.mjs target/logbook
node tidewatch-web/build_test.mjs
node recording/level_changes.mjs
node experiments/bloodrush/frames_test.mjs
node experiments/gantry/bench/display_timer_test.mjs
SUITES
echo 'The listed Node suites passed.'
