#!/bin/sh
set -eu
[ "$#" -eq 1 ] || { echo "usage: $0 PATH_TO_POSTPLAY" >&2; exit 1; }
binary=$1
tmp=$(mktemp -d "${TMPDIR:-/tmp}/postplay.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
unset DISPLAY
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy

play() {
    timeout -k 2 5 "$binary" "$@" >"$tmp/out" 2>"$tmp/err"
}
reject() {
    status=0
    play "$@" || status=$?
    [ "$status" -eq 1 ]
    [ ! -s "$tmp/out" ]
    grep -q '^windpost-player:' "$tmp/err"
}

usage_error() {
    status=0
    play "$@" || status=$?
    [ "$status" -eq 2 ]
    [ ! -s "$tmp/out" ]
    grep -q '^usage: windpost-player ' "$tmp/err"
}

for flag in --help -h; do
    SDL_VIDEODRIVER=missing play "$flag"
    grep -q '^usage: windpost-player ' "$tmp/out"
    grep -q '^Use --route FILE ' "$tmp/out"
    grep -q -- '--save-route' "$tmp/out"
    tail -n 1 "$tmp/out" | grep -Fxq 'Redirect binary output and recordings to separate new files.'
    test ! -s "$tmp/err"
done
play --smoke
grep -Fxq 'Status.Delivered at boundary 583, stamps 6/6' "$tmp/out"
[ ! -s "$tmp/err" ]
play --smoke --boxes --record
[ ! -s "$tmp/err" ]
[ "$(wc -c <"$tmp/out")" -eq 584 ]
awk 'NR != 1 || length != 583 { exit 1 }
     { for (i=0; i<583; i++) if (substr($0,i+1,1) != (i%80 == 51 ? 6 : 2)) exit 1 }' "$tmp/out"

mv "$tmp/out" "$tmp/demo.keys"
play --smoke --save-route
[ ! -s "$tmp/err" ]
mv "$tmp/out" "$tmp/demo.fwpr"
[ "$(wc -c <"$tmp/demo.fwpr")" -eq 4231 ]
printf 'FWPR\001\002\001\011\003\004\107\002' >"$tmp/header"
dd if="$tmp/demo.fwpr" bs=1 count=12 2>/dev/null | cmp - "$tmp/header"
dd if="$tmp/demo.fwpr" bs=1 skip=12 count=3636 of="$tmp/map" 2>/dev/null
{ dd if="$tmp/demo.fwpr" bs=1 skip=3648 2>/dev/null; printf '\n'; } | cmp - "$tmp/demo.keys"

SDL_AUDIODRIVER=missing reject --smoke --record
export SDL_VIDEODRIVER=missing
reject --smoke --record
grep -q '^SDL video:' "$tmp/err"
# Invalid files and combinations must fail before SDL tries the missing driver.
printf '8\n' >"$tmp/bad"
reject --replay "$tmp/bad"
grep -q '^windpost-player: invalid' "$tmp/err"
reject --map "$tmp/bad"
grep -q '^windpost-player: invalid' "$tmp/err"
reject --demo --at 584 --png
grep -q '^windpost-player: invalid' "$tmp/err"
printf '262\n' >"$tmp/keys"
reject --replay "$tmp/keys" --at 4 --png
grep -q '^windpost-player: invalid' "$tmp/err"
# A paused still is independent of the video and audio drivers.
play --replay "$tmp/keys" --at 3 --png --boxes
[ ! -s "$tmp/err" ]
printf '\211PNG\r\n\032\n' >"$tmp/png"
dd if="$tmp/out" bs=1 count=8 2>/dev/null | cmp - "$tmp/png"
play --route "$tmp/demo.fwpr" --at 52 --boxes --png
[ ! -s "$tmp/err" ]
mv "$tmp/out" "$tmp/frame.png"
play --map "$tmp/map" --replay "$tmp/demo.keys" --at 52 --boxes --png
cmp "$tmp/out" "$tmp/frame.png"

mkfifo "$tmp/pipe"
cp "$tmp/demo.fwpr" "$tmp/invalid"
printf '\377' | dd of="$tmp/invalid" bs=1 seek=8 conv=notrunc 2>/dev/null
for file in bad invalid pipe; do
    reject --route "$tmp/$file"
    grep -q '^windpost-player: invalid' "$tmp/err"
done
reject --route "$tmp/demo.fwpr" --at 584
grep -q '^windpost-player: invalid' "$tmp/err"
usage_error --demo --replay "$tmp/bad"
usage_error --route "$tmp/demo.fwpr" --map "$tmp/map"
usage_error --route "$tmp/demo.fwpr" --record --save-route
usage_error --route "$tmp/demo.fwpr" --at 0 --save-route --png

usage_error --assets
usage_error --assets ""
usage_error --assets --demo
usage_error --assets a --assets b
for file in bad demo.fwpr pipe; do
    reject --assets "$tmp/$file" --smoke
    grep -q '^windpost-player: invalid WPAP' "$tmp/err"
    reject --demo --at 52 --png --assets "$tmp/$file"
    grep -q '^windpost-player: invalid WPAP' "$tmp/err"
done
