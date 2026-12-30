# Gantry on Linux

Use the generated `gantry` executable with its matching `yard.so` and
`art.so`. The host uses the Linux x86-64 SDL2 and libGL runtime ABIs.
It needs SDL 2.0.18 or later and an OpenGL 3.3 core context with RGB8
and a 24-bit depth buffer. Start at 1280×720. The minimum window is
920×560. The timeline has its own strip below the game.

## Investigate the jump

1. Start `./gantry`. Press **P** to watch the recorded fall.
2. Press **I** for shapes and the incoming step. **L** selects the last
   supported boundary, 32. Press **Right** once to see the walk-off.
3. Press **J**. Input 36 arrived without support or grace. At boundary 37
   the jump is queued. The actor falls before the buffer can help.
4. Press **]** to try four grace ticks. **F** selects the first different
   state, including counters. **J** shows the same press launching.
   **P** continues the replay. The cyan ghost follows the original while
   both runs have a state at the selected boundary.
5. **Backspace** discards the trial and restores the original selection.
   **K** keeps the trial in place of the original.

The inspector shows support IDs before and after the step, grace and buffer
counts, requested and resolved motion in units (36,000 per metre), velocity
in metres per second and low/high contact IDs on X, Y and Z. Zero means no
contact. The timeline spans reachable boundaries. The demo keeps all 1,286
inputs even when the actor falls at 91.

## Controls

- **R** replaces the original with a live run at the current grace setting.
  **G** replaces it with the three-tick demo. Save first to retain a copy.
- **W/S** move along +X/−X. **A/D** move along −Z/+Z. Hold **Shift** to run.
  Press **Space** to jump. Collect all five cells and reach the exit.
- **C** starts a manual trial at a playable boundary of the original GTRY
  or GSCN recording below tick 36,000. Keep or discard it before changing
  grace, moving a jump or editing a deck. **[** and **]** rebuild rule
  trials from the original controls. Grace ranges from zero to eight ticks.
- **Q** moves the selected jump press one input earlier. **E** moves
  it one input later. Pause and press **I** to inspect a press. The
  [timing trial](README.md#move-a-jump-press) selects the boundary
  after the new press. **F** still selects the first change in state.
  Keep or discard the trial before another edit.
- **H** stops the moving deck under the courier in a new scene trial.
  Pause and press **I** to see when a hold is available. Try the
  [demo at boundary 12](README.md#stop-the-lift-in-the-inspector).
  A grace retry retains the hold. **Backspace** undoes both changes.
- **M** opens the [deck editor](README.md#move-the-landing-deck) on a
  paused original with an input left to play. Use **← →** to select a
  fixed deck. Use **Tab** or **↑ ↓** to select a field. Type a signed
  whole number of centimetres with digits 0–9 and an optional leading
  `+` or `-`. Y points up. Typing replaces the selected field.
  **Backspace** erases a character. A dot, slash or `X` marks invalid
  input. Correct the value before applying the move.
  **Enter** tries the move. **Esc** closes the form without applying it.
- **P** or the yellow button pauses and resumes. Focus loss pauses play.
  Drag the timeline or use **Left**, **Right**, **Home** and **End** to
  inspect. Seeking pauses capture. At the playable end of a manual branch,
  **P** resumes recording. At the end of a saved run or a completed trial,
  **P** replays from the beginning. **L** and **J** use the
  original markers during a trial.
- **Backspace** returns to the paused original. If you started the
  trial while recording, **P** resumes capture with the remaining
  fraction of a tick and queued jump presses intact. Seeking the
  original clears that queue.
- Drag the scene to orbit above or below the decks. Scroll to zoom.
  Double-click the scene to reset the camera. **Esc** cancels a pending
  scene load or edit. Outside the form and pending work it exits.

## Recover the graphics context

Press **F8** to rebuild the OpenGL context on the current SDL window.
Gantry also tries this when its context is no longer current or drawing
fails. It creates fresh scene and HUD resources and draws the current
frame before retiring the old context. A rejected replacement falls back
to the previous context when possible. The Blood player, both recordings,
selected boundary, trial and camera stay in memory.

If neither context works, the host stops advancing the player. It clears
held keys, dragging and deferred keypresses. It keeps accepted jumps
and excludes the wait from elapsed simulation time. Focus loss still
pauses play. The terminal shows the recovery controls. Press **F8** to try again or **Esc** to exit.
Exiting loses unsaved changes.

For an offline Linux check, run
`SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 ./gantry --test`.
The test compares the full RGBA frame, recorded bytes, selected view,
tile data, camera and playback clock across a rejected context, a manual
rebuild, a detached context and a retry. This exercises context changes
on a working driver. It cannot establish recovery from a physical device
reset, a blocked driver call, a lost window or a silent swap failure.

## Recordings

```sh
./gantry --open original.gtry --save trial.gtry
```

**F5** writes the active run to a new file. The default is `gantry.gtry`
for an ordinary run or `gantry.gscn` for a scene in the working directory.
An explicit `--save` path stays the same even if you switch formats.
Choose a fresh path for each save. A failed write can leave an incomplete
file. Existing files are never overwritten. **F9** opens the latest
successful save, otherwise the startup path or the configured save path.
Finish any trial first. Files preserve the rule, inputs and any scene
edits. The cursor and camera stay local.

### Compare two saved runs

Use the [landing example](README.md#move-the-landing-deck) or any two
recordings the player can draw. Start from the directory with the tools.

```sh
./yardcli --record 3 > failed.gtry
./yardcli --edit failed.gtry 32 shift-cm 2 -150 -50 0 > catch.gscn
./gantry --open failed.gtry --compare catch.gscn
```

**A** is the original recording. The camera, jump and support markers,
timeline and step inspector follow **B**. The cyan ghost follows A until
its final boundary. **I** hides or shows both panels.

| Key | First difference | In this example |
| --- | --- | --- |
| **1** | Input index. Seek to the boundary after that input. | All 91 shared inputs match. |
| **2** or **F** | Courier state | The courier lands on deck 2 at 50. |
| **3** | Step trace | The resolved height changes at 50. |
| **4** | Collider | The left edge of deck 2 moves at 33. |

**None** leaves the selection in place. **Unmatched** counts extra
boundaries reached by one run. **Unused** counts controls stored after
a terminal result. Here A falls at 91 with 1,195 unused inputs.
B executes all of them and delivers the cells at 1,286.

**F5** saves B to `gantry.gscn` and **F6** saves A to `gantry-source.gtry`
in this example. The default extensions follow each recording. Supply
`--save` for B and `--save-source` for A to choose new paths. Neither key
overwrites an existing file or changes the path for **F9**.

**Backspace** leaves the comparison and restores A. Editing is available
again. To compare from another point, pause and press **F10**. This reads
the `--compare` file again. **Esc** during preparation cancels the load.
If the second file fails to load, A stays paused at its previous selection.

[Landing](samples/compare-linux.png) · [Missing deck at 920 × 560](samples/compare-min.png)

### Replay and drive an edited scene

```sh
./yardcli --record-scene 12 3 > held.gscn
./gantry --open held.gscn --save delivered.gscn
```

The GSCN label shows the live body count. In this recording the lift
stops moving between boundaries 12 and 13. Press **J** to see the miss
at 37. Press **]** to try four grace ticks. **F** shows the first change
at 33. The original falls at 92. The trial reaches delivery at 1,286.
Press **K** to keep it and **F5** to save it.

The player accepts [scene removals and held decks](SCENE.md#player-session).
To drive the original yourself, open `held.gscn` again. Select boundary 12
and press **C**. The lift stops just before your first input, even if you
hold no keys. Later edits run just before their scheduled inputs. If an
input fails, the player pauses at the last accepted boundary and clears
queued jumps. Press **P** to try again.

**Backspace** restores the untouched recording at the boundary where you
took control. **K** makes the path you drove the new paused original.
It drops all unreached edits. For example, pause before input 12 and keep
the trial to leave the lift moving. **F5** saves the entire driven path
even when rewound. Saving omits pending edits from the file but keeps
them available if you resume the trial. Use **R** or **G** to return to
GTRY after keeping or discarding the trial.

During a scene load or edit, the player pauses the previous selection.
It processes up to 480 controls per update and shows the
[completed count](samples/native-progress.png).
**Esc** cancels. A cancelled or rejected build leaves the selection intact.
Cancelling the initial `--open` returns to the demo. An invalid `--open`
file at startup exits with an error.

## Offscreen checks

```sh
unset DISPLAY
export SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1
out=$(mktemp -d)
./gantry --test "$out/frame" --save "$out/win.gtry"
./gantry --test --open "$out/win.gtry"
./yardcli --record-scene 12 3 > "$out/held.gscn"
./gantry --test-scene "$out/scene" --open "$out/held.gscn" --save "$out/kept.gscn"
./yardcli --retry "$out/held.gscn" 4 > "$out/expected.gscn"
cmp "$out/kept.gscn" "$out/expected.gscn"
./gantry --test-pair "$out/pair" --open "$out/win.gtry" --compare "$out/held.gscn" \
    --save-source "$out/copy.gtry" --save "$out/copy.gscn"
cmp "$out/copy.gtry" "$out/win.gtry"
cmp "$out/copy.gscn" "$out/held.gscn"
./gantry --bench
```

Each test accepts an optional prefix for PPM readbacks. Use a fresh prefix.
`--test` exports the winning four-tick demo when given `--save`.
With `--open` it validates a supplied GTRY or GSCN recording and prints the result
at its reachable end. It also checks exclusive creation, corrupt-file
rollback, SDL events, resize, pause debt, jump edges, branching, replay
and the GL framebuffer. Pointer scaling at 2× is checked arithmetically.

`--test-scene` uses the held lift above and exports the kept four-tick
trial. It checks bounded updates, cancellation, replay, ghost visibility,
discard and reopen. It also drives through the hold, checks a refused
step and resumes recording after a seek. The captures include the held
deck, manual trial (`scene-drive`), progress, launch, ghost and minimum-size
window.

`--test-pair` exercises comparison controls, both exclusive saves,
cancellation, return to a paused recorder and the minimum window size.
Add `--reject PATH` to check recovery from a malformed or unplayable file.
The full check also compares the reported fields with `yardcli --explain`.

The benchmark seeks to 120-tick boundaries and reads the view 600 times.
It then records the four-tick demo inputs live at 1280×720, with 60 warmup
frames and 1,226 measured frames through delivery. It checks the final
actor view against a replay. Separate rows show ordinary and checkpoint
frames (every 120th resulting boundary). Percentiles use nearest rank. Host thread CPU excludes driver workers. Wall time includes
the tick, scene preparation, drawing, swap and `glFinish`. It excludes
input setup and query readback. The optional GL timer covers scene and
HUD drawing. A software renderer measures work on the CPU. An offscreen swap does not measure physical display latency.
