![Framewake — a game engine in Blood](docs/framewake.svg)

**Run the same game at 30, 60 or 144 Hz. Get the same simulation.**

Framewake is a game engine written in [Blood](https://github.com/anomalyco/blood). Build a 2D game or try the experimental [3D character controller](controller3d/README.md). Advance the world at 60 ticks per second in a real-time game or once per turn in a puzzle. The display has its own clock. Run on one thread or split movement across workers.

[framewake.ddewhurst.com](https://framewake.ddewhurst.com/) · [Studio](#try-framewake-studio) · [Mote](#compare-a-flight-in-mote) · [Ledge lab](#test-a-one-pixel-landing) · [Motion](#inspect-a-saved-jump) · [Windpost](#repair-a-route-in-windpost) · [Firefly](#retry-a-flight-in-firefly) · [Tidewatch](#play-tidewatch) · [Quick start](#quick-start) · [Crossing](#play-crossing-offline) · [Linux](#play-crossing-on-linux) · [Fix a jump](#fix-a-jump) · [Rewind a flight](#rewind-a-flight) · [Engine guide](#engine-guide) · [Tests and benchmarks](#tests-and-benchmarks) · [Roadmap](#roadmap) · [MIT licence](LICENSE)

> **Early development.** The engine API is experimental. Studio edits Crossing. Windpost lets you edit terrain, recordings, art and sound. The reusable Blood packages also work without a display.

## Try Framewake Studio

[Download Framewake Studio](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/framewake.html) and open the file in a browser. It works offline. The harbour project starts with a failed jump and a successful retry. Both use the same buttons.

1. Turn on **Ghost** to see the two actors together. Choose **Left platform** to see the first unsupported pose.
2. Choose **Position Y differs**. Switch between **Original** and **Trial** at boundary 30. The trial has started moving up.
3. In **Trial**, set **Jump grace** to 0. Both attempts now fall. Undo to restore the successful jump.
4. Choose **Jump pressed**, then **Take control**. The game waits at boundary 29. Press Space to jump, then hold Right to cross the gap. **Discard** returns to the recording. **Keep trial** replaces only the trial.

Choose **Jump pressed** and switch between runs. The inspector shows why the same press at tick 29 fails in **Original** and works in **Trial**. It also shows the position after that tick.

Choose **Grace differs** to go back to boundary 28. The trial has three ticks of grace left. Both actors are still in the same place. **Compare runs** finds differences at 12 of the 40 shared boundaries. The last difference is at 39. Only the trial reaches the next 302 boundaries.

![The trial clears the first gap while the original falls](docs/studio.png)

[Studio guide](studio/EDITOR.md) · [Build from source](studio/README.md#build) · [Edit a recording from the command line](docs/edits.md)

## Compare a flight in Mote

Download [Mote](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/mote.html) and [a recording from a different build](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/far-lantern.mote). Open the HTML file offline. Steer the spirit with the arrow keys or hold a lantern on the pond.

1. Choose **Runs** to pause. Choose **Open .mote** and select `far-lantern.mote`.
2. The log jumps to boundary 124. Both spirits are at (272, 48). The original lit two lanterns. The replay lit all three. Expand **Rule settings**. The last lantern moved from (284, 48) to (280, 48). Close the settings.
3. Choose **Step details**. The recorded input moved the spirit right from (270, 48) to (272, 48). The replay checked the lantern at (280, 48). Its squared distance of 64 met the limit of 64.
4. Choose **Show views** and step forward once. The original continues to 126. The replay ended at 124, so the last two boundaries have no partner.
5. Return to **First change** and step back once to boundary 123. Choose **Take control → Resume**. Steer left to miss the lantern, then fly back to light it.
6. Choose **Trial** to save either flight. **Discard trial** returns to your live flight. **Keep trial** replaces it. Open **Runs** again to see the recording you imported.

In the flight log, both views draw the current pond. The log compares position and lit lanterns at every shared boundary. [Record a flight in your own build](minimal/README.md#keep-a-run-across-builds) to test a change with the same controls.

![Mote shows two lanterns lit in the original and three in the replay at boundary 124](docs/mote-flight-log.png)

**Try moving the lantern.** With the sample open, choose **Rule settings → Use recorded → Preview move**. A uses the current pond. B puts only lantern 3 back at (284, 48). Choose **Step through**. At boundary 124, A is eight pixels from the light and B is twelve pixels away. A lights the lantern at the limit. B needs both remaining steps to win. **Save move** downloads B. **Back** leaves your original flight in place.

[Try the same move from the command line](minimal/README.md#try-a-lantern-move) · [See the side-by-side trial](docs/mote-lantern.png)

**Recording compatibility.** New flights include the speed, edge inset, squared lighting distance and lantern centres. They use MOTR v2 and need a player from 0.30.0 or later. Older recordings still open and show **Not recorded** for the settings. **Save original** keeps their exact bytes.

[Check the settings](minimal/README.md#check-the-settings) · [See a moved lantern](docs/mote-rules.png) · [Flight log guide](minimal/README.md#compare-flights-in-the-browser) · [Phone layout](docs/mote-compare.png) · [Start your own game](#start-your-own-game)

[Trial controls](docs/mote-trial.png) · [Retry on Linux](minimal/README.md#retry-from-a-saved-boundary) · [Take control of a replay](minimal/README.md#take-control-of-a-replay)

To test one input in Mote, open **Step details** at 124. Choose **Up** under **Try instead**, then choose **Preview**. A replays the saved controls in this build. B changes input 123 and keeps the two remaining controls. **Save edit** downloads B. **Back** returns to the original step.

[Change one input](minimal/README.md#change-one-input) · [Step details on a phone](docs/mote-step.png) · [Preview the edit](docs/mote-edit.png) · [Explain a step from the command line](minimal/README.md#explain-one-step)

To compare two saved flights, open `far-lantern.mote`, choose **Save replay**, then choose **Compare file** and select the replay you saved. Choose **Step through**. At boundary 124 the spirit is at (272, 48) in both flights. The third lantern is lit only in the replay. Choose **Split & rejoin**. The positions match at 124, but the lights differ through this last shared boundary. Only the original continues to 126. During a trial, **Trial → Compare** compares the new route with the original.

[Find where two paths meet again](minimal/README.md#find-where-two-paths-meet-again) · [See a rejoin](docs/mote-rejoin.png)

[Compare saved flights](docs/mote-pair.png) · [Step through two flights](docs/mote-stored.png) · [Compare a trial](docs/mote-trial-diff.png) · [Read the report in a terminal](minimal/README.md#compare-two-recordings)

## Repair a route in Windpost

[Download Windpost](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/windpost.html) and open the workshop offline. The courier falls before the first jump. Paint grass in the marked cell. The same buttons now deliver the letter and collect all six stamps.

Choose **First difference** to see the courier lose support at boundary 47. At boundary 58 the cyan ghost of the original is falling. The trial is still rising. Undo the tile and choose **Inputs → Move jump to 49** to repair the recording instead.

![Windpost compares the original jump with the same jump on a longer ledge](docs/windpost-web.png)

[Workshop guide](windpost/web/README.md) · [Touch layout](docs/windpost-touch.png) · [Linux player](windpost/player/README.md) · [Command-line tools](windpost/README.md)

Choose [Open → Art & sound](windpost/web/README.md#preview-art-and-sound). Preview **Dusk** or try your own courier sheet and effects. Choose **Apply to both** to keep the same jump with the new look and sound. **Save → Offline workshop** keeps both routes and the new assets together. Windpost and Tidewatch share the [Blood asset package](docs/assets.md). Each game defines its own sprite layout and sound bank.

Start from the original demo and choose **Rules → Set grace to 5**. [Inspect tick 51](windpost/web/README.md#inspect-a-jump) to see why the same press now works. **Save → Route** keeps the map, movement rules and full recording together. [Replay the file](windpost/route.md) with the command-line tool or the Linux player.

## Retry a flight in Firefly

[Download Firefly](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/firefly.html) and open it offline. Choose **Play** and fly straight until you hit a thorn. Choose **Rewind**, drag to tick 90 and choose **Fly**. Hold **Up** for about a third of a second. The cyan ghost shows your first flight. Pause and choose **Swap** to return to it.

Run `./firefly` in the [Linux package](release/linux.md#firefly) or `blood run headless.main --release` from source. The example compares both routes and identifies the first different actor field at boundary 91.

![The browser retry flies above the cyan ghost of the original at boundary 120](docs/firefly-web.png)

**Save** downloads the active flight, including the remaining recorded inputs. Swap and save again to keep both. You can open a Linux flight in the browser or compare browser flights with the command-line program.

Before you start a new flight in the browser, open [**Events**](starter/README.md#inspect-a-flight-in-the-browser). Choose **Any event** and turn on **Auto-pause**. Close the panel and choose **Play**. Fly straight to pause on the first pickup at boundary 55. Resume to see why the firefly lost at 144. It stayed level while thorn 4 moved two pixels left.

![Firefly shows the contact with thorn 4 and the resulting loss at boundary 144](docs/firefly-events.png)

On Linux with SDL2, run `blood run play.main --release`. Fly straight until you hit the first thorn. Press **H** to show collision boxes, then **Left** to step back one tick. **Right** repeats the collision. Press **Z** to rewind a second and **P** to resume. Steer with **Up** and **Down**. Press **X** to swap flights after a change.

In the [Linux package](release/linux.md#firefly), run `./firefly-player --break any`. Fly straight to pause on the pickup at boundary 55. Press **P** to continue to the loss at 144. Use **[** and **]** to move between those events. The terminal shows the inputs, motion, contacts and outcome at each stop.

![The firefly just touches the thorn before the fatal step](docs/firefly-boxes.png)

[Play, record and edit Firefly](starter/README.md) · [Touch controls](docs/firefly-touch.png) · [Events on a phone](docs/firefly-events-mobile.png) · [Game rules](starter/game/game.blood) · [Replay and compare](starter/headless/main.blood)

### Try a Blood rule on the same flight

Download [Firefly](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/firefly.html) and [the saved rule comparison](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/firefly-assist.json). Open the HTML file offline. Choose **Open** and select `firefly-assist.json`. You can inspect both runs without a compiler or a change to either of your flight slots.

Both runs use the same 144 inputs. The [new rule](starter/assist.blood.example) starts at tick 137. At boundary 138 the trial rises two pixels. Press **]** to visit the next change. Choose **End 144** to see the original hit thorn 4. The trial is still flying when the recording stops.

![The same input at tick 137 keeps the original level and lifts the trial by two pixels](docs/firefly-comparison.png)

To reproduce this comparison from source, use Blood 0.0.25, Clang and Python 3.9 or later on Linux or macOS. Only use projects and rules you trust. Both temporary builds run with your permissions. Choose an unused name for the result.

```sh
mkdir -p target
python3 starter/retry.py --save target/trial.json starter/assist.blood.example &&
    python3 starter/retry.py --show target/trial.json
```

Open `target/trial.json` in Firefly to [compare both runs](starter/README.md#compare-a-rule-in-the-browser). The viewer checks each step against its copy of the game. It cannot verify which source file produced the trial. [Try your own rule or recording](starter/RETRY.md).

## Play Tidewatch

[Download Tidewatch](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/tidewatch.html) and open it offline. Steer the white boat through five districts. Collect three lanterns and reach the green lighthouse. The patrols move on every second turn.

![The first district of Tidewatch](docs/tidewatch.png)

Press ↑ twice to collect the first lantern. Press Z to undo the second move, then Space to wait instead. Open **Logbook** and choose **Swap voyages** to get back to the original route. Press Y to redo the pickup.

To [inspect a capture](tidewatch/README.md#inspect-a-turn), start a new voyage in Gull Haven and wait 18 times. Choose **Inspect last turn**. Patrol 0 moved onto your cell. Choose **Retry from turn 17** and move east. You escape that patrol step. Open **Logbook → Swap voyages** to recover the original.

![Salt Lock shows which gates opened before the patrol moved](docs/tidewatch-turn.png)

To [explain one order](docs/tidewatch-events.md), run `./logbook explain voyage.json 1` on your saved route in the [Linux package](release/linux.md#tidewatch). Turn 1 is the second order. The report shows whether you collected the lantern and which cells the patrol occupied before and after the move.

To [change the art and sound](tidewatch/README.md#change-the-art-and-sound), open **Logbook → Art & sound**. Try a sprite sheet or a short WAV effect at the current turn. Save the assets or export a new offline game. Save each voyage separately to keep the recorded orders.

[Play and build guide](tidewatch/README.md) · [Play and record on Linux](tidewatch-player/README.md) · [Compare voyages or edit asset packs from the command line](logbook/README.md)

## Quick start

Use [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25) with Clang. The current tests run on Linux x86-64. The original flight also ran on macOS on Apple Silicon with Xcode Command Line Tools.

```sh
git clone https://github.com/danjdewhurst/framewake.git
cd framewake
blood run flight.main --release
```

The [flight example](example/main.blood) runs the same two-second route six times. The pilot starts at the origin, moves right by two units per tick, then turns at tick 45 and moves up by three units per tick.

```text
30 Hz | 120 ticks | serial and parallel reached (90, 225)
60 Hz | 120 ticks | serial and parallel reached (90, 225)
144 Hz | 120 ticks | serial and parallel reached (90, 225)
```

Try changing the turn to tick 60. The pilot should finish at `(120, 180)`. The example exits with an error until you update the expected position too.

### Start your own game

Download the [Linux package](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/framewake-linux-x86_64.tar.gz), extract it and run `./framewake new ../my-game` from the extracted folder. Choose an unused name under an existing directory.

To build the [project generator](scaffold/README.md) from source, install Blood 0.0.25 and Clang. Run these commands from the repository root.

```sh
BLOOD_OFFLINE=1 blood run scaffoldbuild.main --release -- target/framewake
target/framewake new ../my-game
cd ../my-game
blood run headless.main --release
blood test --engine native
```

The executable creates projects offline without Python or Blood. Each project includes the game, tests, guide and engine packages. Building the game needs Blood 0.0.25 and Clang.

Try the experimental **Skyhook** 3D game from the extracted Linux package. The first command runs without a compiler. The others create and run an editable Blood project.

```sh
./skyhook --shift-lift 261 5 266
./framewake new ../my-lift --template skyhook
cd ../my-lift
blood run skyhookcli.main --release
blood run skyhookcli.main --release -- --shift-lift 261 5 266
```

Move a lift five centimetres. The rider leaves one tick later and docks with the same jump press. The [Skyhook guide](scaffold/skyhook.md) shows how to change the level in Blood. The game runs in the terminal without a display.

Run `./framewake assets --help` from the extracted Linux package to [edit game assets offline](scaffold/README.md#edit-game-assets-offline). The same tool can extract and replace Windpost and Tidewatch sprites and sounds, or convert a static GLB from the experimental Blender profile.

[Download Mote](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/mote.html) and open it offline to try the smallest project. To make your own copy, run these commands from the extracted Linux package. From a source checkout use `target/framewake` in place of `./framewake`.

```sh
./framewake new ../my-pond --template minimal
cd ../my-pond
blood run demo.main --release
```

In **Mote**, steer a spirit over a pond to light three lanterns. The demo lights the last one at tick 124. It restores tick 120 and checks the result after four more inputs. [Move one lantern](minimal/README.md#move-the-last-lantern) to see the same route fall short. On Linux x86-64 with SDL2, run `blood run moteplay.main --release` and steer with WASD or the arrow keys.

![The spirit approaches the last lantern above a moonlit pond](docs/mote.png)

You can [share your pond as one offline page](minimal/README.md#share-a-browser-game). Hold a lantern to steer towards it. See Mote on a [desktop](docs/mote-web.png), a [phone in portrait](docs/mote-touch.png) or a [phone in landscape](docs/mote-wide.png).

**Firefly** is the default. Edit `game/game.blood` to change the course. On Linux with SDL2 run `blood run play.main --release` to fly it.

For a platformer with editable terrain and a replay workshop, start a **Windpost** project. Run these commands from the extracted Linux package. From a source checkout use `target/framewake` in place of `./framewake`.

```sh
./framewake new ../my-platformer --template windpost
cd ../my-platformer
blood run post.main --release
```

Edit `windpost/game/islands.blood` to change the terrain. Run `blood run postplay.main --release` on Linux with SDL2 to play the result.

To share an offline browser game, add LLVM's `wasm-ld` and Node.js. Follow the [Firefly](starter/README.md#share-a-browser-game), [Mote](minimal/README.md#share-a-browser-game) or [Windpost](scaffold/windpost.md#build-the-offline-browser-workshop) guide in the project. Share the generated HTML file on its own.

## Play Crossing offline

Download [the standalone game](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/crossing.html) and open it in a browser. Move with A/D or the arrow keys. Tap Space to jump. Touch controls are available on small screens. Use **Watch demo** to see the route to the beacon. Pause or finish a run to save the buttons.

![Crossing in the browser](docs/web-player.png)

[Build your own game file](studio/README.md) from a Crossing recording with Blood, wasm-ld and Node.js. Everything runs locally.

## Play Crossing on Linux

The [Linux package](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/framewake-linux-x86_64.tar.gz) includes all four players, command-line tools, a project generator and example recordings. Compare the [two Windpost routes](release/linux.md) to see how changing one rule affects the same jump. It needs Linux x86-64 and glibc 2.34 or later. The players also need SDL2 2.0.18 or later in the 2.x series. Build the [Crossing player](player/README.md) from source with these commands.

```sh
mkdir -p target
blood build player.main --release -o target/crossing-player
target/crossing-player
```

Move with **A/D** or the arrow keys. Press **Space** to jump, **P** to pause, **R** to restart or **Escape** to quit. Reach the light on the last pier. Use `--demo` for a scripted crossing, `--record` to capture an attempt or `--replay FILE` to play it back.

## Fix a jump

Run `blood run crossing.main --release`. In [Crossing](crossing/main.blood), a courier misses the first jump. Inspect the first tick without support and try the same buttons again with a different movement rule.

```text
Left the platform on tick 27 | jump pressed on tick 29
First world difference after tick 29 | Field.PositionY
Original Outcome.Fell at 39 | Retry Outcome.Arrived at 341
```

The original requires a grounded jump. The retry allows three extra ticks after walking off an edge. It branches immediately before tick 27, plays back the recorded buttons through boundary 39, then follows the demonstration route to the beacon. Position first differs after tick 29. The controller's grace counter differs earlier. The world comparison covers position and velocity, and excludes the controller.

[Run](crossing/run.blood) records the starting state and one sample per tick, up to the chosen limit of at most 36,000 ticks. Inspect `history()[n]` for the state before tick `n`. Use `branch` to drive a new path or `retry` to replay recorded buttons. The original remains intact.

[Platform motion](engine/platform.blood) uses integer, axis-aligned boxes with positive sizes. Y increases downward. It sweeps X, then Y against static solids and rejects initial overlaps. A shared corner alone gives no support. [Controls](engine/controller.blood) keeps jump presses between frames. Sample key changes, consume once per tick and reset on focus loss.

### Inspect and edit recordings from the command line

Build [wake](tools/main.blood) with the same Blood toolchain. It works offline and reports results as JSON.

```sh
mkdir -p target
blood build wake.main --release -o target/wake
target/wake demo > target/harbour.json
target/wake set target/harbour.json grace 0 > target/fall.json
target/wake inspect target/fall.json 29
target/wake explain target/fall.json 29
target/wake explain target/harbour.json 29
target/wake compare target/fall.json target/harbour.json
target/wake compare-all target/fall.json target/harbour.json
target/wake compare-jumps target/fall.json target/harbour.json
target/wake pair target/fall.json target/harbour.json 38 > target/jump.fw.json
target/wake extract target/jump.fw.json original > target/original.json
target/wake frame target/harbour.json 38 > target/jump.png
target/wake archive target/harbour.json > target/run.fwtl
target/wake archive-info target/run.fwtl
```

The two `explain` commands show what happened between boundaries 29 and 30. Both receive input 6, Right and Jump. Without grace, the courier drops three pixels and remembers the press. With two grace ticks left, the courier jumps up ten pixels.

Use [`compare-jumps`](docs/recordings.md#find-the-first-different-jump) to find that tick in an unfamiliar recording. It checks all 39 shared ticks. At tick 29 the first attempt reports `none` and the second reports `press`. A jump from a previously queued press would report `buffer`.

`compare` stops at the first world difference. The couriers have different Y positions at boundary 30. `compare-all` also checks controller state and the outcome at every shared boundary. It finds an earlier difference in jump grace at 28. The runs differ at 12 boundaries through the fall at 39. Only the successful run has the next 302 boundaries.

Open `target/jump.fw.json` in Studio to compare both runs. Keep the JSON to replay buttons under new rules. Use the binary timeline to restore world motion, allocation state and pending time. See [recording formats and limits](docs/recordings.md).

### Capture a frame and sound effects

![The courier jumps between two piers in a sunset harbour](docs/crossing.png)

Build two small programs. Each writes one binary stream to standard output. Redirect each stream to a new file.

```sh
mkdir -p target
blood build crossing.capture.main --release -o target/crossing-frame
target/crossing-frame > target/crossing.png
blood build crossing.audio.main --release -o target/crossing-audio
target/crossing-audio > target/crossing.wav
```

The [renderer](draw/raster.blood) paints the 480×270 frame at boundary 38. It clips world rectangles and atlas sprites against a camera, flips sprites and blends straight RGBA8. [PNG support](draw/png.blood) reads noninterlaced 8-bit RGB and RGBA textures with a pixel limit. It rejects colour-key transparency and ignores colour profiles.

The [mixer](sound/lib.blood) accepts mono signed 16-bit clips at 48 kHz and produces stereo samples. [WAV import](sound/wav.blood) accepts PCM with a 16-byte format chunk. Each voice has a generation-checked handle, gain and pan. The example mixes 800 stereo frames per simulation tick, followed by half a second for the last effect. Use `mixer.playing()` to check whether any voices still have samples to mix. Audio already queued on a device can continue after it returns false. Rendering, sound and encoding run outside the simulation.

The [Linux package](release/linux.md#export-the-sound-of-a-replay) can export the effects from a saved recording. Use [`wake audio`](docs/recordings.md#export-sound-effects) for Crossing, [`post audio`](windpost/README.md#save-a-frame-or-sound) for Windpost or [`--audio`](starter/README.md#save-and-inspect-a-flight) for Firefly. These commands run offline without a sound device.

The [Linux players](desktop/README.md#tick-based-playback) and [browser players](studio/README.md#boundaries) for Crossing, Firefly and Windpost keep effects on separate ticks when one display frame advances several ticks. A pause or seek stops pending sounds. Device latency can vary.

## Rewind a flight

Run `blood run flight.rewind.main --release`. The [rewind example](example/rewind.blood) returns to the moment before the turn and flies the same route. On an independent branch, it delays the turn by 15 ticks.

```text
Original replay matched at boundaries 45 through 120
First difference after tick 45 | slot 0 | Field.PositionX
Original (90, 225) | Later turn (120, 180)
```

A boundary counts completed ticks. At boundary 45, tick 45 has yet to run. The first changed state is boundary 46.

- Start a `Timeline` with a world and a maximum number of velocity changes. Record changes in tick order. A full log, a stale handle or a late change returns `false` without appending. The population stays fixed while recording.
- Use `fork()` at a pause to copy the world, input cursor, queued changes, clock debt and partial tick. Use `branch(boundary)` to reconstruct an earlier state from the start and keep the original inputs. A historical branch starts with a fresh clock.
- Call `replace_future` on a branch to replace all unprocessed changes. It validates the whole batch before committing. Discard the branch to undo the experiment.
- Call `compare(other, first, through)` to replay both logs serially and compare every world boundary in the inclusive interval. A missing boundary gives `Unavailable`. The result covers the reconstructed worlds. It cannot certify previous worker execution, host timing or unrecorded external state.

Forks copy storage up to the reserved capacity. Reconstructing a branch replays from the initial world. Keep these operations outside the frame budget for large worlds.

## Engine guide

The [authoring guide](docs/authoring.md) shows how to investigate a
failed jump offline and lists the checks for new development tools.

| Part | What it does |
| --- | --- |
| [Clock](engine/clock.blood) | Convert nanoseconds to ticks at 60 Hz with `advance` or an integer rate with `advance_hz`. Keep pending ticks and fractional progress across rate changes and catch-up limits. |
| [Random streams](docs/random.md) | Reproduce a level from a seed. Save a stream's state alongside the world and resume it independently on each branch. |
| [Digital actions](docs/actions.md) | Bind several keys to one action. Keep short taps until the next tick and track held keys across frames. |
| [Recorded buttons](docs/buttons.md) | Move a jump, append a tick or trim a recording. Replay the edited copy and keep the original intact. |
| [Replay comparison](docs/compare.md) | Check each shared boundary, find the first changed field and count differences even if the runs later agree. |
| [Movement runs](docs/movement.md#compare-two-runs-on-a-tile-map) | [Record a controller as you play](docs/movement.md#record-a-live-controller). Replay the same inputs on two tile maps or with different rules. Find the first field that changed and count all differing poses. |
| [Movement recordings](docs/movement.md#keep-a-tile-movement-recording) | Verify every saved pose on a tile map. Retry the same controls with different rules and keep the original recording. |
| [Movement traces](docs/movement.md) | Inspect one controller decision. Check the jump source, ground contact and motion before and after collisions. |
| [3D character controller](controller3d/README.md) | Ride a moving box, jump, sweep against solids and inspect crossed triggers. Gantry and Skyhook use this optional Blood package. |
| [3D scenes](scene3d/README.md) | Reserve a scene, keep identities across seeks and reject stale handles. |
| [3D collision stage](stage3d/README.md) | Move a character and its platforms together. Try an edit on a fork and restore the original. |
| [3D camera](camera3d/README.md) | Orbit a point, project labels and keep millimetre motion visible far from the world origin. |
| [3D geometry](geometry3d/README.md) | Write boxes, beams, quads and imported vertices into a fixed buffer. Discard an incomplete draw. |
| [Skyhook session](experiments/skyhook/README.md#record-and-inspect-a-session) | Record live controls, inspect a 3D scene, retry a jump and return to the paused original. |
| [Skyhook player](experiments/skyview/README.md) | Build a 3D player for Linux or the offline browser. Fly the course and inspect the same jump under two different rules. |
| [World](engine/world.blood) | Reserves space up front. Stores moving and stationary entities separately. Rejects stale handles when slots are reused. |
| [Game components](docs/components.md) | Attach values to entities. Visit live owners in slot order, validate a store and compare it with a branch. |
| [Sensors](docs/sensors.md) | Find moving actors that overlap during a tick. Filter by layer and read pairs in slot order. |
| [Contact events](docs/contacts.md) | React when a pair starts or ends contact. Fork the tracker with the world to preserve active contacts. |
| [Moving boxes](docs/sweep.md) | Check straight paths between ticks or [collect a pickup after platform motion](docs/sweep.md#check-a-platform-path). |
| [Tile maps](docs/tiles.md) | Sweep a body across solids and jump-through ledges, draw visible tiles and save a terrain edit separately from the original. |
| [Tile history](docs/tile-history.md) | Apply a whole brush stroke or reject it. Undo and redo strokes without copying the map each time. |
| [Navigation](docs/grid.md) | Find a shortest step for each actor towards a shared target on a grid. Wall edits invalidate old routes. |
| [Sprite sheets](docs/sheets.md) | Select a frame by tick. Loop a sequence or hold its final frame. Clip, flip and blend it through the camera. |
| [Bitmap labels](docs/labels.md) | Measure and paint a line of 5 × 7 text with clipping, scaling and alpha blending. |
| [Sound effects](docs/cues.md) | Schedule effects by tick, mix stereo audio in blocks and report missed starts. |
| [Desktop host](desktop/README.md) | Open an SDL2 window on Linux, read keyboard and focus changes, present RGBA pixels and queue stereo sound. |
| [Schedule](engine/schedule.blood) | Applies velocity changes before movement. A late change or stale handle rejects the whole batch for that tick. |
| [Indexed replay](docs/replay.md) | Store typed inputs and a game checkpoint every 120 ticks. [Firefly](starter/game/session.blood) can seek to a boundary by replaying at most 119 inputs. |
| [Gameplay events](docs/events.md) | [Explain a Firefly tick](starter/README.md#explain-a-tick-or-find-an-event-offline) and find contacts, pickups, losses and wins without moving either flight. |
| [World checkpoints](engine/checkpoint.blood) | Copy allocation state and entity data. Compare slots in stable order, independent of packed rows. |
| [Game checkpoints](starter/README.md#restore-a-flight-in-memory) | Restore Firefly's world, actors, sensors, score and outcome together. Reject an invalid snapshot before changing the game. |
| [Archives](engine/archive.blood) | Validates and loads a new timeline with explicit memory and replay limits. |
| [Timeline](engine/timeline.blood) | Records velocity changes, forks runs and finds the first different field in a replay. |
| [Math](engine/math.blood) | Adds integer vectors and clamps each coordinate at the signed 32-bit limits. |

Keep handles and schedules with the world that created them. Different worlds can issue identical handles. Supply changes in tick order, starting at zero. Within a tick, the last change to an entity wins. Stop before stepping if the batch fails.

The world has two built-in layouts for stationary and moving entities. Serial and parallel steps share one movement function. Parallel steps wait for all workers before returning. A game can add a typed store for each extra component. Fork those stores with the world. World comparisons, checkpoints and archives exclude game-owned stores.

### Find a collision between snapshots

Run `blood run flight.pass.main --release`. Two aircraft are seven units apart at boundary 3. At boundary 4 they have passed each other. Neither snapshot shows a collision.

The [example](example/pass.blood) checks the whole path during tick 3. The original aircraft overlap. Their contact starts on tick 3 and ends on tick 4. A branch changes the first aircraft's vertical velocity so their corners just touch. That branch reports no contact. The original flight remains available.

Set velocities before scanning and check that the scan succeeded before using the pairs. The sensors report overlaps. Game code decides how to respond. For one actor sliding against static platforms, use [platform motion](engine/platform.blood).

### Test a one-pixel landing

[Download Ledge lab](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/ledges.html) or [build it from source](docs/movement.md#inspect-the-landing-in-ledge-lab). Open `ledges.html` offline. Change the width from **13 px** to **12 px**. B loses support and misses the second jump. Restore **13 px** and choose **Inspect movement** to see the landing and the jump side by side. Both runners use the same input sequence. Choose **Save map** to [keep B’s terrain](docs/movement.md#save-the-terrain) for another game.

Under **Inspect movement**, choose **Save A** or **Save B** to [keep a runner’s complete recording](docs/movement.md#save-a-runner-for-another-game).

![Two runs in Ledge lab at the first change, boundary 12](docs/ledges.png)

Run `blood run flight.ledges.main --release` to [jump through a ledge](docs/movement.md#jump-through-a-ledge). Compare the same 22 inputs over a gap and with a ledge above it. The example repeats the trial to verify the replay. The runner passes through the ledge from below, lands on it and jumps again. After landing back on the ledge, the runner steps off onto the far floor. The example checks all 23 boundaries and compares each controller update with its trace.

[Try a shorter ledge](docs/movement.md#find-the-smallest-ledge-that-catches-the-runner) with `blood run flight.ledges.main --release -- --json 13 12`. The JSON report shows how a single pixel of overlap at boundary 12 lets the runner jump again. Change 13 to 12 to see what happens when the edges only touch.

[Retry a saved jump](docs/movement.md#retry-a-saved-jump) to find out whether a press came one tick early or late. In [Ledge lab](docs/movement.md#try-the-same-press-with-a-different-rule), choose **13 px**, **Tick 11**, then **Jump rules**. Both runners land together. Only B keeps the press and jumps on tick 12. **Open JSON** checks a saved comparison. **Restore file** brings it back after an edit.

### Inspect a saved jump

[Download Motion](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/motion.html) or [build it from source](docs/movement.md#build-the-inspector). Open `motion.html` offline. At boundary 12 the two runners are in the same place. Only B has one tick of grace left. Step forward to see the jump separate from the fall.

Motion also finds the first tick where the runners made different jump decisions. Choose **Go to tick 12** to see why only B jumped.

![Motion at boundary 13 with the original falling and the trial rising](docs/motion.png)

[Open a recording from your game](docs/movement.md#inspect-a-jump-offline) or save either runner in Ledge lab. Compare two files or change a rule and replay the same inputs. Save the trial separately. [See the controls on a phone](docs/motion-phone.png).

### Repair a missed jump

Run `blood run flight.terrain.main --release`. The runner loses support at boundary 12. The jump at tick 12 comes too late. The [example](example/terrain.blood) adds one floor tile at column 4, row 2 on a copy of the map and replays the same 20 inputs. The runner jumps and lands. Undo restores the fall. Redo restores the jump. The example checks the position and controller at all 21 boundaries and keeps the original map unchanged.

[Save the fall and try a different jump rule](docs/movement.md#inspect-a-saved-fall-from-the-command-line). The `motion` tool can also reopen a tile movement recording from your game. Inspect one boundary or compare all shared poses. The trial writes to a new file.

[Tile maps](docs/tiles.md) use one grid for [sprite drawing](docs/draw-tiles.md) and collision. A tile can be passable decoration, an invisible wall or a jump-through ledge. A [terrain archive](docs/tile-archive.md) saves the grid. Keep the atlas, game rules and recordings with it to reproduce a run.

For a larger example, run `blood run post.main --release`. In [Windpost](windpost/README.md), repair the first of eight floating islands. The courier falls at boundary 60 on the original map. With one more grass tile, the same controls deliver the letter and collect six stamps. The command-line tool can generate a map from a seed, paint a cell, compare two routes and [render any recorded boundary](windpost/README.md#save-a-frame-or-sound).

![Windpost courier jumping from the repaired ledge at boundary 58](docs/windpost.png)

Keep the original map to [try the jump two ticks earlier](windpost/README.md#change-the-controls). Compare both input files or take control from any running boundary. In the [Blood workshop](windpost/game/workshop.blood), edits and new recordings change the trial. The original map, recording and poses remain available.

Run `./windpost-player` from the [Linux package](release/linux.md#windpost) or `blood run postplay.main --release` from source with SDL2. In the [Windpost player](windpost/player/README.md), press comma to rewind one tick or Z to rewind a second. Press T to take control. Press V to switch between the original and trial, or G to hide the ghost.

### Try a code change without restarting

On 64-bit Linux, run `BLOOD_OFFLINE=1 ./reload/run.sh --dev --live` from a trusted source checkout. Press Enter to try a new acceleration rule on a branch of the paused flight. [Edit the rule](reload/README.md) and press Enter again. The host rebuilds it, reports the first different world boundary and restores the original flight. Enter **q** to resume the original.

This example loads local native code. It supports one synchronous movement rule with a fixed state layout. A crash or hang inside a rule can stop the host.

## Tests and benchmarks

The [release guide](release/README.md) shows how to build and verify the offline HTML files and the Linux archive from a clean checkout.

```sh
blood check
blood lint
blood test --engine native
blood run crossing.main --release
blood run flight.rewind.main --release
blood run flight.pass.main --release
blood run flight.terrain.main --release
blood build flight.terrain.main --release -o target/motion
python3 -B example/terrain_test.py target/motion
blood run flight.ledges.main --release
blood run post.main --release
BLOOD_NO_VERDICT_CACHE=1 BLOOD_THREADS=4 blood test --engine native --release
BLOOD_THREADS=4 blood run movement.main --release
blood run movement.flight.main --release
blood run movement.sensors.main --release
blood run movement.tiles.main --release
blood run movement.controller.main --release
```

The [benchmark](bench/main.blood) compares the production step with a serial packed array. Half of 100,000 entities move. It alternates run order and verifies all positions after each pair. It reports the median of ten timed batches of 100 ticks after two warmup batches. Setup, scheduling input and verification are outside the timer.

The [Firefly benchmark](docs/flight-benchmark.md) measures the same 1,200 ticks with simulation alone, recording enabled and one software frame per tick. It reports checkpoint ticks separately and checks both recordings at every boundary. It excludes audio, input polling and display time.

The [sensor benchmark](docs/sensors.md#measure-a-scan) checks ordered results in 13 layouts. It measures the scan separately from movement and game logic. The grid reduces work for separated actors. Overlapping crowds can still produce a pair for every two actors.

The [tile benchmark](docs/tiles.md#measure-a-sweep) compares a grid with a list of solids and ledges. It checks local motion, mixed terrain and movement across an entire row. A short list of solids can be faster for a small level.

The [controller benchmark](docs/movement.md#measure-the-controller) compares a normal tick with a traced tick on three courses. Each uses the same route over five solids, three solids and two ledges, or five solid tiles. It verifies each result and checks allocations and buffer copies after warmup.

## Roadmap

The [1.0 release checklist](docs/stability.md) covers the 2D engine, offline game creation, compatibility and performance on real hardware. The 3D packages and Skyhook remain experimental.

The goal is to make a bug in a running game easy to reproduce. If a character falls through a platform, rewind to the last good tick, try a fix on a separate timeline and replay the same jump. Keep the original run for comparison.

[Mote](#compare-a-flight-in-mote) can replay a saved flight after a rebuild and show the first changed position or lantern. Step details shows the input, movement and lantern checks for that replay. New recordings also describe the movement and lantern settings. They cannot tell us what custom code ran in the old build.

Two saved flights can have different controls but identical movement. Mote can find where the paths meet again and check whether the same lanterns are lit. You can change one input and replay the remaining controls without editing the original. Move one lantern without rebuilding the game to see the lighting check on each side of the experiment. [Ledge lab](#test-a-one-pixel-landing) shows how changing a platform by one pixel changes the next jump. The engine can paint a ledge, undo the edit and save the grid. Ledge lab can also check a saved experiment and retry the same press with a different jump rule. On your own static tile map, record one controller as you play. Inspect the saved run in Motion or on the command line. Try a new jump rule without losing the first run.

## Contributing

Read [the contributor guide](AGENTS.md) for design principles, verification and commit conventions. Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/), for example `fix(clock): retain pending ticks after a pause`.

## Licence

[MIT](LICENSE) © 2026 Daniel Dewhurst
