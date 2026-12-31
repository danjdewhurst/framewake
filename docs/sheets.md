# Sprite sheets

For keyed cells, skeletal poses, event markers and blends, see
[Studio Animation](../studio/ANIMATION.md). For equal time per frame,
use the grid below.

Use a tightly packed grid of equal-sized frames. Number them from zero,
left to right across each row, starting at the top. A 72 × 48 image of
24 × 24 sprites has frames 0, 1, 2 on top and 3, 4, 5 below.

Decode the PNG once. Pass the number of simulation ticks since the walk
started to this function. At ticks 0, 4, 8, 12 and 16 it draws frames
2, 3, 4, 5 and 2 respectively.

```blood
fn walk(view: draw.View, mut pixels: [u32], image: draw.Image,
        elapsed: u64, at: framewake.Vec2, left: bool) -> bool {
    let sheet = draw.Sheet {
        width: image.width, height: image.height
        frame_width: 24, frame_height: 24
    }
    let anim = draw.Animation {
        first: 2, count: 4, ticks_per_frame: 4, looping: true
    }
    view.animation(mut pixels, image.pixels.view_of(), sheet, anim, elapsed, at, left)
}
```

Set `looping` to `false` to hold frame 5 from tick 12 onward. The caller
controls the start tick and restart policy. Drawing never advances time.
For a still pose, `sheet.frame(3)` returns the source rectangle at (0, 24).
Use `sheet.animation_frame(anim, elapsed)` for the timed rectangle.
Both return `Option<draw.Rect>` and check geometry without reading pixels.

For raw pixels, pass a slice of straight RGBA8 words with red in the low
byte in place of `image.pixels.view_of()`. Supply the atlas width and height
in pixels. Reuse both buffers. Selection and drawing need no heap allocation
or buffer copy. PNG decoding is separate setup work.

All dimensions must be positive. Each frame dimension must divide the
corresponding atlas dimension exactly. There is no padding, spacing or
support for variable-sized cells. The whole animation must fit, and both
`count` and `ticks_per_frame` must be positive. Invalid selections return
`None`. Drawing returns `false` without writing for invalid selections or
incorrect buffer lengths, even off screen. As with `View.sprite`, the
position is the world top left, horizontal flip precedes camera clipping,
and transparent pixels preserve the destination. A fully clipped valid
draw returns `true`.
