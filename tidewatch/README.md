# Tidewatch

Sail through five districts. Collect three lanterns in each and reach the green lighthouse. The first lantern opens the striped gates. Time only advances when you make a move or wait.

![A red warning tells the player that patrols will move on the next turn](../docs/tidewatch-touch.png)

Use the arrow keys, WASD or the four direction buttons. A swipe or a click in a direction also moves one cell. Press Space or choose **Wait** to stay put for one turn. Use the speaker button for sound. Choose the district name to start a new voyage on any chart.

The patrols move after every second order. On a patrol turn each boat takes a shortest step towards your new position. Avoid the cells they occupy at the start and end of the turn. Patrols may share a cell. A blocked move costs nothing. Capture ends the voyage, even at the lighthouse. You have 512 turns.

## Try another route

Press **Z** to undo or **Y** to redo. A different legal move after undo creates a new route. **Logbook → Swap voyages** takes you back to the original at the branch point. Redo to follow the old route.

The game keeps one previous voyage in memory. Another branch, restart, district change or successful import can replace it. Use **Save voyage** on each route you want to keep before closing the page. The file includes all redo turns. **Open voyage** validates the entire file before replacing your attempt and opens at the end. **Save frame** exports a PNG of the selected turn.

![A paused solution at turn seven in Salt Lock](../docs/tidewatch-replay.png)

Choose **Watch voyage** or **Watch solution** in the Logbook. Pause or drag the slider. Choose **Return** or press Escape to return to your exact turn. Watching a replay leaves both voyages intact.

## Inspect a turn

Choose **Logbook → Inspect turns** after the first move. When a voyage ends, you can also choose **Inspect last turn**. Use the arrows or the slider to browse the full recording, including redo turns. Close the panel or press Escape to return without moving the game.

An order takes the skiff from one turn to the next. For example, order 11 starts at turn 11 and ends at turn 12. **Before** and **After** show those two boards with the current art pack. Mint corners mark the skiff, red corners mark patrols and gold corners mark gates that opened. The list always describes the whole order. Cell (0, 0) is at the top left. Patrol numbers begin at zero in map order.

![The patrol entered the skiff’s cell on the eighteenth wait](../docs/tidewatch-capture.png)

Try this in Gull Haven. Wait 18 times and inspect the last turn. The patrol reached (3, 9) after moving south. Choose **Retry from turn 17**. The skiff returns to the turn before the capture. Redo repeats the wait. Move east instead to escape and keep the original in the other slot. **Logbook → Swap voyages** returns to the branch point.

Retry alone leaves both recordings intact. A different legal order replaces any previous voyage in the spare slot. Save that voyage first if you need it. A failed preview disables Retry. You can still select a different order or close the panel.

Use [the same report from Logbook or WebAssembly](../docs/tidewatch-events.md) for an automated check.

## Change the art and sound

Open **Logbook → Art & sound**. The preview shows your current turn. Edits apply to all districts and both routes. Closing the panel returns you to the same turn.

![Previewing a sprite sheet and the paddle sound at turn three](../docs/workshop.png)

1. Choose **Save PNG**. Edit one or more of the four sailboat frames in the top row of the sheet. Choose **Open PNG** to see the result in the harbour.
2. Choose **Lantern** and **Save WAV**. Select **Paddle** and **Open WAV**. Choose the file you saved. Use the play button to hear the new paddle sound. Preview works while game sound is muted.
3. **Undo** or **Redo** an asset edit. **Reset** restores Framewake's built-in assets. The panel retains the last 12 changes while the page stays open. A failed import leaves the previous assets and history intact.
4. Use **Save pack** for an editable `.twap` file. Use **Export game** for an offline HTML copy that starts in Gull Haven with the selected sprites and sounds. The copy contains the art and audio. Share only material you have permission to distribute. Save the voyage separately to keep your orders.

Each PNG or WAV input can be up to 1 MiB including metadata. Use a 96 × 96 noninterlaced, 8-bit RGB or RGBA PNG without a colour key. Each row has four 24 × 24 frames. From top to bottom, the rows are sailboat, patrol, lantern and lighthouse. The harbour background and glows are generated separately.

Use mono, 48 kHz, signed 16-bit PCM WAV with a 16-byte format chunk and 1 to 24,000 samples. Effects in file order are paddle, lantern, capture, arrival, blocked move and wait. For playback, a loud clip is scaled to half amplitude so two sounds can play together. Saving preserves the original samples. A pack contains the decoded pixels and samples and omits source file metadata.

## Build from source

Use Blood 0.0.25, Clang and LLVM's `wasm-ld`. Run from the repository root.

```sh
mkdir -p target
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build tidewatch_web --target wasm32-unknown-unknown --emit cdylib --release -o target/tidewatch.wasm
blood run webexport.main -- tidewatch
```

Open `target/tidewatch.html` in a browser with WebAssembly support. It contains the engine, maps, sprites, sound effects and licence notices. The default build can replace its own marked output. Pass a new output path to the builder to save a separate copy.

To ship your own [Logbook pack](../logbook/README.md#tidewatch-assets) or one saved from the browser, supply a new destination followed by the pack.

```sh
blood run webexport.main -- tidewatch target/my-game.html my-art.twap
```

## Check a recording

Build [Logbook](../logbook/README.md) to inspect, branch, compare and render voyages without a browser. The JSON holds a format version, a district number from 0 to 4 and up to 512 orders. The map, patrols and pickups are reconstructed from those orders. Keep the matching game build with old recordings.

Use [explain](../docs/tidewatch-events.md) to see why a move ended the voyage. For example, wait 18 times in Gull Haven and save the result as `wait.json`. Run `target/logbook explain wait.json 17`. Patrol 0 moved onto your cell. The report calls this `after_motion`. If you sail into a patrol's starting cell, the report says `at_start`, even if the patrol moves away.

```sh
blood build logbook.main --release -o target/logbook
logbook/smoke.sh target/logbook
node tidewatch-web/test.mjs target/logbook
node tidewatch-web/assets_test.mjs target/logbook
node tidewatch-web/build_test.mjs
python3 tidewatch-web/play_test.py
python3 -B tidewatch-web/workshop_test.py
```

The Node tests compare every boundary of the five solutions, a capture and a timeout with the native game. They check positions, results, lantern counts and PNG bytes, including the starting boards. They also check pack edits, memory use after warmup and output collisions. The optional Python tests use Playwright with Chrome offline. They emulate touch and check that exporting the same pack in the browser and on the command line gives the same HTML.

## How a turn works

[Board.turn](board.blood) validates the order, collects a lantern if present and opens gates before pathfinding. The patrols share one [navigation grid](../docs/grid.md). All actors update their velocities before one world step. A [component](../docs/components.md) stores the player's lantern count and outcome.

[Logbook](../logbook/main.blood) compares both boards after each turn, including actor handles, positions, velocities, map cells, goal and player state. The navigation cache can be rebuilt. The comparison excludes that cache, screen animation and audio.

The [browser bridge](../tidewatch-web/bridge.blood) replays the order list into a fixed buffer. The page accepts a new list only after the entire trace succeeds. Rendering uses two adjacent samples and a presentation clock. A saved frame uses eight animation ticks per completed turn, so its pixels are independent of display speed.
