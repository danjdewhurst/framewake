# Tideglass

Follow a [Skyhook](../skyhook/README.md) recording from a sunset pier
into an observatory. The mirrored globes, sea and hall floor reflect their
surroundings. Pause at the doorway and remove either reflection probe.
The camera, lift and rider stay at the same recorded tick.

![After · Pier at tick 44 in the offline player](views/desktop-after.png)

## Try it offline

Use Linux x86-64, Blood 0.0.25, Bash, a C11 compiler, SDL2, OpenGL 3.3
core and `wasm-ld`. From the repository root, choose a new output directory.

```sh
mkdir -p target
bash experiments/tideglass/build.sh target/tideglass
```

Open `target/tideglass/tideglass.html` directly in a WebGL 2 browser.
The file contains the Wasm game, shaders, controls and licences. Both
hosts require an 800 × 450 RGB8 drawing buffer with 24-bit depth.
The scene, sky, water normals and icon are original procedural artwork.
There are no asset downloads or new runtime dependencies.

1. Choose **Coast**. Rotate the sky. The sun moves and the lighthouse
   stays fixed. Toggle **Distance fog** to compare the far islands and
   the near planks.
2. Choose **Pier**. Clear **Local reflections**. The globe loses the
   handrails and lamps. Select it again. Scrub through ticks 16–48 to
   see the pier weight rise from zero to one.
3. At **Doorway**, each probe contributes half. Try **Sky and pier**,
   **Sky and hall**, **Sky only** and **Ambient only**. Missing weight
   falls back to the sky or the rig's hemisphere. Restore **Sky and both
   probes**.
4. At **Hall**, compare **High**, **Standard** and **Direct** at the
   same tick. Direct retains the sky and fog. Use **Recapture probes**
   in either higher tier to time a refresh.
5. Play the jump. Space toggles playback and the arrow keys step when
   focus is outside a control. The eight dock lights count consecutive
   stationary ticks inside the beacon. The ring turns turquoise at tick 351.
   [After · Phone layout](views/phone-after.png)

![After · The doorway at tick 192](views/doorway-after.png)

[After · Coast at tick 0](views/coast-after.png) · [After · Hall at tick 218](views/hall-after.png)

## Reproduce the views on Linux

```sh
export SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=2
target/tideglass/route 3 7 3 0 0 44 192 218 351 > target/tour.rgba
target/tideglass/route 3 7 3 0 192 q1 192 q2 192 q3 192 capture 192 restore 192 > target/retry.rgba
```

The [host](route.c) takes `TIER MASK FLAGS YAW`, then one or more steps.
Tiers 1, 2 and 3 select Direct, Standard and High. Add mask bits 1 for
the sky, 2 for the pier and 4 for the hall. Add flag bits 1 for fog and
2 for local reflections. Yaw accepts integer degrees from −180 to 180.
Each tick in 0–351 writes one 800 × 450 RGBA8 frame, bottom row first.
The steps `q1`, `q2`, `q3`, `capture` and `restore` write no image.
`restore` destroys and recreates the GL context. Installation and
restoration render a validation frame at the selected tick, initially
zero. Only explicit tick arguments send pixels to stdout.

Stderr reports the device and each install, capture and frame. A frame
row gives tick, tier, actor minimum XYZ and lift top in 1/36,000 m,
stationary tick count, docked flag, pier and hall weights per thousand,
vertex count, nominal texture bytes, uploaded vertex bytes and elapsed
milliseconds. A capture row gives uploaded vertex bytes and milliseconds.
An install row gives tier, mask and milliseconds through the first
presentation and `glFinish`.

## How the route works

The [Blood adapter](bridge.blood) records `skyhook.route(265)` once
with four grace ticks. The [camera](daylight.blood) follows a fixed
path with Z = 12 − tick / 16 metres. Playback selects boundaries at
60 ticks per second. Slow devices can skip presentations. Lighting and
context retries at a fixed tick leave the replay cursor alone.

| Probe | Origin in metres | Influence box from low to high | Near and far in metres |
| --- | --- | --- | --- |
| Pier | (−4.97, 1.44, 5.75) | (−14, −3, −1) to (8, 9, 11) | 1.1 and 48 |
| Hall | (0, 2.1, −7.3) | (−5.2, −1, −18) to (5.2, 7.5, 1) | 0.05 and 28 |

Both probes fade over the inner two metres of their boxes. Across ticks
176–208 the camera crosses the overlap from Z = +1 to −1. The pier
capture starts beyond the globe's own brass rings. Each probe draws six
90° views of the [static harbour](harbour.blood). The [presentation](scene.blood)
adds the spheres, sky and recorded flight. The rider and lift never enter
the capture. Shared, camera-selected probes approximate reflections.
They cannot reproduce exact mirror parallax or show moving objects.

The six 192-pixel sky faces and fog tint `#ff946d` use sRGB. Vertex
colours and normal components are linear. The sky gain is 196%. Fog
ramps from 7 to 67 metres of radial distance. The [lighting package](../../lighting3d/README.md#add-an-environment)
defines face orientation, filtering, clipping, fallback, colour transfer
and recovery. The browser tries High, then Standard, then Direct at
startup. Linux requires the requested tier. A manual quality or source
edit keeps the old renderer until every probe face and the first screen
frame succeed. If either fails, the player redraws the previous view.

An interrupted in-place refresh pauses the controls. **Retry graphics**
recaptures and draws in the existing storage. If that fails, the player
releases the unusable renderer before trying each lower tier. The same
fallback applies when a restored context cannot present the saved graph. The
tick, sky rotation and lighting switches stay selected.

## Verify both hosts

Add Python 3.10 or later, Playwright and Chrome with
`Uint8Array.toBase64` for the test readbacks. The script can use a
cached Playwright installation through `uv`. Choose another new directory.

```sh
bash experiments/tideglass/build.sh --check target/checked-tideglass
```

The script checks and lints the staged Blood workspace and runs native
tests in development, release and guarded release modes. It builds the
Linux executable and offline page. The [comparison](verify.py) opens
the page in sandboxed, offline Chrome. It checks all RGBA bytes against
Linux at the measured views. Each host must also match the three stored
High reference PNGs at ticks 0, 192 and 218 within the same tolerances.
Those references came from Linux software rendering, with both probes,
fog and zero yaw. Alpha must be 255. Mean absolute RGB error must be
below one code value. Fewer than 0.5% of RGB channels may differ by more
than 24. Repeated views on one host must be byte-identical.

The check independently projects the sun at −15°, 0° and +15° and
reconstructs fog on the sea and hall floor from camera rays. It checks
unchanged matte surfaces, reflected regions, empty slots, both isolated
probes and the overlap. It forces unavailable attachments, interrupted
captures, a rejected screen draw and WebGL context loss. A persistent
error in the 200 × 112 High bloom pass tests startup, a manual upgrade,
retry and restoration. It checks that the old display program survives
a failed upgrade and retires on success. During retry the test caps live
textures at the High renderer's initial count. An interrupted probe pass
can recover in place. Persistent bloom failure can still switch to
Standard without exceeding this cap. The check also covers keyboard,
simulated touch, focus loss, scrolling and widths from 320 to 1330 CSS
pixels.

A separate [device check](check/device.blood) runs outside the player
on both hosts. It verifies that `draw_after` rejects stale views after
an interrupted capture, resize, replacement, full draw or context
restoration. A polished white plane reflects diffuse and emissive
patches, empty sky, the hemisphere and a 50/50 probe and sky blend.
The comparison computes the expected RGB channels at 0% and 200%
ambient gain, including both RGBA8 rounding steps. The test allows
one code value of error. The test controls stay out of both players.

The [native replay test](scene_tests.blood) compares every actor state,
lift box, incoming trace, dwell count and status with live Skyhook and
checks the control plan. The cross-host replay checks actor origin, lift
height, dwell and docked flag at all 352 boundaries. It changes quality,
replaces the native context and uses the recovered WebGL context.

## Measured costs

Blood 0.0.25 release, 800 × 450, shared 12-vCPU Linux x86-64 KVM
guest on a Ryzen 7 3800X. Linux used Mesa llvmpipe with LLVM 22.1.2 and
two workers. Headless Chrome 159.0.8154.112 used ANGLE with Vulkan
SwiftShader. These are software-renderer measurements. No tier met a
16.67 ms frame budget here. Physical GPU and touch-device performance
remain unmeasured.

After warmup at 44, 192 and 270, each configuration presented 0, 16,
32, 44, 48, 96, 144, 176, 184, 192, 200, 208, 218, 265, 270, 304,
351, 192 and 0. Each frame submitted 35,703 vertices to the lighting
pass. Times run from selecting the tick through synchronous RGBA
readback. Chrome includes the controls. Both exclude file output,
image comparison and transport to the test runner.

| Configuration | Linux ms median / max | Chrome ms median / max | Texture bytes | Vertex bytes per presentation |
| --- | ---: | ---: | ---: | ---: |
| High, sky only | 52.44 / 60.48 | 134.60 / 312.70 | 6,147,076 | 2,856,480 |
| Direct | 29.20 / 55.05 | 118.80 / 159.30 | 950,276 | 1,428,120 |
| Standard, both probes | 59.80 / 77.79 | 217.30 / 245.90 | 4,637,876 | 2,856,360 |
| High, both probes | 54.58 / 67.27 | 247.60 / 268.60 | 7,523,332 | 2,856,480 |

The table shows one run. Across three runs with both probes, High
medians ranged from 52.96 to 54.58 ms on Linux and from 190.60 to
247.60 ms in Chrome. All three runs gave the same error bounds. Across
the four routes the worst mean RGB difference was 0.310754 levels.
At most 0.329% of channels differed by more than 24. The largest fog
reconstruction error was one level. The ten reflection patches matched
the independent calculation exactly on both devices.

We also compared the player before the ambient and recovery fixes
with the revised player over two runs each of the same route. The actor
and frame reports matched. The revised reflections changed the doorway
and hall images. At the coast only Chrome High changed, by one red level
in one pixel. Over 38 frames per version Linux Standard rose from 42.39
to 45.45 ms median, while High fell from 56.84 to 54.28 ms. Chrome
Standard fell from 193.40 to 186.85 ms and High from 199.35 to 196.50 ms.
With Chrome closed, a 76-frame repeat per version put Linux Standard at
42.42 versus 42.39 ms and High at 54.40 versus 55.19 ms. The timing
changes varied between runs.

Each refresh draws 28,464 static vertices in 12 views with one
1,138,560-byte upload. Capture timings include submission and completion
through `glFinish` on Linux or a one-pixel read of the final WebGL face.
They exclude graph creation and the screen redraw. The test discards
one warmup refresh and measures nine more.

| Both probes | Linux ms median / max | Chrome ms median / max | Additional RGBA8 and depth24 bytes |
| --- | ---: | ---: | ---: |
| Standard, 80 × 80 | 14.12 / 15.75 | 15.90 / 25.10 | 537,600 |
| High, 128 × 128 | 11.61 / 12.75 | 13.30 / 16.60 | 1,376,256 |

At tick 192 in High the test alternated retained and recaptured draws.
All pixels matched on each device. After one warmup of each path, nine
retained presentations took a median 64.12 ms on Linux and 244.60 ms in
Chrome. Nine fresh captures plus presentation took 78.45 and 268.20 ms.
Two other runs gave Linux medians of 66.19 versus 79.13 ms and 60.14
versus 72.44 ms. Chrome measured 270.60 versus 281.10 ms and 217.30
versus 214.60 ms. The faster path varied in Chrome on this shared host.
Retention always removed all 12 capture draws and their upload.

### Linking the probe program

All 12 probe views in a graph share one linked program, vertex array
and stream buffer. Each view still has its own framebuffer. We compared
separate and shared programs at tick 192 with both probes, fog and zero
yaw. Both builds used one upload and validated the first screen frame.
We ran separate, shared, shared and separate builds in that order.
After one warmup per run, we measured nine replacements of the current
tier, for 18 samples per version. All 17 distinct route images matched
byte for byte between builds on each host in both tiers.

Setup sums wall time in the device calls for compilation, linking,
input reflection and vertex attributes. Replacement includes setup,
textures, capture, first presentation and retirement of the old graph.
Linux waited for `glFinish`. Chrome included the controls and a one-pixel
readback. Each column gives the median with separate then shared programs.

| Tier | Programs | Linux setup ms | Chrome setup ms | Linux replacement ms | Chrome replacement ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard | 15 → 4 | 11.36 → 7.91 | 8.70 → 2.90 | 78.70 → 74.68 | 537.30 → 517.40 |
| High | 16 → 5 | 12.65 → 9.71 | 9.90 → 3.20 | 88.59 → 88.79 | 573.10 → 545.45 |

Setup time fell on both hosts. High replacement on Linux was slightly
slower, with its maximum rising from 93.50 to 97.42 ms. Linking happens
only when building a graph. These results measure no per-frame saving.

### Sharing the probe stream

An earlier comparison, before the ambient correction, tested uploading
the same stream separately to all 12 passes. We ran that version, the
shared upload twice, then the original again. In each tier both versions
produced identical frames on each host at all 17 distinct positions.
Over 18 warmed High captures per version, median times fell from 17.11
to 13.11 ms on Linux and from 22.20 to 17.25 ms in Chrome. Standard
medians fell from 13.09 to 10.93 ms on Linux and from 18.40 to 12.95 ms
in Chrome. The slowest Standard capture in Chrome increased from 25.20
to 45.90 ms. Submitted bytes fell from 13,662,720 to 1,138,560.

### Storage

Texture counts include the sky atlas, normals and offscreen attachments.
The test also observes WebGL image and buffer allocations, repeated draws
and releases on tier changes. The High vertex buffers requested 3,995,040
bytes including the capture. The CPU reserves 1,440,128 bytes for the
static stream and 1,920,128 for presentation. The original atlas occupies
884,736 bytes. An installed graph keeps CPU copies of its input images.
Replacement can temporarily hold both graphs. These counts exclude driver
padding and copies, the window, programs, game state and runtime overhead.
