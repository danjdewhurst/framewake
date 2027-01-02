# Game shaders and render targets

`effects3d` is an experimental Blood 0.0.25 package. A game describes
its shaders, inputs, images and pass order in Blood. A small device layer
executes the same draws on Linux OpenGL and WebGL 2. No display is
needed to check a description or run the game simulation.

Try [Signal](../experiments/signal/README.md) to change a shader while
Gantry or Skyhook is paused. The [Gantry](../experiments/signal/gantry.blood)
and [Skyhook](../experiments/signal/skyhook.blood) adapters choose different
cameras, palettes and depth rules. The shared [monitor](../experiments/signal/scope.blood)
uses the public API below. The hosts have no lighting or shader choices
for either game.

## Start with one draw

Add `effects3d`, [geometry3d](../geometry3d/README.md) and
[camera3d](../camera3d/README.md) to the workspace. Give the drawing
package `Dep { name: "effects3d", allow_ffi: true }` and a direct
dependency on each other package it uses. Keep the GL capability and
live renderer outside the simulation and its saved data.

This draw expects a mesh in clip space with RGB vertex colours. The game
chooses both GLSL names. A call can change the gain without relinking.

```blood
namespace swatch

pub fn effect() -> effects3d.Effect {
    let draw = effects3d.Draw {
        name: "Swatch", layout: .Mesh
        vertex: r#"in vec3 point;
            in vec3 paint;
            out vec3 rgb;
            void main() { gl_Position = vec4(point, 1.0); rgb = paint; }"#
        fragment: r#"in vec3 rgb;
            uniform float gain;
            out vec4 pixel;
            void main() { pixel = vec4(rgb * gain, 1.0); }"#
        attributes: [
            effects3d.Attribute { name: "point", field: .Position },
            effects3d.Attribute { name: "paint", field: .Colour }
        ]
        uniforms: [effects3d.Uniform { name: "gain", binding: .Float }]
    }
    effects3d.Effect {
        passes: [effects3d.Pass { output: .Screen, draws: [move draw] }]
    }
}

pub fn present(r: effects3d.Renderer, mesh: geometry3d.MeshView, gain: f32)
        -> u64 needs { effects3d.GL } fails { effects3d.Error } {
    let args = [effects3d.Argument { name: "gain", value: .Float(gain) }]
    r.draw([effects3d.Batch { geometry: .Mesh(mesh), arguments: args }])?
}
```

Call `effects3d.Renderer.open(swatch.effect(),size)?` once with the
drawable size in pixels. Call `swatch.present(r,mesh,gain)?` for each
frame. The result counts submitted vertex and index bytes. Keep the
mesh view alive only for the draw. Call `r.close()` before destroying
the context. Use `try` to catch an `.Err(problem)` and show
`problem.message` to the developer.

## Draw many copies of a mesh

A level can show one tree a thousand times. Keep the mesh on the device
and send one row for each copy. Then one draw shows all of them.

1. Call `r.keep(words,indices)?` once. The words are those of a
   `geometry3d` vertex: position, normal, colour and a custom float. You
   can free your own copy of them afterwards. It returns a `Kept` handle.
2. Describe the draw with `layout: .Copies`. It can have a camera header
   like a stream. `.Row(0)` to `.Row(3)` are the four `vec4` of a copy.
   Their meaning is yours, such as three rows of a matrix and a tint.
3. Draw with `.Copies(effects3d.Copies { view, rows, runs })`. Each
   `Run` draws a range of indices of one kept mesh, for a range of rows.

```blood
let run = effects3d.Run { mesh: tree, first: 0, count: 36, row: 0, rows: 1000 }
r.draw([effects3d.Batch { geometry: .Copies(effects3d.Copies { view: header, rows, runs: [run] }) }])?
```

Put runs of the same mesh next to each other, because a change of mesh
binds its buffers again. All rows of a batch go to the device in one
upload, and `draw` counts only these bytes. Levels of detail can be
ranges of one mesh. An old handle fails before the first clear. This
happens after `discard`, a context loss or `close`, also if the slot has
a new mesh, and with a mesh of another renderer. Meshes do not come back by themselves after a loss. Keep them
again. `replace` and `resize` leave them in place.
A `Batch` cannot be copied since it can hold copies. If you need one
twice, keep its `geometry` and `arguments` and build it again.
`r.kept_bytes()` counts their payload. [regions3d](../regions3d/README.md)
makes the rows and runs of a whole level.

## Bind the inputs

Supply GLSL bodies without a version directive. Use the common subset
of GLSL 330 core and GLSL ES 300. The device prepends the version, ES
high precision defaults and `#line 1`. Use a single `out vec4 pixel;`
with premultiplied alpha. Both devices check that the linker assigns
`pixel` to location zero. The renderer appends an unused function
to check the output type at compile time. Reserve `fwfxCheckOutput`
for this check. If a diagnostic mentions that name, check the
declaration of `pixel`. The renderer cannot
guarantee a write on every path. Compile only trusted local code. This API
cannot sandbox a driver or stop an expensive shader.

Declare every active shader input exactly once. Names are ASCII GLSL
identifiers up to 63 bytes. Avoid the reserved `gl_` prefix. A vertex
shader can read `gl_VertexID` without a declaration. At link
time the renderer queries the actual locations, types and array sizes.
A missing, extra or optimised-out input rejects the candidate. The
portable limits here are 16 attributes, 64 uniform declarations and
16 samplers per draw. Drivers may impose tighter resource limits.

| Attribute field | Shader type | Source |
| --- | --- | --- |
| `.Position`, `.Normal`, `.Colour` | `vec3` | Every layout |
| `.Custom` | `float` | Mesh custom float or stream material |
| `.Row(0)` to `.Row(3)` | `vec4` | A row of `.Copies`, the same for all corners of a copy |
| `.UV` | `vec2` | Mesh UVs |
| `.Tag` | `uint` | Mesh custom integer, kept at full 32-bit precision |

For `.Mesh` use a current `geometry3d.MeshView`. Indices are optional.
For `.Stream` pass exactly the 32-float camera header and the complete
triangle list from [renderer3d.render](../renderer3d/README.md) or a
compatible writer. Slice to `geometry3d.HEADER + count*geometry3d.STRIDE`.
A header alone is a valid empty draw. Discard failed writer output.

| Uniform binding | Shader type | Value |
| --- | --- | --- |
| `.Float`, `.Int` | `float`, `int` | Named `.Float(f32)` or `.Int(i32)` argument |
| `.Vector`, `.Matrix` | `vec4`, `mat4` | Named array of 4 or 16 floats, column-major for matrices |
| `.Projection`, `.Data` | `mat4`, `vec4[4]` | Words 0–15 and 16–31 of the camera header |
| `.Sample(.Image(i))` | `sampler2D` | Image at zero-based index `i` in the effect |
| `.Sample(.Colour(p))`, `.Sample(.Depth(p))` | `sampler2D` | RGBA8 colour or normalised depth24 from earlier pass `p` |

`effects3d.scene(name,vertex,fragment)` builds a stream draw with
`position`, `normal`, `colour`, `material`, `uVP` and `uData`. Use
`Draw` directly to change names or omit unused inputs. For `.Data`
give the base name only and use all four vectors. Other arrays, uniform
blocks and other sampler types are outside this interface.

## Draw another view

1. Put the second camera in pass 0 with output `.Offscreen(2)`. It owns
   a distinct pair of textures at half the drawable width and height.
   Use `output.extent(size)` to get the exact size for its projection.
   Each dimension rounds down to at least one pixel.
2. In the final `.Screen` pass, draw the main camera, then the monitor
   mesh with `depth: false`. Bind its samplers to `.Colour(0)`, `.Depth(0)`
   and an optional game image. Depth is the stored window depth in 0…1.
   For the ordinary perspective projection, axial metres are
   `near * far / (far - z * (far - near))`. Use the second camera's
   near and far planes.
3. Pass three batches to `r.draw` in that order. Arguments within each
   batch can be in any order. Invalid types, missing or duplicate
   arguments, nonfinite values and incomplete streams fail before the
   first clear. Keep simulation ticks and seeks separate from drawing.

Every pass has at least one draw. Only the last pass writes to the
screen. A sampler can read any **earlier** pass. Self-reads and forward
references fail during `effect.validate()`, including every possible
cycle. Validation makes no GL calls. Open and replacement validate
automatically. Each pass clears to opaque black and far depth. Depth
testing defaults to on. All textures clamp to the edge and use nearest
sampling. Images have tightly packed RGBA8 bytes, bottom row first.
Drawable and image dimensions must be in 1…16384 and fit the device.

## Reuse a captured view

Use `.Fixed(effects3d.Size { width: 128, height: 128 })` for a target
independent of the drawable aspect. Put static views first in the pass
list. Give each of these passes an identical single stream draw. Supply
one `effects3d.View { arguments }` per pass. Bind each viewpoint with
named arguments. The stream header and triangles are common to all views.

Call `r.capture_views(words,views)?` with at least one view. The renderer
validates every argument before the first clear. It links a single
program for matching views, uploads the vertices once and draws each
target with its own arguments. Call `r.draw_after(views.len(),remaining)?`
with just the remaining batches for each presentation. This leaves the
captured targets untouched. Both calls return their submitted byte counts.
The bundled GL adapters implement `fwfx_redraw(vertices)` with a
non-indexed triangle draw from the bound vertex array. Custom adapters
using this path must implement the same call without replacing its data.

Repeat the capture when its inputs change. Repeat it after a successful
replacement, size change, full draw or context restore. A missing capture
or a different count fails before the first clear. A rejected batch keeps
the previous capture. A driver error during capture can partially overwrite
it, so the renderer requires a complete recapture. Prepare a second renderer
if you need to keep the last good picture on any error.

## Replace, resize and recover

- `r.replace(move candidate)` prepares the whole candidate before
  releasing old resources. On a shader, binding or allocation error,
  draw the previous descriptor with its previous batches. Keep an old
  descriptor in the game if a successful edit must be undoable.
- `r.resize(size)` prepares all new targets before retiring old ones.
  Commit the new projection and canvas size only on success. Replacing
  or resizing temporarily needs storage for both sets. A driver error
  during submission can leave a partial frame. Redraw the full frame
  after recovery.
- After a context loss call `r.lost()` on each affected renderer and
  forget the device's old object mappings. Never delete those names
  in a new context. With the replacement current, call
  `r.restore(size)` to rebuild the last accepted sources and images.
  A failed restore keeps the descriptor and accepts another attempt.
- `r.texture_bytes()` counts nominal image and target bytes. It excludes
  the window, geometry, driver padding and internal copies.
  `r.close()` releases a live or lost renderer once. Copies share its
  lifetime. Closed handles and concurrent use are refused.

## Connect a host

Use one current context on the creating thread. The renderer owns GL
state for its draws. Start with default GL state, a single-sample
drawable with RGB8 and depth24, and no outstanding GL errors. A caller
that also draws with raw GL must restore the defaults before returning
control. No GL state is saved for other renderers.

On Linux x86-64, link the Blood static library with [gl.c](gl.c) and
libGL. Use `-isystem experiments/gantry` from the repository root for
the existing Linux ABI declarations. The application supplies the GL
3.3 core context. On the web, use [webGL](gl.mjs) with a WebGL 2
context and a callback returning the current Wasm memory. Pass
`{env: device.env}` to WebAssembly instantiation. Call `device.lost()`
on context loss. Build the importing Wasm package with
`common: Link { ld_flags: ["--allow-undefined"] }` in its FFI declaration.
See [the verified builds](../experiments/signal/build.sh) and
[Wasm bridge](../experiments/signal/player.mjs). Neither device layer
is needed by the 2D release.
