# Windpost route v1

A route stores one map, one set of movement rules and one complete input
recording. `route_bytes(run, tape)` uses the run's map and rules even when
the supplied tape differs from the inputs that produced its poses. It
stores no poses, cursor or edit history.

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
