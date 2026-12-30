# Signal

Pause a jump and see it through a second camera. Switch between the
camera's colour, its depth and the game's own shader. Move the focus
through the character. Turn the monitor off to draw only the main scene.

| Gantry at tick 42 · Clearance | Skyhook at tick 275 · Tidelines |
| --- | --- |
| ![Before · courier on Linux, monitor off](gantry-before.png) | ![Before · pilot in Chrome, monitor off](skyhook-before.png) |
| ![After · reverse view of the courier above the loading platform](gantry.png) | ![After · pilot camera beside the lift and landing pad](skyhook.png) |

Both players use [effects3d](../../effects3d/README.md). The games
supply the GLSL, camera poses, typed inputs and eight-colour palettes
in [gantry.blood](gantry.blood) and [skyhook.blood](skyhook.blood).
No host code changes when you change the effect. This experiment plays
two fixed recordings. It does not change lighting in either original
game or add a graphics dependency to the 2D engine.

## Play offline

Use a Linux x86-64 checkout with Blood 0.0.25, Clang, a C11 compiler,
`wasm-ld`, Bash and GNU command-line tools. The Linux player uses the
same SDL2 and libGL runtime libraries as Gantry. It needs a GL 3.3 core
context, RGB8 colour and at least 24 depth bits. The standalone HTML
needs WebGL 2 and WebAssembly. Build both from the repository root
into a new directory under an existing parent.

```sh
bash experiments/signal/build.sh ../signal
../signal/signal
```

Open `../signal/signal.html` directly in Chrome. Everything is in the
file. The build uses local sources and `BLOOD_OFFLINE=1`. It leaves
the game workspaces untouched.

| Action | Browser | Linux |
| --- | --- | --- |
| Select an airborne moment | Gantry or Skyhook | 1 or 2 |
| Play or pause | Play button, or Space on the canvas | Space |
| Step one tick | Previous and Next, or arrow keys | Left and Right |
| Seek | Drag the tick slider | Home or End for the endpoints |
| Select Effect, Colour, Depth or Off | Mode buttons | Tab cycles |
| Set focus in metres | Focus slider | `[` and `]` |
| Move the monitor to the other side | Move button or M | M |
| Rebuild graphics at this tick | Automatic on WebGL context restoration | R |
| Close | Close the tab | Escape |

Playback follows the 60 Hz recording. It can skip *presentations*
under load. Losing focus pauses playback. **Off** removes the second
camera draw, the monitor, both target textures and the palette. Colour
and Depth keep both passes active.

### Change a shader

![After · Edit the Skyhook fragment shader while the recording is paused](editor.png)

In the browser, select **Edit shader**. Try this replacement for
`shade`. Apply it with **Apply shader** or Ctrl+Enter.

```glsl
vec3 shade(vec3 colour, float d, vec2 uv) { return 1.0 - colour; }
```

The second parameter is axial depth in metres. `uv` is the second
camera's texture coordinate. `focus` is the live slider value.
`ink(t)` looks up a palette colour for `t` in 0…1. Use trusted GLSL
only. The editor accepts up to 16,384 UTF-8 bytes.

Remove a closing brace and apply again. The compiler message names the
pass, draw and shader stage. The last working view stays active. Correct
the text or choose **Reset** to return to the game source. Each game
keeps its last successful edit while this page is open. A reload
discards edits. Native developers can change the same functions in
Blood and rebuild.

### Follow the draws

1. The game reads a recorded boundary. It builds a primary view and
   an independent reverse or follow view from that state.
2. Pass 0 draws the second view at half width and height into RGBA8 and
   depth24 textures. The projection uses the actual rounded dimensions.
3. Pass 1 draws the main view and the [indexed monitor](scope.blood).
   Its vertex shader reads position, UV and a full-width integer tag.
   Its fragment shader reads both targets and the game palette. The
   bearing mark uses recording time, so it rewinds with the actor.

The two draws of the world use the existing Gantry and Skyhook scene
writers and their own vertex and fragment sources. The game supplies
the corresponding near and far planes to reconstruct depth. Gantry
omits the additive glow billboards from the reverse camera. Their
transparent corners would otherwise hide the real depth. Keep the planes
in sync if you change a game's lens. See the [effect API](../../effects3d/README.md)
to add a draw or change the binding layout.

If a target cannot be created on first use, the player tries the
single-pass view. A failed edit or resize keeps the previous resources.
Context loss retires their names without issuing deletes in a new
context. Restore rebuilds the last accepted descriptor. Use **Retry**
in the browser or **R** on Linux after a refused restore. The Linux
player also accepts R for a deliberate reset. Raw SDL2 GL contexts
have no portable automatic reset notification in this player.

If enabling the monitor fails, select **Keep view** to continue with
the previous mode. You can also make the window smaller and select
**Retry** to request a smaller target.

| Before · allocation refused | After · keep the main view or retry |
| --- | --- |
| ![Before · retry only](refused-before.png) | ![After · Keep view and Retry](refused.png) |

## Reproduce the checks

The full check also needs Python 3, Playwright for Python and Chrome.
It can use an existing local Playwright installation or an offline
`uv` cache. It runs with SDL offscreen and a sandboxed Chrome with
network access disabled. Use a new destination.

```sh
bash experiments/signal/build.sh --check ../signal-checked
```

This builds both shipping players, runs native development, release and
guarded release tests for the two new packages, and checks and lints the
staged workspace. It drives the shipping SDL event loop and offline
HTML, including seeking, keyboard and touch-sized layouts, editor
scrolling, focus loss, compilation errors, resize, fallback and a failed
mode switch followed by Retry. It loses WebGL during Wasm startup,
program creation, framebuffer creation and the first draw. It also
refuses a restore after a shader edit. It uses separate
release builds for the [device probes](check). Those builds add test
exports for a chart, deliberately invalid bindings and counters.
The shipping players contain none of those exports.

Find the raw samples, timer counts, frame comparisons, state digests,
device details and executable digests in `evidence/report.json` under
the new directory. The same folder has native and web PNGs, matched
Off and Effect screenshots, and an editor capture. These checks use
only the local game assets and a synthetic chart.

### What matched

- With no graphics device, the two players matched independent
  sequential gameplay at all boundaries. Gantry delivered at 1286
  and Skyhook docked at 351. The device checks compared enabled and
  disabled sessions, then compared Linux with Wasm byte for byte at
  boundaries 0–1286 and 0–351 inclusive. Each row has a common header
  and either Gantry's 64-word snapshot and 207 tile words, or Skyhook's
  saved pilot, lift height and motion, dwell and zero padding.
  Hidden state was outside this comparison.
- On every timed pair, including warmup, the exposed state was unchanged
  by each draw. At least 30,000 pixels changed inside the monitor.
  Every pixel outside it matched exactly on the same device.
- The [test scene](check/probe.blood) places eight flat panels at known
  depths with a black surface behind them. The public scene renderer
  draws them into the actual first pass. The game monitor reads both
  textures. An [independent scalar reference](check/reference.py)
  checks 4,343 interior pixels in a 256 × 256 viewport and 1,602 in a
  160 × 256 portrait viewport per game, channel and device. All eight
  tiles contribute. The antialiased rim is excluded. Across 71,340
  pixels, the largest difference on either device was one 8-bit level.
  A deliberately corrupted pixel failed the check.
- Real game frames can differ at triangle edges. At the two illustrated
  ticks, with the monitor on and off, the largest mean absolute native
  versus web RGB error was below 0.179 levels. At most 0.123% of RGB components
  differed by more than 24 levels. The maximum single difference was
  239. The check requires a mean below 2 and less than 2% above 24.
- Both devices refused bad vertex, fragment and link inputs, wrong
  types, integer colour outputs with and without a trailing macro, a
  colour output at location one, missing or unused bindings, feedback
  and a malformed last batch. The
  previous pixels survived. The probes also refused a framebuffer
  during replacement and resize, counted creation and
  deletion, and reproduced an accepted edit after rebuilding a lost
  context. Linux deleted and recreated the SDL context. Chrome used
  `WEBGL_lose_context`. Physical device removal was untested.

### Frame cost and memory

One release run on a shared Linux x86-64 VM used a Ryzen 7 3800X
with 12 visible CPUs. Linux used SDL2 2.32.10, Mesa 26.2.4 OpenGL 4.6
and llvmpipe with LLVM 22.1.2 and two worker threads. Chrome
159.0.8154.112 used ANGLE over Vulkan SwiftShader. Both were software
devices. Blood 0.0.25 built the same sources for native and Wasm.

The two modes alternate first place in each pair at 640 × 360. After
six warmup pairs per game, 24 pairs cover Gantry 36–59 and Skyhook
269–292. These are medians in milliseconds. Each cell gives **Off →
Effect**.

| Device and game | Submit | Through readback | Elapsed query |
| --- | ---: | ---: | ---: |
| Linux · Gantry | 2.03 → 3.20 | 7.62 → 9.49 | 0.10 → 8.04 |
| Linux · Skyhook | 0.64 → 1.25 | 5.22 → 6.99 | 0.14 → 6.35 |
| Chrome · Gantry | 4.35 → 6.35 | 48.65 → 59.65 | 43.91 → 51.39 |
| Chrome · Skyhook | 4.35 → 7.30 | 22.20 → 33.10 | 16.90 → 27.77 |

Submission includes scene generation, input validation, geometry
uploads, all draws and query calls. Through readback uses the same
start and ends after a synchronous full RGBA read. Seeking, simulation,
installation, DOM updates, image encoding and display refresh are
outside these intervals. The reads serialise frames. The three
intervals overlap and cannot predict interactive frame rate.

The software timers reported 24 valid queries per cell and mode.
Missing, disjoint or implausible results stay null. The very short
single-pass llvmpipe queries do not account for the full observed wait.
Use the readback column to compare completed frames on this host.
Host load varies. Physical GPU time and resident VRAM are unknown.

| Payload in bytes | Off | Effect |
| --- | ---: | ---: |
| Nominal texture storage per game | 0 | 403,232 |
| Median Gantry vertex and index upload | 548,880 | 792,592 |
| Median Skyhook vertex and index upload | 173,040 | 342,712 |

The 320 × 180 target uses four colour and three depth bytes per texel.
The palette adds 32 bytes. Linux queried the allocated texture dimensions
and channel sizes. Chrome recorded the allocation formats and dimensions.
Both counted bytes passed to buffer uploads. This excludes driver padding,
transient storage, the default framebuffer and private shader storage.
Both players keep CPU scratch for two views so Off can switch back.
The calling Blood thread reported zero heap allocations, allocated bytes
and buffer copies during each warm draw. A separate vector clone made
all three counters increase. These counters exclude the host, driver,
browser, other threads and actual device transfers.
