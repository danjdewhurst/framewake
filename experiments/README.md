# 3D experiments

[Studio 3D](studio3d/README.md) lets you edit a Relay level, compare two
runs side by side and export a playable offline HTML file.

In [Relay](relay/README.md), restore power to a tidal station. Rewind a
missed jump, take control or replay the same inputs with more grace.

In [Blood Rush](bloodrush/README.md), fight a drone in a first-person
arena. Rewind a death, take control and watch the original run again.
The experimental player runs offline in a browser.

Read the [compatibility and release checks](qualification.md) before you
build on a 3D package.

Try [Gantry](gantry/README.md) to inspect a failed jump. Change one
rule and replay the same controls, or [move the press by one tick](gantry/README.md#move-a-jump-press)
with the same rule. The [architecture review](decision.md)
explains which parts worked and what still needs testing before production.

For a smaller game, try [Skyhook](skyhook/README.md). Ride a lift,
miss a jump and compare a rule change with an earlier press. It runs
in a terminal and uses the shared stage without Gantry's course.

Both games use the [3D character controller](../controller3d/README.md),
[scene store](../scene3d/README.md) and [collision stage](../stage3d/README.md)
in the root workspace. The [research programme](https://github.com/danjdewhurst/framewake/issues/72)
keeps the games and comparison builds separate. The 2D packages keep their
own coordinates, recordings and dependencies.

In [Clearance](clearance/README.md), pause a moving platform as the
courier leaves a deleted trigger. Compare the captured exit with a ray,
sweep or overlap at the same boundary. Edit the volume and replay.

## Movement and rendering precision

At 60 ticks per second, the f32 jumper landed one tick late on every
attempt. Both f64 and fixed point landed on time. The fixed grid gives
the controller an exact unit for contact and support tests. The controller
and scene experiments use this model.

- Store signed i32 positions at 36,000 units per metre within ±50 km
  on each axis. The grid spacing is 1/36 mm. Keep signed fractional
  remainders in the simulation and in checkpoints. Use i64 intermediates
  and reject out-of-range results before committing a tick.
- Use right-handed axes, +Y up, −Z forward and angles in radians.
  Subtract the camera position before converting to f32. Do not feed
  rendering coordinates back into the simulation. [Gantry's placement
  test](gantryart/README.md#place-the-course) checks a compact course
  near both grid limits.
- Check drift separately from repeatability. Rounding diagonal speed
  once produced a 4.274 mm peak position error in 100,000 ticks, even
  though the recorded words matched on all four builds.

| Question | Reproduction and results |
| --- | --- |
| When do the three candidates disagree with the reference? | [Movement, jumps and platform reversals](numerics/README.md) |
| What happens at the edge of the world? | [Conversions, rotations and projection](coordinates/README.md) |
| Can a rendering adapter use the Blood math package? | [Optional camera-relative probe](math-probe/README.md) |

The first two experiments build offline with local tools. The last one
requires a populated cache for a pinned dependency. A general physics
solver may need its own representation and replay contract.

## Replaying a jump

The [controller](controller3d/README.md) loses support on the sixth tick
of a descending lift test. A press at tick 10 misses with three ticks
of grace and succeeds with four. The [recording experiment](replay3d/README.md)
runs that jump in Blood on Linux and in an offline browser. It checks
each recorded boundary in both directions and times checkpoint seeks.

The [scene experiment](scene3d/README.md) keeps a selection attached to
the same birth when the world is restored. If two branches spawn a new
object in the same slot, they get separate identities. The visual hierarchy
can change without changing a collision body.

The [collision stage](../stage3d/README.md) lets a game supply its own
actor, platforms and triggers. It advances the actor and moving boxes
together and can restore a checkpoint between edits on the same tick.

## Deciding when a rider leaves a lift

In the [physics comparison](physics3d/README.md), Jolt and Rapier still
reported four contact points after a jump opened a gap of nearly 12 cm.
The Blood controller cleared its floor contact on the jump tick. Keep
jump permission in Blood. The optional solver probes have their own
builds and offline tests.

## Drawing and inspecting a scene

Gantry uses SDL2 with OpenGL 3.3 core on Linux and WebGL 2 in the
offline page. Blood supplies the scene and camera. The player selects
boundaries on a timeline. Kestrel tests picking objects in the scene.
Each host owns its context, GPU objects and presentation.
Keep the scene runnable without either host.

- [Lookout](lookout/README.md) uses one Blood renderer to draw, seek and
  pick objects in Gantry and Blood Rush. Switch to an empty scene to test
  the same hosts without geometry.
- [Kestrel 07](render3d/README.md) checks the same indexed geometry,
  lighting, picking and simulation on both hosts.
- [Doorway](doorway/README.md) follows a runner past a wall, switches to
  an orthographic view and compares the camera and gameplay on both hosts.
- [Tideglass](tideglass/README.md) follows the Skyhook recording from
  a pier into an observatory. Compare the sky, fog and local reflections
  at the same tick on Linux and offline WebGL 2.
- [Bring in an FBX file](fbx/README.md) through Blender, with the numbers of each thing
  kept. It says what was measured and why there is no importer of our own.
- [Backends](webgpu/README.md) draws Gantry and Skyhook with WebGL 2 and
  WebGPU. Take the device away from a live game, and compare both on your
  own graphics card.
- [Moorings](xr/README.md) hangs up lamps in a headset or on a screen.
  Record your hands if you like, and play the run again without either.
- [Lamplighter](lamplighter/README.md) walks a Blender character along a
  street, lights lamps from clip marks and retries a leap from any tick.
- [Towpath](towpath/README.md) gives those clips to a second rig. Turn the
  correction of feet and hands off and on at any tick of a walk over two hills.
- [Porters](porters/README.md) gives both of them tools and loads. Swap what two
  hands hold, go back before the swap and move a socket while the game runs.
- [Hoist](hoist/README.md) swings a load into a stack that a person climbs. A physics
  solver says what lies still, and the run plays again without it. On its [track](hoist/track.md)
  you drive a cart on springs, and a person falls and gets up.
- [Cinders](cinders/README.md) puts one particle effect over Gantry and
  Skyhook. Seek around a landing, try the other take and fill the pool.
- [Longshore](longshore/README.md) runs a courier along 1.1 km of coast
  that loads in squares. Compare batches, culling and levels of detail,
  slow the disk and see the same game from four cameras.
- [Glasshouse](glasshouse/README.md), [Signal](signal/README.md),
  [shared meshes](mesh3d/README.md) and [materials](material3d/README.md)
  exercise the shared 3D packages in small scenes.
- [Instance measurements](instances/README.md) compare one draw per tile
  with one instanced draw. At one million triangles even the faster
  through-read medians exceeded 90 ms on these software renderers.
  The jump test uses a small level. Measure again on physical GPUs
  before setting a hardware budget.
- [Backend alternatives](render3d/alternatives.md) records the shader
  targets, licensing and offline costs. Reconsider the backend when a
  second native API or a measured rendering bottleneck justifies it.
- [Check a Blender deck](assets3d/README.md) and build an offline pack
  with solid colours or an embedded texture. Changing the pointer on
  the parcel deck kept the landing at tick 27.
  Raising the collision surface in a separate trial moved it to tick 23.
- [Open a deck in Gantry’s renderer](deckview/README.md) on Linux or
  in an offline web page. Orbit a lighthouse or textured parcel deck,
  then drop in your own pack. The viewer fits the visible mesh.
- [Replay a jump on a revised deck](deckjump/README.md) in the terminal.
  Check contact IDs and blocked motion separately. A raised box stops
  the courier at boundary 59, one tick before the original landing.
- [Compare both decks in the jump inspector](jumpview/README.md)
  on Linux or in an offline browser.
  Switch from the artwork to a side view of the collision boxes.
  [Save both decks and undo a delayed jump after reopening](jumpview/README.md#reopen-the-same-jump).
  Export either recording for the same terminal tools.

These experiments have their own manifests. They add no graphics
dependency to a 2D build and keep rendering resources out of recordings.

## Native player boundaries

[Gantry’s player](gantry/player.blood) runs without SDL. Use `yard_player`
for interactive seek, record, pause, resume, jump, keep and discard.
`yard_trial` applies a relative grace, support or timing request at the
selected boundary. A scene candidate still uses `yard_pump` and
`yard_cancel`. Only publication parks the source clock. Discard restores
its queued presses and fractional tick. A failed open leaves it paused.

Pass elapsed milliseconds and a tick budget to `yard_due`. Call `yard_step`
once per returned tick while playing. Read each resulting boundary before
the next step when checking a replay. Defer the next SDL event while a
whole tick remains unpaid. The [jump inspector](jumpview/timeline.blood)
uses the same 60 Hz conversion to select an already captured pose.
[Kestrel](render3d/scene.blood) advances its own three-word simulation
from active milliseconds. [Skyview](skyview/native/main.blood) already
orders input and advances its player in Blood. Deck displays a static pack.

The Linux hosts keep the following device work in C.

- SDL supplies event order, timestamps, focus, window size and pointer
  coordinates. The hosts translate keys and drags, draw local controls
  and notices, and wait for the next event or presentation.
- File descriptors and dropped paths belong to the OS. The host checks
  file type and size, reads bounded bytes and creates saves exclusively.
  Blood validates recording contents and builds replacement histories.
- OpenGL owns texture names, buffers, shaders and the current context.
  Deck and Jump stage uploads before retiring the old textures. Jump
  keeps each texture paired with its clip handle, including the hidden
  pair needed for undo. A failed upload must leave the old pair drawable.
- The instance benchmark and native probes need driver timers, framebuffer
  readback and synthetic SDL events. They do not advance a separate game.
