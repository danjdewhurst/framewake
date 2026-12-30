#!/usr/bin/env bash
# The probes rebuild in place. Give viewerpack fresh paths on every build.
set -euo pipefail
app=$1
wasm=$2
page=$3
work=$(mktemp -d "$PWD/target/.viewerpack.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
cp "target/$wasm" "$work/"
# Reuse compiler work across incremental builds. Each invocation still
# builds the packer from source and writes fresh output files.
VIEWERPACK_DB="$PWD/target/.viewerpack-db" bash ../viewerpack/build.sh "$app" "$work"
for name in shaders.h "$page"; do
    dest="target/$name"
    if [[ -L $dest || ( -e $dest && ( ! -f $dest || ! -w $dest ) ) ]]; then
        echo "Cannot replace $dest" >&2
        exit 1
    fi
    if [[ -f $dest ]]; then chmod --reference="$dest" "$work/$name"; fi
done
mv -T "$work/shaders.h" target/shaders.h
mv -T "$work/$page" "target/$page"
