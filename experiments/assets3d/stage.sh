#!/usr/bin/env bash
# Build only in a new private directory. Neither the importer nor the
# source exports are part of a game distribution.
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo "usage: bash stage.sh NEW_ABSOLUTE_DIRECTORY" >&2; exit 2; }
out=$1
cd "$(dirname "$0")"
[[ $(blood --version) == 'blood 0.0.25 '* ]]
mkdir -- "$out"
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
queue=()
if [[ -x "$HOME/.local/bin/aiq" ]]; then queue=("$HOME/.local/bin/aiq" run --); fi
(cd importer && timeout 210 "${queue[@]}" blood build glb.main --release -o "$out/glb")
cp fixtures/{*.glb,grid.png} "$out/"
for name in original visual trial beacon; do
    "$out/glb" "$out/$name.glb" "$out/$name.pack"
done
sums="$PWD/fixtures/SHA256SUMS"
(cd "$out" && sha256sum -c "$sums")
