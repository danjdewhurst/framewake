# Skyhook

Ride a lift, run along X and turn towards a docking beacon on Z.
The jump is one tick late. Try the same 360 controls with one more
tick of jump grace, move the lift or press jump one tick earlier.

To play with keys or touch and inspect the recording visually, build the
[Linux or browser player](../skyview/README.md). It uses the same session
and timed player as the headless game.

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

## Record and inspect a session

[Session](session.blood) is a Blood interface. A host can draw or inspect a
selection without owning any gameplay rules. For example, add this test to a
package that depends on `skyhook` and `controller3d`.

```blood
test "move the lift from a paused fall" {
    let plan = skyhook.route(265)
    let .Some(s) = skyhook.Session.new(plan.view_of(), 3) else { assert false }
    let rev = s.revision()
    assert s.seek(rev, 304)
    let .Some(fall) = s.moment() else { assert false }
    assert s.shift_lift(fall.revision, 261, controller3d.V3 { x: 1800 })
    let .Some(before) = s.moment() else { assert false }
    assert before.boundary == 261 && s.advance(before.revision)
    let .Some(after) = s.moment() else { assert false }
    let .Some(step) = after.incoming else { assert false }
    assert step.index == 261 && !step.trace.walked_off
    assert s.discard(after.revision)
    let .Some(back) = s.moment() else { assert false }
    assert back.boundary == 304 && back.actor == fall.actor && !back.trial
}
```

Use the latest revision from the same session. Each successful operation
advances it, even when returning to a previously selected boundary. A stale
revision, invalid input or failed edit returns false and keeps the current
selection. An edit cannot replace a trial. Discard the trial first.

- `Session.new` starts at boundary zero. `advance` replays the next recorded
  input. `seek` selects any boundary through `end`. At boundary *b*, the
  incoming trace describes input *b − 1*. At zero there is no incoming trace.
  The lift's delta describes its next scheduled movement.
- `Session.live(3)` reserves storage for 360 inputs and four checkpoints.
  Call `play` once per tick with a validated input. It can extend only the
  original live recording at its tip. Seeking into its history disables new
  input until you return to the tip.
- `control(i)` returns a planned input. Its shift is zero for an ordinary
  executed step, absent for an unused input. Outside the plan the whole
  lookup returns `.None`. A live recording has no unused tail.
- `shift_lift` creates a complete retry and selects the boundary just before
  the edited input. `retry` applies a different grace rule from boundary zero.
  Each can allocate a new flight. Both leave the original paused in place.
  `discard` restores that exact selection and its controls.
- `compare(revision, .Grace(4))` or
  `compare(revision, .Lift(261, controller3d.V3 { x: 1800 }))` opens the
  trial at the current boundary. If the new flight ends earlier, it selects
  the trial's last boundary. A failed edit or seek leaves the original
  selected. Use `outcome()` for the last recorded status. At boundary 266
  the rider is still flying even though the original ends in a fall.
  A live recording can run out of input while the rider is still flying.

## Drive a player from a clock

Use `Player` to run a session at normal or quarter speed. Feed it elapsed
nanoseconds up to each input change before sending that change. Call
`elapse` again before drawing. The number of calls does not set the tick
rate. For example, the following test rides the lift and starts moving.

```blood
test "ride the lift and step to the edge" {
    let .Some(s) = skyhook.Session.live(3) else { assert false }
    let p = skyhook.Player.new(move s)
    let start = p.session().revision()
    assert p.send(start, .Run)
    assert p.elapse(4000000000) == (skyhook.Batch { ticks: 240 })
    let top = p.session().revision()
    assert p.send(top, .Steer(controller3d.Input { x: 1 }))
    assert p.elapse(400000000) == (skyhook.Batch { ticks: 24 })
    let rev = p.session().revision()
    assert p.send(rev, .Pause)
    let .Some(edge) = p.session().events().departure else { assert false }
    assert edge.input == 261 && edge.platform == 11
    assert p.send(rev, .Seek(edge.input+1))
}
```

- `Run` starts recorded playback when there is a future. Playback stops
  at the recorded end, even on a long frame. Send `Run` again to extend
  a writable live recording. A trial can only replay its own controls.
- `Steer` holds the X and Z axes until changed. Send `jump: true` on
  a press. Multiple presses before one tick coalesce. Direction changes
  keep the pending press. `Pause` clears all input and keeps partial time.
  Send it on focus loss. `Slow(true)` schedules 15 ticks per second.
  `Clock.advance_hz` keeps the same fractional tick across speed changes.
  The movement rules still use the same fixed step.
- Pause before `Step`, `Seek`, `Retry`, `Shift`, `Compare` or `Discard`. A step
  consumes one recorded input or applies the current live controls.
  Each successful operation starts a fresh timing interval. A rejected
  command leaves the player unchanged. The session revision tracks
  changes to the recording or selection. It stays the same for controls
  and time that do not move the session.
- `Batch.ticks` counts completed steps. If a tick fails, the player stops
  on the last committed boundary and sets `refused`. No later ticks run.
- `events()` on a flight or session returns the first walk-off, press,
  launch and pad contact across executed inputs. These indices do not
  move with the cursor. They can lie ahead of it on a recorded flight.
  Seek to the index to inspect the scene before that input. Add one
  to see the resulting trace. A press need not cause a launch.

## Verify offline

`bash experiments/skyhook/run.sh --check` needs Blood 0.0.25, Bash,
`wasm-ld`, Chrome, uv and a cached Python Playwright package. It
checks the terminal commands and runs native development, release
and guarded release tests. A test-only export compares 128 words per
boundary across Linux and offline Chrome for the original, the extra
grace tick and the five-centimetre lift shift. It covers the actor,
incoming controller trace, game progress and all three boxes.
Playback from spawn must match restoring every boundary backwards.
Each selection is checked against a separate player. The forward pass
uses elapsed time. The reverse pass seeks to each boundary and tries the
grace edit from the original miss. Both edits must restore the original.
The comparison rows are temporary test data.
