# Doorway camera probe

Follow a runner through a gate, turn the camera past the right jamb and
switch to an overhead spectator during a jump. The same [Blood route](route.blood)
runs headless, with OpenGL on Linux and with WebGL 2 in offline Chrome.
This is a bounded comparison for the experimental [camera API](../../camera3d/README.md).

| Orthographic view at boundary 5 | Perspective view at boundary 56 |
| --- | --- |
| ![After, runner approaching the gate in Chrome](overview.png) | ![After, runner passing through the gate on Linux](turn-linux.png) |

[Compare the same turn in Chrome](turn-web.png).

## Run

Use Linux x86-64, Blood 0.0.25, Clang, a C11 compiler, wasm-ld, SDL2
with the offscreen driver, OpenGL 3.3 core, uv with Playwright already in
its offline cache and installed Chrome with WebGL 2. No server is needed.
Run from the repository root.

```sh
set -eu
export BLOOD_OFFLINE=1
blood test camera3d --engine native --release
out=$(mktemp -d)
bash experiments/doorway/run.sh "$out/shots"
printf '%s\n' "$out/shots"
```

Omit the final directory argument to skip PNG files. The script rejects
an existing destination. It builds in a temporary workspace, checks and
lints the probe, runs development, release and guard tests, then compares
the native and Wasm release libraries. The test adapters reuse Gantry's
[OpenGL](../gantry/scene_gl.h) and [WebGL](../gantryart/viewer.mjs) paths
and Skyview's shaders. The C, JavaScript and Python files are test tools.
The camera package has no host dependencies.

## Read the result

[The controller](../../controller3d/README.md) advances at 60 ticks/s.
Each tick consumes the state at its starting boundary. Tick 149 produces
boundary 150. The course uses metres after conversion from the controller
grid. The arm sweeps a cube with half-width 0.18 m. The runner is a
collision candidate and the camera excludes it by lifetime ID.
The native tests check the eye clearance and all four near-plane corners
on all 113 perspective boundaries. On the 38 overhead boundaries they check
that the box writer selects faces along parallel rays. At boundary 5, a
leg away from the optical axis makes an eye-based test choose the wrong face.

| Boundary | Expected observation |
| --- | --- |
| 0 | Orthographic overview |
| 16 | Switch to a perspective follow shot |
| 47–48 | The runner's centre crosses X = 0 inside the doorway |
| 48–64 | Blend towards the right side of the gate |
| 56 | Replacing runner 5 with body 6 in the same row refuses the shot and preserves the previous frame buffer |
| 62–89 | The right jamb limits the arm. At 64 its length is about 1.86 m |
| 90 | The arm recovers to 5.2 m |
| 100–121 | Switch to the overhead spectator during the jump |
| 122–150 | Follow from the other side through the landing |

At 640 × 360 and 360 × 640, the [verifier](verify.py) compares all 71
controller trace words on every tick, with and without spectator sampling.
Both sizes use the same native headless reference. Across hosts the
verifier compares the 32 framing values at every
boundary within 1e−5 absolute error. They include the eye-relative matrix,
eye, arm length, target, blocker, screen position, lens type and pick
direction and length. The actor centre must lie on the bounded ray
within 1e−8 m.

Both hosts draw boundaries 0, 5, 28, 48, 56, 62, 64, 90, 110 and 150, then
seek back to 56. A seek must reproduce its host's earlier camera record
and every pixel of the repeated draw. Check the matching
`After-native-640x360-056.png` and `After-web-640x360-056.png` files.
The projected centre must land on the orange runner. Its visible bounds
must agree within one pixel. Single-sample rasterizers may choose different
sides of a triangle edge. At most 0.5% of pixels may differ by more than
two levels in any 8-bit RGB channel.

This checks one synthetic route, axis-aligned boxes and two viewport
sizes. It does not qualify other GPUs, browsers, general mesh collision
or the 2D release.
