#!/usr/bin/env bash
# Copy just the Blood sources and the four shaders of the two games.
set -euo pipefail
cd "$(dirname "$0")"
[[ $# == 1 && $1 == /* && ! -e $1 ]]
mkdir "$1"
members=
for package in engine births controller3d scene3d stage3d camera3d geometry3d renderer3d effects3d particles3d particles3d/draw \
               experiments/{gantry,gantryart,skyhook,skyview,cinders}; do
    mkdir -p "$1/$package"
    cp "../../$package"/*.blood "$1/$package/"
    members+="${members:+, }\"$package\""
done
echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > "$1/workspace.blood"
echo '{"affine":["gantry.SceneIds","skyhook.Runs"]}' > "$1/blood-lint.json"
shader() {
    printf 'const %s: str = r#"%s\n' "$1" "${3:-}"
    cat "$2"
    printf '"#\n'
}
{
    echo 'namespace cinders'
    shader YARD_VERTEX ../gantryart/vert.glsl '#define JUMP_SCENE'
    shader YARD_FRAGMENT ../gantryart/frag.glsl
    shader SKY_VERTEX ../skyview/vert.glsl
    shader SKY_FRAGMENT ../skyview/frag.glsl
} > "$1/experiments/cinders/art.blood"
