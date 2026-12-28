# Inspect a Firefly tick

A straight flight ends at boundary 144. Input 143 starts the step that
hits the lower thorn. The firefly stays at (64, 104). The thorn starts
at (74, 100) and moves two pixels left. The [swept sensor scan](sensors.md)
detects the contact during that step. The game records `Contact`, then
`Loss`, and completes the move. The earlier pickup starts at tick 54.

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

Each query allocates a fresh game and scratch trace and replays at most
1,200 inputs. It checks the recorded firefly position after every replayed
step through the search interval. A mismatch returns `Missing`. This
check covers position only. The game reconstructs events from the current
rules. Neither cursor, flight nor save data changes. Reuse the result
between redraws and query again after edits or a swap.

`EVENT_LIMIT` reserves two records per possible non-player slot and one
for the finish. A smaller limit can help test overflow. The live tick
uses reserved storage. Run `blood test starter/game --engine native --release`
from the repository root to check both flights at every boundary, including
the zero-allocation and zero-buffer-copy budget on the simulation thread.
