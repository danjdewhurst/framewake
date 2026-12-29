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
digest, browser, reported renderer, exposed game state, measured frame
numbers, raw samples and summaries. The comparison rejects a different
device string, Chrome version, resolution, warmup, frame sequence or
recorded state. At every boundary it compares both 32-float camera
headers and the fields returned by the game, excluding playback
metadata. It cannot compare hidden state.

## Read the maps

| Map | Channels | Neutral texel |
| --- | --- | --- |
| Detail, linear RGBA8 | R and G give tangent X and Y. B is roughness. A is metallic. | 128, 128, 153, 188 |
| Albedo, sRGB | RGB modulates the surface tint after conversion to linear light. Alpha is opaque. | 116, 125, 131, 255 |

Decode each normal byte as `(byte - 128) / 127`. Reconstruct positive Z
from the unit sphere. The two tangents follow increasing U and V. The
direct light uses GGX, Smith visibility and Schlick Fresnel. The shader
rolls off bright values before sRGB encoding. Targets remain 8-bit.
A missing map uses its constant texel. A WebGL allocation or upload error
stops renderer creation.

After timing, the probe draws the same world and foreground with a mask
for floor and panel materials. It changes one channel at a time, checks
for a visible response in fully covered pixels and rejects any RGB change
fully outside both classes. Mixed edge samples count towards neither test.
Absent maps and explicit neutral texels must give identical bytes.

On the 640 × 360 floor view, 4,376 fully covered pixels reached a red
code of at least 220 with neutral maps. Reducing the roughness byte from
153 to 66 raised that count to 7,579. Changing only the metallic byte
from 188 to zero gave 4,676. These counts describe this view on the
device below. Only the direction of the roughness change is tested.

## Measure the cost

The test warms up with two passes over the seven poses. It seeks each
recorded state before starting the clock. Submission includes the Wasm
scene build, vertex uploads and both WebGL draws. The separate one-pixel
readback waits for queued rendering. The test excludes input, ticking,
DOM updates, PNG capture, material probes and display refresh. The
readback serialises frames, so it cannot predict the live frame rate.

Chrome 159.0.8154.112 used ANGLE over Vulkan SwiftShader on a shared
Ryzen 7 3800X host. Blood 0.0.25 built release Wasm. Each of the six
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
