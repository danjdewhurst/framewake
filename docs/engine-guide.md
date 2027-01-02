# Use the engine from Blood

## Rewind a flight

Run `blood run flight.rewind.main --release`. The [rewind example](../example/rewind.blood) returns to the moment before the turn and flies the same route. On an independent branch, it delays the turn by 15 ticks.

```text
Original replay matched at boundaries 45 through 120
First difference after tick 45 | slot 0 | Field.PositionX
Original (90, 225) | Later turn (120, 180)
```

A boundary counts completed ticks. At boundary 45, tick 45 has yet to run. The first changed state is boundary 46.

- Start a `Timeline` with a world and a maximum number of velocity changes. Record changes in tick order. A full log, a stale handle or a late change returns `false` without appending. The population stays fixed while recording.
- Use `fork()` at a pause to copy the world, input cursor, queued changes, clock debt and partial tick. Use `branch(boundary)` to reconstruct an earlier state from the start and keep the original inputs. A historical branch starts with a fresh clock.
- Call `replace_future` on a branch to replace all unprocessed changes. It validates the whole batch before committing. Discard the branch to undo the experiment.
- Call `compare(other, first, through)` to replay both logs serially and compare every world boundary in the inclusive interval. A missing boundary gives `Unavailable`. The result covers the reconstructed worlds. It cannot certify previous worker execution, host timing or unrecorded external state.

Forks copy storage up to the reserved capacity. Reconstructing a branch replays from the initial world. Keep these operations outside the frame budget for large worlds.

## Engine guide

The [authoring guide](authoring.md) shows how to investigate a
failed jump offline and lists the checks for new development tools.

| Part | What it does |
| --- | --- |
| [Clock](../engine/clock.blood) | Convert nanoseconds to ticks at 60 Hz with `advance` or an integer rate with `advance_hz`. Keep pending ticks and fractional progress across rate changes and catch-up limits. |
| [Random streams](random.md) | Reproduce a level from a seed. Save a stream's state alongside the world and resume it independently on each branch. |
| [Input actions](input.md) | Bind keys, mouse, touch and gamepads to named actions. Keep short taps, tune analogue sticks and [replay across hosts](../actions/README.md). |
| [Play together on one machine](../netplay/README.md) | Run a server and its clients offline. Cut a line, lose packets and bring a player back, then replay what the server decided without a connection. In the browser, move at once on a slow line and see each guess that the server corrected. |
| [Gameplay that two games share](../extensions/README.md) | Link one local Blood package into Mote and Crossing. Pin its files, compare old recordings with a new build, take it out and put it back. |
| [Tools for Studio](../extensions/TOOLS.md) | Add a map for the fields of a thing, or an importer for sounds, to one project. Upgrade it, take it out, or start Studio without any tools. |
| [Recorded buttons](buttons.md) | Move a jump, append a tick or trim a recording. Replay the edited copy and keep the original intact. |
| [Replay comparison](compare.md) | Check each shared boundary, find the first changed field and count differences even if the runs later agree. |
| [Movement runs](movement.md#compare-two-runs-on-a-tile-map) | [Record a controller as you play](movement.md#record-a-live-controller). Replay the same inputs on two tile maps or with different rules. Find the first field that changed and count all differing poses. |
| [Movement recordings](movement.md#keep-a-tile-movement-recording) | Verify every saved pose on a tile map. Retry the same controls with different rules and keep the original recording. |
| [Movement traces](movement.md) | Inspect one controller decision. Check the jump source, ground contact and motion before and after collisions. |
| [2D lights, materials and batches](../canvas2d/README.md) | Draw sprites and tiles in batches with lights, shadows, effects and GLSL materials. OpenGL on Linux, WebGL 2 and a software painter draw the same plan. |
| [2D cameras, layers and particles](../view2d/README.md) | Follow a target, blend between shots and fit any display. Scroll ordered layers and rebuild seeded particles at any boundary. Nothing feeds back into the game. |
| [3D character controller](../controller3d/README.md) | Ride a moving box, jump, sweep against solids and inspect crossed triggers. Gantry and Skyhook use this optional Blood package. |
| [A physics solver beside it](../experiments/hoist/README.md) | Let a person climb a stack that a swinging load knocked over. Drive a cart into that person, who falls and gets up. See what a solver may decide, what it costs, and how a run plays without it. It is an experiment and no part of the engine. |
| [Spatial queries](../controller3d/README.md#inspect-a-boundary) | In [Clearance](../experiments/clearance/README.md), inspect accepted and rejected hits, edit a trigger and replay its removal. |
| [3D scenes](../scene3d/README.md) | Reserve a scene, keep identities across seeks and reject stale handles. |
| [3D collision stage](../stage3d/README.md) | Move a character and its platforms together. Try an edit on a fork and restore the original. |
| [3D camera](../camera3d/README.md) | Orbit a point, project labels and keep millimetre motion visible far from the world origin. |
| [3D geometry](../geometry3d/README.md) | Write boxes, beams, quads and imported vertices into a fixed buffer. Discard an incomplete draw. |
| [3D renderer](../renderer3d/README.md) | Place and pick mesh instances. Replay two games [in Lookout](../experiments/lookout/README.md) on Linux and offline web. |
| [3D scene import](../scenery3d/README.md) | Build a static Blender scene with shared meshes, mipmaps and stable IDs. Compare the [Glasshouse route](../experiments/glasshouse/README.md) offline. |
| [3D characters](../rig3d/README.md) | Import a rigged Blender character. Blend idle, walk and run with an upper-body action, and step back through its marks [in Lamplighter](../experiments/lamplighter/README.md). Give its clips to another rig, and keep feet on a hill and a hand on a moving handle [in Towpath](../experiments/towpath/README.md). Put tools in their hands and loads on their backs [in Porters](../experiments/porters/README.md). |
| [3D effects](../effects3d/README.md) | Bind a game shader and sample a second camera’s colour and depth [in Signal](../experiments/signal/README.md). |
| [3D particles](../particles3d/README.md) | Give two games the same smoke, sparks and trail. Seek, branch and change the pool limits [in Cinders](../experiments/cinders/README.md). |
| [3D levels in regions](../regions3d/README.md) | Load a large level in squares under a budget, and draw it with few calls. Slow the disk and fly the camera away [in Longshore](../experiments/longshore/README.md). |
| [Studio lighting](../lighting3d/README.md) | Edit materials, lamps and shadow casters in Gantry and Skyhook. Replay the same camera path on Linux and in the browser. |
| [Pixel inspection](../lighting3d/README.md#ask-where-a-pixel-comes-from) | Choose a pixel of a recorded tick. See what drew it, its material and its lamps, repair the cause and compare the two frames. |
| [Environment lighting](../lighting3d/README.md#add-an-environment) | Follow a [Tideglass recording](../experiments/tideglass/README.md) from a foggy pier into a reflective hall. Blend two local captures with a skybox. |
| [Skyhook session](../experiments/skyhook/README.md#record-and-inspect-a-session) | Record live controls, inspect a 3D scene, retry a jump and return to the paused original. |
| [Skyhook player](../experiments/skyview/README.md) | Build a 3D player for Linux or the offline browser. Fly the course and inspect the same jump under two different rules. |
| [World](../engine/world.blood) | Reserves space up front. Stores moving and stationary entities separately. Rejects stale handles when slots are reused. |
| [Game components](components.md) | Attach values to entities. Visit live owners in slot order, validate a store and compare it with a branch. |
| [Sensors](sensors.md) | Find moving actors that overlap during a tick. Filter by layer and read pairs in slot order. |
| [Contact events](contacts.md) | React when a pair starts or ends contact. Fork the tracker with the world to preserve active contacts. |
| [Moving boxes](sweep.md) | Check straight paths between ticks or [collect a pickup after platform motion](sweep.md#check-a-platform-path). |
| [Tile maps](tiles.md) | Sweep a body across solids and jump-through ledges, draw visible tiles and save a terrain edit separately from the original. |
| [Tile history](tile-history.md) | Apply a whole brush stroke or reject it. Undo and redo strokes without copying the map each time. |
| [Navigation](grid.md) | Find a shortest step for each actor towards a shared target on a grid. Wall edits invalidate old routes. |
| [Enemy decisions](decisions.md) | Follow a guard from patrol to chase and attack. Replay the branch tests, target selection and ordered signals for one tick. |
| [Sprite sheets](sheets.md) | Select a frame by tick. Loop a sequence or hold its final frame. Clip, flip and blend it through the camera. |
| [Bitmap labels](labels.md) | Measure and paint a line of 5 × 7 text with clipping, scaling and alpha blending. |
| [Sound effects](cues.md) | Schedule effects by tick, mix stereo audio in blocks and report missed starts. |
| [Desktop host](../desktop/README.md) | Open an SDL2 window on Linux, read keyboard and focus changes, present RGBA pixels and queue stereo sound. |
| [Traces](../traces/README.md) | Time ticks, frames, workers and drawing with allocations and memory. Open a spike at its tick, compare two runs and export the samples offline. |
| [Schedule](../engine/schedule.blood) | Applies velocity changes before movement. A late change or stale handle rejects the whole batch for that tick. |
| [Indexed replay](replay.md) | Store typed inputs and a game checkpoint every 120 ticks. [Firefly](../starter/game/session.blood) can seek to a boundary by replaying at most 119 inputs. |
| [Recorded game runs](game-runs.md) | Keep game snapshots, ordered inputs, entity lifetimes, events and original field values across builds. Verify the run before seeking or branching. |
| [Scene transitions](scenes.md) | Prepare a replacement, commit it on a recorded tick and retire the old resources. Carry a player across two levels and back. |
| [Gameplay events](events.md) | [Explain a Firefly tick](../starter/README.md#explain-a-tick-or-find-an-event-offline) and find contacts, pickups, losses and wins without moving either flight. |
| [Field causes](causes.md) | Follow a health loss back to a hit, a visibility query and a firing rule in Studio or JSON. |
| [World checkpoints](../engine/checkpoint.blood) | Copy allocation state and entity data. Compare slots in stable order, independent of packed rows. |
| [Game checkpoints](../starter/README.md#restore-a-flight-in-memory) | Restore Firefly's world, actors, sensors, score and outcome together. Reject an invalid snapshot before changing the game. |
| [Archives](../engine/archive.blood) | Validates and loads a new timeline with explicit memory and replay limits. |
| [Timeline](../engine/timeline.blood) | Records velocity changes, forks runs and finds the first different field in a replay. |
| [Math](../engine/math.blood) | Adds integer vectors and clamps each coordinate at the signed 32-bit limits. |

Keep handles and schedules with the world that created them. Different worlds can issue identical handles. Supply changes in tick order, starting at zero. Within a tick, the last change to an entity wins. Stop before stepping if the batch fails.

The world has two built-in layouts for stationary and moving entities. Serial and parallel steps share one movement function. Parallel steps wait for all workers before returning. A game can add a typed store for each extra component. Fork those stores with the world. World comparisons, checkpoints and archives exclude game-owned stores.

### Find a collision between snapshots

Run `blood run flight.pass.main --release`. Two aircraft are seven units apart at boundary 3. At boundary 4 they have passed each other. Neither snapshot shows a collision.

The [example](../example/pass.blood) checks the whole path during tick 3. The original aircraft overlap. Their contact starts on tick 3 and ends on tick 4. A branch changes the first aircraft's vertical velocity so their corners just touch. That branch reports no contact. The original flight remains available.

Set velocities before scanning and check that the scan succeeded before using the pairs. The sensors report overlaps. Game code decides how to respond. For one actor sliding against static platforms, use [platform motion](../engine/platform.blood).

### Test a one-pixel landing

[Download Ledge lab](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/ledges.html) or [build it from source](movement.md#inspect-the-landing-in-ledge-lab). Open `ledges.html` offline. Change the width from **13 px** to **12 px**. B loses support and misses the second jump. Restore **13 px** and choose **Inspect movement** to see the landing and the jump side by side. Both runners use the same input sequence. Choose **Save map** to [keep B’s terrain](movement.md#save-the-terrain) for another game.

Under **Inspect movement**, choose **Save A** or **Save B** to [keep a runner’s complete recording](movement.md#save-a-runner-for-another-game).

![Two runs in Ledge lab at the first change, boundary 12](ledges.png)

Run `blood run flight.ledges.main --release` to [jump through a ledge](movement.md#jump-through-a-ledge). Compare the same 22 inputs over a gap and with a ledge above it. The example repeats the trial to verify the replay. The runner passes through the ledge from below, lands on it and jumps again. After landing back on the ledge, the runner steps off onto the far floor. The example checks all 23 boundaries and compares each controller update with its trace.

[Try a shorter ledge](movement.md#find-the-smallest-ledge-that-catches-the-runner) with `blood run flight.ledges.main --release -- --json 13 12`. The JSON report shows how a single pixel of overlap at boundary 12 lets the runner jump again. Change 13 to 12 to see what happens when the edges only touch.

[Retry a saved jump](movement.md#retry-a-saved-jump) to find out whether a press came one tick early or late. In [Ledge lab](movement.md#try-the-same-press-with-a-different-rule), choose **13 px**, **Tick 11**, then **Jump rules**. Both runners land together. Only B keeps the press and jumps on tick 12. **Open JSON** checks a saved comparison. **Restore file** brings it back after an edit.

### Inspect a saved jump

[Download Motion](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/motion.html) or [build it from source](movement.md#build-the-inspector). Open `motion.html` offline. At boundary 12 the two runners are in the same place. Only B has one tick of grace left. Step forward to see the jump separate from the fall.

Motion also finds the first tick where the runners made different jump decisions. Choose **Go to tick 12** to see why only B jumped.

![Motion at boundary 13 with the original falling and the trial rising](motion.png)

[Open a recording from your game](movement.md#inspect-a-jump-offline) or save either runner in Ledge lab. Compare two files or change a rule and replay the same inputs. Save the trial separately. [See the controls on a phone](motion-phone.png).

### Repair a missed jump

Run `blood run flight.terrain.main --release`. The runner loses support at boundary 12. The jump at tick 12 comes too late. The [example](../example/terrain.blood) adds one floor tile at column 4, row 2 on a copy of the map and replays the same 20 inputs. The runner jumps and lands. Undo restores the fall. Redo restores the jump. The example checks the position and controller at all 21 boundaries and keeps the original map unchanged.

[Save the fall and try a different jump rule](movement.md#inspect-a-saved-fall-from-the-command-line). The `motion` tool can also reopen a tile movement recording from your game. Inspect one boundary or compare all shared poses. The trial writes to a new file.

[Tile maps](tiles.md) use one grid for [sprite drawing](draw-tiles.md) and collision. A tile can be passable decoration, an invisible wall or a jump-through ledge. A [terrain archive](tile-archive.md) saves the grid. Keep the atlas, game rules and recordings with it to reproduce a run.

For a larger example, run `blood run post.main --release`. In [Windpost](../windpost/README.md), repair the first of eight floating islands. The courier falls at boundary 60 on the original map. With one more grass tile, the same controls deliver the letter and collect six stamps. The command-line tool can generate a map from a seed, paint a cell, compare two routes and [render any recorded boundary](../windpost/README.md#save-a-frame-or-sound).

![Windpost courier jumping from the repaired ledge at boundary 58](windpost.png)

Keep the original map to [try the jump two ticks earlier](../windpost/README.md#change-the-controls). Compare both input files or take control from any running boundary. In the [Blood workshop](../windpost/game/workshop.blood), edits and new recordings change the trial. The original map, recording and poses remain available.

Run `./windpost-player` from the [Linux package](../release/linux.md#windpost) or `blood run postplay.main --release` from source with SDL2. In the [Windpost player](../windpost/player/README.md), press comma to rewind one tick or Z to rewind a second. Press T to take control. Press V to switch between the original and trial, or G to hide the ghost.

### Try a code change without restarting

For Motion and Crossing, [try a full headless rebuild](../rebuild/README.md).
Keep the original process paused and choose whether to keep the new
process. The single-player tool checks history through the selection.
[Paired runners](../rebuild/README.md#resume-two-active-runners) restore
both actors and their pending controls, then compare the future tick by
tick. For a small in-process rule experiment, use the flight example below.

On 64-bit Linux, run `BLOOD_OFFLINE=1 ./reload/run.sh --dev --live` from a trusted source checkout. Press Enter to try a new acceleration rule on a branch of the paused flight. [Edit the rule](../reload/README.md) and press Enter again. The host rebuilds it, reports the first different world boundary and restores the original flight. Enter **q** to resume the original.

This example loads local native code. It supports one synchronous movement rule with a fixed state layout. A crash or hang inside a rule can stop the host.

## Tests and benchmarks

The [release guide](../release/README.md) shows how to build and verify the offline HTML files and the Linux archive from a clean checkout.

```sh
blood check
blood lint
blood test --engine native
blood run crossing.main --release
blood run flight.rewind.main --release
blood run flight.pass.main --release
blood run flight.terrain.main --release
blood build flight.terrain.main --release -o target/motion
python3 -B example/terrain_test.py target/motion
blood run flight.ledges.main --release
blood run post.main --release
BLOOD_NO_VERDICT_CACHE=1 BLOOD_THREADS=4 blood test --engine native --release
BLOOD_THREADS=4 blood run movement.main --release
blood run movement.flight.main --release
blood run movement.sensors.main --release
blood run movement.tiles.main --release
blood run movement.controller.main --release
```

The [benchmark](../bench/main.blood) compares the production step with a serial packed array. Half of 100,000 entities move. It alternates run order and verifies all positions after each pair. It reports the median of ten timed batches of 100 ticks after two warmup batches. Setup, scheduling input and verification are outside the timer.

The [Firefly benchmark](flight-benchmark.md) measures the same 1,200 ticks with simulation alone, recording enabled and one software frame per tick. It reports checkpoint ticks separately and checks both recordings at every boundary. It excludes audio, input polling and display time. To find which tick or draw made one frame slow, [capture a trace](../traces/README.md).

The [sensor benchmark](sensors.md#measure-a-scan) checks ordered results in 14 layouts. It measures the scan separately from movement and game logic. The grid reduces work for separated actors. Overlapping crowds can still produce a pair for every two actors.

The [tile benchmark](tiles.md#measure-a-sweep) compares a grid with a list of solids and ledges. It checks local motion, mixed terrain and movement across an entire row. A short list of solids can be faster for a small level.

The [controller benchmark](movement.md#measure-the-controller) compares a normal tick with a traced tick on three courses. Each uses the same route over five solids, three solids and two ledges, or five solid tiles. It verifies each result and checks allocations and buffer copies after warmup.

[All guides](README.md) · [Play the offline examples](play.md) · [Build your first game](getting-started.md) · [Record and edit a Crossing run](crossing-tour.md)
