# Control a Motion or Crossing replay offline

Start a paused headless game from a verified [Motion recording](../docs/movement.md).
A terminal or agent can keep the same process open between commands.
The game uses no wall clock, network service or display.

Use Blood 0.0.25 and Clang at the repository root.

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build flight.terrain.main --release -o "$out/motion"
blood build live.main --release -o "$out/live"
"$out/motion" --record "$out/fall.fwmr"
"$out/live" "$out/fall.fwmr" <<'END'
step 12
branch
grace 1
step 1
compare
discard
step 8
quit
END
```

At boundary 12, `state.next` shows an unsupported jump press. Adding one
tick of grace changes support at 12. The position first changes at 13.
Only the trial lands at 19. The comparison covers boundaries 0 through 20.
Discard returns to 12 on the original. Eight more ticks take it to Y 55.

## Start from Studio

Download a [problem report](../studio/EDITOR.md#report-a-missed-jump)
at the harbour jump on boundary 29 with **Original** selected.
Use the same live binary built above.

```sh
"$out/live" --studio review.json <<'END'
inspect
branch
grace 3
step 1
compare
save new-trial.json
discard
quit
END
```

The selected side becomes the session baseline. Here Original misses
the jump. The new trial jumps on tick 29. Open the new project in Studio to compare the two results at boundary 30. Discard returns to boundary
29 on Original. To compare the two sides already in the file, run
`wake review review.json`. To replace a live branch with either side,
first extract that side with `wake extract review.json trial > trial.json`
using a new output name. Then send `reload trial.json` on the branch.

Crossing accepts grace values through 120. A recording can end before
its input stream does. An edit that would end play before the requested
boundary fails without publishing the candidate. Rewind before retrying.
The session cannot replace the next input after arrival or a fall.

## Rebuild the game code

Use the [rebuild supervisor](../rebuild/README.md) in a trusted checkout
to try new Blood code at the current boundary and return to the original
executable. It uses `checkpoint FILE` to save the baseline, active trial
and cursors to a new file. `live --resume FILE` checks the played histories
and emits one migration record before reading commands. These temporary
checkpoints are for local handoff. Keep the original recordings and source
revision for long-term replay.

### Resume a pair of runners

Use [paired mode](../rebuild/README.md#resume-two-active-runners) to
replay a recompiled rule from a saved boundary. Start with
`live --paired RECORDING.fwmr` or `live --paired --studio PROJECT.json`.
Inspect the two actors and their three-tick control queue. Use
`checkpoint FILE` to save a new FWRN archive. Keep the boundary number.
[Restart with a new executable](../rebuild/README.md#restart-and-replay-without-a-supervisor)
using `live --resume-pair FILE BOUNDARY FRESH_RUN`. The prefix keeps the
old build's observations. The commands below describe single-player mode.

## Send commands

Run `"$out/live" "$out/fall.fwmr"` to type commands. Motion starts at
boundary zero. Crossing starts at the saved selection. It stays paused between commands. Each step uses the
recorded buttons and checks the resulting pose against the active run.

| Command | Effect |
| --- | --- |
| `inspect` or `pause` | Read the current pose and next tick without advancing. |
| `step N`, `rewind N` | Replay forward or select an earlier boundary. Use a positive count within the recording. |
| `branch` | Remember the original selection. Only one trial can be active. |
| `grace N` | Change the trial rule and replay from spawn. Keep the selection. Motion accepts 0 through 4294967295. |
| `input MASK` | Replace the trial input at the selection, replay its future and advance one tick. Append at the end, up to 36,000 ticks. Add left (1), right (2) and jump (4). Zero releases all buttons. |
| `reload FILE` | Replace the whole trial with a verified FWMR recording for Motion or a Crossing scene for Studio. It must contain the selected boundary. The path may include spaces. This reloads data only. |
| `save FILE` | Save to a new path. Motion writes the active trial as FWMR. Crossing writes the baseline and trial as a Studio project with Trial selected. The source project and note stay untouched. |
| `compare` | Compare the entire original and trial, including any future after the selection. |
| `discard` | Drop the trial. Restore the original selection and future. |
| `quit` or EOF | Exit. Unsaved changes disappear on exit. |

Send one UTF-8 line per command, up to 4,096 bytes before the newline.
Read one JSON line from stdout per command. Check `ok` for each request.
If a write fails with `incomplete_save`, discard the partial file.
A rejected command reports an `error` code and leaves both runs and the
selection unchanged. `trial` indicates whether a branch is open.
`state` is Motion's `--inspect` result. `comparison` contains its
`--explain` result on successful comparison and is null otherwise.
For Crossing, `state` uses `wake observe`. Its comparison includes
`authored`, `samples` and `jumps` for the whole pair.
Recording diagnostics go to stderr. Exit status 1 means startup failed,
2 means a stream error and 0 means normal shutdown, even after a rejected request.

For in-process control, use [Session](session.blood). The [host](main.blood)
handles files and terminal I/O. Run `blood test live --engine native` to
check recovery, input limits and command framing.
