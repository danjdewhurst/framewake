#!/bin/bash
# Exercise the release commands from the repository root with relative paths.
set -euo pipefail
[[ $# == 0 || ( $# == 1 && $1 == --2d ) ]] || { echo "usage: $0 [--2d]" >&2; exit 1; }
profile=("$@")
cd "$(dirname "$0")/.."
mkdir -p target
scratch=$(mktemp -d target/release-test.XXXXXXXX)
trap 'rm -rf "$scratch"' EXIT
mkdir -p "$scratch/bin" "$scratch/tmp" "$scratch/shadow" "$scratch/sdk/bin" "$scratch/sdk/v1"
touch "$scratch/shadow/blood"
ln -s "$(realpath "$(command -v blood)")" "$scratch/sdk/bin/blood"
ln -s sdk/v1 "$scratch/current"
# Collapsing '..' before following current selects this broken toolchain.
printf '#!/bin/sh\nexit 1\n' > "$scratch/bin/blood"
chmod +x "$scratch/bin/blood"
export TMPDIR="$scratch/tmp"

# A linked guide can be missing even when every listed file is present.
mkdir "$scratch/guides"
printf '%s\n' '[Grid](tiles.md#motion)' > "$scratch/guides/movement.md"
if python3 release/check_guides.py "$scratch/guides" >"$scratch/log" 2>&1; then
    echo "accepted a missing offline guide" >&2
    exit 1
fi
grep -Fx 'movement.md links outside the offline files: tiles.md#motion' "$scratch/log"
touch "$scratch/guides/tiles.md"
python3 release/check_guides.py "$scratch/guides"

# The file exists on the build host, but a reader only has the guide directory.
touch "$scratch/outside.md"
printf '%s\n' '[Outside](../outside.md)' > "$scratch/guides/tiles.md"
if python3 release/check_guides.py "$scratch/guides" >"$scratch/log" 2>&1; then
    echo "accepted a link outside the offline guides" >&2
    exit 1
fi
grep -Fx 'tiles.md links outside the offline files: ../outside.md' "$scratch/log"

# Keep the caller's locked package cache, but give the builder only local
# relative PATH entries. The first file named blood is not executable.
search="$scratch/shadow:$scratch/missing/../bin:$scratch/current/../bin"
mkdir "$scratch/tools"
for name in bash sh env cat cp dirname git mkdir mktemp mv realpath rm sed sha256sum tar timeout uname \
            clang ld ld.lld strip readelf wasm-ld; do
    tool=$(type -P "$name")
    [[ $tool == /* ]] || tool="$PWD/$tool"
    ln -s "$tool" "$scratch/tools/$name"
done
build_path="$search:$scratch/tools"
if PATH="$build_path" bash release/build.sh "${profile[@]}" "$scratch/unused" 2>"$scratch/log"; then
    echo "accepted a missing Node runtime" >&2
    exit 1
fi
grep -F 'missing tool: node' "$scratch/log"
[[ ! -e $scratch/unused && ! -L $scratch/unused ]]

# A version manager's shim can need other tools. Link the selected runtime.
runtime=$(node -p 'process.execPath')
ln -s "$runtime" "$scratch/tools/node"
(
    export PATH="$build_path"
    if command -v python || command -v python3; then
        echo "unexpected Python on the build PATH" >&2
        exit 1
    fi
    node studio/bundle.mjs
    bash release/build.sh "${profile[@]}" "$scratch/first"
)
# The independent verifier still needs Python and the same compiler lookup.
relative=$(python3 -c 'import os; print(os.pathsep.join(os.path.relpath(p or ".") for p in os.get_exec_path()))')
PATH="$search:$relative" BLOOD_CPU=generic release/verify.sh "${profile[@]}" "$scratch/first"
(umask 077; TMPDIR="$scratch" python3 release/build.py "${profile[@]}" "$scratch/second")
diff -r "$scratch/first" "$scratch/second"

update_checksums() {
    sha256sum framewake.html crossing.html tidewatch.html firefly.html windpost.html mote.html ledges.html motion.html \
        framewake-linux-x86_64.tar.gz firefly-assist.json far-lantern.mote > SHA256SUMS
    sha256sum -c SHA256SUMS
}

# A valid retry is still the wrong sample. Reject it before rebuilding anything.
(
    cd "$scratch/second"
    package=framewake-linux-x86_64
    tar -xzf "$package.tar.gz"
    timeout 15 "$package/motion" --retry "$package/fall.fwmr" grace 1 ../trial.fwmr
    mv ../trial.fwmr "$package/fall.fwmr"
    tar --sort=name -czf "$package.tar.gz" "$package"
    mv "$package" ../modified
    update_checksums
)
if release/verify.sh "${profile[@]}" "$scratch/second" >"$scratch/log" 2>&1; then
    echo "verification accepted a retry in place of the original fall" >&2
    exit 1
fi
grep -Fx "Motion recording differs from the original fall" "$scratch/log"
cp "$scratch/first/framewake-linux-x86_64.tar.gz" "$scratch/second/"

# A different program under the right name still has a valid file list.
(
    cd "$scratch/second"
    package=framewake-linux-x86_64
    tar -xzf "$package.tar.gz"
    if (( ${#profile[@]} )); then
        cp "$package/motion" "$package/framewake"
    else
        cp "$package/motion" "$package/skyhook"
    fi
    tar --sort=name -czf "$package.tar.gz" "$package"
    mv "$package" ../wrong-program
    update_checksums
)
if release/verify.sh "${profile[@]}" "$scratch/second" >"$scratch/log" 2>&1; then
    echo "verification accepted a substituted executable" >&2
    exit 1
fi
if (( ${#profile[@]} )); then
    grep -Fx "Expected the 2D generator and guide" "$scratch/log"
else
    grep -Fx "Skyhook did not reproduce the lift trial" "$scratch/log"
fi
cp "$scratch/first/framewake-linux-x86_64.tar.gz" "$scratch/second/"

# The page must carry the same fall, even if a replacement is a valid recording.
(
    cd "$scratch/second"
    python3 - <<'PY'
from base64 import b64encode
from pathlib import Path
import re

page = Path("motion.html")
trial = b64encode(Path("../modified/fall.fwmr").read_bytes())
html, count = re.subn(rb'(<script type="application/octet-stream" id="sample">)[^<]+',
                      rb'\g<1>' + trial, page.read_bytes())
if count != 1:
    raise SystemExit("Expected one Motion sample")
page.write_bytes(html)
PY
    update_checksums
)
if release/verify.sh "${profile[@]}" "$scratch/second" >"$scratch/log" 2>&1; then
    echo "verification accepted a different fall in motion.html" >&2
    exit 1
fi
grep -Fx "Motion page sample differs from the packaged fall" "$scratch/log"
cp "$scratch/first/motion.html" "$scratch/second/"

# Disable each startup script separately while keeping valid checksums and Wasm.
for page in crossing.html firefly.html windpost.html mote.html ledges.html motion.html; do
    (
        cd "$scratch/second"
        sed 's|<script type="module"|<script type="text/plain"|' "../first/$page" > "$page"
        if cmp -s "../first/$page" "$page"; then
            echo "Could not disable startup code in $page" >&2
            exit 1
        fi
        update_checksums
    )
    if release/verify.sh "${profile[@]}" "$scratch/second" >"$scratch/log" 2>&1; then
        echo "verification accepted a disabled startup script in $page" >&2
        exit 1
    fi
    grep -Fx "Bundled page differs from the source build: $page" "$scratch/log"
    cp "$scratch/first/$page" "$scratch/second/"
done
# Opposite vertical inputs on the final step cancel. Every observation
# still matches, including the two boundaries after the replay ends.
(
    cd "$scratch"
    export TMPDIR="$PWD/tmp" BLOOD_OFFLINE=1 XDG_CACHE_HOME="$PWD/cache"
    tar -xzf second/framewake-linux-x86_64.tar.gz framewake-linux-x86_64/framewake
    framewake-linux-x86_64/framewake new detour --template minimal
    cd detour
    sed -i 's/x: 280, y: 48/x: 284, y: 48/
            s/DEMO_TICKS: u64 = 124/DEMO_TICKS: u64 = 126/
            s/up: tick < 28/up: tick == 125 || tick < 28/
            s/down: tick >= 28/down: tick == 125 || tick >= 28/' game/game.blood
    blood build demo.main --release -o ../detour-demo
    cd ../second
    timeout 15 ../detour-demo --record > far-lantern.mote
    if cmp -s ../first/far-lantern.mote far-lantern.mote; then
        echo "The changed flight must contain different input" >&2
        exit 1
    fi
    timeout 15 ../detour-demo --diff ../first/far-lantern.mote far-lantern.mote > ../difference.json
    timeout 15 ../detour-demo --diff-at ../first/far-lantern.mote far-lantern.mote 126 > ../last.json
    timeout 15 ../detour-demo --next-gap ../first/far-lantern.mote far-lantern.mote 0 > ../gaps.json
    node --input-type=module - ../difference.json ../last.json ../gaps.json <<'JS'
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"

const diff = JSON.parse(readFileSync(process.argv[2], "utf8"))
const straight = {left: false, right: true, up: false, down: false}
assert.equal(diff.equal, false)
assert.equal(diff.shared_boundaries, 127)
assert.equal(diff.state.count, 0)
assert.deepEqual(diff.input, {
    first: 126, last: 126, count: 1, left: straight, right: {...straight, up: true, down: true},
})
assert.deepEqual(JSON.parse(readFileSync(process.argv[4], "utf8")), {
    from: 0, common_through: 126, position: null, state: null,
})
const state = {tick: 126, x: 276, y: 48, lit: 7}
assert.deepEqual(JSON.parse(readFileSync(process.argv[3], "utf8")), {
    boundary: 126, input_equal: false, state_equal: true,
    left: {state, input: diff.input.left}, right: {state, input: diff.input.right},
})
JS
    update_checksums
)
if release/verify.sh "${profile[@]}" "$scratch/second" >"$scratch/log" 2>&1; then
    echo "verification accepted a different Mote flight" >&2
    exit 1
fi
grep -Fx "Mote recording differs from the far lantern demo" "$scratch/log"
cp "$scratch/first/far-lantern.mote" "$scratch/second/"
# Extra whitespace preserves the replay but changes the native bytes.
(
    cd "$scratch/second"
    echo >> firefly-assist.json
    update_checksums
)
if release/verify.sh "${profile[@]}" "$scratch/second" >"$scratch/log" 2>&1; then
    echo "verification accepted modified Firefly evidence" >&2
    exit 1
fi
grep -Fx "Firefly evidence differs from the native assist example" "$scratch/log"
echo "Repeated builds match. Verification rejected disabled startup code and modified evidence."
