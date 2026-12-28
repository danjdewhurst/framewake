# Windpost route v1

A route stores one map, one set of movement rules and one complete input
recording. `route_bytes(run, tape)` uses the run's map and rules even when
the supplied tape differs from the inputs that produced its poses. It
stores no poses, cursor or edit history.

## Try a longer grace period

[Build the headless tool](README.md#repair-the-route) from the repository
root. Use a new file for each result. Shell redirection truncates a file
before the command runs, even if validation fails.

```sh
dir=$(mktemp -d)
target/post generate 42 > "$dir/map"
target/post demo > "$dir/keys"
target/post route "$dir/map" "$dir/keys" > "$dir/original"
target/post rules "$dir/original"
target/post tune "$dir/original" grace 5 > "$dir/trial"
target/post compare "$dir/original" "$dir/trial"
target/post inspect "$dir/trial" 52
target/post frame "$dir/trial" 583 > "$dir/delivery.png"
target/post map "$dir/trial" > "$dir/trial-map"
target/post keys "$dir/trial" > "$dir/trial-keys"
cmp "$dir/map" "$dir/trial-map"
cmp "$dir/keys" "$dir/trial-keys"
```

The original gives the courier three ticks to jump after leaving the ledge.
The trial gives five. The first difference is `Field.Grace` at boundary 47.
The jump at tick 51 succeeds in the trial, as shown at boundary 52.
The original falls at boundary 60, where the comparison stops. The trial
delivers all six stamps at boundary 583.

`route MAP INPUTS` writes a binary route with default movement rules.
`rules ROUTE` prints one name and value per line. Give `tune ROUTE` one to
five distinct name and integer pairs. Use `speed`, `gravity`, `jump_speed`,
`grace` or `buffer` within the limits below. The command keeps all other
rules, the map and the complete recording. A rejected edit writes no route.
Use the original file to undo the trial.

Use regular files. The command reads the file header regardless of extension.
Give `compare` either two routes or two maps. Only standalone maps accept
extra input files for `compare`, `inspect` or `frame`. Standalone recordings
allow one final LF or CRLF. `keys` always writes a final LF. Neither the
extracted map nor the recording stores movement rules.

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
