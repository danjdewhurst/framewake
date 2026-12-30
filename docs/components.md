# Game-owned components

Use one `framewake.Components<T>` per kind of game data. Each live entity can
have one value in each store. Choose a `Copy` type and keep the stores alongside
the world. The game decides when to update them. `World.step` leaves them alone.

The [flight example](../example/components_tests.blood) defines two game
types. It changes health and removes an item on a trial branch, then checks
the original values. Here is the health update for a live pilot.

```blood
@derive(Copy, Eq)
struct Health { points: i32 }

fn damage(world: framewake.World, mut health: framewake.Components<Health>,
          pilot: framewake.Entity) -> bool {
    let .Some(hp) = health.get(world, pilot) else { return false }
    if hp.points <= 0 { return false }
    health.set(world, pilot, Health { points: hp.points - 1 })
}
```

Create the store once with
`let health: framewake.Components<Health> = framewake.Components.new(world)`.
Use `health.set(world, pilot, Health { points: 3 })` to initialize the pilot.

To expose selected values to a tool, [declare inspectable fields](inspection.md).
Use the same declarations in a native query and an offline inspector.
A rejected batch leaves the original component stores intact.

## Storage and lifetime

- `new` reserves and initializes one optional entry per world slot. `fork`
  copies the store. Both take time and space proportional to world capacity.
- `set` inserts or replaces a value. `get` returns a copy or `.None`.
  `remove` returns true only if it removed a live component. All three take
  constant time. A stale handle or a capacity mismatch returns false or
  `.None` and leaves the store unchanged.
- `each` scans capacity in increasing slot order. It passes the opaque entity
  and its value to the callback. It skips stale entries and visits nothing
  for a capacity mismatch. The callback borrows the world and store for
  reading. Apply changes to them after the scan.
- Despawning invalidates the component immediately. The old entry can remain
  in memory until overwritten. A replacement entity starts without a value
  even when it reuses the same slot.

World identity is the caller's responsibility. Two worlds of the same capacity
can issue identical handles. Fork the world and all its stores at the same
point, then keep each set together. Mixing branches or restoring an earlier
world alone can make an unrelated value appear valid.

World comparisons, timeline checkpoints, replay and archive serialization
do not include these stores. To rewind, restore matching game state or rebuild
it from the same inputs. Compare game values separately when checking replay.

## Validate and compare a branch

Call `health.valid(world)` before accepting a store. It checks capacity and
the owner of every occupied entry. An older generation can safely remain
after despawn. A handle for a slot the world has yet to issue, or for a
generation a future spawn could issue, fails validation. This check cannot
prove which world produced a handle.

For a value type that also implements `Eq`, use
`health.same(world, other_health, other_world)`. Both stores must be valid
and the capacities must match. The comparison checks each live component's
handle and value. A stale entry compares equal to an empty entry. Both
operations scan capacity without allocating. Check
`world.difference(other_world)` separately for motion, ticks and allocation
state.

Use `world.same_allocation(other_world)` when you can reconstruct the
expected handles without replaying movement. It compares capacity, slot
generations, occupancy and the order of free slots. It ignores ticks,
positions and velocities.

[Firefly](../starter/game/checkpoint.blood) takes a typed in-memory copy
with `g.checkpoint()`. Use `saved.resume()` for an independent game or
`g.restore(saved)` to replace a game. A failed restore leaves the game
unchanged. The saved boundary remains reusable. The game checks the current
course, actor handles, live sensors, movement, light count and outcome.
It removes collected lights in course order on a temporary world and checks
that future spawns will receive the same handles. The restored game
starts with fresh collision scratch space. `g.same(other)` compares the
world, live sensors, actor list, score and status. Verifying the inputs
that led to that boundary still requires replay.
