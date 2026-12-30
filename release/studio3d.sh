#!/usr/bin/env bash
# Build only the experimental Studio 3D kit.
set -euo pipefail

usage="usage: bash release/studio3d.sh NEW-DIRECTORY"
error() { printf '%s\n' "$1" >&2; exit 2; }
if [[ $# == 1 && ( $1 == -h || $1 == --help ) ]]; then echo "$usage"; exit 0; fi
if [[ ${1-} == -- ]]; then shift
elif [[ ${1-} == -* ]]; then error "$usage"; fi
[[ $# == 1 && -n $1 ]] || error "$usage"
exec bash "$(dirname -- "$0")/bootstrap.sh" studio3d "$1"
