#!/usr/bin/env bash
# Assemble the Python source kit without running the converter.
set -euo pipefail

usage="usage: bash release/assets3d.sh NEW-DIRECTORY"
if [[ $# == 1 && ( $1 == -h || $1 == --help ) ]]; then echo "$usage"; exit 0; fi
if [[ ${1-} == -- ]]; then shift
elif [[ ${1-} == -* ]]; then echo "$usage" >&2; exit 2; fi
[[ $# == 1 && -n $1 ]] || { echo "$usage" >&2; exit 2; }
exec bash "$(dirname -- "$0")/bootstrap.sh" assets3d "$1"
