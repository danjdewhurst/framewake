# Lookout

Open two recordings in one small 3D viewer. Watch Gantry's lift carry a
courier to the next platform, then follow the drone in Blood Rush. Drag
to orbit. Pick an object. Change the lens or go back a tick. Neither
game needs Studio or a connection.

| Gantry | Blood Rush |
| --- | --- |
| ![After, Gantry freight platforms in the desktop viewer](gantry.png) | ![After, a Blood Rush drone in the phone layout](blood-rush.png) |

## Build and play

Use Blood 0.0.25, Clang, a C11 compiler, wasm-ld, Bash and GNU coreutils.
The Linux x86-64 player needs SDL2 and an OpenGL 3.3 core context.
The standalone HTML file needs WebGL 2. From the repository root, choose
a new output directory.

```sh
out=$(mktemp -d)
bash experiments/lookout/build.sh "$out/player"
"$out/player/lookout"
```

Open `player/lookout.html` directly in Chrome. Keep `look.so` beside the
native executable and keep `NOTICES.txt` with the build. All art comes from
the game data and local primitives. The page embeds its font and notices.

| Action | Linux | Web |
| --- | --- | --- |
| Gantry, Blood Rush, empty scene | 1, 2, 3 | Scene menu |
| Play or pause | Space | Play button or Space on the canvas |
| Step | Left or Right | Arrow buttons, slider or arrow keys on the canvas |
| Orbit | A or D | Drag horizontally |
| Change projection | P | Perspective or Orthographic |
| Select | Click | Click or tap |

Click empty space to clear the selection. An object hidden by the game
has no highlight. Seeking back can reveal it again. The empty scene has
one boundary and clears the screen without submitting triangles.
Playback selects the recording boundary at 60 ticks per second. A slow
display can skip presentations. Losing focus pauses playback.

## Use the game interfaces

[Session](session.blood) opens `gantry.Run.example(4)` or a
`bloodrush.Session.idle()`. It reads the games' own snapshots. The
[levels](levels.blood) place models in a [visual forest](../../scene3d/README.md)
and reuse the same [courier](models.blood) in both worlds. A moving parent
carries the courier's parts. A patch changes just the tip of the indexed
flag. The blocks use a consecutive mesh shared by several materials.
The scene, camera and draw buffers are presentation data. The recordings
contain no device objects.

The [renderer](../../renderer3d/README.md) transforms and picks the same
geometry. The native and web hosts own their respective GL objects.
The games also keep their original detailed views. Those views share
the [camera header](../../geometry3d/frame.blood) with Lookout. Lookout
uses the two direction vectors after projection for contact shadows.
This comparison view simplifies both sets of art. For the full games,
use [Gantry](../gantry/README.md) and [Blood Rush](../bloodrush/README.md).

## Check offline

Also install Node and Python 3. Have Chrome and Playwright available
in the local environment used by `uv run --offline --no-project --with
playwright`. The Linux comparison uses SDL's offscreen driver. Run the
first command to compare with the games in the checkout. The second
form also rebuilds the original players from a trusted local revision.

```sh
bash experiments/lookout/build.sh --check

original=$(mktemp -d)
git archive 1b1ddfd engine sound controller3d camera3d geometry3d scene3d stage3d \
  experiments/gantry experiments/gantryart experiments/bloodrush experiments/material3d |
  tar -x -C "$original"
bash experiments/lookout/build.sh --check "$original"
```

- [Recordings](recordings.mjs) checks 64 Gantry words at boundaries
  0–1,286 and 30 Blood Rush words at 0–409. It compares Wasm against the
  separate game, draws both lenses across the run, picks every 30 ticks,
  checks the observations again and seeks backwards. The complete forward
  traces must also match the saved digests from `1b1ddfd`. Native Blood
  checks every forward boundary against those traces. These are visible
  game observations. They do not cover every private simulation field.
- [Frame comparison](frames.mjs) checks every active byte of the original
  games' uniforms and vertices against the optional reference. It uses
  the same poses, camera inputs and drawable aspect in each game pair.
- [Host comparison](verify.py) draws all three sources at their middle
  boundary. Each Linux image must match exactly after releasing the
  buffer, vertex array and program and rebuilding the context. It compares
  each draw to offline Chrome at 480 × 270 in perspective and 270 × 480
  in orthographic mode. Multisampling differs. Mean absolute channel
  error must stay below 3 levels out of 255. Fewer than 4% of RGB samples
  may differ by more than 24 levels.
- The Linux test injects SDL key events. Chrome checks playback, seeking,
  picking, touch controls, notices, resizing and disposal. WebGL loss must
  pause playback. Recovery must restore selection and the exact image.
  Native tests also cover rejected edits, invalid picks, expired handles,
  failed updates and both reparenting modes.

## Measured costs

On 2026-12-30 the six host comparisons reached a maximum mean channel
error of 1.119 and at most 1.6% of samples over 24. Linux used Mesa
llvmpipe and Chrome 159 used SwiftShader. No physical GPU was tested.

On the same shared Linux VM (12 virtual CPUs reporting Ryzen 7 3800X,
23 GiB RAM), Node 26.15.1 ran Blood 0.0.25 release Wasm at 16:9. The
timer starts at frame construction and ends at the last triangle stream
return. It excludes seeking, input copies, GL and readback. Each path
had 16 warmups. The order rotated for 97 evenly spaced boundaries including
both endpoints. All original and current game outputs matched byte for
byte on this route.

| Workload | Median ms | p95 ms | Peak vertex bytes | Linear memory bytes |
| --- | ---: | ---: | ---: | ---: |
| Gantry at `1b1ddfd` | 0.1604 | 0.2509 | 633,600 | 5,111,808 |
| Gantry with shared header | 0.1576 | 0.2356 | 633,600 | 5,111,808 |
| Gantry in Lookout | 0.1968 | 0.2650 | 175,920 | 1,638,400 |
| Blood Rush at `1b1ddfd` | 0.1280 | 0.1632 | 318,480 | 7,471,104 |
| Blood Rush with shared header | 0.1220 | 0.1583 | 318,480 | 7,471,104 |
| Blood Rush in Lookout | 0.1670 | 0.1955 | 109,680 | 2,490,368 |

Lookout took more CPU time despite emitting fewer vertices. It uses a
different composition and checks model bindings and transforms.
Linear memory includes the Wasm modules and their reserved outputs.
The harness keeps two 65,536-vertex outputs for Blood Rush so it can
check the world and weapon separately. Gantry has one such output and
two modules. Lookout has one 8,192-vertex output. These totals exclude
the JS heap, process overhead and GPU storage.

After preparation and a warm draw, [native tests](session_tests.blood)
saw zero additional Blood heap allocations, bytes or buffer copies on
the calling thread across seeks, draws and picks at boundaries 1–15 in
each game. Explicit writes to reserved storage still move data. See the
[scene measurements](../scene3d/README.md#measurements) for the cost of
validating edits in a larger hierarchy.
