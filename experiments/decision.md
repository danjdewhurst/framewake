# Should Framewake ship a 3D engine?

This review records why the first 3D packages took their current shape.
Read [3D compatibility and release checks](qualification.md) for the
current status. Later work includes the [shared renderer](../renderer3d/README.md),
[lighting](../lighting3d/README.md) and [effects](../effects3d/README.md).

**Revise before production.** [Gantry](gantry/README.md) shows that a developer
can explain a missed jump, change a rule and test the same controls without
losing the original. The remaining risks are a changing scene, replay across
builds and frame time on real hardware. Keep 2D development independent.
This [architecture review](https://github.com/danjdewhurst/framewake/issues/81)
sets out the work below. The [character controller](../controller3d/README.md),
[scene store](../scene3d/README.md) and [collision stage](../stage3d/README.md)
are available as optional Blood packages. Supported 3D platforms, a production release and
minimum hardware requirements remain open. See the
[current checks and limitations](qualification.md) for the offline preview.

## What the jump proves

Save any work first. Opening a recording replaces the active flight.
Start the [offline player or Linux build](gantry/README.md#build-and-run)
with the [fall](gantry/samples/fall.gtry). Follow the
[jump investigation](gantry/README.md#investigate-the-missed-jump).
Press **]** once to increase grace from three ticks to four. Keep both
flights in the inspector until you save or discard the trial.

The [retry file](gantry/samples/win.gtry) is an independent reference
for the expected result. Both recipes contain the same 1,286 controls.
Input 36 advances boundary 36 to 37. The incoming trace describes
support at the start of that step.

| Boundary | Original · grace 3 | Trial · grace 4 |
| --- | --- | --- |
| 32 | Last supported start on lift 1 | Same support |
| 33 | Three ticks of grace | Four ticks. First state difference |
| 37 | The jump is buffered | The same press starts a jump |
| 91 | The courier falls | The courier continues |
| 1,286 | No observation | Five cells delivered |

The [demo route](gantry/TAPE.md) supplies controls beyond the fall.
A live recording stops at failure. Changing grace cannot recover missing
controls. Compare through 91 and report the rest as unpaired. Inspection,
discard and rejected imports preserve the original bytes and selection.
Keeping a trial replaces the original, so save a copy before committing.

Run `bash experiments/gantry/build.sh --check` from the repository root
with the [listed tools](gantry/README.md). The check reproduced both
files, exercised the Linux SDL host and offline Chrome and exchanged
recordings. It covered orbit, scrolling, resizing, keyboard, mouse, touch
emulation, scrubbing, pause and elapsed-time debt. The 30, 60 and 144 Hz
tests drive presentation schedules independently of the simulation clock.

Run `bash experiments/gantry/build.sh --bench` for the separate
[cross-host check](gantry/bench/README.md). It compared all 14 actor
words, tick, cells and status at every boundary from 0 through 1,286 of
the winning flight. It checked additional trace fields locally. These
results cover a single simulation thread.

## A · Coordinates and graphics

**Keep the grid.** [Movement](numerics/README.md) and
[coordinate tests](coordinates/README.md) support signed i32 positions
at 36,000 units per metre within ±50 km per axis. Use checked i64
intermediates, bound products and preserve signed fractional carry. Use
right-handed coordinates, +Y up, −Z forward and radians. The f32 jumper
landed one tick late in all 10,000 attempts. Both grid and f64 landed on
time. The grid still accumulated 4.274 mm of diagonal error in 100,000
steps. Repeating a result does not establish accuracy.

**Keep the camera in Blood.** The [Gantry renderer](gantryart/README.md#place-the-course)
subtracts the course origin in i64 and the eye in f64 before narrowing
positions to f32. A deck moved by one millimetre near either grid limit
matched the reference projection within 0.0001 pixel. Translating the
whole course preserved each tested image on Linux and in offline Chrome.
This covers a compact stage on two software renderers. The
[optional math adapter](math-probe/README.md) remains a probe.

[Kestrel](render3d/README.md) and the [instance test](instances/README.md)
justify a first Linux SDL2 and OpenGL 3.3 core path plus offline Wasm and
WebGL 2. Each host owns its device resources. The browser rebuilds uploads
when WebGL restores the context. Native device recovery is untested.
SDL2 uses the zlib licence. These paths require no additional
shader toolchain. Even instanced draws of a million visible triangles took
over 90 ms through readback on both software renderers. Keep the small
scene and defer [other backends](render3d/alternatives.md) until a second
native API or measured bottleneck warrants the build and support cost.

## B · Movement and scene identity

**Retain the controller and revise its integration.** The
[60 Hz sweeps](controller3d/README.md) resolve X, Z and Y in order.
Support uses the lowest eligible ID. Record the support displacement,
press eligibility, buffer and grace with each decision. Advance actor,
body bounds and input cursor together on success. Reject a failed tick
without publishing any of them. The flat solver accepts up to 32 bodies
and rejects a fifth distinct trigger hit in one tick. A
[collision map](../controller3d/README.md#add-a-large-static-level)
indexes static geometry separately. Choose the [movement API](qualification.md#choose-a-movement-model)
for the level. Group movement, terrain and a rotating disk have different
collision and restore contracts.

The [scene prototype](scene3d/README.md) distinguishes authored IDs,
live run/slot/generation handles and birth identities that survive a
fork. Use a fresh run number on restore. Keep visual parenting outside
collision. [Gantry's editable stage](gantry/stage.blood) and
[Skyhook](skyhook/README.md) share the [collision stage](../stage3d/README.md).
They use live handles for edits and resolve contacts by collision ID.
Skyhook supplies its own initial state, platform path, controls and docking
rule. Its Linux and offline Chrome comparison checks 128 words per boundary
through 304 and 351, both forward and by restoring in reverse order. This
checks reuse with a second axis-aligned game. It gives no evidence for
slopes, rotation or interaction between actors. Try Gantry's
[headless lift comparison](gantry/headless/README.md#hold-the-lift).
Both players can [stop a moving deck in a paused trial](gantry/README.md#stop-the-lift-in-the-inspector)
and [inspect a scene with removed bodies](gantry/README.md#inspect-a-stopped-lift).
Keep 3D storage separate.
Defer a shared component registry or 2D handle migration.

## C · Recording and optional dependencies

**Retain 120 ticks between checkpoints.** In the
[three-slot replay](replay3d/README.md), two 36,000-tick runs used
694,544 bytes on Linux and 646,064 in Chrome. Median arbitrary seeks
took 11.596 and 16.342 µs respectively. The slowest observed rule rebuild
took 16.10 ms in Chrome across the tested intervals. Prepare a candidate away from
presentation and keep the previous run until validation succeeds.

The [changing lift](gantry/bench/README.md#checkpoint-spacing-in-a-changing-scene)
has 512 edits across 36,000 inputs. With 120 ticks between checkpoints,
import requested about 2.25 MB on each host. The p95 seek took 169 µs
on Linux and 200 µs in offline Chrome. Doubling the interval roughly
halved the requested bytes and doubled mean seek time. Median retry
time exceeded 16.67 ms at every interval. At 120 ticks it was
52.74 ms and 65.80 ms respectively. Both players now process up to 480
controls per update during scene preparation. This limit counts inputs.
It does not bound the time for a large edit batch or a checkpoint.

FW3R, GTRY and [GSCN](gantry/SCENE.md) are separate experimental
formats. Each replays a recipe against compatible code and collision
content. None preserves an old build's observations. Version inputs,
rules, initial state and collision content. Keep selection, inspection camera and platform resources out of
saved state. Gantry's separate [GOBS file](gantry/OBSERVATIONS.md) retains
each reached boundary. A later compatible build can compare the original
observations with its own run on the same inputs and edits. It can
[name the first changed field](gantry/OBSERVATIONS.md#read-the-first-change)
and show both values for each group. A checksum
cannot establish which rules executed.

[Studio 3D](studio3d/README.md) saves a Relay project with its controls,
selected boundary and any trial. Capture [SOBS](studio3d/evidence/README.md)
before changing code to compare native observations from both builds.

- **Reject solver callbacks as jump authority.** In the
  [lift trial](physics3d/README.md) Jolt and both Rapier bindings
  retained four points across an 11.7–11.8 cm gap. Limit these adapters
  to isolated decorative work. Never persist raw solver handles or
  exchange snapshots across bindings.
- **Keep conversion offline.** [The Blender importer](assets3d/README.md)
  checks solid and textured decks without Blender. The optional 5.2.6
  exporter reproduced all three parcel packs from 4.5.3. Changing a
  visual kept the landing at 27. Raising the collision surface moved it
  to 23. The [deck viewer](deckview/README.md) now draws both sets of
  fixtures through Gantry’s OpenGL and WebGL paths. In the
  [jump replay](deckjump/README.md), the raised collider stops the
  courier at boundary 59. The art-only change leaves every observation
  unchanged. These are still synthetic decks. Test independent projects
  before choosing a supported export profile. Keep Blender and cgltf out
  of players.

## D · Budget and regression checks

The [Gantry measurements](gantry/bench/README.md) used release builds
on a shared Ryzen 7 3800X Linux x86-64 VM. Both renderers ran in software.
The window measured 1280 × 720. Chrome drew into a 1280 × 548 surface.
The table gives p95 costs in milliseconds except where marked.
Each frame advanced exactly one tick, even when rendering took longer
than 16.67 ms. The tests did not pace a real display.

| Operation | Target | Linux | Offline Chrome |
| --- | ---: | ---: | ---: |
| Gameplay, ordinary tick, batched | 2 | 0.00149 | 0.00156 |
| Extra recording work, checkpoint tick, batched | 0.5 | 0.00039 | 0.00156 |
| Scene preparation | 1 | 0.282 | 0.500 |
| Rewind, median | 50 | 0.060 | 0.100 |
| Physical GPU work | 12 | Unknown | Unknown |
| Frame wall time to the measured completion point | 16.67 | 41.56 | 234.0 |

Frame measurements began after 60 warmup frames. The run covered 1,226 frames
including ten checkpoints. Linux waited through swap and finish on
llvmpipe. Chrome waited for a pixel readback on SwiftShader. Neither
measures display latency. Do not rank the hosts by these figures. Both
missed the frame target. Checkpoint frame maxima were 41.30 and 204.8 ms.
The [full report](gantry/bench/README.md#frames) includes p99, maxima,
timing resolution and the separate measurement boundaries.

After reservation, tick, rewind and playback had zero counted Blood heap
allocations and buffer copies on the simulation thread. Creating 22
branches allocated 1,481,040 bytes in 44 allocations. Count branch
creation separately. Include device allocations and uploads in a future
hardware run.

The 0.29 regression run used Blood 0.0.25. Check and lint passed.
Gantry passed 158 workspace and three art tests per mode. All 572
[2D workspace tests](../docs/engine-guide.md#tests-and-benchmarks) passed in
development, release and guarded release builds. The flight example
reached (90, 225) at all three presentation rates in serial and parallel.
Terrain undo and redo matched all 21 boundaries.

## Development sequence

1. **Keep the jump as the acceptance test.** Require the same failure,
   trial and discard on both hosts. Keep the current 2D workspace,
   examples, formats and release checks independent of every 3D dependency.
2. **Connect scene storage to movement.** The stage tests cover deletion,
   reuse, reordered bodies and independent spawns across a fork. They
   check platform carry and compare each boundary with the route through
   the fall and delivery. Keep both timelines intact on failure.
3. **Test the integrated history.** The [scene exchange](gantry/bench/README.md#edited-scene-exchange)
   checks the held lift, rule retry, rejected imports, seeks and allocations
   across Linux and offline Chrome. The [paused edit](gantry/headless/README.md#edit-a-recording-and-compare-runs)
   comparison separates controller traces, courier state and collider
   changes. The interval test covers a full recording with a changing
   lift. Both players test cancellation before publication. A second
   private build changes a deck and the jump speed. Its comparison
   finds the first collider, rule and courier differences at boundaries
   0, 1 and 37 respectively.
4. **Measure a real display.** The [display test](gantry/bench/DISPLAY.md)
   checks the delivery with the host clock and reports timing coverage.
   Software runs have verified the recorder only. Repeat the course
   placement checks on physical GPUs. Name the hardware and driver.
   Measure physical GPU work,
   input latency, pacing and presentation with a running display. Check
   a 3.3-only device, device recovery, real touch input and browser
   coverage. Require platform-specific build, input, graphics and replay
   evidence before offering Windows or macOS support.
5. **Review scope again.** Consider a small Linux and offline web release
   only if the jump, dynamic scenes, compatibility and physical frame
   budgets pass. Keep general dynamics, artist tooling and large-scene
   rendering separate decisions.
