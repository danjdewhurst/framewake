# Try a new game build at a paused tick

Use a trusted Framewake source checkout on Linux x86-64 with Blood
0.0.25, Clang and an executable temporary directory. Run the commands
from the repository root. The developer tool builds and starts the
complete headless game, including the movement and collision packages.
It needs permission to run the compiler. Normal games and the
[standalone live tool](../live/README.md) do not need that permission.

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
| `rebuild` | Save the session privately. Compile a new release executable with a two-minute budget. Replay both histories. On success the preview receives the next commands. |
| `rollback` | Stop the preview and return to the paused process. Its open trial, cursor and future are unchanged. |
| `accept` | Check that the preview still answers. Keep its current state and retire the old process. This ends the option to roll back to that executable. |
| `quit` or EOF | Close the session and any preview. |

Preview commands can include `branch`, `input`, `compare`, `save` or
`discard`. Discard applies to a recording branch inside one build.
Rollback applies to the executable. Neither removes files you saved or
changes source code. Accept or roll back before another rebuild.

The [handoff](../live/migration.blood) includes the scene or map, body,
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

## Verify without editing the checkout

```sh
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build rebuild.main --release -o "$out/rebuild"
python3 rebuild/verify.py "$out/rebuild"
```

The check creates a private source tree, changes the controller, tries
a broken build, rejects a changed history, tests both choices and checks
that both input files are unchanged. Compiler and migration errors during
the rejection cases are expected.
