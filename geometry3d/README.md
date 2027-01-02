# Geometry for 3D viewers

Add `Dep { name: "geometry3d" }` and `Dep { name: "camera3d" }` to a Blood
0.0.25 package. Include both packages in the workspace. They require no
platform capabilities. Use a [Mesh](mesh.blood) to retain triangles for
drawing and picking. Use a [Writer](writer.blood) for camera-relative
blocks, beams and quads. The host owns all GPU resources.

## Remember who wrote a triangle

A tool that shows a pixel needs the object behind it. Make a `Ledger` with room
for your objects and mark it after you write each one:

```blood
pub fn crates(mut w: geometry3d.Writer, mut out: [f32], mut ledger: geometry3d.Ledger) {
    for id in 1u32..4 {
        w.block(mut out,camera3d.vec(id.to_f64(),0.0,0.0),camera3d.vec(0.8,0.8,0.8),0xffaa44)
        ledger.mark(w,7,id)
    }
}
```

`kind` and `id` are your own numbers. `ledger.parts()` gives the run of corners
of each object, and `geometry3d.owner(parts,corner)` finds one. It returns
`.None` if there were more objects than room. The vertices stay the same. Pass
`geometry3d.Ledger.off()` where no tool is open. It records nothing. Marks
allocate nothing. Call `clear` before the next frame.

## Publish triangles

Reserve one slot per mesh with `Mesh.new(owner, vertex_capacity, index_capacity)`.
Issue a fresh nonzero `u64` owner number for every slot. Never reuse an
owner number, even after dropping the slot. A slot reserves 52 bytes per
vertex and four per index. Choose a positive vertex capacity and keep the
total below 2 GiB and within available memory. Reserve before the frame loop.
Do not clone a slot to make an independent mesh. A clone accepts the
same handles and can have the same revision after different edits.
Publish the vertices and indices in a slot with a fresh owner instead.

```blood
pub fn square(mut mesh: geometry3d.Mesh) -> Option<geometry3d.MeshHandle> {
    let grid = geometry3d.Grid.new(1,1)?
    let points = [grid.vertex(0)?,grid.vertex(1)?,grid.vertex(2)?,grid.vertex(3)?]
    let elements = [0u32; 6]
    if !grid.write_indices(mut elements) { return .None }
    mesh.publish(points,elements)
}
```

`publish(vertices,indices)` copies one triangle list. Each index is a
zero-based `u32` vertex number. Supply `[]` for consecutive triples.
Publication rejects empty geometry, incomplete triangles, excess capacity
requests, out-of-range indices and any nonfinite component after conversion to
f32. This includes vertices outside the index list. It returns `.None` on
failure and keeps the previous mesh. On success, keep the new handle. A
previous handle cannot read, change or dispose of the replacement.

`Vertex` takes `camera3d.Vec3` for position, normal and RGB colour. Supply
positions in one coordinate space. For large scenes use local coordinates,
then transform relative to the eye. The normal defaults to +Y, the colour
to white and the UV pair and both custom scalars to zero. The two custom
channels have fixed types. Give them meanings in your shader.

## Draw and pick the same triangles

```blood
pub fn corner_position(mesh: geometry3d.Mesh, key: geometry3d.MeshHandle,
                       corner: u64) -> Option<camera3d.Vec3> {
    let view = mesh.view(key)?
    view.position(view.index(corner)?)
}
```

`mesh.view(key)` rejects a stale or foreign handle. Use this read-only
borrow until the next mutation. For each triangle, read three consecutive
corners in `0..view.corner_count()`. Use `view.corner(i)` for all attributes,
or `view.index(i)` to resolve either draw form. `view.vertex(j)` and
`view.position(j)` take a **vertex number** in `0..view.vertex_count()`.
Each checked lookup returns `.None` outside its range.

| Read-only upload slice | Layout |
| --- | --- |
| `view.words()` | Ten f32 words per vertex. Position XYZ, normal XYZ, colour RGB and `custom_f32`. |
| `view.uvs()` | One `[f32; 2]` per vertex. |
| `view.tags()` | One `custom_u32` per vertex. Use an integer GPU attribute to preserve all 32 bits. |
| `view.indices()` | Empty for a non-indexed draw. Otherwise one u32 per corner. |

`view.bounds()` gives the axis-aligned `min` and `max` of the packed f32
positions, including unused vertices. Picking reads those same positions
widened to f64. The bounds have the same coordinate space as the positions.

## Update a range

`mesh.update(key, first, vertices)` replaces a nonempty contiguous range
starting at a **vertex number**. It checks the whole range before writing.
On success, upload just that range. The handle and index list stay valid.
The bounds scan visits all positions so either extreme can move inward.
`view.revision()` starts at one and advances with each successful patch.
Cache uploads by handle and revision together. After a missed update,
resynchronise the complete mesh. On false, keep the previous draw. The
mesh, bounds and revision are unchanged. Replace topology with `publish`.

`mesh.dispose(key)` invalidates the handle and keeps the reservation for
reuse. It returns false on a stale handle. Drop the slot to release CPU
memory. Delete its GPU buffers separately. Keep both kinds of handle out
of recorded state.

`Grid.new(width,depth)` counts cells. Allocate `grid.vertex_count()`
vertices and `grid.index_count()` indices. `grid.vertex(i)` gives a point
in the unit XZ square with UV equal to XZ. X varies fastest.
`grid.write_indices(mut indices)` needs the exact size and winds triangles
towards +Y. See the [Skyhook grid](../experiments/mesh3d/net.blood) for
a moving patch and [both device checks](../experiments/mesh3d/README.md)
for reference comparisons.

## Write blocks and beams

```blood
pub fn draw(mut words: [f32], camera: camera3d.Camera) -> Option<u64> {
    let w = geometry3d.Writer.for_camera(words,0,camera)?
    w.reset(camera3d.vec(2.0,0.0,0.0))
    w.block(mut words,camera3d.vec(0.0,0.0,0.0),
            camera3d.vec(1.5,0.2,0.8),0x217758)
    w.beam(mut words,camera3d.vec(0.0,0.1,0.0),
           camera3d.vec(0.0,1.1,0.0),0.04,0xffb54e)
    w.count()
}
```

To retain a successful, nonempty draw, pass
`words[..count*geometry3d.STRIDE]` to `mesh.publish_stream`. Exclude any
header when the writer starts at a nonzero offset. This adapter preserves
the material in `custom_f32` and clears UV and integer tags. Skip a successful
empty draw. Discard a failed draw.

`for_camera` uses the camera's clipping distance. It selects opaque faces
with parallel rays in an orthographic view and rays from the eye in a
perspective view. For a perspective view you can also call
`Writer.new(words,0,eye,forward,near)`. Use the projection's near distance.
The writer normalises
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
