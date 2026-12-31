# Explain a movement tick

A jump press and a jump are different events. The press can arrive too
late, wait in a buffer or make the character jump on this tick. To see
which happened, inspect the input and the two boundaries around the tick.

In [Crossing](recordings.md#explain-a-movement-tick), compare tick 29
with and without jump grace. In [Windpost](../windpost/route.md), change
grace from three ticks to five and compare tick 51. Both examples keep
the original recording.

| Observation | What to check |
| --- | --- |
| The character leaves a ledge | `walked_off` is true. Read `after.grace` for the extra ticks available. |
| The character lands | `landed` is true. Both boundaries can be grounded when the character steps down to a lower floor in one tick. |
| Jump was pressed, but the character fell | Check `(input & 4) != 0`, then `support`. An unsupported press can start a buffer. |
| The character jumps with no new press | `jump` is `buffer`. A previous press survived until a supported tick. |
| The character hardly moves after a jump | Compare `requested.y` with `resolved.y` and check `after.ceiling`. Negative Y is up. |
| A wall flag is set with full X movement | Contact at the final position does not imply a clipped move. Compare the X displacements. |

## Trace one controller

Call [`Controller.trace`](../engine/controller.blood) for a list of solids
or `Controller.trace_tiles` for a tile map. Supply the same position,
size, terrain, rules and buttons as for `resolve` or `resolve_tiles`.
Both paths use the same movement and collision code. Neither commits a
world step. A failed request returns `None`.

The trace describes support at the **start** of the tick. Moving onto a
platform does not retroactively accept a jump. A buffered press can fire
on the next tick. A new press takes priority if both exist.

```blood
namespace demo

test "a press on the last grace tick" {
    let size = framewake.Vec2 { x: 1, y: 1 }
    let at = framewake.Vec2 {}
    let floor = framewake.Solid { position: framewake.Vec2 { y: 1 }, size }
    let rules = framewake.Movement { speed: 1, gravity: 1, jump_speed: 3, grace: 1 }
    let .Some(c) = framewake.Controller.start(at, size, [floor]) else { assert false; return }
    let right = framewake.Buttons { right: true }
    let .Some(off) = c.trace(at, size, [floor], rules, right) else { assert false; return }
    assert off.walked_off && off.next.grace == 1
    let air = at.plus(off.next.motion.velocity)
    let press = framewake.Buttons { jump: true }
    let .Some(up) = off.next.trace(air, size, [floor], rules, press) else { assert false; return }
    assert up.support == .Grace && up.jump == .Press && up.next.motion.velocity.y == -3
}
```

## Compare two runs on a tile map

Use [`MovementRun`](../engine/movement_run.blood) for an offline
experiment with one body. Pass the starting position, size, rules and
buttons for each tick. Change a rule or fork the map for B. Both runs
start at rest and sample ground contact on their own terrain.

```blood
let .Some(a) = framewake.MovementRun.record(map, start, size, rules, inputs)
    else { return 1 }
let trial = framewake.Movement { grace: 1, ..rules }
let .Some(b) = framewake.MovementRun.record(map, start, size, trial, a.inputs())
    else { return 1 }
let report = a.compare(b)
if report.differences is .Some(diff) {
    let left = a.poses()[diff.first]
    let right = b.poses()[diff.first]
    assert left.difference(right) == .Some(diff.field)
}
```

Each run owns the input samples, poses and movement traces. Changing
the caller’s map or controls leaves the recorded steps intact. To
repeat it later, also keep the map, body size and rules or save a
[movement recording](#keep-a-tile-movement-recording).

- `record` accepts 0 to 36,000 ticks. It rejects a larger tape, an
  invalid body, a spawn inside a solid or invalid movement settings.
  Even an empty run has a spawn pose.
- `inputs()[i]` and `traces()[i]` take the body from `poses()[i]` to
  `poses()[i+1]`. The last pose has no outgoing tick.
- `compare` checks every shared boundary, including the spawn. The first
  difference uses position X and Y first, then velocity X and Y,
  ground, ceiling, wall, jump, grace and pending jump. The
  [report](compare.md) counts differing boundaries and unmatched tails
  separately. Run equality also checks the inputs and traces.
- `a.compare_jumps(b)` checks accepted jumps in the two sets of traces.
  If `first_difference` contains a value, read its `tick`, `a` and `b`.
  Each source is `JumpSource.None`, `.Press` or `.Buffer`. Use
  `compared_ticks` to distinguish no shared play from a shared match.
  Reopened recordings use the current build to reconstruct traces.
- A matching final position can hide an earlier difference. In the
  [terrain example](../example/terrain.blood), the game undoes the stroke
  and compares the entire restored run before applying the edit again.

## Follow a jump press

Use [`run.jump_attempt(tick)`](../engine/jumps.blood) on a `MovementRun`
or a [Windpost run](../windpost/game/explain.blood). It returns `None`
for an unplayed tick or a tick with no new press. The query reads the
recorded controllers and inputs without stepping the game or allocating
a second run. Use `attempt.report()` to format the result as JSON.

Start at the selected press. The support value describes the start of
that tick. `walked_off_tick` is the step that left the ground without
jumping during this airborne interval. A run that starts in the air has
no recorded departure. `first_unsupported_tick` is the first tick in this
interval with neither ground nor grace, up to and including the press.
When support still exists at the press, this field is absent (`null`).

| Resolution | What the recording establishes |
| --- | --- |
| `Accepted` | The controller used this press immediately or consumed it from the buffer. The resolved tick is the launch. |
| `Replaced` | A new press took priority at the resolved tick. Inspect that press separately. |
| `Expired` | Buffer time ran out at the end of the resolved tick. With zero buffering this can be the press itself. |
| `Pending` | The final pose still has the press queued. Its eventual result is unknown. |

An accepted jump reports the first landing **boundary** after launch.
Landing before a buffered launch does not count. A blocked jump can
stay grounded. If the flight is still airborne when play ends, the
landing is unknown. JSON uses `press` and `buffer` for accepted sources,
`expired` or `replaced` for failed presses and `unknown` for a pending
decision. Only a recorded landing has a numeric `landing_boundary`.

For another game, pass only consumed inputs to `framewake.jump_attempt`.
Its callback reads the controller at a requested boundary, from zero
through the played length inclusive. Use the same run for every lookup.
The query may scan back to the start of the current airborne interval
and forward through the remaining play. It does not inspect unused tape.

## Keep a tile movement recording

Use [`MovementRecording`](../engine/movement_recording.blood) to keep the
map, body size, rules, controls and every committed pose together. The
recording owns its data. Later painting on the caller’s map leaves the
recording unchanged. The engine returns bytes and the host chooses where
to store them.

```blood
let .Some(original) = framewake.MovementRecording.record(map, start, size, rules, inputs)
    else { return 1 }
let bytes = original.serialize()
let .Verified { recording } = framewake.MovementRecording.verify(bytes)
    else { return 1 }
let previous = recording.rules()
let revised = framewake.Movement { grace: 1, ..previous }
let .Some(trial) = recording.retry(revised) else { return 1 }
let report = recording.run().compare(trial.run())
```

Use the [FWMR file format](recordings.md#tile-movement-recording-version-1)
for this operation. Keep the current recording until verification returns
`Verified`. `Invalid` means the file or simulation request failed validation.
`Diverged` identifies the first boundary and field that did not replay.
In either case keep the original bytes. A retry starts at the saved spawn
with the same terrain and inputs. It returns a separate recording.

Verification checks the entire encoding before simulation. It stops
replaying at the first different pose. The displayed traces describe the
current build. Use these operations outside the game tick. For runs of 64 or more ticks
on maps larger than 256 cells, the engine reserves a table of solid and
one-way surface counts. This bounds the work of checking wide bodies
and long sweeps. The table uses `8 × (columns + 1) × (rows + 1)` bytes,
at most 1,048,592 bytes in addition to the run. It stays out of the file.

### Share terrain across runners

Use `framewake.MovementTerrain.new(move map, ticks)` when several
controllers use the same static map. Pass the whole tape length, even
when resuming near its end. This selects the index policy above. It
does not reserve a history or cap the number of steps.

Use `terrain.map()` for a read-only view, including when sampling spawn
contacts. Use `terrain.motion(position, size, requested)` for the same
sweep as `TileMap.motion` with the shared index. To apply a movement rule,
call `terrain.trace(pose, size, rules, buttons)` for each runner.
Carry each runner's own controller into the next tick. A rising runner
and one landing on a ledge can have the same position and different
contacts. See the [paired player](../live/paired.blood) for an example.

## Find another time to jump

Call `recording.jump_options(press_tick)` after a press expires or a
new press replaces it. You get the closest earlier and later input
ticks that would launch the character. Each suggestion gives the press
tick, the launch tick and the source (`press` or `buffer`). A buffered
press starts the jump when support becomes available.

The search stays between adjacent presses and within the played ticks.
It leaves an earlier press's launch alone. An empty direction means no
qualifying timing was found there. The query returns `None` for an
accepted or pending press, an input without a press or a tick outside
the recording.

The engine reads the existing trace and changes nothing. A launch
can still hit the ceiling or miss the platform. Try the suggested
`press_tick` with `retime_jump` and check the new recording for a landing.

## Move one jump press

Call `recording.retime_jump(press_tick, new_tick)` on a verified
`MovementRecording` or a recording from your own game. Both arguments are
zero-based input ticks. The first must contain a press and the second must
have no press. The end boundary has no input. Adjacent presses are legal.

The engine keeps the original run up to the first changed input. It
replays the remaining ticks with the same map, body and rules. It
changes only the two jump bits. Other presses and both direction bits stay on their
own ticks. The new timing can change which press uses a buffered jump.
Check `trial.run().jump_attempt(new_tick)` to see what happened.
A successful edit can still miss the platform.

Do this outside the game tick. The call returns a new recording or
`None` if the edit or replay fails. Keep the original to undo the trial.

## Record a live controller

Use `MovementRecorder` when the next input depends on what the player
does. Start it with a static tile map, a spawn at rest, a body size,
movement rules and a tick limit from 0 to 36,000. It owns a copy of
the terrain. Starting it reserves space for the run. A long reservation
on a large map also builds the tile index described above.

```blood
let .Some(live) = framewake.MovementRecorder.start(map, start, size, rules, 600)
    else { return 1 }

// Repeat once per simulation tick with that tick’s controls.
let buttons = framewake.Buttons { right: true }
let .Some(pose) = live.step(buttons) else { return 1 }
let position = pose.at

// Finish when the player stops, even with space left.
let saved = framewake.MovementRecorder.finish(move live)
let bytes = saved.serialize()
```

Use the returned pose to present the player. The recorder advances its
own controller and world. Each successful call adds one input, one
trace and one pose to `live.run()`. Use `live.map()` to draw the terrain.
The views borrow the recorder. Finish reading them before the next step.

Check `live.remaining()` before consuming an input. When it reaches
zero, `step` returns `.None` and keeps the last pose and the whole run.
A limit of zero still records the spawn. Finishing transfers the run
and map without replaying it. Serialize outside the tick. To abandon
the run, drop the recorder.

Run `blood run movement.capture.main --release` to [measure live
capture](../bench/capture.blood) against recording the same 36,000
inputs at once. The two courses use direct and indexed collision
checks. The benchmark checks all poses, inputs, traces and file bytes.
It counts allocations and buffer copies on the calling thread during
the live steps, after setup and two warmup pairs.

## Resume at a saved boundary

Call `recording.branch(boundary, limit)` on a recording made in your
game or verified from a file. The returned `MovementRecorder` owns a
copy of the map and history up to that boundary. It keeps the saved
velocity, contacts, grace and pending jump. A character moving upwards
through a one-way ledge stays airborne even if the feet touch its top.

For example, keep inputs 0 through 11. Supply a new input for tick 12
and stop at boundary 13.

```blood
let .Some(live) = recording.branch(12, 13) else { return 1 }
let .Some(pose) = live.step(framewake.Buttons { right: true, jump: true })
    else { return 1 }
let trial = framewake.MovementRecorder.finish(move live)
```

The limit counts the retained inputs too. It must be at least the
boundary and at most 36,000. You can start at spawn, continue from the
last pose or finish immediately to keep only a prefix. A missing pose
or invalid limit returns `.None`. Reserve the branch outside the tick.
Discard it to return to the original run. Changing the rules still
requires a full replay from spawn with `recording.retry(rules)`.

## Edit a recorded input

Call `recording.edit_input(edit)` to try one change. Use `.Set` to
replace the buttons on one tick. The trial starts at the pose before
that input and replays all later inputs. Use the last boundary to add
one more tick. Use `.Truncate` to stop after a prefix instead.

```blood
let .Some(wait) = recording.edit_input(.Set { tick: 11, buttons: framewake.Buttons {} })
    else { return 1 }
let .Some(prefix) = wait.edit_input(.Truncate { boundary: 12 })
    else { return 1 }
```

Both calls produce independent recordings. A missing boundary or an
append past 36,000 inputs returns `.None`. Trimming to zero leaves the
spawn pose. To undo a change, discard its recording. For several new
ticks, [resume once](#resume-at-a-saved-boundary) and call `step` for
each input.

## Inspect a jump offline

Open `motion.html` in a browser with WebAssembly and local web workers.
It reads recordings on this device. It needs no server or account.
The example loads the fall in A and retries it with one tick of grace in B.

1. Start at **First change**. Boundary 12 is the state before input 12.
   Both runners have left the floor. Their positions still match.
2. Select **Original**. The inspector shows no support for the jump.
   Select **Trial**. B still has one tick of grace, so the press works.
3. Step forward once. A falls to y = 13 while B rises to y = 8.
   Drag the slider to the end. The final pose has no outgoing tick.
4. Select **Buffer**, enter `1` and choose **Run trial**. This starts
   from A again. Buffering can retain a press for a later landing.
   It cannot grant a jump in midair.

### Change the approach

Leave the jump press where it is. Stop moving for one tick before it.

1. Load **Example**. Go back one boundary to 11.
2. Under **Retry original**, choose **Set input**. The form loads the
   buttons from A at tick 11. Switch off **Right**. Check that B says
   **None**.
3. Choose **Run trial**. Compare the inputs at tick 11. Step forward
   once. A lost ground contact. B is still on the platform.
4. Play to the end. B lands at boundary 20. **Discard trial** keeps A.

Enter any tick to load its original buttons. Left and Right together
cancel horizontal movement. Jump records a new press on that tick.
At the last boundary **Set input** appends one tick, up to 36,000.
**Trim run** ends B at the chosen boundary. Zero keeps only the spawn.
The trial starts from A even while you inspect B. To build on the
result, save B and open that file as the next original.

### Move the press

To change the timing, choose **Move press** under **Retry original**.
In the example, choose **Jump at 11**. The form shows **From tick** 12
and **To tick** 11.
Select **Run trial**. B now jumps from the ground with zero grace.
The first different pose is at boundary 12. **Go to tick 11** shows
the press that caused it. Set **To tick** to 13 and run again. Both
presses now expire. The inputs differ even though the poses and jump
decisions match.

Every trial starts from A. Motion suggests the first press in A at or
after the current boundary, wrapping to the first press. For a missed
press the form offers [nearby launches](#find-another-time-to-jump).
A buffered jump shows both ticks. For example, **Press at 3 · Jump at 4**
fills **To tick** with 3. Choosing a timing only fills the form.
**Run trial** replaces B after verification.

When opening the form, Motion prefers the earlier launch, then the later
one. Without either option it looks for a free tick before the press,
then after it. You can enter either tick yourself. A tick can contain only
one press. If A has no press or no
free tick, choose a different change. A rejected move leaves both runs
in place. [The command line](#move-one-jump-press) uses the same operation.

### Compare and save

**Open recording** replaces the view with one verified FWMR file.
Try a run from [your game](#record-a-live-controller) or either runner
from [Ledge lab](#try-the-same-press-with-a-different-rule). **Compare**
replaces B with another file. The inspector checks every pose before
installing either file. A bad file or a cancelled read leaves the previous
recordings in place. Playback stops when you open the file chooser.

The selected runner supplies the terrain, solid player and jump marks.
The outline shows the other runner in the same world coordinates.
Orange edges mark solid tiles. Blue edges mark one-way ledges. Dots show
up to 24 steps in each direction. The line follows the controller sweep,
first horizontally and then vertically. Violet marks below the slider show jump
presses. Orange marks show different poses. **Next change** wraps to the
first difference. **Jump press** finds the next press in the selected run.

Motion also compares the jump decisions
on each shared tick. A new press and a buffered press can produce
identical poses. The jump summary shows
the first different tick and both decisions. Choose **Go to tick** for a
single difference. **Next jump change** cycles through multiple differences.
When all shared poses match, Motion opens at the first different jump if
there is one. These decisions come from this build verifying both files.
The last boundary has no outgoing tick.

Compare counts only shared boundaries, including spawn. Matching poses
can come from different inputs, terrain or rules. An em dash means there
is no pose or decision on that side. On an unpaired tail the view follows
the longer recording. To return to the shorter one, select its letter.

**Save** downloads the selected run. Save B before another trial,
comparison or example replaces it. **Discard trial** returns to A at the
same boundary, or its last pose if A ended earlier. The original file on
disk never changes.

### Build the inspector

Use Blood 0.0.25, Clang and `wasm-ld` from the repository root.
Choose an unused name for the example.

```sh
mkdir -p target
blood build flight.terrain.main --release -o target/motion
target/motion --record target/fall.fwmr
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build motionweb \
  --target wasm32-unknown-unknown --emit cdylib --release -o target/motion.wasm
# Optional check with Node.js 24
# node motion/web/engine_test.mjs
blood run webexport.main -- motion target/fall.fwmr
```

Open `target/motion.html` from disk. The page contains the example,
the replay engine and all display code. With Python Playwright and Chrome
installed, run `python3 motion/web/play_test.py target/motion.html target/motion`
to compare the browser downloads with native retries. Append the path to
`ledges.html` to check that both runners from Ledge lab reopen in Motion.

## Inspect a saved fall from the command line

Build the terrain example from a checkout with Blood 0.0.25. Choose unused
output names. The commands work without a display.

```sh
blood build flight.terrain.main --release -o target/motion
target/motion --record fall.fwmr
target/motion --inspect fall.fwmr 12
target/motion --retry fall.fwmr grace 1 grace.fwmr
target/motion --explain fall.fwmr grace.fwmr
target/motion --compare fall.fwmr grace.fwmr
target/motion --compare-jumps fall.fwmr grace.fwmr
target/motion --jump fall.fwmr 12
target/motion --jump grace.fwmr 12
```

The runner steps off the floor during tick 11. At boundary 12 both bodies
are at (32, 11) and neither is grounded. The original has no time left to
jump. Inspect the trial at the same boundary with
`target/motion --inspect grace.fwmr 12`. Its `grace` is 1. The same press
now sends the runner up three pixels. The first differing field is
`grace` at boundary 12. The positions first differ at boundary 13.

Use `--explain` for the [combined comparison](../example/explain.blood).
The `authored` section compares rules, map, starting position, size and
input lengths. It counts changed masks only on shared ticks. The `poses`
and `jumps` sections keep the two existing comparison formats.
`first_landing` identifies the first boundary where only one body landed.
`rejoined_from` starts the matching pose suffix after the last difference.
It is null for identical runs or a difference at the final shared boundary.
A shared suffix says nothing about unmatched tails. To step through a
trial and discard it in one process, use [live control](../live/README.md).

Run `target/motion --inspect grace.fwmr` for the last boundary. The runner
lands at y = 10 instead of falling to y = 55. The final `next` is `null`.
At earlier boundaries, `next` describes the input, support and jump
decision for the outgoing tick. `requested` and `resolved` show its motion
before and after collision handling.

Run `target/motion --jump-options fall.fwmr 12` to see the choices.

```json
{"earlier":{"press_tick":11,"launch_tick":11,"source":"press"},"later":null}
```

To test the earlier input with the original rules, move the press one
tick earlier. The runner now jumps from the ground on tick 11. The first
pose difference is at boundary 12. The runner lands at boundary 19.

```sh
target/motion --retime fall.fwmr 12 11 early.fwmr
target/motion --jump early.fwmr 11
target/motion --compare fall.fwmr early.fwmr
```

You can also leave the jump on tick 12. Release Right on tick 11.
The runner stays on the platform, jumps on tick 12 and lands at
boundary 20. Trim the trial just before the press. Append Right and
Jump together to play the press again.

```sh
target/motion --set fall.fwmr 11 0 wait.fwmr
target/motion --jump wait.fwmr 12
target/motion --truncate wait.fwmr 12 ready.fwmr
target/motion --set ready.fwmr 12 6 takeoff.fwmr
target/motion --compare wait.fwmr takeoff.fwmr
```

- `--set FILE TICK MASK OUT` [sets one input](#edit-a-recorded-input).
  Add Left (1), Right (2) and Jump (4). Zero clears all three. The
  jump bit records a new press. Both direction bits can be present.
- `--truncate FILE BOUNDARY OUT` keeps all inputs before the boundary.
  Each command requires a new file. Discard the output if writing fails.
- `--jump-options FILE TICK` [finds a new time](#find-another-time-to-jump)
  for an expired or replaced press. A missing direction is `null`.
- `--retime FILE FROM TO OUT` [moves one press](#move-one-jump-press).
  Choose an unused path. Discard a partial file if writing fails.
- `--record` saves the original 20 ticks of this example. You can also
  inspect, retry and compare FWMR files made by your own game.
- `--retry` replaces one of `grace` or `buffer` for the whole run. Use an
  integer from 0 to 4294967295. It creates a separate file. If a write
  fails after creation, discard the incomplete output.
- `--compare` checks every shared pose from spawn through `common_through`.
  `differences` gives the first boundary, its field, the last differing
  boundary and the count. It is `null` if all shared poses match.
  `unmatched_a` and `unmatched_b` count boundaries beyond that range.
  Different controls, rules or maps can still produce matching poses.
- `--jump FILE TICK` follows a [played press](#follow-a-jump-press).
  The original press expires on tick 12. The trial lands at boundary
  19. If the input is missing or is not a new press, the command fails.
- `--compare-jumps` checks accepted jump sources on every shared tick.
  Here only tick 12 differs, from `none` to `press`. The scan checks all
  20 ticks. Both files must pass pose verification. The jump sources
  describe this build's replay. FWMR does not store the original traces.
- Inspection and comparison write JSON to standard output. A valid
  comparison succeeds even when poses differ. The tool verifies every
  input file before reporting a result or creating an output. A replay
  mismatch reports its boundary and field on standard error and exits
  with a nonzero status. Even inspection at spawn checks the whole file.

## Jump through a ledge

Run `blood run flight.ledges.main --release` from the repository root.
The [example](../example/ledges.blood) tries the same 22 inputs with
two floors, then adds a horizontal ledge across their gap. The runner
moves right and presses jump at ticks 6 and 12.

| Boundary | Original | With the ledge |
| --- | --- | --- |
| 7 to 8 | Feet rise from Y 13 to 11 | Pass through the surface at Y 12 |
| 12 | Feet reach Y 13 in the gap | Feet stop at Y 12. The runner has support |
| 13 | The second jump fails | The same press starts a jump |
| 19 | Still falling | The runner lands back on the ledge at (46, 6) |
| 20 | Falling at (48, 59) | Above the far floor at (48, 7) |
| 22 | Falling at (52, 82) | Grounded on the far floor at (52, 10) |

Define a surface with `Ledge { position, width }`. Its position is the left
end of the top edge. A nonpositive width rejects the request. Pass the
same ledge slice immediately after the solids in each call.

- Use `Controller.start_with_ledges` to start at rest.
- Use `resolve_with_ledges` to advance the controller, or
  `trace_with_ledges` to inspect the same decision. Apply the result
  once. Ledge lab uses a tile map and takes its next
  controller from `trace_tiles`. Tests check it against `resolve_tiles` and compare the
  course with a separate list of ledges and solids.
- For direct motion, use `platform_motion_with_ledges`. The original
  solid-list calls still work without ledges.

The body moves horizontally first. Its final horizontal span must overlap
the ledge by a positive distance. Resting or falling feet stop at the
first top surface they reach from above. A body already below the surface
passes through. A rising body can finish exactly flush without gaining
support for another jump. Starting at rest on the same surface gives
ground contact.

Keep the ledges with the level when replaying. To resume during a jump,
restore the controller as well as the position. For [tile maps](tiles.md#motion), paint
`Tile { ledge: true }`. Terrain archives store these cells in version 2.

### Find the smallest ledge that catches the runner

Run these two experiments from the repository root. Each command
prints one JSON document. The arguments are the ledge width in pixels
(1 to 28) and the tick for the second jump press (7 to 18).

```sh
blood run flight.ledges.main --release -- --json 12 12
blood run flight.ledges.main --release -- --json 13 12
```

The ledge starts at X 20. At boundary 12 the runner covers X 32 to 36,
excluding 36. At width 12 the edges only touch. At width 13 the first
pixel of the runner overlaps the ledge. The runner lands during tick 11
and can jump at tick 12. Try moving the press to tick 11. Both runners
are still in the air when the controller reads it.

The report includes the course, body size and two runs. `original` has
no ledge. `trial` adds the ledge. Changing the press changes the inputs
for **both** runs. Changing the width leaves the original run intact.

- `first_difference` is the first boundary with a different position or
  controller state. It is `null` if they match at all 23 boundaries.
  The comparison excludes the level geometry and overlap annotation.
- `boundaries[n]` is the pose before tick *n*. Its velocity and
  `jumped` flag describe the preceding step. `overlap` is the horizontal
  distance shared with the ledge, even in midair. Check `grounded` and
  `feet_y` to distinguish a landing from a pass through the ledge.
  `wall` and `ceiling` describe contact at the boundary, even when the
  full step was possible. Try width 19 and press 7 at boundary 18.
  The grace and pending jump counters stay at zero in this example.
- `ticks[n]` describes the input (2 for Right, 6 for Right and Jump),
  starting support, jump decision and requested and resolved movement
  to boundary *n + 1*. The last pose is boundary 22. There is no tick 22.

### Inspect the landing in Ledge lab

Build the offline page from the repository root. Use Blood 0.0.25,
Clang and LLVM’s `wasm-ld`. If Blood cannot locate the linker,
set `BLOOD_WASM_LD` to its full path.

```sh
mkdir -p target
blood build flight.ledges.main --release -o target/ledges
blood build ledgeweb --target wasm32-unknown-unknown --emit cdylib --release -o target/ledges.wasm
# Optional check with Node.js 24
# node ledges/web/test.mjs
blood run webexport.main -- ledges
```

The test checks all 336 WebAssembly reports and all 28 terrain maps
against native output.
Open `target/ledges.html` in a browser. You can copy this file to
another computer and open it offline. The page starts at boundary 12
with a 13 px ledge. The text demo without arguments uses 28 px.

1. Choose **Hitboxes** (the four corners on a phone). The yellow
   strip under B’s rear boot marks one pixel of contact.
2. Choose **Inspect movement**. Tick 11 requests two pixels down for
   both runners. B moves only one. Tick 12 reads the jump press with
   A in the air and B on the ledge.
3. Choose **12 px**. The strip disappears. **First change** is
   unavailable because the runs match. Choose **13 px** to restore it.
4. Set **Second jump** to **Tick 13**. Choose **Jump press**. B has
   already left the ledge. Widen it to **28 px** and inspect the
   same tick. The wider ledge still supports B.

![Ledge lab magnifies the landing and shows movement on both sides of boundary 12](ledges-contact.png)

On a [narrow screen](ledges-phone.png) both runners stay side by side.
Drag the boundary slider or use its arrow keys to step through the run.
**Play** advances through recorded poses and stops at boundary 22.
**Save JSON** downloads both runs, including the trial rule if you
changed one. It matches the command-line report down to the final
newline. The file omits the playback position.

### Try the same press with a different rule

1. In **Terrain**, choose **13 px** and **Tick 11**. The second press
   comes one tick before landing. Choose **Save JSON**.
2. Choose **Open JSON** and select the file. The lab replays both
   lanes and checks every observation before replacing the comparison.
   You can also continue straight to **Jump rules** without saving.
3. Choose **Jump rules**. Both runners now use the ledge from the
   terrain trial. A keeps the original rules. B gets one tick of
   **Buffer**. Choose **Inspect movement**. At boundary 12 the runners
   are in the same place, but B has one buffered press. B jumps on
   tick 12 without another press.
4. Choose **Extra ticks** and move the slider to zero. All 23 poses
   match. Each edit starts from A. Switching to **Grace** replaces the
   buffer edit. To try a late press, choose **Terrain**, **Tick 13**,
   then **Jump rules**.

![Both runners land together. Only B has a buffered press at boundary 12.](ledges-retry.png)

**Restore file** returns to the last comparison you opened. **Reset**
forgets that selection and returns to the initial 13 px, tick 12 trial.
Neither changes files on disk. If verification fails, the previous
comparison and the last opened file are still available.

Use an unchanged JSON download up to 16 KiB. **Open JSON** accepts
terrain reports from 0.32.0 as well as rule trials. You can
[verify and retry the same file from the command line](#retry-a-saved-jump).

### Save the terrain

Choose **Save map** (the folded map on a phone) to keep the exact
collision grid for B. The file name includes the width. To get the
same bytes from the command line, choose a fresh output path and run
this command in the repository root.

```sh
blood run flight.ledges.main --release -- --map 13 > ledges-13.fwtm
```

The [terrain archive](tile-archive.md) stores 80 columns and three rows
of 1 × 4 pixel cells. Cell (0, 0) starts at world position (0, 12).
The first row holds the jump-through ledge. The two rows below it hold
the piers. Load the bytes with `framewake.TileMap.deserialize` in a
Blood project. Use `Controller.start_tiles` and `resolve_tiles` to
move an actor on the grid.

The file contains collision only. Save the JSON too if you need the
runner, controls and results. Changing the jump tick or the jump rule
leaves the saved map unchanged. In **Jump rules**, both runners use
that map. In **Terrain**, Ledge lab forks A’s grid, paints the ledge
in [one undoable edit](tile-history.md) and replays the inputs
on each grid. The downloads omit edit history.

To check keyboard, touch and file output with Chrome and Playwright
for Python installed, run `python3 ledges/web/play_test.py` after the
build above.

## Retry a saved jump

Start with a Ledge lab JSON download or save one from the native example.
The commands below use the build from [Inspect the landing](#inspect-the-landing-in-ledge-lab).
Use a fresh path for each output. Redirecting to the input file would
truncate it before the program could read it.

```sh
target/ledges --json 13 13 > late.json
target/ledges --reopen late.json
target/ledges --retry late.json grace 1 > one-more-tick.json
target/ledges --json 13 11 > early.json
target/ledges --retry early.json buffer 1 > waiting-press.json
```

The retry puts the saved B run in A. Both sides now have the same ledge
and the same 22 inputs. B changes one jump window from zero to a value
between 0 and 6 ticks. Retrying a rule report always uses its A as the
baseline. It leaves the previous B in the source file.

| Saved press | Rule for B | First difference | Result |
| --- | --- | --- | --- |
| Tick 13 | `grace 1` | Boundary 13, `grace` | Both walk off the ledge during tick 12. Only B can still jump at tick 13. |
| Tick 11 | `buffer 1` | Boundary 12, `pending` | B keeps the unsupported press through landing and jumps at tick 12 without another press. |

The result includes `jump_rule: 1`, the change and both sets of rules.
`first_difference`, `first_field`, `last_difference` and `different` describe
all the poses through `compared_through`. A counter can differ before the
positions change. When all poses match, the first three values are
`null` and the count is zero.

Both commands read a regular file up to 16 KiB. They accept the compact
JSON produced by Ledge lab or this example, with optional surrounding
whitespace. The engine reconstructs the course and repeats the run.
Every byte of the compact report must match, including intermediate
observations, timing and inputs. Reformatted data, a different replay
result or an unsupported format causes the command to fail with no
report on standard output. Keep the original file to inspect separately
if a future build produces a different run.

### Save a runner for another game

In Ledge lab, choose **Inspect movement**. Use **Save A** or **Save B**
to download a [movement recording](#keep-a-tile-movement-recording)
for one runner. Each file includes all 22 ticks, even if you pause on
an earlier boundary. Choose **Save JSON** to keep both runners together
and reopen the comparison in the lab.

For example, choose **Tick 11** on the 13 px ledge. Select **Jump rules**
and leave **Buffer** at 1. Choose **Save B**. Inspect the downloaded file
with `target/motion --inspect ledges-13-11-buffer-1-B.fwmr 12`. The runner
has just landed with one tick left on the buffered press.

You can also extract either runner from a [verified JSON comparison](#retry-a-saved-jump)
on the command line. Use new filenames.

```sh
blood build flight.terrain.main --release -o target/motion
target/motion --from-lab waiting-press.json A baseline.fwmr
target/motion --from-lab waiting-press.json B buffered.fwmr
target/motion --compare baseline.fwmr buffered.fwmr
target/motion --inspect buffered.fwmr 12
```

For a terrain comparison, A keeps the bare gap and B keeps the ledge.
For a rule comparison, both keep the ledge. Only B receives the saved
rule setting. This distinction survives even when all poses match.
Both tools verify the whole comparison before writing either runner.

After building both tools and the WebAssembly module, run
`node ledges/web/recording_test.mjs` to compare the exported bytes,
poses, controls and decisions through the native and browser interfaces.

## Inspect a recording

Tick `n` starts at boundary `n` and produces boundary `n+1`. A final
boundary has no outgoing tick. Skip any remaining inputs after the run
has ended.

Use `Document.explain(tick)` in Crossing. It replays the document with
its own rules and verifies the next sample. In Windpost,
`Run.explain(tick)` uses the buttons consumed by the simulation and
checks the next pose, including facing, pickups and outcome. Read
`Run.played()` for this input prefix. Keep the full recording separately
to replay the unused suffix after an edit. A matching pose cannot prove
which input was used. For example, left and right together can produce
the same motion as neither.

For another game, keep the terrain and rules that applied at the chosen
tick. Verify the trace against the next recorded boundary. Then call
[`trace.report(tick, at, before, buttons, outcome)`](../engine/movement_report.blood).
Supply the starting position, starting controller, raw buttons and the
game's outcome at the new boundary. The formatter returns JSON or
`None` at `u64.MAX`, where a successor would overflow. Keep formatting
outside the simulation loop.

## Measure the controller

Run `blood run movement.controller.main --release` in the repository
root with Blood 0.0.25. The [benchmark](../bench/controller.blood) uses
three versions of one course. The first uses five solids. The second
replaces the two floor blocks with jump-through ledges while keeping
the walls and ceiling solid. The third uses five solid tiles. Each
version repeats an eight-tick sequence 4,096 times per batch. The character walks off a
ledge, jumps on the last grace tick, hits a ceiling and wall, lands and
uses a buffered jump.

Two warmup pairs precede ten measured pairs. The order alternates.
Timing includes reading the buttons, resetting each sequence, resolving
motion, updating position and storing every result. It excludes setup,
checking, JSON formatting and rendering. The benchmark checks every
controller and position, plus all trace fields for the traced runs.
It fails on a heap allocation or buffer copy on the measured thread
after warmup.
