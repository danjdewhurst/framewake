# Gantry art

This experiment builds a single triangle stream from a supplied presentation
snapshot. It has no simulation, file, network or clock dependencies. Geometry
and animation come from Blood 0.0.25. Both hosts use the same shader sources.

## Build in isolation

From this directory, copy the renderer, camera and geometry packages into a small workspace.

```sh
set -eu
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
export BLOOD_WASM_LD="$(command -v wasm-ld)"
work=$(mktemp -d)
mkdir "$work/gantryart" "$work/camera3d" "$work/geometry3d"
cp ../../camera3d/*.blood "$work/camera3d/"
cp ../../geometry3d/*.blood "$work/geometry3d/"
cp *.blood "$work/gantryart/"
echo 'Workspace { toolchain: "0.0.25", members: ["camera3d", "geometry3d", "gantryart"] }' > "$work/workspace.blood"
cd "$work/gantryart"
blood check
blood lint
blood test gantryart --engine native --dev
blood test gantryart --engine native --release
blood build gantryart --release --emit cdylib --emit-header "$work/art.h" -o "$work/art.so"
blood build gantryart --release --target wasm32-unknown-unknown --emit cdylib -o "$work/art.wasm"
```

## Snapshot

Call `art_frame(state,24,tiles,207,camera,4,out,655392)`. Pass a separate
pointer and element count for each slice. Allocate the output once. The
return value is the vertex count. Discard the output on zero, which indicates
an invalid slice length, invalid camera, out-of-range position or insufficient
geometry capacity.

All positions are signed integers at 36,000 units per metre. Y points up.
The 24 signed 32-bit state words are as follows.

| Offset | Meaning |
| --- | --- |
| 0–3 | 60 Hz tick, cell mask, status, facing bits |
| 4–9 | Courier minimum XYZ, maximum XYZ |
| 10–13 | Ghost visibility, minimum XYZ |
| 14–15 | Collision display, support ID or zero |
| 16–18 | Contact normal XYZ |
| 19–21 | Velocity XYZ in units per tick |
| 22–23 | Ghost facing bits and its support ID (zero in the air) |

Facing bits 1, 2, 4 and 8 point along +X, −X, −Z and +Z. Bit 32 selects
the running cadence. With no direction the courier stands facing +X.

Supply 23 records of nine signed 32-bit words in route order. Each record
holds ID, kind, cell index, minimum XYZ and maximum XYZ. Kinds 0–4 are fixed
deck, moving deck, power cell, vent and gate. The numbered deck arrows use
the next deck's centre. A removed body has ID zero. Keep its row in place.
The frame skips its geometry, bounds and glow. The preceding arrow then
points straight ahead. Supports below collision boxes and distant buildings
are scenery. Collision diagnostics trace nearby boxes and use depth
testing, including for the normal and velocity arrows. Collecting a cell
hides its mesh and glow. Its trigger remains visible in the inspector
until a scene edit removes it.

Use positive extents for decks and vents. The drawing keeps the surface
when its supports or inset strips would have zero or negative width.
Here the deck is 3 m wide and the 26 cm vent behind the courier emits a
single plume. These decorations have no effect on collision.

![Three-metre deck with a narrow striped vent behind the courier](narrow.png)

Use four floats for yaw, pitch, distance and width divided by height.
Start with `[0.28, 0.40, 7.5, aspect]`. Angles are radians. Zero yaw looks
along +X. Positive yaw moves the eye toward +Z. Positive pitch looks down.
The camera steepens its downward angle when the feet drop below −1 m.
Try `[2.0, -0.46, 8, aspect]` to inspect the lift edge at tick 32.

## Place the course

`art_frame` places the course at the origin. To draw a translated course,
call `art_frame_at(state,24,tiles,207,camera,4,origin,3,out,655392)`.
Use three signed grid coordinates for the course origin. Add the same
offset to the courier bounds, visible ghost minimum and all live tile
bounds before calling. Leave vectors, angles, IDs and removed rows alone.
Check additions in i64. Each origin and active position component must
lie between −1,800,000,000 and 1,800,000,000 inclusive.

Blood subtracts the origin in i64, builds the camera and scenery in
course metres, then subtracts the eye in f64 before packing f32 geometry.
The fall camera, windows and fog follow the course. The deck paint,
landing mark and shadows use distances relative to the eye. Keep the
offset out of the simulation and saved recordings.

The [projection test](projection_tests.blood) moves a deck by one
millimetre on each axis near both grid limits. It checks a top corner
against an independent 1280 × 720 projection within 0.0001 pixel.
The [host checks](../gantry/README.md#verify) draw the same snapshot
at three placements. Each backend must preserve the vertex count and
every pixel within that backend. This tests one compact course. It does
not establish the accuracy of scenery spanning 100 km.

## Draw

Rebuild the geometry library and both shaders together. The buffer
size and stride are unchanged, but earlier builds stored vertices in
world space. The first 32 floats are uniforms.

| Offset | Uniform | Value |
| --- | --- | --- |
| 0 | uVP | Column-major view-projection matrix for eye-relative positions |
| 16 | uData[0] | Eye XYZ in course metres and animation time in seconds |
| 20 | uData[1] | Feet XYZ relative to the eye and status |
| 24 | uData[2] | Forward XYZ and projection scale |
| 28 | uData[3] | Right XYZ and aspect ratio |

The remaining space holds up to 65,536 unindexed vertices. Use a 40-byte
stride with attributes 0–3 at byte offsets 0, 12, 24 and 36. Read three
floats each for eye-relative position, normal and colour, then one for
material. Sky corners use clip space. The normal slot carries the
eye-relative XZ centre and heading for decks and the eye-relative XYZ
centre for glow quads.

Before building the district, Blood checks each tower, cable span and
crane against the six clip planes in the packed camera matrix. A prop
stays in the batch if it touches a plane. Keep the bounds in
[district.blood](district.blood) large enough for all details, including
wires and masts. The [projection test](projection_tests.blood) checks
the original triangle order and verifies each omission against the
unculled vertices. This pass leaves gameplay and inspection geometry alone.

Within the two foreground rows, each tower drops its roof trim and
chimney bands when the horizontal distance from the eye to the tower
centre reaches 80 m. The masts, chimneys and facades remain. The
renderer chooses detail from the current camera alone, so replaying
a view after a seek gives the same geometry. The outer rows and end
towers keep their existing simpler models.

The mesh builder omits far faces of closed, opaque boxes. It keeps the
whole box when the near plane might expose its interior. The vertex
count can change as the camera moves. Use the returned count on each
draw. Open meshes, deck tops, the sky and halos still need two-sided
rendering.

For desktop OpenGL, prepend `#version 330 core` and a newline to each
shader. Upload one matrix without transposing and four consecutive vec4s.
Enable depth writes, LESS and blending with ONE and ONE_MINUS_SRC_ALPHA.
Disable face culling. Clear colour and depth (1.0) and submit one TRIANGLES
draw. The sky follows opaque geometry. Cell halos add light after the sky.
Deck shading approximates contact and cast shadows for the player only.

For WebGL2, pass the raw shader strings to
`createRenderer(canvas, vertexSource, fragmentSource)` from `viewer.mjs`.
Call `draw(float32Array, vertexCount)` with the uniforms and vertices together.
The caller sets the canvas dimensions and owns context recovery. Call
`destroy()` when done.

## Inspect WebGL memory

In the browser console, run this after Gantry or Studio has drawn a frame.
Each canvas reports a fresh snapshot. During recovery a canvas can have no
renderer. A new renderer starts a new peak.

```js
Array.from(document.querySelectorAll("canvas"), c => c.framewakeMemory?.())
```

Each dedicated renderer limits sampled RGBA8 and sRGB material and deck
textures to **1 MiB**. It checks dimensions, texture units and all mip
levels before uploading the maps. Blood Rush's two 256 × 256 steel maps
use 699,048 bytes with their mip chains. Gantry uses zero sampled textures.
Each Studio pane and the exported game can retain a 4,096-byte deck plus
one pending replacement. Both panes together can reach 16,384 bytes.
Cancelling a replacement keeps the previous deck bound. Destroying a
renderer cancels any pending replacement.

`textureBytes` adds `materialBytes`, `deckBytes` and `stagedBytes`.
`peakTextureBytes` includes successfully staged uploads even after rollback.
These logical sizes exclude driver padding, uploads in flight, CPU copies,
vertex buffers, the separate Blood Rush shadow and exposure passes and
the browser's drawing buffer. WebGL cannot report physical GPU residency.

`drawingPixels` reports the actual buffer area separately. Gantry retains
its 1,920 × 1,080 limit. Each Studio canvas, including an exported game,
allows up to 8,294,400 pixels and 8,192 per axis. Larger views scale down
at the same aspect ratio within pixel rounding. A 4K RGBA8 colour image
alone needs 33,177,600 bytes. Depth, multisampling and compositor storage
can cost more. Hosts that size their own buffers report a null `pixelLimit`.

Run `bash experiments/studio3d/build.sh --check` from the repository root
with the [Studio prerequisites](../studio3d/README.md). The offline Chrome
checks exercise mip sizes, allocation failure, two-pane rollback, resize,
context recovery and teardown.
