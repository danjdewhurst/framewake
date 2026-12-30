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

The [viewer](session.blood) selects an independent game presentation.
The simulation and recording stay with the game. Each presentation takes
a live Blood run. The viewer is optional. See the two executable examples.

- [Gantry](../gantry/freightview/course_tests.blood) calls
  `freightview.open(run, session)` once. Call
  `freightview.present(mut stage, run, mut words)` with 64 i32 words
  after advancing or seeking. The [course](../gantry/freightview/course.blood)
  follows the three moving decks and hides collected cells.
- [Blood Rush](../bloodrush/foundryview/arena_tests.blood) starts with
  `foundryview.open(session)`. Pass 30 i32 words to
  `foundryview.present(mut stage, run, boundary, mut words)`. The
  [arena](../bloodrush/foundryview/arena.blood) hides the defeated drone
  and its shadow. Seek back to see them again.

Give each stage an independent nonzero session. Add the game's view
package, [diorama](diorama/stage.blood) and its dependencies to the game
workspace. Both games use the same `stage.frame` and `stage.pick` calls.
Each adapter checks its layout and required addresses before writing
the state buffer. Passing the other game's stage preserves the last view.
A drone selection belongs to its recorded actor. It vanishes on death,
stays hidden for the replacement and returns on rewinding to that actor.
The two games reuse a [courier](diorama/models.blood) with 15 children. A moving
parent carries all the parts. A patch changes the tip of the indexed
flag. Several materials share a block mesh. The camera centres on the
character when a drawable narrower than 1:2 would lose the action.
The recordings contain no device objects.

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
  separate game, draws both lenses across the run and checks the
  observations again before seeking backwards. [Landmark checks](landmarks.mjs)
  compare the submitted vertices with the original course bounds, cell
  mask, player and drone positions. They check both flag tip corners,
  independently project the torso and require a player hit at every boundary. The complete forward
  traces must also match the saved digests from `1b1ddfd`. Native Blood
  checks every forward boundary against those traces. These are visible
  game observations. They do not cover every private simulation field.
- [Frame comparison](frames.mjs) checks every active byte of the original
  games' uniforms and vertices against the optional reference. It uses
  the same poses, camera inputs and drawable aspect in each game pair.
- [Host comparison](verify.py) draws all three sources at their middle
  boundary. Linux must recover the same pixels after a GL draw error or
  detached context with an active selection in each game. It must also
  roll back a failed replacement and release the buffer, vertex array and
  program. Compare with offline Chrome at 480 × 270 in perspective, 270 ×
  480 in orthographic mode and 100 × 1,000 with both lenses. Multisampling differs. Mean absolute channel
  error must stay below 3 levels out of 255. Fewer than 4% of RGB samples
  may differ by more than 24 levels.
- The Linux test injects SDL key and mouse events. Chrome checks playback, seeking,
  picking, touch controls, notices, resizing and disposal. WebGL loss must
  pause playback. Recovery must restore selection and the exact image.
  Native tests also cover rejected edits, invalid picks, expired handles,
  failed updates and both reparenting modes.

## Measured costs

On 2026-12-30 the twelve host comparisons reached a maximum mean channel
error of 1.118 and at most 1.59% of samples over 24. Linux used Mesa
llvmpipe and Chrome 159 used SwiftShader. No physical GPU was tested.

On the same shared Linux VM (12 virtual CPUs reporting Ryzen 7 3800X,
23 GiB RAM), Node 26.15.1 ran Blood 0.0.25 release Wasm at 16:9. The
test runs the actual Gantry and Blood Rush JS bridges. It measures the
frame call through the last CPU submission. The second timing starts
before seeking, including state reads, scene updates and input copies.
Both exclude GL, readback and comparison. After 16 warmups the order
rotates for 97 evenly spaced boundaries including both endpoints. A
separate draw copies each pass before reuse. All original game streams
matched the updated players byte for byte at these boundaries.

| Workload | Frame median / p95 ms | Seek + frame median / p95 ms | Peak vertex bytes | Linear memory bytes |
| --- | ---: | ---: | ---: | ---: |
| Gantry at `1b1ddfd` | 0.1539 / 0.3829 | 0.2479 / 0.5210 | 633,600 | 5,177,344 |
| Gantry with shared header | 0.1529 / 0.4035 | 0.2566 / 0.5128 | 633,600 | 5,177,344 |
| Gantry in Lookout | 0.1888 / 0.2983 | 0.2956 / 0.4865 | 175,920 | 1,638,400 |
| Blood Rush at `1b1ddfd` | 0.1603 / 0.1976 | 0.1971 / 0.2613 | 637,680 | 4,849,664 |
| Blood Rush with shared header | 0.1616 / 0.2350 | 0.2003 / 0.2766 | 637,680 | 4,849,664 |
| Blood Rush in Lookout | 0.1201 / 0.1676 | 0.1645 / 0.2347 | 109,680 | 2,424,832 |

Lookout's Gantry path used more CPU time despite emitting fewer vertices.
The Blood Rush overview has less work than the original shadow, world and
weapon passes. The compositions differ. Use these figures to budget each
view. Linear memory includes both Gantry modules and the players' reserved
storage. Each original player reuses a single 65,536-vertex buffer.
Lookout reserves 8,192 vertices. The byte counts exclude JS heap, process
overhead and GPU storage.

The table uses a fresh Wasm instance for each game. The browser
opens a new scene before releasing the previous one. A separate run
switched from Gantry to Blood Rush, back to Gantry and then to the
empty scene in one module. Linear memory was 2,555,904 bytes after
one round and after eight rounds. Each previous session remained
readable until disposal and refused reads afterwards.

After preparation and a warm draw, [native tests](session_tests.blood)
saw zero additional Blood heap allocations, bytes or buffer copies on
the calling thread across seeks, draws and picks at boundaries 1–15 in
each game. Explicit writes to reserved storage still move data. See the
[scene measurements](../scene3d/README.md#measurements) for the cost of
validating edits in a larger hierarchy.
