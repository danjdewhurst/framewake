# Framewake 2D release checklist

**1.0 is not ready.** This is the acceptance plan for the first stable
2D release. Use [the latest published release](https://github.com/danjdewhurst/framewake/releases/latest)
for the current downloads. The upgrade baseline is
[0.38.0](https://github.com/danjdewhurst/framewake/releases/tag/v0.38.0)
at `754784abc1c0d6696b9130349e9e6884239ceee4`.

## What 1.0 will support

| Surface | Commitment for the 1.x series |
| --- | --- |
| [framewake](../engine/package.blood), [draw](../draw/package.blood), [sound](../sound/package.blood), [assets](../assets/package.blood) | Public Blood declarations, their documented behaviour and the capabilities required to use them. Build from source with the pinned compiler. |
| [desktop](../desktop/README.md) | The public Blood host API on little-endian Linux x86-64. Keep the documented FFI and capability requirements explicit. |
| [Game creation](../scaffold/README.md) | `framewake new DEST` defaults to Firefly. Keep the `firefly`, `minimal` and `windpost` templates and their documented native, headless and web entry points. Support `framewake assets` for Windpost and Tidewatch. |
| [Engine files](#files-and-upgrades) | Keep reading the listed versions. Preserve the writer's format by default. Document opt-in upgrades before writing newer data. |

Target Blood 0.0.25 with Clang. Target Linux x86-64 with glibc 2.34 or later
for the downloadable tools. Opening a desktop window requires SDL2
2.0.18 or later in the 2.x series. The supported web target is offline
WebAssembly in stable desktop Chrome on Linux x86-64. Record the tested
browser build. Headless operation needs no display, audio device or account.

Keep existing source calls, public constants, exhaustive matches, success
and failure semantics compatible across 1.x. Document additions and fixes.
Keep a deprecated interface working until the next major release. Publish
migration steps and an example before a breaking change. Record compiler
changes and retest consumers before changing the pin. No binary ABI promise
applies to a compiled Blood library, browser bridge or memory image.

Examples are playable references. Their internal namespaces, command text,
art, layouts and game rules can change. Historical inputs alone cannot
prove the original game's behaviour. **All 3D work is experimental**,
including Skyhook, the 3D packages and their viewers. Its progress does
not count towards any gate below.

## Files and upgrades

| Data | Read and verify |
| --- | --- |
| [FWTL v1](../engine/archive.blood) | A timeline with bounded allocation and replay. Check identities, slots, clock and scheduled changes after loading and continuing. |
| [FWTM v1 and v2](tile-archive.md) | Check origin, dimensions, cells and ledge semantics. Cover maps both with and without ledges. |
| [FWMR v1](movement.md) | Verify the map, controls and each recorded pose with both map versions. A pose does not establish historical decision traces. |
| [2D asset packs](../assets/pack.blood) | Check the Windpost WPAP and Tidewatch TWAP profiles, including decoded pixels and effect samples. |

These are separate from game-specific documents. Keep a 0.38 example
for each documented game import and test its advertised reader. Check
old and current Mote settings explicitly. Missing settings stay unknown.
Keep the original files and edited game sources on a failed upgrade.

## Pass or fail

Mark a row complete only with a link to reproducible evidence. Include the
commit or archive digest, test command, environment, result and omissions.
An unchecked row blocks 1.0. Reopen it when a relevant change invalidates
the evidence. Rerun the suite on the exact release candidate.

- [ ] **G1. Public API.** Inventory public declarations and capabilities in the five packages. Compile external consumers against 0.38 and the candidate. Check generated entry points, command exit codes, binary output and refusal of occupied paths. Account for every difference.
- [ ] **G2. Migration.** Generate all three 2D games with the published 0.38 tool. Add a game change and a test to each. Apply the published upgrade steps to copies. Keep the changes, build and play the copies, exercise a vendor conflict and verify rollback. Load original files from the table, compare decoded data, round-trip canonical bytes and reject unsupported versions, malformed files and over-limit inputs without changing live state.
- [ ] **G3. Determinism.** Use identical initial state and inputs. Run 30, 60 and 144 Hz display schedules and a stalled frame over equal elapsed time. Check debt and fractional time against each schedule's expected values. Drain debt without adding elapsed time. Require the exact expected tick count and final boundary. Compare state, random streams and ordered events with a headless reference at every boundary from start to finish, including after a seek. Cover serial and 2- and 4-worker movement, development and release, native and Wasm where supported. A missing tick fails even if the remaining observations agree.
- [x] **G4. Reversible debugging.** [Record a failed 2D jump](#windpost-jump). Identify the first unsupported tick, change one rule, replay the same controls and show the first changed field and landing. Discard and restore the original bytes, selected state and future. Test a rejected edit and a shorter recording. Label an unobserved interval unknown.
- [ ] **G5. Independent games.** Two independent testers start in separate clean Linux environments with empty caches. Give them only the downloads, documented tools and instructions. Disable network access after provisioning. Each builds, changes, tests and plays a different 2D game, saves and reopens a recording and confirms the change. Cover SDL and Chrome between them. Exercise the minimum runtime versions as well as a current system. Report missing steps and retest fixes from scratch.
- [ ] **G6. Hardware.** Meet the [frame budget](#frame-budget) below. Confirm real keyboard input, focus loss, resize, presentation and audio on the physical system. Test the same game offline in Chrome. An emulator or a dummy device cannot close this row.
- [ ] **G7. Release.** Check, lint and run native development, release and guarded release tests for 2D. Require independently runnable 2D [scaffold](../scaffold/README.md) and [download](../release/README.md) checks and a build that can omit all 3D components. Build twice from the clean candidate, compare bytes and verify checksums, notices, links and documented launches. Resolve every reproducible blocker for the supported paths, including shared tooling failures that affect 2D. Verify public candidate downloads before promoting the same bytes.

## Frame budget

Use the [Firefly demo](../starter/README.md) on a named physical Linux
x86-64 system with a 60 Hz or faster display. Run the release player
at the original 384 × 216 game resolution with audio. Record CPU, GPU,
driver, display mode, window size, OS, SDL, compiler and build flags.
Log the input file digest and verify every tick against the headless run.

Run the [paced and normal benchmarks](../starter/README.md#measure-a-flight)
with the production tick, audio and presentation paths. Warm up for one
1,200-tick flight. In the same process
reset the game and measure three complete flights. Pace at 60 Hz with
one tick and one presentation per frame, even when late. Require 1,200
samples per measured flight. Time the main thread from input processing
through simulation, drawing, sound submission and return from presentation.
Exclude deliberate pacing sleeps. Report display cadence separately.
Also run the normal player and report ticks per presentation. Its
[scheduler](../starter/play/window.blood) can batch ticks after a stall.
Keep stalls in the samples. Report median, nearest-rank p99, maximum,
missed frames and dropped ticks for each flight. Each p99 must be at most
16.67 ms with no missing work or dropped ticks. Check the simulation
thread for zero steady-state heap allocations and buffer copies. Report
other threads and driver work separately when measured.

## Evidence so far

- [0.38 downloads](https://github.com/danjdewhurst/framewake/releases/tag/v0.38.0)
  provide a published baseline. The Linux archive has SHA-256
  `4726b2022571fc17691143aaff73d3183f59a0f21bb353333cc39d113e57258e`.
  Check `sha256sum -c SHA256SUMS` in the full download directory.
  The [release verifier](../release/verify.sh)
  rebuilds examples with the matching checkout. This does not establish an
  independent upgrade or a clean install at the minimum library versions.
- **G1, partial.** The [API inventory](../release/README.md#inspect-the-2d-public-api)
  checks all 290 public declarations, 34 implementations and five package
  manifests from 0.38.0. The [additions](../release/compat/additions.txt)
  cover `Clock.advance_hz`, `Replay.can_record`, `Track.pump_counted` and the
  [jump press query](movement.md#follow-a-jump-press).
  The external consumer checks the five public
  constant values. The [command comparison](../release/README.md#compare-the-2d-command-line)
  checks 69 requests per generator, including generated entry points,
  binary output and exit codes. Rerun both against the release candidate.
- **G1 and G2, partial.** The [file upgrade test](../release/README.md#test-a-2d-file-upgrade)
  compiles a consumer of all five packages against the pinned Linux kit
  and current sources. It checks FWTL, both FWTM versions, FWMR and both
  asset profiles. Both consumers reject invalid versions, inconsistent
  lengths and over-limit data. The old value still encodes to the same
  bytes after each set of rejected candidates.
- **G2, partial.** The [edited game upgrade](../release/README.md#upgrade-an-edited-2d-game)
  checks a Mote detour, a wider Firefly gap and a deeper Windpost
  island. Each 0.38.0 project retains the game's changes and saved data
  after a library upgrade in a sibling directory. The test covers
  conflicts, rollback and native/Wasm comparisons on Linux x86-64.
- **G2, partial.** The [game file test](../release/README.md#reopen-historical-game-files)
  checks the 0.38.0 Mote, Firefly, Ledge lab, Crossing, Tidewatch and
  Windpost inputs with native and WebAssembly readers. It covers missing
  Mote settings, both Firefly histories, Studio undo, Windpost redo and
  asset edits. The [offline Chrome check](../release/README.md#test-the-downloads-in-chrome)
  also passes with 0.38.0 files and a local 2D build. It uses the pages'
  open and save controls, checks displayed results and compares downloads
  after rejected imports. Repeat both checks with the release candidate.
- **G3, partial.** The [movement test](../engine/cadence_tests.blood)
  compares the serial and parallel worlds at every boundary from 0 to 15,
  then branches at 7 and compares through 15 again. It starts with 32,771
  moving bodies. Three ordered changes per tick stop one body, set a second
  body's velocity and override it. The test checks the clock after every
  frame at 30, 60 and 144 Hz and after a stall.
  On Linux x86-64 the test passed with two and four workers in development,
  release and guarded release. This world uses no random stream or event
  queue.
- **G3, partial.** Run [the Firefly test](../release/README.md#compare-every-firefly-tick)
  with `bash release/test_replay.sh`. On Linux x86-64 with Blood 0.0.25
  and Node.js 24.24.0, native and Wasm development and release builds
  matched the headless reference through boundaries 1,200 and 144,
  including every boundary after a seek to 137. The test compares the
  full gameplay state, an engine random stream used for test inputs and
  ordered events. Firefly uses serial movement. The large native world
  above covers parallel movement. Repeat both on the release candidate.
- **G4.** The [Windpost jump](#windpost-jump) passed on Linux in the
  native tools, WebAssembly and offline Chrome.
- [Movement](movement.md), [replay](replay.md) and the
  [game generator tests](../scaffold/test.py) cover parts of the contract.
  The [engine benchmark](../bench/main.blood) measures movement. It excludes
  the window, frame presentation and audio.
- **G7, partial.** Run `python3 -IB release/test_workspace.py` on a clean
  checkout. At `24030f1` all 677 tests from the 36-package 2D workspace
  passed in development, release and guarded release on Linux x86-64
  with Blood 0.0.25 and SDL dummy drivers. Each run covered the same test
  IDs and cases without reusing verdicts. The [2D generator](../scaffold/README.md) builds with
  `--2d --verify`. Run `python3 -IB scaffold/test.py --2d` to check the three
  project templates, both asset commands and refusal of experimental
  requests. Run [`release/test.sh --2d`](../release/README.md#build-just-the-2d-downloads)
  for two clean builds, byte comparison, verification and rejection of
  modified downloads without the 3D packages. Repeat these checks on the
  release candidate and verify its public downloads before promotion.
- **G6, partial.** With the 0.38 `climb.json` and SDL dummy drivers,
  all three paced flights and three normal flights matched 1,201 boundaries
  each with zero dropped ticks, queue overflows, Blood heap allocations
  and buffer copies. The [SDL fixture](../desktop/playback.py) checks
  presentations and audio independently at 25 Hz. Physical frame results
  and the independent G5 game reports are still outstanding.

To repeat the native movement check from the repository root, use Blood
0.0.25. Run each configuration in a fresh process to set the pool width.

```sh
set -e
for width in 2 4; do
    for mode in '--dev' '--release' '--release --guard'; do
        BLOOD_NO_VERDICT_CACHE=1 BLOOD_THREADS="$width" \
            blood test framewake --engine native $mode -k 'parallel movement follows'
    done
done
```

## Windpost jump

Run the [workshop build](../windpost/web/README.md#build), then its
[verification commands](../windpost/web/README.md#verify). The tested
offline HTML archive has SHA-256
`933a33a70e0c838e8305f12cb5afb505fea3f45e40c0ab3689e86d58a8c3d36d`.
The run used Linux x86-64, Blood 0.0.25, Node.js 24.24.0 and headless
Chrome 159.0.8154.112. Touch input was simulated.

The [browser test](../windpost/web/play_test.py) takes control at boundary
46 on seed 42, presses Jump at tick 51 and keeps the fall at boundary 60.
Restore the full recording to keep all 523 inputs beyond that fall. The
courier walks off at tick 46, loses grace at tick 50 and lets the press
expire at tick 55. The workshop refuses a grace value of 121. Changing
grace from three ticks to five first changes the grace field at boundary
47. The same press now launches and the courier lands at boundary 69.

After discarding the change, the saved bytes and the selection at 51
match again. The [native and Wasm comparison](../windpost/web/parity.mjs)
also checks each pose from 51 through 60. Truncating the trial to 51
inputs leaves boundaries 52 through 60 unknown. Repeat on the release
candidate. This test does not measure physical input or display latency.
