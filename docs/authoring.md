# Debug a game offline

Start with a saved input and one observation that failed. A tick consumes
the state at its starting boundary. Tick 12 produces boundary 13. Record
both numbers when reporting a movement error.

For a new game, [start with a blank project](../scaffold/latch/README.md).
Use the workbench directly to find the first early shipment in Latch,
inspect its cause in Studio and discard a change to the gate sensor.

## Investigate a Studio game project

Use `wake studio` for the **Game projects** view of a
[local Studio build](../studio/PROJECTS.md). A standalone recording is
a `.fwrn`. A `.fwtrial` holds both recordings and the saved selections.
Both tools use the [same Blood sessions](../studio/session/session.blood).
They replay from spawn through the last played tick and check the recording
bytes before accepting a file. Neither tool requires an account, model
or network. For the earlier Crossing editor's JSON files, use
[review](#review-a-studio-problem-report).

This `wake` knows Mote and Crossing. A project from
[`framewake new --template studio`](getting-started.md#open-your-own-game-in-studio)
builds its own `wake` with the same commands. Each tool refuses the other
game's files and names the game they belong to.

In Studio, open [**Compare runs**](../studio/PROJECTS.md#explain-a-tick-and-export-evidence).
Choose **Explain tick** to see the recorded step on each available side.
**Export evidence** downloads the version 1 JSON report at the selected
boundary. For replay, also use **Save trial** or download **Original**
under **Recordings**. The JSON describes the observations. The recordings
provide the inputs and initial state needed to reproduce them.

Run these examples from the repository root with Blood 0.0.25 and Clang.
The executable can then run outside the checkout. Choose new output paths.
The shell can truncate an existing file before a redirected command runs.

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
printf '%s\n' "$out"
blood build wake.main --release -o "$out/wake"
"$out/wake" studio help
```

### Turn away from a lantern in Mote

```sh
"$out/wake" studio record mote "$out/pond.fwrn"
"$out/wake" studio inspect "$out/pond.fwrn" 71
"$out/wake" studio explain "$out/pond.fwrn" 71
cat > "$out/turn.json" <<'JSON'
{
  "version": 1,
  "target": {"game": 1, "build": 1, "schema": 2, "content": 1},
  "boundary": 71,
  "change": {"Input": {"mask": 1}}
}
JSON
"$out/wake" studio edit "$out/pond.fwrn" "$out/turn.json" "$out/turn.fwtrial"
"$out/wake" studio compare "$out/turn.fwtrial"
"$out/wake" studio explain "$out/turn.fwtrial" 71 trial
"$out/wake" studio explain "$out/turn.fwtrial" 72 trial
"$out/wake" studio explain "$out/turn.fwtrial" 73 trial
"$out/wake" studio export "$out/turn.fwtrial" 72 "$out/lantern"
cmp "$out/pond.fwrn" "$out/lantern/original.fwrn"
```

Tick 71 normally moves the spirit right. Lantern 2 lights exactly at
the eight-pixel limit. Replacing the whole input with Left moves the
spirit to X 164 instead of 168 at boundary 72. The squared distance
rises from 64 to 144. Lantern 2 stays dark at boundaries 72 and 73.
Tick 73 lights it at boundary 74, two ticks later than Original.
Check `decision.lamps[1].lit_this_step` in each explanation. Fields differ
at 53 of 125 shared boundaries. Open `turn.fwtrial` in Studio to see
both flights.

### Remove jump grace in Crossing

```sh
"$out/wake" studio record crossing "$out/harbour.fwrn"
"$out/wake" studio inspect "$out/harbour.fwrn" 29
cat > "$out/grace.json" <<'JSON'
{
  "version": 1,
  "target": {"game": 2, "build": 1, "schema": 2, "content": 1},
  "boundary": 29,
  "change": {"Fields": {"rows": [
    {"entity": {"birth_run": 1, "serial": 1}, "field": 11, "value": {"U32": {"0": 0}}}
  ]}}
}
JSON
"$out/wake" studio edit "$out/harbour.fwrn" "$out/grace.json" "$out/fall.fwtrial"
"$out/wake" studio explain "$out/fall.fwtrial" 29 original
"$out/wake" studio explain "$out/fall.fwtrial" 29 trial
"$out/wake" studio compare "$out/fall.fwtrial"
"$out/wake" studio export "$out/fall.fwtrial" 30 "$out/jump"
"$out/wake" studio compare "$out/jump/original.fwrn" "$out/jump/trial.fwrn"
cmp "$out/harbour.fwrn" "$out/jump/original.fwrn"
```

The courier's grace first differs at boundary 28. Tick 29 consumes the
same press in each run. Only Original has support and jumps. The first
event difference is at 30. The trial falls at 39. Fields differ at 12
of 40 shared boundaries. The remaining 302 original boundaries are
unknown on the trial side. Export at 39 to see a terminal trial state
with no outgoing tick. Export at 40 to see a missing trial state.

### Command and JSON contract

Each invocation writes one UTF-8 JSON object and a newline to stdout.
Version 1 always has `version`, `ok`, `code`, `message` and `data`. Success
sets `ok` to true, `code` to `ok` and `message` to an empty string. On
failure `ok` is false and `data` is null. Branch on the exit status and
`code`. The diagnostic text can change.

| Exit | Codes | Meaning |
| --- | --- | --- |
| 0 | `ok` | The operation completed. A valid comparison can find differences. |
| 1 | `usage`, `game`, `read`, `request`, `incompatible` | Bad arguments, unsupported game, unreadable or oversized file, malformed request, or damaged or incompatible data. |
| 1 | `boundary`, `unplayed`, `no_trial`, `read_only`, `no_change`, `rejected`, `invalid`, `stale`, `incomplete` | Missing observation or trial, refused action or evidence that could not be reproduced. |
| 2 | `create`, `write` | The output could not be created or completed. A stdout write failure can also exit 2 with no usable reply. |

For example, `wake studio explain fall.fwtrial 39 trial` exits 1.
The trial reached boundary 39. It never played tick 39.

```json
{"version":1,"ok":false,"code":"unplayed","message":"A terminal boundary has no outgoing tick.","data":null}
```

Run `wake studio help` for the game list and exact argument order.
Each command reads regular files. Projects are limited to 4 MiB.
Input and patch JSON files are limited to 64 KiB. Use integer values,
the exact keys shown and one occurrence of each key.

- **record** takes a game name and a new recording path. Omit the third
  argument for the built-in flight or route. For your own run pass the
  path to a file such as `{"version":1,"inputs":[2,2,6,2]}`. Each number
  is one button mask. Bit `i` corresponds to `scene.buttons[i]`. Use 0 for
  a neutral tick. Supply 0 to 1,024 masks. The file keeps the full input
  stream even when the game ends early.
- **inspect** returns `data.scene` and `data.state`, as do **record** and
  **edit**. The scene declares versions, subjects, field IDs, types,
  units, ranges, permissions, buttons and event names. The state includes
  the selection, last played boundary `end`, input count `inputs`, rows,
  incoming events, next input, counterpart rows and comparison. Event kind
  1 means `scene.events[0]`. A null `other` means no counterpart. With no
  boundary, inspect restores the saved selection or opens a standalone
  recording at zero. Record shows the built-in bookmark for demos and
  zero for custom inputs. An explicit boundary can be followed by
  `original` or `trial`. Otherwise the saved side is used. The run and
  revision in `state.at` belong to this invocation only.
- **explain** adds `data.explanation` for the selected tick. It reports
  the played mask, resulting boundary, changed fields, ordered events,
  status and a game decision checked against the next pose. For Mote,
  `decision.lamps` gives zero-based lamp IDs, centres, squared distances,
  thresholds and lighting transitions. For Crossing, `decision` includes
  the jump support, accepted source and requested and resolved motion.
  Staged buttons never substitute for the recorded input.
- **edit** takes a project, a patch file and a new trial path. Copy
  `scene.version` into `target`. Supply either one `Input` replacement for
  the tick starting at `boundary` or a nonempty `Fields` batch of up to
  256 typed rows. To move Lantern 2, use serial 12, field 1 and
  `{"I32":{"0":220}}` in the Mote project. Rule and level settings apply
  before spawn. All edits replay the whole run. A trial builds on the
  selected side. Original is locked while a trial exists. If you saved
  a pair while viewing Original, append `trial` after the new path to
  continue editing Trial. A rejected batch publishes nothing. Reopen the
  input file to discard a change.
- **compare** takes one trial or two standalone recordings. It returns
  `data.scene` and `data.summary`. Read `settings`, `first_input` and
  `changed_inputs` for authored differences, including unused buttons.
  These compare the common input prefix. Check `original_inputs` and
  `trial_inputs` for unequal lengths. `observed` covers played ticks for
  inputs and boundaries including zero for fields, facts, lifecycle and
  snapshots. Each domain counts same, changed and unknown observations
  and gives the first and last difference or null. Missing snapshots and
  unmatched tails stay unknown. `first` and `first_events` give details
  of the earliest field and event differences.
- **export** takes a file, a boundary and a new directory. Its reply is
  also written to `report.json`. `data.boundary` is the requested
  observation. `data.selection` is the source selection before export.
  For a pair it matches `inspect FILE`. A standalone recording reopens on
  the player at zero. Studio reports the actual on-screen selection.
  `data.original` and `data.trial` each contain `state` and `explanation`,
  or are null for an absent side or boundary. A terminal observation
  still has a state. Its `state.input` and `explanation` are null.
  Look in either available `state.summary` for the comparison.
  A pending mask belongs only to the selected side
  at its selected boundary. Both explanations use played buttons.
  Each available side has its own Studio camera and PNG.
  When both are present, `data.changed_pixels` counts differing RGBA pixels
  and `difference.png` marks them white. The comparison includes camera
  motion. With only one frame the count is null and there is no mask.
  The export retains `original.fwrn` and, for a pair, `trial.fwrn` and
  `project.fwtrial` with the saved bookmarks. It omits sound and editor
  overlays. Check the complete recordings before sharing them.

The browser and CLI share the same [Blood evidence reader](../studio/session/report.blood).
To reproduce a browser report, run `wake studio export FILE BOUNDARY NEW_DIR`
with the saved recording or pair and the report's `data.boundary`.
Compare observed rows, events, decisions and pixel counts. Session IDs,
revisions and undo history are local to each host. A standalone recording
also omits the selected entity, breakpoint and staged input. Two pairs can
contain identical recordings and different bookmarks. Use `wake studio compare`
with the two standalone recordings to compare the runs independently of
their bookmarks.

Output files and directories must be new. A failed write can leave
partial output at the new path. Discard it. The source stays unchanged.
See [the Studio file limits](../studio/PROJECTS.md#data-and-limits) for
the exact game schemas and [the offline checks](../studio/README.md#check-the-build)
for the native CLI and packaged Wasm comparison.

## Follow a crash to its source

A recording starts with a game that runs. If the game stops, start with its
[crash report](../blackbox/README.md). It has the ID of the build, the recent
inputs, the last complete tick and the stack. The guide shows how to:

- [set source breakpoints, read the call stack and inspect variables](../blackbox/README.md#stop-at-the-line)
  with Blood's `--symbols` and GDB
- lead an address and an event back to a source line of the same build
- preview a report, take parts out and export it
- repeat the same ticks, or open their inputs in Studio

The tools refuse symbols of another build and say when a source file changed.
They leave a cause that nobody saw empty.

## Review a Studio problem report

In the [offline Studio](../studio/README.md#build), select **Jump pressed**
on the harbour timeline. Choose **Export → Problem report**. Write what
you expected and download `review.json`. **Copy for agent** includes the
observations and commands. Attach the download separately. It includes
the project name, both input streams and the note. Nothing is sent automatically.

For example, ask an agent to “Replay the attached report. Find the first
controller difference and the first position difference. Explain why
the same press has two results. Keep both recordings unchanged.”

With Blood 0.0.25 and Clang, run these commands from the repository root.
Use the downloaded report's path in place of `review.json`.

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build wake.main --release -o "$out/wake"
"$out/wake" review review.json --frames "$out/frames"
"$out/wake" extract review.json original > "$out/original.json"
"$out/wake" extract review.json trial > "$out/trial.json"
```

[Review](../tools/review.blood) replays the project from spawn. It ignores
the attached note and summary when computing results. Read `authored`
for rule changes, course changes and the first changed input including
unused inputs. Read `samples` for controller and position differences
across every shared boundary. The narrower `world` check stops at the first
difference. A run without the selected boundary has a null `selected`.
A terminal boundary has a selection but no outgoing `decision`.

In the demo, grace differs at boundary 28. On tick 29 only Trial jumps.
Position Y first differs at 30. Both runs reach 39. The trial continues
for 302 more ticks. To see the change, select boundary 30 and download
a fresh report. The frames option uses the selected side's follow camera
for both 480 × 270 images. White pixels in `difference.png` changed.
The mask covers only that boundary. Editor guides and sound are excluded.
Use a new directory. Discard partial output if writing fails. Omit
`--frames` to review a boundary reached by only one run.

To try another fix from the saved selection, [start a live session](../live/README.md#start-from-studio).
Use `branch` before an edit and `discard` to restore the selected side.

## Compare replay costs across builds

Use the same machine, compiler, build mode and scene. With the variables
above, save a baseline before rebuilding the executable under test.

```sh
"$out/wake" profile "$out/trial.json" > "$out/baseline.json"
# After a code change, build the candidate with the same options.
blood build wake.main --release -o "$out/candidate"
"$out/candidate" profile "$out/trial.json" --against "$out/baseline.json"
```

[Profile](../tools/profile.blood) measures the played input loop and
`Run.step`, including timeline recording. It excludes setup, frame rendering,
audio, verification and file access. After two warmups it measures nine
runs. It checks every sample on each pass. The comparison returns median
nanoseconds per complete run and the maximum allocation and buffer copy
counts per pass on the calling thread. It rejects empty runs, changed
scenes, different lengths or a mismatch in any recorded sample. The
profile includes the whole scene and played trace. A matching trace
does not establish equivalent hardware or load. Repeat noisy comparisons.

## Try a code change

[Rebuild a paused game](../rebuild/README.md) with a new controller.
Check the migration report before accepting. Rewind to an earlier
boundary if the new code would change the played history.
To keep an earlier jump and change one already queued for a second actor,
[resume a paired run](../rebuild/README.md#resume-two-active-runners).
For content changes, [generate a sprite animation and a sound](procedural.md)
from a seed without touching simulation random state.

## Search the 2D API

Run these commands at the root of a source checkout with Blood 0.0.25
and Clang. The catalogue reads your current source. It works offline.

```sh
export BLOOD_OFFLINE=1
blood run author -- search "catch-up"
blood run author -- show framewake.Clock.advance_hz
blood run author -- recipe clock
blood run author -- --json search Replay
blood run author -- --json search "wake studio"
blood run author -- show "wake studio explain"
blood run author -- recipe studio-mote
blood run author -- recipe studio-crossing
```

Search matches names, signatures, compiler comment summaries, Studio
commands, arguments, descriptions and examples. It ignores
ASCII case and lists exact symbol names first. Omit the query to list
everything. Use `show` with the exact command name or qualified symbol
name. For the full declaration, run `blood show framewake.Clock`.

The six recipes are executable Blood tests. Try `branch` to change a replay
without losing its original input, `handles` to reject a recycled slot or
`draw` to clip a platform at the edge of a camera. The two Studio recipes run the
actual command handlers with an in-memory filesystem. Run the examples
with `blood test author --engine native`.

For scripts, build the command once and check its exit status.

```sh
out=$(mktemp -d)
blood build author --release -o "$out/author"
"$out/author" --json recipe branch
python3 -IB author/verify.py "$out/author"
```

With `--json`, the command writes one version 1 reply with `ok`, `code`,
`message`, `symbols`, `operations` and `recipes`. A symbol includes the compiler
signature and file. An operation includes its full name, usage and description.
A recipe includes the test source. Success returns 0. A bad request
or failed lookup returns 1 with empty results and one of four codes.

| Code | What to check |
| --- | --- |
| `usage` | Supply a command and quote a query that contains spaces. |
| `not_found` | Check the spelling or try a shorter search. |
| `index` | Check the compiler and run `blood check` at the repository root. The signature and documentation maps must agree. |
| `recipes` | Check the six test blocks and their IDs in `author/examples.blood`. |

The verifier requires Python 3.10 or newer. It compares each entry with
the public API inventory, checks the recipe text against the tests and
exercises failures. This source tool has no runtime role in a game.

## Try a different jump

Use a checkout with Blood 0.0.25 and Clang. No package downloads, model
or account are needed for this example. Run it in a shell at the repository
root. Keep the printed directory if you want to compare another change.

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
printf '%s\n' "$out"
blood build flight.terrain.main --release -o "$out/motion"
"$out/motion" --record "$out/fall.fwmr"
"$out/motion" --jump "$out/fall.fwmr" 12
"$out/motion" --retry "$out/fall.fwmr" grace 1 "$out/trial.fwmr"
"$out/motion" --compare "$out/fall.fwmr" "$out/trial.fwmr"
"$out/motion" --jump "$out/trial.fwmr" 12
```

The first press expires. The second launches. The first changed field is
`grace` at boundary 12. The retry lands at 19. The comparison covers
20 ticks. To discard the trial, reopen `fall.fwmr`. A failed retry must
leave it alone. See [how to inspect a saved fall](movement.md#inspect-a-saved-fall-from-the-command-line)
and [what a missing observation means](compare.md).

An agent working in this checkout can use the same steps in
`.agents/skills/framewake/SKILL.md`. The skill is a local guide.
The engine does not load it.

## Evidence for authoring tools

These checks track implementation separately from the
[2D release checklist](stability.md). Keep each unchecked item open
until a repeatable test and its result are available.

- [x] Run the project skill's jump recipe offline. Verify the first changed
  field and the landing. Check package capabilities and both build targets
  before introducing a new runtime dependency.
- [x] Search the five public 2D packages by symbol and task. The
  [catalogue check](#search-the-2d-api) matched 366 symbols and six Studio
  operations. The six examples passed in native development, release and guarded release.
  Invalid arguments, missing symbols and incomplete maps have JSON errors.
- [x] [Run both Studio games from the terminal](#investigate-a-studio-game-project).
  The [packaged Wasm comparison](../tools/studio_test.mjs) matched 467
  boundaries and 465 tick explanations. It checked input, rule and level
  edits, rejected changes, incompatible files and the unmatched tails of
  shorter trials. The original recordings stayed byte-identical.
- [x] [Replay a Blood Rush encounter](../experiments/bloodrush/README.md#check-the-recording)
  offline. The original dies at 409. A retry from 229 survives.
  The tests check input and tuning changes across frame schedules.
  In Chrome the first warning and hit appeared at boundaries 79 and 121.
  At 48 kHz their sounds began 34 and 96 samples into the corresponding
  intervals. All eight onsets repeated. Physical output latency is unknown.
- [x] [Inspect a saved pixel](../experiments/bloodrush/README.md#inspect-a-saved-pixel).
  Find the owner, material and producing tick. Locate the injected fault
  on one drone, check the neighbouring frames and verify the repaired
  and unaffected samples across all 108 recorded frames.
- [x] [Measure inspection overhead](../experiments/bloodrush/README.md#measure-inspection-overhead)
  with the same build, device and samples. Report submission and full
  readback separately. Keep capture out of live play.

## Experimental rendering

Use the same recorded Blood Rush camera poses and controls before and after
each change. Save a close view of a steel panel, a glancing view across the
floor and a moving target. Keep exposure, render size and the warmup fixed.
The default 2D build must continue to work without this experiment.

- [x] Replay the [Foundry camera path](../experiments/material3d/README.md).
  Compare all 108 recorded states and the cost of drawing each one.
  Change roughness and metal content separately. Check the reflection
  and verify that pixels entirely outside the steel surfaces stay unchanged.
- [x] Supply linear normal, metallic and roughness data and sRGB colour.
  The material probe compares missing maps with explicit neutral texels.
- [x] Move a light and a caster. The [searchlight check](../experiments/material3d/README.md#follow-the-searchlight)
  tests lit, occluded and out-of-map receivers on replay and a retry.
- [x] Test [high dynamic range colour and tone mapping](../experiments/material3d/README.md#change-exposure-without-replaying)
  against bright and dark reference patches. The offline viewer falls
  back to ordinary output when float render targets are unavailable.
- [x] [Measure draw time](../experiments/material3d/README.md#read-the-timer-report)
  when the device supports timer queries. Reject
  disjoint or unavailable samples. Record browser and driver, sample count,
  CPU submission time and GPU time separately. Leave physical GPU results
  unknown when only a software renderer is available.

## Package decisions

The [Bloodshot architecture](https://github.com/anomalyco/bloodshot/blob/3450ead3737c6634fc58fa854c0282d75497def9/ARCHITECTURE.md),
[tool catalogue](https://github.com/anomalyco/bloodshot/blob/3450ead3737c6634fc58fa854c0282d75497def9/tools/catalog.blood),
[project skill](https://github.com/anomalyco/bloodshot/blob/3450ead3737c6634fc58fa854c0282d75497def9/skills/bloodshot/SKILL.md)
and [visual checks](https://github.com/anomalyco/bloodshot/blob/3450ead3737c6634fc58fa854c0282d75497def9/src/verify/visual.blood)
inform the workflow. Bloodshot uses a Blood 0.0.23 workspace. Framewake
uses [Blood 0.0.25](https://github.com/anomalyco/blood/tree/427981f4d5a53da52eaa1f70b75170bd23c2de46/pkg).
No Bloodshot code or assets ship with the engine.

| Area | Decision for this checkout |
| --- | --- |
| Tools | Use the installed compiler's `blood map --sig` and `blood show` for names and declarations. Its standard library can run the compiler and encode JSON. Read only known local example files. |
| Time and motion | Keep `framewake.Clock` and integer tick inputs. At 60 Hz, `timeline` maps 16,666,666 ns to frame 1 while the game has completed zero ticks. Sample recoil and other visual motion from replay time. A presentation curve from `motion` cannot decide when a shot hits. |
| Sound | Keep `sound.Cues` and the bounded mixer. One tick spans 800 audio frames at 48 kHz. The official `audio.sfx` package needs a filesystem grant through `audio`. A 48 kHz stereo float track costs 384,000 sample bytes per second. Use it for optional clip preparation outside the tick. Keep game packages free of that grant. |
| Surfaces | `materials` with `noise` supplies surface parameters. It still needs a lighting pass. Use the existing geometry stream and small real-time shaders. Consider baking maps once if they improve a measured scene. Avoid evaluating a CPU material recipe for every screen pixel. |
| Camera and colour | Keep the existing double-precision camera and its positive X forward axis. The upstream `math` camera uses single precision and negative Z forward. Check basis and colour conversions before reusing it. Test palette contrast with `ui.tokens` offline. Keep packed `color` channel order explicit. |
| UI and platform | The full `ui` runtime needs FFI and permission for `blood_ui_live_relayout_cb`. Keep existing SDL and WebGL hosts. Neither host currently needs a new `abi` binding or that callback. |
| Verification | Use existing replay comparisons to identify a gameplay difference. The official `verify` library can exercise models and properties. A model counterexample alone cannot identify a rendered pixel. Keep render capture separate from game state. |

The separate [Linux release writer](../release/README.md#check-the-linux-archive-writer)
uses official `tar` 0.1.0 from Blood 0.0.25 with no package capability
grants. The host reads the staging directory. A frozen build needs a
provisioned cache. The writer runs with an empty search path and reproduces
the USTAR bytes of the 0.39.0 Linux kit. Games do not link this package.

## Reproduce the package probe

A fresh offline cache could resolve none of the twelve packages tested
above. With the official compiler Git mirror available, ten locked with
their direct grants. `audio.sfx` additionally required a transitive grant.
The full UI package requested the callback above. We did not enable it.
A lock file alone cannot provision an empty offline machine.

For an optional Linux x86-64 check, use a populated cache for the pinned
official packages, Clang, LLVM's `wasm-ld`, Python 3 and Node.js 24.
Run `bash experiments/upstream/check.sh` from the checkout. The
[probe](../experiments/upstream/check.sh) locks in a temporary folder
with network fetches disabled. It checks the timeline rounding case,
contrast, material catalogue and a 20 ms synthetic tap. All filesystem
grants stay inside this separate test.

The tested release libraries measured 142,544 bytes on Linux and 29,686
bytes for Wasm. The latter imported no functions or memory. Both returned
1,150 nonzero interleaved samples for the white-on-black case and zero for
black on black. This checks the calls and counts. Sample equality, audio
device latency, GPU output and frame cost need separate measurements.
