#!/usr/bin/env bash
# Stage the exact commit and its packer before entering the private build.
set -euo pipefail

usage="usage: bash release/gantry.sh NEW-DIRECTORY"
error() { printf '%s\n' "$1" >&2; exit 2; }
if [[ $# == 1 && ( $1 == -h || $1 == --help ) ]]; then echo "$usage"; exit 0; fi
if [[ ${1-} == -- ]]; then shift
elif [[ ${1-} == -* ]]; then error "$usage"; fi
[[ $# == 1 && -n $1 ]] || error "$usage"
here=$(pwd -P)
dest=$1
[[ $dest == /* ]] || dest="$here/$dest"
[[ ! -e "$dest" && ! -L "$dest" ]] || error "destination already exists: $dest"
[[ $OSTYPE == linux* && $(uname -m) == x86_64 ]] || error "build on Linux x86-64"

# Resolve relative searches from the caller, including the empty PATH
# entry. Keep links and .. in their original lookup order.
search="$PATH:"
paths=()
while [[ -n $search ]]; do
    part=${search%%:*}
    search=${search#*:}
    [[ $part == /* ]] || part="$here/$part"
    paths+=("$part")
done
PATH=$(IFS=:; printf %s "${paths[*]}")
if [[ -n ${TMPDIR:-} ]]; then TMPDIR=$(realpath -e -- "$TMPDIR"); fi
unset CDPATH BLOOD_CPU
export LC_ALL=C BLOOD_OFFLINE=1 GIT_NO_LAZY_FETCH=1 GIT_NO_REPLACE_OBJECTS=1
for command in bash git tar blood clang strip readelf sha256sum; do
    type -P "$command" >/dev/null || error "missing tool: $command"
done
compiler=$(realpath -e -- "$(type -P blood)")
[[ $(blood --version) == 'blood 0.0.25 '* ]] || error "use Blood 0.0.25"
cd -P -- "$(dirname -- "$0")/.."
changes=$(git status --porcelain --untracked-files=normal)
[[ -z $changes ]] || error "commit or set aside local changes first"
read -r commit epoch < <(git log -1 --format='%H %ct')
export SOURCE_DATE_EPOCH=$epoch
echo "Building $commit"

work=$(mktemp -d "${TMPDIR:-/tmp}/gantry.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
bash release/source.sh "$commit" "$work/source"
cd "$work/source"
mkdir target
(cd release/archive && blood build releasepack.main --release --frozen \
    --db "$work/source/target/pack-db" -o "$work/source/target/releasepack")

export XDG_CACHE_HOME="$work/cache" BLOOD_CPU=generic BLOOD_DIRECT_LD=0
export BLOOD_CC="$PWD/release/cc" BLOOD_RELEASE_CC="$PWD/release/cc"
cd target
./releasepack --gantry -- "$commit" "$epoch" "${compiler%/*}" "$dest"
