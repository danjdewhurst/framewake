# Build the offline downloads

Use a clean local checkout on Linux x86-64. Run from the repository root.
Install the following tools in advance.

- Bash, Git, tar, GNU coreutils and GNU binutils (`strip` and `readelf`)
- Blood 0.0.25 with its standard library and notices beside the compiler
- Clang and LLVM LLD including `wasm-ld` on PATH

Before going offline, provision the locked official Blood `tar` package
for the [Linux archive writer](archive/package.lock). Run this once per
Blood cache for 2D, full, Gantry and native GLB builds. The engine workspace, shipped
games and Python-only converter kit do not need this package.

```sh
(cd release/archive && blood pkg fetch)
```

Use a new output directory under an existing parent. Set `TMPDIR` to a
filesystem that allows executables. The verifier also needs hard links
there to publish its independent Firefly trial without replacing an
existing file. The final download directory only needs ordinary file creation.

```sh
export BLOOD_THREADS=2
mkdir -p target
bash release/build.sh target/downloads
(cd target/downloads && sha256sum -c SHA256SUMS)
```

Both profiles build without Python or Node.js. Bash checks the tools, anchors
relative paths and extracts a clean Git snapshot. It builds the locked
packer from that snapshot and removes the temporary tree on exit.
The [Blood packer](archive/src/build.blood) selects the build stages.
It uses GNU `env` to isolate native compiler settings from the browser
builds. It publishes the downloads after all stages succeed. `python3 release/build.py` still accepts the same
arguments and starts the Bash command. The independent verifier and test
scripts need Python 3.10 or newer and Node.js 24.

The [Blood exporter](../webexport/main.blood) compares each supplied Wasm
module byte for byte with a release build from the same workspace. Keep
the compiler, linker and build settings the same for both steps. This
rejects stale or damaged modules, including valid modules built from
other sources. The exporter rejects host imports and checks the names and
kinds of required exports against the browser bridge. It trusts the local
toolchain and sources. It does not run
JavaScript or instantiate Wasm. Native Blood code validates the recordings,
example runs and asset packs. Use the independent verifier and offline
Chrome tests to check the browser ABI, rendering and classic workers.

The builder prints the commit and unpacks a local Git archive in temporary
storage. It sets `BLOOD_OFFLINE=1` and uses `BLOOD_CPU=generic` for Linux only.
WebAssembly uses Blood's default target settings. All seven WebAssembly
modules and all packaged programs use release mode. The native Clang
wrapper disables packed relative relocations because they require a newer
loader than glibc 2.34. The builder checks the stripped binaries' glibc
version requirements with `readelf`. This check does not run an older loader.

The output contains Studio (`framewake.html`), `crossing.html`, `tidewatch.html`,
`firefly.html`, `windpost.html`, `mote.html`, `ledges.html`, `motion.html`,
`framewake-linux-x86_64.tar.gz`,
`firefly-assist.json`, `far-lantern.mote` and `SHA256SUMS`.
Open the HTML files directly in a WebAssembly browser. Motion also uses
a local worker. To test its keyboard and touch controls and replay both
Ledge lab exports, install Python Playwright and Chrome. After building,
run the following from the repository root. Choose an unused extraction
directory.

```sh
mkdir target/motion-check
tar -xzf target/downloads/framewake-linux-x86_64.tar.gz -C target/motion-check
python3 -E motion/web/play_test.py target/downloads/motion.html \
  target/motion-check/framewake-linux-x86_64/motion target/downloads/ledges.html
```

See the [Linux quick start](linux.md) for the games and sample files.
The builder creates no tag and publishes nothing.

The verifier runs the [Studio investigation checks](../tools/studio_test.mjs)
with the packaged `wake` and the projects module embedded in the matching
`framewake.html`. It compares Mote and Crossing recordings, explanations,
edits, rejected requests and exported frames offline.

The Linux archive includes `motion` and its sample `fall.fwmr`. The builder
runs `./motion --record fall.fwmr` in the package directory. It embeds that
same recording in `motion.html` before creating the archive. Follow
[Retry a missed jump](linux.md#retry-a-missed-jump) to compare the fall
with a landing.

The [sample builder](archive/src/samples.blood) runs the packaged tools
to create the recordings, pictures and sound. For Far Lantern it creates a
Mote project, moves the last lamp four pixels to the right and records the
extra two ticks. It also bundles the guides, pictures and compiler notices
for offline use. Both download profiles use the same steps.

Blood records the Firefly comparison in a temporary workspace. It restores
the game at boundary 137 and runs the bundled assist with the original
inputs. The first change is the firefly's height at boundary 138. The
ordinary flight hits a thorn at 144. The assisted flight stays in play.

Run `bash release/assist/build.sh --check` to test the recorder. Run
`bash release/assist/build.sh` to write the complete evidence to stdout
without Python. The release verifier also reproduces the example with the
[Linux trial launcher](../starter/RETRY.md#try-one-rule-without-editing-your-project)
and the independent Python comparison tool. The saved files must agree
byte for byte.

## Check the Linux archive writer

After provisioning, run these checks offline.

```sh
(
    cd release/archive
    export BLOOD_OFFLINE=1
    blood check --frozen
    blood lint --frozen
    blood test --engine native --frozen
    bash test.sh
)
```

The [writer](archive/src/main.blood) reads a private staging directory,
sorts each directory and writes a USTAR archive with the commit timestamp
and fixed file modes. It keeps the archive in memory. Blood compresses
it with gzip. The archive and checksum operations run with an empty search path.
The Blood tests run it with an empty search path. They construct USTAR
headers directly and check the entire uncompressed stream against two
fixtures with known reference digests. Run `python3 -IB test.py` from
`release/archive` for the independent Python comparison. Compression can
change the download digest. Verify the published `SHA256SUMS` for each
release.

The same program [publishes the downloads](archive/src/publish.blood).
It reads each named file once, computes the SHA-256 digest in Blood,
reserves a new output directory and writes `SHA256SUMS` last. Input
errors leave the destination absent. An output error can leave a partial
directory. Discard that directory after checking its contents. Choose a
new name for the next build.

## When you need Python

You can play the released HTML, run the Linux games and create a
project with the packaged `framewake` command without Python. The
[Blood Rush web build](../experiments/bloodrush/README.md#play-offline)
also runs without it. Blood packages the Wasm, shaders, browser code,
font and notices. Node.js 24 runs its optional replay and control checks.
The standalone [Blood pixel reader](../experiments/bloodrush/README.md#inspect-a-saved-pixel)
queries saved captures without Python. Making a new capture still uses
Python, Playwright and Chrome.

| Workflow | Python use |
| --- | --- |
| Stable 2D and full download sets | `bash release/build.sh` builds both profiles without Python. The compatibility launcher, verification and comparison tests still use Python. |
| Project generation | `scaffoldbuild.main` builds the generator in Blood. `scaffold/build.py` is a compatibility launcher. Some templates include Python tests. On Linux, Firefly can [compare multiple trusted rules](../starter/RETRY.md) or save one trial in Blood. Its Python launcher supports macOS and independent checks. |
| Experimental viewers | Blood Rush, [Deck](../experiments/deckview/README.md), [Jump](../experiments/jumpview/README.md), [Skyhook](../experiments/skyview/README.md) and [Gantry](../experiments/gantry/README.md) share the Blood packer in [viewerpack](../experiments/viewerpack/main.blood). All five viewers, Gantry’s display test and the [Gantry terminal kit](#gantry-terminal-preview) build without Python. The [Instances](../experiments/instances/README.md) and [Kestrel](../experiments/render3d/README.md) probes use that packer too. Independent checks, measurements and reports still use Python. |
| Asset conversion | The full CLI runs `framewake assets glb` in Blood. The [Linux converter kit](#native-glb-converter) also builds and runs without Python. The portable source kit retains the Python reference. The [standalone previewer](../experiments/assets3d/README.md#preview-with-blood) renders PNGs in Blood. The [parcel viewer](../experiments/assets3d/README.md#open-the-parcel-viewer-offline) builds a single HTML file with the same Blood packer as the other experiments. Regenerating the Blender fixtures uses Blender’s Python interface. |
| Physics comparison | The optional Rapier reference build uses Python to check and extract its pinned source archive. |
| Verification and measurement | The release verifier, browser tests, frame inspection and independent reference checks use Python. These tools stay outside the game loop. |

### Check that packaging works without Python

Run these commands from a clean checkout with the locked archive package
cached. Each test builds once with a restricted tool search path that
excludes Python. Run the whole test with Python available so it can
verify the output independently.

| Download | Regression test | What the restricted build exercises |
| --- | --- | --- |
| Full and 2D | `bash release/test.sh` and `bash release/test.sh --2d` | Compare each download set with the Python compatibility launcher's output. Check the inventory and checksums. |
| Studio 3D | `bash release/test_studio3d.sh` | Reproduce the offline editor kit and check the extracted native and browser tools. |
| Gantry | `bash release/test_gantry.sh` | Build the terminal kit and compare it with the compatibility launcher's output. |
| Native GLB and optional viewer | `bash release/test_glb.sh --viewer` | Build both variants and check that adding the page leaves the native archive unchanged. |
| Python converter source | `bash release/test_assets3d_native.sh --python-reference` | Assemble the source kit without executing the converter. Compare it with the Python reference build. |

The last test also runs in standard CI without `--python-reference`.
The other restricted builds are local release checks. Passing the
standard engine job alone does not verify all six build paths.

## Run the standard CI checks

[Blood / engine](../.github/workflows/test.yml) runs on pull requests
and pushes to main. Python runs only the live rebuild check and the
[0.38.0 API comparison](#inspect-the-2d-public-api).
Use a clean Linux x86-64 checkout with Blood 0.0.25, Git, Bash, Clang,
the SDL2 runtime and `strace`. The GLB tests trace their own child
process to force file creation and rename errors. Allow tracing for these
tests. The [site build](../.github/workflows/site.yml) has its own
locked packages and also runs without Python.

To reproduce the engine job, fetch the locked archive dependencies once.
Run the test steps in workflow order, including both engine groups and
the separate `release/checks` workspace. For an offline run, keep the
package cache, set `BLOOD_OFFLINE=1` and omit the runner setup and cache
actions. Set `BLOOD_NO_VERDICT_CACHE=1` to force every test to execute.

Two more jobs run beside it. Reproduce them from the repository root.

```sh
python3 -IB release/test_experiments.py
bash release/test_node.sh
```

The [experiments check](test_experiments.py) copies the packages under
`experiments` into a temporary workspace with the current root packages.
It checks, lints and tests them. It finds packages from Git and prints
each exclusion with its reason. The [Node suites](test_node.sh) need
Node.js 24 and `wasm-ld`. The script builds the browser modules and
native tools in a temporary copy, then runs their suites without a
browser. Suites that need an experiment's own Wasm stay in its build
script. It lists every command that failed. Both scripts read tracked
files, including uncommitted edits. Keep `TMPDIR` outside the checkout.
When you add a Node suite, add it to the script.

For a second implementation, run [Python reference checks](../.github/workflows/reference.yml)
manually from the Actions tab. It checks the package inventory, USTAR
bytes, GLB kit and converter, paired flight reports and saved Firefly
recording. It requires Python 3.10 or later. Keep the full three-mode
2D release check below as a separate step before publishing.

## Build just the 2D downloads

Use this profile for the [2D release checklist](../docs/stability.md).
It builds the same eight pages, recordings, samples and ten 2D Linux
programs. The default build also includes Skyhook and the GLB importer.
Use a separate destination for each profile. The download names are the
same. Keep `--2d` on the verifier so it expects the corresponding contents.

First run the native checks on a clean checkout. Install the SDL2 runtime
for the desktop test. Its dummy drivers work without a display or speakers.

```sh
python3 -IB release/test_workspace.py
```

This command checks and lints a fresh 2D source archive offline. It compares
the compiler's package map with the tracked package manifests. Then it lists
the tests and requires every case to run in development, release and guarded
release with no cached verdicts. A missing package, a skipped test or a
changed test selection fails the check. It also runs the Firefly assist
tests in all three modes in a separate workspace. That workspace installs
the example rule in place of the stock movement rule.

Run `bash release/check_inventory.sh` on a clean checkout to check just
the package list in Blood. It compares the Git tree with the compiler
map of a fresh 2D source archive. The assist recorder has its own build.
`bash release/assist/test.sh` compares the packaged example with an
independent build from the Blood trial launcher. Add `--python-reference`
to check the Python launcher's output too. The site, reload example,
archive writer, release checks and compatibility fixtures use separate
workspaces.

[Provision the archive writer](#build-the-offline-downloads) before going
offline. Build and verify the downloads from the same commit.

```sh
bash release/build.sh --2d target/downloads-2d
release/verify.sh --2d target/downloads-2d
release/test.sh --2d
```

The builder and verifier each [extract the commit](source.sh) without
the experiments directory, 3D packages or full generator inputs. They use
the [2D workspace](workspace_2d.in) in those temporary trees. Keep it in
sync with the supported members and compiler pin when adding a package.
The 2D check requires a matching offline guide, an exact archive inventory
and a generator that refuses experimental commands without writing files.
The normal build and verification instructions below still apply to the
full profile.

## Check one release candidate

Use a clean checkout at the build commit. Keep complete copies of the
[published 0.38.0 downloads](https://github.com/danjdewhurst/framewake/releases/tag/v0.38.0)
and the trusted candidate in separate directories. Include both checksum
lists. These checks execute the programs in both archives. Use only builds
you trust and keep both directories unchanged throughout the run.

In addition to the [build tools](#build-the-offline-downloads), use SDL2,
Python 3.11 or newer with Playwright, Chrome and Node.js 24. Use a temporary
filesystem that allows execution and hard links. Keep `TMPDIR` short.
Chrome puts a Unix socket under it and can fail with `Socket path too long`
on Linux. For example, set `TMPDIR=$(mktemp -d "$HOME/.cache/fw.XXXXXXXX")`
and export it before testing. Run the command for your profile.
Save the terminal output outside the source tree.

```sh
bash release/test_candidate.sh ../0.38.0 target/downloads
# For a build that omits the experiments, use this instead.
bash release/test_candidate.sh --2d ../0.38.0 target/downloads-2d
```

The [runner](test_candidate.sh) records the revision, profile, tool
versions and archive and manifest hashes. It [verifies the package](#verify-the-package)
first, including the revision in the Linux guide and the sources in each
generated project. This connects the checkout used to test public APIs to
the generator in these downloads.

It then compares the [public API](#inspect-the-2d-public-api) and
[command line](#compare-the-2d-command-line), upgrades the
[edited projects](#upgrade-an-edited-2d-game), opens
[historical files](#reopen-historical-game-files) in Linux programs,
WebAssembly and offline Chrome, and checks
[replay](#compare-every-firefly-tick) from the same source. It checks the
downloads and checkout again before reporting success.

A pass leaves the native workspace matrix, second reproducible build,
physical device checks and public download verification as separate steps.
See the [stability checklist](../docs/stability.md).

## Check the Firefly device reports

Use this on the [physical test system](../docs/stability.md#frame-budget)
with the extracted Linux kit. Keep the original `climb.json`. Record the
machine and build details separately. Keep the window focused for both
commands. Do not run a profiler or another benchmark alongside them.

Start in the extracted kit directory. The commands take about three minutes.

```sh
logs=$(mktemp -d) || exit 1
printf 'Flight logs in %s\n' "$logs"
for mode in paced normal
do
    option=--benchmark
    if [ "$mode" = normal ]; then option=--benchmark-normal; fi
    status=0
    ./firefly-player "$option" climb.json --device \
        > "$logs/$mode.out" 2> "$logs/$mode.err" || status=$?
    printf '%s\n' "$status" > "$logs/$mode.status"
done
```

Keep all six files. A warm-up audio overflow can fail the command even
when the three measured flights pass. From a source checkout with Blood
0.0.25, build the reader and supply the kit recording and the directory
printed above.

```sh
reader=$(mktemp -d) || exit 1
(cd release/checks && blood build flightreport.main --frozen -o "$reader/flightreport")
"$reader/flightreport" /path/to/climb.json "$logs"
```

Run `bash release/test_flights.sh` to check the command with synthetic
logs. For an independent comparison use Python 3.10 or later with
`python3 -IB release/check_flights.py /path/to/climb.json "$logs"`.
The native reader requires regular files and rejects unpaired UTF-16
surrogate escapes in device JSON.

The reader checks the packaged recording digest, observed SDL setup, tick
and presentation totals, work budget and failure counters. It reports
intervals between presentations and missed deadlines separately. It
checks sample counts, percentile order and bounds from the 60 Hz schedule.
These checks can flag inconsistent totals. The logs lack the individual
timings needed to prove a timeline was possible or recalculate percentiles.

- **Exit 0** means the reports agree and the recorded work meets the budget.
- **Exit 1** means a measurement failed or the evidence is invalid. Inspect
  both error logs. Repeat the pair in a new directory after fixing the cause.
- **Exit 3** means a device observation needs independent verification.
  A missing focus sample is unknown. A sample without focus requires a repeat.

Even exit 0 leaves physical hardware, continuous focus, keyboard handling,
resize, visible presentation, audible sound and the offline Chrome run
to check. A dummy driver cannot supply hardware evidence.

## Reproduce the Mote recording

The builder uses the packaged generator to create a disposable minimal
project. It follows [Move the last lantern](../minimal/README.md#move-the-last-lantern)
and saves the release demo's `--record` output directly. The download pairs
with `mote.html`, which keeps the original rule. The recording contains
inputs and states. It cannot establish which source produced them.

To reproduce it, extract the Linux archive and run
`./framewake new pond --template minimal` in the extracted package directory.
In `pond/game/game.blood`, change `x: 280, y: 48` to `x: 284, y: 48` and
`DEMO_TICKS` from 124 to 126. Run these commands from that new project.
Use a fresh output path.

```sh
export BLOOD_OFFLINE=1
blood build demo.main --release -o demo
./demo --record > far-lantern.mote
```

## Inspect the 2D public API

Use Blood 0.0.25 and Python 3.10 or later. Run the following command in
the checkout to print the current inventory in name order.

```sh
python3 -IB release/check_api.py
```

The [inventory](check_api.py) uses the compiler's public visibility,
including declarations without an explicit `pub`. It compares function,
layer and implementation signatures. It also compares the declaration
text for structs, enums, services, bundles and constants. This catches
changes to defaults, variant order, method signatures and FFI bindings.
The five manifests cover package capabilities, dependency permissions and
linked libraries. The comparison ignores the package version number.

The [upgrade test](#test-a-2d-file-upgrade) checks the same inventory
against the published 0.38.0 packages. It expects all 290 declarations
and 34 implementations, plus the [reviewed additions](compat/additions.txt).
The additions include the jump attempt and timing types, their equality
implementations and generated JSON implementations for private reports. The optional
[desktop observation service](../desktop/README.md#inspect-the-active-device)
adds the `Measured` bundle, `Observation`, `Device` and its equality and
JSON implementations. The existing `Live` bundle still provides `Host`.

| New method | Effect on existing games |
| --- | --- |
| [Clock.advance_hz](../engine/clock.blood) | Chooses a tick rate explicitly. `Clock.advance` still uses 60 Hz. |
| [View.mask](../draw/mask.blood) | Blends one colour through 8-bit coverage, as for an antialiased glyph. Existing drawing calls give the same pixels. |
| [Track.pump_counted](../desktop/track.blood) | Counts forced audio queue discards up to the maximum `u64`. A reset leaves the count alone. `Track.pump` still works without a counter. |
| [Track.pump_measured](../desktop/track.blood) | Stores the same count and the queue depth and mixer state at the first discard in `AudioOverflows`. |
| [reduce_inputs](../docs/replay.md#reduce-a-failing-recording) | Returns a separate input tape that still reproduces a selected failure. The callback and replay budget come from the game. |
| [Replay.can_record](../engine/replay.blood) | Checks the tick and available space without changing the replay. `Replay.record` still checks before saving. |
| [jump_attempt and MovementRun.jump_attempt](../docs/movement.md#follow-a-jump-press) | Trace a played press from the current airborne interval through expiry, replacement or landing. |
| [MovementTerrain](../docs/movement.md#share-terrain-across-runners) | Share a static map and its collision index across controllers. Existing recorders and direct tile sweeps keep their interfaces. |
| [MovementRecording.branch](../docs/movement.md#resume-at-a-saved-boundary) | Keep part of a run, then play new inputs from the saved controller state. The original keeps its full history. |
| [MovementRecording.edit_input](../docs/movement.md#edit-a-recorded-input) | Set, append or trim input on a copy. Keep the same terrain and rules. |
| [MovementRecording.retime_jump](../docs/movement.md#move-one-jump-press) | Move a press to a free tick in a separate recording. The FWMR v1 format stays the same. |
| [MovementRecording.jump_options and JumpOptions.report](../docs/movement.md#find-another-time-to-jump) | Suggest and report earlier and later launch opportunities for a missed press. Neither method changes the recording. |
| [JumpAttempt.report](../engine/movement_report.blood) | Formats that observation as JSON. The existing tick and jump comparison reports keep their formats. |

Read every reported difference. A comment or private field inside a
compared declaration can also change its text. An identical signature
cannot prove identical behaviour. The consumer checks the resolved values
of the five public constants and the file operations below.

## Compare the 2D command line

Use a [verified 0.38.0 Linux download](https://github.com/danjdewhurst/framewake/releases/tag/v0.38.0)
and a trusted [candidate generator](../scaffold/README.md). The candidate
can include the experimental tools. Use the prerequisites for the file
test below, an executable temporary directory and Linux `/dev/full`.

```sh
python3 -IB release/test_cli_compat.py ../0.38.0/framewake-linux-x86_64.tar.gz target/framewake-2d
```

The [test](test_cli_compat.py) checks the archive digest. It runs
both tools with an empty search path. It compares the default game
with explicit Firefly and checks the headless, desktop and web entry
points for the three original game templates. It checks exit codes for
success, bad requests and failed writes. It verifies that occupied
destinations and pack inputs stay intact. It also compares Windpost and
Tidewatch packs, PNG sheets, WAV clips, replacements and diagnostics.
The comparison requires `blank` and `studio` after `minimal` and the new Windpost
`import-bloodsynth` command. It ignores the optional Skyhook and GLB help text.
It inspects the project files without compiling them.

Run `python3 -IB scaffold/test.py --2d` for the
[fresh project builds](../scaffold/README.md). Install Node.js 24
and `wasm-ld` first so that the web checks run. Use Linux x86-64 with
SDL2 2.0.18 or later in the 2.x series for desktop tests.
The [edited game test](#upgrade-an-edited-2d-game) builds the original
0.38 games and copies with updated libraries.

## Test a 2D file upgrade

Use a local copy of the Linux x86-64 archive from
[Framewake 0.38.0](https://github.com/danjdewhurst/framewake/releases/tag/v0.38.0).
Keep it separate from the candidate. On Linux x86-64 use Bash, GNU coreutils,
tar, gzip, cmp, Python 3.10 or later, Blood 0.0.25 and Clang. Set `TMPDIR` to an executable
filesystem. The test works offline without SDL, a display or a Git checkout.

```sh
bash release/test_compat.sh ../0.38.0/framewake-linux-x86_64.tar.gz
```

The [test](test_compat.sh) checks the pinned SHA-256 before extracting
and running the old generator. It compiles [one small game consumer](compat/main.blood)
against the five packages shipped in the generated Windpost project and
against the current sources. Each build has its own workspace and cache.

- Read a [timeline](compat/timeline.blood) with a recycled entity slot,
  scheduled motion and a partly consumed clock. Check the remaining steps.
- Compare two [maps and jumps](compat/jump.blood). A solid ceiling blocks
  the jump. A ledge lets the rider rise through it and catches the descent.
  Check canonical bytes, positions and flags. Distinguish a changed
  intermediate pose from a malformed recording.
- Load `fall.fwmr`, `dusk.wpap` and `default.twap` from the archive.
  Check the atlas pixels and all decoded effect samples against the file.
- Require identical bytes for all five files written by the consumer.
  [Test each reader](compat/rejection.blood) with a one-byte truncation,
  a trailing byte, an unsupported version and inconsistent counts. Keep
  the decoded value and verify that it still encodes to the original bytes.
- Exceed the host's world and input capacities independently. Try a complete
  65,537-cell map, a 36,001-tick movement recording and an overlong effect. Keep
  the pack length and refresh the checksum for changed header fields.
  Check corrupted audio separately with the old checksum.
- A changed X position after the first input must report divergence at
  boundary 1. An invalid final flags byte must make the whole recording
  invalid even with that earlier difference.

The [1.0 gates](../docs/stability.md) also cover edited projects and
game-specific documents. This test checks the public decoders in isolation.
Keeping an active selection or undo history on a failed import requires
separate checks in the application.

## Reopen historical game files

Use Linux x86-64, Blood 0.0.25, Clang, Node.js 24, Python 3, Bash,
GNU tar and an executable temporary directory. Get the Linux archive,
`far-lantern.mote`, `firefly-assist.json` and `ledges.html` from the
[0.38.0 downloads](https://github.com/danjdewhurst/framewake/releases/tag/v0.38.0).
Keep them in one directory. In the candidate checkout, pass a **trusted**
new download directory from [the release build](#build-just-the-2d-downloads)
as the second argument. This runs its native programs and WebAssembly.

```sh
node release/test_games.mjs ../0.38.0 ../new-downloads
```

The [test](test_games.mjs) pins the four old downloads by SHA-256. It
uses the candidate checkout's JavaScript bridges with the candidate
pages' embedded modules. It runs offline without opening a browser.

- Load Mote v1 from the old generated project and the v2 lamp recording.
  Keep missing settings unknown. Compare the generated native reader,
  WebAssembly replay and original bytes after failed imports.
- Reopen both Firefly flights. Change the losing run at tick 137.
  Check the cursor, both branches and the recorded future after rejected
  replacements. Replay the assist evidence in the native Firefly command
  and WebAssembly. Compare the native summary with the Python reader.
- Use the old Ledge lab module to produce a terrain comparison and
  a rule change. Reopen both. Verify each runner's movement bytes
  against the old writer, the current module and native `motion`.
- Open the [Crossing scenes and Studio project](documents.mjs).
  Compare both runs, apply the patch from the old guide and preserve
  the inputs after the fall. Reject a bad edit and undo the good one.
- Follow the Gull Haven voyage to arrival and branch at turn two.
  Keep the original and the new orders when a replacement fails.
- Load the Windpost maps, keys and both routes. The original falls
  after 60 ticks. Five ticks of grace let the same 583 inputs reach the
  mailbox. Reject bad routes without clearing the pending map redo.
- Import old Windpost and Tidewatch packs, PNG sheets and WAV clips.
  Compare edited packs byte for byte. Accept 24,960 samples in Windpost
  and 24,000 in Tidewatch. Reject one more sample, a truncated replacement
  or a newer pack version, even with a valid checksum. Check that the
  edited packs, decoded sounds, both voyages, both routes and the
  pending redo survive.

### Test the downloads in Chrome

For a separate offline browser check, install Python 3.10 or later,
Playwright for Python and Google Chrome on Linux. In **each** directory
put the eight standalone HTML pages, `far-lantern.mote`,
`firefly-assist.json` and `SHA256SUMS` from that build. Use a trusted
candidate. The test pins the 0.38.0 checksum list and checks the files
against each build's list before opening a page.

```sh
python3 -EB release/test_browser.py ../0.38.0 ../new-downloads
```

The [browser test](test_browser.py) saves runs, projects and assets from
the old pages, then opens them in fresh candidate pages with networking
disabled. It also tries the two published samples and a Mote v1 file
derived from the v2 sample. It checks results on screen and downloads
the work again after rejected replacements. Playwright supplies the
bytes when the page opens a file chooser. This leaves the operating
system's own dialog untested.

## Compare every Firefly tick

From the repository root on Linux x86-64, use Blood 0.0.25, Clang,
`wasm-ld`, Node.js 24, Bash, GNU coreutils and an executable temporary
directory. No display or network connection is needed.

```sh
bash release/test_replay.sh
```

The [test](test_replay.sh) runs the [native movement test](../engine/cadence_tests.blood)
with two and four workers in development, release and guarded release.
Each process compares parallel movement to its own serial reference.
It then builds temporary copies of the engine and Firefly game with
[state observers](replay/observe.blood). It adds no exports to shipped
builds. A development build of `Game.step_traced`
supplies a native headless reference for two flights. One collects all
12 lights in 1,200 ticks. The other hits a thorn at tick 143.

Each flight runs headless and on four [display schedules](replay/exercise.blood)
in native and Wasm development and release builds. The schedules use 30,
60 and 144 Hz and a 60 Hz run with a one-second stall. Each ends seven
nanoseconds beyond the final tick. The test checks the clock after every
frame. The stall serves four ticks on native and eight on Wasm, matching
the two players. The clock drains the remaining 56 or 52 ticks without
advancing time.

At every scheduled boundary the test compares `Session.step` with
`Session.step_traced` and checks the recorded input. It seeks both
sessions to boundary 137 and compares `replay_one` with traced stepping
through the last tick.

The test drives neutral inputs with a seeded engine random stream.
Firefly itself needs no random state. Save the stream at boundary 120
and regenerate the draws up to the seek. The [comparison](replay/compare.mjs)
checks the stream word, world archive, actor identities, sensors, score
and status at every boundary. It checks both draws, controls, movement,
poses and ordered event records for every tick. Missing, repeated and
extra records fail. This covers simulation state and excludes presentation,
audio, device input and temporary collision buffers.

## Upgrade an edited 2D game

Start with a trusted game created by the 0.38.0 Linux generator. Keep
the [published archive](https://github.com/danjdewhurst/framewake/releases/tag/v0.38.0)
and your original game. Use Linux x86-64, Bash, GNU coreutils, findutils,
grep, diffutils, tar and gzip. Stop writers in the project and its parent.
Both directories must be trusted. Use a writable parent on a filesystem
that can run the extracted generator. Use a verified new generator or
build it from this checkout. The helper executes both generators.

Run from the repository root. This example prepares a copy of a Mote
project at `../My pond`. Use `firefly` for the default game or
`windpost` for the platformer. Give the copy a new name without a slash.

```sh
export BLOOD_OFFLINE=1
blood run scaffoldbuild.main --release -- --2d --verify target/framewake-2d &&
  bash release/upgrade_038.sh ../0.38.0/framewake-linux-x86_64.tar.gz \
    target/framewake-2d minimal "../My pond" "Pond trial"
```

The [helper](upgrade_038.sh) checks the old archive digest. It generates
clean old and new templates in private scratch space. It compares the
original workspace and libraries with the old template before replacing
`vendor` in the copy. It adds only `vendor/webexport` to the workspace.
It keeps the old bundling helper for the project's existing Node.js build
script. Fresh projects use the Blood exporter alone.

For Windpost the helper also updates the top-level `studio` and `LICENSE`.
It keeps the project's 0.38 browser interface. In the copy only, it
removes `post_jump` and `post_reduce_jump` from the exporter's required
Wasm functions. The old workshop does not provide jump reports. Fresh
Windpost games still require both functions.

The helper keeps game files, local tests, web sources, recordings and
hidden files. It skips top-level `.git`, `.blood` and
`target`. Save anything you want to bring over outside those paths.

Use the actual project directory. The helper refuses a linked project
root, an occupied destination, a changed or renamed workspace or library,
or links and special files in the inputs to copy. Keep a plain
source copy and review local library changes separately if it reports
a conflict. It publishes the directory only after copying succeeds.
It does not build your game or rewrite the original.

Only after the helper reports success, check the copy at the absolute
path it prints. Run its tests and replay a recording you saved before
upgrading. For example, if your Mote project contains `original.mote`,
run the following from the same checkout. Use the physical directory
even if you reached the checkout through a symbolic link.

```sh
(
  set -e
  unset CDPATH
  cd -P -- "../Pond trial"
  export BLOOD_OFFLINE=1
  blood check
  blood lint
  blood test --engine native --release
  blood run demo.main --release -- --compare original.mote
)
```

Inspect any differences before keeping the trial. To roll back, return
to the original directory and use its existing sources and recordings.
Discard only the trial after saving any further edits.

To reproduce the [upgrade test](test_upgrade.py), also install Blood
0.0.25, Clang, Python 3.10 or later, SDL2 2.0.18 or later in the 2.x
series, Node.js 24 and `wasm-ld`. Use an executable temporary filesystem.

```sh
python3 -IB release/test_upgrade.py ../0.38.0/framewake-linux-x86_64.tar.gz target/framewake-2d
```

For each game the test first shows that a new test fails on the stock
game. It edits the game, checks development, release and guarded release,
then builds and plays the original and upgraded games with dummy SDL
drivers. It compares recordings, headless reports and native/Wasm output.
It also checks conflict handling and returns to the original after
discarding a damaged trial. This does not test a physical display or
interactive browser input.

## Verify the package

Use Bash, GNU coreutils, sed, diffutils and SDL2 2.0.18 or newer in the
2.x series. Use Node.js 24 for verification. The Mote tests import
`crc32` from `node:zlib` to check changes to recordings.
Run from the source commit that produced the downloads.
Verify only trusted local builds. This runs the packaged code.

```sh
release/verify.sh target/downloads
```

The check covers destination refusal, the file lists and checksums, notices,
documentation, embedded WebAssembly, CLI smoke tests and regenerated samples.
It follows relative links and image paths in the extracted Markdown guides.
The target files must be present inside the package.
The verifier recreates `fall.fwmr` with the packaged `motion` and compares
the bytes. It runs `example/terrain_test.py` against that binary to check
both outcomes, the comparison report and rejection of invalid recordings
and unsafe output paths.

It rebuilds all eight HTML files from their embedded modules and the source
commit. It compares each complete page, including its
startup code, styles and licence text. It checks that the sample extracted
from `motion.html` matches the packaged `fall.fwmr` before rebuilding the
page with that sample. It checks that the Motion module has no imports
and tests the browser bridge against the packaged `motion`.
For Motion and Ledge lab it compares each embedded module with a fresh
release build. For Ledge lab, all 336 width and timing
combinations must give the same JSON in the page and the native example.
For each of the 28 widths it also checks that the two terrain exports are
identical.
For Crossing, Firefly and Windpost, it checks a native WAV export against
the matching browser effect. Both channels must include the entire final
effect, starting on the tick that triggered it.
The Firefly check compares the demo with `climb.json` and confirms the loss
in `glide.json`. It verifies the first and last differences, count of
changed boundaries and unmatched tail. It branches at tick 90 and checks
that a failed import leaves both flights intact. It replays both traces in
`firefly-assist.json` with the WebAssembly from `firefly.html`. The generated
Firefly project must reproduce the comparison byte for byte.

Studio must open the packaged `jump.fw.json` at boundary 38. Both recordings,
including the inputs after the fall, must match the supplied JSON files.
The world and controller reports must agree with the packaged `wake` commands.

The Windpost check matches the packaged maps and inputs against the
browser module, repairs the ledge and undoes the change. The native
check replays the seed 42 fall and verifies the ledge and input repairs.
It checks the first difference, the number of changed poses and the final
outcomes. It compares the jump image and two paused views with the reference
images. The player must also reproduce `demo.keys` from SDL events.

The packaged and generated tools must rebuild `dusk.wpap`. The browser
module must retain both routes across the swap and keep the pack after
rejecting a Tidewatch file. The verifier checks the exported fall against
the module's samples, imports the PNG and WAV into the daytime pack,
and checks the resulting frame, audio and recorded SDL inputs.

The builder runs `post route original.fwtm demo.keys` to make `original.fwpr`
and `post tune original.fwpr grace 5` to make `grace.fwpr`. Verification
regenerates both files, extracts the map and full recording and checks
that the embedded Windpost module returns identical route bytes.
The route comparison must first differ in grace at boundary 47, count
14 changed poses through boundary 60 and report both final outcomes.
The packaged and generated Linux players must produce identical PNGs for
each route at boundary 52. The two routes must show different frames.

For Windpost (ticks 46 and 51) and Crossing (ticks 27 and 29), the check
compares the full JSON reports from the native tools and embedded WebAssembly
for the walk off the ledge and the failed and successful jumps. It compares
the final played ticks too. The native tools and the browser interfaces
must reject the first unused tick.
The generated Windpost tool must reproduce both route files, the same reports
and the same rejections. The Crossing recordings must differ only in jump
grace. Both must keep the full input sequence, even after a fall.

The packaged `framewake assets` commands produce the Windpost and Tidewatch
samples. The verifier compares both palettes, every sound and edited packs
with the game tools. In the full build it also checks the experimental
GLB importer against the Python reference, including invalid files and failed writes. The tested
executable runs with an empty search path.

The packaged generator creates a blank project, a Studio project and the Firefly, Windpost
and Mote games with an empty executable search path. The check compares
each project with its source inventory. It builds the games' native programs
and checks the recordings and still images. Mote must replay from tick 120
and light the last lantern at tick 124. The embedded Mote module must pass
the input, timing and rendering tests and finish the same route at tick 124. The generated
project checks every demo state and RGBA frame against native output.

The generated demo reads the saved settings from `far-lantern.mote`.
The third centre must be (284, 48) there and (280, 48) in the current
game. A saved input edit must use the current settings.

The unchanged demo replays `far-lantern.mote`. Only boundary 124 differs
in the shared interval from 0 through 124. The saved `lit` mask is 3 and
the replay wins with 7. The saved flight wins with 7 at tick 126, leaving
two unpaired boundaries. The native and WebAssembly reports must agree,
including the inspected states at boundaries 124, 125 and 126. A
separate copy of the generated project must
reproduce the download byte for byte after the two edits.

The generated demo must also compare the two files directly in either
order. The inputs match through 124. Only the lantern mask differs.
Reversing the order swaps the reported values and the side with two
extra boundaries. The negative test changes only the final input of
the longer recording. The comparison must find it at boundary 126.
The single-boundary query must identify that changed input even though
both final positions and all three lanterns match. The stock comparison
also checks the start, the lantern change at 124 and the first unpaired
step at 125 in both file orders.

The [two short flights](../minimal/README.md#find-where-two-paths-meet-again)
must split at 1 and 3 and meet at 2 and 4. Starting a search at 2 must
find the second split. Starting at 4 must find none. In the far lantern
sample, the positions match throughout. The lights differ at 124 with
no later shared boundary to check.

At boundary 124 the release check verifies the input into that boundary,
the positions on each side of the step and the replay's lantern check.
The last lantern is eight pixels from the spirit. The squared distance
of 64 meets the inclusive limit of 64. The original has no stored win
rule. Its explanation must report just the recorded observations. The
replay has no step at boundary 125. When the edited build reads the stock
recording, the squared distance is 144 and the lantern stays dark.

Changing input 123 of the download to Up delays the win from 124 to 126
in the current game. The generated demo must keep the two remaining
Right inputs. Its output must match a retry with Up, Right, Right from
boundary 123 byte for byte. An edit at 124 must fail without writing a
recording because the unedited replay has already won.

The headless demo and SDL player must reproduce the original 124-tick
route by taking control of the longer recording at boundary 123 and
moving right. A second SDL check uses a detour with a different prefix
and final input. The player must keep that prefix and replace the final
input. Starting a fresh demo or keeping the whole detour fails the check.

For both the demo and the download, the WebAssembly player tries two routes
from the last shared input. One moves right and the other waits for one
tick. Each trial must match the native retry byte for byte. Discard must
restore a separate live flight that moved left and preserve the imported
file.

The verifier compiles the three generated 2D projects to WebAssembly and
compares their modules and pages with the downloads.
Use the same Blood and LLVM tools as the builder for this byte comparison.
In the full build, the builder compiles `skyhook` from a project created by the packaged
generator. Verification creates another copy, checks every source byte,
runs the game tests and compares the two executables' reports. It covers
a rule retry, positive and negative lift shifts, recordings of different
lengths and an invalid edit that would overlap the rider.

The four packaged players and the generated Mote player run with dummy
SDL video and audio.
No display is needed.
The checksums detect changes against a trusted copy of the manifest.
They cannot establish who built a download.

To compare independent builds, use the same commit, toolchain and system
libraries. Tar entries have fixed ownership, modes and order. Tar and gzip
use the commit time. A different linker, compiler or compression library
can change the output.

The test sets its own `TMPDIR` under `target`. The filesystem there must
support hard links and allow programs to run.

```sh
release/test.sh
```

This test builds twice with different temporary paths and permissions.
The first build has no Python on PATH. The second uses the Python launcher.
It replaces Skyhook in the full build or the generator in the 2D build
with an unrelated executable. The verifier must detect the substitution.
It disables the Crossing, Firefly, Windpost, Mote, Ledge lab and Motion startup
scripts one at a time in a temporary copy and updates the checksums. Verification must
reject each changed page. It must also reject four changes with updated
checksums. One replaces `fall.fwmr` in the archive with a valid retry.
A second replaces only the sample in `motion.html` with that retry.
A third adds a newline to the Firefly comparison. The last replaces
the Mote recording with a flight that holds both vertical directions on
the final tick. They cancel, so every recorded position and lantern bit
stays the same. Verification must still detect the different input.

## Studio 3D offline preview

Build this separate experimental kit from a clean Linux x86-64 checkout.
Use the [Gantry prerequisites](#gantry-terminal-preview), GNU findutils
and `wasm-ld`. Provision the archive writer before going offline.
The builder uses Blood and the existing Studio build scripts. Verification
also requires Chrome with WebGL 2, uv and a cached Playwright package.
Use the verifier only on a trusted local build. It runs the extracted
program and opens the extracted page.

```sh
mkdir -p target
bash release/studio3d.sh target/studio-preview
uv run --offline --no-project --with playwright python -EB release/verify_studio3d.py target/studio-preview
bash release/test_studio3d.sh
```

The test builds twice with different temporary paths and permissions.
It compares the downloads byte for byte and checks modified archives.
To try the kit, use an empty extraction directory.

```sh
cd target/studio-preview
sha256sum -c SHA256SUMS &&
    tar -xzf framewake-studio3d-experimental-linux-x86_64.tar.gz
cd framewake-studio3d-experimental-linux-x86_64
./studio-evidence compare example.sobs
```

Follow the [quick start](studio3d.md) in the extracted README. The
[example project](../experiments/studio3d/example.fws) is a direct
**Save project** from Studio's opening example. The build creates its
native observations and converts the parcel deck from the GLB fixture.
The offline browser check saves the example again, compares the bytes,
opens the project and tests the converted deck.

## Gantry terminal preview

This experimental Linux x86-64 download is independent of the stable
downloads. It packages the [terminal investigations](gantry.md) for a
moving lift and three local Blender decks. Start with
`./yardcli --trace-observations held.gobs 32 37` in the extracted
directory. Recover the scene from this capture and try a fourth grace tick.
Then use `./yardcli --explain touchdown.gscn no-jump.gscn` to find
the press at input 36 that expires before both couriers
land at 50. Move a landing deck at input 32, then supply 18 control
bytes to stop at contact. The `edge.fjmp`
study preserves the deck comparison and the delayed jump at boundary
59. The build converts the
checked GLB files with the offline importer and verifies their digests.
Use a clean checkout on Linux x86-64 with Git, tar, Bash, sed, GNU
coreutils, Blood 0.0.25 and its notices, Clang with its native
linker, `readelf` and `strip`. [Provision the archive writer](#build-the-offline-downloads)
before going offline. The terminal build needs no Python, Node.js,
`wasm-ld`, SDL or OpenGL. Bash stages the commit and compiles the
[Blood builder](archive/src/gantry.blood). The independent verifier and
the test script require Python 3.11 or later.

```sh
mkdir -p target
bash release/gantry.sh target/gantry-preview
python3 -B release/verify_gantry.py target/gantry-preview
bash release/test_gantry.sh
```

The builder uses a generic CPU target. It checks both executables,
shared libraries and glibc symbol requirements after stripping. Test the
runtime on the oldest target system separately. The verifier executes
both tools. Use it only with a trusted local build. It checks the manifest,
member list, permissions, guide and notices against the checkout and
installed compiler. It reproduces all twelve recordings and their captures
with an empty search path and no display. It checks each recovered scene
and every row of the recorded trace. A damaged last delta must block
inspection even at spawn. It checks the deck move at
33, the preserved input prefix and contact at 50. It checks the first
changed values and the control counts, including unused controls after
a fall. It also compares both contact reports after the buffer expires.
For each timing edit it checks
the two press bits and the checksum independently, then reverses the edit
and compares the bytes with the original recording. It recreates the
study, checks each pack, recipe and capture extracted from it, and
rejects a damaged final capture before returning any earlier pack.
The last command builds twice with different paths and permissions. It
also checks that verification rejects an early archive end marker,
truncated notices and guide, a substituted pack, recordings and
captures from a different run, altered controls even with matching
recordings and captures, and a valid study at the wrong boundary.

For a public preview, tag the tested commit under `gantry-cli-vX.Y.Z`.
Publish `gantry-cli-experimental-linux-x86_64.tar.gz` and `SHA256SUMS`
as a prerelease. Leave GitHub's latest release on the stable 2D tag.

## Native GLB converter

Build the [converter and previewer](glb.md) for Linux x86-64. The kit has
the same Blood importer as `framewake assets glb`, the Blood PNG previewer
and four models with reference hashes. The recipient needs glibc 2.34 or later.
The kit runs offline without Python, Blender or a Blood installation.

Use a clean checkout with the Linux build tools and [locked tar
package](#build-the-offline-downloads). Add GNU sed to stage the preview
workspace. Use a temporary filesystem that supports hard links. This build
skips Node and `wasm-ld`. Choose a new output directory. The independent
tests need Python 3.11+, diff, grep and a temporary filesystem that
supports hard links and symbolic links.

```sh
mkdir -p target
bash release/glb.sh target/glb-kit
python3 -B release/verify_glb.py target/glb-kit
bash release/test_glb.sh
```

The builder checks the architecture, libraries and glibc requirements of
both stripped tools. It renders the lighthouse before publication and
compares every input and generated pack with
[the fixture manifest](../experiments/assets3d/fixtures/SHA256SUMS).
Verify only trusted local builds at the same commit. The verifier checks
the manifest, members, file modes, notices, guide and models. It runs
both tools with an empty PATH. It checks the pack bytes and JSON fields
against the independent Python converter, and the decoded PNG pixels
against four reference renders. It also checks refused inputs and occupied
output names. The test rebuilds under a different umask and checks changed
files with renewed checksums.

To ship the [offline viewer](../experiments/assets3d/README.md#open-the-parcel-viewer-offline)
alongside the native kit, add `wasm-ld` and the GNU coreutils commands
`timeout`, `readlink`, `ln` and `sha256sum` to PATH. This build still
works without Python or Node.

```sh
bash release/glb.sh --viewer target/glb-with-viewer
python3 -B release/verify_glb.py --viewer target/glb-with-viewer
bash release/test_glb.sh --viewer
```

The verifier rebuilds `deck.html` from the same Git revision and compares
the bytes. The test checks that both profiles produce the same archive.
It also checks a missing linker, a linked page, a reordered manifest and
an altered page with a renewed checksum.

Tag the tested revision under `glb-vX.Y.Z`. Publish
`framewake-glb-experimental-linux-x86_64.tar.gz`, `deck.html` and
`SHA256SUMS` together as a prerelease. Keep the stable 2D version as
the latest release.

## Offline 3D converter

This [experimental source kit](assets3d.md) includes a Python converter,
four GLBs, their test data and a self-contained guide. It has no viewer
or compiled code. Build it on Linux x86-64 with the same cached Blood
0.0.25 archive writer as the other kits. Use a clean checkout with
Bash, Git, Clang, GNU coreutils and tar. The build does not run Python.

```sh
mkdir -p target
bash release/assets3d.sh target/deck-kit
python3 -B release/assets3d.py verify target/deck-kit
```

Use a new output directory under an existing parent. The builder reads
the selected blobs at HEAD and appends that revision to the guide.
If publication fails, use a new directory. A partial set without
`SHA256SUMS` is incomplete.

The converter and verifier use Python 3.11+. To build with only Python
and Git, use `python3 -B release/assets3d.py build target/reference-kit`.
Both builders produce identical tar data. The gzip encoding can differ.
Run `bash release/test_assets3d_native.sh` on Linux to check the download
manifest and every USTAR byte against the committed files. The test passes
the verified fixtures to the native importer. It uses `strace` to test
failed staging and replacement, and a file size limit to test short writes.
The test host must permit tracing child processes. You also need diff,
grep, cmp and a temporary filesystem that supports hard links and symbolic
links. These tools stay out of the downloads.

Add `--python-reference` to exercise the portable Python converter and
compare the uncompressed archives with gzip. Run
`bash release/test_assets3d.sh` for the independent converter checks.

Verify trusted local builds against the same commit. The verifier checks
the download set, checksum, archive members and exact contents before
running the extracted commands with an empty search path. The test builds
twice under different paths and permissions. It also exercises a tar
extraction and rejects changes to the converter, guide, licence, lighthouse
and archive structure even with updated checksums.

Tag the tested commit under `assets3d-vX.Y.Z`. Attach
`framewake-assets3d-experimental.tar.gz` and `SHA256SUMS` as a prerelease.
Keep the latest release on the stable 2D tag.
