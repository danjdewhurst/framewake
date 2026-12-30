# Windpost route v1

A route stores one map, one set of movement rules and one complete input
recording. `route_bytes(run, tape)` uses the run's map and rules even when
the supplied tape differs from the inputs that produced its poses. It
stores no poses, cursor or edit history.

## Try a longer grace period

Run these commands from the project root with Blood 0.0.25 and Clang.
Use a new file for each result. Redirection truncates a file before
the command runs. Discard the output if the command fails.

```sh
mkdir -p target
blood build post.main --release -o target/post
dir=$(mktemp -d)
target/post generate 42 > "${dir:?}/map"
target/post demo > "${dir:?}/keys"
target/post route "$dir/map" "$dir/keys" > "${dir:?}/original"
target/post rules "$dir/original"
target/post tune "$dir/original" grace 5 > "${dir:?}/trial"
target/post compare "$dir/original" "$dir/trial"
target/post compare-jumps "$dir/original" "$dir/trial"
target/post explain "$dir/original" 51
target/post explain "$dir/trial" 51
target/post jump "$dir/original" 51
target/post jump "$dir/trial" 51
target/post inspect "$dir/trial" 52
target/post frame "$dir/trial" 583 > "${dir:?}/delivery.png"
target/post map "$dir/trial" > "${dir:?}/trial-map"
target/post keys "$dir/trial" > "${dir:?}/trial-keys"
cmp "$dir/map" "$dir/trial-map"
cmp "$dir/keys" "$dir/trial-keys"
```

The original gives the courier three ticks to jump after leaving the ledge.
The trial gives five. The first difference is `Field.Grace` at boundary 47.
The jump at tick 51 succeeds in the trial, as shown at boundary 52.
The original falls at boundary 60, where the comparison stops. The trial
delivers all six stamps at boundary 583. The comparison is unknown at
boundaries 61 through 583.

`jump ROUTE TICK` follows one played jump press through its outcome.
The courier walks off at tick 46. The original loses
support at tick 50 and the press expires at tick 55. The trial lands at
boundary 69. A press with no observed decision reports `unknown`. An
unplayed input or a tick without a jump press fails. You can also use
`jump MAP TICK [INPUTS]`.

`compare-jumps` checks which press started a jump on each shared tick.
Here it finds one difference in 60 ticks. At tick 51 the original
reports `none` and the trial reports `press`. The other possible source
is `buffer` for a press saved from an earlier tick. The trial's final
523 ticks have no counterpart. Use two routes or the same map and input
arguments as `compare`. Read `first_difference.tick` to pick a tick to
explain. A null `first_difference` means no difference in the shared
ticks. Check `compared_ticks` first. It can be zero.

`explain ROUTE TICK` reports the input and movement between two adjacent
boundaries. Read `support` and `jump` in the JSON. At tick 51 the original
reports `unsupported` and `none`. The trial reports `grace` and `press`.
Check `landed` for a return to the ground or a step down to a lower tile in the same tick.
You can explain the last tick of play, including a fall or delivery.
The command rejects unused inputs and writes no report on failure.

`route MAP INPUTS` writes a binary route with default movement rules.
`rules ROUTE` prints one name and value per line. Give `tune ROUTE` one to
five distinct name and integer pairs. Use `speed`, `gravity`, `jump_speed`,
`grace` or `buffer` within the limits below. The command keeps all other
rules, the map and the complete recording. A rejected edit writes no route.
Use the original file to undo the trial.

Use regular files. The command reads the file header regardless of extension.
Give `compare` either two routes or two maps. Only standalone maps accept
extra input files for `compare`, `inspect`, `explain` or `frame`. Standalone recordings
allow one final LF or CRLF. `keys` always writes a final LF. Neither the
extracted map nor the recording stores movement rules.

## Isolate a missed jump

Use the seed 42 map and demo keys above. Add eight controls to the
approach, then reduce the recording around the press at tick 59.

```sh
{ printf '12333333'; cat "$dir/keys"; } > "${dir:?}/noisy.keys"
target/post route "$dir/map" "$dir/noisy.keys" > "${dir:?}/late"
target/post reduce-jump "$dir/late" 59 > "${dir:?}/small"
target/post jump "$dir/late" 59
target/post jump "$dir/small" 59
target/post tune "$dir/small" grace 5 > "${dir:?}/retry"
target/post jump "$dir/retry" 59
target/post inspect "$dir/retry" 166
target/post tune "$dir/late" grace 5 > "${dir:?}/full"
target/post inspect "$dir/full" 591
```

The search clears 16 of the first 64 samples. Both runs walk off at 54,
lose support after grace at 58 and let the press at 59 expire at 63.
With five ticks of grace the smaller case lands at boundary 77, then
falls at 166. The full case with the same fix delivers six stamps at
591. Use the small case to test the jump. Keep the full case to test
the level.

`reduce-jump ROUTE TICK [BUDGET]` writes a complete FWPR route. It needs
a played, unsupported jump press that expired after walking off a ledge.
Give it the press tick. The replay uses the original map and rules. It
can replace whole input masks with zero through expiry. All later inputs
stay intact, even beyond a fall. Earlier poses and later outcomes may
change. Redirect to a fresh file and discard it on error.

The budget limits search attempts, including the source (1 to 4096,
default 4096). A partial result still reproduces the miss. To see counts
and completion in Blood, call `Run.reduce_jump(tick, budget)`. It returns
the input prefix through expiry. When complete, no single remaining mask
in that prefix can be cleared while keeping the same jump attempt.

## Edit a complete route

`paint`, `input` and `take` each write a new route when the source is a
route. Each command keeps the other parts intact. In the same shell,
try three independent changes to the original.

```sh
target/post paint "$dir/original" 9 10 1 > "${dir:?}/grass.fwpr"
target/post input "$dir/original" 51 2 49 6 > "${dir:?}/early.fwpr"
printf '666222\n' > "${dir:?}/held"
target/post take "$dir/original" 49 "$dir/held" > "${dir:?}/take.fwpr"
target/post compare "$dir/early.fwpr" "$dir/take.fwpr"
```

The first command adds one tile. The second moves a jump two ticks
earlier. The third keeps the first 49 ticks and replaces the future
with six samples of held buttons. Holding jump for three ticks creates
one press. The two couriers agree through boundary 55. That is the
last boundary of the take. An empty held file trims a route. You
cannot take control at a terminal pose.

A paint stroke accepts up to 1,200 groups of column, row and frame.
Clear a cell with 0. Use 1 through 4 for solid tiles or 5 for a stamp.
An input edit accepts up to 1,800 pairs of existing tick and mask.
Edits run in order. A rejected group rejects the whole command.

## Binary layout

| Byte offset | Contents |
| ---: | --- |
| 0–3 | ASCII `FWPR` |
| 4 | Version 1 |
| 5–9 | Speed (1–16), gravity (1–16), jump speed (1–32), grace (0–120), buffer (0–120), one unsigned byte each |
| 10–11 | Unsigned little-endian tick count N (0–1,800) |
| 12–3,647 | One 3,636-byte FWTM v1 Windpost map |
| 3,648 onward | Exactly N ASCII digits `0`–`7`, one per tick. Left adds 1, right adds 2 and jump adds 4. No line ending. |

The file is 3,648 to 5,448 bytes (`ROUTE_LIMIT`). Hosts must reject excess
bytes, including any suffix beyond the read limit.

`Route.decode(bytes)` returns an owned run and tape. It checks the entire
recording and uses `Run.replay_with` to validate the rules and map and
rebuild poses from boundary zero. A terminal pose ends simulation. Unused
inputs remain available for a later trial, even after a fall. Invalid
data or replay failure returns `None`. Keep the previous run until decode
succeeds. Standalone map and key formats are unchanged.
