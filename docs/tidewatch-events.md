# Inspect a Tidewatch turn

Open [Inspect turns](../tidewatch/README.md#inspect-a-turn) to see the report next to the board. In Salt Lock, sail east four times and north eight times. The first lantern opens two gates before the patrol moves.

![Order 11 in Salt Lock, with the skiff and two open gates marked](tidewatch-turn-mobile.png)

## Explain a recorded order

Build [Logbook](../logbook/README.md). From the repository root, run the
following commands with a new output path.

```sh
target/logbook demo 1 > target/salt-lock.json
target/logbook explain target/salt-lock.json 11
```

For JavaScript, build the [WebAssembly game](../tidewatch/README.md#build-from-source).
On the object returned by `createGame(wasm)`, pass the same UTF-8 file
bytes as a `Uint8Array`. To query a voyage already in memory, use its saved
bytes.

```js
const bytes = game.save(game.demo(1))
const report = game.explain(bytes, 11)
```

Turn 11 is the twelfth order. It takes the skiff from boundary 11 to 12.
Logbook accepts an unsigned decimal turn that fits in a `u64`.
JavaScript checks the argument first and requires an integer number from
0 to 511. For example, `game.explain(bytes, 512)` throws a range error
without reading the file. For an accepted argument, both interfaces
validate the entire voyage, including later orders, before reporting a
missing order or returning a result. Neither query selects a board or
edits the recording.

### Report version 1

Blood serializes one JSON object. Logbook adds a newline. JavaScript returns
the parsed object. Check `version` before interpreting the fields.

* `version` is 1. `district` and `turn` are zero-based. `order` is one of
  `.`, `N`, `E`, `S` or `W`.
* `before` and `after` are skiff positions. `requested` and `applied` are
  displacements. All four use integer `{x, y}` cells. East increases x.
  South increases y. Legal orders apply the full request, including a
  zero displacement for a wait.
* `pursuit` says whether patrols can move. `lanterns` and `state` describe
  the result. States are `playing`, `arrived`, `captured` and `timed_out`.
* `events` preserves trace order. Each object has a single key. `Pickup`
  contains `at` and the new `lanterns` count. `GateOpened` contains `at`.
  `Patrol` contains `index`, `before`, `applied`, `after` and `capture`
  (`none`, `at_start` or `after_motion`). `Exit` contains the boolean
  `admitted`. Timeout is the JSON string `"TimedOut"`.

Invalid files, unsupported voyage versions, missing orders and overflow
produce no report. Logbook writes a diagnostic to stderr and exits with
status 1. JavaScript throws, including for an unknown report version.
The `tw_explain` export returns the JSON byte count or a negative code.
It returns −1 for an invalid voyage, −2 for a missing order and −3 for
trace or output overflow. On failure it leaves the output buffer untouched.

## Inspect the Blood trace

For a saved file, call `tidewatch.explain_recording(bytes, turn)`.
It validates the full voyage while retaining the selected board.
`.None` means the file is invalid, even if the requested order is
also missing. A valid file returns `.Some` with `.Ready { json }`,
`.Missing` or `.Overflow`.

Create `Trace.new(EVENT_LIMIT)` once. Call `board.turn_traced(command, mut trace)`
to play one order, or `voyage.inspect(turn, mut trace)` to inspect an existing
order. Inspection uses a temporary board and validates the entire voyage,
including later orders. It leaves the recording unchanged.

On `.Ready`, read `trace.turn()` and `trace.events()` before reusing the buffer.
Turn zero takes the skiff from boundary 0 to 1. Commands 0–4 mean wait,
north, east, south and west. The summary gives skiff motion, pursuit, the
new lantern count and the same final status as `Board.status()`.

* Inspect order 11 of the Salt Lock solution. The skiff picks up its first
  lantern at (5, 1). The gates at (10, 3) and (7, 7) open in map order
  before the patrol chooses its step.
* Inspect order 17 of 18 waits in Gull Haven. Patrol 0 catches the skiff
  after moving. Each patrol record uses its original map index and gives
  both positions and displacement. `AtStart` means the patrol already
  occupied the skiff's destination. It takes precedence if the patrol
  stays there. All patrols report, even when several catch the skiff.

Capture skips the exit check. Otherwise an exit record reports admission
or refusal. Only a game still in progress after order 511 times out.

`.Missing` means a blocked, invalid or post-game command, an absent order
or an invalid voyage. `.Overflow` means the board completed the turn but
the buffer was too small. Both leave the trace empty. The maximum is 13
events. Live turns need no heap allocation after setup. Inspection allocates
for replay.
