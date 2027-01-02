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
browser build. The [browser matrix](browsers.md) lists what was tried elsewhere, and it is no promise.
Headless operation needs no display, audio device or account.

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
the evidence. Rerun the suite on the exact release candidate. The
[0.42.0 results](#evidence-so-far) below apply to that release alone.

- [x] **G1. Public API.** Inventory public declarations and capabilities in the five packages. Compile external consumers against 0.38 and the candidate. Check generated entry points, command exit codes, binary output and refusal of occupied paths. Account for every difference.
- [x] **G2. Migration.** Generate all three 2D games with the published 0.38 tool. Add a game change and a test to each. Apply the published upgrade steps to copies. Keep the changes, build and play the copies, exercise a vendor conflict and verify rollback. Load original files from the table, compare decoded data, round-trip canonical bytes and reject unsupported versions, malformed files and over-limit inputs without changing live state.
- [x] **G3. Determinism.** Use identical initial state and inputs. Run 30, 60 and 144 Hz display schedules and a stalled frame over equal elapsed time. Check debt and fractional time against each schedule's expected values. Drain debt without adding elapsed time. Require the exact expected tick count and final boundary. Compare state, random streams and ordered events with a headless reference at every boundary from start to finish, including after a seek. Cover serial and 2- and 4-worker movement, development and release, native and Wasm where supported. A missing tick fails even if the remaining observations agree.
- [x] **G4. Reversible debugging.** [Record a failed 2D jump](#windpost-jump). Identify the first unsupported tick, change one rule, replay the same controls and show the first changed field and landing. Discard and restore the original bytes, selected state and future. Test a rejected edit and a shorter recording. Label an unobserved interval unknown.
- [x] **G5. Independent games.** [Build and replay two games](#two-games-from-the-linux-download). Two independent testers start in separate clean Linux environments with empty caches. Give them only the downloads, documented tools and instructions. Disable network access after provisioning. Each builds, changes, tests and plays a different 2D game, saves and reopens a recording and confirms the change. Cover SDL and Chrome between them. Exercise the minimum runtime versions as well as a current system. Report missing steps and retest fixes from scratch.
- [ ] **G6. Hardware.** Meet the [frame budget](#frame-budget) below. Confirm real keyboard input, focus loss, resize, presentation and audio on the physical system. Test the same game offline in Chrome. An emulator or a dummy device cannot close this row.
- [x] **G7. Release.** Check, lint and run native development, release and guarded release tests for 2D. Require independently runnable 2D [scaffold](../scaffold/README.md) and [download](../release/README.md) checks and a build that can omit all 3D components. Build twice from the clean candidate, compare bytes and verify checksums, notices, links and documented launches. Resolve every reproducible blocker for the supported paths, including shared tooling failures that affect 2D. Verify public candidate downloads before promoting the same bytes.

## Frame budget

Use the [Firefly demo](../starter/README.md) on a named physical Linux
x86-64 system with a 60 Hz or faster display. Run the release player
at the original 384 × 216 game resolution with audio. Record CPU, GPU,
driver, display mode, window size, OS, SDL, compiler and build flags.
Log the input file digest and verify every tick against the headless run.
Append [`--device`](../starter/README.md#record-the-sdl-setup) to both
commands. Keep the SDL observations with the measurements. Check that
the reported display and output sizes stay consistent. Record any
redraw requests. An unknown refresh rate needs independent verification.
For players that report `keyboard_focus`, check both samples for each
flight. Repeat the measurement if either reports `false`. Verify focus
separately when the field is absent or `null`. Two samples cannot prove
continuous focus. Confirm hardware details and sound separately.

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
missed frames and dropped ticks for each flight. The p99 of paced work
for each flight must be at most 16.67 ms with no missing work or dropped
ticks. Check the simulation thread for zero steady-state heap allocations
and buffer copies. Report other threads and driver work separately when
measured.

[Save and check both benchmark reports](../release/README.md#check-the-firefly-device-reports)
before reviewing the physical setup. A successful check covers only the
reported measurements.

## Evidence so far

The [31 December 2026 rehearsal](qualification-2026-12-31.md) records the
checks on candidate `babfc8a`. Both profiles passed local verification.
G6 still needs physical hardware. Public download verification for G7
is also pending for this candidate.

The [0.42.0 release checks](#repeat-the-0420-checks) passed for the full and
2D builds at `7d11193`. Keep the [candidate check](../release/README.md#check-one-release-candidate)
log with each new source revision and archive digest. A new candidate
needs a new run. Physical hardware checks remain open.

- [0.38 downloads](https://github.com/danjdewhurst/framewake/releases/tag/v0.38.0)
  provide a published baseline. The Linux archive has SHA-256
  `4726b2022571fc17691143aaff73d3183f59a0f21bb353333cc39d113e57258e`.
  Check `sha256sum -c SHA256SUMS` in the full download directory.
  The [release verifier](../release/verify.sh)
  rebuilds examples with the matching checkout. This does not establish an
  independent upgrade or a clean install at the minimum library versions.
- **G1.** The [API inventory](../release/README.md#inspect-the-2d-public-api)
  checks all 290 public declarations, 34 implementations and five package
  manifests from 0.38.0. The [additions in 0.42](https://github.com/danjdewhurst/framewake/blob/v0.42.0/release/compat/additions.txt)
  cover `Clock.advance_hz`, `Replay.can_record`, `Track.pump_counted`, the
  [jump press query](movement.md#follow-a-jump-press),
  [launch timing](movement.md#find-another-time-to-jump),
  [branches](movement.md#record-a-live-controller),
  [input edits](movement.md#edit-a-recorded-input),
  [input reduction](replay.md#reduce-a-failing-recording) and
  [desktop device observations](../desktop/README.md#inspect-the-active-device).
  The external consumer checks the five public
  constant values. The [command comparison](../release/README.md#compare-the-2d-command-line)
  checks 69 requests per generator, including generated entry points,
  binary output, exit codes and refusals on occupied paths. It ignores
  trailing whitespace and experimental help for Skyhook and GLB.
  The separate package check builds the generated projects.
- **G1 and G2.** The [file upgrade test](../release/README.md#test-a-2d-file-upgrade)
  compiles a consumer of all five packages against the pinned Linux kit
  and current sources. It checks FWTL, both FWTM versions, FWMR and both
  asset profiles. Both consumers reject invalid versions, inconsistent
  lengths and over-limit data. The old value still encodes to the same
  bytes after each set of rejected candidates.
- **G2.** The [edited game upgrade](../release/README.md#upgrade-an-edited-2d-game)
  checks a Mote detour, a wider Firefly gap and a deeper Windpost
  island. Each 0.38.0 project retains the game's changes and saved data
  after a library upgrade in a sibling directory. The test covers
  conflicts, rollback and native/Wasm comparisons on Linux x86-64.
- **G2.** The [game file test](../release/README.md#reopen-historical-game-files)
  checks the 0.38.0 Mote, Firefly, Ledge lab, Crossing, Tidewatch and
  Windpost inputs with native and WebAssembly readers. It covers missing
  Mote settings, both Firefly histories, Studio undo, Windpost redo and
  asset edits. The [offline Chrome check](../release/README.md#test-the-downloads-in-chrome)
  opened 0.38.0 files in both builds. It used the pages' open and save
  controls, checked displayed results and compared downloads after
  rejected imports. This covers the listed histories and selections.
- **G3.** Run `bash release/test_replay.sh` once for both
  native movement and Firefly. The [movement test](../engine/cadence_tests.blood)
  compares the serial and parallel worlds at every boundary from 0 to 15,
  then branches at 7 and compares through 15 again. It starts with 32,771
  moving bodies. Three ordered changes per tick stop one body, set a second
  body's velocity and override it. The test checks the clock after every
  frame at 30, 60 and 144 Hz and after a stall.
  Four sensors in separate movement chunks produce ordered contact events.
  Each active pair draws damage from a seeded random stream. The test
  compares events, stream state and accumulated damage on each tick.
  It also checks the damage and stream against the number of hits
  expected from the four paths.
  At boundary 7 the game restores its contact history and stream alongside
  the movement branch. Tick 7 must report Start, Stay and End in order.
  Starting fresh would report two Starts and change the damage.
  Each development, release and guarded release process used its own
  serial reference. The runner set `BLOOD_THREADS` to two and four. It
  did not count active workers or compare traces across processes.
- **G3.** The [Firefly test](../release/README.md#compare-every-firefly-tick)
  compares a normal session with a traced one, including playback after
  a seek. On Linux x86-64 with Blood 0.0.25
  and Node.js 24.24.0, native and Wasm development and release builds
  matched the headless reference through boundaries 1,200 and 144,
  including every boundary after a seek to 137. The test compares the
  full gameplay state, an engine random stream used for test inputs and
  ordered events. Firefly uses serial movement. The large native world
  above covers parallel movement. Both tests check schedules before
  the seek and advance one tick at a time after it. Node ran the Wasm
  comparison.
- **G4.** The [Windpost jump](#windpost-jump) passed on Linux in the
  native tools, WebAssembly and offline Chrome. In the packaged
  [Motion example](movement.md#change-the-approach), clearing Right for
  tick 11 kept the player on the platform for the press at 12.
  The first pose difference was horizontal position at boundary 12.
  The trial landed at 20. Moving the press to 11 instead gave a landing
  at 19. The offline inspector ran keyboard, touch and recovery checks
  against the native recordings.
- [Movement](movement.md), [replay](replay.md) and the
  [game generator tests](../scaffold/test.py) cover parts of the contract.
  The [engine benchmark](../bench/main.blood) measures movement. It excludes
  the window, frame presentation and audio.
- **G7.** Run `python3 -IB release/test_workspace.py` on a clean
  checkout. At `7d11193` all 721 tests from the 37-package 2D workspace
  passed in development, release and guarded release on Linux x86-64
  with Blood 0.0.25 and SDL dummy drivers. Each run covered the same test
  IDs and cases without reusing verdicts. Both separate Firefly assist
  tests passed in each mode. The [2D generator](../scaffold/README.md)
  passed its five checks, including all three game templates and the
  refusal of experimental requests. This suite skips the compatibility
  launcher, which builds the full CLI. [The 2D release test](../release/README.md#build-just-the-2d-downloads)
  compares two builds, checks the documentation and rejects modified
  downloads without the 3D packages. All 12 public files matched the
  tested full build byte for byte before and after promotion.
- **G6, partial.** We ran the [paced and normal checks](../starter/README.md#measure-a-flight)
  with `--device` on SDL dummy drivers. The 0.42 and 0.38 copies of
  `climb.json` matched byte for byte. All three paced flights passed.
  During concurrent builds the third normal flight failed. It discarded
  audio once at boundary 116 after a three-tick batch. All six flights
  matched 1,201 boundaries each with zero dropped ticks, Blood heap
  allocations and buffer copies. After the builds, three paced and three
  normal flights passed with the same player and recording. The cause
  of the original discard is unknown. Both runs used simulated devices.
  The [SDL fixture](../desktop/playback.py) checks presentations and
  audio independently at 25 Hz. Physical frame results are outstanding.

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

### Repeat the 0.42.0 checks

Use [commit 7d11193](https://github.com/danjdewhurst/framewake/commit/7d11193b7b14596db90a12ef1056cbc58900ebee)
with the tools in the [release guide](../release/README.md#check-one-release-candidate).
The runs used Linux x86-64, Blood 0.0.25, Clang and LLD 21.1.8,
glibc 2.43, SDL 2.32.10 with dummy drivers, Node.js 24.24.0 and
headless Chrome 159.0.8154.112. Set `old` to the complete, verified
0.38.0 download directory. Choose a new directory for each build.

```sh
set -e
export BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
python3 -IB release/test_workspace.py
python3 -IB scaffold/test.py --2d
bash release/test.sh --2d
bash release/build.sh ../full
bash release/build.sh ../another-full
diff -r ../full ../another-full
bash release/test_candidate.sh "$old" ../full
bash release/build.sh --2d ../two
bash release/build.sh --2d ../another-two
diff -r ../two ../another-two
bash release/test_candidate.sh --2d "$old" ../two
```

Use `sha256sum -c SHA256SUMS` from each download directory.
Both builds of each profile matched byte for byte. The eight HTML games,
the Mote recording and the Firefly comparison matched across profiles.
Only the Linux archive and its entry in the manifest differed.
For 0.42.0 the public `SHA256SUMS` file has SHA-256
`765bc0d3a46dfcf34260ec4a484fa27b7ed26223e7b7e809ac464b6867a9eddb`.

To repeat the download check, use a new directory for each pass. Run
this from the same checkout. `curl` uses the public release URL. Compare
all files, including the checksum list, against the trusted local build.

```sh
set -e
check=$(mktemp -d)
for path in ../full/*; do
    file=${path##*/}
    curl -fsSL "https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/$file" -o "$check/$file"
    cmp "$path" "$check/$file"
done
(cd "$check" && sha256sum -c SHA256SUMS)
```

| Linux x86-64 | Archive SHA-256 |
| --- | --- |
| [Full download](https://github.com/danjdewhurst/framewake/releases/tag/v0.42.0) | `06cd652f03289f7d3756817d5ef0a6f9dc615766de3f82af1f80061c48fa7af0` |
| Local 2D build | `83247ad71817fa8c2cbf4ea95e2d8057f6ade9e1658351192c380732c3c79e0e` |

The results apply to these files. Repeat the checks before promoting a
new build. The local 2D build is a test of the reduced package set. The
full download includes experimental 3D tools outside the 2D commitment.
Neither build establishes physical display, audio or input behaviour.

## Two games from the Linux download

Two independent Codex testers used the [0.42.0 files](https://github.com/danjdewhurst/framewake/releases/tag/v0.42.0)
from the public candidate in separate Linux x86-64 sandboxes on the same host.
Each started with an empty build cache and the documented tools.
The command-line sandboxes had no checkout. The testers ran the
tools offline and used Chrome’s own sandbox with Playwright offline mode
in separate network namespaces. Both verified all 11 checksums.
The Linux archive had SHA-256
`06cd652f03289f7d3756817d5ef0a6f9dc615766de3f82af1f80061c48fa7af0`.

The builds used Blood 0.0.25, Clang and LLD 21.1.8, glibc 2.43, SDL
2.32.10 and Node.js 24.24.0. Both testers rebuilt their stock web game
byte for byte. Compare the default output with the download. A custom
output path omits the comment that identifies a generated page.

### Repeat the two edits

These commands use the Node.js builders bundled with 0.42.0. For new
projects from this checkout, use the Blood exporter in the generated guide.

Use a new directory with the verified Linux archive and
`far-lantern.mote` and `firefly-assist.json`. These commands change only
the two new projects. They use Bash, GNU sed and the SDL dummy drivers. Run each block in
the same shell. Keep the original recording for comparison.

```sh
set -e
export BLOOD_OFFLINE=1 SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
tar -xzf framewake-linux-x86_64.tar.gz
cd framewake-linux-x86_64
./framewake new my-pond --template minimal
./framewake new my-game
cd my-pond
blood test --engine native -k demo.
blood run demo.main --release -- --record > original.mote
sed -i 's/x: 280, y: 48/x: 284, y: 48/' game/game.blood
blood run demo.main --release -- --compare original.mote
blood run demo.main --release -- --retry original.mote 124 right right > retry.mote
sed -i 's/DEMO_TICKS: u64 = 124/DEMO_TICKS: u64 = 126/' game/game.blood
sed -i 's/124/126/g;s/272/276/g' headless/main_tests.blood
blood test --release --engine native -k demo.
blood run moteplay.main --release -- --smoke
blood run demo.main --release -- --record > edited.mote
cmp edited.mote retry.mote
cmp edited.mote ../../far-lantern.mote
blood run demo.main --release -- --compare edited.mote
```

**Mote.** Moving the last lantern four pixels changed only boundary
124 of the original flight. Two more steps to the right lit it at 126.
Both sets of 23 tests passed. In headless offline Chrome 159.0.8154.112,
the tester flew both routes with keyboard input, saved them, reopened
them in a fresh page and exported them again. The first recording was
unchanged. The second matched the native recording and `far-lantern.mote`.
Native and Wasm produced identical RGBA frames at all 125 original
and 127 edited boundaries.

For the browser check, pause the block after recording `original.mote`.
Follow [Share a browser game](../minimal/README.md#share-a-browser-game)
in `my-pond/README.md`. Build `target/mote.wasm`, run `node web/build.mjs`
and run `node web/parity.mjs` with Node.js 24. Keep the first page with
`node web/build.mjs first-pond.html`. After recording `edited.mote`, rebuild
the Wasm and page. Run `node web/parity.mjs` again, then
`node web/parity.mjs original.mote`.

Open each build in offline Chrome. Follow
[Compare flights in the browser](../minimal/README.md#compare-flights-in-the-browser).
Use **Runs → Save live** for a flight, then **Open .mote** on a fresh page.
Compare **Save original** with the input using `cmp`. To repeat the exact
route without timing keys, open `original.mote` in the stock page and
`edited.mote` in the edited page. Choose **Save replay** in each. Keep
the downloads as `stock-replay.mote` and `edited-replay.mote` in `my-pond`.

```sh
cmp original.mote stock-replay.mote
cmp edited.mote edited-replay.mote
```

```sh
cd ../my-game
blood test --release --guard --engine native
blood run headless.main --release -- --straight > original.json
```

The stock `web/parity.mjs` checks nine selected frames. To compare
every boundary of a neutral flight, reuse its PNG reader and RGBA
comparison in a temporary script. Run it before and after the edit.
This needs Node.js and `wasm-ld` on the search path.

```sh
mkdir -p target
sed '/^const flight = /,$d' web/parity.mjs > web/neutral.mjs
cat >> web/neutral.mjs <<'JS'
const file = process.argv[4]
assert.ok(game.open(readFileSync(file)))
const last = game.state().tick
for (let tick = 0; tick <= last; tick++) {
    assert.ok(game.seek(tick))
    compare("tick " + tick, "--resume", file, String(tick))
}
console.log(checked, "matching frames")
JS
compare_frames() {
    blood build play.main --release -o target/play
    BLOOD_WASM_LD="$(command -v wasm-ld)" blood build firefly_web --target wasm32-unknown-unknown --emit cdylib --release -o target/firefly.wasm
    node web/neutral.mjs target/play target/firefly.wasm "$1"
}
compare_frames original.json
sed -i 's/(150, 68, 32)/(150, 68, 48)/' game/game.blood
cat >> game/game_tests.blood <<'BLOOD'

test "widened opening lets neutral flight reach the next thorn" {
    let .Some(g) = Game.new() else { assert false; return }
    for _ in 0u64..144 { assert g.step(Input {}) }
    assert g.status() == .Playing && g.ticks() == 144
    for _ in 144u64..278 { assert g.step(Input {}) }
    assert g.status() == .Playing && g.ticks() == 278
    assert g.step(Input {})
    assert g.status() == .Lost && g.ticks() == 279
    assert !g.step(Input {})
}
BLOOD
blood test --release --guard --engine native -k 'widened opening'
blood run headless.main --release -- --inspect original.json
blood run headless.main --release -- --straight > longer.json
compare_frames longer.json
blood run play.main --release -- --replay longer.json --record > saved.json
blood run play.main --release -- --replay saved.json --record > reopened.json
cmp longer.json saved.json
cmp saved.json reopened.json
blood run headless.main --release -- --compare-all longer.json reopened.json
```

**Firefly.** All 89 stock tests passed before the edit. After the edit,
only the new test ran. It passed. Widening the opening kept the
pilot alive at 144. The neutral flight ended at 279. Native and Wasm
frames matched at all 145 original and 280 edited boundaries. The SDL player
saved and reopened the edited run byte for byte. The comparison found
no differences in status, score or actor slots at boundaries 0 through
279. Keep the old build to replay the old course. Firefly saves inputs,
so the edited game applies its new rules to the original file.

In `my-game`, [build the browser page](../starter/README.md#share-a-browser-game)
from the edited Wasm that `compare_frames` just checked.

```sh
node web/build.mjs
```

Open `target/firefly.html` offline in Chrome. Choose **Open** and load
`longer.json`. At **Tick 279 / 279**, choose **Save**. Keep the download
as `browser.json` in `my-game`. Try to open the original
`firefly-assist.json`. Expect **Invalid Firefly comparison**. The picture
and tick should stay the same. Choose **Save** again and keep the
second file as `preserved.json` in `my-game`.

```sh
cmp browser.json preserved.json
node -e 'const fs=require("node:fs"), read=f=>JSON.parse(fs.readFileSync(f,"utf8"))
require("node:assert/strict").deepEqual(read("longer.json"),read("browser.json"))'
blood run headless.main --release -- --compare-all longer.json browser.json
```

Both Chrome saves were identical. Chrome omitted the final newline in
`longer.json`. The parsed inputs matched. The native replay matched on
status, score and actor slots at all 280 boundaries. Chrome reported
an invalid comparison for the edited course and preserved the picture
at tick 279. The stock native rule runner also reproduced the supplied
assist byte for byte.

### Minimum Linux runtime

All 11 programs in the full kit and all 10 in the 2D build ran with an
isolated glibc 2.34 loader and SDL 2.0.18. The four SDL players ran
with dummy drivers. The edited Mote and Firefly programs also ran
there when built on the current
system with the [Linux release settings](https://github.com/danjdewhurst/framewake/blob/v0.42.0/release/test_minimum.sh#L92-L94).
Mote's 126-tick recording, Firefly's 279-tick recording and Firefly's
frame at 144 matched the current runtime byte for byte.

The minimum applies to the downloadable programs. A default local release build
on this host required glibc 2.42 and packed relative relocations.
To repeat the runtime check, use a disposable Linux x86-64 directory
as a sysroot. Do not install older libraries on the host. The test used
the unpacked Ubuntu 21.10 amd64 packages `libc6` and `libc6-dev`
2.34-0ubuntu3, `libgcc-s1` 11.2.0-7ubuntu2 and `linux-libc-dev`
5.13.0-19.19. Extract each verified package with
`dpkg-deb -x PACKAGE.deb "$sysroot"`. The loader at
`lib64/ld-linux-x86-64.so.2` must resolve inside that root.

Build the SDL 2.0.18 shared library from
[the tested revision](https://github.com/libsdl-org/SDL/tree/2e9821423a237a1206e3c09020778faacfe430be)
against that sysroot. Keep dummy video and audio enabled. Disable
platform drivers that need newer libraries. Put `libSDL2-2.0.so.0` in
`usr/lib/x86_64-linux-gnu` under the sysroot.

Run [the runtime test](../release/test_minimum.sh) from the checkout at
`7d11193`. Use Bash, GCC, GNU coreutils, tar, Bubblewrap with user
namespaces and the native build tools. Set `sysroot` and `downloads` to
absolute paths. Keep `far-lantern.mote` and `firefly-assist.json` with
the matching Linux archive. Use the first command for the
[full 0.42.0 downloads](https://github.com/danjdewhurst/framewake/releases/tag/v0.42.0).
For the second command set `two` to the directory of the
[local 2D build](#repeat-the-0420-checks).

```sh
bash release/test_minimum.sh --candidate \
    06cd652f03289f7d3756817d5ef0a6f9dc615766de3f82af1f80061c48fa7af0 "$sysroot" "$downloads"
bash release/test_minimum.sh --2d --candidate \
    83247ad71817fa8c2cbf4ea95e2d8057f6ade9e1658351192c380732c3c79e0e "$sysroot" "$two"
```

Use the trusted digest of each new build when you test a later candidate.
The older three-argument form is pinned to 0.39.0. It rejects other
archives.

The candidate command creates both projects with the supplied generator.
It moves the lantern, checks the two extra inputs against the downloaded
recording and widens Firefly's first opening. The edited flight must end
after 279 neutral inputs. The test also opens the saved assist and checks
that the stock rule saves an identical flight at the same fork.
Both commands check the archive digest and the loaded library versions.
They use the same isolated runtime with the network disabled.
The full kit includes an additional Skyhook command. The 2D kit must omit it.

Only the programs ran with the older libraries. The compiler and Chrome
ran on the current system. These checks do not measure physical display
timing, audio output or hardware input.

## Windpost jump

Run the [workshop build](../windpost/web/README.md#build), then its
[verification commands](../windpost/web/README.md#verify). The tested
offline HTML archive has SHA-256
`e46d745377ad80050c5fd47271e0156ab08e79b1b35a18658c6be44d824e516c`.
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
match again. In **Inputs**, **Isolate missed jump** clears eight inputs
through tick 55. The press still expires at 55. **Swap inputs** restores
the original recording. The [native and Wasm comparison](../windpost/web/parity.mjs)
also checks each pose from 51 through 60. Truncating the trial to 51
inputs leaves boundaries 52 through 60 unknown. The rebuilt page
matched the 0.42.0 download byte for byte. This test does not measure
physical input or display latency.
