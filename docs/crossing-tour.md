# Record and edit a Crossing run

## Play Crossing offline

Download [the standalone game](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/crossing.html) and open it in a browser. Move with A/D or the arrow keys. Tap Space to jump. Touch controls are available on small screens. Use **Watch demo** to see the route to the beacon. Pause or finish a run to save the buttons.

![Crossing in the browser](web-player.png)

[Build your own game file](../studio/README.md) from a Crossing recording with Blood, wasm-ld and Node.js. Everything runs locally.

## Play Crossing on Linux

The [Linux package](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/framewake-linux-x86_64.tar.gz) includes all four players, command-line tools, a project generator and example recordings. Compare the [two Windpost routes](../release/linux.md) to see how changing one rule affects the same jump. It needs Linux x86-64 and glibc 2.34 or later. The players also need SDL2 2.0.18 or later in the 2.x series. Build the [Crossing player](../player/README.md) from source with these commands.

```sh
mkdir -p target
blood build player.main --release -o target/crossing-player
target/crossing-player
```

Move with **A/D** or the arrow keys. Press **Space** to jump, **P** to pause, **R** to restart or **Escape** to quit. Reach the light on the last pier. Use `--demo` for a scripted crossing, `--record` to capture an attempt or `--replay FILE` to play it back.

## Fix a jump

Run `blood run crossing.main --release`. In [Crossing](../crossing/main.blood), a courier misses the first jump. Inspect the first tick without support and try the same buttons again with a different movement rule.

```text
Left the platform on tick 27 | jump pressed on tick 29
First world difference after tick 29 | Field.PositionY
Original Outcome.Fell at 39 | Retry Outcome.Arrived at 341
```

The original requires a grounded jump. The retry allows three extra ticks after walking off an edge. It branches immediately before tick 27, plays back the recorded buttons through boundary 39, then follows the demonstration route to the beacon. Position first differs after tick 29. The controller's grace counter differs earlier. The world comparison covers position and velocity, and excludes the controller.

[Run](../crossing/run.blood) records the starting state and one sample per tick, up to the chosen limit of at most 36,000 ticks. Inspect `history()[n]` for the state before tick `n`. Use `branch` to drive a new path or `retry` to replay recorded buttons. The original remains intact.

[Platform motion](../engine/platform.blood) uses integer, axis-aligned boxes with positive sizes. Y increases downward. It sweeps X, then Y against static solids and rejects initial overlaps. A shared corner alone gives no support. [Controls](../engine/controller.blood) keeps jump presses between frames. Sample key changes, consume once per tick and reset on focus loss.

### Inspect and edit recordings from the command line

Build [wake](../tools/main.blood) with the same Blood toolchain. It works offline and reports results as JSON.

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

Use [`compare-jumps`](recordings.md#find-the-first-different-jump) to find that tick in an unfamiliar recording. It checks all 39 shared ticks. At tick 29 the first attempt reports `none` and the second reports `press`. A jump from a previously queued press would report `buffer`.

`compare` stops at the first world difference. The couriers have different Y positions at boundary 30. `compare-all` also checks controller state and the outcome at every shared boundary. It finds an earlier difference in jump grace at 28. The runs differ at 12 boundaries through the fall at 39. Only the successful run has the next 302 boundaries.

Open `target/jump.fw.json` in Studio to compare both runs. Keep the JSON to replay buttons under new rules. Use the binary timeline to restore world motion, allocation state and pending time. See [recording formats and limits](recordings.md).

### Capture a frame and sound effects

![The courier jumps between two piers in a sunset harbour](crossing.png)

Build two small programs. Each writes one binary stream to standard output. Redirect each stream to a new file.

```sh
mkdir -p target
blood build crossing.capture.main --release -o target/crossing-frame
target/crossing-frame > target/crossing.png
blood build crossing.audio.main --release -o target/crossing-audio
target/crossing-audio > target/crossing.wav
```

The [renderer](../draw/raster.blood) paints the 480×270 frame at boundary 38. It clips world rectangles and atlas sprites against a camera, flips sprites and blends straight RGBA8. [PNG support](../draw/png.blood) reads noninterlaced 8-bit RGB and RGBA textures with a pixel limit. It rejects colour-key transparency and ignores colour profiles.

The [mixer](../sound/lib.blood) accepts mono signed 16-bit clips at 48 kHz and produces stereo samples. [WAV import](../sound/wav.blood) accepts PCM with a 16-byte format chunk. Each voice has a generation-checked handle, gain and pan. The example mixes 800 stereo frames per simulation tick, followed by half a second for the last effect. Use `mixer.playing()` to check whether any voices still have samples to mix. Audio already queued on a device can continue after it returns false. Rendering, sound and encoding run outside the simulation.

The [Linux package](../release/linux.md#export-the-sound-of-a-replay) can export the effects from a saved recording. Use [`wake audio`](recordings.md#export-sound-effects) for Crossing, [`post audio`](../windpost/README.md#save-a-frame-or-sound) for Windpost or [`--audio`](../starter/README.md#save-and-inspect-a-flight) for Firefly. These commands run offline without a sound device.

The [Linux players](../desktop/README.md#tick-based-playback) and [browser players](../studio/README.md#boundaries) for Crossing, Firefly and Windpost keep effects on separate ticks when one display frame advances several ticks. A pause or seek stops pending sounds. Device latency can vary.

[All guides](README.md) · [Play the offline examples](play.md) · [Build your first game](getting-started.md) · [Use the engine from Blood](engine-guide.md)
