#!/usr/bin/env bash
# Stage a private workspace for source builds and the Linux converter kit.
set -euo pipefail
[[ $# == 1 && -n $1 ]] || exit 2
work=$1
cd "$(dirname -- "$0")"
mkdir -- "$work"
for package in ../../engine ../../draw ../assets3d preview; do
    mkdir "$work/${package##*/}"
    cp "$package/"*.blood "$work/${package##*/}/"
done
# The staged asset package inherits the workspace pin.
sed -i '/^    toolchain: "0.0.25"$/d' "$work/assets3d/package.blood"
echo 'Workspace { toolchain: "0.0.25", members: ["engine", "draw", "assets3d", "preview"] }' > "$work/workspace.blood"
