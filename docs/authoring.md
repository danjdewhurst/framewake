# Debug a game offline

Start with a saved input and one observation that failed. A tick consumes
the state at its starting boundary. Tick 12 produces boundary 13. Record
both numbers when reporting a movement error.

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
```

Search matches names, signatures, compiler comment summaries and examples. It ignores
ASCII case and lists exact symbol names first. Omit the query to list
everything. Use `show` with an exact, qualified name. For the full declaration,
run `blood show framewake.Clock`.

The four recipes are executable Blood tests. Try `branch` to change a replay
without losing its original input, `handles` to reject a recycled slot or
`draw` to clip a platform at the edge of a camera. Run the examples with
`blood test author --engine native`.

For scripts, build the command once and check its exit status.

```sh
out=$(mktemp -d)
blood build author --release -o "$out/author"
"$out/author" --json recipe branch
python3 -IB author/verify.py "$out/author"
```

With `--json`, the command writes one version 1 reply with `ok`, `code`,
`message`, `symbols` and `recipes`. A symbol includes the compiler signature
and file. A recipe includes the test source. Success returns 0. A bad request
or failed lookup returns 1 with empty results and one of four codes.

| Code | What to check |
| --- | --- |
| `usage` | Supply a command and quote a query that contains spaces. |
| `not_found` | Check the spelling or try a shorter search. |
| `index` | Check the compiler and run `blood check` at the repository root. The signature and documentation maps must agree. |
| `recipes` | Check the four test blocks and their IDs in `author/examples.blood`. |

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
  [catalogue check](#search-the-2d-api) matched 362 declarations. The four
  examples passed in native development, release and guarded release.
  Invalid arguments, missing symbols and incomplete maps have JSON errors.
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
