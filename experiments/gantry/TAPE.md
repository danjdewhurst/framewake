# Gantry recordings

A run starts at boundary 0. Control `t` advances the simulation from
boundary `t` to `t+1`. At that new boundary, `trace()` describes the step
that just finished. It includes the support at the **start** of that step.
At spawn there is no incoming trace.

`length()` counts stored controls. `end()` is the last reachable boundary.
The demo stores all 1,286 controls. At grace 3 the actor falls at 91.
Changing grace to 4 replays the entire recipe and wins at 1,286. A live
recording stops accepting controls at a terminal result, at the 36,000
control limit or while the cursor is away from the tail.

- `seek(n)` accepts 0 through `end()`. One step forward uses the current
  state. Other seeks start at the checkpoint before the incoming step and
  replay at most 120 controls. Failed seeks and records preserve the cursor,
  trace and history.
- `branch(n)` copies controls before boundary `n` and the corresponding
  checkpoints. The new run has its own buffers and discards the suffix.
  `revise(grace)` keeps every control and recomputes all results from spawn.
  Both leave the source intact and open the new run at its end.
- `first(other)` compares resulting simulation states in order, including
  grace and pending counters. It returns the first difference or the first
  boundary only one run reached. Equal results can have different controls.
- `rejected()` identifies the incoming boundary of the first ineligible
  jump press. `last_support()` identifies the last supported start boundary
  before that press. Both describe the whole run, independent of the cursor.
  Both are absent if every press was eligible. The grace-3 demo gives 37
  and 32 respectively.

## GTRY version 1

All integers are unsigned 32-bit little-endian words unless specified.
There is no padding. A recording contains exactly `28 + N` bytes.

| Byte offset | Field | Required value |
| --- | --- | --- |
| 0 | Magic, four ASCII bytes | `GTRY` |
| 4 | Format version | 1 |
| 8 | Simulation revision | 1 |
| 12 | Course revision | 1 |
| 16 | Control count N | 0 through 36,000 |
| 20 | Jump grace in ticks | 0 through 8 |
| 24 | N control bytes | Each 0 through 63 |
| 24 + N | IEEE CRC-32 | Covers all preceding bytes |

Bits 0 through 5 select +X, −X, −Z, +Z, jump press and run, respectively.
Opposing directions cancel. A jump bit is a press on that tick. Both high
bits must be zero, even after the actor reaches a terminal state.

The simulation revision fixes the 60 Hz rules, initial actor and input
interpretation. The course revision fixes geometry, motion and triggers.
Change the relevant revision if a change would alter replay. Decoding
rejects unknown revisions, invalid fields, extra or missing bytes and
checksum errors. It builds an independent run and returns it only after
successful replay. The caller can then replace its previous run. The cursor,
checkpoints, traces and platform resources are absent from the file.
