#!/usr/bin/env bash
# Assemble the private, pinned Blood workspace for the jump tools.
set -euo pipefail
work=$1
bin="$work/bin"
cd "$(dirname "$0")"
packages=(../../engine ../../controller3d ../../scene3d ../../stage3d ../gantry ../gantry/headless ../assets3d ../deckjump cli)
case "$2" in
    headless) ;;
    jumpview) packages+=(../gantryart ../deckview ../jumpview) ;;
    *) exit 2 ;;
esac
members=''
for package in "${packages[@]}"; do
    name=${package##*/}
    mkdir "$work/$name"
    cp "$package"/*.blood "$work/$name/"
    members+="${members:+, }\"$name\""
done
sed -i '/^    toolchain: "0.0.25"$/d' "$work/assets3d/package.blood"
if [[ $2 == jumpview ]]; then
    sed -i '/^    toolchain: "0.0.25"$/d' "$work/gantryart/package.blood"
fi
cp ../gantry/blood-lint.json "$work/"
printf 'Workspace { toolchain: "0.0.25", members: [%s] }\n' "$members" > "$work/workspace.blood"

bash ../assets3d/stage.sh "$bin"
