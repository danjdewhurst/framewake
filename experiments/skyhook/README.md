# Skyhook

Ride a lift, run along X and turn towards a docking beacon on Z.
The jump is one tick late. Try the same 360 controls with one more
tick of jump grace, move the lift or press jump one tick earlier.

This headless 3D game uses the [character controller](../../controller3d/README.md),
the [collision stage](../../stage3d/README.md)
and [Framewake replay](../../engine/replay.blood) directly. The level,
controls and eight-tick docking rule live in [game.blood](game.blood).
There is no Gantry dependency.

## Try the jump

Run these commands from the repository root with Blood 0.0.25 and Bash.
Use a fresh output directory. The resulting native executable needs
neither Blood nor a display.

```sh
bash experiments/skyhook/run.sh --build skyhook-bin
./skyhook-bin/skyhook
./skyhook-bin/skyhook 265 4 262
./skyhook-bin/skyhook 265 4 347
./skyhook-bin/skyhook 264 3 265
```

The three numbers select the jump input (0–359), trial grace (0–8)
and boundary to inspect. The default is `265 4 266`. The original always
gets three grace ticks. Both runs use the same press. Each invocation
builds a fresh pair in memory and discards the trial after reporting.

- Input 261 walks off lift 11. At boundary 262 the actor has three
  grace ticks left in the original and four in the trial.
- Input 265 arrives after the original counter expires. At boundary 266
  the press is buffered for three ticks. The trial has launched. This is
  the first position difference.
- The original falls at 304. At 347 only the trial has a result. The
  rider has been stationary inside the beacon for four ticks on pad 22.
  At 351 the eighth tick completes docking.
- Change the press to 264 with three ticks of grace. Both runs dock.

Boundary zero is the initial state. A boundary's incoming step describes
the preceding input. Positions give the lower corner of the actor's box
in units of 1/36,000 metre. A zero support or ground ID means there was
no contact at the start or end of the step respectively.

## Change the game

`Game.step` advances a live game from a typed controller input. Each
successful step advances the stage once and updates the docking counter.
`Flight.record` takes your own input sequence of up to 360 steps and
validates the entire plan, including inputs after a fall.

Keep one `Runs` counter for the session. `Flight.seek` restores a
120-tick checkpoint into scratch storage, then runs the remaining
inputs through the same step function. A failed seek leaves the
selection intact. `Flight.retry` rebuilds the flight under the new
rule from the start, even if the original is paused in the air.
Keep the original and drop the trial to discard an experiment.

## Move the lift

Try a level change with the original late press and three ticks of grace.
Use the executable from [Try the jump](#try-the-jump).

```sh
./skyhook-bin/skyhook --shift-lift 261 5 266
./skyhook-bin/skyhook --shift-lift 261 3 262
./skyhook-bin/skyhook --shift-lift 260 4 351
```

The arguments select the input before which to move the lift (0–303),
the X offset in signed whole centimetres and the boundary to inspect.
Move right with a positive number or left with a minus sign. The command
rejects zero, a leading plus sign, a move outside the grid or a new
overlap with the rider. It discards the trial after each comparison.

Five centimetres is enough to catch the jump. A three-centimetre edit
leaves the rider's entire flight unchanged. In the last command
the lift moves one input earlier. The lift first differs at boundary
261, the rider at 262. Only the trial reaches 351.

In Blood, record `route(265)` with `Flight.record` and seek to boundary 261.
Call `flight.shift_lift(mut ids, controller3d.V3 { x: 1800 })` to create
a trial. The five-centimetre shift happens before input 261. Only the
lift moves. All 360 planned controls stay the same.

The original leaves the lift on input 261 and falls at boundary 304.
The trial leaves on input 262, accepts the jump on input 265 and docks
at boundary 351. At the edge, 1,200 units still miss. With 1,201 units,
the rider overlaps the lift by one grid unit and catches the jump.

The offset replaces the edit at the selected input. Zero removes it.
Other edits stay with their inputs during seeks and rule retries.
A repeated value, a terminal selection, an invalid step or an edit
that the new flight cannot reach returns `.None`. Drop the trial to
undo it. The original flight stays at the selected boundary.

For a live step use `Game.step_with_lift`. Inspect the current platform
with `Game.lift_bounds`. The [collision stage](../../stage3d/README.md#reposition-a-body-before-an-input)
applies the offset and the tick together.

## Verify offline

`bash experiments/skyhook/run.sh --check` needs Blood 0.0.25, Bash,
`wasm-ld`, Chrome, uv and a cached Python Playwright package. It
checks the terminal commands and runs native development, release
and guarded release tests. A test-only export compares 128 words per
boundary across Linux and offline Chrome for the original, the extra
grace tick and the five-centimetre lift shift. It covers the actor,
incoming controller trace, game progress and all three boxes.
Playback from spawn must match restoring every boundary backwards.
The comparison rows are temporary test data.
