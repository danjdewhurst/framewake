# Orthogonal tile maps

Use a `framewake.TileMap` for a rectangular grid of static terrain. Each
cell stores a `Tile` with an image number and an independent collision type.
Use the same map to [draw the visible cells](draw-tiles.md) and
[save or load a terrain archive](tile-archive.md).

```blood
namespace terrain

pub fn main() -> u8 {
    let cell = framewake.Vec2 { x: 16, y: 16 }
    let origin = framewake.Vec2 { x: -16 }
    let .Some(map) = framewake.TileMap.new(8, 4, cell, origin, 3) else { return 1 }
    let .Some(at) = map.world_to_cell(framewake.Vec2 { y: 32 }) else { return 1 }
    if !map.set(at, framewake.Tile { frame: 2, solid: true }) { return 1 }

    let fall = framewake.Vec2 { y: 48 }
    let .Some(hit) = map.motion(framewake.Vec2 {}, cell, fall) else { return 1 }
    if !hit.grounded || hit.velocity.y != 16 { return 1 }

    let branch = map.fork()
    if !branch.set(at, framewake.Tile {}) { return 1 }
    let .Some(clear) = branch.motion(framewake.Vec2 {}, cell, fall) else { return 1 }
    if clear.velocity != fall { return 1 }
    0
}
```

## Coordinates and limits

`TileMap.new(columns: i32, rows: i32, cell: Vec2, origin: Vec2, frames: u16)`
returns `Option<TileMap>`. Read these values with `columns()`, `rows()`,
`cell()`, `origin()` and `frames()`.

- Both counts and both cell dimensions must be positive. The map holds
  at most 65,536 cells. Construction reserves and fills all cells.
- The origin is the world position of the top left of cell (0, 0).
  Columns increase rightwards and rows downwards. On each axis,
  `origin + (count - 1) * cell` must fit in `i32` so every cell can be
  represented as a `Solid`. The exclusive far edge may exceed `i32.MAX`.
  Use `i64` for products and sums when computing world coordinates.
- `world_to_cell(position: Vec2)` returns `Option<Vec2>`. A point on a
  shared edge belongs to the cell on the right or below. Outside the map
  the result is `None`.

## Images and edits

`get(pos: Vec2)` takes zero-based cell coordinates. It returns `Some(Tile {})`
for an untouched cell and `None` outside the map. `Tile {}` has `frame: 0`
and both `solid` and `ledge` set to `false`. Zero skips drawing. For frames 1 through `frames()`,
subtract one to get the [sprite sheet](sheets.md) index. A map with zero
frames can still have invisible walls. A visible tile can be passable.

Use `Tile { solid: true }` to block all four faces. Use
`Tile { ledge: true }` to catch a falling body at the top of the cell.
The [archive](tile-archive.md) uses version 2 while a ledge is present.

`set(pos: Vec2, tile: Tile)` replaces the entire tile. An outside cell, a
frame above the limit or a tile with both collision flags set returns
`false` and leaves the map unchanged. To undo
a successful edit, restore the previous tile. For a batch, call `fork()`
and edit the independent copy. Discard it if any edit fails. Keep the
original map with its world when branching a run. Forking copies the full
grid and takes time and storage proportional to its area.

For a brush that paints several cells at once, use
[`TileHistory`](tile-history.md). Each stroke that changes a tile has one
undo step. A rejected stroke leaves the grid and the redo history unchanged.
[Ledge lab](movement.md#save-the-terrain) uses one stroke to paint
the jump-through surface on a fork. Save the trial map to use the same
terrain in your own controller test.

## Motion

`motion(position: Vec2, size: Vec2, requested: Vec2)` uses world units.
It returns the same `Option<PlatformMotion>` as `platform_motion_with_ledges`
with one solid per solid cell and one horizontal surface per ledge cell.
A nonpositive body size or initial overlap with a solid returns `None`. Otherwise apply the returned velocity for one
tick. The sweep clamps the body's top left to the coordinate limits,
resolves X first, then resolves Y at the new X. Outside space is open.
Ground, ceiling and wall flags describe the final pose, even at rest.
Touching only a corner sets no flag.

A [jump-through ledge](movement.md#jump-through-a-ledge) needs positive
horizontal overlap after X movement. A falling body stops at the nearest
top it reaches from above. A resting body can stand on that top. A body
that rises to the same position has no support from the ledge until a
later tick. Neither the sides nor the bottom of a ledge block motion.
A body that starts below the top can continue through it.

The query checks the starting box, the strips crossed by its leading
edges up to the first obstacle on each axis, and the four final faces.
It skips off-map space. A large body or long sweep can cover the whole
map. Lookup, edits and motion reuse existing storage.

## Platform controls

Call `Controller.start_tiles(position, size, map)` to sample contacts at
rest. For each tick call
`controller.resolve_tiles(position, size, map, rules, buttons)` with the
current world position, body size, `Movement` and one tick of `Buttons`.
Both calls return `Option<Controller>`. Apply `next.motion.velocity` for
one world step and keep `next` only when that step succeeds. On `None`,
keep the previous position and controller. The same movement rules,
jump grace and input buffer apply as for `Controller.resolve` with solids.
Negative speed or gravity and nonpositive jump speed fail resolution.

A jump uses contacts from the previous tick. The controller cannot detect
terrain edits. After changing collision flags, call `start_tiles` again
at the current position before consuming more input. This resets velocity,
jump status, grace and buffered presses. A frame-only edit needs no restart.
For live edits, edit a fork and replace the map and controller together
only after restart succeeds. If a new solid overlaps the body, restart
returns `None`. Discard the fork or correct the edit and try again.

A restart samples the pose at rest. To preserve upward motion through a
ledge, replay the same inputs from the start or restore a compatible
checkpoint with the controller state.

The [missed jump example](../example/terrain.blood) edits the starting
terrain and replays all inputs. This reconstructs velocity and contacts
without carrying stale state from the original run.

## Measure a sweep

Run `blood run movement.tiles.main --release`. The [benchmark](../bench/tiles.blood)
compares `TileMap.motion` with `platform_motion_with_ledges` for identical
8 × 8 bodies.
Each 4 × 4 group of 16-unit cells has one solid in its bottom right corner.
The small map has four solids. The large one has 4,096. Each batch makes
8,192 queries on the 8 × 8 map or 1,024 queries on the 256 × 256 map.
Local sweeps approach all four faces. Crossing sweeps traverse a clear
row from alternating ends. The mixed local sweep adds one ledge two
rows above each solid and alternates groups of four queries between
the two kinds of terrain.

The timer covers reading a query, resolving it and writing the result
on one thread. Setup and output checks are outside the timer. The test
alternates order and compares every result, including the contact flags.
After two warmup pairs it reports the median time per query across ten
batches. Heap allocations and buffer copies are counted on the calling
thread over those batches. Compare the timings on the same hardware.
