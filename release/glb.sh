#!/usr/bin/env bash
# Build only the experimental native GLB converter and preview kit.
set -euo pipefail

usage="usage: bash release/glb.sh NEW-DIRECTORY"
error() { printf '%s\n' "$1" >&2; exit 2; }
if [[ $# == 1 && ( $1 == -h || $1 == --help ) ]]; then echo "$usage"; exit 0; fi
if [[ ${1-} == -- ]]; then shift
elif [[ ${1-} == -* ]]; then error "$usage"; fi
[[ $# == 1 && -n $1 ]] || error "$usage"
exec bash "$(dirname -- "$0")/bootstrap.sh" glb "$1"
