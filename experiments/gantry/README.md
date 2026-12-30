# Gantry

A courier walks off a descending freight lift. The jump button arrives one
tick too late. Can you change the movement rule, try the same jump again
and get back to the exact run you started with?

![A trial clears the gap while the original courier falls in cyan](samples/trial.png)

This is an [isolated engine experiment](https://github.com/danjdewhurst/framewake/issues/80).
It uses the [Blood controller](../../controller3d/), the engine's fixed-interval
history and a [generated scene](../gantryart/). The editable course shares
the [collision stage](../../stage3d/README.md) with [Skyhook](../skyhook/README.md).
Gantry owns the shuttle paths, cell collection, vents and exit rules.
The stage owns collision boxes, live handles, actor movement and checkpoints.
The Linux and web players
use the same Blood simulation, recording reader and geometry generator.
Both players can [move the landing deck](#move-the-landing-deck),
[replay an edited course](#inspect-a-stopped-lift)
and [take control at a chosen step](#drive-the-courier).
In the terminal you can
[edit a recording and find the first difference](headless/README.md#edit-a-recording-and-compare-runs)
with the same movement rules. To compare results after changing the code,
[save the old observations](OBSERVATIONS.md) before the change.
You can [replay the captured route](OBSERVATIONS.md#replay-after-a-rebuild)
on the new build even if the original recording is gone.
Gantry needs no external art, model,
server or rigid-body solver.

The optional [freightview](freightview/package.blood) package presents a live
game session in the [shared 3D viewer](../lookout/README.md#use-the-game-interfaces).
It supports both camera projections and object picking.

## Build and run

To investigate a jump in a terminal, use the
[Linux CLI preview](https://github.com/danjdewhurst/framewake/releases/tag/gantry-cli-v0.8.0)
or the [headless build](headless/README.md). Both skip SDL, OpenGL
and WebAssembly. Both can
[move a recorded press](headless/README.md#move-a-jump-press),
[move a deck](headless/README.md#move-a-landing-deck) and drive the
courier from a chosen boundary. Use
[`yardcli --explain`](headless/README.md#explain-two-recordings)
to find the first input, courier, trace and collider differences.

On Linux x86-64, use Blood 0.0.25, Clang, a C11 compiler, LLVM's
`wasm-ld`, GNU coreutils, Bash and the SDL2 and libGL runtimes.
Use SDL 2.0.18 or later in the 2.x series. Run from the repository root.
Choose a new output directory. The script builds inside a temporary
workspace under `$HOME/.cache` and leaves the 2D workspace alone.
Blood packs both the game and the display test without Python. The
separate report tools and the full `--check` suite still use Python.

```sh
bash experiments/gantry/build.sh ./gantry-out
./gantry-out/yardcli
./gantry-out/gantry
```

- **Web**. Open `gantry-out/gantry.html` directly in a browser with
  WebGL2 and WebAssembly. That single file contains both modules and
  the shaders. Copy it anywhere and use it offline.
- **Linux**. Keep `gantry`, `art.so` and `yard.so` together. Use a
  desktop with OpenGL 3.3 core or later. See the [controls](NATIVE.md).
- **Terminal**. Run `yardcli` alone, without a display. See the
  [record, retry and inspect commands](headless/README.md).

To measure playback on your own display, build the probes separately.
Use a new directory.

```sh
bash experiments/gantry/build.sh --display-test ./display-out
```

Open `display-out/display.html` or follow the
[Linux and browser test guide](bench/DISPLAY.md). The probes verify
every tick of the same delivery and report missing GPU samples.
The [Linux soak](bench/DISPLAY.md#repeated-1080p-playback) repeats the
delivery for up to eight requested hours and tracks memory and stalls.
They measure the host and graphics API. Measuring when an image reaches
the panel requires external equipment.

![The display test verified all 1,286 ticks and marked missing GPU time as unknown](samples/display.png)

[Narrow window after the same delivery](samples/display-phone.png)

## Investigate the missed jump

1. Press **P** to watch the original. The courier falls at boundary 91.
   On Linux enable **I**. Press **J** in either player or select
   **Inspect jump** on the web. Input 36 leads into
   boundary 37. The jump has no support or remaining grace. The game
   buffers the press for three ticks, but the courier never lands.
2. Press **L** to return to boundary 32. This is the last supported start
   of a tick before the press. Select **Orbit under the lift** on the web,
   or drag up across the Linux view. Scroll to zoom. Camera movement does
   not advance the clock.
3. Step right to 33. The courier has left deck 1. Press **J** and increase
   grace once with **]**. The trial now accepts input 36. Its vertical
   velocity changes from −1 to +5.8 m/s.
4. Press **F**. The first difference is at 33, before the jump
   press. The grace counters start at three and four. Press **J** again,
   then **P**. The cyan ghost lasts through boundary 91. The trial
   collects five cells and reaches the exit at 1,286.
5. Save the trial. **Backspace** or **Discard** restores the original and
   its selected boundary. **K** or **Keep trial** replaces the original.
   Keep an external copy before committing a change you may want to undo.

[Under the lift](samples/lift.png) · [Linux trial](samples/linux.png) ·
[Phone inspector](samples/phone.png)

Each tick has one input. Both [the fall](samples/fall.gtry) and
[the winning trial](samples/win.gtry) store the same 1,286 controls.
The original demo contains a preplanned route beyond the fall. A live
run ends at failure and cannot supply those later inputs. A grace edit
reuses the controls and any deck edit in the trial. The first-change marker
compares simulation states, including counters, and can also identify a
boundary reached on one side only. See [recording semantics](TAPE.md).

## Move a jump press

Keep grace at three ticks. Use the demo or open [the held lift](samples/held.gscn).
On Linux press **I** to show the inspector. Press **J** in either player.

1. At boundary 37 the inspector shows the rejected press from input 36.
   Select **Earlier** or press **Q**. The trial moves that press to input
   35 and pauses at boundary 36. The courier uses its last tick of grace.
   All other buttons, course edits and unused inputs stay the same.
2. Press **F** for the first change in courier state. Here it is 36.
   **J** still points to the original miss at 37. **End** shows all five
   cells delivered at 1,286. The original ghost stops at 91 on the demo
   or 92 on the held lift.
3. **Save** or **F5** writes the trial. **Discard** or **Backspace** returns
   to the original miss. Open the saved file and seek to 36. It is now
   the source. Select **Later** or press **E** to put the press back.

[Earlier press on the held lift](samples/earlier.png) ·
[Linux timing trial](samples/earlier-linux.png) ·
[Try the same change in the terminal](headless/README.md#move-a-jump-press)

You can move a press once in an existing grace or deck trial. The first
change can then precede the jump. For example, a hold at 12 changes the
courier at 13. Discard undoes the whole trial and returns to 12. Keep
accepts all changes. Decide before making another edit.

Select an actual press in a paused recording. The control needs an
adjacent recorded input without a press. A manual branch must be kept
or discarded first. A rejected or cancelled replay leaves the selection
and both histories intact.

## Stop the lift in the inspector

1. Start from the three-tick demo without an active trial. Pause at
   boundary 12. Press **I** to inspect it.
2. Choose **Hold deck 1** on the web or press **H** in either player.
   The trial stops the lift at its current height before input 12.
   Save now to get the same [scene](samples/held.gscn) as the terminal edit.
3. Press **F**. At boundary 13 the original courier has moved down
   with the lift. The trial courier is still at the old height.
   Stopping the lift delays the fall from 91 to 92.
4. Press **J**, then **]**. This keeps the lift stopped and lets the
   courier deliver all five cells. The first change remains at 13
   because the comparison still uses the original moving lift.
5. **Discard** undoes both changes and restores the demo at 12.
   **Keep trial** replaces the demo with a scene. Save the original
   separately if you need to return to it after keeping the trial.

[Phone controls](samples/hold-phone.png) · [Linux controls](samples/hold-linux.png) ·
[The first change](samples/hold-trial.png)

Hold needs a moving deck under the courier and a recorded input to
replay. A scheduled edit to that deck at the same input blocks the hold.
You can also start from a [compatible scene](SCENE.md#player-session).

## Inspect a stopped lift

Save your current run before opening another one. Use the
[held lift](samples/held.gscn) or make it with the terminal tool.
Choose a new file name to avoid overwriting a recording.

```sh
./gantry-out/yardcli --record-scene 12 3 > held.gscn
./gantry-out/gantry --open held.gscn
```

On the web choose **Open** and select the same file. Both players
show 23 bodies. Step from boundary 12 to 13. Deck 1 stays at its
previous height. **J** still shows a rejected jump at 37, but the
courier now falls at 92. Press **]** to give the jump one more tick
of grace. **F** selects 33, the first difference in courier state.
The ghost ends at 92. The trial delivers all five cells at 1,286.
**Discard** returns to the original miss at 37.

The players can open, retry and save [scene recordings](SCENE.md#player-session)
with removed bodies, stopped lifts or translated fixed decks. Use **Esc** or the web
**Cancel** button to abandon a long load or edit. The previous run
stays paused. To drive a trial yourself, keep it first or open its saved file.
Use **New run** to start on the standard course.

[Web inspector](samples/scene-open.png) · [Phone](samples/scene-phone.png) ·
[Linux inspector](samples/scene-linux.png) ·
[Web trial](samples/web-trial.png) · [Linux trial](samples/scene-trial.png) ·
[Web controls](samples/guide.png)

## Move the landing deck

Keep all 1,286 inputs and three ticks of grace. Try a shorter gap.

1. Load the demo. Choose **Last support 32** or press **L**. If the
   inspector is closed, open **Inspect** with **I**.
2. Choose **Move deck** or press **M**. Use deck 2 and the suggested
   offsets of −150 cm in X, −50 cm in Y and 0 in Z. On a phone tap
   **±** to change a sign. On Linux [use the keyboard](NATIVE.md#controls).
3. Choose **Try move** or press **Enter** on Linux. **J** still shows
   a rejected jump at 37. Choose **First change** or press **F** to
   see where the courier first moves differently. At 50 the courier
   lands on the green deck. Its upward normal appears in orange.
4. **Discard** returns to 32. **Keep trial** makes the edited route
   your working scene. **Save** writes the whole trial as GSCN, even
   before you keep it. The cyan ghost follows the old route through 91.

A move affects only the fixed deck you select. The cells, vents and
exit stay in place. The move applies after any earlier edits for this
input. A later recorded replacement still uses its own position.
The player rejects a move that would place a solid inside the courier
or prevent a later edit from running. The source stays paused.

[Phone inspector](samples/deck-phone.png) · [Move a deck](samples/deck-form.png) ·
[Linux form](samples/deck-linux.png) · [Compare the landing](samples/deck-trial.png)

To make the same trial from a terminal, use the current source build
and choose new file names.

```sh
./gantry-out/yardcli --record 3 > failed.gtry
./gantry-out/yardcli --edit failed.gtry 32 shift-cm 2 -150 -50 0 > catch.gscn
./gantry-out/gantry --open catch.gscn
```

On the web choose **Open** and select `catch.gscn`. The new landing
lets the courier collect every cell and reach the exit at 1,286.
The [terminal comparison](headless/README.md#explain-two-recordings)
shows which bounds changed and how two different control sequences
can lead to the same landing.

[Before at 50](samples/landing-before.png) · [After at 50](samples/landing-after.png)

## Compare two recordings

Use the browser steps below or [open both recordings on Linux](NATIVE.md#compare-two-saved-runs).

1. Start with the demo or open `failed.gtry` from the
   [landing example](#move-the-landing-deck). Choose **Jump 37**.
2. Choose **Compare ⇄** and select `catch.gscn`. The original is A.
   The scene, inspector, jump and support markers now follow B. The cyan ghost follows
   A through boundary 91. Drag the timeline or play to see B continue alone.
3. Select **Collider 2** or press **4**. At boundary 33 the deck's
   left edge moves from 194400 to 140400 units. Press **2** or **F** for
   the first courier change at 50. Press **3** for the first trace change.
   Both point to the landing. The inputs match through the last shared step.
4. **Save A** and **Save B** download the original files separately.
   Choose **Back to A** or press **Backspace** to return to 37 and edit
   again. Cancelling a long comparison also leaves A in place.

Both files can be GTRY or [drawable GSCN](SCENE.md#player-session).
Comparing replays both recordings on this build. If an input differs,
press **1** to see the boundary it produced. Input 35 leads to boundary
36. The row shows the differing [button values](TAPE.md#gtry-version-1)
in A → B order and the number of inputs that changed. **Matched** covers
only the shared interval. Unused inputs come after a terminal result.
They are saved, but are never replayed.

[Desktop](samples/compare-start.png) · [Phone](samples/compare-small.png) ·
[Changed landing](samples/compare-landing.png) · [Changed input](samples/compare-input.png)

## Drive the courier

Start a fresh recording with **R** or **New run**. Use **W A S D**,
**Shift** to run and **Space** to jump. Movement follows the
[course axes](COURSE.md) even when you orbit. On a touch device, drag
the stick, tap **Run** to toggle sprint and press **Jump**. Avoid the
red vents. Find all five gold cells to power the exit.

Pause with **P**, step with **← →**, drag the timeline or use **Home**
and **End**. **I** opens the step inspector. At a playable boundary
before 36,000 in a GTRY or GSCN original, **C** or **Take control**
copies the route up to that boundary and starts recording immediately.
A shorter run can agree everywhere the two histories overlap.
On the web, **F** then explains which boundary is missing beyond the end.
Resume from the end of the branch to add more controls. Keep or discard
the branch before changing grace or moving a jump.

If you pause a live run and try a change, **Discard** restores the
original boundary and the time already owed to that run. Press **P**
to resume. A jump queued before the pause still runs at the same input.
Playing or seeking the trial uses its own clock. Seeking the original
starts a new clock at the selected boundary.

Try the [held lift](samples/held.gscn). Select boundary 12 and take
control. The lift [stops just before your first input](samples/scene-drive.png).
Pause, step back
to 12 and step forward to 13 to inspect the change. **Discard** returns
to 12 on the untouched source. To try a different landing, take control
at 35 and jump while moving forward. The ghost follows the source
through its fall at 92. You can keep driving after it disappears.

**Keep trial** makes the entire driven path the new original, even
when rewound. It drops all scheduled edits you have yet to reach.
For example, if you keep the scene before driving input 12, the lift
will keep moving next time. Saving a trial writes the same path and
edits as Keep. You can still resume the trial with its pending edits
until you keep or discard it. The
[terminal example](headless/README.md#drive-from-a-boundary) uses
the same controls one byte at a time.

**G** brings back the sample. Save first because a new run, a successful open or reloading
the sample replaces the current original.

On the web use **Save** and **Open**. On Linux use **F5** and **F9**
with the [configured file paths](NATIVE.md#recordings). The active run
is saved, including the trial if one exists. Files reopen at spawn. A
failed open leaves the previous recording and selection intact.

## Verify

Use Node.js, Chrome, uv and a cached Playwright Python package in addition
to the build prerequisites. The Linux graphics checks require SDL's
offscreen driver and software OpenGL. The game itself has no test-tool
dependencies. From the root, run each command separately.

```sh
bash experiments/gantry/build.sh --check
bash experiments/gantry/build.sh --bench
bash experiments/gantry/build.sh --intervals
```

The checks need Python 3.10 or later. They rebuild from local files and
compare a saved history with a second executable that changes the jump
speed and a deck. They also exercise file interchange,
[edited scene replay](SCENE.md) on Linux and WebAssembly, failed
edits, a real WebGL context loss when supported, touch input,
timing and replay across presentation rates. The Linux and Chrome tests
run the display probes on software drivers. They
also compare the [same course](../gantryart/README.md#place-the-course)
near both grid limits with the view at the origin. The [measurements and
limitations](bench/README.md) distinguish simulation costs from renderer
and readback time. The [interval test](bench/README.md#checkpoint-spacing-in-a-changing-scene)
compares four checkpoint spacings through 256 lift replacements.
These experiments do not establish a physical GPU
requirement or a production frame rate.

## Check playback without a display

Run `bash experiments/gantry/build.sh --regression` from the repository
root with Blood 0.0.25, Clang, wasm-ld, Node and Python 3.10 or later.
This is a separate CI job. It runs native tests in both build modes and
checks the complete v1 observation files for the stopped lift against
commit 263abf9. The fall ends at 92 and the delivery at 1,286. A digest
failure needs investigation before changing a baseline. Use the
[observation tools](headless/README.md#save-a-changed-scene) with the
old build to locate the first difference.

The Wasm test reuses one session for six deliveries. It checks the
courier and tile views at every boundary against the same build, including
catch-up after a half-second stall at 30, 60 and 144 Hz. Set
`GANTRY_RUNS=1344` for just over eight hours of simulated playback.
This accelerated check excludes rendering, real-time memory stability
and input latency. Measure a device separately with the
[display probe](bench/DISPLAY.md).
