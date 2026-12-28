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

## Build from source

Use Blood 0.0.25, LLVM's `wasm-ld` and Node.js. Run from the repository root.

```sh
mkdir -p target
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build tidewatch_web --target wasm32-unknown-unknown --emit cdylib --release -o target/tidewatch.wasm
node tidewatch-web/build.mjs
```

Open `target/tidewatch.html` in a browser with WebAssembly support. It contains the engine, maps, sprites, sound effects and licence notices. The default build can replace its own marked output. Pass a new output path to the builder to save a separate copy.

## Check a recording

Build [Logbook](../logbook/README.md) to inspect, branch, compare and render voyages without a browser. The JSON holds a format version, a district number from 0 to 4 and up to 512 orders. The map, patrols and pickups are reconstructed from those orders. Keep the matching game build with old recordings.

```sh
blood build logbook.main --release -o target/logbook
logbook/smoke.sh target/logbook
node tidewatch-web/test.mjs target/logbook
python3 tidewatch-web/play_test.py
```

The Node test compares every boundary of the five solutions, a capture and a timeout with the native game. It checks positions, results, lantern counts and PNG bytes, including the starting boards. The optional Python test uses Playwright with Chrome offline and emulates touch input.

## How a turn works

[Board.turn](board.blood) validates the order, collects a lantern if present and opens gates before pathfinding. The patrols share one [navigation grid](../docs/grid.md). All actors update their velocities before one world step. A [component](../docs/components.md) stores the player's lantern count and outcome.

[Logbook](../logbook/main.blood) compares both boards after each turn, including actor handles, positions, velocities, map cells, goal and player state. The navigation cache can be rebuilt. The comparison excludes that cache, screen animation and audio.

The [browser bridge](../tidewatch-web/bridge.blood) replays the order list into a fixed buffer. The page accepts a new list only after the entire trace succeeds. Rendering uses two adjacent samples and a presentation clock. A saved frame uses eight animation ticks per completed turn, so its pixels are independent of display speed.
