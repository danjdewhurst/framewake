# Keep a game run across builds

Use [recording](../recording/run.blood) to retain the original observations
and inputs. A game supplies a complete initial snapshot, later checkpoints
and a codec for its own controls. The reader can still show evidence when
the current game no longer accepts the save.

[Typed Replay](replay.md) remains available for in-memory checkpoints.
FWRN is a separate format. Existing Mote, Crossing and 3D files keep their
own readers. [Game projects in Studio](../studio/PROJECTS.md) also use
FWRN. They have a different game schema from the Pond example below.
The Pond example below stays in one level. To record the
player across a level change, see [Mote and Crossing round trips](scenes.md)
and the [two-build checks](scenes.md#reproduce-the-checks).

## Try a run offline

From the checkout root with Blood 0.0.25 and Clang, run

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build pond.main --release -o "$out/pond"
"$out/pond" record > "$out/original.fwrn"
"$out/pond" read 72 < "$out/original.fwrn"
"$out/pond" seek 72 < "$out/original.fwrn"
"$out/pond" fork 71 2 < "$out/original.fwrn" > "$out/trial.fwrn"
"$out/pond" read 72 < "$out/trial.fwrn"
"$out/pond" seek 124 < "$out/original.fwrn"
```

The [Pond adapter](../recording/pond/game.blood) runs Mote's production
step for 124 ticks. Its one-slot world holds a light pulse after each
pickup. Seed 712 sets the pulse lifetimes. The first pulse has serial 14.
It appears at boundary 26 and expires at 40. Serial 15 reuses the slot at
72 and expires at 92. Serial 16 appears at the win at 124.

- `read` validates the whole file and reports historical data. It runs no
  game code. `header` identifies the owner of the file. `at` identifies
  the producer of this observation, including inside a copied prefix.
  `incoming` contains the controls that led here. At zero it is empty.
- `seek` first replays the whole file from the saved origin. It checks
  the recorded evidence through `checked_through`, then restores the
  selection. `reconstructed` comes from the current executable. `unknown`
  counts boundaries without fields, events or snapshots. An observation
  missing from the file stays unknown even if the new game supplies it.
- `fork 71 2` copies the prefix through boundary 71 into run 2. It steers
  left on tick 71, then uses the remaining recorded controls. At 72 the
  original X is 168 and the trial X is 164. Use a fresh increasing run
  number each time. Discard the trial to return to the untouched original.

The program writes only to standard output. Use new filenames. Shell
redirection can truncate an existing file before the program runs.
Success exits 0. Invalid arguments, refused recordings and failed reads
exit 1 without a result. A failed output write exits 2. Discard partial
output. The demo limits input to 20,000,000 bytes and 36,000 ticks.

### What was observed

Pond uses game ID 1 and the [inspection](inspection.md) keys. Each tick's
input is an ordered list of distinct direction bytes. Left, right, up and
down use 1, 2, 3 and 4. Opposite buttons survive recording. Event 1 names
the lantern just lit. Event 2 names the winning spirit. Both carry value 1.
A birth or removal in the same tick has its own position in the fact list.

| Subject | Serial | Field 1 | Field 2 | Field 3 |
| --- | ---: | --- | --- | --- |
| Spirit | 1 | X in px | Y in px | All lit |
| Lanterns | 11–13 | Centre X in px | Centre Y in px | Lit |
| Current pulse | 14–16 | X in px | Y in px | Ticks left |

The [game snapshot](../recording/pond/snapshot.blood) saves tick, origin
run, position, lantern bits, random state and pulse presence. A live pulse
adds its birth key, lantern and expiry. The game reconstructs slot
generations from pickups and positions from the compatible lamp layout.
No native handle enters the file. There are eight snapshots, from zero
through 112 every 16 ticks. Hidden random state between snapshots, display
timing, rendered frames and audio are unobserved.

## Add a game

Include `inspection` and `recording` in the workspace and add each to the
game's package dependencies. Neither package needs capabilities. See the
[adapter](../recording/pond/game.blood), [writer](../recording/pond/run.blood)
and [order-sensitive counter](../recording/run_tests.blood).

1. Assign nonzero game, build, schema, content and run IDs. Version the
   meanings of controls, saved data, rows and events with the schema.
   Keep the content for that revision. Set a nonzero checkpoint interval.
   Give each random stream a distinct, increasing nonzero ID. Zero is a
   valid seed. Save continuing stream state in the game snapshot.
   Include pending work and queued events that can affect a future tick.
2. Reserve `Limits` for the entire run. `ticks` excludes boundary zero.
   `data` counts input and snapshot bytes. `facts` and `fields` count
   individual entries. Include the initial roster and fields. Call
   `Run.start(header, seeds, limits, initial)`. Supply a nonempty canonical
   snapshot at zero and every interval, and empty snapshot bytes elsewhere.
3. Record the starting roster as `Created` facts. Allocate strictly
   increasing, nonzero serials within each birth run. A birth uses the
   run producing this tick. Remove an entity only once. Emit events with
   nonzero kinds and either a live entity or no subject. Order a subject's
   final event before its removal. A surviving entity keeps its key.
4. Supply typed `inspection.Row` values for live entities after these
   facts. Sort by birth run, serial and nonzero field ID. Emit each key
   once. Mark each complete domain in `Coverage`. A covered empty list is
   evidence of absence. For unknown fields or events, clear that flag and
   omit those entries. Always supply all creations and removals.
5. Advance a disposable candidate. Call `run.record(tick, inputs, after)`
   with one ordered byte batch per successful tick, including neutral
   ticks. Gaps, overwrites, bad identities and exhausted capacity leave
   the previous recording intact. Commit the game only after success.
   Keep host effects, encoding and file access outside the tick.
6. Call `run.encode()` to export. Bound the input read before calling
   `Run.decode(bytes, limits)`. This builds a separate read-only history.
   It checks the envelope, counts, order, keys, coverage and exact end.
   `run.unknown()` counts the gaps in each optional domain.
   `run.at(boundary)` borrows its evidence. Treat game bytes as opaque
   until the game validates them. A CRC detects accidental damage. It
   cannot prove provenance or the truth of a historical observation.
7. Implement [recording.Game](../recording/replay.blood). `load` must
   return a fresh candidate, validate game invariants and re-encode its
   state. At zero, also report the initial roster. `advance` gets the
   producer stamp, ordered controls and a save flag. Execute the real
   step. `observe` returns the result. These calls must have no external
   side effects. Never copy an expected result into the candidate.
   A nonzero checkpoint can restore state without replaying the incoming
   tick. In that case, report event coverage as unknown until the next
   step. Read the original facts with `run.at(n)` at any boundary.
8. Call `run.open<MyGame>(current_version, allow_old_build)`. Game,
   schema and content must match. Explicitly allow every other producer
   build, including ancestors. Opening compares every recorded domain on
   uninterrupted replay from zero. It also tests each checkpoint load.
   A refusal leaves the original available to read. The successful
   playback starts at the end. `seek(n)` loads the closest checkpoint and
   checks at most interval minus one inputs before replacing the selection.
   If a session consumes many cursors, pass a separate candidate to
   `run.verify<MyGame>(current_version, allow_old_build)`. It performs the
   same checks and takes ownership even on refusal. On success,
   `verified.run()` lends the immutable archive and `verified.seek(n)` creates
   a fresh playback at that boundary using the same game and target version.
9. Use `playback.fork(fresh_run, limits)` for an independent writable
   prefix. The owner manages the run namespace across sibling branches.
   After success, `playback.into_game()` transfers the selected game.
   Keep original handles outside it. Allocate fresh live inspection stamps
   for edits. Historical stamps always have revision zero.

[Run.compare](../recording/compare.blood) compares two archives without
simulation. Different games, schemas or content return `.None`. Check
`same_seeds` separately. Inputs count ticks. Lifecycle counts boundaries
with matching births and removals. Facts also check events and their order.
The report counts same, changed and unknown for each domain and locates
the first and last change. Missing observations and unpaired tails count
as unknown. An equal final state cannot erase an earlier change.

For a known, trusted checkpoint, [paired Motion and Crossing](../rebuild/README.md#resume-two-active-runners)
use `Run.copy_prefix(boundary, fresh_run, build, limits)`. It copies
observations and restores the roster without executing the previous rule.
The game validates the handoff and owns the suffix replay. Copying alone
makes no claim that a new build can reproduce past steps. Use `Run.open`
for full verification.

## FWRN version 1

All integers are little endian. Counts and lengths are unsigned 32-bit
words. Signed fields use two's complement. No padding is present.

| Offset | Value |
| ---: | --- |
| 0 | Four bytes `FWRN`, then version 1 as u32 |
| 8 | Game, build, schema and content as four u32 values |
| 24 | Owner run as u64 |
| 32 | Interval, stream count, ticks, total data bytes, facts and fields |
| 56 | Stream ID u32 and seed u64 per stream |

Next come `ticks + 1` boundaries in order. Each has producer run u64,
producer build u32, flags u8 (bit 0 fields, bit 1 events), then four
counts for input bytes, snapshot bytes, facts and fields. Higher flag
bits must be zero. Producer runs never decrease. One run has one build.

Read the facts, fields, input bytes and snapshot bytes in that order.
An entity key is two u64 values, birth run then serial.

- A fact starts with a byte and a key. Tags 1 and 2 mean creation and
  removal. Tag 3 adds a u32 event kind and i64 value. Only a game-wide
  event uses the all-zero key.
- A row starts with a key, field u32 and tag byte. Tags 1 to 4 carry
  i32, u32, a single 0 or 1 byte, or an asset. An asset stores nonzero
  project, ID and revision as three u64 values.

The file ends with a u32 CRC32 over every preceding byte. The library
caps one run at 64 streams, 1,000,000 ticks, 67,108,864 game bytes,
1,000,000 facts and 1,000,000 fields. Use tighter host budgets. Decoding
also needs room for the index, typed entries, roster and temporary rows.
A game must bound the cost of its own snapshot loader and tick.

## Reproduce the checks

```sh
blood check
blood lint
blood test recording recording/pond --engine native
blood test recording recording/pond --engine native --release
blood test recording recording/pond --engine native --release --guard
python3 -IB recording/check_builds.py "$out/builds"
"$out/pond" profile
```

The [offline test](../recording/check_builds.py) builds two release
executables in temporary storage. It changes leftward speed in the second
copy. That build restores the original at all 125 boundaries. All 12
shared fields match the independent Mote inspector at every boundary.
With one left turn the builds first disagree at 72, X 164 versus 165.
All 53 remaining X observations through 124 differ. The second executable
still reads the first trial but refuses to resume it, even at boundary 1.

[The profile](../recording/pond/profile.blood) rotates four workloads.
Each process takes the median of nine rounds of 16 repetitions after two
warmups. The table shows the median of five processes on a shared Linux
x86-64 KVM guest with 12 vCPUs on an AMD Ryzen 7 3800X, Blood 0.0.25
`--release`. Each repetition checks every state against direct play.
The recorder also reproduces the exact file. Allocation and buffer-copy
counts are maxima on the calling thread after warmup.

| Measured work | Steps | Median ns | Heap allocations | Buffer copies |
| --- | ---: | ---: | ---: | ---: |
| Play 124 ticks with pulses and events | 124 | 4,040 | 0 | 0 |
| Same play plus capture and recording | 124 | 18,678 | 0 | 0 |
| Seek all 125 boundaries from zero | 7,750 | 611,802 | 875 | 0 |
| Same seeks with interval 16 | 918 | 101,288 | 875 | 0 |

The play timings include input processing and a reserved result trace.
Seeks visit every boundary once in the same nonsequential order. Each
loads a separate candidate and compares its suffix. Setup, initial full
verification, encoding, result checks, I/O and presentation are outside
the timers. Other hardware and host loads can give different timings.

The origin-only file occupies 42,858 bytes. With seven more saves it
occupies 43,209 bytes. This includes 618 bytes of game data, 13 facts
and 1,605 typed field observations. The two runs have identical controls,
events and fields. The additional saves cost 351 bytes.
