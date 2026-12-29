# Gantry in a terminal

From the repository root, choose a new output path. Use Blood 0.0.25,
Bash and the native Linux compiler and linker. The terminal build skips
the graphics, WebAssembly and browser tools. The [experimental Linux
package](../../../release/README.md#gantry-terminal-preview) includes
`yardcli`, the [deck jump tool](../../deckjump/README.md), three decks
and eleven recording and observation pairs.

```sh
bash experiments/gantry/build.sh --headless ./gantry-out
cd gantry-out
./yardcli
./yardcli --record 3 > failed.gtry
./yardcli --inspect failed.gtry 33
./yardcli --inspect failed.gtry 37
./yardcli --retry failed.gtry 4 > cleared.gtry
./yardcli --inspect cleared.gtry 37
```

Grace is 0 through 8 ticks. The retry replays every stored control from
spawn, including those after the original fall. Redirect binary output
to a fresh path. The shell truncates an existing destination before launch.

Inspect and retry read regular files. A [GTRY v1](../TAPE.md) file
holds up to 36,028 bytes. A [GSCN v1](../SCENE.md) file with scene edits
holds up to 68,800 bytes. The first four bytes select the format.
Boundary 0 is spawn. Boundary 33 shows input 32 leaving the lift.
Boundary 37 shows input 36 filling the jump buffer or launching the actor.
Support describes the start of the step. Contact pairs give low/high body
IDs per axis. Zero means no body. Motion uses 36,000 units per metre and
velocity uses units per second. The final line describes the run at its
last reachable boundary, even when inspecting an earlier step.

## Hold the lift

Use the same headless build for a one-tick scene edit. Pick a boundary
from 0 through 31, while the next input keeps the courier on the lift.

```sh
./yardcli --hold-lift 12
```

The command copies the scene and courier at boundary 12. On the copy it
replaces the lift with a stationary deck in the same place. It then applies
input 12 to both scenes. At boundary 13 the original deck top and feet
have moved from −3,600 to −3,900. The copy keeps both at −3,600. The
coordinates are in 36,000 units per metre. The original lift moves the
courier exactly once. The command writes a text report and leaves no
edited scene on disk.

## Save a changed scene

Record the same edit with all 1,286 demo controls. Pick a lift boundary
from 0 through 31 and a jump grace from 0 through 8. Use fresh paths.

```sh
./yardcli --record-scene 12 3 > held.gscn
./yardcli --inspect held.gscn 12
./yardcli --inspect held.gscn 13
./yardcli --retry held.gscn 4 > delivered.gscn
./yardcli --inspect delivered.gscn 1286
./yardcli --inspect held.gscn 92
```

Boundary 12 still shows the moving lift. Its next delta is −300. Input
12 removes it and spawns the stationary deck before the courier moves.
Boundary 13 shows zero carry and zero next delta. At grace 3 the courier
falls at boundary 92. The four-tick trial reaches the powered exit with
all five cells. Remove the trial file to discard it. Changing the hold
boundary can also change the time of the fall.

Open either file in the [Linux or web player](../README.md#inspect-a-stopped-lift).
The [scene history](../SCENE.md) recomputes results on compatible code.
To keep historical traces, capture the run with the old executable. Use
fresh paths for both recordings and the observation file.

```sh
./yardcli --observe held.gscn > held.gobs
./yardcli --compare-observations held.gobs delivered.gscn
./yardcli --explain-observations held.gobs delivered.gscn
```

The comparison checks every shared boundary against the stored courier,
incoming step and colliders. It requires identical controls and ordered
edits. The old and new grace rules may differ. The last command adds the
first changed field and its two values for each group with a difference.
Here the trace shows a change in `rules.grace` at boundary 1. The courier
first shows the extra tick in `grace` at 33.

If only the capture remains, use the new executable to recover the route.
Choose a new output path. Check for success before reading the result.

```sh
./yardcli --replay-observations held.gobs > rebuilt.gscn &&
    ./yardcli --explain-observations held.gobs rebuilt.gscn
```

The new GSCN runs the captured controls, edits and grace on this build.
Keep `held.gobs` for the actual old values.
[Historical observations](../OBSERVATIONS.md) explains revision checks,
failure behaviour and the difference from `--compare`.

## Drive from a boundary

Use `--drive RECORDING BOUNDARY CONTROLS.bin` to keep all inputs before
a playable boundary and replace the rest. The first new byte drives the
step from that boundary. The command writes the complete GTRY or GSCN
recording in the source format with the same grace rule. Use fresh paths.
Use the recordings above. The [terminal preview](../../../release/gantry.md#take-control-up-to-the-landing)
also includes a ready-to-use control file.

```sh
set -C
printf '\021\001' > inputs.bin
./yardcli --drive failed.gtry 35 inputs.bin > jump.gtry
./yardcli --trace jump.gtry 35 37
printf '\001' > right.bin
./yardcli --drive held.gscn 12 right.bin > step.gscn
./yardcli --inspect step.gscn 13
: > empty.bin
./yardcli --drive held.gscn 12 empty.bin > prefix.gscn
```

Each byte is one tick, with no header or trailing newline. Add the values
for +X (1), −X (2), −Z (4), +Z (8), jump press (16) and run (32).
The first example uses octal escapes for bytes 17 and 1. The courier
launches at boundary 36 and the recording ends at 37.

A scene keeps each edit whose input runs. The step from 12 applies the
lift hold. The empty file exports the prefix through boundary 12, before
that edit. A saved prefix can accept more controls at its playable end.
To try a later edit again, drive from the original recording.

Select a boundary from 0 through 35,999 that the source reached while
still playing. Supply a regular file with bytes from 0 through 63.
The prefix and new inputs can total 36,000 ticks. The final input may
end the game. An unreachable or terminal fork, invalid data or a run
that cannot take every new input causes exit 1 with a diagnostic on
stderr and no recording on stdout.

## Move a jump press

Use the held lift recording above or the copy in the Linux CLI preview.
Keep grace at three ticks and move the jump press one input earlier.
Use new output paths. The shell can create an empty file on failure.

```sh
set -C
./yardcli --move-jump held.gscn 36 35 > earlier.gscn
./yardcli --trace held.gscn 35 37
./yardcli --trace earlier.gscn 35 37
./yardcli --compare held.gscn earlier.gscn
./yardcli --inspect earlier.gscn 1286
./yardcli --move-jump earlier.gscn 35 36 > restored.gscn
cmp held.gscn restored.gscn
```

Inputs start at zero. Input 35 produces boundary 36. The courier
launches on that step and delivers all five cells. The first courier
and trace changes are at 36. The colliders match through the original
fall at 92. The next 1,194 boundaries belong to the trial alone.

`--move-jump FILE SOURCE TARGET` writes the same format as the input
(GTRY or GSCN). Both input numbers must have been reached. The source
must have a jump press and the target must have none. The edit keeps
all other buttons, controls after the fall, the grace rule and scene edits.
The command fails if the replay cannot reach the new press or apply
all edits. It writes no recording on failure. Keep the original file
and delete the trial to discard it.

Use `--compare` for this experiment. Comparing saved observations to
a different set of controls is invalid. In Blood, use `Run.move_jump`
or `SceneRun.move_jump` for an independent run. Use
`SceneRun.prepare_jump` to replay the edits in bounded batches.

## Trace a jump

Use `held.gscn` and `delivered.gscn` from the previous example. To inspect
the scripted run, substitute `failed.gtry`. These commands print tab-separated
rows. You can also redirect them to new text files.

```sh
./yardcli --trace held.gscn 32 37
./yardcli --trace delivered.gscn 32 37
```

Read one row per boundary, including both endpoints. The courier walks
off the deck on input 32. In the row for boundary 33, `support` is still 1
because it describes the start of that step. The `walked_off` field is
true. At boundary 36, the failed run has zero grace left and the delivery
has one tick. On input 36 both runs receive the press. Look at boundary
37 for the outcome.

| Recording | Eligible | Launch | Feet Y | Vertical velocity | Buffer left |
| --- | --- | --- | --- | --- | --- |
| Held lift, grace 3 | false | none | −5,100 | −36,000 | 3 |
| Delivery, grace 4 | true | press | −1,020 | 208,800 | 0 |

`input` is the zero-based control offset. `bits` is its stored control byte.
Support, carry, walk-off, press, eligibility and launch describe that step.
Launch can be `none`, `press` or `buffer`. The remaining columns show the
resulting feet height, vertical velocity, grace, buffer, cell bit mask and
status. Status 0 means playing, 1 fell, 2 hit a vent and 3 powered the exit.
At spawn, a dash marks each field with no incoming step.

The first and last boundaries must be in order and reachable. A single
boundary is valid. A failed load, range check or step writes no rows.
The CLI buffers the entire report before writing it. A failed write
may leave partial output. Use the report only after a successful exit.
At the file limit a report can include 36,001 rows, including spawn.

To see the same columns from a saved capture, run
`./yardcli --trace-observations held.gobs 32 37`. Use
`./yardcli --inspect-observations held.gobs 37` for all recorded fields
at the missed press. Both [read the old values](../OBSERVATIONS.md#inspect-the-original-jump)
without running the controls again.

## Edit a recording and compare runs

These commands use `failed.gtry` from the first example. You can also
use a GTRY saved by the Linux or browser player. Start with a new path
for each trial. The CLI reads the source file and writes the trial to
standard output. A shell redirect to the source would erase it first.

```sh
./yardcli --edit failed.gtry 12 hold 1 > paused.gscn
./yardcli --compare failed.gtry paused.gscn
./yardcli --retry paused.gscn 4 > clear.gscn
./yardcli --compare paused.gscn clear.gscn
./yardcli --edit clear.gscn 120 remove 16 > without-cell.gscn
./yardcli --compare clear.gscn without-cell.gscn
```

- **Hold the lift.** Input 12 is the first changed input. The courier,
  incoming step and platform first differ at boundary 13. The two runs
  both reach 91. Only the held run reaches 92.
- **Retry the jump.** The grace rule appears in the incoming step at
  boundary 1. The courier first differs at 33. All colliders match
  through 92. The delivery has 1,194 extra boundaries with no matching
  step in the failed run.
- **Remove a collected cell.** At boundary 120, cell 16 has already
  counted. Removing its trigger changes the two remaining step traces
  at 121 and 122. The courier and score still match through delivery.
  The collider remains absent for 1,166 boundaries.

`hold` replaces a moving solid with a stationary deck under the same
ID. `remove` removes a solid or trigger. Both accept a nonzero collision
ID and a boundary with a reachable next input. Existing edits for the
same input run first. If any new or later edit fails, the command exits
with an error and writes no trial bytes. Use the original to discard the
trial. See [scene comparison](../SCENE.md#compare-two-attempts) for the
exact fields and limits.

## Move a landing deck

Keep `failed.gtry` from the first example. Move
deck 2 towards the lift by 150 cm and down by 50 cm before input 32.

```sh
set -C
./yardcli --edit failed.gtry 32 shift-cm 2 -150 -50 0 > moved.gscn
./yardcli --compare failed.gtry moved.gscn
./yardcli --trace moved.gscn 49 50
./yardcli --inspect moved.gscn 1286
```

The first changed collider appears at boundary 33. The same press
still fails at 37. At 50 the courier lands on deck 2. The controller
allows 1,560 of the requested 2,100 units of downward travel. The
original falls at 91. The trial delivers all five cells at 1,286.
Open the trial in [either player](../README.md#move-the-landing-deck)
or discard it and use the original.

The arguments after `shift-cm` are the collision ID and whole centimetres
along X, Y and Z. Y points up. Write negative values with a minus sign
and positive values without a sign. Use IDs 2, 3, 5–8 or 10–15. The
translation moves only the named deck. Cells, vents and the exit keep
their own positions. Moving a deck already shifted at this input adds
to that change. A later scheduled spawn still uses its recorded position.

The command rejects a zero displacement, an absent or incompatible
deck, a position outside the controller grid or an overlap with the
courier. Like a hold, a shift takes two edit slots. The whole trial
must replay successfully before the tool writes any bytes.

## Explain two recordings

In the extracted [0.8.0 preview](https://github.com/danjdewhurst/framewake/releases/tag/gantry-cli-v0.8.0)
run `./yardcli --explain touchdown.gscn no-jump.gscn`.
To recreate the example from source, start with `moved.gscn` from the previous section.
Use new filenames to try two 18-step approaches to the same deck.

```sh
set -C
{
    printf '\001\001\001\001\021'
    for i in 1 2 3 4 5 6 7 8 9 10 11 12 13; do printf '\001'; done
} > press.bin
for i in 1 2 3; do printf '\001\001\001\001\001\001'; done > walk.bin
./yardcli --drive moved.gscn 32 press.bin > jump-end.gscn
./yardcli --drive moved.gscn 32 walk.bin > walk-end.gscn
./yardcli --explain jump-end.gscn walk-end.gscn
```

Both couriers land on deck 2 at 50. The comparison shows a difference
in courier state at 37–39 and in the incoming trace at 37–40. The last
lines identify the input and the first changed values.

```text
Shared inputs=50, unused controls on left=0, right=0.
Control differences=1, first=36 (left=17, right=1), last=36.
Courier first change at boundary 37, field=pending, left=3, right=0.
Trace first change at boundary 37, field=input.jump, left=1, right=0.
```

The fifth new input moves forward and presses jump (17) on the left.
On the right it only moves forward (1). The press enters the buffer
for three ticks. No jump launches.

Try `./yardcli --explain failed.gtry moved.gscn` to see a different
kind of change. Deck 2 moves at 33. The courier's feet first differ at
50. Only 91 inputs ran on both sides. The original stores another 1,195
unused controls. The delivery runs those steps without a partner.

The command accepts any two valid GTRY or GSCN recordings on this
build. It compares [the shared interval](../SCENE.md#compare-two-attempts).
To investigate an older build, save its [observations](../OBSERVATIONS.md)
before changing the code.

## Using a stage in Blood

- Use `gantry.Stage.new(run)` for the route and `stage.fork(next_run)`
  for a trial at the current boundary. Supply a fresh, increasing nonzero
  run number for each creation and fork. Discard the trial to undo it.
- Use `find` with a collision ID to get a live handle. To follow the
  same body across a fork, save its `recording` and `resolve` it in the
  other stage. A removed lift and its replacement can share collision ID
  1. Their handles and recording keys differ.
- `remove` and `spawn` act immediately on that stage. A failed operation
  leaves its input stage intact. Make a series of edits on a fork and
  discard the fork if any operation fails. A spawned body repeats its
  delta. Only the three original shuttles reverse on their schedules.
- `advance(bits, grace)` returns the incoming controller trace. A rejected
  tick leaves the input cursor, actor and colliders at the same boundary.
  The stage accepts up to 32 colliders and four distinct trigger hits
  per tick. Use [GSCN](../SCENE.md) to save scene edits. The
  [GTRY format](../TAPE.md) describes a run on the scripted course.

Trigger effects run once each in increasing collision ID order. Give the
last cell a lower ID than the exit to power it on the same tick. An exit
that runs first needs a later contact to see that cell. A vent and a
powered exit both set the final status. If both fire, the higher ID wins.
Reordering storage does not change these rules.
