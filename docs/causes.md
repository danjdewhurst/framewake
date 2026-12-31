# Why did the runner lose health behind a wall?

In Watchpost, both sentries see the runner at X 4 on tick 2. A shot
marks its target for four ticks. By tick 6 the runner has reached X 7.
The wall now blocks sight, but the runner must also duck to escape a
marked shot. The west sentry takes 20 HP. The east sentry takes 30 HP.

## Follow the hit in Studio

[Build Studio](../studio/README.md#build) and open `target/framewake.html`
offline. Finish any live take. Open the project menu next to the logo and
choose **Field causes**. This pauses Crossing and keeps both runs intact.

1. Choose **Watchpost · Hit in cover**. Under **Changes**, select **#6**.
   Follow the links from the health loss to the hit test, sight check and
   firing rule. Each step shows the entity, input tick, inputs and result.
   Use **Back** to return to the write.
2. Select **#9**. The two hits have the same tick. Only the second path
   leads to the east sentry. The medkit at **#11** is a separate action.
3. Choose **All** to include queries, unchanged writes and inferences.
   Search by entity name, birth run and serial (`1/3`), component, field,
   system or sequence (`#9`). Select a result with Enter or a tap.
4. Choose **Watchpost · Duck in cover**. Both hit tests now return false.
   The runner still has the kit. Both runs end with 100 HP, but at
   boundary 7 the hit run had 50 HP and the duck run had 100 HP.

![After — the first health loss and its four observed decisions](causes-chain-after.png)

The orange **Inferred** estimate at #7 asks what a different button could
have done at the same position. It points back to the observed write.
Only the separate duck run tests that input. The rule text comes from the
game author. It describes the rule and adds no observations.

**Open file** accepts a Watchpost recording or a field trace from any
instrumented game. **Replayed here** means Studio ran Watchpost locally.
**Imported … unverified** means Studio checked the JSON structure and
references. The author supplied the observations. A rejected file keeps
the preceding report. **Save JSON** writes the complete retained trace,
including records hidden by the filter. It contains game data and inputs.
Check these before sharing. Closing the panel keeps the trace in memory
until the page reloads or another trace replaces it.

## Reproduce the result offline

Use Blood 0.0.25 and Clang in the source checkout. The CLI uses standard
input and output. Use a fresh directory to keep the original recording.

```sh
set -e
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
mkdir -p target
out=$(mktemp -d target/causes.XXXXXXXX)
blood build watchtrace.main --release -o "$out/watchtrace"
"$out/watchtrace" record 1 '...RRR.H' > "$out/hit.fwrn"
"$out/watchtrace" record 2 '...RRRDH' > "$out/duck.fwrn"
"$out/watchtrace" trace < "$out/hit.fwrn" > "$out/hit.json"
"$out/watchtrace" changes < "$out/hit.json"
"$out/watchtrace" follow 9 < "$out/hit.json"
"$out/watchtrace" trace < "$out/duck.fwrn" > "$out/duck.json"
"$out/watchtrace" changes < "$out/duck.json"
```

`record RUN BUTTONS` takes a fresh nonzero run ID and up to 64 inputs.
Each character advances one tick. `.` waits, `L` and `R` move one tile,
`D` ducks and `H` uses the kit after both shots resolve. No input is
accepted after death, arrival at X 12 or tick 63. Try `...RRRH` to heal on
the hit tick. Every boundary then has 100 HP. The three writes still appear.

`changes` lists each observed change with the subject, field, producer
and `decision.sequence`. Pass that sequence and the **original trace**
to `follow`. Read `steps` from effect to cause. Each step pairs the
typed decision with its declarations. The hit run gives these paths.

| Write | Input tick | Health | Sequence from effect to origin |
| --- | ---: | --- | --- |
| West shot | 6 | 100 → 80 HP | #6 Damage → #5 Hit test → #2 Visibility query → #1 Firing rule |
| East shot | 6 | 80 → 50 HP | #9 Damage → #8 Hit test → #4 Visibility query → #3 Firing rule |
| Medkit | 7 | 50 → 100 HP | #11 Medkit |

The full [JSON report](../inspection/cause_report.blood) has
`framewake_causes` set to 1. The interval starts at `origin.boundary`
and excludes `end`. Read `entries` in sequence order. A decision's
`output.entity` and `output.field` select a field in `subjects`.
`system` selects a producer in `systems`. Match `inputs` to the producer's
parameters by position. `before` is null for a query. The new value or
query result is `output.value`. For example, `{"I32":{"0":50}}` means
50 as a signed 32-bit integer. `evidence` is `Observed` or `Inferred`.

### Know where the chain stops

`trace [LIMIT [FIRST]]` retains the last `LIMIT` decisions from input
tick `FIRST` onward. Defaults are 64 and 0. Try the other Studio examples
or run these commands in the same shell.

```sh
"$out/watchtrace" trace 7 < "$out/hit.fwrn" > "$out/short.json"
"$out/watchtrace" follow 6 < "$out/short.json"
"$out/watchtrace" trace 64 6 < "$out/hit.fwrn" > "$out/late.json"
"$out/watchtrace" follow 2 < "$out/late.json"
```

- `{"Recorded":{"0":5}}` points to sequence 5 in this trace. Its array
  index is `5 - evicted - 1`. Never use the neighbouring record as a cause.
- `Root` means the game declared this decision to be the start of a chain.
- `{"Evicted":{"0":2}}` means the ring reused #2's slot. The short trace
  evicted four decisions. Following #6 stops after #5. Selecting an
  evicted sequence directly returns no steps and an explicit `stop`.
- `Missing` means the game lacks a recorded parent. Starting at tick 6
  leaves the earlier sight checks outside the trace. This new interval
  numbers the west hit #1 and its damage #2.

[See the evicted cause](causes-evicted-after.png) or
[follow the second shot on a phone](causes-touch-after.png).

### What replay verifies

[Watchpost](../recording/watchpost/run.blood) uses [FWRN](game-runs.md)
with game ID 3. The one-byte spawn snapshot `01` identifies the fixed
initial state. There are no later checkpoints in this short game. Each
tick records the button, ordered damage and repair events, and the runner's
health and X at the next boundary. The recorder runs with tracing off.

Replay starts at spawn even for a late trace. It reproduces and compares
the entire file byte for byte before publishing any decisions. This checks
the saved observations. The decision chain comes from replay. The file
does not record every intermediate value or pending shot. A JSON report
alone cannot restore a game. Other games need their own replay adapters.

## Trace a field in your game

Add `Dep { name: "inspection" }` to your package. No capability is needed.
Use the [Blood API](../inspection/causes.blood) with the existing
[inspection schema](inspection.md). See the [Watchpost declarations and
capture calls](../recording/watchpost/evidence.blood) and
[standalone tests](../inspection/causes_tests.blood).

1. Declare the roster and fields. Give each `Producer` a unique nonzero
   ID, a name and up to four ordered, typed parameters. A rule is optional.
   If names repeat, Studio shows the producer IDs beside the names.
   Reserve `Causes.new(move schema, move systems, origin, limit)` before
   play. The origin stamp names the versions, run, first tick and revision.
2. Keep the trace outside saved game state. Pass the input stamp and a
   `Decision` to `record` in simulation order. Supply the output row, old
   value for a write, inputs, evidence and one explicit parent. Use
   `.From(id)` to carry the returned `CauseId` across ticks. Use `.Root`
   for an independent decision or `.Missing` for unavailable evidence.
   Match a delayed action to the query that scheduled it. Watchpost
   checks the due tick, so resuming a paused trace cannot attribute a
   new hit to a shot that already landed.
3. A rejection leaves the buffer and sequence unchanged. Check the result.
   Invalidate incomplete diagnostics without changing gameplay. The game
   chooses which rules to instrument. Watchpost records ready firing
   rules, their sight checks, impacts, health writes and dodge estimates.
4. Use `writes(entity, field)` for observed writes, including unchanged ones.
   Use `resolve(id)` to distinguish a retained, missing or evicted record.
   Read a retained record with `get(id)`. Start a new trace on roster
   changes, seeks and edits. Use a fresh run or revision to prevent stale
   IDs from matching another capture. IDs are local to their origin.
5. Outside the tick call `encode(name, .Live, end)` or use `.Replay`
   after replay. Read with `CauseReport.decode`, `changes()` and
   `follow(sequence)`. An invalid or future sequence returns `.None`.

The ring holds 1–1,024 decisions. It reserves storage once. Reports allow
up to 64 producers, 256 fields across all subjects, 96 UTF-8 bytes per
label or unit and 256 per rule. The independent JSON limit is 262,144
bytes. If a dense report exceeds it, `encode` returns `.None`. Use a
smaller window. Watchpost recordings are limited to 65,536 bytes. Studio
refuses integers outside JavaScript's exact range. Native callers can use
the full `u64` range. The CLI exits 1 for invalid input and 2 for a failed
output write. Discard partial output.

## Verify the example

Run these commands after building Studio and the CLI. The last two need
Node.js with `node:zlib` CRC32 support, then Python with Playwright and
installed Chrome. They read the local HTML with networking disabled.

```sh
blood test inspection recording/watchpost studio/causes --engine native --release
"$out/watchtrace" profile
node studio/causes/test.mjs "$out/watchtrace"
python3 -IB studio/causes/play_test.py "$out/watchtrace"
```

The [profile](../recording/watchpost/cli/profile.blood) runs `...RRR.H`
and 56 waits. It compares the entire runner, pending shots and events
after each tick. Each timed interval covers 64 production steps and copies
the samples into reserved storage. It excludes setup, comparison, FWRN
recording, JSON, I/O and display. After two warmup rounds it alternates
the order and reports the median of nine rounds of 512 runs per mode.

One Linux x86-64 release run on a 12-vCPU KVM guest reporting an AMD Ryzen
7 3800X took 845 ns per 64 ticks with tracing off and 3,111 ns with it on.
The 16-slot trace recorded 37 decisions and evicted 21. After warmup the
calling thread counted zero heap allocations and zero buffer copies in
both timed paths. These timings cover only this small workload.

### Studio captures

The synthetic harbour project is paused at boundary 38 in both versions.

| Project menu | Before | After |
| --- | --- | --- |
| Desktop, 1280 × 820 | [Before](causes-menu-desktop-before.png) | [After](causes-menu-desktop-after.png) |
| Touch, 390 × 844 | [Before](causes-menu-touch-before.png) | [After](causes-menu-touch-after.png) |
