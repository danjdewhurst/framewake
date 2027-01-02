# 3D character controller

`controller3d` moves one axis-aligned box through a scene of solids and
triggers at 60 ticks per second. [Gantry](../experiments/gantry/README.md)
uses it for the courier on a descending lift. [Skyhook](../experiments/skyhook/README.md)
uses it for a rider who must come to rest in a docking beacon.

The package needs Blood 0.0.25. It has no dependencies, device calls or
display requirements. The 2D engine does not depend on it. The game supplies
box translations and decides what a trigger means. A [rotating disk](#ride-a-rotating-disk)
can carry one upright actor around a fixed axis. The controller does
not simulate friction or general rigid bodies.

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

## Inspect a boundary

A [probe](spatial.blood) tests up to 32 bodies at the start of the given
tick. Include the actor when you want to inspect self-exclusion. The
body's `delta` must keep it in the world, but the query tests its current
box. To inspect the next boundary, advance the bodies first.

Both filters must agree. `Filter.accepts` requires a common bit between
each layer and the other mask. A layer can contain multiple bits. A zero
layer or mask accepts nothing. A geometric intersection goes to one of
two buffers. The rejection reasons, in priority order, are a matching
`exclude` ID, a failed two-way filter and a disabled kind (`solids` or
`triggers`). Zero disables self-exclusion.

```blood
namespace game

test "report a masked trigger one third along the ray" {
    let shape = controller3d.Bounds {
        lo: controller3d.V3 { x: 12, y: -4, z: -4 }
        hi: controller3d.V3 { x: 18, y: 4, z: 4 }
    }
    let zone = controller3d.Body { id: 32, bounds: shape, trigger: true,
        filter: controller3d.Filter { layer: 4, mask: 1 } }
    let probe = controller3d.Probe { filter: controller3d.Filter { mask: 3 }, exclude: 10 }
    let ray = controller3d.ShapeQuery.Ray {
        start: controller3d.V3 {}, end: controller3d.V3 { x: 36 }
    }
    let yes = [controller3d.Hit {}; 1]
    let no = [controller3d.Hit {}; 1]
    let .Some(result) = probe.query(ray,[zone],mut yes,mut no) else { assert false; return }
    assert result.accepted == 0 && result.rejected == 1 && result.dropped == 0
    assert no[0].id == 32 && no[0].decision == .Masked
    assert no[0].at.numerator*3 == no[0].at.denominator
}
```

- `Ray { start, end }` and `Sweep { bounds, delta }` include face contact
  at either end. The sweep follows one straight segment. The character
  solver moves along X, Z and Y in sequence.
- `Overlap { bounds }` requires a positive intersection on all axes.
  Merely standing on a platform gives no overlap with it.
- Each output lists the earliest intersections, sorted by the exact
  fraction of the path travelled and then body ID. Overlap and initial
  contact have fraction zero. A fraction can be unreduced.
- Read only `min(result.accepted, yes.len())` and
  `min(result.rejected, no.len())` entries. The counts include the tail.
  `dropped` counts omitted entries across both buffers. Empty buffers
  count without writing. Invalid shape or scene returns `.None` and
  preserves both outputs.

## Record trigger transitions

Save [`TriggerTrack`](transitions.blood) with the actor at each checkpoint.
Start empty to report initial contacts on the first step. After a
successful `tick`, call
`track.advance(rules.filter, bodies, row.motion)` with the same filter and
start-of-tick bodies. Commit the resulting `next` track with the new
actor and the translated bodies. Reject the whole step on `.None`.
Restore the track on seek. Keep the body's ID while it exists and give a
replacement a fresh ID.

Read `events[..count]` on the arrival boundary. IDs increase, with
`Enter` then `Exit` for a complete crossing within one tick. Persistent
overlap gives `Stay`. A removed or newly filtered trigger still gets an
`Exit` by ID. The four IDs in `next.inside` describe positive overlap at
the translated boundary. The event buffer allows four old exits and four
complete crossings. [Clearance](../experiments/clearance/README.md) shows
this distinction on a powered rail.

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

## Walk on stairs and slopes

Use [`Terrain`](terrain.blood) for a static level with box stairs and
solid ramps. Each ramp fills the space from its flat underside at
`bounds.lo.y` to an incline. Choose `.PositiveX`, `.NegativeX`,
`.PositiveZ` or `.NegativeZ` as the uphill direction. The high edge reaches
`bounds.hi.y`. The actor stays upright. The highest point under its
footprint sets the support height, rounded up to the nearest grid unit.
Touching the edge alone gives no support.

This example adds a ramp that climbs half a metre over two metres.
Supply `boxes` with a flat approach at Y = 0 and use a distinct ID for
the incline. Build the terrain and reserve its query once.

```blood
let ramp = controller3d.Ramp {
    id: 10, uphill: .PositiveX
    bounds: controller3d.Bounds {
        lo: controller3d.V3 { z: -18000 }
        hi: controller3d.V3 { x: 72000, y: 18000, z: 18000 }
    }
}
let .Some(terrain) = controller3d.Terrain.build(boxes, [ramp]) else { return false }
let query = terrain.query()
let .Some(row) = terrain.tick(mut query, rider, rules, input, 5400) else { return false }
rider = row.trace.next
```

The last argument permits a rise or descent of 5,400 grid units (15 cm)
per tick. It limits the height change per stride, so speed matters. Use
zero to disable automatic stepping. Only a grounded actor that did not
jump may step. The controller first tries to lift by the exact rise
under the intended landing, then sweeps X and Z at that height. It
requires headroom, the full stride and a supporting surface. An
obstruction discards this path and its trigger hits. The controller then
uses the ordinary X and Z sweeps at foot level. A short descent follows
the surface. Larger drops start a fall with the usual grace period.

Read `row.attempted_rise` and `row.blocked_by` to identify a ceiling or
wall on the raised path. Zero means no blocking ID was recorded.
`row.climbed` reports success. `row.snap_down` is the total downward
distance when a snap replaces the ordinary gravity displacement. `row.trace.motion`
records net movement and contacts for the accepted path. Invalid input,
out-of-range movement or a fifth distinct trigger on a tested path
rejects the tick. Keep the actor and input cursor unchanged on failure.

`TerrainTrace.save` writes 76 words. The first 71 use the existing trace
layout. The rest are the step limit, attempted rise, blocking ID,
climbed flag and downward adjustment. Save the terrain geometry, limit,
rules and inputs with the history. Use
`terrain.restore(mut query, words, filter)` for the actor's 14 saved
words. This checks the actual incline at the restored footprint.
`Ramp.height(bounds)` is the height at which a footprint stands on the
incline. `Terrain.inspect(mut query, bounds, filter)` tells what is under a
body: the ID of the support that its feet touch, or zero if they touch none. It
changes nothing. [Navigation](../walk3d/README.md) uses both, so its walkers stand on
the same ground as your player.
The static terrain path does not accept moving platforms or actor
groups. Those use the box-only APIs above.

## Ride a rotating disk

Use a [`Turntable`](turntable.blood) with one upright actor and a
`CollisionMap` of stationary boxes and triggers. Keep the disk out of the
map. Its ID must be unique and nonzero. Here a disk with a two-metre
radius turns once in six seconds.

```blood
let disk = controller3d.Turntable {
    id: 9, top: controller3d.V3 {}, radius: 72000, depth: 7200,
    degrees_per_tick: 1
}
let query = map.query()
let .Some(ride) = disk.start(map, mut query, rider, rules.filter, 0) else { return false }
let .Some(row) = ride.advance(map, mut query, rules, input) else { return false }
ride = move row.next
```

`top` is the centre of the upper face. Radius and depth must be positive
and the entire cylinder must fit the grid. Use an integer rate from −6
through 6 degrees per 60 Hz tick. Zero parks the disk. Positive rotation
moves +X toward −Z. Draw the platform at `disk.angle(ride.boundary())`
degrees. The actor stays upright and its controls remain in world axes.

The cylinder has solid sides and a flat underside. A tangent footprint
gives no support. Each horizontal sweep tests the circular cross section
under the actor, rounded outward to the next grid unit. When the disk
wins the usual lowest-ID support test, it carries the centre of the
actor's feet. `row.trace.support.delta` gives that displacement.
The controller adds it to the actor's request and sweeps X, Z and Y in
order. Collision follows two straight horizontal legs. A continuous
arc is outside this model. Obstacles clip the request. A launch inherits just that tick's
displacement. Walking off starts the usual grace period.

An uninterrupted ride computes every destination from the same anchor
with a fixed integer sine table. A full turn returns to that anchor
without rounding drift. Walking, clipping or detaching starts a fresh
anchor at the resulting pose. Only adopt `row.next` and consume the input
after a successful step. A failed step preserves the ride and its clock.

Save `ride.save(mut words)` into exactly 30 u32 words. Restore with
`disk.restore(map, mut query, words, rules.filter)`. This separate format
includes the 14 actor words, a version, the disk definition, the tick
and the carry anchor. Restore checks the disk, current pose and anchor.
A plain actor snapshot cannot reproduce a partial turn. Save compatible
static geometry, rules and input history alongside the ride. A valid
anchor does not prove the historical route was unobstructed. Compare
both the ordinary 71-word trace and the next ride snapshot during replay.

This API supports a single fixed-axis circular platform. Moving pivots,
rotating walls, terrain ramps and actor groups are outside this path.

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
