#!/bin/bash
# Use local builds only. Verification executes both archived tools.
set -euo pipefail
viewer=0
if [[ $# == 1 && $1 == --viewer ]]; then viewer=1
elif [[ $# != 0 ]]; then echo "usage: bash release/test_glb.sh [--viewer]" >&2; exit 2; fi
cd "$(dirname "$0")/.."
mkdir -p target
work=$(mktemp -d target/glb-test.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/bin" "$work/tmp" "$work/home" "$work/extract"
package=framewake-glb-experimental-linux-x86_64

for name in bash sh env cat cp dirname git mkdir mktemp mv realpath rm sed tar uname \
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
    PATH= ./asset-preview preview light.pack light.png
    test -s light.png
    mkdir results
    (cd results
        cp ../fixtures/* .
        for name in beacon original visual trial; do
            PATH= ../glb build "$name.glb" "$name.pack" > /dev/null
        done
        sha256sum -c SHA256SUMS
    )
    cmp light.pack results/beacon.pack
    rm -r -- results light.pack light.png check.json build.json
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
for tool in glb asset-preview; do
    chmod 644 "$root/$tool"
    reject_change "Invalid file: $package/$tool"
    chmod 755 "$root/$tool"
done
printf . >> "$root/README.md"
reject_change 'Wrong GLB guide'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/extract" "$package/README.md"
cp "$root/fixtures/visual.glb" "$root/fixtures/original.glb"
reject_change 'Wrong fixture: fixtures/original.glb'
tar -xzpf "$work/first/$package.tar.gz" -C "$work/extract" "$package/fixtures/original.glb"
for tool in glb asset-preview; do
    printf . > "$root/$tool"
    reject_change 'readelf'
    tar -xzpf "$work/first/$package.tar.gz" -C "$work/extract" "$package/$tool"
done
echo 'GLB kits reproduced. Verification rejected changed modes, guide, model and executables.'

if (( viewer )); then
    if PATH="$work/bin" bash release/glb.sh --viewer "$work/missing" 2>"$work/error"; then exit 1; fi
    grep -q 'missing tool: wasm-ld' "$work/error"
    test ! -e "$work/missing"

    # Keep Python and Node off the build PATH. The optional page must not
    # change a single byte of the native download from the same checkout.
    for name in wasm-ld sha256sum timeout readlink ln; do
        tool=$(type -P "$name")
        [[ $tool == /* ]] || tool="$PWD/$tool"
        ln -s "$tool" "$work/bin/$name"
    done
    XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}" HOME="$PWD/$work/home" PATH="$work/bin" \
        bash release/glb.sh --viewer "$work/with page"
    cmp "$work/first/$package.tar.gz" "$work/with page/$package.tar.gz"
    (umask 077; TMPDIR="$work/tmp" bash release/glb.sh --viewer "$work/rebuilt")
    diff -r "$work/with page" "$work/rebuilt"
    # The verifier changes directories. Every build tool is on a relative PATH.
    python=$(type -P python3)
    PATH="$work/bin" "$python" -B release/verify_glb.py --viewer "$work/with page"

    reject_viewer() {
        if python3 -B release/verify_glb.py --viewer "$work/rebuilt" 2>"$work/error"; then exit 1; fi
        grep -Fq "$1" "$work/error"
    }
    mv "$work/rebuilt/deck.html" "$work/saved"
    ln -s ../saved "$work/rebuilt/deck.html"
    reject_viewer 'Expected only SHA256SUMS'
    mv -T "$work/saved" "$work/rebuilt/deck.html"
    (cd "$work/rebuilt"; sha256sum deck.html "$package.tar.gz" > SHA256SUMS)
    reject_viewer 'Invalid SHA256SUMS'
    (cd "$work/rebuilt"; printf . >> deck.html; sha256sum "$package.tar.gz" deck.html > SHA256SUMS)
    reject_viewer 'deck.html differs from the source build'
    echo 'The viewer reproduced offline. Verification rejected a link, a reordered manifest and a rehashed edit.'
fi
