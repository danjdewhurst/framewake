#!/usr/bin/env bash
# Make one new self-contained HTML file, or refresh a private test build.
set -euo pipefail
unset CDPATH
input=
if [[ $# == 1 && $1 == /* && $1 != */ ]]; then
    page=$1
    [[ ! -e $page && ! -L $page ]] || { echo "Output already exists" >&2; exit 2; }
elif [[ $# == 2 && $1 == --bundle && $2 == /* && -d $2 ]]; then
    input=$2
    page=$input/deck.html
else
    echo "usage: bash viewer.sh NEW_ABSOLUTE_HTML | --bundle ABSOLUTE_BUILD_DIRECTORY" >&2
    exit 2
fi
cd "$(dirname "$0")"
[[ $(blood --version) == 'blood 0.0.25 '* ]]
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
work=$(mktemp -d "$(dirname "$page")/.viewer.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
if [[ -z $input ]]; then
    input=$work/scene
    bash stage.sh "$input"
    export BLOOD_WASM_LD
    BLOOD_WASM_LD=$(command -v wasm-ld)
    timeout 210 "${queue[@]}" blood build assets3d --release --emit cdylib \
        --target wasm32-unknown-unknown -o "$input/view.wasm"
fi
timeout 360 "${queue[@]}" bash ../viewerpack/build.sh assets3d "$work" "$input"
if [[ $1 == --bundle && ( -e $page || -L $page ) ]]; then
    [[ ! -L $page && -f $page ]] || { echo "Cannot replace $page" >&2; exit 1; }
    # Effective write access can override 0444 in a privileged build.
    mode=$(stat -c %a -- "$page")
    (( 8#$mode & 0222 )) && [[ -w $page ]] || { echo "Cannot write $page" >&2; exit 1; }
    chmod --reference="$page" "$work/deck.html"
    mv -T -- "$work/deck.html" "$page"
else
    ln -T -- "$work/deck.html" "$page"
fi
