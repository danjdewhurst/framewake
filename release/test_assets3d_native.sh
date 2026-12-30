#!/bin/bash
# Test the committed source kit without changing the caller's checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p target
work=$(mktemp -d "$PWD/target/assets3d-native.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/bin" "$work/home" "$work/other tmp"
git clone -q --local --no-hardlinks . "$work/source"

# Keep the cached official packages but exclude external packaging tools.
for name in bash sh env cat cp dirname git mkdir mktemp mv realpath rm tar uname \
            blood clang ld; do
    tool=$(type -P "$name")
    [[ $tool == /* ]] || tool="$PWD/$tool"
    ln -s "$tool" "$work/bin/$name"
done
if tool=$(type -P ld.lld); then
    [[ $tool == /* ]] || tool="$PWD/$tool"
    ln -s "$tool" "$work/bin/ld.lld"
fi
export BLOOD_OFFLINE=1 XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}"
cd "$work/source"
# git archive treats this file as optional. Our download contract does not.
echo 'experiments/assets3d/fixtures/grid.png export-ignore' > .git/info/attributes
assemble() {
    HOME="$work/home" PATH="$work/bin" bash release/assets3d.sh "$1"
}
assemble "$work/first"
(umask 077; TMPDIR="$work/other tmp" assemble "$work/second kit")
diff -r "$work/first" "$work/second kit"

# Compression may differ. The entire uncompressed tar must match.
python3 -EBS release/assets3d.py verify "$work/first"
python3 -EBS release/assets3d.py build "$work/reference"
archive=framewake-assets3d-experimental.tar.gz
gzip -dc "$work/reference/$archive" > "$work/reference.tar"
gzip -dc "$work/first/$archive" | cmp - "$work/reference.tar"

reject() {
    if assemble "$1" 2>"$work/error"; then
        echo "Unexpectedly built $1" >&2
        exit 1
    fi
    grep -Fq "$2" "$work/error"
}
printf 'keep\n' > "$work/file"
ln -s missing "$work/link"
for path in first file link; do
    reject "$work/$path" 'destination already exists'
done
diff -r "$work/first" "$work/second kit"
printf 'keep\n' | cmp - "$work/file"
[[ $(readlink "$work/link") == missing && ! -e $work/missing ]]

printf . >> experiments/assets3d/convert.py
reject "$work/dirty" 'commit or set aside local changes first'
[[ ! -e $work/dirty && ! -L $work/dirty ]]
echo 'Native source kits reproduced, matched Python and rejected occupied paths and dirty source.'
