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
- **C** starts a manual trial at a playable original boundary. Keep or
  discard it before changing the rule. **[** and **]** rebuild rule trials
  from the original controls. Grace ranges from zero to eight ticks.
- **P** or the yellow button pauses and resumes. Focus loss pauses play.
  Drag the timeline or use **Left**, **Right**, **Home** and **End** to
  inspect. Seeking pauses capture. At the playable end of a manual branch,
  **P** resumes recording. At the end of a saved run or a completed trial,
  **P** replays from the beginning. **L** and **J** use the
  original markers during a trial.
- Drag the scene to orbit above or below the decks. Scroll to zoom.
  Double-click the scene to reset the camera. **Esc** exits.

## Recordings

```sh
./gantry --open original.gtry --save trial.gtry
```

**F5** writes the active run to a new file. The default path is
`gantry.gtry` in the working directory. Choose a fresh path for each
save. A failed write can leave an incomplete file. Existing files are
never overwritten. **F9** opens the latest successful save, otherwise
the startup path or the configured save path. Loading replaces the
original only after validation. Finish any trial first. Files contain
the rule and controls, without the cursor or camera.

## Offscreen checks

```sh
export SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1
out=$(mktemp -d)
./gantry --test "$out/frame" --save "$out/win.gtry"
./gantry --test --open "$out/win.gtry"
./gantry --bench
```

The optional prefix creates five PPM readbacks. Use a fresh prefix.
The test exports the winning four-tick demo when given `--save`.
With `--open` it validates a supplied recording and prints the result
at its reachable end. It also checks exclusive creation, corrupt-file
rollback, SDL events, resize, pause debt, jump edges, branching, replay
and the GL framebuffer. Pointer scaling at 2× is checked arithmetically.

The benchmark seeks to 120-tick boundaries and reads the view 600 times.
It then records the four-tick demo inputs live at 1280×720, with 60 warmup
frames and 1,226 measured frames through delivery. It checks the final
actor view against a replay. Separate rows show ordinary and checkpoint
frames (every 120th resulting boundary). Percentiles use nearest rank. Host thread CPU excludes driver workers. Wall time includes
the tick, scene preparation, drawing, swap and `glFinish`. It excludes
input setup and query readback. The optional GL timer covers scene and
HUD drawing. A software renderer measures work on the CPU. An offscreen swap does not measure physical display latency.
