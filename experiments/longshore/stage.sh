#!/usr/bin/env bash
# Copy just the Blood sources that Longshore needs into a workspace of their own.
set -euo pipefail
cd "$(dirname "$0")"
[[ $# == 1 && $1 == /* && ! -e $1 ]]
mkdir "$1"
members=
for package in engine controller3d camera3d geometry3d effects3d regions3d experiments/longshore/{game,make,make/cli,view}; do
    mkdir -p "$1/$package"
    cp "../../$package"/*.blood "$1/$package/"
    members+="${members:+, }\"$package\""
done
echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > "$1/workspace.blood"
