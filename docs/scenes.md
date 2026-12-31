# Take a player through a door and back

[Scene replay](../doors/session.blood) runs Mote and Crossing with two
levels each. The spirit can carry lit lanterns into Moonpool. The courier
can jump the gap on West Causeway and come back to Old Harbour. Follow
the original, try a different route, then discard the trial and step
through the original future.

This checkout example changes the **running game**. The layouts and door
art are bundled. Entering a level replaces the whole previous level. It
does not edit a project file, stream regions or change the existing game
players, their saves or the Studio editor.

![After, Mote at the first door with one lit lantern](doors-mote.png)

## Play offline

Use Blood 0.0.25 and Clang from the checkout root. For the web build also
put `wasm-ld` on the path. Use a fresh output directory for recordings.

```sh
set -e
export BLOOD_OFFLINE=1
mkdir -p target
export BLOOD_WASM_LD="$(command -v wasm-ld)"
blood build doors --target wasm32-unknown-unknown --emit cdylib --release -o target/doors.wasm
blood run webexport.main -- doors
```

Open `target/doors.html` directly. The single file includes the Wasm,
game art, rules and both routes. It needs no server or network.

1. **Step** from the first door. Look for the departure, unload and
   activation at one boundary. Choose **Return door** and step again.
   **Play** runs the original at quarter speed. Drag the slider to seek.
2. Choose **First door** and **Take control**. Select **Prepare** to load
   just the layout. **Cancel load** leaves you at the same boundary.
   **Enter door** completes a prepared load or loads both parts at once.
3. In Mote, hold left from Moonpool. Fly through the second lantern.
   In Crossing, hold left from West Causeway and jump just before leaving
   the pier. Use the arrows or WASD. Up is a jump press in Crossing.
   On a phone, hold left and tap **Jump** with another finger.
4. A trial runs at 60 ticks per second. Movement starts play. It pauses
   at a door, on a terminal result or when the page loses focus. Use
   **Enter door** or E, **Restart level** or R and **Play** or P.
5. **Save run** downloads the selected history. **Discard trial** returns
   to the exact original selection. Use **Open run** in the matching game
   to verify a saved file and select its origin. **Demo** restores the
   bundled recording. Switching games keeps each game's paused selection.
   Opening another file, switching games, seeking, playing or editing
   cancels a pending open. A late read cannot replace the selection or
   overwrite a newer error message.

Each page remembers the largest run number it has opened or assigned
for each game. Discarding, opening an older file and choosing **Demo**
keep that number reserved. A refused open or branch does not spend a
number. At 9,007,199,254,740,991, the largest safe JavaScript integer,
the page can still replay and save but cannot start another trial for
that game.

[After, Moonpool on a narrow phone](doors-moonpool.png) ·
[After, Crossing with touch controls in landscape](doors-landscape.png)

## Run without a display

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build doorway.main --release -o "$out/doorway"
"$out/doorway" mote record > "$out/mote.fwrn"
"$out/doorway" mote seek 41 < "$out/mote.fwrn"
"$out/doorway" mote fork 40 2 load art layout commit 1 1 < "$out/mote.fwrn" > "$out/moonpool.fwrn"
"$out/doorway" mote seek 43 < "$out/moonpool.fwrn"
"$out/doorway" crossing record art-first > "$out/crossing.fwrn"
"$out/doorway" crossing trace < "$out/crossing.fwrn" > "$out/trace.jsonl"
"$out/doorway" crossing fork 56 2 load layout cancel 0 restart < "$out/crossing.fwrn" > "$out/retry.fwrn"
"$out/doorway" crossing seek 112 < "$out/crossing.fwrn"
```

- `record` makes the round trip. `art-first` reverses completion order.
  Both orders produce identical bytes for the same game.
- `trace` emits one JSON object per boundary. `seek N` emits one report
  after checking the whole recording. `frame N` emits packed RGBA bytes,
  top row first, 320 × 180 for Mote or 480 × 270 for Crossing.
- `fork N RUN [ACTION...]` copies through boundary N. Choose a fresh
  increasing run number across sibling exports. Separate processes, page
  loads and Wasm instances cannot see one another's exports. When sharing
  a history across them, coordinate the numbers yourself. Use
  `Session.branch_as(RUN)` in Blood or `session.branch(RUN)` with the
  JavaScript host. Use separate output files. Redirecting to an existing
  file can truncate it.
- Each numeric action advances one tick with a button mask. Add 1 for
  left and 2 for right. Add 4 for up and 8 for down in Mote, or 4 for
  a jump press in Crossing. Zero is neutral. Opposite directions survive
  recording. `enter` and `restart` each consume one tick. To split a load,
  use `load`, then `layout` and `art` in either order, then `commit`.
  Only the commit spends a tick. `cancel` abandons a pending load.
- Invalid arguments, unfinished loads, rejected actions and refused files
  exit 1 with no result. A write failure exits 2. Discard partial output.
  The limits are 1,200 ticks and 4 MiB input. The web host also requires
  run numbers that are exact JavaScript integers.

## What survives

Tick N consumes the state at boundary N. A successful switch publishes
the new state and all its facts at N + 1. It does no movement that tick.
The following numbers describe the original routes. A trial can arrive
at different times.

| Game | Outward tick → boundary | Return tick → boundary | Restart tick → boundary | Last boundary |
| --- | --- | --- | --- | ---: |
| Mote | 40 → 41 | 95 → 96 | 104 → 105 | 137 |
| Crossing | 56 → 57 | 111 → 112 | 120 → 121 | 177 |

The player keeps entity `(birth_run 1, serial 1)` across both travel and
restart. The simulation clock continues. The level, door, lanterns and
piers are new entities on **every** activation, including a return or
restart. No level-local entity survives. The game gives each activation
a block of serials starting at 32 times its entry boundary. Offsets 2
and 3 name the level and door. Lanterns start at 11 and piers at 21.
The producer of the activation owns those births. A copied prefix keeps
its original keys.

| Game | Travel | Restart current level |
| --- | --- | --- |
| [Mote](../doors/mote.blood) | Carry the lit bits for the three lantern circuits. Place the spirit at (256, 92) in Moonpool or (120, 100) on return. The second lantern moves to (212, 92) in Moonpool. | Clear all lit bits. Restore the level's starting position. |
| [Crossing](../doors/crossing.blood) | Carry the jump count. Place the courier at (294, 144) on the causeway or (234, 184) on return. Reset buttons, velocity, jump buffer, grace and outcome. Recompute contacts from the new piers. | Clear the jump count. Start a fresh controller at the level's own spawn. |

Only a live player at the door can travel. Crossing also requires ground
contact. Restart can recover from a fall or a win. The adapters use
`mote.State.step_with`, `crossing.Course.advance` and the projects' own
[painting routines](../doors/paint.blood).

![After, the courier jumps the return gap on West Causeway](doors-crossing.png)

## Use the scene runtime

Add `scenes` and `inspection` to the workspace and package dependencies.
[Runtime](../scenes/runtime.blood) requires no capabilities. It owns one
active scene and at most one pending replacement. The game supplies the
resource type, catalogue, persistence rules and recording operation.

1. Construct `scenes.Runtime.new<T>(project, owner)`. Give each live
   runtime a distinct nonzero owner. Each new runtime starts its own
   generation counter. Do not reuse the owner while an old handle or
   callback could still arrive. Use exact `inspection.Asset` keys
   with nonzero project, ID and revision. Keep handles within the runtime
   that issued them. Keep a separate namespace for recorded entity keys.
2. Call `load(source, request, dependencies)` with the current handle or
   `.None` for the first open. A request specifies the main asset, kind
   and tick **before** loading begins. Use `.Open` on an empty runtime,
   `.Travel` for another scene or `.Restart` for the exact current one.
   Supply up to 63 supporting assets. IDs must be distinct.
3. Pass each completion to `complete(handle, key, move resource)`.
   Implement `scenes.Resource.valid` to check the decoded data. A wrong
   key, invalid payload, duplicate or stale callback fails without
   displacing any accepted part. `get` exposes a borrowed resource only
   when the entire bundle is ready. Call `cancel` to release pending
   resources. A missing part never makes the bundle ready.
4. Build candidate game state and observations separately. Call
   `activate(handle, tick, accept)` at the requested tick. The callback
   runs only for the right complete request. Append the observation
   there. Return false without publishing any changes on failure. After
   success, publish the prepared game state with no more fallible work.
   The runtime has dropped the old resources and retired the old handle.
5. While loading, callers can continue playing the old level. A missed
   tick cannot commit late. Cancel and request a new tick. To restore a
   verified selection, `restore` consumes a loaded candidate, releases
   old and pending resources, and issues a fresh local handle. At shutdown
   cancel any pending load, then `unload` the active handle. Exhausting the
   generation counter refuses another load or restore.

The [example loader](../doors/levels.blood) owns Blood geometry and a
38 × 46 RGBA door image. Its completions fetch embedded revisions. The
[host](../doors/bridge.blood) rejects delayed tickets even after reuse.
There are no device handles, callbacks or completion times in game state.
A host with GPU resources must complete any work using them before release.

## Check a recording

The [game adapter](../doors/game.blood) uses [FWRN](game-runs.md) version
1. The game IDs are 1 for Mote and 2 for Crossing. Both use build 1, schema
3, content 2, no random streams and checkpoints every 16 ticks. Each
ordinary input is one mask byte. A travel or restart has three bytes,
`[16 or 17, destination ID, revision]`. No load or cancel enters the file.

The [inspection schema](../doors/observations.blood) captures the complete
declared fields and ordered facts at every boundary. A departure records
event 101 on the old door, or 102 on the old level for a restart. Then
come 103 for unload, old local removals, new local creations and 100 for
activation. Events 1 and 2 record a pickup and a win. Events 3, 4 and 5
record a jump, landing and terminal result. A checkpoint saves the active
content key, entry boundary, birth run and dynamic game state. Static
geometry comes from the compatible catalogue.

[Session](../doors/session.blood) verifies the entire run and each
checkpoint once on open. It owns the [verified archive](../recording/replay.blood)
for the lifetime of that session. Seeking, branching and discarding load
the nearest checkpoint and recheck at most 15 ticks. A branch also copies
the selected prefix. The restored state alone cannot reproduce incoming
events. The [report](../doors/report.blood)
therefore reads them from the verified archive, including at return
boundaries 96 and 112. `at` identifies the live selection. `producer`
identifies its historical observation. The trial comparison distinguishes
equal values from equal entity keys. Beyond the original end the comparison
is unavailable. Discard recreates the original selection with fresh live
handles and preserves its recorded future.

## Reproduce the checks

After both builds above, use Node with `node:zlib.crc32` and Python with
Playwright and Chrome installed for the integration checks.

```sh
blood check
blood lint
blood test scenes doors doors/cli recording recording/pond inspection inspector inspector/cli webexport --engine native
blood test scenes doors doors/cli recording recording/pond inspection inspector inspector/cli webexport --engine native --release
blood test scenes doors doors/cli recording recording/pond inspection inspector inspector/cli webexport --engine native --release --guard
python3 -IB recording/check_builds.py "$out/builds"
node recording/level_changes.mjs "$out/doorway"
python3 -IB doors/play_test.py "$out/captures"
"$out/doorway" mote profile
"$out/doorway" crossing profile
```

The [two-build test](../recording/check_builds.py) moves each second
spawn in a temporary checkout copy, deliberately keeping the same version
numbers. The initial and final reports still agree. With identical inputs,
fields first differ at 41 in Mote and 57 in Crossing. Each game differs
for 55 consecutive boundaries. The second pickup shifts from 59 to 60.
Crossing's facts all agree. The original prefix up to the first door
works in either executable. Neither accepts the other full recording,
even for a seek to zero.

The [native and Wasm test](../recording/level_changes.mjs) compares all
reports on forward playback and reverse seek through 0–137 and 0–177.
It checks forks through 105 and 121, including ordered facts, new births
and preserved prefixes. It also compares 15 RGBA frames per game, tries
late completions and invalid files, and reopens both full 1,200-tick
archives. [Chrome](../doors/play_test.py) exercises both trips offline
with synthetic keyboard and touch input, focus loss, file transfer,
cancellation and discard. It finishes overlapping file reads in both
orders and checks that stale successes and errors leave the selection
and notice intact.

## Measured work

The [release profile](../doors/profile.blood) rotates four paths over the
same whole trip, including return and restart. The direct path runs game
steps against resident layouts. Capture adds resource preparation, scene
switches, inspection and checkpoint creation. Recording also appends each
observation. All four paths include input handling and a reserved trace
of every post-tick state. Setup, comparison, encoding, I/O and presentation
are outside the timer. The check compares every state, checks the captured
facts, fields and saves separately, and requires both recording orders to
reproduce the same bytes.

These are medians of five processes on a shared Linux x86-64 KVM guest
with 12 vCPUs on an AMD Ryzen 7 3800X, Blood 0.0.25 `--release`. Each
process uses two warmup rounds followed by nine rounds of 16 repetitions.
The numbers cover a whole route. They are not frame timings.

| Work | Mote, 137 ticks (ns) | Crossing, 177 ticks (ns) |
| --- | ---: | ---: |
| Direct game steps | 5,459 | 15,795 |
| Capture without a recording | 56,567 | 178,021 |
| Record, layout first | 80,798 | 220,776 |
| Record, art first | 76,469 | 210,310 |

After warmup the calling thread counted zero buffer copies on all four
paths. Direct play allocated nothing. Each other path used at most 33
managed allocations for Mote and 56 for Crossing. The ordinary movement
test includes two checkpoints and reports zero allocations or copies.
Blood's `--heap-live` profile reported zero live allocations at exit.
Wasm linear memory stayed at its post-warmup size through 1,063 Mote
restarts and 1,023 Crossing restarts, including the warmup restart.
These checks cover the built-in resources only. They do not measure GPU
or operating system resource lifetimes.

The original files occupy 74,296 bytes for Mote and 218,950 bytes for
Crossing. They contain 49 and 75 ordered facts, and 2,484 and 8,114
typed field observations respectively.

### Scrub a full recording

On the same VM with Blood 0.0.25 `--release`, each game branched at
zero and restarted on all 1,200 ticks. The table compares checking the
whole archive on every seek with keeping the verified archive. It times
only `Session.seek` or the JavaScript host's `seek` in Node 26.15.1.
Opening, reading reports, painting and file I/O are outside the timer.

| Time per seek (ms) | Native before | Native after | Wasm before | Wasm after |
| --- | ---: | ---: | ---: | ---: |
| Mote | 5.069 | 0.029 | 9.743 | 0.078 |
| Crossing | 9.613 | 0.053 | 14.571 | 0.120 |

Each process sought to `(197 * i + 13) % 1201` for i from 0 through 335.
After 16 warmups, each process reported the median of five 64-seek block
means. The table shows the median of five processes per build, alternating
which build ran first. All 336 reports per game matched byte for byte
across builds and targets, including field rows and ordered facts. The
saved originals also matched.

Over 320 measured seeks, native calling-thread allocations fell from
4,721,131 to 35,051 for Mote and from 8,834,101 to 64,821 for Crossing.
The buffer copy counter stayed at zero. The Wasm test generated and
reopened the file in one instance. Linear memory stayed at its warm size
during the timed blocks. In a fresh instance importing the file directly,
each game grew by one 64 KiB page during the first reverse sweep from
1,200 to zero. Seven more sweeps needed no further growth.

In offline headless Chrome 159, the same sweep took 11.22 ms before and
0.63 ms after per slider input in Mote, and 17.40 ms before and 0.92 ms
after in Crossing. These are medians across three paired page runs. The
timer includes the synchronous input handler, report, canvas drawing
and DOM updates. It excludes browser composition and display time.
