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
  Environment lighting here uses two colours. There are no reflection probes.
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
renderer if all replacements fail. After context loss the browser forgets
old object names, pauses and restores the requested recipe at the same
tick. Runtime draw errors are reported. Turning off a feature within a tier
keeps that tier's render targets. Change tier to release them.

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
each post-process. It also checks the controls, saved files, context loss
and fallback on refused allocations.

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
| Gantry | Direct | 34.64 / 55.88 | 108.0 / 147.4 |
| Gantry | Standard | 30.61 / 45.54 | 108.0 / 148.2 |
| Gantry | High | 42.12 / 53.15 | 149.2 / 184.1 |
| Skyhook | Direct | 13.87 / 16.84 | 29.7 / 46.5 |
| Skyhook | Standard | 16.19 / 20.60 | 44.3 / 47.3 |
| Skyhook | High | 29.10 / 36.09 | 66.3 / 74.2 |

The largest mean RGB difference on these paths was 0.059 levels. At ticks
0, 60 and 120, disabling Cargo A's shadow brightened 243, 134 and 243
sampled pixels in Gantry and 107, 123 and 112 in Skyhook on each host.
With shadows disabled the caster flag changed no sampled pixel. The high
tier exceeded 16.67 ms on both software renderers. Physical GPU and touch
performance remain unmeasured.
