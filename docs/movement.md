# Explain a movement tick

A jump press and a jump are different events. The press can arrive too
late, wait in a buffer or make the character jump on this tick. To see
which happened, inspect the input and the two boundaries around the tick.

In [Crossing](recordings.md#explain-a-movement-tick), compare tick 29
with and without jump grace. In [Windpost](../windpost/route.md), change
grace from three ticks to five and compare tick 51. Both examples keep
the original recording.

| Observation | What to check |
| --- | --- |
| The character leaves a ledge | `walked_off` is true. Read `after.grace` for the extra ticks available. |
| Jump was pressed, but the character fell | Check `(input & 4) != 0`, then `support`. An unsupported press can start a buffer. |
| The character jumps with no new press | `jump` is `buffer`. A previous press survived until a supported tick. |
| The character hardly moves after a jump | Compare `requested.y` with `resolved.y` and check `after.ceiling`. Negative Y is up. |
| A wall flag is set with full X movement | Contact at the final position does not imply a clipped move. Compare the X displacements. |

## Trace one controller

Call [`Controller.trace`](../engine/controller.blood) for a list of solids
or `Controller.trace_tiles` for a tile map. Supply the same position,
size, terrain, rules and buttons as for `resolve` or `resolve_tiles`.
Both paths use the same movement and collision code. Neither commits a
world step. A failed request returns `None`.

The trace describes support at the **start** of the tick. Moving onto a
platform does not retroactively accept a jump. A buffered press can fire
on the next tick. A new press takes priority if both exist.

```blood
namespace demo

test "a press on the last grace tick" {
    let size = framewake.Vec2 { x: 1, y: 1 }
    let at = framewake.Vec2 {}
    let floor = framewake.Solid { position: framewake.Vec2 { y: 1 }, size }
    let rules = framewake.Movement { speed: 1, gravity: 1, jump_speed: 3, grace: 1 }
    let .Some(c) = framewake.Controller.start(at, size, [floor]) else { assert false; return }
    let right = framewake.Buttons { right: true }
    let .Some(off) = c.trace(at, size, [floor], rules, right) else { assert false; return }
    assert off.walked_off && off.next.grace == 1
    let air = at.plus(off.next.motion.velocity)
    let press = framewake.Buttons { jump: true }
    let .Some(up) = off.next.trace(air, size, [floor], rules, press) else { assert false; return }
    assert up.support == .Grace && up.jump == .Press && up.next.motion.velocity.y == -3
}
```

## Jump through a ledge

Run `blood run flight.ledges.main --release` from the repository root.
The [example](../example/ledges.blood) tries the same 22 inputs with
two floors, then adds a horizontal ledge across their gap. The runner
moves right and presses jump at ticks 6 and 12.

| Boundary | Original | With the ledge |
| --- | --- | --- |
| 7 to 8 | Feet rise from Y 13 to 11 | Pass through the surface at Y 12 |
| 12 | Feet reach Y 13 in the gap | Feet stop at Y 12. The runner has support |
| 13 | The second jump fails | The same press starts a jump |
| 19 | Still falling | The runner lands back on the ledge at (46, 6) |
| 20 | Falling at (48, 59) | Above the far floor at (48, 7) |
| 22 | Falling at (52, 82) | Grounded on the far floor at (52, 10) |

Define a surface with `Ledge { position, width }`. Its position is the left
end of the top edge. A nonpositive width rejects the request. Pass the
same ledge slice immediately after the solids in each call.

- Use `Controller.start_with_ledges` to start at rest.
- Use `resolve_with_ledges` to advance the controller, or
  `trace_with_ledges` to inspect the same decision. Apply the result
  once. The example calls both to check them against each other.
- For direct motion, use `platform_motion_with_ledges`. The original
  solid-list calls still work without ledges.

The body moves horizontally first. Its final horizontal span must overlap
the ledge by a positive distance. Resting or falling feet stop at the
first top surface they reach from above. A body already below the surface
passes through. A rising body can finish exactly flush without gaining
support for another jump. Starting at rest on the same surface gives
ground contact.

Keep the ledges with the level when replaying. To resume during a jump,
restore the controller as well as the position. The tile map format does
not store ledges.

## Inspect a recording

Tick `n` starts at boundary `n` and produces boundary `n+1`. A final
boundary has no outgoing tick. Skip any remaining inputs after the run
has ended.

Use `Document.explain(tick)` in Crossing. It replays the document with
its own rules and verifies the next sample. In Windpost,
`Run.explain(tick)` uses the buttons consumed by the simulation and
checks the next pose, including facing, pickups and outcome. Read
`Run.played()` for this input prefix. Keep the full recording separately
to replay the unused suffix after an edit. A matching pose cannot prove
which input was used. For example, left and right together can produce
the same motion as neither.

For another game, keep the terrain and rules that applied at the chosen
tick. Verify the trace against the next recorded boundary. Then call
[`trace.report(tick, at, before, buttons, outcome)`](../engine/movement_report.blood).
Supply the starting position, starting controller, raw buttons and the
game's outcome at the new boundary. The formatter returns JSON or
`None` at `u64.MAX`, where a successor would overflow. Keep formatting
outside the simulation loop.

## Measure the controller

Run `blood run movement.controller.main --release` in the repository
root with Blood 0.0.25. The [benchmark](../bench/controller.blood) uses
three versions of one course. The first uses five solids. The second
replaces the two floor blocks with jump-through ledges while keeping
the walls and ceiling solid. The third uses five solid tiles. Each
version repeats an eight-tick sequence 4,096 times per batch. The character walks off a
ledge, jumps on the last grace tick, hits a ceiling and wall, lands and
uses a buffered jump.

Two warmup pairs precede ten measured pairs. The order alternates.
Timing includes reading the buttons, resetting each sequence, resolving
motion, updating position and storing every result. It excludes setup,
checking, JSON formatting and rendering. The benchmark checks every
controller and position, plus all trace fields for the traced runs.
It fails on a heap allocation or buffer copy on the measured thread
after warmup.
