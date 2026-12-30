#!/bin/sh
set -eu
[ "$#" -eq 1 ] || { echo "usage: $0 PATH_TO_POST" >&2; exit 1; }
binary=$1
timer=timeout
command -v timeout >/dev/null || timer=gtimeout
tmp=$(mktemp -d "${TMPDIR:-/tmp}/post.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM

post() { "$timer" -k 2 10 "$binary" "$@" 2>"$tmp/err"; }
success() {
    post "$@"
    [ ! -s "$tmp/err" ]
}
matches() {
    expected=$1
    shift
    success "$@" >"$tmp/actual"
    cmp "$expected" "$tmp/actual"
}
reject() {
    status=0
    post "$@" >"$tmp/out" || status=$?
    [ "$status" -eq 1 ]
    [ ! -s "$tmp/out" ]
    grep -q '^post: ' "$tmp/err"
}

for flag in --help -h; do
    success "$flag" >"$tmp/help"
    grep -Fxq 'usage: post' "$tmp/help"
    grep -Fq 'post tune ROUTE NAME VALUE' "$tmp/help"
    grep -Fq 'post audio ROUTE' "$tmp/help"
    grep -Fq 'post audio MAP [INPUTS]' "$tmp/help"
    grep -Fq 'post compare ORIGINAL TRIAL' "$tmp/help"
    grep -Fq 'post jump MAP TICK [INPUTS]' "$tmp/help"
    grep -Fq 'post jump ROUTE TICK' "$tmp/help"
    grep -Fq 'post reduce-jump ROUTE TICK [BUDGET]' "$tmp/help"
done
reject --help demo
a=$tmp/original
b=$tmp/trial
keys=$tmp/keys
report=$tmp/report
success >"$report"
grep -Fq 'Undo and redo verified. Original intact.' "$report"
grep -Fq 'Jump at tick 51: original false, trial true.' "$report"
success generate 42 >"$a"
[ "$(wc -c <"$a")" -eq 3636 ]
success demo >"$keys"
[ "$(wc -c <"$keys")" -eq 584 ]
[ "$(wc -l <"$keys")" -eq 1 ]
grep -Eq '^[0-7]+$' "$keys"
success paint "$a" 9 10 1 >"$b"
success compare "$a" "$b" >"$report"
grep -Fq 'Compared boundaries 0 through 60. First difference at boundary 47: Field.PositionY.' "$report"
grep -Fq 'Differing poses: 14. Last difference at boundary 60.' "$report"
grep -Fq 'Original: Status.Fell at boundary 60, stamps 0/6' "$report"
grep -Fq 'Trial: Status.Delivered at boundary 583, stamps 6/6' "$report"
success compare "$a" "$b" "$keys" >"$tmp/explicit"
cmp "$report" "$tmp/explicit"
success inspect "$a" 47 >"$report"
grep -Fq 'position (145, 147)' "$report"
success inspect "$b" 52 "$keys" >"$report"
grep -Fq 'jumped true' "$report"
success frame "$b" 56 >"$tmp/jump"
success frame "$b" 56 "$keys" >"$tmp/explicit"
cmp "$tmp/jump" "$tmp/explicit"
printf '\211PNG\r\n\032\n\000\000\000\015IHDR\000\000\001\260\000\000\000\360\010\006' >"$tmp/png-header"
dd if="$tmp/jump" bs=1 count=26 2>/dev/null | cmp - "$tmp/png-header"
success sound 0 >"$tmp/jump.wav"
[ "$(wc -c <"$tmp/jump.wav")" -eq 22124 ]
success sound 4 >"$tmp/tile.wav"
[ "$(wc -c <"$tmp/tile.wav")" -eq 9644 ]
printf 'WAVEfmt ' >"$tmp/wave-header"
dd if="$tmp/tile.wav" bs=1 skip=8 count=8 2>/dev/null | cmp - "$tmp/wave-header"
success paint "$b" 9 10 0 >"$tmp/restored"
cmp "$a" "$tmp/restored"
success paint "$a" 3 10 0 9 10 1 3 10 1 >"$tmp/batch"
success paint "$b" 3 10 1 >"$tmp/single"
cmp "$tmp/batch" "$tmp/single"

# Reduce a walk-off through expiry. The fix lands but the rest of this
# simplified flight still needs testing against the full recording.
{ printf '12333333'; cat "$keys"; } >"$tmp/noisy"
success route "$a" "$tmp/noisy" >"$tmp/late"
success reduce-jump "$tmp/late" 59 >"$tmp/reduced"
matches "$tmp/late" reduce-jump "$tmp/late" 59 1
matches "$tmp/reduced" reduce-jump "$tmp/late" 59 4096
success jump "$tmp/late" 59 >"$report"
grep -Fq '"result":"expired","resolved_tick":63' "$report"
matches "$report" jump "$tmp/reduced" 59
success keys "$tmp/reduced" >"$tmp/clean"
[ "$(cut -c1-64 "$tmp/clean" | tr -d '0\n' | wc -c)" -eq 48 ]
cut -c65- "$tmp/noisy" >"$tmp/future"
cut -c65- "$tmp/clean" | cmp - "$tmp/future"
success tune "$tmp/reduced" grace 5 >"$tmp/assisted"
success jump "$tmp/assisted" 59 >"$report"
grep -Fq '"landing":"landed","landing_boundary":77' "$report"
success inspect "$tmp/assisted" 166 >"$report"
grep -Fq 'Boundary 166: Status.Fell' "$report"
reject reduce-jump "$tmp/assisted" 59
reject reduce-jump "$tmp/late" 58
reject reduce-jump "$tmp/late" 59 0
reject reduce-jump "$tmp/late" 59 4097

original=$tmp/original-route
trial=$tmp/trial-route
success route "$a" "$keys" >"$original"
success tune "$original" grace 5 >"$trial"
success audio "$original" >"$tmp/fall.wav"
[ "$(wc -c <"$tmp/fall.wav")" -eq $((44 + 4 * (59 * 800 + 22080))) ]
matches "$tmp/fall.wav" audio "$a"
matches "$tmp/fall.wav" audio "$a" "$keys"
# Five grace ticks and the repaired ledge yield the same jumps and pickups.
success audio "$trial" >"$tmp/delivery.wav"
[ "$(wc -c <"$tmp/delivery.wav")" -eq $((44 + 4 * (582 * 800 + 24960))) ]
matches "$tmp/delivery.wav" audio "$b" "$keys"
printf 'WAVEfmt \020\000\000\000\001\000\002\000\200\273\000\000\000\356\002\000\004\000\020\000data' >"$tmp/stereo"
dd if="$tmp/delivery.wav" bs=1 skip=8 count=32 2>/dev/null | cmp - "$tmp/stereo"
: >"$tmp/empty"
success route "$a" "$tmp/empty" >"$tmp/empty-route"
reject audio "$tmp/empty-route"
reject audio "$a" "$tmp/empty"
reject audio "$trial" "$keys"
reject audio "$a" "$keys" extra
reject audio
success compare "$original" "$trial" >"$report"
grep -Fq 'Compared boundaries 0 through 60. First difference at boundary 47: Field.Grace.' "$report"
grep -Fxq 'Comparison unknown for boundaries 61 through 583.' "$report"
grep -Fq 'Original: Status.Fell at boundary 60, stamps 0/6' "$report"
grep -Fq 'Trial: Status.Delivered at boundary 583, stamps 6/6' "$report"
success compare "$a" "$a" "$keys" "$tmp/empty" >"$report"
grep -Fxq 'Compared boundaries 0 through 0. Courier and stamps match.' "$report"
grep -Fxq 'Comparison unknown for boundaries 1 through 60.' "$report"
success compare "$original" "$original" >"$report"
if grep -q 'unknown' "$report"; then exit 1; fi
success compare-jumps "$original" "$trial" >"$report"
cmp "$report" - <<'JSON'
{"compared_ticks":60,"first_difference":{"tick":51,"a":"none","b":"press"},"last_difference":51,"different_ticks":1,"unmatched_a":0,"unmatched_b":523}
JSON
success compare-jumps "$a" "$a" "$keys" "$tmp/empty" >"$report"
cmp "$report" - <<'JSON'
{"compared_ticks":0,"first_difference":null,"last_difference":null,"different_ticks":0,"unmatched_a":60,"unmatched_b":0}
JSON
reject compare-jumps "$original" "$a"
reject compare-jumps "$original" "$trial" "$keys"
success inspect "$original" 52 >"$report"
grep -Fq 'jumped false' "$report"
success inspect "$trial" 52 >"$report"
grep -Fq 'jumped true' "$report"
success explain "$original" 46 >"$report"
grep -Fq '"walked_off":true' "$report"
success explain "$original" 51 >"$report"
grep -Fq '"support":"unsupported"' "$report"
grep -Fq '"jump":"none"' "$report"
matches "$report" explain "$a" 51 "$keys"
matches "$report" explain "$a" 51
success explain "$trial" 51 >"$report"
grep -Fq '"support":"grace"' "$report"
grep -Fq '"jump":"press"' "$report"
success explain "$trial" 582 >"$report"
grep -Fq '"outcome":"Status.Delivered"' "$report"
reject explain "$original" 60
reject explain "$original" 51 "$keys"
reject explain "$trial" 583
reject explain "$a" 18446744073709551615
reject explain "$a" -1
reject explain "$a"
success jump "$original" 51 >"$report"
cmp "$report" - <<'JSON'
{"tick":51,"played_ticks":60,"support":"unsupported","walked_off_tick":46,"first_unsupported_tick":50,"result":"expired","resolved_tick":55,"landing":"not_applicable","landing_boundary":null}
JSON
matches "$report" jump "$a" 51 "$keys"
matches "$report" jump "$a" 51
success jump "$trial" 51 >"$report"
cmp "$report" - <<'JSON'
{"tick":51,"played_ticks":583,"support":"grace","walked_off_tick":46,"first_unsupported_tick":null,"result":"press","resolved_tick":51,"landing":"landed","landing_boundary":69}
JSON
reject jump "$original" 50
reject jump "$original" 131
reject jump "$original" 51 "$keys"
reject jump "$a" 51 "$tmp/empty"
reject jump "$a" 18446744073709551615
reject jump "$a" 18446744073709551616
reject jump "$a" -1
reject jump "$a" NaN
reject jump "$a"
reject jump "$a" 51 "$keys" extra
success frame "$trial" 583 >"$tmp/delivery"
dd if="$tmp/delivery" bs=1 count=26 2>/dev/null | cmp - "$tmp/png-header"
success map "$trial" >"$tmp/extracted-map"
success keys "$trial" >"$tmp/extracted-keys"
cmp "$a" "$tmp/extracted-map"
cmp "$keys" "$tmp/extracted-keys"
success tune "$trial" grace 3 >"$tmp/restored"
cmp "$original" "$tmp/restored"
success tune "$trial" gravity 16 grace 120 jump_speed 32 buffer 0 speed 1 >"$tmp/custom"
success rules "$tmp/custom" >"$report"
printf 'speed 1\ngravity 16\njump_speed 32\ngrace 120\nbuffer 0\n' | cmp - "$report"
success tune "$tmp/custom" speed 16 >"$tmp/fast"
success rules "$tmp/fast" >"$report"
printf 'speed 16\ngravity 16\njump_speed 32\ngrace 120\nbuffer 0\n' | cmp - "$report"

reject route "$a"
reject route "$original" "$keys"
reject tune "$original"
reject tune "$original" grace
reject tune "$original" grace 5 gravity 2 grace 3
reject tune "$original" speed 1 jump-speed 9
reject tune "$original" speed 0
reject tune "$original" gravity 17
reject tune "$original" jump_speed 33
reject tune "$original" grace 121
reject tune "$original" grace 5 buffer 121
reject tune "$original" grace -1
reject tune "$original" grace 5 speed 4294967298
reject tune "$original" buffer 4294967300
reject tune "$original" grace 18446744073709551616
reject rules "$a"
reject map /dev/null
reject inspect "$original" 0 "$keys"
reject frame "$trial" 0 "$keys"
reject compare "$original" "$a"
reject compare "$a" "$trial"
reject compare "$original" "$trial" "$keys"
reject compare "$a" "$trial" "$keys" "$keys"

bad=$tmp/bad-route
printf FWPR >"$bad"
reject inspect "$bad" 0
cp "$original" "$bad"
printf '\002' | dd of="$bad" bs=1 seek=4 conv=notrunc 2>/dev/null
reject rules "$bad"
reject compare "$original" "$bad"
cp "$original" "$bad"
printf '8' | dd of="$bad" bs=1 seek=$((3648 + 582)) conv=notrunc 2>/dev/null
reject audio "$bad"
reject jump "$bad" 51
reject keys "$bad"
reject map "$bad"
reject frame "$bad" 0
reject tune "$bad" grace 5
cp "$original" "$bad"
printf '\n' >>"$bad"
reject inspect "$bad" 0
printf '%01800d\r\n' 0 >"$tmp/full"
success route "$a" "$tmp/full" >"$bad"
[ "$(wc -c <"$bad")" -eq 5448 ]
success audio "$bad" >"$tmp/silent.wav"
[ "$(wc -c <"$tmp/silent.wav")" -eq $((44 + 4 * 1800 * 800)) ]
tail -c +45 "$tmp/silent.wav" >"$tmp/pcm"
dd if=/dev/zero bs=3200 count=1800 2>/dev/null | cmp - "$tmp/pcm"
success inspect "$bad" 1800 >"$report"
grep -Fq 'Status.Late' "$report"
printf '0' >>"$bad"
reject jump "$bad" 0
grep -q '5448 bytes' "$tmp/err"
reject inspect "$bad" 0
reject rules "$bad"
grep -q '5448 bytes' "$tmp/err"

success input "$keys" 51 2 49 6 >"$tmp/early"
success compare "$a" "$a" "$keys" "$tmp/early" >"$report"
grep -Fq 'First difference at boundary 50: Field.PositionY.' "$report"
grep -Fq 'Differing poses: 11. Last difference at boundary 60.' "$report"
grep -Fq 'Trial: Status.Delivered at boundary 583, stamps 6/6' "$report"
success input "$tmp/early" 49 2 51 6 >"$tmp/restored"
cmp "$tmp/restored" "$keys"

printf '666262\n' >"$tmp/held"
success take "$a" 49 "$keys" "$tmp/held" >"$tmp/live"
printf '%049d622262\n' 0 | tr 0 2 >"$tmp/expected"
cmp "$tmp/live" "$tmp/expected"
success inspect "$a" 50 "$tmp/live" >"$report"
grep -Fq 'jumped true' "$report"

success paint "$trial" 9 10 1 >"$tmp/grass.fwpr"
matches "$b" map "$tmp/grass.fwpr"
matches "$trial" paint "$tmp/grass.fwpr" 9 10 0
success input "$trial" 51 2 49 6 >"$tmp/early.fwpr"
matches "$tmp/early" keys "$tmp/early.fwpr"
matches "$trial" input "$tmp/early.fwpr" 49 2 51 6
success take "$trial" 49 "$tmp/held" >"$tmp/take.fwpr"
matches "$tmp/live" keys "$tmp/take.fwpr"
success rules "$trial" >"$tmp/tuned-rules"
matches "$tmp/tuned-rules" rules "$tmp/take.fwpr"
reject paint "$trial" 9 10 1 76 10 0
reject input "$trial" 582 0 583 0
reject take "$original" 60 "$tmp/held"
reject take "$trial" 51 "$keys" "$tmp/held"
reject take "$a" 51 "$tmp/held"

reject demo extra
reject generate -1
reject generate 18446744073709551616
reject inspect /dev/null 0
reject inspect "$a" 61
reject inspect "$b" 584
reject frame "$a" 61
reject frame "$b" 18446744073709551615
reject sound 5
reject sound -1
reject sound 4294967296
reject paint "$a" 80 0 1
reject paint "$a" 0 15 1
reject paint "$a" 4294967296 0 1
reject paint "$a" 0 0 65537
reject paint "$a" 0 0 6
reject paint "$a" 3 9 1
reject paint "$a" 76 10 0
reject paint "$a"
reject paint "$a" 9 10 1 3 10
reject paint "$a" 9 10 1 76 10 0
reject paint "$a" 9 10 1 256 1 0
reject input "$keys"
reject input "$keys" 0 1 2
reject input "$keys" 0 2 583 0
reject input "$keys" 1 8
reject input "$keys" 1 18446744073709551615
reject take "$a" 60 "$keys" "$tmp/held"
reject take "$a" 59 "$keys" "$tmp/held"
reject take "$a" 18446744073709551615 "$keys" "$tmp/held"

bad=$tmp/bad
printf FWTM >"$bad"
reject inspect "$bad" 0
cp "$a" "$bad"
printf x >>"$bad"
reject compare "$a" "$bad"
grep -q '3636 bytes' "$tmp/err"
# Remove the spawn floor from a well-formed FWTM. Even a repair must reject this source.
cp "$a" "$bad"
printf '\000\000\000' | dd of="$bad" bs=1 seek=$((36 + 3 * (80 * 10 + 3))) conv=notrunc 2>/dev/null
reject inspect "$bad" 0
reject audio "$bad"
reject paint "$bad" 3 10 1
reject compare "$a" "$bad"

printf '222\n2' >"$keys"
reject inspect "$a" 0 "$keys"
reject audio "$a" "$keys"
reject frame "$b" 0 "$keys"
printf '8' >"$keys"
reject compare "$a" "$b" "$keys"
reject compare "$a" "$b" "$tmp/early" "$keys"
reject take "$b" 0 "$tmp/early" "$keys"
reject input "$keys" 0 5
printf '%01800d\r\n' 0 >"$keys"
success inspect "$a" 1800 "$keys" >"$report"
grep -Fq 'Status.Late' "$report"
printf x >>"$keys"
reject jump "$a" 51 "$keys"
grep -q '1802 bytes' "$tmp/err"
reject inspect "$a" 0 "$keys"
grep -q '1802 bytes' "$tmp/err"
success generate 42 >"$tmp/fresh"
cmp "$a" "$tmp/fresh"
if [ -c /dev/full ] && [ -w /dev/full ]; then
    status=0
    post generate 42 >/dev/full || status=$?
    [ "$status" -eq 2 ]
    grep -q 'stdout write failed' "$tmp/err"
fi

bank=$tmp/bank
success pack >"$bank"
success check-assets "$bank" >"$report"
printf 'WPAP 240x24\njump 11040 samples\nstamp 3840 samples\nfall 22080 samples\ndelivery 24960 samples\ntile 4800 samples\n' | cmp - "$report"
success atlas "$bank" >"$tmp/sheet"
matches "$bank" set-atlas "$bank" "$tmp/sheet"
index=0
for name in jump stamp fall delivery tile; do
    success sound "$index" >"$tmp/clip"
    matches "$tmp/clip" effect "$bank" "$name"
    matches "$bank" set-effect "$bank" "$name" "$tmp/clip"
    index=$((index+1))
done
mkfifo "$tmp/pipe"
reject check-assets "$tmp/pipe"
reject set-atlas "$bank" "$tmp/pipe"
reject set-effect "$bank" jump "$tmp/pipe"
reject set-effect "$bank" jump "$tmp/fall.wav" # stereo replay
reject set-atlas "$bank" "$tmp/jump" # full frame
reject effect "$bank" Jump
reject pack extra
reject --assets "$bank" sound 0
reject --assets "$bank" --assets "$bank" audio "$original"
reject --assets "$bank" frame "$trial" 52 "$keys"
reject --assets "$bank" audio "$trial" "$keys"
reject --assets "$original" frame "$trial" 52
reject --assets "" audio "$trial"

# Independent schema 1 emitter fixture. A two-sample pulse, then 126 silent
# frames. Only selected emitters are read, never the six scene assets.
{
    printf 'RIFF\044\001\000\000WAVEfmt \020\000\000\000\001\000\001\000\200\273\000\000\000\167\001\000\002\000\020\000data\000\001\000\000'
    printf '\000\020\000\360'
    dd if=/dev/zero bs=252 count=1 2>/dev/null
} >"$tmp/Emitter-1.wav"
cat >"$tmp/Manifest.json" <<'JSON'
{
  "schema":1, "rate":48000, "start":0, "frames":1024,
  "events":[{"id":"hard tap","file":"Emitter-1.wav","frames":128,"contact":320,
             "offset":320,"sound":"Impact","skipped":0,"source_frames":128}],
  "assets":[
    {"file":"Emitter-1.wav","bytes":300,"blake3":"6978f7f5efae1f31aff185d22bcfdffbef1aa9683039d12cd4ba8230cd8aaa2d"},
    {"file":"Stereo.wav","bytes":4140,"blake3":""},
    {"file":"Surround.wav","bytes":18500,"blake3":""},
    {"file":"AmbiX.wav","bytes":12356,"blake3":""},
    {"file":"Contacts.mid","bytes":1,"blake3":""},
    {"file":"Layout.json","bytes":1,"blake3":""},
    {"file":"Bloodsynth.tscn","bytes":1,"blake3":""}
  ]
}
JSON
success import-bloodsynth "$bank" "$tmp" fall 'hard tap' tile 'hard tap' >"$tmp/imported"
matches "$tmp/Emitter-1.wav" effect "$tmp/imported" fall
matches "$tmp/Emitter-1.wav" effect "$tmp/imported" tile
matches "$tmp/sheet" atlas "$tmp/imported"
matches "$tmp/jump.wav" effect "$tmp/imported" jump
success --assets "$tmp/imported" audio "$original" >"$tmp/impact"
[ "$(wc -c <"$tmp/impact")" -eq $((44 + 4 * (60 * 800))) ]
printf '\000\020\000\020\000\360\000\360' >"$tmp/pulse"
dd if="$tmp/impact" bs=1 skip=$((44 + 4 * 59 * 800)) count=8 2>/dev/null | cmp - "$tmp/pulse"
reject import-bloodsynth "$bank" "$tmp" fall 'hard tap' jump missing
reject import-bloodsynth "$bank" "$tmp" fall 'hard tap' fall 'hard tap'
reject import-bloodsynth "$bank" "$tmp" jump
printf x | dd of="$tmp/Emitter-1.wav" bs=1 seek=48 conv=notrunc 2>/dev/null
reject import-bloodsynth "$bank" "$tmp" fall 'hard tap'
grep -q BLAKE3 "$tmp/err"
matches "$bank" pack
