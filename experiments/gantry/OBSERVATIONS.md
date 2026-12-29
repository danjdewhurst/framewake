# Historical observations

A GTRY or [GSCN](SCENE.md) file records how to run a trial. Save a GOBS
file **before** changing the code if you want to know what the old build
actually saw. The capture includes the whole recording. Keep the original
if you want to open it directly in a compatible player. The terminal tool
can recover a recording from the capture.

## Compare builds

Run these commands in a [Gantry build](README.md#build-and-run). Use new output
paths. Redirecting into the input path would truncate it before the CLI
can read it.

```sh
./yardcli --record-scene 12 3 > held.gscn
./yardcli --observe held.gscn > held.gobs
./yardcli --retry held.gscn 4 > delivered.gscn
./yardcli --compare-observations held.gobs delivered.gscn
./yardcli --explain-observations held.gobs delivered.gscn
```

The stored run is on the left. The new run is on the right. The trace
first differs at boundary 1 because it includes the grace rule. The
courier first differs at 33. All colliders match through 92. The 1,194
remaining boundaries of the delivery have no partner. They are unknown.

## Replay after a rebuild

Use the old binary for `--observe`. After the rebuild, the capture alone
is enough to try the same route. Run the new binary in the directory
containing `held.gobs`. Choose unused output names.

```sh
set -C
./yardcli --replay-observations held.gobs > rebuilt.gscn
./yardcli --explain-observations held.gobs rebuilt.gscn
./yardcli --retry rebuilt.gscn 4 > retry.gscn
./yardcli --explain-observations held.gobs retry.gscn
```

The first command validates every stored row and runs the embedded recipe
on the current build. It writes a current GSCN even for a capture made
from a GTRY. The original grace, controls and ordered edits survive,
including unused controls after a fall. The new run may stop earlier or
later. Only the old capture describes what happened on the old build.
Keep it for both comparisons.

If the capture is damaged or incompatible, an edit fails or the new run
ends before an edit, the command exits with an error and writes no scene.
Shell redirection can still create an empty file. A write error can leave
a partial file. Check the exit status before opening the result.

In Blood, `SceneRun.replay_observations(bytes, mut ids)` returns an
independent run at its final reachable boundary or `.None`. Supply the
same identity source you use for other scenes. The operation keeps only
one expanded observation row while validating the capture.

Historical comparisons require equal controls and edits. Grace may differ.
To compare two different edit lists or controls on today's build, use
[`--explain`](headless/README.md#explain-two-recordings) with two recordings.

## Inspect the original jump

Use `held.gobs` from the first example. These commands read the old
values directly. They work even if the current course cannot accept the
recorded edits or the new run stops before the selected boundary.

```sh
./yardcli --trace-observations held.gobs 32 37
./yardcli --inspect-observations held.gobs 37
```

The trace uses the [same columns](headless/README.md#trace-a-jump) as
`--trace`. At boundary 37 the incoming input is 36. The raw buttons are
17. The courier pressed jump but had no grace left. The trace reports
`eligible=false` and `launch=none`. The buffer now holds three ticks.

The second command lists every recorded field at one boundary. Look for
`Trace before.grace=0`, `Trace input.jump=1` and `Courier pending=3`.
The held lift has `Collider 1 delta.y=0`. Collision IDs are in ascending
order. A removed collider has no entry. At spawn the only trace field is
`Trace incoming=0`. The [layout](#expanded-row) gives units and offsets.

Both commands validate all rows before printing any result. First and
last are inclusive. A bad last row invalidates even a request for spawn.
The last addressable boundary is the end of the observed run. It can be
earlier than the end of the controls.

In Blood, `ObservationReader.open(bytes)` borrows a capture and returns a
cursor at spawn or `.None`. Keep the bytes alive. Use `seek(boundary)` to
move through the stored deltas. A forward scan expands each new row once.
A backward seek starts again at spawn. An out-of-range seek leaves the
selection intact. Read `actor()`, `trace()` and `control()` for the current
boundary. To inspect an individual word, pass its `ObservationField`
and an optional collision ID to `value`. For example,
`r.value(.Collider(13), .Some(1))` is the lift's next Y displacement.
Use `.None` for the ID on courier and trace fields. Missing values return
`.None`. No live scene or identity source is required.

## Read the first change

`--explain-observations` prints the same comparison and appends one line
per changed group. For this jump it adds two lines.

```text
Courier first change at boundary 33, field=grace, recorded=3, current=4.
Trace first change at boundary 1, field=rules.grace, recorded=3, current=4.
```

Read the boundary on each line. The groups always print in courier,
trace, collider order. The first difference in each group is the earliest
shared boundary where any of its fields differs. A match through the shared
interval produces no extra line. This identifies a difference in the
recorded data. It cannot establish the cause of a later change.

For ties, take the lowest [word offset](#expanded-row) in that group.
For colliders first take the lowest differing collision ID, then the
lowest offset within its record. A missing ID reports `field=present`
with `1` on the side that contains the body and `absent` on the other.
Coordinates, velocities, carry, horizontal inputs, displacements and
physical rule parameters use signed values. IDs and masks stay unsigned.

In Blood, call `run.observations(mut ids)` and then either
`current.compare_observations(bytes, mut ids)` for the summary or
`current.explain_observations(bytes, mut ids)` for both. In the latter
result, `report` contains the summary. Inspect `first.courier`,
`first.trace` and `first.collider` for optional changes. Each change has
a boundary, a field with a `name()`, an optional collider ID and two
optional integer values. Only a missing body has a missing value.

Each successful operation consumes a
fresh stage ID and leaves the caller's paused selection, handles, incoming
step and recipe intact. Capture plays the whole recipe in a private stage
on the capture build. Comparison reads each historical row and runs only
the current side. It never executes the old rules. Neither operation
runs in the gameplay tick. A failed validation returns no report. The CLI
exits nonzero and writes no result on input errors. Discard a partial file
after a write failure.

## GOBS version 1

All integers are little-endian. The maximum length is 89,495,304 bytes.
The final CRC-32 is the IEEE checksum used by GSCN.

| Offset | Bytes | Field |
| --- | ---: | --- |
| 0 | 4 | ASCII `GOBS` |
| 4 | 4 | Format version, 1 |
| 8 | 4 | Embedded recipe byte length, N |
| 12 | 4 | Last reached boundary, E |
| 16 | N | Complete GSCN with its own CRC, including all controls, grace, revisions and edits |
| 16 + N | variable | E + 1 delta rows in order, starting with spawn |
| Last 4 | 4 | CRC-32 over all preceding bytes |

A scripted GTRY becomes a GSCN with zero edits. E is at most 36,000 and
cannot exceed the control count. Edits for input t appear at boundary
t + 1. No edit can follow the last reached input.

Each row has 602 unsigned 32-bit words after expansion. Signed fields
use their two's-complement bits. The first row starts from zeros. Each
subsequent row starts from the previous row. For each group of up to 32
consecutive words, write one u32 mask, then the replacement u32 values
for set bits from low to high. Bit 0 addresses the group's first word.
The last of 19 groups has 26 words. Its upper six bits must be zero.
A replacement must differ from the previous value. A row takes 76 to
2,484 bytes. There is no alignment padding.

### Expanded row

Ranges below include both endpoints. Each vector is XYZ and each box
is its low corner followed by its high corner. World distances use 36,000
grid units per metre. Velocities use units per second. A boolean is 0 or 1.

| Words | Contents |
| --- | --- |
| 0–13 | Controller state. Bounds, velocity, signed integration carry, grace left, buffered press ticks left |
| 14–17 | Tick as low and high u32, collected cell mask, status |
| 18 | Incoming step present. Zero at spawn, one everywhere else |
| 19–89 | Incoming step. All zeros at spawn |
| 90–601 | 32 records of 16 words in ascending collision ID order, then zero records for empty space |

The incoming step uses offsets from word 19.

| Offsets | Contents |
| --- | --- |
| 0–13 | Previous controller state |
| 14–16 | Horizontal input X, Z and jump press |
| 17–22 | Support ID, support delta, eligible, launch (0 none, 1 press, 2 buffer) |
| 23–28 | Acceleration vector and requested displacement |
| 29–37 | Resolved bounds and displacement |
| 38–43 | Low and high contact IDs on X, Y and Z |
| 44–48 | Up to four trigger IDs in increasing order with zero padding, then walked off |
| 49–62 | Resulting controller state |
| 63–70 | Speed, acceleration limit, jump speed, gravity, grace, buffer, filter layer and mask |

Each collider record holds its ID, kind, index, trigger flag, layer,
mask, world bounds, delta and scripted shuttle flag. See the
[scene format](SCENE.md) for tile kinds and edit order. Storage slots,
live handles, recording keys and the camera do not enter the comparison.

### Compatibility and validation

The reader accepts the current simulation and course revisions and the
original 1/1 pair. Both must use the layout and input semantics above.
The ordinary GTRY and GSCN loaders still require their own exact revisions.

The reader checks both checksums, bounds, lengths, canonical deltas, row
order, state layout, trace continuity, input axes and press, grace,
collider order and padding. Each resolved step must move both corners
of the courier by the recorded displacement. Support and contact IDs must
name solids in that row. Trigger IDs must name triggers. The reader checks
all old rows after a new fall before it returns a report. The new run must
accept the complete edit list. These checks do not prove that the old
physics or edits were correct. A CRC detects accidental damage. It cannot
authenticate a file.

Keep the source revision with any capture you plan to investigate.

The [verification runs](bench/README.md#historical-observations) check
revised code, malformed files, cross-host equality and a ten-minute
recording with 512 edits.
