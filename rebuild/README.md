# Try a new game build at a paused tick

Use a trusted Framewake source checkout on Linux x86-64 with Blood
0.0.25, Clang and an executable temporary directory. Run the commands
from the repository root. The developer tool builds and starts the
complete headless game, including the movement and collision packages.
It needs permission to run the compiler. Normal games and the
[standalone live tool](../live/README.md) do not need that permission.

For two active actors and pending events, [resume at a checkpoint](#resume-two-active-runners).
For the existing single-player session, start with the example below.

## Change a jump in Crossing

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build wake.main --release -o "$out/wake"
blood build rebuild.main --release -o "$out/rebuild"
"$out/wake" demo > "$out/harbour.json"
"$out/wake" pair "$out/harbour.json" "$out/harbour.json" 29 > "$out/jump.json"
"$out/rebuild" --studio "$out/jump.json"
```

Send `inspect` and wait for the JSON reply at boundary 29. The
[Studio report](../studio/EDITOR.md#report-a-missed-jump) from any
other course works too. The saved side is the session baseline.
For Motion start `"$out/rebuild" fall.fwmr` and use the
[Motion commands](../live/README.md).

With the game waiting, open [Controller.request](../engine/controller.blood)
in a separate editor. In the jump branch of `let dy`, change
`-rules.jump_speed` to `-rules.jump_speed + 1` to lower the launch speed.
Save the source. Return to the same prompt.

```text
rebuild
step 1
rollback
inspect
step 1
```

The candidate first differs at boundary 30. At that boundary the courier
reaches Y 178 in the candidate and Y 177 in the original. Rollback returns
to the original process at 29. Send `rebuild` at 30. The changed position
is now part of the played history, so migration fails. Send `rewind 1`,
then `rebuild`, then `accept` to keep the new process. Send `quit` to exit.
Undo the source edit separately. To exercise the same example without
editing the checkout, use the automated check below.

## What survives

The supervisor sends [live commands](../live/README.md#send-commands)
to one running process at a time. It also recognises these commands.

| Command | Result |
| --- | --- |
| `rebuild` | Save the session privately. Compile a new release executable with a two-minute budget. Replay the session. On success the preview receives the next commands. |
| `rollback` | Stop the preview and return to the paused process. Its open trial, cursor and future are unchanged. |
| `accept` | Check that the preview still answers. Keep its current state and retire the old process. This ends the option to roll back to that executable. |
| `quit` or EOF | Close the session and any preview. |

Preview commands can include `branch`, `input`, `compare`, `save` or
`discard`. Discard applies to a recording branch inside one build.
Rollback applies to the executable. Neither removes files you saved or
changes source code. Accept or roll back before another rebuild.

The [single-player handoff](../live/migration.blood) includes the scene or map, body,
rules, all buttons, selected boundary, branch return boundary, and
recorded positions, velocities, contacts, jump flags, counters and outcome.
Each run starts from spawn in the candidate. Every state through its
cursor must match, including the original's return point when a trial
is open. The migration reply shows the first changed sample on the
shared interval, the checked boundary and both end boundaries. An
unmatched tail has no equivalent observation. A build failure, a rejected
checkpoint, a missing boundary or an unresponsive preview leaves the
previous process available. Inspect it before retrying a failed command
that may have written a file.

This is a local developer tool for the two deterministic headless games.
The checkpoint is a temporary versioned transfer format. It does not move
native resources, display or audio state, editor metadata or callbacks.
A new executable runs with your permissions. The supervisor limits each
reply to 64 KiB and ten seconds. It cannot undo external effects of
trusted code, restore a process after a host crash or recover the old
process after acceptance.

## Resume two active runners

Use `--paired` for a checkpoint handoff in Motion or Crossing. One runner
follows the other by three ticks. Even when both are in mid-jump each
runner has its own position, velocity, contacts, grace, buffered press and
outcome. A jump already in the queue can reach the follower **after** the
rule changes. This is a headless exercise of the production movement rules.
It adds no actors to the normal players.

Start with the unedited checkout. Use new paths each time.

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build flight.terrain.main --release -o "$out/motion"
blood build wake.main --release -o "$out/wake"
blood build rebuild.main --release -o "$out/rebuild"
"$out/motion" --record "$out/fall.fwmr"
"$out/motion" --retry "$out/fall.fwmr" grace 1 "$out/jump.fwmr"
"$out/wake" demo > "$out/harbour.json"
"$out/wake" pair "$out/harbour.json" "$out/harbour.json" 30 > "$out/jump.json"
"$out/rebuild" --paired "$out/jump.fwmr"
```

1. Send `step 20`, then `rewind 7`. At boundary 13, the leader has
   jumped to Y 8. The follower is on the platform. The three pending
   masks are `[2,2,6]` in delivery order. The last one includes Jump.
2. In [Controller.request](../engine/controller.blood), change
   `if jump { -rules.jump_speed }` to `if jump { -rules.jump_speed + 1 }`.
   Save. Send `rebuild`. The candidate loads boundary 13 directly. It
   leaves the leader's jump intact and tries the new rule on the remaining
   controls. Read `migration.first_difference`.
3. Send `step 3`. The follower reaches Y 9 at boundary 16. Send
   `rollback`, then `step 3`. The original process reaches Y 8.
4. Send `rewind 3`, `rebuild`, `accept` and `step 3`. The follower now
   reaches Y 9. Send `quit`. Undo the source edit separately.
5. Run `"$out/rebuild" --paired --studio "$out/jump.json"`. Send
   `step 3`, then `rewind 3` to select boundary 30. Repeat the edit and
   commands in steps 2–4. The follower reaches Y 178 in the preview and
   Y 177 after rollback. After acceptance it reaches Y 178 again.

| Game | Restored boundary | First change | Original Y | New Y | Compared through |
| --- | ---: | ---: | ---: | ---: | ---: |
| Motion | 13 | Follower at 16 | 8 | 9 | 20 |
| Crossing | 30 | Follower at 33 | 177 | 178 | 341 |

#[Before · commands](cli-before.png) · [After · commands](cli-after.png) ·
[After · selected fields from the paired replies](cli-after-paired.png)

## What the paired process checks

The [paired player](../live/paired.blood) checks both runners against
ordinary single-player play when it first opens the input. It queues
even neutral controls. The follower waits at spawn for three ticks.
Play stops at the end of the inputs or when either runner finishes.
The file retains the full input stream, including unused Crossing inputs.

The [handoff](../live/pair_archive.blood) uses [FWRN](../docs/game-runs.md)
with a checkpoint at every boundary. It records two births, delivered
commands and scheduled commands. A snapshot holds the actors and three
pending masks. The first snapshot also includes the map or course, rules,
body and inputs. Each build attempt gets a fresh session-local number.
The copied prefix keeps its producer and the actors keep their birth keys.
Use a new output directory for each session.

Game 4 is paired Crossing. Game 5 is paired Motion. The leader and
follower have serials 1 and 2 in birth run 1. Event 1 delivers a mask.
Event 2 schedules one. Keep this order and meaning when editing a
movement rule. Changing the event protocol requires a new schema.

The candidate checks the schema, source, identities, input order, queue,
event targets and state constraints before replay. It sweeps each saved
displacement against the original terrain and verifies both actors’
contacts. Motion accepts a rise blocked by a ceiling above a one-way
ledge, even when that rise has zero displacement. Crossing also checks
the fall threshold and beacon result. A runner waiting at spawn has no arrival
until it plays a tick. The supervisor checks
the archive checksum, both restored actors and all three queue slots.
The earlier steps belong to the original build. Their observations are
copied without asking the new rule to reproduce them. The candidate
replays from the selected checkpoint and compares both actors and event
delivery at every shared boundary. `checked_through` ends at the shorter
run. The unmatched tail between `previous_end` and `current_end` is unknown.
A null `first_difference` covers only the compared simulation data.

Use `inspect`, `pause`, `step N`, `rewind N`, `save FILE`, `checkpoint FILE`
and `quit` in this mode. Both file commands write the full paired run to a
new path. Keep the selected boundary separately. The preview starts at
its handoff boundary. It can rewind as far as that boundary. Roll back to
return to the previous build and its earlier history. Rewind before
rebuilding at the end. Use the ordinary session above for input edits.

### Restart and replay without a supervisor

Where the game cannot launch the compiler or keep two processes alive,
save the run, stop the game and build a separate executable offline.
Keep the old executable, source revision and file. With the original
Motion input and `out` from above, run these commands before editing.

```sh
blood build live.main --release -o "$out/original"
printf 'step 13\ncheckpoint %s/original.fwrn\nquit\n' "$out" |
  "$out/original" --paired "$out/jump.fwmr"
```

Make the controller edit. Use the saved boundary and a new run number
greater than the previous one. Reserve a different number for each
additional trial, including discarded ones.

```sh
blood build live.main --release -o "$out/changed"
printf 'step 3\nsave %s/trial.fwrn\nquit\n' "$out" |
  "$out/changed" --resume-pair "$out/original.fwrn" 13 2
printf 'step 3\nquit\n' |
  "$out/original" --resume-pair "$out/original.fwrn" 13 3
```

The first process reports Y 9 and the old executable reports Y 8.
For Crossing, save with `--paired --studio "$out/jump.json"` at its
initial selection and use 30 in place of 13. Check the first JSON reply
before keeping a trial. Keep the original if a build or replay fails.
These commands exercise native Linux executables. On a target without
a native toolchain, take the input and source revision to a supported
offline host. There is no browser or SDL code swap.

## Process lifetime and trust

Commands run one at a time. A reply follows the last synchronous game call.
Neither game hands out function pointers or launches background jobs.
On retirement the supervisor closes the command pipe and waits for worker
cleanup and exit before acknowledging rollback or acceptance. It discards
late replies through EOF and waits for exit within a single two-second
budget. It reports unsuccessful exits and stops a hung process group.
There is no shared module to unload. A host with asynchronous work must
stop submissions, join workers and unregister callbacks before returning.
Never put those callbacks or native resources in a recording.

Treat transfers as trusted local data. The checksum detects accidental
damage. It cannot authenticate code or prove an earlier observation.
A rejected build, incompatible state, failed step or lost preview leaves
the original process available. After acceptance the old process is gone.

## Verify without editing the checkout

```sh
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build rebuild.main --release -o "$out/rebuild"
python3 rebuild/verify.py "$out/rebuild"
```

The [check](verify.py) edits only a private source tree. It exercises both
modes in both games. In paired mode the changed controller refuses to
advance from spawn. The check compares every resumed state, the original
bytes after rollback and the accepted file against a fresh restart.
It also checks a broken build, incompatible schema, rejected queued jump,
shorter and longer futures, a lost candidate and another preview after
acceptance. A test-only exit callback joins a delayed job and writes a
marker before the supervisor acknowledges retirement. Another worker
sends a late reply after timeout and joins a job before exit. A worker that
keeps writing after EOF reaches the shutdown deadline. The original game
remains available in both cases. Compiler and
migration errors during the rejection cases are expected.
