#!/bin/sh
set -eu
[ "$#" -eq 1 ] || { echo "usage: $0 PATH_TO_LOGBOOK" >&2; exit 1; }
binary=$1
timer=timeout
command -v timeout >/dev/null || timer=gtimeout
logbook() { "$timer" -k 2 10 "$binary" "$@"; }

tmp=$(mktemp -d "${TMPDIR:-/tmp}/logbook.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM

reject() {
    status=0
    logbook "$@" >"$tmp/out" 2>"$tmp/err" || status=$?
    [ "$status" -eq 1 ]
    [ ! -s "$tmp/out" ]
    [ -s "$tmp/err" ]
}

for d in 0 1 2 3 4; do
    logbook demo "$d" >"$tmp/$d"
    logbook inspect "$tmp/$d" >"$tmp/report"
    grep -Fq '"state":"arrived"' "$tmp/report"
    grep -Fq '"collected":3' "$tmp/report"
done

cp "$tmp/0" "$tmp/original"
logbook frame "$tmp/0" 0 >"$tmp/start.png"
test -s "$tmp/start.png"
reject frame "$tmp/0" 23
logbook branch "$tmp/0" 2 . >"$tmp/branch"
grep -Fq '"orders":"NN."' "$tmp/branch"
logbook inspect "$tmp/branch" 1 >"$tmp/report"
grep -Fq '"player":{"x":3,"y":8}' "$tmp/report"
logbook compare "$tmp/0" "$tmp/branch" >"$tmp/report"
grep -Eq '"first_difference":3[,}]' "$tmp/report"
grep -Eq '"unmatched_a":19[,}]' "$tmp/report"
reject branch "$tmp/0" 1 SS
reject branch "$tmp/0" 22 .
reject inspect /dev/null
grep -q 'regular file' "$tmp/err"
printf '\377' >"$tmp/bad"
reject inspect "$tmp/bad"
grep -q 'UTF-8' "$tmp/err"
printf '%4097s' '' >"$tmp/large"
reject inspect "$tmp/large"
grep -q '4096 bytes' "$tmp/err"
if [ -c /dev/full ] && [ -w /dev/full ]; then
    status=0
    logbook demo 0 >/dev/full 2>"$tmp/err" || status=$?
    [ "$status" -eq 2 ]
    grep -q 'stdout write failed' "$tmp/err"
    status=0
    logbook branch "$tmp/0" 2 . >/dev/full 2>"$tmp/err" || status=$?
    [ "$status" -eq 2 ]
    grep -q 'stdout write failed' "$tmp/err"
fi
cmp "$tmp/0" "$tmp/original"
