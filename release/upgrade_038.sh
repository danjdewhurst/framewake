#!/bin/bash
# Prepare a sibling copy of a trusted 0.38 project. Do not build or run the game.
set -euo pipefail
unset CDPATH
if [[ $# != 5 || ! -f $1 || ! -f $2 || ! -x $2 || ! -d $4 ||
      $5 == "" || $5 == */* || $5 == . || $5 == .. ]]; then
    echo "usage: $0 ARCHIVE_038 NEW_FRAMEWAKE TEMPLATE PROJECT NEW_SIBLING_NAME" >&2
    exit 2
fi
case $3 in
    firefly|minimal) shared=(vendor) ;;
    windpost) shared=(vendor studio LICENSE) ;;
    *) echo "Expected firefly, minimal or windpost" >&2; exit 2 ;;
esac
# Resolve once, before staging. The destination and scratch space are
# siblings, so the copy never enters its own output or crosses filesystems.
IFS= read -r -d '' project < <(realpath -ze -- "$4")
IFS= read -r -d '' requested < <(realpath -zs -- "$4")
if [[ -L $requested || ! $requested -ef $project ]]; then
    echo "Use the actual project directory so the trial is beside it." >&2
    exit 1
fi
IFS= read -r -d '' generator < <(realpath -ze -- "$2")
[[ $project != / && -f $project/workspace.blood ]] || { echo "Expected a game project" >&2; exit 1; }
parent=${project%/*}
dest=$parent/$5
if [[ -e $dest || -L $dest ]]; then echo "Destination already exists" >&2; exit 1; fi
tmp=$(mktemp -d -- "$parent/.framewake-upgrade.XXXXXXXX")
cleanup() {
    # cp -a may have preserved read-only directories. Only the unpublished
    # copy needs write permission to remove their contents on failure.
    if [[ -d $tmp/game ]]; then chmod -R u+rwX -- "$tmp/game" || true; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
bash "$(dirname "$0")/extract_038.sh" "$1" "$tmp/kit"
env -i PATH= "$tmp/kit/framewake-linux-x86_64/framewake" new "$tmp/old" --template "$3" >/dev/null
env -i PATH= "$generator" new "$tmp/new" --template "$3" >/dev/null

# Check types before reading any game files. A link could write back to
# the original via the trial, and comparing a named pipe could block.
find "$project" -mindepth 1 -maxdepth 1 ! -name .git ! -name .blood ! -name target \
    -print0 > "$tmp/entries"
while IFS= read -r -d '' entry; do
    unsafe=$(find "$entry" ! -type d ! -type f -printf x -quit)
    if [[ -n $unsafe ]]; then
        echo "Link or special file under ${entry##*/}. Use a plain source copy." >&2
        exit 1
    fi
done < "$tmp/entries"

# Game sources can change. Updated libraries require the original workspace
# layout and an unmodified vendor tree, including the browser helpers.
for part in workspace.blood "${shared[@]}"; do
    # With one directory and one file, diff can compare a same-named
    # child of the directory instead. Check the types first.
    # The copy loop uses the actual directory entry, including its case.
    if ! LC_ALL=C grep -Fxzq -- "$project/$part" "$tmp/entries" ||
       [[ -d $tmp/old/$part && ! -d $project/$part ]] ||
       [[ -f $tmp/old/$part && ! -f $project/$part ]] ||
       ! diff -qr --no-dereference -- "$tmp/old/$part" "$project/$part" >&2; then
        echo "Conflict in $part. Keep the project and merge those changes by hand." >&2
        exit 1
    fi
    if [[ -L $tmp/new/$part ]] ||
       [[ -d $tmp/old/$part && ! -d $tmp/new/$part ]] ||
       [[ -f $tmp/old/$part && ! -f $tmp/new/$part ]]; then
        echo "Missing or incompatible $part in the new template." >&2
        exit 1
    fi
done
# The only workspace change supported by this migration is the exporter.
sed '/^    members: \[$/a\        "vendor/webexport",' "$tmp/old/workspace.blood" > "$tmp/expected"
cmp "$tmp/expected" "$tmp/new/workspace.blood" || {
    echo "The new template needs a different workspace. Review it manually." >&2
    exit 1
}

# Preserve the dependency of the project's own 0.38 web/build.mjs.
bundle=vendor/studio/bundle.mjs
if [[ $3 == windpost ]]; then
    bundle=studio/bundle.mjs
    # Keep the game's own bridge and JS. The 0.38 workshop never called
    # the two new jump reports. Adjust only the trial's exporter contract.
    contract=$tmp/new/vendor/webexport/wasm.blood
    sed -i '/^        "windpost" => {$/,/^        }$/ {
        s/ post_jump\>//g
        s/ post_reduce_jump\>//g
    }' "$contract"
fi
cp -- "$tmp/old/$bundle" "$tmp/new/$bundle"
shared+=(workspace.blood)
mkdir -m 700 "$tmp/game"
while IFS= read -r -d '' entry; do
    name=${entry##*/}
    for part in "${shared[@]}"; do
        if [[ $name == "$part" ]]; then entry=$tmp/new/$part; break; fi
    done
    cp -a --reflink=auto -- "$entry" "$tmp/game/"
done < "$tmp/entries"
# GNU mv -n can exit successfully when another writer claims the name.
mv -nT -- "$tmp/game" "$dest"
if [[ -e $tmp/game ]]; then echo "Destination already exists" >&2; exit 1; fi
printf 'Prepared %s\n' "$dest"
