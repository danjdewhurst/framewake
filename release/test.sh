#!/bin/bash
# Exercise the release commands from the repository root with relative paths.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p target
scratch=$(mktemp -d target/release-test.XXXXXXXX)
trap 'rm -rf "$scratch"' EXIT
mkdir "$scratch/bin" "$scratch/tmp"
ln -s "$(realpath "$(command -v blood)")" "$scratch/bin/blood"
export PATH="$scratch/bin:$PATH"
export TMPDIR="$scratch/tmp"

python3 release/build.py "$scratch/first"
release/verify.sh "$scratch/first"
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
grep -F 'target/crossing.html' "$scratch/log"
echo "Repeated builds match. Verification rejected disabled startup code."
