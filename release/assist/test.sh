#!/usr/bin/env bash
# Compare the packaged example with independently compiled game rules.
set -euo pipefail
if [[ $# != 0 && ( $# != 1 || $1 != --python-reference ) ]]; then
    echo "usage: bash release/assist/test.sh [--python-reference]" >&2
    exit 2
fi
unset CDPATH
cd -P -- "$(dirname -- "$0")/../.."
root=$PWD
work=$(mktemp -d "${TMPDIR:-/tmp}/assist-test.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/bin" "$work/tmp" "$work/cache"
export REAL_BLOOD
REAL_BLOOD=$(realpath -- "$(type -P blood)")
cat > "$work/bin/blood" <<'SH'
#!/bin/sh
if [ "$1" = --version ]; then
    echo 'blood 0.0.25'
    exit "${VERSION_STATUS:-0}"
fi
exec "$REAL_BLOOD" "$@"
SH
chmod +x "$work/bin/blood"
(
    cd "$work"
    export PATH="bin:$PATH" TMPDIR=tmp XDG_CACHE_HOME="$PWD/cache"
    if VERSION_STATUS=1 bash "$root/release/assist/build.sh" > bad.json 2> error; then exit 1; fi
    grep -q 'cannot read Blood version' error
    test ! -s bad.json
    bash "$root/release/assist/build.sh" --check
    bash "$root/release/assist/build.sh" > assist.json
    test -z "$(ls -A tmp)"
    test -z "$(ls -A cache)"
)
timeout 600 blood run starter/retry.blood -- --save "$work/reference.json" starter/assist.blood.example
cmp "$work/reference.json" "$work/assist.json"
if [[ ${1-} == --python-reference ]]; then
    python3 -IB starter/retry.py --save "$work/python.json" starter/assist.blood.example
    cmp "$work/python.json" "$work/assist.json"
fi
