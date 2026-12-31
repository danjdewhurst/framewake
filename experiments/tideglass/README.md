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
`restore` destroys and recreates the GL context.

Stderr reports the device and each install, capture and frame. A frame
row gives tick, tier, actor minimum XYZ and lift top in 1/36,000 m,
stationary tick count, docked flag, pier and hall weights per thousand,
vertex count, nominal texture bytes, uploaded vertex bytes and elapsed
milliseconds. A capture row gives uploaded vertex bytes and milliseconds.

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
and recovery. At startup the browser tries High, then Standard, then
Direct. Linux requires the requested tier. A manual quality or source
edit replaces the old graph only after all requested faces succeed.
A failed in-place refresh pauses the controls. **Retry graphics**
rebuilds the view at the same tick.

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
probes and the overlap. It forces unavailable attachments at startup,
a failed edit, an interrupted capture and WebGL context loss.
It also tests keyboard, simulated touch, focus loss, scrolling and
widths from 320 to 1330 CSS pixels.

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
| High, sky only | 51.57 / 74.63 | 126.80 / 141.70 | 6,147,076 | 2,856,480 |
| Direct | 29.57 / 33.18 | 99.90 / 112.40 | 950,276 | 1,428,120 |
| Standard, both probes | 43.42 / 53.09 | 201.20 / 233.50 | 4,637,876 | 2,856,360 |
| High, both probes | 52.29 / 63.23 | 207.90 / 233.40 | 7,523,332 | 2,856,480 |

Across the four routes the worst mean RGB difference was 0.31226 levels.
At most 0.331% of channels differed by more than 24.
The largest fog reconstruction error was one level.
Two further High runs produced the same error bounds. Their frame medians
reached 64.06 ms on Linux and 341.40 ms in Chrome.

Each refresh draws 28,464 static vertices in 12 views with one
1,138,560-byte upload. Capture timings include submission and completion
through `glFinish` on Linux or a one-pixel read of the final WebGL face.
They exclude graph creation and the screen redraw. The test discards
one warmup refresh and measures nine more.

| Both probes | Linux ms median / max | Chrome ms median / max | Additional RGBA8 and depth24 bytes |
| --- | ---: | ---: | ---: |
| Standard, 80 × 80 | 10.15 / 10.39 | 11.50 / 15.40 | 537,600 |
| High, 128 × 128 | 11.45 / 12.62 | 13.90 / 16.60 | 1,376,256 |

At tick 192 in High the test alternated retained and recaptured draws.
All pixels matched on each device. After one warmup of each path, nine
retained presentations took a median 62.57 ms on Linux and 217.80 ms
in Chrome. Nine fresh captures plus presentation took 73.23 and 234.30 ms.
Load varied on this shared machine. On a repeat, Linux medians were
77.08 and 98.19 ms. Chrome medians were 314.50 and 307.50 ms. The two
Chrome runs disagree about which path was faster. Retention consistently
removed all 12 capture draws and their upload from each presentation.

The first implementation uploaded the same stream separately to all
12 passes. For comparison we ran that version, the shared upload twice,
then the original again. In each tier both versions produced identical
frames on each host at all 17 distinct positions. Over 18 warmed High
captures per version, median times fell from 17.11 to 13.11 ms on Linux
and from 22.20 to 17.25 ms in Chrome. Standard medians fell from 13.09
to 10.93 ms on Linux and from 18.40 to 12.95 ms in Chrome. The slowest
Standard capture in Chrome increased from 25.20 to 45.90 ms. Submitted
bytes fell from 13,662,720 to 1,138,560.

Texture counts include the sky atlas, normals and offscreen attachments.
The test also observes WebGL image and buffer allocations, repeated draws
and releases on tier changes. The High vertex buffers requested 3,995,040
bytes including the capture. The CPU reserves 1,440,128 bytes for the
static stream and 1,920,128 for presentation. The original atlas occupies
884,736 bytes. An installed graph keeps CPU copies of its input images.
Replacement can temporarily hold both graphs. These counts exclude driver
padding and copies, the window, programs, game state and runtime overhead.
