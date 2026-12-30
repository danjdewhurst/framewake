#!/usr/bin/env bash
# Private entry shared by build.sh and gantry.sh. Compile the release packer
# from the same clean source snapshot as the games.
set -euo pipefail
error() { printf '%s\n' "$1" >&2; exit 2; }
[[ $# == 2 && -n $2 ]] || exit 2
profile=$1
source_flags=()
case $profile in
    2d) source_flags=(--2d) ;;
    full|gantry) ;;
    *) exit 2 ;;
esac
unset CDPATH BLOOD_CPU
source "$(dirname -- "$0")/paths.sh"
framewake_anchor_paths
here=$PWD
dest=$2
[[ $dest == /* ]] || dest="$here/$dest"
[[ ! -e "$dest" && ! -L "$dest" ]] || error "destination already exists: $dest"
[[ $OSTYPE == linux* && $(uname -m) == x86_64 ]] || error "build on Linux x86-64"

export LC_ALL=C BLOOD_OFFLINE=1 GIT_NO_LAZY_FETCH=1 GIT_NO_REPLACE_OBJECTS=1
extra=(wasm-ld node)
if [[ $profile == gantry ]]; then extra=(sha256sum); fi
for command in bash git tar blood clang strip readelf "${extra[@]}"; do
    type -P "$command" >/dev/null || error "missing tool: $command"
done
if [[ $profile != gantry ]]; then
    BLOOD_WASM_LD=$(type -P wasm-ld)
    export BLOOD_WASM_LD
fi
IFS= read -r -d '' compiler < <(realpath -ez -- "$(type -P blood)") || error "missing compiler"
version=$(blood --version) || error "cannot read Blood version"
[[ $version == 'blood 0.0.25 '* || $version == 'blood 0.0.25' ]] || error "use Blood 0.0.25"
cd -P -- "$(dirname -- "$0")/.."
changes=$(git status --porcelain --untracked-files=normal)
[[ -z $changes ]] || error "commit or set aside local changes first"
revision=$(git log -1 --format='%H %ct') || error "cannot read source revision"
read -r commit epoch <<< "$revision"
export SOURCE_DATE_EPOCH=$epoch
echo "Building $commit"

work=$(mktemp -d "${TMPDIR:-/tmp}/framewake.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
bash release/source.sh "${source_flags[@]}" "$commit" "$work/source"
cd "$work/source"
mkdir target
(cd release/archive && blood build releasepack.main --release --frozen \
    --db "$work/source/target/pack-db" -o "$work/source/target/releasepack")

export XDG_CACHE_HOME="$work/cache"
# Generic Linux settings change Wasm output. Keep them in the native build.
(
    export BLOOD_CPU=generic BLOOD_DIRECT_LD=0
    export BLOOD_CC="$PWD/release/cc" BLOOD_RELEASE_CC="$PWD/release/cc"
    cd target
    if [[ $profile == gantry ]]; then
        ./releasepack --gantry -- "$commit" "$epoch" "${compiler%/*}" "$dest"
    else
        ./releasepack --linux -- "$profile"
    fi
)
if [[ $profile != gantry ]]; then
    bash release/assist/build.sh > target/firefly-assist.json
    cd target
    ./releasepack --downloads -- "$commit" "$epoch" "${compiler%/*}" "$profile" "$dest"
fi
