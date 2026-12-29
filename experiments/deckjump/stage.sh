#!/usr/bin/env bash
# Assemble the private, pinned Blood workspace for the jump tools.
set -euo pipefail
work=$1
bin="$work/bin"
cd "$(dirname "$0")"
here=$PWD
mkdir "$bin"
packages=(../../engine ../controller3d ../stage3d ../gantry ../gantry/headless ../assets3d ../deckjump cli)
case "$2" in
    headless) ;;
    jumpview) packages+=(../gantryart ../deckview ../jumpview) ;;
    *) exit 2 ;;
esac
members='"scene3d"'
for package in "${packages[@]}"; do
    name=${package##*/}
    mkdir "$work/$name"
    cp "$package"/*.blood "$work/$name/"
    members+=", \"$name\""
done
# As in Gantry, import the scene store without its standalone benchmark.
mkdir "$work/scene3d"
cp ../scene3d/{world,world_tests}.blood "$work/scene3d/"
echo 'Package { name: "scene3d", deps: [], caps: [] }' > "$work/scene3d/package.blood"
sed -i '/^    toolchain: "0.0.25"$/d' "$work/assets3d/package.blood"
if [[ $2 == jumpview ]]; then
    sed -i '/^    toolchain: "0.0.25"$/d' "$work/gantryart/package.blood"
fi
cp ../gantry/blood-lint.json "$work/"
printf 'Workspace { toolchain: "0.0.25", members: [%s] }\n' "$members" > "$work/workspace.blood"

cp ../assets3d/fixtures/{*.glb,grid.png} "$bin/"
for name in original visual trial beacon; do
    python3 -B ../assets3d/convert.py "$bin/$name.glb" "$bin/$name.pack"
done
(cd "$bin" && sha256sum -c "$here/../assets3d/fixtures/SHA256SUMS")
