# Kestrel 07

An isolated Linux and offline browser experiment for Framewake #74. The gold
cargo cube turns once in six seconds. An aircraft hovers above the deck.
Select the cube to see its edges. Select the cyan block or empty space to
clear the selection. Resize the viewport to compare aspect ratios.

## Build and run

Start in `experiments/render3d`. Use Blood 0.0.25, wasm-ld, Bash, GNU
coreutils (including timeout), a C11 compiler and Linux x86-64 with
SDL2 2.0.18+ and OpenGL 3.3 core.
The build links the runtime sonames directly. It needs no SDK headers.
It produces both hosts in the ignored local `target` directory.

The native host checks the actual GL version, profile and default framebuffer
at startup. It uses GLSL 330 core and requires unsigned normalized RGB with
at least 8 bits per channel to preserve the scene's 8-bit colour values.
The supported depth baseline is 24 bits to keep close surfaces and the
offset selection outline at the precision used by the occlusion probe.
It checks the back buffer for double-buffered contexts and the front buffer
for single-buffered contexts such as SDL offscreen. Alpha is unused.

```sh
export BLOOD_THREADS=2
./build.sh
target/hangar
```

Keep `deck.so` beside the executable. Use O to switch projections, Space to
pause or resume and Escape to quit. For WebGL2, open `target/hangar.html`
as a local file. The page embeds Blood Wasm, GLSL and UI code. It loads no
external files. Camera and pause buttons work with touch or a mouse.
Tab to the canvas and use Enter or Space to toggle the cargo outline.
Escape clears the selection in the browser.

![Kestrel 07 with a selected cargo cube in offline Chrome](../../docs/kestrel-desktop.png)

[Orthographic view on a phone](../../docs/kestrel-mobile.png) · [Native offscreen render](../../docs/kestrel-native.png)

## Verify

```sh
blood check
blood lint
blood test --engine native
blood test --engine native --release
SDL_VIDEODRIVER=offscreen target/hangar --probe target/native.ppm
node web-test.cjs target/screens
```

The native probe needs an SDL offscreen driver and a 960 × 640 drawable.
It checks queued pause transitions and polls a resize to 480 × 640 with a
click that misses at the old aspect ratio. It restores the original size,
samples interior pixels, compares every tick at three synthetic frame rates
and saves the last framebuffer.

The browser check needs Node, Chrome and Playwright available to
`require("playwright")`. It launches sandboxed headless Chrome offline.
The output directory argument is optional. It checks desktop and emulated
touch controls, resize, winding, UV landmarks, depth with an intentional
negative control, picking, selection, static upload counts, WebGL context
loss at startup and during use, restoration, the clock limit and explicit
deletion on page hide.

The browser probe also drives the packaged animation callbacks at 30, 60
and 144 Hz. It pauses at 25 ms (before the first 30 Hz frame), resumes at
75.25 ms, hides the page from 110.5 to 160.25 ms and loses WebGL from
212 to 262 ms. It checks elapsed time and all three state words at frames
and transitions. Each run ends at 1150 ms with 1000 active ms and 60 ticks.
The probe injects a stale clock sample and checks the signed time limit
both during a pause transition and on a late frame.

The Blood tests compare all three state words against a headless reference
over 420 ticks at 30, 60 and 144 Hz. Native GL and WebGL2 exercise the
same comparisons for ticks 1–60 with actual draw submissions. Rates describe
input timestamps, not measured display throughput. Pixel checks allow for
rasterizer differences. No bitwise framebuffer equivalence is claimed.

## Bounded workload

```sh
SDL_VIDEODRIVER=offscreen target/hangar --frames 600
```

Use 1–100000 frames. The release executable draws 60 warmup frames at tick
zero and waits for GPU completion. The timed loop steps once per frame,
extracts the perspective scene and submits 26 indexed draws, without a
selection. It ends after a final `glFinish`. Startup, upload, presentation
and readback are excluded. The host verifies the final simulation state and
prints the GL renderer, drawable dimensions, draw count and total wall time.
This is a fixed throughput workload. It does not measure presentation latency,
real hardware performance on a software renderer, or separate GPU time.

## Boundary

Blood generates the indexed box, triangular prism, pad, RGBA texture, draw
ranges, transforms, sun direction, camera and ray tests. World units are
metres and radians, right handed with +Y up and local −Z forward. Clip depth
is −1 to +1. The first texture row lies at −Z. Reflections reverse front
winding. The directional light uses inverse-transpose normals. The soft
contact marks are baked into the pad texture.

The only simulation state is three integers for tick, rotation phase and
hover phase. Host time determines whole 60 Hz ticks from elapsed milliseconds.
Camera, selection, GPU objects and platform events stay outside this state.
The browser samples `performance.now()` at each frame and activity change.
It accumulates integer microseconds and passes only whole milliseconds to
Blood. Pausing, hiding the tab or losing WebGL suspends the clock until
all three conditions clear.

SDL samples the current window and drawable sizes for each click, then
refreshes the drawable after polling. It skips picking and drawing while
minimised or without a valid drawable.

Both hosts clamp a late frame to 2,147,483,647 active milliseconds (about
24.9 days), the signed limit for `deck_ticks`. The last tick is 128,849,018.
The native host then exits successfully. Reload the page or restart the
executable to begin again.

The viewport uses WebGL's actual drawing buffer. Projection and picking
use the displayed aspect ratio. With a 960 × 640 canvas and a 480 × 640
buffer, the same screen positions still hit the cargo and its occluder.
A restored context uploads the retained geometry and texture once.
The C host releases GL objects before deleting its context. The hosts use
the same GLSL source.

`deck_frame` writes a column-major view-projection matrix and four sun words,
then 24 floats per part for model, colour and texture flag, first index,
index count, winding and selection. Flag bit 0 requests orthographic projection.
Bit 1 requests the cargo wireframe. Input coordinates are top-left drawable
pixels. The picker uses the same mesh faces and nearest visible intersection.

This probe has a fixed scene and trusted, fixed-size adapter buffers. It
uses no production engine dependency or recording format. It does not test
native device recovery, physical mobile GPUs, large-scene batching, imported
assets, allocation counts or other graphics APIs.

## Results on 28 December 2026

On a 12-vCPU Ryzen 7 3800X KVM guest running Ubuntu 26.04, Blood 0.0.25
release and C11 -O2 produced a 32,360-byte host plus a 105,464-byte shared
library. The offline HTML was 41,105 bytes including the 21,557-byte Wasm
module encoded as base64. System libraries and the browser are excluded.

- SDL offscreen used Mesa 26.2.4 llvmpipe with two workers, GL 4.6 core,
  RGB8 and depth 24. The 600-frame workload above took 1.328 s in one
  run. All 15,600 draws completed. Tick, rotation and hover ended at
  600, 240 and 0. See the [paired submission measurements](../instances/README.md)
  for individual and instanced draws with identical geometry.
- Offline Chrome 159 used ANGLE SwiftShader. Perspective, orthographic,
  keyboard, touch, picking, resize, pause and context recovery passed.
  At widths from 320 through 1180 CSS pixels the page fit without scrolling
  in the tested layouts. The phone image uses an emulated 390 × 844 viewport.
- Both hosts passed the tick comparisons and interior pixel checks above.
  The device results cover software rendering on Linux only. The requested
  GL minimum was not tested on a device limited to version 3.3. Physical
  phones, Windows, macOS, other browsers and hardware GPUs remain untested.

Use these hosts for the Gantry trial. Test on physical GPUs before
selecting a production backend. The [other candidates](alternatives.md)
would add a shader toolchain or require an adapter that was unavailable
on this browser.
