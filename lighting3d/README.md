# Light a recorded scene

Use **Framewake Studio · Lighting** to change a surface, move two lamps and
place two boxes on a moving platform. Scrub back to the same jump to judge
the change. Each game keeps its own settings. Lighting changes do not enter
the recording, collision world or saved game.

## Try it offline

From the repository root on Linux x86-64, use Blood 0.0.25, Bash, a C11
compiler, SDL2, OpenGL 3.3 core and `wasm-ld`. Choose an unused directory.

```sh
mkdir -p target
bash experiments/lighting/build.sh target/lamps
```

Open `target/lamps/lighting.html` in a WebGL 2 browser. This standalone
Studio page contains its own Wasm module, both games, shaders and notices.
It needs an 800 × 450 drawing buffer with RGB8 colour and 24-bit depth.

1. In **Gantry**, move to tick 9. Under **Surfaces**, select **Smooth**
   for the deck. Compare the result with **Tiles**. Change the metallic
   and roughness sliders. Set cargo emission to 300% to see the glow.
2. Try **Skyhook**. Select **Lights** and set **Sweep** to zero. Place the
   spot and the point light independently with azimuth, elevation and
   distance. The key points at the platform. Only the key casts shadows.
3. Under **Objects**, move Cargo A and clear **Cast shadow**. The box stays
   visible. Restore its shadow and play the lift. Positions are offsets from
   the platform in centimetres. Props may intersect or sit off the edge.
4. In **Finish**, set sky and ground colours. Use **High** to vary bloom,
   exposure, tone mapping and edge smoothing. Use **Direct** to compare
   the single-pass result. The list under the timeline shows the active
   passes. The timeline covers ticks 0–240. Use the buttons or the slider.
   With focus outside the controls, Space toggles playback and arrows step.
5. **Save lighting** downloads one game’s settings. **Open** restores that
   file in the matching game. Try a file from the other game. The current
   settings stay intact. **Undo** restores one of up to 50 previous edits,
   including a reset or import. Save before closing the page.

![After · Gantry deck and cargo](yard-after.png)

[After · Skyhook lights](dock-after.png) · [After · Phone](phone-after.png)

### Ask where a pixel comes from

Open the **Pixel** tab and choose a pixel in the picture. With the keyboard,
move to the picture, use the arrow keys and press Enter. Shift takes ten
pixels at a time. Studio draws that tick again and tells you:

- its colour with the original settings and in your trial, and how many
  other pixels are different
- the object and the triangle in front, and all objects behind it
- the tick that made this boundary, the controls that it used, and where
  the recording has the object
- its material, the texel of its normal map, the lamps and what stands
  between it and the key
- its colour without the key, the key's shadow, the fill, the sky light,
  emission, normal maps, bloom and edge smoothing, one at a time. Emission
  includes the bands that the art lets glow.

![After · a crate in Skyhook lost its shadow. The pixel names it, and one button goes to its setting.](pixel-after.png)

Try a repair:

1. In **Skyhook**, go to tick 60. Under **Objects**, clear **Cast shadow** for
   Cargo A. This is the fault.
2. Open **Pixel** and inspect X 213, Y 301. The deck of the lift is too
   bright there. **Between** says that Cargo A casts no shadow.
3. Choose that line. It goes to the setting. Turn the shadow on.
4. Go back to **Pixel** and choose **Inspect again**. The pixel and the whole
   frame are the same as the original.

**Original** means the first settings of the game. To compare with a later
state, choose **Compare later edits with these settings**. **Difference** shows
each pixel that changed. **Outline** shows the object in the whole picture.
**Save this answer** writes all of it as JSON.

Each side is drawn in the quality that its own settings ask for. If the two
are not the same, or this device cannot install one, the answer says so. You
can move the cursor while an answer is open. Its pictures stay around its own
pixel until you inspect again.

**Select** takes you from the pixel to an object of the recording, such as the
courier, the pilot or a platform. A yellow box stays on it while you move
through the ticks. Its panel has its place, its step in the last tick, and
buttons to the boundaries where this motion began and where it changes.

How each part is known:

| | What |
| --- | --- |
| Captured | The colours, the objects and their triangles. Each colour without an input is one more draw of the same tick. |
| Reconstructed | Distances, the texel, how the normal map turns the surface to the lamps, the beam and the line to the key. Blood works these out from the triangles that it sent. A pixel can have nothing on that line and still change without the key's shadow. The stored shadow is coarser than the line, and bloom and edge smoothing bring colour from other pixels. |
| Not recorded | The light before the display pass and the stored shadow depth. |

The list has one surface for each object, the nearest one, and ends after
eight objects. Additive glows are not in this view. The sky is one object,
and all other scenery is another. Two hosts can name different objects for a pixel on an edge.

Nothing of this runs before you ask. The first question makes one more shader
program, and a whole renderer more while the original has another quality.
Leaving the tab frees them with the pictures. An edit, another tick or
a lost device takes the answer away.

The Linux host gives the same answer. The last file holds the original
settings. Without it the host uses the built-in ones. Stderr ends with the
time of four draws, their readback, the number of further draws, their
time and the time to read one pixel after each.

```sh
SDL_VIDEODRIVER=offscreen target/lamps/route 1 trial.json --pixel 60 213 301 original.json
```

### Replay the same file on Linux

The host takes game 0 for Gantry or 1 for Skyhook. Use a dash for the built-in
settings. With no ticks, the dash writes that game's default JSON. With one
or more ticks, stdout contains consecutive 800 × 450 RGBA8 frames, bottom
row first. Stderr gives the device name, then the tick, effective tier (1–3),
actor minimum XYZ in 1/36,000 m units, vertices, nominal texture bytes, bytes
uploaded and elapsed milliseconds. The measurement includes pixel readback.

```sh
target/lamps/route 0 - > target/yard.json
SDL_VIDEODRIVER=offscreen target/lamps/route 0 target/yard.json 9 60 9 > target/yard.rgba
```

The [version 1 file](../experiments/lighting/project.blood) uses canonical
UTF-8 JSON in declaration order. Save the generated representation. A
different game, unknown field, invalid value or file over 4,096 bytes is
rejected. It stores the requested quality, so the same file can run on
devices with different limits. Keep local recordings separate.

## Use the Blood package

[The adapter](../experiments/lighting/scene.blood) seeks the recorded Gantry
courier or Skyhook pilot and builds the game’s real opaque geometry. It uses
a fixed camera path and a light anchor attached to the first platform.
Background art keeps the game's view culling. For actors and platforms,
`geometry3d.Coverage.AllFaces` preserves the back and hidden faces a lamp
can see. The normal players still use camera culling. Gantry’s additive
billboards and its original procedural deck shader are omitted here.

- Supply two tangent-space RGBA8 normal images to
  [`lighting3d.effect`](passes.blood). Install the returned
  [effects3d](../effects3d/README.md) graph with `Renderer.open`. Replace
  the graph only when the quality or images change. A normal selector of
  zero uses the geometric normal. 1 and 2 sample the corresponding images.
- Supply a [valid rig](rig.blood), the effective tier, a camera-relative
  [geometry stream](../geometry3d/README.md), the world-space anchor in
  metres and the recorded tick to [`lighting3d.draw`](draw.blood). The
  header carries a perspective matrix, eye, forward with lens scale and
  right with aspect. The frame uses the existing ten-float vertex layout.
  Tag 0 takes linear vertex colour, 1 is the clip-space sky, 2 is emissive
  art, 3 is the deck and 4 is the painted surface. Add 8 to a solid tag
  to skip its shadow. Use a consistent tag across each triangle.
- The [surface pass](surface.blood) decodes sRGB parameters, projects the
  normal maps in world space and combines hemispherical environment light
  with a metallic and roughness BRDF. The key and fill use distance
  attenuation. Shadow tests average nine comparisons against the key depth.
  Each comparison evaluates the surface depth at that texel’s centre.
  Studio uses a two-colour hemisphere. For a skybox, distance fog and
  local reflections, use the optional environment below.
- [The display pass](finish.blood) smooths high-contrast diagonal edges,
  combines the optional blurred quarter-resolution bright regions, applies
  exposure and either exponential or Reinhard tone mapping, then encodes
  sRGB. Intermediate radiance uses `x/(1+x)` in RGBA8. This trades highlight
  precision for compatibility with the existing render targets.

| Tier | Shadow target | Display | Nominal texture bytes at 800 × 450 |
| --- | --- | --- | ---: |
| High | Full | Edge smoothing and bloom available | 5,229,568 |
| Standard | Half each dimension | Edge smoothing available | 3,182,768 |
| Direct | None | Lighting and tone together | 32,768 |

The [Studio bridge](../experiments/lighting/bridge.blood) tries the requested
tier and then each lower tier if installation fails. It keeps the existing
renderer when it reaches the installed tier or if all replacements fail.
After context loss the browser forgets old object names and pauses. It
restores the recipe at the same tick. If that fails, use **Retry graphics**
or save the lighting. Disabling shadows or bloom skips drawing that pass.
The targets stay ready for the next edit. Change tier to release them.

### Find the triangle behind a pixel

`lighting3d.numbers()` is a second effect for tools. `draw_numbers(renderer,words)`
draws the number of each triangle instead of its colour, and `number(red,green,blue)`
reads one pixel of it. Open its renderer only while a tool needs it. To name
the object, pass a [ledger](../geometry3d/README.md#remember-who-wrote-a-triangle)
to the code that writes the stream. [The inspector](../experiments/lighting/pixel.blood)
does both for two games.

## Add an environment

[Tideglass](../experiments/tideglass/README.md) takes a recorded Skyhook
jump from a pier into a reflective hall. The [Blood host adapter](../experiments/tideglass/bridge.blood)
uses the same [environment](environment.blood) on both devices.

1. Call `lighting3d.Environment.open(q,size,move first,move second,move atlas,move probes)?`.
   Supply the two normal images, an optional sky atlas and a
   `lighting3d.Probes` with zero, one or two optional slots.
2. Call `e.capture(rig,static_words)?` once. Supply complete opaque
   triangles with `geometry3d.Coverage.AllFaces`. The header eye is the
   origin of the stream. Keep geometry near this origin for f32 precision.
   A header alone captures empty space. The caller chooses which moving
   objects to omit.
3. Call `e.draw(rig,words,anchor,tick,weather)?` for each view. Use a
   centred perspective camera and include a clip-space sky triangle with
   tag 1. The selected quality comes from `open`. Both methods return
   submitted vertex bytes. `e.texture_bytes()?` counts nominal image
   and render target payloads.
4. Capture again when the static geometry, hemisphere colours or ambient
   gain change. For new bounds, images, quality or drawable size, prepare
   a replacement. Test its capture and first presentation before closing
   the old environment. Redraw the old view if the new draw fails. On
   context loss call `e.lost()?` and forget the old device names. With
   the new context current, call `e.restore(size)?` and capture again.
   A missing capture or a driver failure partway through one blocks
   presentation until a complete capture succeeds. Call `e.close()`
   once when finished. Keep this handle outside recorded game state.

### Sky and fog

Supply a tightly packed, bottom-row-first RGBA8 atlas with three columns
and two rows of square faces, each 1–1024 pixels across. Alpha is ignored.
The bottom row is +X, −X, +Y. The top row is −Y, +Z, −Z. Face indices
run from 0 to 5 in that order. Use `lighting3d.sky_direction(face,x,y)`
at texel centres, with x and y in −1…1 and y increasing upwards. The
[sampler](sky.blood) chooses the largest absolute direction component.
X wins ties, then Y. It decodes sRGB before bilinear interpolation and
clamps taps within each face. There is no filtering across face seams.

`lighting3d.Weather` defaults to 100% sky brightness, zero yaw, local
reflections on and fog off. Brightness accepts 0–800%. Positive yaw
rotates +X towards −Z and accepts −180…180 degrees. The visible sky and
reflected sky turn together. Captured scenery stays fixed. With no atlas,
sky rays sample the rig's ground and sky colours. A supplied malformed
atlas fails validation.

Set `fog` to `.Some(lighting3d.Fog { start: 7.0, end: 67.0, colour: 0xff946d })`
to mix each solid surface towards that sRGB colour. The weight is
`smoothstep(start,end,length(world-eye))` in metres, including off-axis
pixels. Use 0 ≤ start < end ≤ 100,000 with at least 0.01 m between them.
The mix occurs in linear light before bloom, tone mapping and sRGB output.
The sky is exempt. Weather changes take effect on the next draw.

### Capture and selection

Each `lighting3d.Probe` uses six 90° views from its world-space `origin`.
The near and far planes measure distance along each face axis. Use
0.01 ≤ near, 2 × near ≤ far ≤ 1000 metres. The independent axis-aligned
box `lo`…`hi` controls camera influence. Keep the box within ±50 km and
the origin strictly inside it. The fade width must be at least 0.01 m
and no more than half the shortest side.

`probes.weights(eye)` gives each slot zero outside its box. Inside, its
weight is a smoothstep from zero on the nearest face to one at `fade`
metres. If the sum exceeds one, divide both weights by that sum. Missing
slots contribute zero. The sky takes the remainder, including all weight
outside both boxes or when `weather.local` is false. All reflective
surfaces share the camera's weights. There is no per-object parallax
correction or history to reset on a seek.

The capture multiplies the hemisphere by the rig's ambient gain once,
then adds tag 2 emission. Reflected emission remains visible at 0% ambient
gain. Clear texels and missing probe weight use the current sky or
hemisphere with the same gain. The visible sky uses its own brightness.
Captures omit lamps, shadows, fog, tag 1 and the reflective tags 3 and 4.
Opaque black starts at code 1 so it can occlude the sky. The remaining
range stores compressed linear radiance with `x/(1+x)`. Only tags 3 and 4
use the result in their specular term. Roughness blends towards the
hemisphere. This approximation does not prefilter the captures for
different roughness values.

Direct uses only the sky or hemisphere. Standard uses 80 × 80 faces
and High uses 128 × 128. Each face has RGBA8 colour and depth24.
Two probes take 12 samplers. The sky, two normal maps and key shadow
use the other four of the portable 16. See the
[measured costs](../experiments/tideglass/README.md#measured-costs).

## Verify both projects

Add Python 3, Playwright and Chrome. The script can also use a cached
Playwright installation through `uv`. Choose a new output directory.

```sh
bash experiments/lighting/build.sh --check target/checked-lamps
```

[The comparison](../experiments/lighting/verify.py) checks actor position,
geometry count, texture and submission bytes, then samples 22,600 pixels
per frame. It requires a mean absolute error below two RGB levels and fewer
than 900 channels differing by more than 24. Repeated samples at the same
tick must be identical on each host. It tests material changes, environment,
light placement, moving shadows, unchanged upper rows and the effect of
each post-process. At a fixed camera it isolates the deck and cargo, then
checks each caster with the key at 4.2 m and 30 m and at two azimuths.
It also checks the controls, saved files, context loss and recovery,
including refused allocations, insufficient depth and a failed draw.

For pixels it asks both hosts about six pixels in each game. Objects, triangles,
distances, lamps, materials and the recording must be equal. Colours differ by
at most 6 of 255, so the number of changed pixels can differ a little: by up to
30 of 288 around the pixel, and by up to 1,000 of 360,000 in the frame. It draws each crate over
a frame without it, which checks the named pixels without the triangle
numbers. It repairs one fault in each game through the buttons of the page.
It counts device calls to show that an ordinary frame has none for this.

### Frame cost

A release run on a shared 12-vCPU Linux x86-64 KVM guest (Ryzen 7 3800X)
used Mesa llvmpipe with two workers and sandboxed offline Chrome 159 with
SwiftShader. The same 800 × 450 views ran in each tier. After warmup at
0, 20 and 140, the test measured 0–240 in steps of 20, then 120 and 0.
The boundary runs from seeking the recording through synchronous RGBA
readback. The browser also updates the controls. File output, sampling
and comparison are outside the timing. These are medians and maxima in
milliseconds for 15 frames. The VM was shared with other builds.

| Game | Tier | Linux median / max | Chrome median / max |
| --- | --- | ---: | ---: |
| Gantry | Direct | 16.41 / 19.76 | 73.6 / 88.9 |
| Gantry | Standard | 28.00 / 31.62 | 73.9 / 106.1 |
| Gantry | High | 30.51 / 34.05 | 85.6 / 99.5 |
| Skyhook | Direct | 9.90 / 10.80 | 24.8 / 46.3 |
| Skyhook | Standard | 15.29 / 37.54 | 33.8 / 45.4 |
| Skyhook | High | 22.09 / 24.91 | 43.4 / 49.3 |

The largest mean RGB difference on these paths was 0.059 levels. At ticks
0, 60 and 120, disabling Cargo A's shadow brightened 359, 175 and 359
sampled pixels in Gantry on Linux and 359, 174 and 359 in Chrome. Skyhook
gave 112, 127 and 113 on Linux and 112, 128 and 113 in Chrome.
With shadows disabled the caster flag changed no sampled pixel. In a
clear patch of the Gantry deck, switching shadows off left all sampled
pixels unchanged at ticks 5, 9 and 13 in Standard and High. High exceeded
16.67 ms on both software renderers. Physical GPU and touch performance
remain unmeasured.

A question about a pixel is not a frame. These are medians of six questions in
High on the same hosts, in milliseconds. The first two columns are two pairs
of frames, the whole picture and its triangle numbers, for the original and
the trial. The last two are the draws that leave one input out. The trial
differed from the original, so both sets were necessary. Reading one
pixel after each of those draws is in the last column.

| Game | Host | Draw 4 pictures | Read 4 pictures | More draws | Time for these |
| --- | --- | ---: | ---: | ---: | ---: |
| Gantry | Linux | 82.1 | 1.2 | 20 | 414.1 |
| Gantry | Chrome | 165.1 | 3.3 | 20 | 1,193.1 |
| Skyhook | Linux | 62.2 | 1.2 | 18 | 283.9 |
| Skyhook | Chrome | 86.5 | 3.2 | 18 | 634.0 |

Ordinary frames do not pay for this. Linux builds with and without the
inspector ran in alternating order. All 180 frames of each were equal, byte
for byte. The medians were 30.5 and 30.0 ms in Gantry and 20.9 and 21.5 ms in
Skyhook. The page grew from 614 to 747 KB.

With shadows off and bloom at zero the original High implementation still
drew both passes. At tick 0, skipping their geometry reduced uploaded bytes
from 1,727,760 to 863,880 in Gantry and from 575,280 to 287,640 in Skyhook.
A separate comparison warmed at 0, 60 and 120, then used the same 15 measured
ticks twice per version in forward and reverse build order. All Linux frames
and all Chrome samples matched their respective originals exactly. Median
times in ms changed from 26.69 to 21.46 and 18.83 to 13.16 on Linux, and
from 88.35 to 68.70 and 52.85 to 50.05 in Chrome, in game order. Individual
runs varied with other work on the VM.
