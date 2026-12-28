# Inspect a Tidewatch turn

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
