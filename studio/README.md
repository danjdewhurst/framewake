# Offline game export

Crossing runs in a single local HTML file. No server, account, network request or engine installation is needed to play. Enable sound with the speaker button. The compiled Blood module has no imports. The HTML also includes the recording, player code and licence notices.

![Crossing waiting to start](../docs/web-player.png)

## Play

Start a run or watch the recording that shipped with the game. Use **A/D** or the arrow keys to move, **Space** to jump, **P** to pause and **R** to restart. On a touch screen hold a direction and tap Jump. Focus loss pauses the run and clears held buttons. Press Resume to continue.

Pause or finish a run to download the current [Crossing recording](../docs/recordings.md). **Watch run** plays the attempt you just completed. **Watch demo** returns to the embedded recording. A replay download keeps all the original buttons, including any after an early fall. A live download contains only the completed ticks. Restart replaces the active attempt. Save any run you need first. Reloading the page restores the original scene.

![Playing on a landscape touch screen](../docs/web-touch.png)

## Build

Use Blood 0.0.25, LLVM's WebAssembly linker `wasm-ld` and Node.js. These commands ran on Linux x86-64 with LLD 21 and Node 26. The builder reads the notices next to the installed Blood binary.

```sh
mkdir -p target
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build studio --target wasm32-unknown-unknown --emit cdylib --release -o target/studio.wasm
node studio/build.mjs
```

Open `target/crossing.html` in a browser with WebAssembly support. To share your own level, pass a valid recording and a new destination to the same builder. The scene and its inputs will be visible to anyone who receives the file.

```sh
blood build wake.main --release -o target/wake
target/wake demo > target/harbour.json
target/wake set target/harbour.json grace 0 > target/fall.json
node studio/build.mjs target/fall.json target/overboard.html
```

In the second file, **Watch demo** should end with a fall at tick 39. Try the first jump a little earlier in live play.

## Check the build

```sh
node studio/test.mjs
python3 studio/player_test.py
```

The first command checks the compiled module, including each boundary of recorded and incremental play, the fixed clock, rejection paths, effects, and a byte comparison against a native PNG. The optional second command needs Python Playwright and installed Chrome. It opens the default HTML with the network disabled and exercises playback, keyboard, touch, pause, sound and downloads.

## Boundaries

[The bridge](bridge.blood) exposes typed buffers. Every call borrows storage from [the host](engine.mjs) for its duration. A replay uses the complete Blood timeline. Live play resumes a sample on the same course and appends a button mask. A sample includes position, velocity, contacts and both jump counters. The host must restart from spawn after a geometry change. The game stores up to 36,000 ticks. The clock spends at most eight ticks per animation frame and retains the rest. Paused intervals are excluded.

Rendering reads the chosen sample. An explicit camera offset changes the view without advancing the simulation. The browser plays the four synthesized effects through Web Audio. Audio scheduling and display timing are outside the replay. Layout and input tests use emulated viewports. They cannot establish physical device support.
