# Record and edit a Crossing run

## Play Crossing offline

Download [the standalone game](https://github.com/danjdewhurst/framewake/releases/download/v0.40.0/crossing.html) and open it in a browser. Move with A/D or the arrow keys. Tap Space to jump. Touch controls are available on small screens. Use **Watch demo** to see the route to the beacon. Pause or finish a run to save the buttons.

![Crossing in the browser](web-player.png)

[Build your own game file](../studio/README.md) from a Crossing recording with Blood, wasm-ld and Node.js. Everything runs locally.

## Play Crossing on Linux

The [Linux package](https://github.com/danjdewhurst/framewake/releases/download/v0.40.0/framewake-linux-x86_64.tar.gz) includes all four players, command-line tools, a project generator and example recordings. Compare the [two Windpost routes](../release/linux.md) to see how changing one rule affects the same jump. It needs Linux x86-64 and glibc 2.34 or later. The players also need SDL2 2.0.18 or later in the 2.x series. Build the [Crossing player](../player/README.md) from source with these commands.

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

### Observe a recording from a tool

Use `wake observe SCENE [BOUNDARY]` to read one JSON object offline. Omit the boundary to select the last played state. These examples use the recordings above.

```sh
target/wake observe target/harbour.json 29
target/wake observe target/fall.json
```

At boundary 29 the courier has two grace ticks left in the harbour demo. The next input is 6 (Right and Jump). The goal is still open. In the second command the courier has fallen at boundary 39. The next input is null even though the document contains 341 inputs.

| Version 1 field | What a tool can use |
| --- | --- |
| `game`, `version` | Identify the Crossing observation format with `crossing` and `1`. |
| `boundary`, `outcome` | Selected state and its outcome. A boundary past the last played state is an error. |
| `through`, `inputs` | Last played boundary and total recorded button count. |
| `previous_input`, `next_input` | Played masks at ticks B−1 and B for boundary B. A missing tick gives null. Zero means neutral input. |
| `controls` | Combine masks for held directions and single jump presses. Use `jump` with `playtest --vary`. |
| `goals` | Use `arrive` with `playtest --goal`. Its target references the beacon by ID. The courier must stand over that point to reach it. |
| `entities` | Courier and pier rectangles use top-left pixel coordinates with Y increasing downwards. The beacon is a zero-size point. Pier IDs follow the zero-based solid order and can change after a terrain edit. |
| `courier`, `fall_y` | Velocity in pixels per tick, contacts, jump state, remaining grace and pending press ticks, and the fall threshold for the courier's top edge. |
| `rules` | Use each name with `wake set`. Values are integers with inclusive minimum and maximum and a unit. |

The observation includes the full course and replay information. It can reveal objects outside the player's view.

### Find a winning jump with the same rules

Use the zero-grace recording from the commands above. Redirect output to fresh paths. The shell truncates an existing destination before `wake` starts.

```sh
target/wake playtest target/fall.json --goal arrive --vary jump --radius 6
target/wake playtest target/fall.json --recording > target/repaired.json
target/wake inspect target/repaired.json
target/wake pair target/fall.json target/repaired.json 28 > target/repair.fw.json
```

The third attempt moves Jump from tick 29 to 27. The courier jumps from solid ground and reaches the beacon at boundary 341. Open the pair in Studio at boundary 28 to see the first change in Y position. The report compares every shared boundary through 39 and counts 302 more boundaries in the repaired run.

`arrive` and `jump` are the only supported goal and input. The default radius is 6 ticks, with a range of 1 to 60. The search moves one press within the recorded inputs. It keeps horizontal controls, rules and the order of presses intact. It tries smaller shifts first, then earlier source ticks, then earlier destinations. It skips edits that start after playback stops. A trial can use inputs beyond the original fall.

The JSON report counts attempted shifts and simulated steps from the first changed input. It excludes the original playback and the full replay that verifies a winner.

| Status | Meaning |
| --- | --- |
| `already_arrived` | The original reaches the beacon. |
| `repaired` | A single shift reaches the beacon. |
| `no_match` | No eligible shift within this radius succeeded. Other routes may work. |
| `budget_exhausted` | The search stopped at one million simulated steps with trials unfinished. |

All four reports exit successfully. With `--recording`, a win writes the complete Crossing document to stdout. A miss or exhausted budget exits with status 1 and writes only a diagnostic to stderr.

### Reproduce a missed goal

Add `--failure-dir` to save the original attempt when it misses the beacon. Choose a new directory under an existing parent. The command refuses to overwrite an existing directory.

```sh
target/wake playtest target/fall.json --failure-dir target/missed-jump
```

The directory contains the original bytes in `scene.json`, the last played frame in `failure.png`, the search result in `report.json` and two commands in `reproduce.txt`. Run those commands inside the directory with the same build of `wake` on your path. The following example also inspects the failed press.

```sh
export PATH="$PWD/target:$PATH"
cd target/missed-jump
wake inspect scene.json 39
wake playtest scene.json --goal arrive --vary jump --radius 6
wake explain scene.json 29
```

The first command after `cd` reproduces the fall. The second repeats the search. The extra `explain` command shows why the earlier press failed. The screenshot captures the fall at boundary 39, when the courier is almost out of view.

A repair leaves the failed attempt intact. With `--recording`, stdout still carries the winner. If the search finds no winner, the export completes before `--recording` exits with status 1. An unfinished scene reports `Outcome.Playing` at the end of the inputs. An original win creates no directory. Search candidates are internal trials and get no separate exports.

An export error exits with status 1. It can leave a partial directory. Check the exit diagnostic before using it. The exporter writes `reproduce.txt` last. Review the original scene before sharing it, as it includes unused inputs and any extra JSON fields.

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
