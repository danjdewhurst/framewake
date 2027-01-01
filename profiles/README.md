# Export the same project for Linux and the browser

[Through the arch](project.json) uses the two [whole-level routes](../docs/scenes.md)
in Mote and Crossing. The [CLI](cli/main.blood) and [Studio](../studio/profiles/panel.mjs)
use the same Blood [project reader](project.blood) and [packer](pack.blood).
Choose a preset by name. Asset order sets the first game to play.

| Preset | Output | Games | Symbols | Optional features |
| --- | --- | --- | --- | --- |
| `check` | Headless Linux TAR | Mote, Crossing | Off | Boundary trace |
| `window` | Linux TAR with an SDL2 player | Crossing | Off | Live controls |
| `pocket` | One self-contained HTML file | Mote, Crossing | Wasm names | Live controls and boundary trace |

These presets package the two games from this checkout. To package your
own, start a [Studio project](../docs/getting-started.md#open-your-own-game-in-studio).
It has its own `parcel` and presets. They keep
the current Crossing editor scene separate. To share an edited Crossing
recording, use **Export → Playable game** as before. The
[asset importer](../assettool/README.md) still builds the Windpost and
Tidewatch packs. This example does not convert those packs or stream
parts of a level.

## Build and play

Start in a trusted checkout on Linux x86-64. Install Blood 0.0.25 with
its licence files, Clang and LLVM's `wasm-ld`. Use a local filesystem
with hard links. The desktop player needs the SDL2 runtime. The
browser player needs WebAssembly, blob workers and Web Crypto on
local files. You can build and play offline.

```sh
set -e
export BLOOD_OFFLINE=1
export BLOOD_WASM_LD="$(command -v wasm-ld)"
mkdir -p target
blood build parcel.main --release -o target/parcel
work=$(mktemp -d "$PWD/target/tour.XXXXXXXX")
target/parcel list profiles/project.json
target/parcel prepare profiles/project.json "$work/game.fwkit"
target/parcel export "$work/game.fwkit" check "$work/check.tar"
target/parcel export "$work/game.fwkit" window "$work/window.tar"
target/parcel export "$work/game.fwkit" pocket "$work/pocket.html"
for name in check window; do
    mkdir "$work/$name"
    tar -xf "$work/$name.tar" -C "$work/$name"
done
(cd "$work/check" && ./play --smoke && ./play --trace > ../trace.jsonl)
(cd "$work/window" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ./play --smoke)
printf '%s\n' "$work"
```

Use a new output name for each command. The CLI stages a complete file
next to the destination and links it into place. It refuses an existing
file or symlink. It prints the SHA-256 of each output. To compile just
one preset without keeping a kit, run the following in the same shell.

```sh
target/parcel build profiles/project.json pocket "$work/direct.html"
cmp "$work/direct.html" "$work/pocket.html"
```

Open `pocket.html` directly. Choose **Run smoke test** for each game.
Expect **Verified boundaries 0–137 of mote** and **0–177 of crossing**.
The player checks fields, ordered facts and recorded checkpoints as it
goes. **Save trace** downloads one JSON line per boundary with the game,
level, position and control mode. A trace omits wall time and I/O progress.

After **Take control**, hold an arrow key or a movement button to move.
To move one tick while paused, focus a movement button and press Enter
or Space. A click from assistive software works the same way.

With a display, run `(cd "$work/window" && ./play)`. Supply a game name
after `./play` to choose a different included game. Space pauses or resumes.
N stops at the next transition. L loads the destination. E activates
a prepared level. C cancels. T takes control when that feature is enabled.
Use the arrows to move, E to enter a door and R to restart the level.
Up jumps in Crossing. Escape exits. Use `./play --smoke` to replay
every selected game from the export directory. The headless player
also accepts no arguments. Only presets with `trace` accept `--trace`.

![After · the Linux player submits West Causeway at boundary 57 to the SDL test device](../docs/profiles-native-after.png)

## Change a preset in Studio

Build [Studio](../studio/README.md) in the same checkout.

```sh
blood build studio --target wasm32-unknown-unknown --emit cdylib --release -o target/studio.wasm
blood run webexport.main -- studio
```

1. Open `target/framewake.html`. Choose **Export → Export presets**.
2. Choose **Open build kit** and select the local `game.fwkit` above.
3. Choose **pocket**. Select **Duplicate**. Rename the copy to `pond`.
   Clear **Crossing** and **Boundary trace**.
4. Select **Save project** to download the new JSON. Select **Export HTML**.
   The file contains only Mote. **Save trace** is absent.
5. To repeat the build at the terminal, use the saved file as the
   project argument to `target/parcel build project.json pond "$work/pond.html"`.

![After · Studio packages a named HTML preset](../docs/profiles-presets-desktop-after.png)

With both games selected, use **First game** to choose which opens
first. Clearing a game leaves the other game first. Select the
same box again to restore the preset's choice. The saved `assets` list
contains only the selected games, in play order. Linux and HTML use
that same order.

**Open project** loads settings from a JSON file. You can edit and save
settings without a kit. A kit contains the project and the compiler
products needed by the presets at preparation time. Opening one keeps
a project you opened or edited. If a new choice needs another target,
symbol setting or game, save the settings and run `prepare` again
with that JSON and a new destination. Reopen the kit and retry the export.
A missing member fails the export. Studio never substitutes another host.

Use only kits from a trusted build. They contain executable code and
HTML templates. Studio treats them as data and runs its own embedded
packer in a separate Wasm instance. A checksum detects accidental damage
but cannot establish who built a kit.

### Project format

The UTF-8 file has schema 1 and a limit of 64 KiB. See the complete
[sample](project.json). Unknown fields, duplicate names, unavailable
features, missing credits and invalid budgets fail validation.

- `title` is the game title. `credits` contains named text entries.
  Each entry can hold up to 8 KiB.
- `presets` contains 1–16 uniquely named records. Use up to 32 lowercase
  ASCII letters, digits or hyphens. The first character cannot be a hyphen.
- `target` accepts `headless`, `desktop` or `html`. All use release builds.
  `symbols` adds Blood's `--symbols`. Wasm then includes a name section.
  Native debug information includes the checkout path. Keep those builds
  local. Changing the checkout path can change their hashes.
- `assets` names one or more games. This checkout builds `mote` and
  `crossing`. Each includes both full levels, their artwork and one FWRN
  round trip. Another project names its own game and supplies at least
  its `NAME.fwrn`. Use lowercase ASCII letters, digits or hyphens.
- `notices` selects extra credits by name. Framewake, Blood 0.0.25,
  its third-party and Unicode notices, and the credits for every
  built-in game always ship.
- `features` accepts `trace` and `controls`. Live controls need a desktop
  or browser player. An empty list leaves recorded playback available.
- `budget` is the level payload reservation limit in bytes, from 22,432
  to 67,108,864. The sample uses 24,576. A game without level files uses it
  as the limit for its `NAME.fwrn`, up to 4 MiB. An export fails with the
  file size when the recording is larger.

## Try a replacement and a rollback

Open Mote in the HTML export. Select **Next door**. At boundary 40
choose **Load next**. The active bundle stays `mote-1.fwlb` while
`mote-2.fwlb` is pending. Choose **Cancel load**. The original frame
and boundary remain, and the reservation drops from 22,432 to 7,120 bytes.

Choose **Open bundle**. Select `crossing-2.fwlb` from the headless export.
The player refuses the wrong file. Retry with `mote-2.fwlb` from the
same directory. Choose **Activate** to enter Moonpool at boundary 41.
The player can also read the embedded copy without a separate file.
**Reset** opens the original recording. Live input never writes to it.

While **Reset** or a game switch loads its first bundle, **Cancel load**
or Escape keeps the current game paused at the same boundary. The
player retains the frame and trace. A late reply cannot replace either
one or cancel a newer request.

![After · the old level stays visible until activation](../docs/profiles-player-desktop-after.png)

### What the loader reserves

A [journey](../doors/journey.blood) owns the recording and the existing
[two-slot scene runtime](../scenes/runtime.blood). A pending request
reserves space before I/O. The loader accepts one completion for the
expected handle, asset revision and tick. A late result cannot free or
activate a newer request. The receiving thread checks the manifest hash,
the bundle checksum and the complete layout and artwork. Only the
simulation owner can commit the transition. It validates the proposed
observation before retiring the old level. Failure leaves the old state
available for retry or cancellation.

The native smoke run starts a scoped file read up to eight ticks ahead.
The simulation may advance the old level only as far as the recorded
transition. The interactive SDL host processes events and redraws the
last frame while waiting.
Cancellation retires the ticket and joins the task before another read.
A blocking local read can delay that join. The browser uses one disposable
worker to decode the selected embedded level or read a chosen file.
Cancellation terminates the worker.

Both players clear held buttons and unsampled taps on pause. A pause
keeps ticks already owed and progress towards the next tick. Cancelling
or failing a load leaves its tick available for retry. A successful step
or transition spends one owed tick. Pauses and load waits add no simulation
time. Taking control starts a new
clock, as does opening a fresh recording. Recorded playback runs at
30 ticks/s and live play at 60 ticks/s, up to one tick per presentation.
Batch tests run without pacing.

| Reserved payload | Bytes |
| --- | ---: |
| Active level, 38 × 46 RGBA arch and up to eight 16-byte solids | 7,120 |
| Prepared level, same upper bound | 7,120 |
| One incoming FWLB file | 8,192 |
| Peak during replacement | 22,432 |

The limit covers these payloads. Recordings, validation scratch, metadata,
allocator overhead, compiler and host memory, display buffers and the
HTML's encoded file contents are separate. The whole HTML travels with
the game. Only the requested level is decoded. A large catalogue would
need separate storage to bound the size of the HTML itself.

### On disk

- The developer kit starts with `FWPK` and a little-endian 32-bit version
  of 1. Each member has a one-byte name length, name, 32-bit payload length
  and payload. A SHA-256 over the preceding bytes ends the file. Limit
  the kit to 32 MiB and an export to 24 MiB.
- Each Linux export is a regular-file USTAR archive with fixed ordering,
  timestamps, owner, mode and padding. HTML stores the equivalent files
  as base64 elements. The launcher is `play` or `engine.wasm`.
  `manifest.json` records schema 1, the title, selected preset and the
  size and SHA-256 of each other member, including `NOTICES.txt`.
- Each [FWLB](../doors/bundle.blood) uses little-endian integers. A
  32-bit version of 1 follows the magic. Five 64-bit words identify the
  project, level, level revision, artwork and artwork revision. Door
  coordinates precede the pond settings or complete platform course,
  then the RGBA pixels. A trailing CRC-32 covers all preceding bytes.
  No native resource handle, pointer or callback appears in a file.

## Verify the example

Run from a committed checkout. The independent checks need Python 3,
Git, tar and `readelf` in addition to the build tools. The browser check also
needs Playwright and Chrome. Give the first script a new directory.

```sh
python3 -IB profiles/verify.py target/profile-proof
python3 -IB profiles/play_test.py target/profile-proof
target/profile-proof/parcel measure target/profile-proof/check
```

On Linux with unprivileged user namespaces, prefix the first command with
`unshare --user --map-current-user --net --` to run both builds and each
native launch in a network namespace with no external interface.

[The build check](verify.py) takes two separate 2D source snapshots of
`HEAD` and uses fresh caches. It rebuilds the CLI in each and builds
Studio from the second snapshot. It compares
direct builds with kit exports byte for byte, including the manifests.
It checks the exact licence documents, archive contents, bundle headers,
checksums, Linux symbols and both native players with one and two workers.
It compares all 316 recorded positions and level IDs with the embedded
reference. The SDL test device checks submitted pixels for travel, live
input, queued cancellation, focus loss and redraws during a load. It
compares steady and burst timing across a door, then checks resume and
takeover after a paused interval. The [Blood tests](../doors/bundle_tests.blood)
also compare state, fields, ordered facts, checkpoints and every RGBA
frame, including at all six transitions. They reject an activation
after staging when the recorded destination disagrees.

[The Chrome check](play_test.py) opens only local files with networking
disabled. It compares Studio downloads with the CLI, including a saved
project that starts with Crossing. It delays worker replies across
cancelled resets and game switches, checks failed loads and retries,
and compares both smoke traces with native playback. It checks keyboard,
pointer and assistive clicks against the resulting positions. Both
hosts test a 100 ms interval with a pause after the first tick.
The two scripts accept `--captures DIRECTORY` to save synthetic images.

The menu captures compare Studio at `d5ead6c8` with the preset build.
The preset and game switch captures compare the earlier preset build
at `dda04dc3` with the fixes at the same viewport sizes. The phone
game switch captures include the full scrolling page.

| View | Before | After |
| --- | --- | --- |
| Studio export menu, 1366 × 830 | [Before](../docs/profiles-menu-desktop-before.png) | [After](../docs/profiles-menu-desktop-after.png) |
| Studio export menu, 390 × 844 | [Before](../docs/profiles-menu-phone-before.png) | [After](../docs/profiles-menu-phone-after.png) |
| First game, 1366 × 830 | [Before](../docs/profiles-presets-desktop-before.png) | [After](../docs/profiles-presets-desktop-after.png) |
| First game, 390 × 844 | [Before](../docs/profiles-presets-phone-before.png) | [After](../docs/profiles-presets-phone-after.png) |
| Switching games, 1366 × 830 | [Before](../docs/profiles-opening-desktop-before.png) | [After](../docs/profiles-opening-desktop-after.png) |
| Switching games, 390 × 844 | [Before](../docs/profiles-opening-phone-before.png) | [After](../docs/profiles-opening-phone-after.png) |
| Pending level on a phone | New | [After](../docs/profiles-player-phone-after.png) |
| Live controls | New | [Portrait](../docs/profiles-controls-phone-after.png) · [Landscape](../docs/profiles-controls-landscape-after.png) |

## Measured cost

In an isolated instance of the exported Wasm module, the Chrome test
cancelled one staged load and committed one restart per tick through
the 1,200-tick live limit of each game. Linear memory at restarts 32
and 1,200 matched at 1,638,400 bytes for Mote and 2,097,152 bytes for
Crossing. These figures include Wasm runtime memory. They exclude the
browser, JavaScript and workers.

The packaged player also handled 32 resets cancelled in one browser
task. With a test worker that held all replies, each cancellation
stopped its worker before returning. Wasm linear memory was the same
after resets 16 and 32. A separate test delayed real worker replies
to check that cancellation kept the previous frame and trace.

The [release measurement](cli/measure.blood) compares embedded replay
with the exported route using both level files already in memory. Each
pass checks the original FWRN observations as it advances. Both paths
start after opening the first level and include travel, return and restart.
The external path includes the eight-tick lookahead, checksum and digest
checks, decoding and activation. Neither timing includes startup, file
I/O, worker scheduling, rendering or output.

These are medians of five processes on a shared Linux x86-64 KVM guest,
12 vCPUs on an AMD Ryzen 7 3800X, Blood 0.0.25 `--release`. Each process
alternates order, warms up for two rounds and reports the median of
nine rounds of 16 trips. Allocation counts are maxima on the calling
thread after warmup. Both paths reported zero managed buffer copies.

| Complete trip | Embedded | External | Added time | Managed allocations |
| --- | ---: | ---: | ---: | ---: |
| Mote, 137 ticks | 59.599 µs | 78.161 µs | 18.562 µs | 33 → 36 |
| Crossing, 177 ticks | 169.431 µs | 190.794 µs | 21.363 µs | 56 → 59 |

The same external trips at `dda04dc3` took 80.078 µs and 191.246 µs
respectively. The ranges overlapped and the allocation counts matched.

On the same guest, offline headless Chrome 159 at 1366 × 830 measured
from navigation to the first animation frame that read 38 from Studio's
boundary control. Each version had two warmups and 12 fresh pages.
Each of the six possible launch orders ran twice.

| Studio build | HTML bytes | Median | Range |
| --- | ---: | ---: | ---: |
| Before presets, `d5ead6c8` | 2,474,646 | 75.95 ms | 69.1–82.2 ms |
| Earlier presets, `dda04dc3` | 2,740,888 | 78.80 ms | 72.5–80.1 ms |
| Explicit first game, `4f02c3a5` | 2,742,171 | 76.45 ms | 71.4–81.0 ms |

The startup ranges overlapped. Studio instantiates the packer only
when needed. The standalone Crossing HTML matched `d5ead6c8` byte for
byte at 599,233 bytes. No physical display or GPU was tested.
