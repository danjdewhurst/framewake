# A collision stage for one actor

`stage3d` combines the [controller](../controller3d/README.md) with the
[scene store](../scene3d/README.md). The caller supplies the starting
actor, up to 32 editable boxes and the rules and inputs for each tick. The game
owns the path of each lift, the meaning of each trigger and when to stop.

From the repository root, run `blood test stage3d --engine native`.
For all three build modes in a temporary workspace, run
`bash experiments/stage3d/run.sh`. It needs no display, network or
2D engine.

To try this example in a game, copy `controller3d`, `scene3d` and
`stage3d` into a Blood 0.0.25 workspace. Add the three directories to
its members. Add `Dep { name: "controller3d" }` and
`Dep { name: "stage3d" }` to the game package. Add
`Dep { name: "scene3d" }` if you name its types directly.

## Try a stopped lift

This test branches before the jump. The same input launches the actor
300 units lower when the lift stops. Drop the trial to discard the edit.

```blood
namespace game

test "stop the lift on a branch" {
    let rider = controller3d.State { bounds: controller3d.Bounds {
        lo: controller3d.V3 {}
        hi: controller3d.V3 { x: 18000, y: 64800, z: 18000 }
    } }
    let rules = controller3d.Rules {}
    let .Some(live) = stage3d.Stage.new(1, rider, rules.filter) else { assert false }
    let lift = controller3d.Body {
        id: 11
        bounds: controller3d.Bounds {
            lo: controller3d.V3 { y: -9000 }
            hi: controller3d.V3 { x: 36000, z: 36000 }
        }
        delta: controller3d.V3 { y: 300 }
    }
    let .Some(original) = live.place(lift) else { assert false }
    let .Some(id) = live.recording(original) else { assert false }
    let .Some(trial) = live.fork(2) else { assert false }
    assert trial.body(original) is .None
    let .Some(local) = trial.resolve(id) else { assert false }
    let hold = stage3d.Move { handle: local, delta: controller3d.V3 {} }
    let input = controller3d.Input { jump: true }
    let .Some(b) = trial.advance(rules, input, [hold]) else { assert false }
    assert live.tick() == 0 && live.body(original) == .Some(lift)
    let .Some(a) = live.advance(rules, input, []) else { assert false }
    assert a.jump == .Press && b.jump == .Press
    assert a.next.bounds.lo.y == 3840 && b.next.bounds.lo.y == 3540
}
```

## One tick

1. Create a `Stage` with a fresh, nonzero run number, a
   `controller3d.State` and its collision filter. Place the level at
   boundary zero with `place`. Each body needs a distinct nonzero ID.
2. Call `advance(rules, input, moves)` once per tick. Pass `[]` to
   repeat the bodies' default displacements. To steer a lift, pass a
   `Move` with its live handle and this tick's displacement. Zero stops
   the lift for one tick. The next tick uses the default again.
3. On success, read the returned controller trace. The actor and all
   boxes are now at the next boundary. Trigger IDs are in ascending
   order with zero padding. Use the new rules' filter for any further
   insertions. On failure, the actor, boxes, time and filter stay as they
   were. Examples include an expired or duplicate handle, crossing a
   world limit and hitting more than four distinct triggers.

`body(handle)` returns world bounds and the default displacement. Apply
the same planned moves when drawing or recording an upcoming step.
Use `at_slot` over `0..CAPACITY` for enumeration. A vacant slot inside
that range is normal. Keep the handle for edits. Reusing a collision
ID or slot after removal never revives its old handle.

## Share static geometry across branches

Use [`controller3d.CollisionMap.build`](../controller3d/map.blood) for
fixed scenery beyond the 32 editable slots. Reserve `let q = map.query()`
outside the loop. Call `stage.advance_on(map, mut q, rules, input, moves)`
for each tick. It performs the same transactional edit, movement and
publication as `advance`. The level can support or crush a rider, block
a sweep and report triggers. Sharing an ID across the map and stage
rejects the tick even when the static box is far away.

The map is external to the stage. Placement, lookup, checkpoints and
`equivalent` cover only the editable state. Keep the map with its
recording, and check its identity before restoring. Stage insertion
does not validate against that external level. Validate a trial with
`advance_on` before accepting either a placement or a replacement map.

## Reposition a body before an input

Set `Move.reposition` to a signed offset in controller units. Leave it
at zero for ordinary movement. The edit moves the starting bounds once
and keeps the body's identity. It skips any objects along the way.
Only `delta` sweeps for contacts and carries the rider. A lift moved
five centimetres sideways before a jump can give the actor more time
on the platform. Adding that displacement to the lift's velocity would
move the rider too.

Supply at most one move per live handle. The stage validates the edited
scene and the tick before it publishes either. A solid moved into the
actor, an invalid input or a box outside the world rejects the whole
step. The next tick starts at the new location and uses the body's
default displacement unless you override it again.

Record the offset with its input. A checkpoint at that input precedes
the edit. Restoring a later checkpoint already includes the shift.
See [Skyhook](../experiments/skyhook/README.md#move-the-lift) for a trial
that preserves the original.

## Branch and restore

Issue a new increasing run number for each construction, fork and
restore. Keep one counter outside the histories. Use `fork` for a new
branch. A plain `clone()` would duplicate the live handles. `fork_into` and
`Checkpoint.restore` reuse a destination's reserved storage. A refused
number leaves that destination intact. After success, resolve a saved
`Recording` to get a local handle. A stale handle cannot cross histories.

`checkpoint()` captures the actor, boxes, collision filter, tick and
spawn order. Use `capture` to refresh the same storage. Save the game's
score, input position and pending edits alongside it. Feed the same
step function the recorded inputs to seek forward.

For an edit, use `spawn` or `remove`. A failed operation leaves the
stage unchanged. For an all-or-nothing group, apply the edits to a fork
and adopt it only after every edit succeeds. Use `replay_spawn` only
with the `Birth` kept for that exact event. The stage checks the source
ID, tick, spawn order and serial. Those checks cannot establish that
the caller chose the right history or geometry.
