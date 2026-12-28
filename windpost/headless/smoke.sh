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
    grep -Fq 'post compare ORIGINAL TRIAL' "$tmp/help"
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
reject paint "$bad" 3 10 1
reject compare "$a" "$bad"

printf '222\n2' >"$keys"
reject inspect "$a" 0 "$keys"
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
