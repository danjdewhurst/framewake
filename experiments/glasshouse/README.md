# Glasshouse

Walk along a greenhouse aisle in 25 camera stops. Change the texture
size at the same stop to see what smaller mip levels remove. The plants,
ceramic pots, rafters, lamps, floor and surrounding hills use six
shared meshes. The original Blender scene has 258 nodes and 201 mesh
instances. Each view submits 39,916 triangles before clipping.

## Build and open

On Linux x86-64, use Blood 0.0.25, Bash, a C compiler, SDL2, desktop
OpenGL, Python 3 and `wasm-ld`. Use the repository root and a new
destination. The build uses the checked-in GLB. It needs no network,
Blender or optional texture tools.

```sh
d=$(mktemp -d)
bash experiments/glasshouse/build.sh "$d/view"
"$d/view/scenery" inspect "$d/view/garden.fws"
```

Open `garden.html` in that directory with a WebGL 2 browser. The page
includes the pack, renderer and Wasm. Expand **Credits and licences**
for the source credit and notices. The same text ships in `NOTICES.txt`. Use the slider, arrow buttons or
the arrow keys on the slider. Home and End jump to the first and last
positions. Select **64 × 64** for the original images or **8 × 8** for
level three. Each selection uploads the chosen level. This example
lets you inspect a single level without automatic filtering between
levels. The shader repeats the selected level and bilinearly interpolates
four texels, decoding sRGB before blending colour. A lost WebGL context pauses input until the viewer can restore
the same selection.

![After · View along the aisle](wide.png)

[After · Smaller textures on a narrow screen](narrow.png)

## What the example exercises

[Scenery3d](../../scenery3d/README.md) imports the environment and
validates a complete replacement before use. The viewer accepts this
specific scene and its material IDs. The shared Blood code selects the
camera, stages the mesh instances, supplies UVs and builds the
[effects passes](../../effects3d/README.md). The shader combines base
colour, emission, a normal map and surface parameters with a sun,
ambient light and fog. It approximates the appearance of this scene.
It does not reproduce Blender's renderer.

The Linux host is an offscreen reference. It writes 25 successive
800 × 450 bottom-up RGBA8 frames to standard output, 36,000,000 bytes
in total. Redirect this binary output to a file. Select level 0 or 3.

```sh
SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 \
  "$d/view/route" "$d/view/garden.fws" 3 > "$d/route.rgba"
```

## Check the result

Install Chrome and Python Playwright locally before running the offline
suite. The script also accepts a local cached Playwright package via
`uv`. Use an empty output path.

```sh
bash experiments/glasshouse/build.sh --check "$d/checked"
```

This runs the independent file checks and renders each stop at both
texture sizes with raw and zlib packs. It requires all 50 views to be
distinct on each host. Changing compression must leave every RGBA byte
unchanged there. The cross-host check compares every RGB component.
Each frame must have a mean absolute error below two levels, with less
than 2% of components differing by more than 24 levels. Alpha is
excluded across hosts.

On Linux llvmpipe and Chrome 159 SwiftShader, all 50 comparisons passed.
The worst frame mean was below 0.124 levels. At most 0.102% of
components differed by more than 24. The offline test also checks
keyboard and touch navigation, a short scrolling viewport, context
loss, restoration and the two saved views. A separate 2 × 2 texture
checks exact colour values at texel centres, repeated edges and corners. Physical GPU and touch
hardware were outside this run.
