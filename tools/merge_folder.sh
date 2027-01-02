#!/bin/sh
# Finish a git merge for one project folder that `wake level split` made.
# Usage, while a merge is open: WAKE=target/wake sh tools/merge_folder.sh FOLDER [--take AT=SIDE]...
set -eu
[ "$#" -ge 1 ] || { echo "usage: WAKE=PATH $0 FOLDER [--take AT=ours|theirs]..." >&2; exit 2; }
folder=${1%/}
shift
# A name with a star or a colon is a name here, and no pattern of git.
export GIT_LITERAL_PATHSPECS=1
theirs=$(git rev-parse -q --verify MERGE_HEAD) || { echo "No merge is open. Start with: git merge --no-commit --no-ff BRANCH" >&2; exit 2; }
base=$(git merge-base HEAD "$theirs")
here=$(git rev-parse --show-prefix)
# The merge takes each version from its commit. So look for work that is in no commit.
# A file with marks is the work of git.
marked=$(git ls-files --unmerged -- "$folder" | cut -f 2 | sort -u)
loose=$(git diff --relative --name-only -- "$folder" | grep -vxF -e "$marked" || true; git ls-files --others -- "$folder")
[ -z "$loose" ] || { printf 'These files have changes that are in no commit. Nothing changed.\n%s\n' "$loose" >&2; exit 2; }
# It is in the folder of git, so it is on the same disk and in no commit.
work=$(mktemp -d "$(git rev-parse --absolute-git-dir)/framewake-merge.XXXXXXXX")
for side in "base $base" "ours HEAD" "theirs $theirs"; do
    mkdir "$work/${side%% *}"
    git archive -o "$work/part.tar" "${side#* }:$here$folder"
    tar -x -C "$work/${side%% *}" -f "$work/part.tar"
done
"${WAKE:-wake}" level merge "$work/base" "$work/ours" "$work/theirs" "$work/merged" --preview "$work/preview" "$@" || {
    status=$?
    echo "Nothing in $folder changed. Look at $work/preview" >&2
    exit "$status"
}
# The new folder is complete, and has been read again. Until git has it, any failure puts the
# old one back. If the computer stops in between, the old one is whole at this path.
echo "The files from before go to $work/before" >&2
restore() {
    status=$?
    trap - EXIT
    [ -d "$work/before" ] || exit "$status"
    [ ! -e "$folder" ] || mv -- "$folder" "$work/failed"
    mv -- "$work/before" "$folder"
    echo "This failed. $folder is as it was." >&2
    exit "$status"
}
trap restore EXIT
trap 'exit 130' HUP INT TERM
mv -- "$folder" "$work/before"
mv -- "$work/merged" "$folder"
git add -A -- "$folder"
trap - EXIT HUP INT TERM
echo "$folder has the merge." >&2
