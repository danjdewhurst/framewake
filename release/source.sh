#!/bin/bash
# Use the same tracked inputs for the build and for independent page rebuilds.
set -euo pipefail
exclude=()
if [[ ${1-} == --2d ]]; then
    shift
    exclude=(':(exclude)experiments' ':(exclude,glob)*3d/**' ':(exclude)workspace.blood'
             ':(exclude)scaffold/skyhook.*' ':(exclude)scaffold/asset_glb.in'
             ':(exclude)scaffold/asset_cli.in' ':(exclude)scaffold/asset_workspace.in'
             ':(exclude)scaffold/commands_full.txt' ':(exclude)scaffold/full.blood')
fi
[[ $# == 2 && $1 =~ ^[a-f0-9]{40}$ ]] || { echo "usage: $0 [--2d] COMMIT NEW-DIRECTORY" >&2; exit 1; }
mkdir -- "$2"
git -C "$(dirname "$0")/.." archive "$1" -- . "${exclude[@]}" | tar -xf - -C "$2"
if (( ${#exclude[@]} )); then
    cp "$2/release/workspace_2d.in" "$2/workspace.blood"
fi
