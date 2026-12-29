# Geometry for 3D viewers

Add `Dep { name: "geometry3d" }` and `Dep { name: "camera3d" }` to a Blood
0.0.25 package. Include both packages in the workspace. They require no
platform capabilities. The caller supplies storage and decides how to draw it.

```blood
pub fn draw(mut words: [f32], camera: camera3d.Camera) -> Option<u64> {
    let w = geometry3d.Writer.new(words,0,camera.eye(),camera.forward(),0.08)?
    w.reset(camera3d.vec(2.0,0.0,0.0))
    w.block(mut words,camera3d.vec(0.0,0.0,0.0),
            camera3d.vec(1.5,0.2,0.8),0x217758)
    w.beam(mut words,camera3d.vec(0.0,0.1,0.0),
           camera3d.vec(0.0,1.1,0.0),0.04,0xffb54e)
    w.count()
}
```

Use the same near distance as the projection. This example uses 0.08 metres.
Use a perspective camera for opaque face selection. The writer normalises
the supplied view direction. It rejects a zero direction, a nonfinite eye or
direction, a nonpositive or nonfinite near distance and offsets past the end.

## Storage and failure

The start offset counts f32 words. Pass the same buffer to every operation.
`count()` returns only the vertices appended since construction. A quad takes
60 words. A complete box or beam needs at most 360. Reserve that storage before
the frame. A successful draw may emit zero vertices. Each triangle has three
vertices, each with `geometry3d.STRIDE` words in this order.

| Words | Meaning |
| --- | --- |
| 0–2 | Position relative to the eye |
| 3–5 | Face normal, which can have a length other than one |
| 6–8 | Red, green and blue in 0..1 for solids |
| 9 | Caller-defined material number converted to f32 |

A failed writer returns `.None` until you create a new one. Discard that draw.
The writer may have stored complete earlier faces. It never writes half a quad
or overwrites the prefix. Resetting the local transform cannot clear a failure.
A changed buffer length, insufficient space or an output component that would
become infinite or NaN invalidates a write. Keep the previous complete frame
until the new one succeeds. To write a single imported vertex independently,
`geometry3d.write_vertex` checks its offset and all components before writing.
It returns false without touching the buffer on failure.

## Coordinates

- `reset(centre)` sets the local origin, restores +X forward and selects
  material zero. `turn(centre, forward)` preserves the material. Supply a
  horizontal unit direction. Local +Y is up and +Z is right.
- `block` takes a local centre and positive full dimensions. `beam` joins
  local endpoints with a positive square width. Equal endpoints emit nothing.
  `solid` takes a world-space centre and three orthogonal full edge vectors in
  right-handed order. Supply closed opaque boxes. All positions use f64 until
  subtraction of the eye. The tint is the low 24 bits of 0xRRGGBB.
  The sum of the squared lengths of the eye-relative centre and the three
  edge vectors must not exceed 1e76. This check bounds every corner before
  the writer converts it to f32.
- A box entirely behind the near plane emits nothing. Within a millimetre of
  an intersection the writer keeps all six faces so clipping can reveal the
  inside. Otherwise it skips hidden faces. The renderer still clips triangles.
- `quad` takes four already eye-relative corners, a normal and a colour. It
  emits ABC and ACD in that order. It does no culling. Use `geometry3d.rgb`
  for a tint. Keep material numbers within the exact f32 integer range.

From the repository root run `blood test geometry3d --engine native --release`.
The Gantry, Deck View and Jump View checks exercise the same word layout on
Linux and WebAssembly.
