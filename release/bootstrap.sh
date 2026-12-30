#!/usr/bin/env bash
# Compile the release packer from the same clean snapshot as each download.
set -euo pipefail
error() { printf '%s\n' "$1" >&2; exit 2; }
[[ $# == 2 && -n $2 ]] || exit 2
profile=$1
source_flags=()
extra=()
terminal=0
case $profile in
    2d) source_flags=(--2d) ;;
    full) ;;
    assets3d) terminal=1 ;;
    gantry) terminal=1; extra=(sha256sum) ;;
    glb) terminal=1; extra=(sed) ;;
    glb-viewer) terminal=1; extra=(sed wasm-ld sha256sum timeout readlink ln) ;;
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
if (( ! terminal )); then extra=(wasm-ld node); fi
if [[ $profile != assets3d ]]; then extra+=(strip readelf); fi
for command in bash git tar blood clang "${extra[@]}"; do
    type -P "$command" >/dev/null || error "missing tool: $command"
done
if (( ! terminal )); then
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
if [[ $profile == assets3d ]]; then git_dir=$(git rev-parse --absolute-git-dir); fi
export SOURCE_DATE_EPOCH=$epoch
echo "Building $commit"

work=$(mktemp -d "${TMPDIR:-/tmp}/framewake.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
bash release/source.sh "${source_flags[@]}" "$commit" "$work/source"
cd "$work/source"
mkdir target
(cd release/archive && blood build releasepack.main --release --frozen \
    --db "$work/source/target/pack-db" -o "$work/source/target/releasepack")

if [[ $profile == assets3d ]]; then
    # Read the selected Git blobs directly, even with export attributes.
    cd target
    GIT_DIR="$git_dir" ./releasepack --assets3d -- "$commit" "$epoch" "$dest"
    exit
fi
if [[ $profile == glb-viewer ]]; then
    # The viewer builds its own importer. Keep its cache and CPU settings
    # separate from the generic Linux binaries in the archive.
    (
        unset VIEWERPACK_DB
        export XDG_CACHE_HOME="$work/viewer-cache"
        bash experiments/assets3d/viewer.sh "$PWD/target/deck.html"
    )
fi
export XDG_CACHE_HOME="$work/cache"
# Generic Linux settings change Wasm output. Keep them in the native build.
(
    export BLOOD_CPU=generic BLOOD_DIRECT_LD=0
    export BLOOD_CC="$PWD/release/cc" BLOOD_RELEASE_CC="$PWD/release/cc"
    cd target
    if (( terminal )); then
        ./releasepack "--$profile" -- "$commit" "$epoch" "${compiler%/*}" "$dest"
    else
        ./releasepack --linux -- "$profile"
    fi
)
if (( ! terminal )); then
    bash release/assist/build.sh > target/firefly-assist.json
    cd target
    ./releasepack --downloads -- "$commit" "$epoch" "${compiler%/*}" "$profile" "$dest"
fi
