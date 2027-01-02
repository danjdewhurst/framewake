# Build the offline player and Studio

Crossing runs in a single local HTML file. No server, account, network request or engine installation is needed to play. Enable sound with the speaker button. The compiled Blood module has no imports. The HTML also includes the recording, player code and licence notices.

![Crossing waiting to start](../docs/web-player.png)

[Put a replay beside your own content](../embed/README.md) with the local web module. Open the offline catalogue to compare two recordings or orbit a 3D scene.

## Play

Start a run or watch the recording that shipped with the game. Use **A/D** or the arrow keys to move, **Space** to jump, **P** to pause and **R** to start a fresh live attempt. On a touch screen hold a direction and tap Jump. Focus loss pauses the run and clears held buttons. Press Resume to continue.

Pause or finish a run to download the current [Crossing recording](../docs/recordings.md). **Watch run** plays the attempt you just completed. **Watch demo** returns to the embedded recording. A replay download keeps all the original buttons, including any after an early fall. A live download contains only the completed ticks. While paused, **Restart** returns to the beginning of the current replay or replaces the current live attempt. Save any run you need first. Reloading the page restores the original scene.

![Playing on a landscape touch screen](../docs/web-touch.png)

## Build

Use Blood 0.0.25, LLVM's WebAssembly linker `wasm-ld` and Clang. The builder reads the notices next to the installed Blood binary.

```sh
mkdir -p target
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build studio --target wasm32-unknown-unknown --emit cdylib --release -o target/studio.wasm
blood run webexport.main -- studio
```

Open `target/framewake.html` for [Studio](EDITOR.md) or `target/crossing.html` to play. Both need a browser with WebAssembly support. In Studio, choose **Scene builder** to [build and play a new level](LEVELS.md) or **Game projects** to [inspect and edit Mote and Crossing](PROJECTS.md). These two views share a second Blood module. Studio loads it on first use. The exported Crossing player omits it.

[See which browsers were tried](../docs/browsers.md), and check another one. The same guide has a kit that lets players install a game and start it without a network.

Choose **Export → Export presets** to [package the two-level Mote and
Crossing examples](../profiles/README.md) for headless Linux, desktop
Linux or one HTML file. Open a local build kit to export. You can edit
and save the preset JSON without a kit.

To share your own level, pass a valid recording and a new destination to the same builder. This builds only the game. The scene and its inputs will be visible to anyone who receives the file.

The editor build also compiles the [field cause reader](../docs/causes.md)
into a separate Wasm module inside the HTML. Studio loads it on first use.
Standalone Crossing exports omit it.

Build [Studio Animation](ANIMATION.md) to author 2D clips, sprite keys,
transitions, blends and markers. Scrub a hit or edit the input that caused it.

Build [Studio Terrain](TERRAIN.md) separately to paint three tile layers,
slice PNG sheets and edit pivots and collision shapes. Open the resulting
`target/terrain.html` offline to try the saved run across Sundown Pass.

Build [Studio Lighting](../lighting3d/README.md) separately to edit the
materials, lamps, shadows and post-processing of two recorded 3D games.
The 2D player and project editor keep their existing graphics requirements.

```sh
blood build wake.main --release -o target/wake
target/wake demo > target/harbour.json
target/wake set target/harbour.json grace 0 > target/fall.json
blood run webexport.main -- studio target/fall.json target/overboard.html
```

An explicit destination must be new. The builder refuses existing files, directories and links. It stages the complete page beside the destination, then copies it with exclusive creation.

Omit the destination to rebuild `target/crossing.html`. The builder replaces only a regular file with its default build marker and no other hard links. Keep `target` as a real directory. Move older unmarked builds aside once. Keep hand edits in a separate file because rebuilding replaces a marked page.

In the second file, **Watch demo** should end with a fall at tick 39. Try the first jump a little earlier in live play.

## Check the build

```sh
node studio/test.mjs
node studio/test.mjs target/studio.wasm target/wake
node studio/build_test.mjs
node studio/project_test.mjs
node --test studio/frames_test.mjs
blood test studio/session studio/projects studio/levels --engine native
node studio/levels_test.mjs
python3 studio/levels_test.py
blood build demo.main --release -o target/mote
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build inspector --target wasm32-unknown-unknown --emit cdylib --release -o target/inspector.wasm
node studio/projects_test.mjs target/wake target/mote target/inspector.wasm
node tools/studio_test.mjs target/wake
python3 studio/projects_test.py --wake target/wake
# Tools: needs Blood and Node.js for the first line, and makes the files for the second
python3 extensions/tools_verify.py target/tools
python3 studio/tools_test.py target/tools
python3 studio/player_test.py
python3 studio/editor_test.py
# Also round-trip an offline report through a live trial and native frame comparison.
blood build live.main --release -o target/live
python3 studio/editor_test.py target/live target/wake
```

The Node tests check the compiled module, live and recorded poses, the fixed clock, effects, native PNG equality, safe file creation and project history. The second command also compares [movement reports](../docs/movement.md) with the native `wake` executable built above. It checks native `wake observe` against Wasm live input and replay at each boundary of the harbour, fall and buffered jump fixtures. It checks the played input, position, velocity, contacts, jump state, counters and outcome. It prints the inclusive interval or stops at the first difference. Native observations exclude camera and sound. The optional Python tests need Playwright and installed Chrome. They open the two HTML files with the network disabled and exercise keyboard, touch, recording, edits, undo, save and export.

See [Scene builder checks](LEVELS.md#check-the-editor) for the native and Wasm comparison, save recovery tests and before and after captures.

After building the browser versions of [Windpost](../windpost/web/README.md) and [Firefly](../starter/README.md) as well, run `python3 studio/effects_test.py`. It drives all four offline pages in Chrome with a controlled Web Audio clock. It checks start times, cancellation, replay speed and mute clicks during device startup.

To compare both channels with the native WAV exports, run these commands in the Framewake checkout. Chrome renders the Crossing and Firefly demos and the original Windpost fall at 15, 30, 60 and 144 Hz. This checks the scheduled audio down to the sample. It cannot measure speaker latency.

```sh
blood build wake.main --release -o target/wake
blood build headless.main --release -o target/firefly
blood build post.main --release -o target/post
python3 studio/effects_test.py --render
```

Run `node studio/stress.mjs` for a longer check. It paints 36,000 frames with 128 solids and compares each new pose to a separate replay. After 600 warmup ticks it reports the 50th, 95th and 99th percentile times in milliseconds for appending input, painting into an RGBA buffer and explaining a tick. These include calls across the JavaScript and WebAssembly boundary. They exclude browser presentation and audio. Memory counts cover WebAssembly linear memory only.

The editor test also reconstructs a five-frame [animated clip](EDITOR.md#direct-a-replay)
and checks every pixel against the preview. It covers trim, camera keys,
undo, cancellation and returning to the same selected frame.

The game project tests need Node with `node:zlib.crc32` and native `wake` and
`mote` executables. They check the embedded module and decode its FWRN bytes
independently at every boundary. The optional inspector module checks
the shared rows, picking rectangles and complete RGBA frames at each
boundary. Pass an optional output directory to
`studio/projects_test.py` for synthetic desktop and touch captures. See
[the game interface](PROJECTS.md#add-a-game) to add a project or run the
same operations in a headless tool.

The [`wake studio` check](../tools/studio_test.mjs) runs the native tool
without an environment and loads the projects module embedded in
`target/framewake.html`. It checks every demo boundary and tick explanation,
compares input, rule and level trials, verifies exported pixels and rejects
bad edits and incompatible content. It checks that a shorter run leaves
the unmatched tail unknown and that existing files and links survive.
With `--wake`, the Chrome test changes inputs, rules and levels in both
games through the command line and the form. It compares downloaded
evidence with native reports, including a staged input, the last played
boundary and the unpaired tail. It checks recording bytes separately
from entity bookmarks. It also checks read-only views, late file reads,
rejected edits and incompatible content. The keyboard and touch checks
exercise the explanation table and access to the replay command.

| Studio view | Before | After |
| --- | --- | --- |
| Desktop toolbar | [Before](../docs/studio-projects-editor-before.png) | [After](../docs/studio-projects-editor-after.png) |
| Phone project menu | [Before](../docs/studio-projects-menu-before.png) | [After](../docs/studio-projects-menu-after.png) |
| Mote, desktop at tick 71 | [Before](../docs/studio-evidence-mote-desktop-before.png) | [After](../docs/studio-evidence-mote-desktop-after.png) |
| Crossing, phone at tick 29 | [Before](../docs/studio-evidence-crossing-phone-before.png) | [After](../docs/studio-evidence-crossing-phone-after.png) |

See the [expanded explanations](PROJECTS.md#explain-a-tick-and-export-evidence)
for the same synthetic trials.

## Boundaries

[Studio application rules](application.blood) run in Blood on native and Wasm targets. Blood checks names and the selected recording and boundary. It plans undo, redo, saved state and eviction after 32 edits. JavaScript keeps frozen document references and publishes the proposed history only after both runs and reports are ready. A rejected import leaves the current selection, recordings and undo history intact.

Studio and the exported Crossing player share the same Blood rules for jump presses, one-tick direction clicks, held movement and the end of live play or replay. Finishing a take selects the new trial or restores the previous recording and boundary. Live and recorded runs use the same test for walking off a ledge.

JavaScript maps keyboard and pointer identities to button masks, clears devices on focus loss, samples animation timestamps and calls the Wasm clock. Blood retains tick debt. The host handles DOM updates, canvas presentation, Web Audio, file pickers, downloads and UTF-16 conversion. It checks the file size before reading and uses the top-level project marker to choose the decoder. Blood receives the original bytes for validation.

[The bridge](bridge.blood) exposes typed buffers. Every call borrows storage from [the host](engine.mjs) for its duration. A replay uses the complete Blood timeline. Live play resumes a sample on the same course and appends a button mask. A sample includes position, velocity, contacts and both jump counters. The host must restart from spawn after a geometry change. The game stores up to 36,000 ticks. The clock spends at most eight ticks per animation frame and retains the rest. Paused intervals are excluded.

Use `engine.explain(run, tick)` on a played tick. The host keeps three bytes per tick for the played mask and starting jump counters. It reserves room for 36,000 ticks on a live take. It rejects an edited mask or counter even if the change would produce the same motion. The bridge checks the two adjacent poses against the course and controller. It does not replay the earlier history. Treat the rows from `run.at` as read-only.

Use `engine.prepare(original, trial)` on two documents to get the playable runs and both [comparison reports](../docs/compare.md). The `world` report stops at the first changed world field. The `samples` report covers every shared boundary. Studio replays each document once to produce both reports and the poses. It reuses them during playback, seeks and renames. The first call reserves a second replay buffer of about 1.8 MiB in WebAssembly.

When Studio opens a saved pair, `engine.prepareProject(bytes)` parses the original bytes and checks the selected boundary against the same two runs. A fall or arrival can end a run before its last input. The import keeps all inputs and returns the normalized project, both runs and both reports together. Use `engine.openProject(bytes)` for the normalized project alone.

The optional project `clip` object holds inclusive `first` and `last`
boundaries and a sorted `keys` array. Each key stores `tick`, `x` and
`cut`. [Blood](clip.blood) validates the original bytes and computes
integer smoothstep camera positions. Studio stores applied edits in the
same history as scene changes. The normal Crossing decoder ignores this
presentation metadata. Keep the Studio project to retain it. The browser
downloads the APNG chunks that Blood emits one frame at a time.

Rendering reads the chosen sample. An explicit camera offset changes the view without advancing the simulation. The browser plays the four synthesized effects through Web Audio. At normal speed the browser schedules the first tick’s effects 20 ms ahead of the audio clock. Effects on one tick share a start time. Each tick advances that time by 1/60 second, including silent ticks. Studio scales these intervals with replay speed.

If a frame arrives late, skip the missed part of each effect. Keep future effects on their original schedule. When the next tick falls more than 150 ms of game time behind the device or the batch would schedule a tick more than 150 ms ahead, cancel the old sounds and start a new interval. Audio scheduling and display timing are outside the replay. Layout and input tests use emulated viewports. They cannot establish physical device support.
