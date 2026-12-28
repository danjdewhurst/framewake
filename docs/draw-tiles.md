# Draw a tile map

Call `view.tiles(mut pixels, atlas, sheet, map)` to composite a
[TileMap](tiles.md) over the current view. Cell (0, 0) starts at the map's
world origin. The camera can cut through any cell. Frame 0 leaves the
destination alone. Frames 1 through `map.frames()` select sheet frames
starting at the top left, moving right and then down. The `solid` flag
only affects collision.

In a package that depends on `draw` and `framewake`, add this test below the
namespace declaration. Run `blood test --engine native -k "clip a tile layer"`.

```blood
test "clip a tile layer" {
    let cell = framewake.Vec2 { x: 2, y: 1 }
    let origin = framewake.Vec2 { x: -2 }
    let .Some(map) = framewake.TileMap.new(3, 1, cell, origin, 2) else { assert false; return }
    assert map.set(framewake.Vec2 {}, framewake.Tile { frame: 1 })
    assert map.set(framewake.Vec2 { x: 1 }, framewake.Tile { solid: true })
    assert map.set(framewake.Vec2 { x: 2 }, framewake.Tile { frame: 2 })

    let red = draw.rgba(255, 0, 0, 255)
    let blue = draw.rgba(0, 0, 255, 255)
    let atlas: Vec<u32> = [blue, red, blue, blue]
    let sheet = draw.Sheet { width: 4, height: 1, frame_width: 2, frame_height: 1 }
    let view = draw.View { width: 4, height: 1, camera: framewake.Vec2 { x: -1 } }
    let buf = Vec.filled(4, 0u32)
    assert view.tiles(mut buf.view_of_mut(), atlas.view_of(), sheet, map)
    // One pixel from each edge tile and a two-pixel invisible wall.
    assert buf[0] == red && buf[1] == 0 && buf[2] == 0 && buf[3] == blue
}
```

Supply exactly `width * height` straight RGBA8 pixels for each of the view
and atlas. Both must have positive dimensions. The atlas must contain
whole frames the size of a map cell and cover every declared frame, even
unused ones. A collision-only map still needs a valid sheet.

Invalid input returns `false` before any write. A valid empty or fully
clipped layer returns `true`. Drawing visits only cells that intersect
the view and uses `View.sprite` for clipping and source-over blending.
It allocates no heap storage and copies no buffers.
