#!/bin/bash
# Use local builds only. Verification executes the archived converter.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p target
work=$(mktemp -d target/glb-test.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/bin" "$work/tmp" "$work/home" "$work/extract"
package=framewake-glb-experimental-linux-x86_64

for name in bash sh env cat cp dirname git mkdir mktemp mv realpath rm tar uname \
            blood clang ld ld.lld strip readelf; do
    tool=$(type -P "$name")
    [[ $tool == /* ]] || tool="$PWD/$tool"
    ln -s "$tool" "$work/bin/$name"
done

# No Python, Node, Wasm linker or external checksum program in the build.
XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}" HOME="$PWD/$work/home" PATH="$work/bin" \
    bash release/glb.sh "$work/first"
if bash release/glb.sh "$work/first" 2>"$work/error"; then exit 1; fi
grep -q 'destination already exists' "$work/error"
(umask 077; TMPDIR="$work/tmp" bash release/glb.sh "$work/second")
diff -r "$work/first" "$work/second"
python3 -B release/verify_glb.py "$work/first"
tar -xzpf "$work/first/$package.tar.gz" -C "$work/extract"
root=$work/extract/$package

# Exercise the quick start through an ordinary extractor and a closed PATH.
(
    cd "$root"
    PATH= ./glb check fixtures/beacon.glb > check.json
    PATH= ./glb build fixtures/beacon.glb light.pack > build.json
    cmp check.json build.json
    mkdir results
    (cd results
        cp ../fixtures/* .
        for name in beacon original visual trial; do
            PATH= ../glb build "$name.glb" "$name.pack" > /dev/null
        done
        sha256sum -c SHA256SUMS
    )
    cmp light.pack results/beacon.pack
    rm -r -- results light.pack check.json build.json
)

# Renew the checksum for every rejection. A valid manifest alone is insufficient.
reject_change() {
    (
        cd "$work/second"
        tar -czf "$package.tar.gz" -C ../extract "$package"
        sha256sum "$package.tar.gz" > SHA256SUMS
    )
    if python3 -B release/verify_glb.py "$work/second" 2>"$work/error"; then
        echo "Accepted a changed kit. Expected $1" >&2
        exit 1
    fi
    grep -Fq "$1" "$work/error"
}
chmod 644 "$root/glb"
reject_change "Invalid file: $package/glb"
chmod 755 "$root/glb"
printf . >> "$root/README.md"
reject_change 'Wrong GLB guide'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/extract" "$package/README.md"
cp "$root/fixtures/visual.glb" "$root/fixtures/original.glb"
reject_change 'Wrong fixture: fixtures/original.glb'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/extract" "$package/fixtures/original.glb"
printf . > "$root/glb"
reject_change 'readelf'
echo 'GLB kits reproduced. Verification rejected changed modes, guide, model and executable.'
