# Terrain archive (FWTM version 1)

Call `map.serialize()` to get an owned `Vec<u8>`. Pass the bytes to
`TileMap.deserialize(data: [u8])` to get an independent `Option<TileMap>`.
Both operations work offline and perform no file I/O. The archive stores
the [tile map](tiles.md) only. Supply the matching sprite sheet separately.

## Layout

All offsets are in bytes. Integers are little endian. Signed fields use
two's complement. The header occupies exactly 36 bytes.

| Offset | Type | Value |
| ---: | --- | --- |
| 0 | 4 bytes | ASCII `FWTM` |
| 4 | u32 | Version 1 |
| 8 | u32 | Columns |
| 12 | u32 | Rows |
| 16 | i32 | Cell width |
| 20 | i32 | Cell height |
| 24 | i32 | Origin X |
| 28 | i32 | Origin Y |
| 32 | u16 | Frame count |
| 34 | 2 bytes | Both zero |

Cell (x, y) starts at `36 + 3 * (y * columns + x)`. Start at (0, 0)
and write each row from left to right, top row first. Each cell stores a
`u16` frame followed by a `u8` solid flag (0 for passable, 1 for solid).
Frame zero draws nothing. A solid cell can use frame zero even if the
frame count is zero. No frame may exceed the frame count.

Both grid counts and both cell dimensions must be positive. Each axis
must fit the last cell's origin in an `i32`. The grid holds at most
65,536 cells. The length must equal `36 + 3 * columns * rows` bytes
(39 to 196,644 bytes). No padding or trailing data is allowed.

## Recovery

Keep the current map until decoding succeeds. An unknown version, invalid
field or wrong length returns `None`. Discard the failed load and keep
using the current map. On success, keep the previous map to undo a
replacement. To undo one edit, restore the tile returned by `get` before
the edit with `set`. For a batch, edit a `fork()` and discard it if any
edit fails. [Tile history](tile-history.md) keeps undo and redo groups
in memory. The archive stores the resulting cells only.

When saving, write a separate candidate and check the bytes against the
serialized output before replacing a known good copy. A valid archive can
still contain the wrong terrain. Version 1 has no checksum.
