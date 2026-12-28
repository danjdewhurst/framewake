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

for flag in --help -h; do
    SDL_VIDEODRIVER=missing play "$flag"
    grep -q '^usage: windpost-player ' "$tmp/out"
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
status=0
play --demo --replay "$tmp/bad" || status=$?
[ "$status" -eq 2 ]
[ ! -s "$tmp/out" ]
grep -q '^usage: windpost-player ' "$tmp/err"
