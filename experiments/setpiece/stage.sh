#!/usr/bin/env bash
# Copy just the Blood sources that Setpiece needs into a workspace of their own.
set -euo pipefail
cd "$(dirname "$0")"
[[ $# == 1 && $1 == /* && ! -e $1 ]]
mkdir "$1"
members=
for package in engine controller3d camera3d geometry3d scene3d renderer3d effects3d layout3d experiments/setpiece/{causeway,swift,view}; do
    mkdir -p "$1/$package"
    cp "../../$package"/*.blood "$1/$package/"
    members+="${members:+, }\"$package\""
done
echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > "$1/workspace.blood"
