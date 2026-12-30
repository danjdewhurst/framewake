# 3D scene storage

Use `scene3d` when a body needs a stable identity across checkpoints,
seeks and branches. For character movement and collisions, use
[`stage3d`](../stage3d/README.md) on top of this store.

From the repository root, run `blood test scene3d --engine native`.
To use just the store, copy this directory into a Blood 0.0.25 workspace.
Add `"scene3d"` to its members and `Dep { name: "scene3d" }` to your
game's dependencies. It has no dependencies or host capabilities.

[`World`](world.blood) stores signed integer positions at 36,000 units per
metre within ±1,800,000,000 per axis. Positive Y points up and negative Z
points forward. The game supplies the tick, movement and velocity. Save
them alongside the world. Use [Forest](instances.blood) for a separate hierarchy of
visual instances. It stays out of the world and checkpoints. See the
[renderer guide](../renderer3d/README.md) for placement, transforms
and picking. The [offline comparison](../experiments/scene3d/README.md)
exercises the hierarchy on native and Wasm builds.

## Keep track of an object

In this test a designer replaces a lift. Undo restores the original
lift's recording identity. Both old handles are invalid after restore.

```blood
namespace game

test "undo a lift replacement in a single slot" {
    let scene = scene3d.World.new(1, 1)
    let lift = scene3d.Body {
        origin: .Placed(scene3d.Authored { id: 10 })
        position: scene3d.Point {}
        platform: true
    }
    let .Some(first) = scene.spawn(lift) else { assert false }
    let .Some(key) = scene.recording(first) else { assert false }
    let saved = scene3d.Checkpoint.new(scene.capacity())
    assert saved.capture(scene)
    assert scene.despawn(first)
    let .Some(replacement) = scene.spawn(lift) else { assert false }
    assert scene.body(first) is .None && scene.resolve(key) is .None
    assert saved.restore(mut scene, 2)
    assert scene.body(replacement) is .None && scene.body(first) is .None
    let .Some(current) = scene.resolve(key) else { assert false }
    assert scene.body(current) == .Some(lift)
}
```

## Reserve, edit and restore a world

1. Reserve `World.new(run, capacity)`. The owner must issue globally unique,
   increasing nonzero u64 run numbers within a comparison session, including
   for restores. The library checks the destination and checkpoint numbers
   on restore. It has no registry for unrelated worlds. Use `fork_into`
   for a second live world. A plain `clone()` duplicates the run number
   and would accept the original's handles.
2. Call `spawn(Body)`. Use `Origin.Placed(Authored)` for a stable nonzero
   u32 scene ID, unique among live placements. Use `Origin.Spawned` with a
   nonzero authored source, tick and ordinal for dynamic provenance. The
   source may have disappeared. The caller owns the scene ID namespace.
3. Use opaque `Handle` values for operations within a run. Lookup checks run,
   slot, occupancy and generation. Removal swaps the last packed row into
   the gap and repairs its slot. Free slots are LIFO. Exhausted generations
   retire. Enumerate `at_slot` from zero to capacity for stable simulation
   order. Authored and recording searches are linear, so constructing many
   unique authored placements is quadratic.
4. Call `set_support(rider, .Some(lift))` or clear with `.None`. Only a
   non-platform may ride a platform. `translate` validates each i64 sum
   before committing any i32 position. A lift scans all rows twice to move
   direct riders once. Removed support keys resolve to absence even after
   slot reuse. There is no simulation transform hierarchy.
5. Reserve `Checkpoint.new(capacity)`. Call `capture(world)`, then
   `restore(mut destination, fresh_run)`. A different capacity, uncaptured
   checkpoint or invalid run fails before replacement. Capacity is fixed.
   Restore preserves rows, support keys, slot generations, free order and
   spawn serial. `equivalent` compares these by slot, including birth IDs,
   ignoring run labels and packed order. It compares a single state.
   For a direct fork into existing storage, call
   `source.fork_into(mut destination, fresh_run)`. The capacity must
   match and the new run number must exceed both existing numbers.
   A refusal leaves the destination and its handles intact. On success
   resolve recording keys again to get handles for the new run.
6. Resolve a saved `Recording` (birth run and serial) to a fresh handle.
   `destination.inspect(source, handle)` reports `SameBirth` for a surviving
   birth, `SamePlacement` for another birth at the same authored ID, or
   `Missing`. Compare placements only within the same scene namespace.
   Dynamic spawns after a fork can share slot, generation, serial and even
   provenance while remaining distinct births. Never rebind a stale
   attachment on placement evidence alone.
7. For a seek between checkpoints, retain each `birth(handle)` when
   recording. Use `replay_spawn` only for those same recorded events, in
   order, after restoring into a fresh run. A different provenance or
   serial fails before allocation. The caller must keep the event with
   its own history. Matching IDs alone cannot prove ancestry or validate
   the body's state. Never accept a birth from a file or an unrelated
   world. New events after a fork use `spawn`.
