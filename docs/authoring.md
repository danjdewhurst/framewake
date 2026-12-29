# Debug a game offline

Start with a saved input and one observation that failed. A tick consumes
the state at its starting boundary. Tick 12 produces boundary 13. Record
both numbers when reporting a movement error.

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
- [ ] Search the five public 2D packages by symbol and task. Compare the
  results with the compiler's public declarations. Compile every example
  and run it in native development and release tests. Return typed JSON
  errors for missing symbols, invalid requests and incomplete catalogues.
- [ ] Play an offline Blood Rush encounter in Chrome. Keep the original
  death, change one recorded input on a branch and survive the same attack.
  Replay input and tuning changes with identical state at every boundary.
  Measure the sound onset and the first visible response against the event tick.
- [ ] Select a pixel in a saved frame. Report the visible object's stable
  identity, tick and material. Inject a known rendering fault on a single
  object. Find its first failing tick and produce a comparison sheet for
  the preceding, failing and following frames. Replay the same inputs
  after repair. Check the unaffected pixels as well as the repaired object.
- [ ] Measure the normal renderer with inspection disabled and enabled.
  Compare the same recorded frames, resolution, build, device and driver.
  Report median, p99, maximum and readback costs separately. Keep offline
  cinematic rendering optional.

## Experimental rendering

Use the same recorded Blood Rush camera poses and controls before and after
each change. Save a close view of a steel panel, a glancing view across the
floor and a moving target. Keep exposure, render size and the warmup fixed.
The default 2D build must continue to work without this experiment.

- [ ] Establish reference frames and costs. Show how roughness and metal
  content change the highlight while keeping the silhouette and game
  state intact.
- [ ] Supply normal, metallic and roughness maps with known channels,
  colour spaces and a constant fallback. Test missing data and a flat normal.
- [ ] Move a light and a caster. Check a lit pixel, an occluded pixel and
  a receiver outside the shadow map. Verify the light follows recorded ticks.
- [ ] Test high dynamic range colour and tone mapping against bright and
  dark reference patches. Fall back when float render targets are unavailable.
- [ ] Measure GPU time when the device supports timer queries. Reject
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
