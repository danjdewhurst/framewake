# Why did a parcel leave through a closed gate?

In Latch, load a parcel, wait for it to reach the gate and close the gate.
The counter still goes up. Both runs eventually ship two parcels, so
checking the final score would miss the fault.

| Before the rule change, boundary 3 | After the rule change, boundary 3 |
| --- | --- |
| ![Closed gate, empty belt, one parcel shipped](before.png) | ![Closed gate, parcel waiting, zero shipped](after.png) |

## Start with an empty game

Use Linux, Blood 0.0.25, Clang and a source checkout. Run these commands
in one Bash shell from the repository root. No display, account or network
is needed. Keep the printed directory. Use fresh output paths because
shell redirection truncates existing files.

```sh
set -e
export BLOOD_OFFLINE=1
src="$PWD/scaffold/latch"
out=$(mktemp -d)
printf '%s\n' "$out"
blood run scaffoldbuild.main --release -- --2d "$out/framewake"
blood build watchtrace.main --release -o "$out/watchtrace"
cd "$out"
env -i PATH= ./framewake new depot --template blank
export XDG_CACHE_HOME="$PWD/cache"
(cd depot && blood test --engine native)
cp "$src"/*.blood depot/game/
(cd depot && blood check && blood lint && blood build game.main --release -o ../latch)
```

The [blank template](../blank.md) supplies a clock test and local packages.
The six Blood files here are the additions written in the first blank
project. Copying them repeats that work without changing the generated
manifest, workspace or vendor tree.

## Record and explain the failure

Each character advances one tick. `L` loads, `G` toggles the gate, `B`
does both and `.` waits. A parcel moves from the entry to the gate on
the next tick. A free belt can accept another parcel after dispatch.
The first build used `const SENSOR_LAG: u32 = 1`. The last argument
recreates [its original recording](early.fwrn) with the corrected build.
The first comparison checks every byte against that earlier file.

```sh
./latch record L.G.GL.. 1 > broken.fwrn
cmp "$src/early.fwrn" broken.fwrn
./latch first < broken.fwrn
./latch explain 2 < broken.fwrn
./latch trace 2 < broken.fwrn > cause.json
./watchtrace changes < cause.json
./watchtrace follow 3 < cause.json
```

`first` watches for the first dispatch event. Check `hit` before reading
the stop. Here the stop is boundary 3, with **Gate closed · 1 shipped**.
Tick 2 produced it. The played mask is 2, the gate command.

Follow the observed decisions in [the saved report](cause.json).

1. **#3 Count shipment** changes the conveyor counter from 0 to 1.
2. **#2 Release parcel** finds a parcel in slot 2 and a positive sensor reading.
3. **#1 Read gate** sees the gate open before the command and closed
   afterwards. Lag 1 uses the earlier reading.

To inspect the same JSON in an unmodified [offline Studio](../../studio/README.md#build),
open the project menu and choose **Field causes → Open file**. Load
`cause.json`. Select **#3**. Follow **#2** and **#1**. Studio labels
imported reports **unverified**. The Latch executable verifies the
recording by replaying it before generating this one-tick trace.

## Try a different rule

```sh
./latch try 2 0 < broken.fwrn > fix.fwtrial
./latch compare < fix.fwtrial
./latch explain 2 < fix.fwtrial
./latch trace 2 < fix.fwtrial > held.json
./watchtrace follow 2 < held.json
./latch frame 3 < broken.fwrn > before.png
./latch frame 3 < fix.fwtrial > after.png
```

`try 2 0` pauses at boundary 2 and sets the gate's sensor lag to zero.
The setting applies from spawn. The trial reads the closed gate on tick 2,
so **#2** returns false. There is no shipment to count.
Open `held.json` in **Field causes** to compare
[Before](studio-before.png) and [After](studio-after.png) in Studio.

Each CLI invocation opens one session with run number 1. A cause ID
identifies a decision within that report. When collecting reports, keep
the file identity with the ID. For example, `cause.json` and `held.json`
both have a decision #2 at tick 2, with opposite results. Studio replaces
the whole report when you open another one.

In the comparison, read `observed.fields.first` for the first visible
state change and `observed.facts.first` for the first event difference.
The earlier change in `observed.snapshots.first` is the rule edit itself.

| Compared by the session | Observed result |
| --- | --- |
| Source checkpoint | Lag changes from 1 to 0 at boundary 0. No later snapshots were recorded. |
| Inputs, ticks 0–7 | All eight masks match. |
| Fields, boundaries 0–8 | First difference at 3. Conveyor field 1 is 1 in Original and 0 in Trial. The parcel waits in slot 2. Only boundaries 3 and 4 differ. |
| Ordered events, boundaries 0–8 | Original dispatches at 3. Trial dispatches at 5 when the gate reopens. Both dispatch again at 8. |

## Discard, repeat and keep the fix

```sh
./latch discard < fix.fwtrial > restored.fwrn
cmp broken.fwrn restored.fwrn
./latch try 2 0 < restored.fwrn > accepted.fwtrial
cmp fix.fwtrial accepted.fwtrial
./latch keep < accepted.fwtrial > fixed.fwrn
./latch first < fixed.fwrn
./latch check < fixed.fwrn
cmp "$src/hold.fwrn" fixed.fwrn
./latch record L.G.GL.. > current.fwrn
cmp fixed.fwrn current.fwrn
(cd depot && blood test --engine native && blood test --engine native --release)
```

`discard` reopens the pair and sends the workbench's `Discard` command.
The session returns to its original selection and future. A standalone
recording stores no selection. Comparing `restored.fwrn` with `broken.fwrn`
checks all 1,240 original bytes. The [session test](latch_tests.blood) also
checks the bookmark.

`keep` exports the trial as a standalone recording. Keep the source change
separately. The [default rule](belt.blood) now sets `SENSOR_LAG` to 0.
`check` requires that setting and replays the complete recording. It accepts
[the saved fix](hold.fwrn) through boundary 8 and rejects the old one-tick
setting. The native test checks handwritten expectations at each boundary.

To see the test fail, change the sensor line to `let sampled_open = before.open`
in a disposable copy of `depot/game/belt.blood`. Leave the setting at 0.
The gate test fails on the slot at boundary 3. Rebuild the executable and
`./latch check < fixed.fwrn` also fails, even with matching settings.

## Repeat in two clean directories

Use Python 3 for the JSON checks. Run this from the repository root.

```sh
bash scaffold/latch/check.sh
```

The [check](check.sh) creates two independent projects with the same
generator, empty generator search paths and separate fresh compiler
caches. It runs the native tests in development and release, compares
the checked-in recordings, trace and frames, checks the stops, input,
decisions and first field difference, then compares the two output
directories byte for byte. It deletes its temporary directories on exit.

## What the game supplies

- [The rule](belt.blood) owns the gate, parcel position and counter.
  [The renderer](paint.blood) draws a selected pose with the local
  `draw` package. Neither needs host capabilities.
- [The adapter](session.blood) declares the conveyor (1/1) and gate
  (1/2), their fields and the editable sensor lag. It implements
  `workbench.Game` and `workbench.Trace`. An explanation repeats the
  production step and checks its result against the recorded pose.
- [The trace](trace.blood) links the sensor, release and counter with
  `inspection.Causes`. [The command-line host](main.blood) passes the
  game's recordings and stamped commands to [the existing session](../../studio/session/session.blood).
  It accepts up to 1,024 masks. A refused command exits 1. A failed
  output write exits 2. Discard partial output.

The shared tool change is [a blank generator template](../blank.txt).
The earlier templates all include sample games. The editor, session,
recording format and `watchtrace` reader are unchanged. A blank project
has no Studio module, `wake` or presets. Start with the
[Studio project](../sled/README.md) if you want them.
Use Latch for its recordings and regression, and **Field causes** for its JSON.
