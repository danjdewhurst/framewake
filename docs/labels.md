# Bitmap labels

For other scripts, wrapping or larger text, use [typeset](../typeset/README.md).

Use `draw.View.label` for a single line of printable ASCII (space through
`~`). Lowercase letters use the same pixels as capitals. Each cell is 5 × 7
pixels with a one-pixel gap between cells. A positive integer scale multiplies
both the cells and the gap. `draw.label_width` counts spaces and omits the
final gap.

In a package that depends on `draw` and `framewake`, add this test and run
`blood test --engine native -k "center a label"`.

```blood
test "center a label" {
    let view = draw.View { width: 80, height: 20 }
    let buf = Vec.filled(1600, 0u32)
    let pixels = buf.view_of_mut()
    let text = "Go! 2"
    let .Some(w) = draw.label_width(text, 2) else { assert false; return }
    assert w == 58
    let at = framewake.Vec2 { x: (view.width - w) / 2, y: 3 }
    let white = draw.rgba(255, 255, 255, 255)
    assert view.label(mut pixels, at, text, 2, white)
    assert pixels[3 * 80 + 13] == white
}
```

`at` is the world position of the top left of the first cell. For a fixed HUD,
use a view with a zero camera as above. Supply exactly `width * height`
straight RGBA8 pixels. The view clips the label and blends each ink pixel
once, as for `View.fill`. Empty text measures zero. Empty and fully clipped
labels succeed on valid input.

Both calls reject lines longer than 4,096 bytes, unsupported characters
(including tabs and newlines), nonpositive scales and scaled widths or
heights that exceed `i32.MAX`. Measurement returns `None` on failure.
Drawing also checks the view and buffer. Any failure returns `false`
without changing a pixel. Both calls reuse caller storage.
