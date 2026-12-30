# Check a steel finish

[Blood Rush](../bloodrush/README.md) uses two repeating maps on its floor
and wall panels. Blood bakes a 256 × 256 tile when the renderer starts or
recovers a lost WebGL context. Neither the simulation nor its recordings
hold texture handles. These maps are experimental.

## Compare the same shot

At boundary 1 the player looks across the floor towards the low sun.
The player shoots the drone on tick 43, turns left and stops near the wall
at boundary 108. The captures use the same field of view, controls,
exposure and 640 × 360 drawing buffer. They exclude the HTML overlays.

These first two pairs show the change through `e26c70d`, before the
moving light. The third pair below adds it to the same steel.

| Before | After |
| --- | --- |
| ![Before, diffuse floor](floor-before.png) | ![After, sunset reflected on scratched steel](floor-after.png) |
| ![Before, flat wall](wall-before.png) | ![After, brushed panel with bolts](wall-after.png) |

Use the [player build prerequisites](../bloodrush/README.md#play-offline),
Git, Playwright for Python and Chrome. Start at the repository root. The
first build uses the pre-material commit from the local Git history.
Use a new output directory for every run. Only supply trusted players.
The probe executes the JavaScript and Wasm inside each HTML file.

```sh
set -eu
mkdir ../steel-check
out="$(cd ../steel-check && pwd)"
mkdir "$out/old"
git archive 3d002e2c6d6a26acdfac5657910ed0b19f618663 | tar -x -C "$out/old"
bash "$out/old/experiments/bloodrush/build.sh" --web "$out/before"
bash experiments/bloodrush/build.sh --web "$out/after"
probe=experiments/bloodrush/frames.py
python3 -EB "$probe" "$out/before/bloodrush.html" "$out/a" --baseline --measure
python3 -EB "$probe" "$out/after/bloodrush.html" "$out/b" --measure --against "$out/a/run.json"
```

Omit `--measure` from both commands to draw only the seven reference
poses after warmup. Use `--width 1280` on both to capture 1280 × 720.
Each directory contains seven PNGs and a `run.json` with the player
digest, browser, reported renderer, driver when identifiable, exposed
game state, measured frame numbers, raw samples and summaries.
The comparison rejects a different device string, driver, Chrome
version, resolution, warmup, frame sequence or recorded state. At every
boundary it compares both 32-float camera headers and the fields
returned by the game, excluding playback metadata. It cannot compare hidden state.

Add `--swiftshader` to both commands to request software WebGL 2 in
Chrome. The probe checks that the WebGL renderer reports SwiftShader.
Other runs use Chrome's default. A renderer marked `unverified` does
not establish the presence of a physical GPU. The probe records a driver
only if Chrome reports a single device that matches the active renderer.
An older report without driver and query metadata can still be used to
check replay. The probe warns that the driver could not be verified.

## Follow the searchlight

At boundary 43 the drone blocks the beam just before the scatter shot.
The two captures below use the same camera and steel maps.

| Before | After |
| --- | --- |
| ![Steel floor in sunlight](drone-before.png) | ![The drone casts a shadow in a pool of blue light](drone-after.png) |

The lamp crosses the foundry and returns every 240 ticks. Its position
comes from the displayed state, so pausing and seeking also move the light
to the right place. The foundry and live drone cast into a 512 × 512
depth texture. The drone keeps facing the player. The floor and wall
panels use four filtered depth comparisons to shade only the lamp's
contribution. A missing depth target leaves the sunlight and sky intact.

To isolate the change, use the commands above in a fresh directory.
Replace the archive revision with `e26c70d` and omit `--baseline` for
that build. Add `--check-light` to the second run. It needs a device
that can allocate the depth texture. The check runs after timing.

At 640 × 360 and 1280 × 720 a lit floor point gained at least 12 blue
levels. The point behind the drone kept the same RGB bytes. A separate
visibility probe checked the floor, the gallery wall and points outside
the map, including one inside the cone before its near plane.
At boundary 120 the beam reached the wall beneath the gallery
lip. Rewinding restored the first shadow. Killing the drone on tick 0
lit its old shadow at boundary 1 on the retry. The original still showed
the shadow. Refusing the depth attachment reproduced the entire frame
with the lamp disabled.

## Read the maps

| Map | Channels | Neutral texel |
| --- | --- | --- |
| Detail, linear RGBA8 | R and G give tangent X and Y. B is roughness. A is metallic. | 128, 128, 153, 188 |
| Albedo, sRGB | RGB modulates the surface tint after conversion to linear light. Alpha is opaque. | 116, 125, 131, 255 |

Decode each normal byte as `(byte - 128) / 127`. Reconstruct positive Z
from the unit sphere. The two tangents follow increasing U and V. The
direct light uses GGX, Smith visibility and Schlick Fresnel. The shader
rolls off bright values before sRGB encoding. The player uses 8-bit output.
A missing map uses its constant texel. A WebGL allocation or upload error
stops renderer creation.

After timing, the probe draws the same world and foreground with a mask
for floor and panel materials. It changes one channel at a time, checks
for a visible response in fully covered pixels and rejects any RGB change
fully outside both classes. Mixed edge samples count towards neither test.
Absent maps and explicit neutral texels must give identical bytes.

In the 640 × 360 floor view at `e26c70d`, 4,376 fully covered pixels reached a red
code of at least 220 with neutral maps. Reducing the roughness byte from
153 to 66 raised that count to 7,579. Changing only the metallic byte
from 188 to zero gave 4,676. These counts describe this view on the
device below. Only the direction of the roughness change is tested.

## Change exposure without replaying

At boundary 43, the brightest channel reached 4.30 times reference white.
The offline viewer keeps the scene and gun in one linear `RGBA16F` target.
It converts painted colours from sRGB and blends the haze in linear light.
It then changes exposure and applies the display curve to that same frame.
The PNGs are 8-bit images. You can compare them on an ordinary screen.

| Before, player colour path | After, linear capture at 1× |
| --- | --- |
| ![Before, drone in the searchlight](exposure-before.png) | ![After, linear haze and highlight roll-off](exposure-after.png) |
| **Half exposure** | **Double exposure** |
| ![Dimmer light reveals the sky](exposure-half.png) | ![Brighter light reveals the panels](exposure-double.png) |

Use the current player built [above](#compare-the-same-shot). Both modes
turn off antialiasing and dithering for this single-sample comparison.

```sh
probe=experiments/bloodrush/exposure.py
python3 -EB "$probe" "$out/after/bloodrush.html" "$out/standard" --standard --measure
python3 -EB "$probe" "$out/after/bloodrush.html" "$out/linear" --require-hdr --measure
```

Omit both mode flags to allow fallback. Without a working float target
the viewer records one ordinary image per pose and sets `hdr` to false
in `run.json`. With `--require-hdr` it fails before creating the output
directory. The separate player still runs without float support.

The viewer reads back 12 test patches from black to 64 times white. It
checks the stored values and compares all three exposures against a
scalar reference within one 8-bit step per channel. Each of the seven
recorded poses must produce three distinct images. Returning to 1× must
reproduce the first 1× image byte for byte. The viewer also checks the
ordinary output after refusing the extension, a texture, a shader or a
framebuffer. A shader compilation error still stops the capture.

## Measure the cost

The test warms up with two passes over the seven poses. It seeks each
recorded state before starting the clock. Submission includes the Wasm
scene build, vertex uploads, optional shadow pass and both colour draws. The separate one-pixel
readback waits for queued rendering. The test excludes input, ticking,
DOM updates, PNG capture, material probes and display refresh. The
readback serialises frames, so it cannot predict the live frame rate.

### Read the timer report

`queries.available` means the browser supplied a usable timer pool.
`queries.issued` counts draws that started a query. The raw `gpu` array
has one entry per draw, in draw order. Only valid results contribute
to `timing_ms.gpu.count`. The probe polls up to eight more times before
its final read. Unresolved and invalid samples stay null. A timer
discontinuity invalidates samples collected so far. A count of zero
means no measurement. The probe never substitutes readback time.

One offline run with `--swiftshader --measure --check-light` used Chrome
159.0.8154.112, SwANGLE 5.0.0 over Vulkan SwiftShader on a shared
Ryzen 7 3800X VM. Blood 0.0.25 built release Wasm from the same game sources as `5cbe96a`.
After 14 warmup draws at 640 × 360, all 108 queries returned valid
samples. Median CPU submission took 0.30 ms, readback took 50.90 ms
and the software renderer timer reported 49.24 ms. These intervals
overlap. Physical GPU time is unknown.

Run the report and query tests without Chrome.

```sh
python3 -EB experiments/bloodrush/frames_test.py
node --test experiments/bloodrush/frames_test.mjs experiments/gantry/bench/display_timer_test.mjs
```

### Earlier material comparisons

Chrome 159.0.8154.112 used ANGLE over Vulkan SwiftShader on a shared
Ryzen 7 3800X host. Blood 0.0.25 built release Wasm. For the original
steel experiment through `e26c70d`, each of the six
orders of the three builds ran once at 640 × 360. Each row pools 648
samples in milliseconds. The p99 uses nearest rank.

| Build | Submit median | p99 | Max | Readback median | p99 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 0.20 | 1.60 | 3.50 | 28.80 | 76.20 | 169.40 |
| Steel, draw sky first | 0.20 | 2.00 | 4.20 | 49.75 | 143.60 | 189.30 |
| Steel, draw sky last | 0.20 | 1.50 | 3.10 | 43.10 | 104.00 | 127.00 |

Drawing the sky last allows early depth rejection behind opaque geometry.
Both steel builds gave byte-identical PNGs for all seven poses. The
original and both variants matched all 108 exposed states. The new
finish cost more to render. Host load varied. Individual session
readback medians ranged from 24.60 to 42.25 ms for the original and
36.45 to 66.45 ms with the final draw order. No valid GPU timer samples
were available. The probe reports missing samples as null and drops
samples collected before a timer discontinuity. Physical GPU cost
remains unknown.

The lamp experiment used the same setup with four fresh Chrome sessions
per build, ordered AB, BA, BA, AB. Each row pools 432 frames. All 108
states and both camera headers per state matched between builds. Each
build repeated its own seven PNGs byte for byte across sessions.

| Build | Submit median | p99 | Max | Readback median | p99 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A. Steel at `e26c70d` | 0.20 | 1.10 | 1.40 | 45.40 | 64.40 | 68.80 |
| B. Steel with searchlight | 0.30 | 0.90 | 2.30 | 58.60 | 83.30 | 141.90 |

The extra pass and lighting increased the median wait by 13.2 ms on
SwiftShader. Session medians ranged from 39.55 to 50.00 ms without the
lamp and 52.95 to 62.30 ms with it. Neither run returned a valid GPU
timer sample.

The exposure experiment used the same host, browser, 640 × 360 buffer,
warmup and AB, BA, BA, AB order. Each mode used the same player and
matched all 108 recorded states, with the searchlight on. Each row pools
432 samples in milliseconds. Submission includes the final 1× display
pass in B. The patch tests, float readback and extra exposures run
outside the timed draws.

| Capture | Submit median | p99 | Max | Readback median | p99 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A. Ordinary | 0.30 | 1.40 | 5.20 | 57.95 | 129.80 | 155.00 |
| B. Linear | 0.30 | 1.00 | 3.50 | 65.40 | 128.80 | 148.20 |

Session medians overlapped at 47.35–74.05 ms for A and 57.35–85.30 ms
for B. These waits include software rendering on a shared host. This
probe does not measure GPU time or test a physical HDR display.
