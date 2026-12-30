#!/usr/bin/env bash
# Exercise one trusted release build. The packaged programs run on this host.
set -euo pipefail
unset CDPATH BLOOD_CPU
source "$(dirname -- "$0")/paths.sh"
framewake_anchor_paths
usage="usage: bash release/test_candidate.sh [--2d] DOWNLOADS_038 TRUSTED_CANDIDATE"
if [[ $# == 1 && ( $1 == --help || $1 == -h ) ]]; then echo "$usage"; exit 0; fi
profile=()
if [[ ${1-} == --2d ]]; then profile=(--2d); shift; fi
[[ $# == 2 && -d $1 && -d $2 ]] || { echo "$usage" >&2; exit 2; }
IFS= read -r -d '' old < <(realpath -ez -- "$1")
IFS= read -r -d '' new < <(realpath -ez -- "$2")
[[ ! $old -ef $new ]] || { echo "Use separate download directories" >&2; exit 2; }
cd -P -- "$(dirname -- "$0")/.."
export BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1 GIT_NO_LAZY_FETCH=1 GIT_NO_REPLACE_OBJECTS=1
package=framewake-linux-x86_64
archive=$package.tar.gz
revision=$(git rev-parse HEAD)
check_source() {
    local changes head
    head=$(git rev-parse HEAD)
    changes=$(git status --porcelain --untracked-files=normal)
    [[ $head == "$revision" && -z $changes ]] || {
        echo "Use a clean, unchanged checkout of $revision" >&2
        exit 1
    }
}
check_source
printf 'Source %s, profile %s\n' "$revision" "${profile[0]:-full}"
blood --version
node --version
python3 --version
python3 -EB -c 'from importlib.metadata import version; print("Playwright", version("playwright"))'
uname -smr

# Pin the published manifest before using any of its paths. Remember both
# manifests so that a later replacement cannot pass the final check.
(
    cd "$old"
    echo '04517d2f3f7c3da172e2b59930150c05533445886e02bfc4eaf2fe576cc30239  SHA256SUMS' |
        sha256sum --check --status || { echo "Expected the 0.38.0 manifest" >&2; exit 1; }
    sha256sum --check --strict --quiet SHA256SUMS
)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
sha256sum "$old/SHA256SUMS" "$new/SHA256SUMS" | tee "$work/manifests"
sha256sum "$old/$archive" "$new/$archive"

# Verify the guide revision and generated vendor trees before comparing
# APIs from this checkout with the public 0.38.0 packages.
bash release/verify.sh "${profile[@]}" "$new"
tar -xzf "$new/$archive" -C "$work"
cli=$work/$package/framewake
bash release/test_compat.sh "$old/$archive"
python3 -IB release/test_cli_compat.py "$old/$archive" "$cli"
python3 -IB release/test_upgrade.py "$old/$archive" "$cli"
node release/test_games.mjs "$old" "$new"
python3 -EB release/test_browser.py "$old" "$new"
bash release/test_replay.sh

# Some sha256sum builds cannot parse their own escaped directory names.
# Compare the same two listings without interpreting the paths again.
sha256sum "$old/SHA256SUMS" "$new/SHA256SUMS" | cmp "$work/manifests" - || {
    echo "Download manifest changed during checks" >&2
    exit 1
}
for dir in "$old" "$new"; do
    (cd "$dir" && sha256sum --check --strict --quiet SHA256SUMS)
done
check_source
echo "Package, 2D compatibility, migration and replay passed at $revision."
