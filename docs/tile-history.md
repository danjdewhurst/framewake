# Paint and undo tiles

Use `framewake.TileHistory` to edit a [tile map](tiles.md) offline. Pass
`move map` to transfer ownership or `map.fork()` to keep the original.
Read the current grid through `map()`. Only the history can change it.

Try [Studio Terrain](../studio/TERRAIN.md) for a working brush, flood fill
and connected tiles. It shares one undo order across three layers.

In a Blood 0.0.25 workspace package that depends on `framewake`, save this
as `brush.blood` and run `blood run brush.main`. Success exits with code 0.

```blood
namespace brush

pub fn main() -> u8 {
    let cell = framewake.Vec2 { x: 16, y: 16 }
    let .Some(map) = framewake.TileMap.new(2, 1, cell, framewake.Vec2 {}, 1) else { return 1 }
    let .Some(history) = framewake.TileHistory.new(map.fork(), 8) else { return 1 }
    let wall = framewake.Tile { frame: 1, solid: true }
    let left = framewake.Vec2 {}
    let right = framewake.Vec2 { x: 1 }
    let stroke: Vec<framewake.TileEdit> = [
        framewake.TileEdit { at: left, tile: wall },
        framewake.TileEdit { at: right, tile: wall }
    ]
    if !history.paint(stroke.view_of()) || history.remaining() != 6 { return 1 }
    if !history.undo() || history.map().get(left) != map.get(left) { return 1 }
    if !history.redo() || history.map().get(right) != .Some(wall) { return 1 }
    0
}
```

## Group and capacity rules

- Construction reserves space for `limit` writes. Zero disables painting.
  Limits above 65,536 return `None`. No group is evicted to make room.
- `paint` checks the entire brush before changing the map or history.
  A brush longer than `limit`, a cell outside the grid, a frame above
  `map().frames()` or a tile with both `solid` and `ledge` set returns
  `false`. Use zero-based cell coordinates.
- Empty brushes and valid brushes that repeat only current values return
  `true` without consuming space or clearing redo, even at full capacity.
- If any write changes a tile, all writes count, including repeats. A
  brush that changes a cell and restores it still forms one group.
  `remaining()` includes space held by redo. If the group exceeds that
  space, the call returns `false` and preserves the map and both histories.
  Otherwise it replaces the redo tail and applies the writes in order.
- `undo()` restores one group in reverse order. `redo()` reapplies it in
  order. Each returns `false` without changes when its corresponding
  `can_undo()` or `can_redo()` is false.

Reuse the brush buffer to avoid allocations. History operations use the
reserved storage. They affect tiles only. After collision changes, follow
the [controller restart rules](tiles.md#platform-controls).
