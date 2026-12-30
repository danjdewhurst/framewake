#!/usr/bin/env bash
# Build the offline downloads from a clean local commit.
set -euo pipefail
usage="usage: bash release/build.sh [--2d] NEW-DIRECTORY"
refuse() { printf '%s\n' "$usage" >&2; exit 2; }
profile=full
dest=
while (( $# )); do
    case $1 in
        --2d) profile=2d ;;
        -h|--help)
            echo "$usage"
            echo "  --2d    omit the experimental 3D packages, templates and commands"
            exit 0 ;;
        --) [[ $# == 2 && -z $dest ]] || refuse; dest=$2; break ;;
        -?*) refuse ;;
        *) [[ -n $1 && -z $dest ]] || refuse; dest=$1 ;;
    esac
    shift
done
[[ -n $dest ]] || refuse
exec bash "$(dirname -- "$0")/bootstrap.sh" "$profile" "$dest"
