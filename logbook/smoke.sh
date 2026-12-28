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
logbook --help >"$tmp/help"
grep -Fq 'explain VOYAGE TURN' "$tmp/help"
logbook explain "$tmp/1" 11 >"$tmp/report"
grep -Fq '"GateOpened":{"at":{"x":10,"y":3}}' "$tmp/report"
reject explain "$tmp/0"
reject explain "$tmp/0" 0 extra
reject explain /dev/null 0
for t in '' -1 +1 ' 1' 1.0 1e0 22 4294967296 18446744073709551616; do
    reject explain "$tmp/0" "$t"
done
logbook frame "$tmp/0" 0 >"$tmp/start.png"
test -s "$tmp/start.png"
reject frame "$tmp/0" 23

logbook pack >"$tmp/default"
logbook atlas "$tmp/default" >"$tmp/atlas.png"
logbook set-atlas "$tmp/default" "$tmp/atlas.png" >"$tmp/repacked"
cmp "$tmp/default" "$tmp/repacked"
logbook frame "$tmp/0" 0 "$tmp/default" >"$tmp/packed.png"
cmp "$tmp/start.png" "$tmp/packed.png"
for i in 0 1 2 3 4 5; do
    logbook effect "$tmp/default" "$i" >"$tmp/$i.wav"
    logbook set-effect "$tmp/default" "$i" "$tmp/$i.wav" >"$tmp/repacked"
    cmp "$tmp/default" "$tmp/repacked"
done
logbook set-effect "$tmp/default" 5 "$tmp/0.wav" >"$tmp/edited"
logbook effect "$tmp/edited" 5 >"$tmp/replaced.wav"
cmp "$tmp/0.wav" "$tmp/replaced.wav"
cmp -s "$tmp/5.wav" "$tmp/replaced.wav" && exit 1
logbook pack >"$tmp/fresh"
cmp "$tmp/default" "$tmp/fresh"

reject pack extra
reject atlas /dev/null
reject effect "$tmp/default"
reject set-effect "$tmp/default" 0
for i in -1 6 4294967296 x; do
    reject effect "$tmp/default" "$i"
    reject set-effect "$tmp/default" "$i" "$tmp/0.wav"
done
reject set-atlas "$tmp/default" "$tmp/start.png"
reject set-effect "$tmp/default" 0 "$tmp/atlas.png"
reject frame "$tmp/0" 23 "$tmp/default"
reject frame "$tmp/0" "$tmp/default"
cp "$tmp/default" "$tmp/corrupt"
printf x >>"$tmp/corrupt"
reject atlas "$tmp/corrupt"
reject effect "$tmp/corrupt" 0
reject set-atlas "$tmp/corrupt" "$tmp/atlas.png"
reject set-effect "$tmp/corrupt" 0 "$tmp/0.wav"
reject frame "$tmp/0" 0 "$tmp/corrupt"
printf '%1048577s' '' >"$tmp/oversize"
reject atlas "$tmp/oversize"
grep -q 'regular file' "$tmp/err"
reject set-atlas "$tmp/default" "$tmp/oversize"
grep -q '1048576 bytes' "$tmp/err"
reject set-effect "$tmp/default" 0 "$tmp/oversize"
grep -q '1048576 bytes' "$tmp/err"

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
    logbook pack >/dev/full 2>"$tmp/err" || status=$?
    [ "$status" -eq 2 ]
    grep -q 'stdout write failed' "$tmp/err"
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
