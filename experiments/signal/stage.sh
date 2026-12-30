#!/usr/bin/env bash
# Copy just the Blood sources and the four existing game shaders.
set -euo pipefail
cd "$(dirname "$0")"
[[ $# == 1 && $1 == /* && ! -e $1 ]]
mkdir "$1"
members=
for package in ../../{engine,controller3d,scene3d,stage3d,camera3d,geometry3d,renderer3d,effects3d} \
               ../{gantry,gantryart,skyhook,skyview,signal}; do
    name=${package##*/}
    mkdir "$1/$name"
    cp "$package"/*.blood "$1/$name/"
    members+="${members:+, }\"$name\""
done
echo "Workspace { toolchain: \"0.0.25\", members: [$members] }" > "$1/workspace.blood"
echo '{"affine":["gantry.SceneIds","skyhook.Runs"]}' > "$1/blood-lint.json"
# orbit_scene uses Gantry's unshifted lens, like Jump View.
shader() {
    printf 'const %s: str = r#"%s\n' "$1" "${3:-}"
    cat "$2"
    printf '"#\n'
}
{
    echo 'namespace signal'
    shader YARD_VERTEX ../gantryart/vert.glsl '#define JUMP_SCENE'
    shader YARD_FRAGMENT ../gantryart/frag.glsl
    shader SKY_VERTEX ../skyview/vert.glsl
    shader SKY_FRAGMENT ../skyview/frag.glsl
} > "$1/signal/art.blood"
