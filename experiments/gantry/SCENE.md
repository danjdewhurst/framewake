# Gantry scene recipes

A recipe starts with the standard course and actor at boundary 0. Before
control `t`, apply all edits with `at == t` in file order. For example,
removing a deck and then spawning a replacement with the same collision ID
at the same offset gives the replacement to that tick. A spawned deck
repeats its supplied delta, even if its ID used to name a shuttle.

`Recipe.valid`, `Recipe.encode` and `Recipe.decode` check structure only.
They check every stored edit and control, including any unreachable suffix.
Replay must check live conditions such as whether the target exists, an ID
is free, the stage has space and the actor can take the step. Validate a
candidate in a separate stage before replacing a live run. The file stores
no run IDs, handles, birth records or host state.

## Replay and recovery

Try [the headless example](headless/README.md#save-a-changed-scene).
Use one `SceneIds.new()` source across the live run, imports, seeks and
trials. Keep it alive while any of those runs exist. Run numbers increase
even if an attempt fails. Exhaustion rejects a new identity.

- Call `SceneRun.play(move recipe, mut ids)` or
  `SceneRun.decode(bytes, mut ids)` to simulate from spawn. The returned
  cursor is at the last reachable boundary. The run keeps all controls
  after a terminal result so a retry can use them. It rejects any edit
  that it cannot execute, including one beyond that result.
- Call `run.seek(t, mut ids)` from 0 through `run.end()`. Boundary t
  shows the incoming trace for input t−1, before any edits for t. There
  is no incoming trace at spawn. A matching cursor needs no work. Other
  seeks restore the checkpoint at or before the incoming input, then
  replay at most 120 controls in a scratch stage. This also recovers the
  trace when t itself is a checkpoint. In-memory births survive seeks.
  Opening a file or rebuilding a rule creates fresh identities.
- Call `run.advance(mut ids)` to play exactly one input from the cursor.
  The normal path advances the existing stage. When the next input has
  edits, it first copies that stage to reserved storage under a fresh
  run number. It replays the recorded births there. Only a successful
  batch and controller step replace the stage. An exhausted issuer can
  block an edit. A refused advance, including one at the end, keeps
  the cursor, trace and live scene. See the [jump trace](headless/README.md#trace-a-jump).
- Call `run.revise(grace, mut ids)` to build a separate trial. Drop it
  to undo the experiment. Call `run.encode()` to save the entire recipe
  at any cursor. A failed `run.open(bytes, mut ids)` leaves the active
  cursor, scene, trace and recipe intact. Success replaces the whole run.
  Keep the old file or use `decode` separately if you need to undo a
  successful replacement.

The [stage](stage.blood) starts with 23 bodies and holds 32. It rejects
missing removals, duplicate IDs, invalid solid overlaps and steps with
more than four distinct trigger hits. A failure anywhere in a batch
discards its candidate. The published stage sees none of the batch.

This format replays against compatible code and collision content. To
compare historical results, keep the old build or
[capture its observations](OBSERVATIONS.md) before replacing it.
The [private exchange test](bench/README.md#edited-scene-exchange) checks
the current Linux and WebAssembly builds. Try the
[stopped lift](README.md#inspect-a-stopped-lift) in either player.

## Drive a branch

Seek to a playable boundary below 36,000. Call `run.branch(mut ids)`
to copy the reached inputs, checkpoints, births and incoming trace.
The source keeps its recording, cursor and handles. The branch uses
fresh handles. It reserves later checkpoints before the first input.

Call `branch.record(bits, mut ids)` at the end of the branch. A successful
call advances one tick. The next scheduled edits still run before their
input, even when that input is the first one you supply. New spawns get
independent births. Branching again in memory carries the remaining
schedule forward. A rejected edit or step leaves the previous boundary
and recording intact. Try another input or discard the branch. Seeking
back for inspection pauses recording until you return to the end.

The branch can outlive the original fall. It can also end before a
scheduled edit. `branch.encode()` writes the full driven path at any
cursor. It omits future edits and unused inputs. Opening those bytes
cannot restore omitted events. Keep the original for another attempt.

The [terminal example](headless/README.md#drive-from-a-boundary)
drives a held lift through its first stationary step. With no new input
it saves the prefix just before the lift stops.

## Prepare a replacement over several updates

For an interactive host, keep the current run and its selection while
you prepare a candidate. A [ten-minute lift replay](bench/README.md#checkpoint-spacing-in-a-changing-scene)
can take several frames to rebuild. Use the same `SceneIds` issuer as
the source run.

1. Start with `SceneBuild.from_recording(bytes, mut ids)` for GTRY or
   GSCN, `SceneBuild.decode(bytes, mut ids)` for GSCN alone,
   `SceneBuild.begin(move recipe, mut ids)` for an owned recipe, or
   `source.prepare_retry(4, mut ids)` to change grace. These calls check
   the file or rule, reserve identities and set up storage. They return
   `None` if setup fails. No input has run yet.
2. Call `build.pump(120)` once per update. It processes at most 120
   controls. A control includes its entire edit batch and any checkpoint
   due afterward. The budget counts inputs. One input can have all 512
   edits, and a checkpoint allocates storage. Measure the time on your
   host. Zero checks status without advancing.
3. On `Pending`, keep the build for the next update. `build.position()`
   counts completed controls. `build.length()` includes controls beyond a
   fall. A build can be ready before it reaches that length.
4. On `Ready`, call `SceneBuild.finish(move build)` to take the validated
   run at its last reachable boundary. Seek it to the desired boundary
   before replacing the current run. Retain the original to support undo.
5. On `Rejected`, or to cancel at any time, drop the candidate. A failed
   edit cannot be resumed. Finishing a pending or rejected build consumes
   it and returns `None`. Reserved identities are never returned to the
   issuer. The paused source, its handles and its recording remain valid.

The immediate `play`, `decode`, `open` and `revise` paths complete the
same work in a single call. File reads, decoding, recipe copies and
disposal are outside the simulation budget.

## Player session

The offline players share the [session](playback.blood) and its
[view](view.blood). The players replay up to 480 controls per update
when loading or editing a scene. The browser shows
a [Cancel button](samples/progress.png) after 1,440 controls if work
remains, or while waiting for a slow file read. Esc cancels earlier too.
The count shows work completed. A fall can end the replay early.

- `yard_prepare(id, bytes)` opens GTRY immediately or prepares GSCN.
  `yard_retry(id, grace)` changes grace to a value from 0 through 8 ticks.
  A scene retry keeps the complete control and edit lists, including a
  trial hold or deck move. A later retry can reach inputs beyond an earlier fall.
- `yard_moving_support(id)` returns the current moving deck ID or zero.
  Pass that ID and the displayed boundary to `yard_hold(id, boundary, deck)`.
  The player checks both again and prepares a GSCN trial. The source can
  be GTRY or GSCN. The deck stops at its current position before the next
  input. The two edits follow any unrelated edits for that input.
- `yard_trial_hold(id, out)` writes the boundary and deck ID to exactly
  two u32 words and returns 1 for a published interactive hold. A grace
  retry retains this label. A pending operation leaves the published
  label in place. Keep, discard and import clear it. Without a trial
  hold or with an invalid buffer length, the call returns 0 and writes
  nothing. The label is local to the session.
- `yard_fixed_decks(id)` gives a bit mask of fixed decks available to
  move. Test bit `1 << deck` for a collision ID. The list takes account
  of edits scheduled for this input. A pending operation, active trial,
  full edit list or selection without a next input gives zero.
  `yard_shift_deck(id, boundary, deck, x, y, z)` checks the selection
  again. Supply signed whole centimetres. The offsets must fit in i32
  after multiplication by 360. A nonzero move queues the same two
  edits as [the terminal command](headless/README.md#move-a-landing-deck).
  Pump the candidate to check all reachable contacts and later edits.
- `yard_trial_deck(id, out)` writes the input, deck ID and X, Y and Z
  offsets in centimetres to exactly five i32 words. It returns 1 for
  a published interactive move. It returns 0 without writing otherwise.
  A grace retry or a jump edit retains the label. Keep, discard and
  import clear it. Saving records the new bounds, without a UI label.
- `yard_jump_targets(id)` returns a mask for the press that produced the
  current boundary. Mask value 1 allows the previous input, 2 allows
  the next and 3 allows either direction.
  Both inputs must have run and the destination must have no press.
  Call `yard_move_jump(id, boundary, direction)` with the displayed
  boundary and either 1 or 2. GTRY replays immediately. GSCN uses the
  same pump as a rule retry. The trial must reach the new press and
  apply all scheduled edits. It selects the boundary after the press.
- `yard_trial_jump(id, out)` returns 1 and writes the source and target
  **input offsets** to exactly two u32 words. It returns 0 without
  writing on any other length or without a published timing trial.
  Moving a press retains a trial hold or rule. Finish the trial before
  making another edit. The file stores the resulting controls, rule and
  scene edits. The timing label belongs to the session.
- These preparation calls and `yard_pump(id, budget)` return 0 for failure, 1 for
  success or the number of completed controls plus 2 while pending.
  Pump at most once per update. The budget counts candidate controls.
  With a GTRY original an edit trial also steps the script for each paired
  input until it finds a difference. A [saved pair](#inspect-a-saved-pair)
  runs the source throughout the shared interval. Publication can also seek each
  recording by up to 120 steps to restore the selected boundary.
  Zero polls a pending replay. An empty
  recipe can publish immediately on the first pump.
- While pending, read or save the previous run. Edits, seeks and a
  second load are refused. `yard_cancel(id)` returns 1 if it dropped a
  candidate. Cancellation and failure keep both visible histories intact.
- Use `yard_command(id, 7, 0)` to [drive a branch](#drive-a-branch)
  from a playable original in either format. Append one input at its
  end with `yard_command(id, 2, bits)`. Use values from 0 through 63.
  A zero return leaves the last good boundary intact. The original
  stays selected at the fork. Its ghost follows the trial cursor through
  the last shared boundary. The first change tracks courier state or the
  first unpaired boundary. It moves forward while new inputs match.
- Use `yard_command` to seek (1), discard (6) or keep (8). Keep makes
  the full driven scene a paused original. It drops unexecuted edits.
  Take control again to record more. Discard restores the source and
  its selection. New Run (3) or Demo (4) returns to GTRY after a trial.
- `yard_save(id, original, out)` writes the
  matching format. Reserve 68,800 bytes. Pass 1 for the source or 0 for
  the selected run. A GTRY source stays GTRY while a held trial saves
  as GSCN. Keep makes that scene the source. Discard returns to GTRY.

The hold requires a reachable input, room for both edits and a moving
deck under the courier. A pending operation, an existing trial or a
scheduled replacement or removal of that deck at the selected input
blocks the selection. A future edit may become unreachable after the
hold. In that case the entire candidate fails. The terminal command
can also name a deck away from the courier and explicitly target a
replacement scheduled for the selected input.

A scene can remove any authored body. A drawable replacement must
immediately follow a removal of the same ID at the same input.
For a moving deck, it must be the exact stationary copy at that
input. For a fixed deck, only the position can change. The
[filter](route_filter.blood) preserves the authored size, collision
properties and number label. Use the headless API for other spawns.

In `yard_view`, state word 62 is 1 for scene playback and word 63 then
gives the number of live bodies. This includes a GTRY file loaded for
comparison. Read the saved magic to identify its format. Indexes start
at zero. A removed body has nine
zero words at its [route position](../gantryart/README.md). The cell
mask records collections independently of which bodies still exist.
An edit before input 12 first appears at boundary 13.

For example, pause the four-tick demo at boundary 120. The first cell
has been collected. Its cyan trigger still appears in the
[web inspector](samples/collected.png) and the
[Linux inspector](samples/native-collected.png). Removing body 16
before input 120 clears that outline at boundary 121. It leaves the
first bit in the cell mask set.

Each prepared scene reserves one courier pose per possible boundary.
The track index gives the tick. A pose keeps the courier state, cell
mask, outcome and support ID. When edits are due, support comes from
the visible stage before those edits. The incoming step would describe
the replacement. For an edit trial word 28 gives the
first difference, the first unpaired boundary if only the lengths
differ, or −1. This comparison excludes traces and colliders. The
ghost follows the original course. Word 23 gives its original support
even if the trial deck is now above or below the ghost.
It disappears beyond the source end. Discard restores the exact source
selection, even if the trial was shorter.

## Inspect a saved pair

Pause the source and call `yard_compare(id, bytes)` with a second
drawable GTRY or GSCN file. An existing trial or pending operation
blocks comparison. File validation is synchronous. A return of 2
starts preparation. Pump it as above. The candidate's seek scratch
replays the source from spawn, including its edits. Each candidate
input costs at most one extra source step. The shared interval ends
at the earlier terminal or final boundary. The candidate continues
alone if it has more steps. Cancellation or rejection leaves the
source and its selection intact.

On success the candidate is visible at the source selection or its
own end, whichever is earlier. Seek with command 1. Word 28 now gives
the first shared courier difference or −1. The ghost stops at the
source end. Save with selector 1 for the source or 0 for the candidate.
Each keeps its original format and all its controls. Edits and Keep
are disabled. Command 6 drops the comparison and restores the source.

`yard_comparison(id, out)` returns 1 and writes exactly 12 i32 words
for a published pair. Otherwise it returns 0 without writing.

| Words | Meaning |
| --- | --- |
| 0 | Shared inputs and last shared boundary |
| 1, 2 | Unused controls after a terminal result, source then candidate |
| 3, 4, 5 | First and last differing input index, then count |
| 6, 7 | First differing button bytes, source then candidate |
| 8, 9, 10 | First changed courier, trace and collider boundaries |
| 11 | Lowest changed collider ID at word 10, or zero |

A missing index or boundary is −1. Input i produces boundary i+1.
Unpaired step counts are view words 49 and 24 minus report word 0.
They do not count as changes. Read a label once per changed group with
`yard_comparison_change(id, group, out)`. Groups 1, 2 and 3 select
courier, trace and collider. Reserve 64 bytes. A positive byte count
gives ASCII such as `bounds.lo.y -29340 > -28800` without a terminator.
A missing body reads `absent`. Zero means no change, an invalid query
or too little space. The browser bridge exposes the same operations
as `compare(bytes)` and `comparison()`.

## Edit from a pause

Use `SceneRun.from_recording(bytes, mut ids)` to start from either GTRY
or GSCN. The GTRY path validates the scripted recording, then replays its
controls on an editable stage. The original file remains valid in its
player. The edited trial encodes as GSCN.

Seek to the input you want to change. Call `run.edit(changes, mut ids)`
with an ordered slice of `Change.Remove(id)` and `Change.Spawn(tile)`
operations. A trial needs a nonempty batch, a reachable next input and
room for every edit in the 512-edit limit. At that input the old edits
run first, followed by the batch in the order supplied. Later controls
and edits stay in the recipe. The new trial opens at its own last
reachable boundary. The source stays paused, even when the trial fails.

`run.hold(id, mut ids)` uses the same operation. It targets the body
after any existing edits at that input and uses two edit slots. It
rejects a missing ID, a trigger or a stationary deck. Only the
replacement loses its motion.

`run.shift_deck(id, offset, mut ids)` translates an authored fixed deck.
Supply a nonzero `controller3d.V3` in grid units (36,000 per metre).
For example, `{ x: -54000, y: -18000, z: 0 }` matches the
[terminal example](headless/README.md#move-a-landing-deck). The
operation reads the position after earlier edits at this input.
It removes the deck and spawns its translated copy under the same
ID with a fresh birth. Both changes use the existing GSCN encoding.
Later spawns record absolute bounds, so they can supersede this move.

Each trial owns a copy of the earlier checkpoints and a fork of the
paused stage. Bodies born before the input keep their recording keys.
Spawns at the input or later have independent births, even for inherited
edits with matching IDs and serial numbers. A handle only works in its
own stage. Discard a trial by dropping it.

## Compare two attempts

`left.compare(right, mut ids)` uses two temporary stages. It starts
at spawn and replays through the shorter end, independent of the paused
cursors. It returns three `framewake.ReplayReport` values.

- **Courier** covers the full simulation state, including the controller
  state, tick, collected cells and result.
- **Trace** covers the incoming controller step, including rules, input,
  support, motion, contacts and the jump decision. Spawn has no step.
- **Colliders** compares world-space tiles, filters, deltas and scripted
  motion by collision ID. It ignores storage order, handles and births.
  The first field is the lowest differing ID at the first mismatch.
  The courier and trace use field 1 for the whole record.

Each count includes a boundary once, even when several fields differ.
First and last describe measured differences, including runs that later
agree. The unpaired tails count boundaries outside the shared interval.
They say nothing about agreement. Matching reports do not imply identical
input bytes or unreachable suffixes. The operation does not collect a
history of snapshots. See the [terminal example](headless/README.md#edit-a-recording-and-compare-runs).

`left.explain(right, mut ids)` returns a `SceneExplanation` with the same
three reports in `comparison`. The `first` values use the [historical
field order](OBSERVATIONS.md#read-the-first-change). Here `recorded` is
the left value and `current` is the right value. Both recordings run on
the current build. A missing collider has no value on that side.

If the last shared boundary is N, both sides ran inputs 0 through N−1.
For N = 0 the shared input range is empty. The optional `controls` field
counts different button bytes in that range and gives the first and last
input indices and both bytes at the first difference. A recording can
retain buttons after a fall. `unused_left` and `unused_right` count those
bytes separately for each recording. Neither side executes them.
See [two runs with the same landing](headless/README.md#explain-two-recordings).

## GSCN version 1

All words are little-endian u32 unless marked signed. There is no padding,
even when the controls leave an edit unaligned.

| Byte offset | Field | Required value |
| --- | --- | --- |
| 0 | Four ASCII bytes | `GSCN` |
| 4 | Format version | 1 |
| 8 | Simulation revision | 1 |
| 12 | Collision course revision | 1 |
| 16 | Control count N | 0 through 36,000 |
| 20 | Jump grace in ticks | 0 through 8 |
| 24 | Edit count E | 0 through 512 |
| 28 | N individual control bytes | 0 through 63 |
| 28 + N | E edits | Nondecreasing input offsets |
| After the last edit | IEEE CRC-32 | Covers all preceding bytes |

The simulation and course revisions and the six control bits have the
[same meanings as in GTRY](TAPE.md). Reject unknown versions, missing or
extra bytes and checksum errors. With S spawns the exact length is
`32 + N + 12 * E + 52 * S` bytes. The maximum is 68,800 bytes.

## Edit records

Each edit begins with three words in order.

| Byte offset in edit | Field | Required value |
| --- | --- | --- |
| 0 | Input offset `at` | Less than N |
| 4 | Tag | 0 removes, 1 spawns |
| 8 | Collision ID | Nonzero |

A removal ends here. A spawn continues with the following words.

| Byte offset in edit | Field | Required value |
| --- | --- | --- |
| 12 | Tile kind | 0 through 4 |
| 16 | Tile index | 0 through 4 for kind 2, any u32 otherwise |
| 20 | Filter layer | Any u32 |
| 24 | Filter mask | Any u32 |
| 28 | Lower corner | Three signed i32 words, X, Y, Z |
| 40 | Upper corner | Three signed i32 words, X, Y, Z |
| 52 | One-tick delta | Three signed i32 words, X, Y, Z |

Kinds 0 and 1 are solid. Kinds 2 through 4 are triggers. This determines
the trigger flag exactly. Encoding rejects a contradictory flag. Signed
coordinates use two's complement in controller units (36,000 per metre).
Each lower coordinate must be strictly less than its upper coordinate.
Both corners must stay within ±1,800,000,000 on each axis before and after
adding the delta, even for bodies with a zero mask.
