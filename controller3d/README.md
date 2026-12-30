# 3D character controller

`controller3d` moves one axis-aligned box through a scene of solids and
triggers at 60 ticks per second. [Gantry](../experiments/gantry/README.md)
uses it for the courier on a descending lift. [Skyhook](../experiments/skyhook/README.md)
uses it for a rider who must come to rest in a docking beacon.

The package needs Blood 0.0.25. It has no dependencies, device calls or
display requirements. The 2D engine does not depend on it. It handles
translation only. The game supplies each body's motion and decides what a
trigger means. There is no rotation, friction or rigid body simulation.

## Ride a lift

From the repository root, run `blood test controller3d --engine native`.
To use the package in another Blood workspace, copy this directory,
add `"controller3d"` to the workspace members and add
`Dep { name: "controller3d" }` to the game's dependencies.

This test starts the actor on a lift that moves up 300 units. The trace
explains why the actor rises without jumping.

```blood
namespace game

test "the lift carries the rider" {
    let .Some(path) = controller3d.PlatformPath.travel(controller3d.V3 { y: 300 }, 240)
        else { assert false }
    let rider = controller3d.State { bounds: controller3d.Bounds {
        lo: controller3d.V3 {}
        hi: controller3d.V3 { x: 18000, y: 64800, z: 18000 }
    } }
    let lift = controller3d.Body {
        id: 11
        bounds: controller3d.Bounds {
            lo: controller3d.V3 { y: -9000 }
            hi: controller3d.V3 { x: 36000, z: 36000 }
        }
        delta: path.sample(0).delta
    }
    let rules = controller3d.Rules {}
    let .Some(row) = controller3d.tick(rider, rules, controller3d.Input {}, [lift])
        else { assert false }
    assert row.support.id == 11 && row.jump == .None
    assert row.next.bounds.lo.y == 300 && row.motion.y.low == 11
    let .Some(moved) = lift.bounds.shift(lift.delta) else { assert false }
    let next = controller3d.Body { bounds: moved, delta: path.sample(1).delta, ..lift }
    assert row.next.valid_in(rules.filter, [next])
    assert path.sample(240).offset.y == 72000 && path.sample(240).delta.y == 0
}
```

Positions use 36,000 integer units per metre. Y points up and forward is
negative Z. Use signed velocities in units per second. Pass a horizontal
input of −1, 0 or 1 per axis. Set `jump` on the press tick only.
Use `controller3d.centimetres_to_grid(5)` for an offset of 1,800 units.
The function takes signed whole centimetres and returns `.None` if the
result would exceed the signed 32-bit grid.

## Choose a platform path

Create a [`PlatformPath`](path.blood) from a displacement per tick.

- `travel(step, ticks)` starts at zero offset. The lift above moves on
  ticks 0 through 239 and stays at its destination from tick 240.
- `shuttle(step, half_period, phase)` repeats every `2 * half_period`
  ticks. The phase advances the starting point by that many ticks. With
  phase zero and a half-period of three, offsets in steps are
  −1, 0, 1, 2, 1, 0. An odd half-period puts the extra step on the
  positive side.

Call `path.sample(tick)` with the absolute simulation tick, including
after a seek. Apply `offset` to the original bounds to place a platform
at that boundary. Give `delta` to the controller for the outgoing tick.
If the scene already holds the current bounds, use only `delta`.
At a reversal the rider immediately inherits the new direction.

Both constructors reject zero duration or an offset or displacement
outside the signed 32-bit range. Check `Bounds.shift` as well. The
starting location can take an otherwise valid path outside the world.

## Advance a tick

Give each body a unique nonzero ID. Supply its start bounds and this
tick's displacement in `delta`. Static bodies use the default zero delta.
Both collision masks must accept the other body's layer.

- [`inspect`](solver.blood) validates the scene and finds initial support.
  The actor's feet must touch the top with positive overlap on X and Z.
  The lowest matching ID wins a tie.
- [`tick`](controller.blood) chooses a new press, a buffered press or no
  jump. It adds the platform displacement once, including on launch.
  It sweeps X, Z and Y in order. Check `row.motion.triggers` for crossed
  triggers in ascending ID order. Zero entries are unused.
- Use [`solve`](solver.blood) for a game that already computes the full
  displacement. Include any platform carry in that request yourself.

Commit the actor, translated bodies and input cursor together on success.
On `.None`, leave all three unchanged. A step can fail if the actor
starts inside a solid, moving solids crush it or the inputs exceed a
limit. The flat solver accepts up to 32 bodies. All paths allow four
distinct trigger hits per actor per tick and coordinates between
−1,800,000,000 and 1,800,000,000 inclusive.

## Add a large static level

Build a [collision map](map.blood) once from stationary boxes and triggers.
The map copies their bounds and builds a bounding volume hierarchy. Reserve
a query per concurrent caller. Each query has room for the entire level
plus 32 moving boxes, even if the level has many overlapping solids.

```blood
let .Some(map) = controller3d.CollisionMap.build(level) else { return false }
let query = map.query()
let .Some(trace) = map.tick(mut query, rider, rules, input, platforms) else { return false }
```

The static and moving sets share one ID space. The map rejects zero IDs,
duplicate IDs, moving geometry and invalid bounds at construction.
Each tick checks the moving set against all static IDs. The search
includes fast pushes, platform carry and exact endpoint contacts. Its
candidate set passes through the same support, jump and sweep logic as
the flat solver. Dense or badly clustered levels can still visit every
box. The map does not own the actor, the platforms or their histories.

For level edits, build a replacement map and query outside the tick.
Check all actors against it before adopting the change. Retain the old
map for undo. Record the exact collision content with the history.

## Move several characters together

Create a [`Group`](group.blood) with `Group.new()`. Pass one
`Actor { id, state, rules, input }` per character in increasing collision
ID order to `group.tick(map, mut query, actors, platforms)`. Use at least
one actor. Each sees at most 32 other actors and moving boxes combined.

The first character treats the others as stationary. Later characters
sweep against earlier resolved paths, so a rider with a higher ID can
inherit its carrier's motion. A character can block an earlier character
even if it moves away later. The trace describes each decision at that
character's turn. This is a priority rule for box movement. It does not
model masses or exchange impulses.

On success, read `group.traces()` in actor order. Publish every
`trace.next` together and advance the platforms once. On failure,
leave the simulation unchanged. The group retains its prior traces.

## Replay a decision

`State.save` writes exactly 14 u32 words. Keep the tick, scene, rules
and inputs alongside them. Restore the scene at that boundary first.
`State.restore` checks the actor against that scene and filter. Install
the result only on success. To test a longer grace window, resume before
the actor leaves the platform.

[`Trace.save`](trace.blood) writes 71 u32 words, including the input,
support, jump source, requested movement, contacts and resulting state.
The [comparison harness](../experiments/controller3d/README.md) checks
those fields across native and Wasm builds.
