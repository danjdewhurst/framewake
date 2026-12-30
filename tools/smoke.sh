#!/bin/sh
# Usage: tools/smoke.sh target/wake
set -eu
[ "$#" -eq 1 ] || { echo "usage: $0 PATH_TO_WAKE" >&2; exit 1; }
binary=$1
timer=timeout
command -v timeout >/dev/null || timer=gtimeout
wake() { "$timer" -k 2 10 "$binary" "$@"; }

tmp=$(mktemp -d "${TMPDIR:-/tmp}/wake.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM

scene=$tmp/scene.json
wake demo >"$scene"
cp "$scene" "$tmp/original"
wake set "$scene" grace 0 >"$tmp/fall.json"
wake inspect "$tmp/fall.json" >"$tmp/report"
grep -Fq 'Outcome.Fell' "$tmp/report"

cp "$tmp/fall.json" "$tmp/before.json"
bundle="$tmp/failed crossing"
wake playtest "$tmp/fall.json" --goal arrive --vary jump --radius 6 --failure-dir "$bundle" >"$tmp/report"
cmp "$tmp/before.json" "$bundle/scene.json"
cmp "$tmp/report" "$bundle/report.json"
wake frame "$bundle/scene.json" 39 >"$tmp/expected.png"
cmp "$tmp/expected.png" "$bundle/failure.png"
cmp "$bundle/reproduce.txt" - <<'COMMANDS'
wake inspect scene.json 39
wake playtest scene.json --goal arrive --vary jump --radius 6
COMMANDS
wake playtest "$tmp/fall.json" --failure-dir "$bundle" >"$tmp/out" 2>"$tmp/err" && exit 1
test ! -s "$tmp/out"
cmp "$tmp/report" "$bundle/report.json"
grep -Fq '"shift":{"from_tick":29,"to_tick":27},"arrived_at":341' "$tmp/report"
wake playtest "$tmp/fall.json" --recording >"$tmp/repaired.json"
cmp "$tmp/before.json" "$tmp/fall.json"
wake inspect "$tmp/repaired.json" >"$tmp/report"
grep -Fq '"through":341,"outcome":"Outcome.Arrived"' "$tmp/report"
wake playtest "$tmp/fall.json" --radius 1 --recording >"$tmp/out" 2>"$tmp/err" && exit 1
test ! -s "$tmp/out"
grep -Fq 'no_match' "$tmp/err"

wake explain "$scene" 27 >"$tmp/report"
grep -Fq '"before":{"boundary":27,"x":129,"y":184,"grounded":true,"wall":false,"ceiling":false' "$tmp/report"
grep -Fq '"after":{"boundary":28,"x":132,"y":185,"grounded":false,"wall":true,"ceiling":false' "$tmp/report"
grep -Fq '"walked_off":true' "$tmp/report"
wake explain "$scene" 29 >"$tmp/report"
grep -Fq '"support":"grace","jump":"press"' "$tmp/report"
grep -Fq '"resolved":{"x":3,"y":-10}' "$tmp/report"
wake explain "$tmp/fall.json" 29 >"$tmp/report"
grep -Fq '"support":"unsupported","jump":"none"' "$tmp/report"
grep -Fq '"buffer":3' "$tmp/report"
wake explain "$tmp/fall.json" 38 >"$tmp/report"
grep -Fq '"outcome":"Outcome.Fell"' "$tmp/report"

wake compare "$tmp/fall.json" "$scene" >"$tmp/report"
cmp "$tmp/report" - <<'JSON'
{"first":0,"common_through":39,"compared_through":30,"first_difference":{"boundary":30,"field":"Field.PositionY","slot":0},"unmatched_a":0,"unmatched_b":302}
JSON
wake compare-all "$tmp/fall.json" "$scene" >"$tmp/report"
cmp "$tmp/report" - <<'JSON'
{"first":0,"common_through":39,"compared_through":39,"first_difference":{"boundary":28,"field":"SampleField.Grace","slot":null},"last_difference":39,"different_boundaries":12,"unmatched_a":0,"unmatched_b":302}
JSON
wake compare-jumps "$tmp/fall.json" "$scene" >"$tmp/report"
cmp "$tmp/report" - <<'JSON'
{"compared_ticks":39,"first_difference":{"tick":29,"a":"none","b":"press"},"last_difference":29,"different_ticks":1,"unmatched_a":0,"unmatched_b":302}
JSON

reject_report() {
    status=0
    wake "$@" >"$tmp/out" 2>"$tmp/err" || status=$?
    [ "$status" -eq 1 ]
    [ ! -s "$tmp/out" ]
    grep -q '^wake:' "$tmp/err"
}
reject_report explain "$tmp/fall.json" 39
reject_report explain "$scene" 341
reject_report explain "$scene" -1
reject_report explain "$scene" 18446744073709551615
printf '%s\n' '{' >"$tmp/broken.json"
reject_report explain "$tmp/broken.json" 0
reject_report compare-all "$scene" "$tmp/broken.json"
reject_report compare-all "$tmp/broken.json" "$scene"
reject_report compare-all "$scene"
reject_report compare-jumps "$scene" "$tmp/broken.json"
reject_report compare-jumps "$scene"
reject_report explain "$scene" 18446744073709551616
reject_report explain "$scene"

wake pair "$tmp/fall.json" "$scene" 30 >"$tmp/review.json"
wake review "$tmp/review.json" --frames "$tmp/frames" >"$tmp/report"
grep -Fq '"camera_x":0,"changed_pixels":355' "$tmp/report"
wake frame "$tmp/fall.json" 30 >"$tmp/a.png"
wake frame "$scene" 30 >"$tmp/b.png"
cmp "$tmp/frames/original.png" "$tmp/a.png"
cmp "$tmp/frames/trial.png" "$tmp/b.png"
test -s "$tmp/frames/difference.png"
reject_report review "$tmp/review.json" --frames "$tmp/frames"
reject_report review "$tmp/review.json" --unknown "$tmp/new"
wake pair "$tmp/fall.json" "$scene" 38 >"$tmp/project.fw.json"
wake extract "$tmp/project.fw.json" original >"$tmp/a.json"
wake extract "$tmp/project.fw.json" trial >"$tmp/b.json"
cmp "$tmp/fall.json" "$tmp/a.json"
cmp "$scene" "$tmp/b.json"
printf '%s\n' '{"version":1,"edits":[[7,3,0]]}' >"$tmp/edit.json"
wake edit "$scene" "$tmp/edit.json" >"$tmp/edited.json"
cmp "$tmp/fall.json" "$tmp/edited.json"

wake audio "$scene" >"$tmp/demo.wav"
wake audio "$tmp/edited.json" >"$tmp/fall.wav"
# One 44-byte PCM header, 800 stereo frames per played tick and 30 tail ticks.
[ "$(wc -c <"$tmp/demo.wav")" -eq $((44 + (341 + 30) * 3200)) ]
[ "$(wc -c <"$tmp/fall.wav")" -eq $((44 + (39 + 30) * 3200)) ]
printf 'WAVEfmt \020\000\000\000\001\000\002\000\200\273\000\000' >"$tmp/format"
dd if="$tmp/demo.wav" bs=1 skip=8 count=20 2>/dev/null | cmp "$tmp/format" -
reject_audio() {
    status=0
    wake audio "$@" >"$tmp/out" 2>"$tmp/err" || status=$?
    [ "$status" -eq 1 ]
    [ ! -s "$tmp/out" ]
    grep -q '^wake:' "$tmp/err"
}
reject_audio
reject_audio "$scene" 38
reject_audio "$tmp/broken.json"
reject_audio "$tmp/missing.json"
# An invalid mask after the fall still invalidates the entire recording.
sed 's/,[0-7]]}$/,8]}/' "$tmp/fall.json" >"$tmp/bad-tail.json"
reject_audio "$tmp/bad-tail.json"

wake frame "$scene" 38 >"$tmp/frame.png"
# Check the PNG signature, IHDR dimensions (480 x 270) and final IEND.
printf '\211PNG\r\n\032\n\000\000\000\015IHDR\000\000\001\340\000\000\001\016' >"$tmp/header"
head -c 24 "$tmp/frame.png" | cmp "$tmp/header" -
printf '\000\000\000\000IEND\256\102\140\202' >"$tmp/end"
tail -c 12 "$tmp/frame.png" | cmp "$tmp/end" -

wake archive "$scene" >"$tmp/run.fwtl"
wake archive-info "$tmp/run.fwtl" >"$tmp/report"
for field in '"boundary":341' '"entities":1' '"changes":341'; do
    grep -Eq "$field[,}]" "$tmp/report"
done

status=0
wake inspect /dev/null >"$tmp/out" 2>"$tmp/err" || status=$?
[ "$status" -eq 1 ]
[ ! -s "$tmp/out" ]
grep -q 'regular file' "$tmp/err"
if [ -c /dev/full ] && [ -w /dev/full ]; then
    status=0
    wake audio "$scene" >/dev/full 2>"$tmp/err" || status=$?
    [ "$status" -eq 2 ]
    grep -q 'stdout write failed' "$tmp/err"
    status=0
    wake frame "$scene" 38 >/dev/full 2>"$tmp/err" || status=$?
    [ "$status" -eq 2 ]
    grep -q 'stdout write failed' "$tmp/err"
fi
cmp "$scene" "$tmp/original"
