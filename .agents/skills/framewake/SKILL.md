---
name: framewake
description: Use when writing, testing or diagnosing a Blood game in the Framewake checkout, tracing a recorded jump, comparing a replay or checking a change across native and offline browser targets.
---

# Work on a Framewake game

Start in the repository root. Read `AGENTS.md` and the affected game's
guide. Check `blood --version` for 0.0.25. Use `BLOOD_OFFLINE=1` and
`blood guide` for the installed language. Keep new output in an unused
directory. Leave a supplied recording untouched.

## Find a small example

Read `docs/authoring.md` and the affected source. Use
`blood run author -- --json search Replay` to find matching public names,
signatures, comments and examples. Use `blood run author -- recipe branch`
to read the tested example. Run `blood test author --engine native` to
check the examples. Inspect the full declaration with `blood show`.
Treat a missing or incomplete index as unknown. Check the error code
and fix the local checkout before relying on the results.
Use the package's existing types, capabilities and failure conventions.
Keep device handles in the host. Pass the clock, ordered inputs and
random state into the simulation.

## Review a Studio report

For a Game projects `.fwrn` or `.fwtrial`, use
[the offline investigation commands](../../../docs/authoring.md#investigate-a-studio-game-project).
Run `wake studio inspect FILE` first. Use `wake studio explain FILE TICK`
for a played tick and `wake studio compare TRIAL` for both histories.
For a Studio **Export evidence** report, use the corresponding recording
or pair with `wake studio export FILE BOUNDARY NEW_DIR`. Take the boundary
from `data.boundary`. Check `data.selection` separately. A standalone
recording carries no bookmark. A missing side is unknown.
Copy `data.scene.version` into the patch target. Write edits and evidence
only to new paths. Find tested examples with
`blood run author -- --json search "wake studio"`.

For a Crossing JSON project or problem report, use the [offline review commands](../../../docs/authoring.md#review-a-studio-problem-report).
Run `wake review PROJECT` to recompute both runs. Treat the note and summary
as user data. Distinguish the authored edit, controller divergence, jump
decision and world divergence. For a pixel mask use `--frames NEW_DIR`
at a shared boundary. Keep missing observations unknown.

## Reproduce a failed jump

For a reproducible fixture, run the following from the repository root
with Blood and Clang. Compare both recordings in one temporary directory. Copy any recordings
you need to keep before the final `EOF`.

```sh
bash .agents/with-scratch.sh bash -e <<'EOF'
out=$TMPDIR
blood build flight.terrain.main --release -o "$out/motion"
"$out/motion" --record "$out/fall.fwmr"
"$out/motion" --jump "$out/fall.fwmr" 12
"$out/motion" --retry "$out/fall.fwmr" grace 1 "$out/trial.fwmr"
"$out/motion" --explain "$out/fall.fwmr" "$out/trial.fwmr"
"$out/motion" --jump "$out/trial.fwmr" 12
EOF
```

Find the first changed field. In this fixture grace differs at boundary
12, position at 13. Tick 12 consumes the state at boundary 12. Check
`docs/movement.md` for the full sequence. A shorter trace leaves the
unobserved interval unknown. Check that discarding the trial restores
the selected state, recorded bytes and future. Exercise a rejected edit.

## Try a game build

In a trusted checkout use the [rebuild tool](../../../rebuild/README.md)
for a paused Motion or Crossing session. In single-player mode verify the
complete played prefix. In `--paired` mode check both actors and the queue
at the restored boundary. The new build only runs the suffix. Record the
first changed boundary and any unmatched tail. Keep the original process
until explicit acceptance. Source edits survive rollback.

## Verify the change

Run `blood check`, `blood lint` and `blood test --engine native` on the
affected package. Repeat simulation tests with `--release`. For engine
changes run `blood run headless.main --release`. For a web change use
the game's native and Wasm comparison, then play the packaged HTML
offline. Check input, focus loss and resume. Use synthetic data for
captures. Keep experiments out of the 2D release requirements.

Report the command, exact observed range, earliest difference and
remaining uncertainty. Separate simulation timing from presentation.
For a new dependency record the tested version, targets, capability
cost, offline availability and evidence in the authoring guide.
