# Windpost route workshop

Paint an island, change a recorded jump or tune movement. Keep the original delivery beside
the trial. The [Blood game](../game/workshop.blood) and [renderer](../scene/paint.blood)
run in WebAssembly. The page needs no server, account or network.

## Build

Put Blood 0.0.25, Clang and LLVM's `wasm-ld` on your path. From the
repository root, run

```sh
mkdir -p target
export BLOOD_WASM_LD="$(command -v wasm-ld)"
blood build postweb --target wasm32-unknown-unknown --emit cdylib --release -o target/windpost.wasm
blood run webexport.main -- windpost
```

Open `target/windpost.html` in a current WebAssembly browser. The default
output replaces an earlier generated page. Pass an unused path to the
builder to write a separate copy.

## Preview art and sound

Choose **Open → Art & sound**. The game pauses at the current boundary.
Try **Dusk** for a plum cap and softer effects. Choose **Jump**, **Stamp**,
**Fall**, **Delivery** or **Tile** and press the play button to hear the
effect. This preview works even if game sound is off.

![Dusk courier sheet, effect waveform and file controls](../../docs/windpost-art.png)

**Save PNG** and **Save WAV** export the preview. Edit a file in another
tool, then use **Open PNG** or **Open WAV** to check it here. The image
must have ten 24 × 24 cells in one row. Use a noninterlaced RGB8 or
RGBA8 PNG without tRNS. Each effect accepts a mono 48 kHz PCM16 WAV
with a 16-byte `fmt ` chunk and one data chunk of 1 to 24,960 samples.
Each file can be at most 1 MiB. To replace
everything at once, choose **Open pack** and select a Windpost `.wpap`.

An invalid file leaves the preview intact. **Cancel**, the close button
or Escape discards all pending changes. **Apply to both** replaces the
art and effects for Original and Trial. It keeps the current side,
boundary, routes and undo history. Terrain undo does not change packs.
To keep an existing custom pack for later, choose **Save → Art & sound**
before editing. Select **Day** and apply to restore the built-in defaults.

## Use a different pack

After building the module above, bundle [a Windpost pack](../README.md#change-the-courier-and-sound)
with the page. Choose a new output path.

```sh
folder=$(mktemp -d) || exit 1
blood run post.main --release -- pack dusk > "${folder:?}/dusk.wpap"
blood run webexport.main -- windpost "$folder/dusk.html" "$folder/dusk.wpap"
```

Open `dusk.html` offline. Both runs use the new art and effects. **Save →
Offline workshop** includes the selected pack. A saved route contains
only the map, movement rules and inputs. Build without a pack to restore
the daytime palette and original effects.

In JavaScript, `game.assets()` returns a copy of the current WPAP bytes.
`game.loadAssets(bytes)` accepts a `Uint8Array` and returns false on
invalid data. Use `preset("day")` or `preset("dusk")` for a built-in pack.
`atlas()` and `effect(index)` return PNG and WAV bytes. `loadAtlas(bytes)`
and `loadEffect(index, bytes)` validate replacements. Indices 0–4 are
jump, stamp, fall, delivery and tile. Each successful load keeps both
routes and edit histories. Read fresh pixels and sound buffers after loading.

## Try three repairs

1. The workshop opens at boundary 46. Tick 46 has yet to run. Select
   **Play** to watch the fall. The original ends at boundary 60.
2. Select **Trial** and **Place grass**, or paint the marked cell at
   (9, 10). The trial now delivers six stamps and the letter in 583 ticks.
3. Choose **First difference**. The courier loses support on the original
   route at boundary 47. Step to boundary 58. The cyan ghost shows the
   fall, while the trial courier is still rising.
4. **Undo** the tile. In **Inputs**, choose **Move jump to 49**. The jump
   now happens two ticks earlier. The map is unchanged. The first pose
   difference moves to boundary 50.
5. Choose **Swap inputs** to restore the buttons. Leave the map as it was
   at the start. Select **Rules** and choose **Set grace to 5**. The
   trial accepts the press at tick 51. Both the terrain and buttons
   match the original. **Swap rules** restores the previous settings.

![Two couriers at boundary 58](../../docs/windpost-web.png)

The comparison covers only the shared boundaries. Selecting an end number
jumps to that side. If the other side lacks a pose, the ghost disappears.
Switching to a shorter recording stops at its last available boundary.
A matching interval says nothing about later poses, unused buttons or
unvisited terrain.

## Inspect a jump

Pause and choose **Jump press · 51** below the player. Switch between
Original and Trial. The upper strip shows the current position, velocity
and contacts. The explanation uses the buttons for this tick. It shows
where the courier will be at the next boundary.

| At tick 51 | Original | Trial with five ticks of grace |
| --- | --- | --- |
| Input | Right and Jump | Right and Jump |
| Support | None | One tick of grace left |
| Decision | Buffer the press for four ticks | Jump immediately |
| Position at boundary 52 | X 155, Y 167 | X 155, Y 152 |

The event row follows this press. Select **Walked off** to visit tick
46. On Original, **First unsupported** takes you to tick 50, the first
tick without ground or grace. **Press expired** takes you to tick 55.
On Trial with five grace ticks, choose **Landed** to see the courier
back on the ground at boundary 69. Choose **Use original** in Rules
to discard the rule change.

The row can also show a later press replacing a buffered jump, or the
tick when a buffered jump launches. If playback ends before the result
or landing, that part stays unknown. Inputs beyond a fall have no events.

![The same jump press succeeds with five ticks of grace](../../docs/windpost-jump-touch-after.png)

The jump shortcut visits the next played press, then wraps to the first.
It skips inputs after a fall or delivery. Finish a live take to inspect it.

In **Rules**, enter a whole number and press Enter or leave the field.
Escape cancels the entry. You can also use the minus and plus buttons.
Run speed, gravity and jump speed change motion. Jump grace lets the
courier jump after leaving a ledge. Jump buffer remembers a press before
landing. Each window counts extra ticks. See the [limits](../route.md#binary-layout).
**Use original** in this tab copies just the five movement settings.

Rule changes replay Trial from spawn. **Undo** and **Redo** still apply
to the map. In **Inputs**, **Swap inputs** still changes only the recording.

### Isolate a missed jump

On a fresh route, pause **Trial**, choose **Jump press · 51** and open
**Inputs**. Choose **Isolate missed jump**. Windpost tries clearing
recorded buttons and replays the trial offline. Choose **Cancel search**
to keep the trial as it was. Changing the tick, run or editing mode
also cancels a pending search.

On the demo, eight of the first 56 inputs are cleared. The courier
still walks off at tick 46, loses support at 50 and misses the press
at 51 when it expires at 55. The remaining 527 inputs stay unchanged.
Movement and later events can change. Choose **Swap inputs** to
restore the full recording before you test a fix on the rest of the level.

This action appears for an unsupported press that expired after a
walk-off. It uses the [same search as the command line](../route.md#isolate-a-missed-jump)
with up to 4096 attempts. It reports when the budget runs out.
A successful edit moves the current Trial recording into the single
**Swap inputs** slot. To keep the recording already in that slot,
choose **Swap inputs**, then **Save → Recording**. Swap back and
select the missed press again before starting the search. **Save →
Offline workshop** omits the spare recording. A cancelled, rejected or
unchanged search leaves the slot intact.

## Play and edit

| Action | Control |
| --- | --- |
| Play or pause a recording | Space or P |
| Step one boundary | Comma or period |
| Show the other courier, grid or collision boxes | G, I or H |
| Pan | Drag on the small route map. Select the crosshair to follow again. |
| Paint a cell | Click, tap or drag in the paused trial. Alternatively focus the route, move with the arrows and press Enter. |
| Choose grass, blooms, soil, rock, stamp or erase | 1 through 5, or 0 to erase |
| Undo or redo terrain | Ctrl Z or Ctrl Shift Z. On macOS use Command. |
| Start a new ending | T or **Take control** |
| Move or jump during a take | A and D or arrows to move. W, Up or Space to jump. Use [touch controls](../../docs/windpost-touch.png) on a phone. |
| Pause or resume a take | P |
| Cancel a brush stroke, discard a take or leave the expanded player | Escape |

A drag commits one stroke on release. Leaving the route during the drag
cancels it. Invalid strokes leave the trial and redo history intact.
Terrain changes replay the current trial inputs. The eight islands in the
generated route can be edited freely except for the
[map constraints](../README.md#file-formats). An edited level can be
impossible to finish.

In **Inputs**, toggle left, right or jump for the tick that follows the
displayed boundary. The gold dots mark jump presses. A fall leaves later
recorded inputs available to a repaired route. **Swap inputs** exchanges
the last two distinct trial recordings. **Use original** copies all of
the original buttons to the trial.

**Take control** waits for a fresh movement or jump input. Press Play
to start with no buttons down. **Keep** replaces the remaining recording
from the chosen boundary, even if the take is shorter. **Discard** restores
the trial at the starting boundary. The comparison excludes the take
until you keep it. Focus loss pauses the player and clears held controls.
After a pause, choose Play or press P before using movement controls again.

## Keep your work

Changes stay in memory. Save before closing the page or choosing **New**.

- **Save → Offline workshop** downloads the applied art and sounds, both maps, both sets of rules, both input files, the
  active side and the boundary in one HTML file. Open it directly to
  continue. If the maps differ, one undo returns to the original terrain.
  Individual earlier strokes, the spare inputs and rules, overlays and the
  camera position are omitted.
- **Save → Art & sound** downloads the active pack for use in another
  workshop or with [the Linux player](../player/README.md#art-and-sound).
- **Save → Route** downloads the selected map, rules and full recording
  together in a `.fwpr` file. Use it with `post explain FILE 51` or
  [`windpost-player --route FILE --at 51`](../player/README.md).
  Choose a played tick if your route is shorter.
- **Save → Map** or **Recording** exports the selected side in the
  [command-line formats](../README.md#file-formats). A recording includes
  unused inputs. Neither file stores movement rules. **Current frame** downloads
  the rendered pixels, including enabled game overlays, without editing
  controls or the brush preview.
- **Open → Route in Trial** replaces all three parts of Trial. **Map**
  or **Recording** replaces just one. A rejected file leaves both runs
  intact. To undo an import, restore only the parts that changed.
  Use **Undo** for terrain, **Swap inputs** for buttons and **Swap rules**
  for movement. Save a workshop before importing to keep a complete copy.
- **Open → Route as Original and Trial** starts both sides at boundary
  zero from one file. It clears previous edits, including undo history.
- **New** starts both sides with the same generated map and demonstration
  buttons. The seed describes the starting layout. Save the map to retain
  any edits.

## Inspect a route from JavaScript

After the WebAssembly build, run this example from the project root in
Node.js. It checks a movement change against the original recording.

```sh
node --input-type=module <<'JS'
import {readFileSync} from "node:fs"
import {createWorkshop} from "./windpost/web/engine.mjs"

const w = await createWorkshop(readFileSync("target/windpost.wasm"))
if (!w.retune({...w.rules(1), grace: 5})) throw Error("Invalid movement")
console.log(w.explain(0, 51).jump, w.explain(1, 51).jump)
console.log(w.jump(0, 51).resolved_tick, w.jump(1, 51).landing_boundary)
console.log(w.state(0, 0).end, w.state(1, 0).end)
JS
```

The default route prints `none press`, `55 69` and `60 583`. Read side 0 for
Original, 1 for Trial and 2 for an active take. `explain` requires a
played tick. A final boundary or an unused input raises a `RangeError`.
`jump` requires a played jump press. It uses the same
[report as the command line](../route.md). Here the failed press expires
at tick 55. The trial lands at boundary 69.

`reduceJump(tick, budget = 4096)` clears controls in Trial that the game
can remove while preserving an [expired jump](../route.md#isolate-a-missed-jump).
Save `w.keys(1)` before calling it. Restore those inputs with `w.record(saved)`.
The result gives the exclusive expiry boundary `end`, counts of active
samples through expiry (`initial`, `remaining`), `attempts` and `complete`.
A partial result can still change Trial. Compare the counts to detect an
edit. Everything after expiry stays intact. Invalid ticks, ineligible
presses, noninteger budgets or budgets outside 1 to 4096, and calls during
a live take return `null` without changing the workshop. This call runs
synchronously. Run long searches in a worker.

`route(side)` returns a copy of the [route bytes](../route.md).
`openRoute(bytes)` starts both sides from the same route and clears
history. `loadRoute(bytes)` replaces only Trial. Its terrain changes
form one undoable stroke. Undo keeps the loaded rules and inputs.
Keep the previous route before replacing it. Both operations and
`retune` return false on rejection and leave both runs intact.

## Verify

Build the page first. For the native comparison install Clang. For the
browser test install Chrome, Python 3 and the Playwright Python package.
The test fixtures use `node:zlib` CRC32 support. Node.js 24 includes it.

```sh
blood check postweb
blood lint postweb
blood test postweb --engine native
blood test postweb --engine native --release --guard
blood build post.main --release -o target/post
node windpost/web/test.mjs
node windpost/web/build_test.mjs
node windpost/web/parity.mjs target/post
python3 windpost/web/play_test.py
```

The parity test compares route bytes, movement reports, recorded poses,
collected stamp masks, sound events, selected rendered frames and every
sample of the five effects. The browser test opens
local files offline. It covers keyboard and simulated touch, pause and
catch-up, movement decisions, undo, rejected files, cancelled imports,
portable routes and saved projects.
