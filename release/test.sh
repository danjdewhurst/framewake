#!/bin/bash
# Exercise the release commands from the repository root with relative paths.
set -euo pipefail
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

# No absolute fallback paths. The first file named blood is not executable.
(
    relative=$(python3 -c 'import os; print(os.pathsep.join(os.path.relpath(p or ".") for p in os.get_exec_path()))')
    export PATH="$scratch/shadow:$scratch/missing/../bin:$scratch/current/../bin:$relative"
    node studio/bundle.mjs
    python3 release/build.py "$scratch/first"
    release/verify.sh "$scratch/first"
)
(umask 077; TMPDIR="$scratch" python3 release/build.py "$scratch/second")
diff -r "$scratch/first" "$scratch/second"

# Simulate a broken bundle whose checksums still match and whose Wasm still runs.
(
    cd "$scratch/second"
    sed -i 's/<script type="module">/<script type="text\/plain">/' crossing.html
    sha256sum framewake.html crossing.html tidewatch.html framewake-linux-x86_64.tar.gz > SHA256SUMS
    sha256sum -c SHA256SUMS
)
if release/verify.sh "$scratch/second" >"$scratch/log" 2>&1; then
    echo "verification accepted a disabled startup script" >&2
    exit 1
fi
grep -Fx 'Bundled page differs from the source build: crossing.html' "$scratch/log"
echo "Repeated builds match. Verification rejected disabled startup code."
