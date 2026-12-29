# Gantry · Why did the jump fail?

Run these experimental Framewake tools offline from this directory on
Linux x86-64 with glibc 2.34 or later. You need no compiler, display or
graphics driver. Use `deckcli` to try a different landing surface.
Use `yardcli` to inspect a jump, change its timing, move a deck or take
control at a recorded boundary.

## Recover the jump from a capture

Suppose the only file you kept from an old run is `held.gobs`. Read
the incoming steps and the recorded values at the missed jump. These
commands use the capture alone.

```sh
./yardcli --trace-observations held.gobs 32 37
./yardcli --inspect-observations held.gobs 37 |
    grep -E '^(Trace before.grace|Trace input.jump|Courier pending|Collider 1 delta.y)='
```

By boundary 36 the courier has no grace left. Input 36 presses jump.
At 37 the buffer has three ticks left. The lift has stopped moving.
Remove the pipe and the `grep` line to see all recorded fields.

Now recover the complete scene with the current executable. Use fresh
output names. Keep the capture for the recorded side of each comparison.

```sh
set -C
./yardcli --replay-observations held.gobs > recovered.gscn &&
    ./yardcli --explain-observations held.gobs recovered.gscn &&
    ./yardcli --retry recovered.gscn 4 > recovered-trial.gscn &&
    ./yardcli --explain-observations held.gobs recovered-trial.gscn
```

With this build all 93 recorded boundaries match the recovered scene.
The four-tick trial changes the rule at boundary 1 and the courier at
33. It uses the same controls, including those left after the fall at
92. Only the trial reaches the powered exit at 1,286. Its last 1,194
boundaries have no recorded partner.

Replay writes a GSCN even when the capture came from a GTRY. It keeps
the recorded grace, buttons and ordered edits. A changed build can finish
earlier or later. If an edit fails or is no longer reachable, replay
fails. A damaged tail also blocks inspection of earlier rows. Check the
exit status before using redirected output. The shell can create an
empty file on failure and a write error can leave a partial file.

## Find the jump that made no difference to the landing

These two recordings end on deck 2 at boundary 50. Compare the inputs,
courier and step trace to find the difference before contact.

```sh
./yardcli --explain touchdown.gscn no-jump.gscn
./yardcli --inspect touchdown.gscn 37
./yardcli --inspect no-jump.gscn 37
```

Input 36 moves forward in both runs. On the left it also presses jump
(17 instead of 1). The courier is already in the air. At boundary 37
the press has entered the three-tick buffer. Look for `field=pending`
and `field=input.jump`. The buffer expires before the landing.
Courier state differs at 37–39 and the step trace differs at 37–40.
The two runs agree again through 50.

Use `--compare` for a shorter summary. Both commands replay the files
with this build. To check an older build's actual results, use the
saved observations described below.

## Find the blocked step

Replay the same 180 controls on three Blender exports. First change the
artwork. Then keep that artwork and raise the collision box by 25 cm.

```sh
./deckcli --explain original.gscn visual.pack
./deckcli --explain original.gscn trial.pack
./yardcli --inspect trial.gscn 59
./yardcli --compare original.gscn trial.gscn
```

The arrow edit leaves all 181 boundaries unchanged. The raised box
first appears at boundary 1. On input 58 the courier requests 2,700
units of forward motion. The side of deck 90 stops it after 1,200.
This produces the first different contact at boundary 59. The original
lands at 60 and stays on the deck through 180. The revision falls at
98. The last 82 boundaries have no matching observation.

Recreate the files and compare them byte for byte. Use new output
names. The shell opens the destination before it starts the program.
`set -C` protects existing regular files in these examples.

```sh
set -C
./deckcli --record original.pack > first.gscn
cmp first.gscn original.gscn
./deckcli --revise first.gscn visual.pack > arrow.gscn
cmp first.gscn arrow.gscn
./deckcli --revise arrow.gscn trial.pack > raised.gscn
cmp raised.gscn trial.gscn
./yardcli --observe first.gscn > first.gobs
./yardcli --observe raised.gscn > raised.gobs
cmp first.gobs original.gobs
cmp raised.gobs trial.gobs
```

To use your own Blender export, prepare a pack with the separate
[offline converter](https://github.com/danjdewhurst/framewake/releases/tag/assets3d-v0.1.0).
Use it in place of `original.pack` with `--record`. Use a positive
support ID other than 1. Keep that ID for revisions. The trial moves
the deck 8.45 m along X. Its box must clear the launch and the courier
at spawn. Keep the pack for the artwork. GSCN saves the collision box
and controls. Delete a trial file to discard it.

## Land on the same raised deck

Keep the raised collision box and delay just the jump press from input
0 to input 1. Inputs start at zero. Each input produces the next boundary.

```sh
set -C
./yardcli --move-jump trial.gscn 0 1 > later.gscn
cmp later.gscn landing.gscn
./yardcli --compare trial.gscn later.gscn
./yardcli --inspect later.gscn 59
./yardcli --inspect later.gscn 180
```

The two jumps differ from boundary 1. The boxes match through the fall
at 98. At boundary 59 the courier now moves the full 2,700 units on X.
Deck 90 stops the descent after 1,260 units. The courier lands and
stays on the deck through 180. Only the delayed run has observations
for the last 82 boundaries.

## Reopen a jump study

`edge.fjmp` keeps both decks, all three runs and the view at boundary
59. Inspect it, recreate it and recover the delayed jump.

```sh
set -C
./deckcli --inspect-study edge.fjmp
./deckcli --study 59 original.pack trial.pack --later > retry.fjmp
cmp retry.fjmp edge.fjmp
./deckcli --extract edge.fjmp later gscn > extracted.gscn
cmp extracted.gscn landing.gscn
```

Use `original`, `revision` or `later` to select a run. Extract its
`pack` for the artwork and collision box, `gscn` for the recipe or
`gobs` for the observations. The later jump uses the revision pack.
The separate Jump inspector can open this file. Press J there to
return to the original deck comparison.

Omit `--later` to save the deck comparison alone. Omit the second
pack too for a single run. The terminal uses the default camera.
The number after `--later` sets the boundary to restore on undo.
It defaults to the selected boundary. In this example both earlier
attempts end at 98. Only the delayed jump reaches 180.

```sh
./deckcli --study 180 trial.pack trial.pack --later 98 > tail.fjmp
./deckcli --inspect-study tail.fjmp
```

Studies can use up to 2 MiB. The reader replays every run before
it returns any part of the study. A mismatch rejects the whole file.
Keep the original build to extract GOBS files for comparisons across
changes to the simulation.

## Find the missed press

Run `./yardcli` for a summary. Then compare a moving lift with a lift
held still at boundary 12.

```sh
./yardcli --compare fall.gtry held.gscn
./yardcli --inspect held.gscn 12
./yardcli --inspect held.gscn 13
```

The first collider difference is deck 1 at boundary 13. Its next
vertical movement changes from −300 to zero. The original course ends
in a fall at 91. The held lift delays the fall until 92.

Both attempts below use the held lift and the same 1,286 controls.
The second allows one more tick to jump after leaving the platform.

```sh
./yardcli --inspect held.gscn 37
./yardcli --inspect delivered.gscn 37
./yardcli --explain-observations held.gobs delivered.gscn
```

Input 36 produces boundary 37. The first attempt has run out of grace.
The courier buffers the press and falls. The retry has one tick left.
The press launches the courier, who collects five cells and powers the
exit at 1,286.

The trace shows `rules.grace` changing from 3 to 4 at boundary 1.
The courier's `grace` counter first changes from 3 to 4 at 33.
All colliders match through 92.
The remaining 1,194 boundaries have no matching observation from the
fall. Their comparison is unknown.

## Move the deck under the falling courier

Leave the late jump and all three grace ticks alone. At the last
supported boundary, move fixed deck 2 towards the lift by 150 cm and
down by 50 cm. The three offsets are whole centimetres in X, Y and Z.
Use a fresh output name for each trial.

```sh
set -C
./yardcli --edit fall.gtry 32 shift-cm 2 -150 -50 0 > moved.gscn
cmp moved.gscn catch.gscn
./yardcli --explain fall.gtry moved.gscn
./yardcli --inspect moved.gscn 37
./yardcli --inspect moved.gscn 50
./yardcli --inspect moved.gscn 1286
```

All 91 shared inputs match. Deck 2 moves before input 32.
Its new position first appears at 33 in the `bounds.lo.x` field.
The jump still fails at 37. The first change to the courier occurs at
50, when the deck stops the fall. The original ends at 91. The new
route delivers all five cells at 1,286. The original file has 1,195
unused controls. The new route executes them. Only the new route has
observations for those extra boundaries.

## Take control up to the landing

Keep the first 32 inputs. Replace the rest with the 18 bytes in
`to-deck2.bin`. Each byte moves the courier forward (1). The fifth
also presses jump (1 + 16 = 17). The first new input applies the deck
move at 32. The new recording ends at 50, still in play.

```sh
set -C
./yardcli --drive catch.gscn 32 to-deck2.bin > short.gscn
cmp short.gscn touchdown.gscn
./yardcli --compare catch.gscn short.gscn
./yardcli --inspect short.gscn 50
./yardcli --compare-observations touchdown.gobs short.gscn
```

Courier, trace and colliders match through boundary 50. Look for
`y=2/0` in the contacts. The remaining 1,236 boundaries of the
delivery have no counterpart in the short recording.

Recreate the second recording from the opening example. The 18 bytes
in `forward.bin` all have value 1. You can also write them by hand.

```sh
set -C
for i in 1 2 3; do printf '\001\001\001\001\001\001'; done > walk.bin
cmp walk.bin forward.bin
./yardcli --drive catch.gscn 32 walk.bin > walk.gscn
cmp walk.gscn no-jump.gscn
./yardcli --explain touchdown.gscn walk.gscn
./yardcli --inspect walk.gscn 50
```

The courier differs only at 37–39. The trace differs through 40.
Both attempts land on deck 2 at 50. Checking just the landing would
miss the buffered jump.

## Jump earlier with the original rule

Try the moving lift and the held lift. Keep the three grace ticks.
Move input 36's jump press one tick earlier in each recording.

```sh
set -C
./yardcli --move-jump fall.gtry 36 35 > moving.gtry
./yardcli --move-jump held.gscn 36 35 > earlier.gscn
cmp moving.gtry early.gtry
cmp earlier.gscn held-early.gscn
./yardcli --compare fall.gtry moving.gtry
./yardcli --compare held.gscn earlier.gscn
./yardcli --inspect earlier.gscn 36
./yardcli --move-jump earlier.gscn 35 36 > restored.gscn
cmp restored.gscn held.gscn
```

Both couriers launch at boundary 36 with one grace tick left. Each
collects all five cells and powers the exit at 1,286. Each comparison
ends at the original fall. The last command verifies that moving the
press back restores the original recording byte for byte.

Both inputs must have been reached. The source must have a press and
the target must have none. The edit keeps the other buttons, unused
controls after a fall, scene edits and grace rule. If the new run cannot
reach the press or apply all scene edits, the command fails. The shell
can still create an empty file. Keep the original to discard a trial.
Use `--compare` for different inputs. Historical comparisons require
identical inputs.

## Try your own rule

Leave the original files in place. Use new paths for the retry.

```sh
set -C
./yardcli --retry held.gscn 4 > retry.gscn
./yardcli --trace retry.gscn 32 37
./yardcli --compare-observations held.gobs retry.gscn
./yardcli --observe retry.gscn > retry.gobs
```

Choose 0 through 8 grace ticks. Delete the two retry files to discard
your trial. The included `win.gtry` is the four-tick retry on the
original moving lift.

## Keep results across builds

GTRY stores the controls and grace rule. GSCN also stores ordered edits.
Each supplied recording has a matching GOBS file with the observed
courier state, incoming step and colliders at every reached boundary.
Use `--observe` with the original executable before replacing it.
Use `--trace-observations` to read the original sequence after a rebuild.
Use `--replay-observations` to run the captured recipe with the new code.
Keep the original capture even when the new run ends at the same tick.
Use `--explain-observations` with that capture and the recovered scene.
The command prints the first changed field and both values
for each group that differs. An absent collider has the value `absent`.
Use `--compare-observations` for the shorter report.
The controls and ordered edits must match exactly. A
different grace rule is allowed. Use `--compare` to replay two different
recipes in the current build.

Keep the build revision with your results. These file formats are
experimental. A checksum detects accidental changes. It cannot prove
which code produced a recording.
