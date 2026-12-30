# Inspect a Firefly tick

A straight flight ends at boundary 144. Input 143 starts the step that
hits the lower thorn. The firefly stays at (64, 104). The thorn starts
at (74, 100) and moves two pixels left. The [swept sensor scan](sensors.md)
detects the contact during that step. The game records `Contact`, then
`Loss`, and completes the move. The earlier pickup starts at tick 54.

When several events can change the same field, [follow a health loss
through its causes](causes.md). Watchpost links a write to a hit, a
visibility query and a firing rule across ticks. Studio and the JSON
reader follow the links the game recorded.

Run this test in a package that depends on `game`.

```blood
test "find the cause of a loss without rewinding" {
    let .Some(s) = game.Session.new() else { assert false; return }
    for _ in 0u64..144 { assert s.step(game.Input {}) }
    let trace = game.Trace.new(game.EVENT_LIMIT)
    assert s.previous_event(s.end(), .Thorn, mut trace) == .Ready
    let .Some(hit) = trace.tick() else { assert false; return }
    assert hit.tick == 143 && hit.status == .Lost
    assert trace.events()[0].kind == .Contact && trace.events()[1].kind == .Loss
    let .Some(target) = trace.events()[0].target else { assert false; return }
    assert target.index == 4 && target.actor.position.y == 100
    assert s.previous_event(hit.tick, .Pickup, mut trace) == .Ready
    let .Some(pickup) = trace.tick() else { assert false; return }
    assert pickup.tick == 54 && pickup.score == 1
    assert s.current().ticks() == 144
}
```

## Read one complete step

Reserve a [Trace](../starter/game/events.blood) once. Pass it to
`g.step_traced(input, mut trace)` to advance a live game through the
[production tick](../starter/game/game.blood). Read the borrowed events
before reusing the trace.

For a recorded game, `s.step_traced(input, mut trace)` follows or branches
like `s.step(input)`. Both check that a changed input can safely replace
the future before advancing. If the result is `Ready`, call
`trace.matches(.Thorn)` to stop after a thorn contact. The
[Linux player](../starter/README.md#stop-on-a-gameplay-event) keeps the
unused ticks in a catch-up batch when a breakpoint pauses play.

- `Ready` publishes a tick, even when the event list is empty.
- `Missing` means no step was taken or no matching evidence was found.
- `Overflow` means the complete tick exceeded the requested event limit.
  **A live game still advances.** Replaying that input on the advanced
  game would take another step. Both failure results clear the output.

`Tick.before` and `Tick.after` describe actor zero. `input` holds both
buttons. `requested` is the displacement sent to the sensor scan after
opposite buttons cancel and movement is clamped to the screen.
`score` and `status` describe the resulting boundary.

Each contact follows sensor pair order. Its response follows immediately.
Both carry the same course index, starting box and requested target
motion. A pickup removes the light before movement. Use the captured box
even if `Game.actor(index)` is now empty. A win follows the final move
and has no target. No event claims an exact time of impact within a tick.

## Search a recording

`s.inspect(tick, mut trace)` reads one input in the active flight.
`previous_event` searches tick starts strictly before a boundary.
`next_event` includes the supplied boundary. Both accept boundaries from
zero through `s.end()`. To skip a match at tick `t`, search backward from
`t` or forward from `t + 1`.

Filters select `Any` event, any `Contact`, a contact with a `Thorn` or
`Light`, or a `Pickup`, `Loss` or `Win`. The result contains the entire
matching step. A small limit applies only to the selected tick.

Queries use a temporary game and scratch trace. They leave the live game,
both cursors and both recordings unchanged. The active future remains
searchable after a rewind. Query again after edits or a swap.

Inspection and forward search validate the checkpoint at or before the
start against the course, its expected boundary and the recorded position.
They replay up to 119 inputs to reach the start. At boundary 120, for
example, the firefly must be where input 119 left it. The first input
replayed is 120. Inspection includes the
selected step. Forward search stops after the first match or at the end.
Previous search replays from boundary zero through the input just before
the supplied boundary, retaining the last match.

Every replayed step must produce the recorded firefly position, including
steps after a previous match. A failed restore, failed step or position
mismatch clears the result and returns `Missing`. The query does not
replay inputs before its starting checkpoint or compare later checkpoints
as it crosses them. A valid checkpoint does not prove its input history.
Different controls can produce the same position. Scores, contacts and
other evidence are reconstructed under the current rules without a saved
trace to compare against.

`EVENT_LIMIT` reserves two records per possible non-player slot and one
for the finish. A smaller limit can help test overflow. The live tick
uses reserved storage. Run `blood test starter/game --engine native --release`
from the repository root. The tests compare every `Tick` field and the
ordered events (including targets) from inspection with uninterrupted
tracing from zero for all 1,200 demo inputs and all 144 straight inputs.
Both paths use the same game rules. The zero-allocation and zero-buffer-copy
budget covers live stepping on the simulation thread only.
