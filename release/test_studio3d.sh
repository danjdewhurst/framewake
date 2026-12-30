#!/usr/bin/env bash
# Run from a clean checkout. Compare two private builds and exercise only
# the trusted executables produced here.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p target
work=$(mktemp -d target/studio3d-test.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/tmp" "$work/unpacked"
package=framewake-studio3d-experimental-linux-x86_64

# The packer must work without Python, Node or browser tooling.
mkdir "$work/bin" "$work/home"
for name in bash sh env cat cp dirname git mkdir mktemp mv realpath rm sed tar uname \
            blood clang ld ld.lld strip readelf wasm-ld sha256sum readlink base64 find sort xargs cut; do
    tool=$(type -P "$name")
    [[ $tool == /* ]] || tool="$PWD/$tool"
    ln -s "$tool" "$work/bin/$name"
done
XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}" HOME="$PWD/$work/home" PATH="$work/bin" \
    bash release/studio3d.sh "$work/first"
if bash release/studio3d.sh "$work/first" 2>"$work/error"; then
    echo 'Replaced an existing directory' >&2
    exit 1
fi
grep -Fq 'destination already exists' "$work/error"
(umask 077; TMPDIR="$work/tmp" bash release/studio3d.sh "$work/second")
diff -r "$work/first" "$work/second"
verify=(uv run --offline --no-project --with playwright python -EB release/verify_studio3d.py)
"${verify[@]}" "$work/first"
(cd "$work/first" && sha256sum -c SHA256SUMS)
tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked"
(
    cd "$work/unpacked/$package"
    ./studio-evidence compare example.sobs
    ./studio-evidence capture example.fws replay.sobs
    cmp example.sobs replay.sobs
    rm replay.sobs
)

reject() {
    if "${verify[@]}" "$work/second" 2>"$work/error"; then
        echo "Accepted a changed download. Expected $1" >&2
        exit 1
    fi
    grep -Fq "$1" "$work/error"
}
printf . >> "$work/second/SHA256SUMS"
reject 'Invalid SHA256SUMS'

# Repack with a fresh outer checksum to exercise content checks too.
replace() {
    printf . > "$work/unpacked/$package/$1"
    (
        cd "$work/second"
        tar -czf "$package.tar.gz" -C ../unpacked "$package"
        sha256sum "$package.tar.gz" > SHA256SUMS
    )
    reject "$2"
    tar -xzpf "$work/first/$package.tar.gz" -C "$work/unpacked" "$package/$1"
}
replace NOTICES.txt 'Wrong combined notices'
replace example.fws 'Wrong Studio project'
replace example.sobs 'Wrong reference capture'
replace original.pack 'Wrong converted deck'
echo 'Studio 3D downloads reproduced. Rejected damaged manifest, notices, project, capture and deck.'
