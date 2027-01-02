#!/bin/sh
# Finish a git merge for one project folder that `wake level split` made.
# Usage, while a merge is open: WAKE=target/wake sh tools/merge_folder.sh FOLDER [--take AT=SIDE]...
set -eu
[ "$#" -ge 1 ] || { echo "usage: WAKE=PATH $0 FOLDER [--take AT=ours|theirs]..." >&2; exit 2; }
folder=${1%/}
shift
theirs=$(git rev-parse -q --verify MERGE_HEAD) || { echo "No merge is open. Start with: git merge --no-commit --no-ff BRANCH" >&2; exit 2; }
base=$(git merge-base HEAD "$theirs")
here=$(git rev-parse --show-prefix)
work=$(mktemp -d "${TMPDIR:-/tmp}/framewake-merge.XXXXXXXX")
for side in "base $base" "ours HEAD" "theirs $theirs"; do
    name=${side%% *}
    mkdir "$work/$name"
    # A merge can leave marks in the working files. Take each version from its commit.
    (cd "$(git rev-parse --show-toplevel)" && git archive "${side#* }" "$here$folder") | tar -x -C "$work/$name"
done
"${WAKE:-wake}" level merge "$work/base/$here$folder" "$work/ours/$here$folder" "$work/theirs/$here$folder" "$work/merged" --preview "$work/preview" "$@" || {
    status=$?
    echo "Nothing in $folder changed. Look at $work/preview" >&2
    exit "$status"
}
# The files that git left stay in this temporary folder until you delete it.
mv "$folder" "$work/before"
cp -R "$work/merged" "$folder"
git add -A -- "$folder"
echo "$folder has the merge. The files from before are in $work/before" >&2
