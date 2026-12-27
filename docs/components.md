# Game-owned components

Use one `framewake.Components<T>` per kind of game data. Each live entity can
have one value in each store. Choose a `Copy` type and keep the stores alongside
the world. The game decides when to update them. `World.step` leaves them alone.

This test belongs in a game package that depends on `framewake`.

```blood
namespace flight

@derive(Copy)
struct Health { points: i32 }

@derive(Copy)
struct Item { collected: bool }

test "try damage without changing the original game" {
    let world = framewake.World.new(2)
    let health: framewake.Components<Health> = framewake.Components.new(world)
    let items: framewake.Components<Item> = framewake.Components.new(world)
    let .Some(pilot) = world.spawn(framewake.Vec2 {}, .None) else { assert false; return }
    let .Some(key) = world.spawn(framewake.Vec2 {}, .None) else { assert false; return }
    assert health.set(world, pilot, Health { points: 3 })
    assert items.set(world, key, Item { collected: false })

    let trial = world.fork()
    let trial_health = health.fork()
    let trial_items = items.fork()
    let .Some(hp) = trial_health.get(trial, pilot) else { assert false; return }
    assert trial_health.set(trial, pilot, Health { points: hp.points - 1 })
    assert trial_items.remove(trial, key)

    let total = 0i32
    health.each(world) { _, value => total += value.points }
    assert total == 3 && items.get(world, key) is .Some
}
```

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
