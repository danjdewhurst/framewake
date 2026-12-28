# Framewake for Linux

Start in this folder on Linux x86-64 with glibc 2.34 or later. The four games
also need SDL2 (2.0.18 or later in the 2.x series). All nine programs run
offline. You can use the command-line tools without a display or SDL.

## Create your own game

Choose a fresh directory name under an existing, trusted parent.
Run one of the following commands.

```sh
./framewake new ../my-game
./framewake new ../my-platformer --template windpost
```

The first command creates Firefly. The second creates Windpost with the
terrain and recording workshop. Each includes rules, art, effects, tests,
a guide and engine packages. The generator refuses existing paths. If a
write fails, inspect the partial directory and use a fresh name.

To build and change your copy, install Blood 0.0.25 and Clang. From inside
`../my-game`, run `blood run headless.main --release`. For Windpost, run
`blood run post.main --release` inside `../my-platformer`. Open the new
`README.md` to try changing the game. The programs in the download already
work without a compiler.

To share your game as one offline web page, install LLVM's `wasm-ld`
and Node.js. Follow the browser build instructions in the new project's
`README.md`. Share `target/firefly.html` or `target/windpost.html`.

## Firefly

Run `./firefly-player`. Steer with Up and Down or W and S. Fly through
eleven openings and collect up to twelve lights. Use P to pause or resume,
H to show the collision boxes and Escape to quit.

Try the two included flights. One hits a thorn and the other flies through.

```sh
./firefly --compare glide.json climb.json
./firefly --compare-all glide.json climb.json
./firefly-player --resume glide.json 143 --boxes
```

At tick 90 the second flight climbs. The first position change appears
at boundary 91. The flights differ at 54 boundaries through 144, when
the first flight ends. The second has 1,056 more boundaries to inspect.

The screen matches `thorn.png`. The firefly just touches the thorn. Press
Right to see the collision. Press Z to rewind one second, then Right six
times to reach tick 90. Press P, then hold Up for about a third of a second.
The cyan ghost tracks the original until it ends. Press X to swap flights.
Use Left and Right to inspect single ticks. R restarts and clears both runs.

To save, use a fresh path. The shell overwrites an existing output file
before the game starts. Close the window to write the full active flight,
including any remaining recorded inputs. The other flight stays in memory
only until you restart or quit.

```sh
./firefly-player --resume glide.json 90 --record > retry.json
./firefly --inspect retry.json
./firefly-player --replay retry.json
```

In the browser version, choose **Open** to load `retry.json`. Drag the
timeline and choose **Fly** to try another route. **Save** downloads a
flight that works with `./firefly --inspect` and `./firefly-player --resume`.
Keep both players on the same version of the course and rules.

## Windpost

Run `./windpost-player`. Collect six stamps and deliver the letter to the
mailbox. Move with Left and Right or A and D. Press Space to jump. Press
P to pause or resume, R to restart or Escape to quit.
Use `./windpost-player --help` for controls and `./post --help` for file commands.

**Give the courier two more ticks to jump.** Each `.fwpr` route contains
the map, movement rules and all recorded inputs. Both samples use the same
map and inputs. The courier walks off the ledge at tick 46. At tick 51 the
original three ticks of grace have expired. With five ticks of grace the
jump succeeds. Compare the two poses at boundary 52. Press P to resume.

```sh
./windpost-player --route original.fwpr --at 52
./windpost-player --route grace.fwpr --at 52
./post compare original.fwpr grace.fwpr
./post explain original.fwpr 46
./post explain original.fwpr 51
./post explain grace.fwpr 51
```

Add `--png` to either player command and redirect the output to a new file
for a still without a display. In each JSON report, read `support` and
`jump`. At tick 51 they change from `unsupported` and `none` to `grace`
and `press`. The original falls at boundary 60. Its remaining inputs are
still in the file, but only ticks 0 through 59 have reports.

The recorded courier falls off the first island. Start paused at the last
chance to jump. Press T, then Right and Space together. Press V to switch
between your attempt and the recording. Comma and period step one tick
back or forward. Z rewinds 60 ticks. R discards your attempt.

```sh
./windpost-player --route original.fwpr --at 49 --boxes
```

**Extend the ledge.** On the seed 42 map, `repaired.fwtm` adds one grass
tile at (9, 10). Recreate the repair and compare it with the supplied map.
Then replay the same inputs on both maps. The courier stays
on the ledge at boundary 47 and jumps at tick 51. Open `jump.png` to see
the repaired run at boundary 58.

```sh
trial=$(mktemp) || exit 1
./post paint original.fwtm 9 10 1 > "$trial"
cmp "$trial" repaired.fwtm
./post compare original.fwtm repaired.fwtm demo.keys
./windpost-player --map repaired.fwtm --replay demo.keys
```

**Jump earlier.** Keep the original map. Move the jump from tick 51 to
tick 49 in a new recording. The first different pose is at boundary 50.

```sh
early=$(mktemp) || exit 1
./post input demo.keys 51 2 49 6 > "$early"
./post compare original.fwtm original.fwtm demo.keys "$early"
./windpost-player --map original.fwtm --replay "$early"
```

All three repairs deliver all six stamps at boundary 583. The original falls
at boundary 60, so the comparisons stop there. The `./post` commands work
without SDL or a display.

Open the separate `windpost.html` download. Choose **Open → Route in Trial**
and select `grace.fwpr`. To try another rule, select **Rules** and edit a
value. With **Trial** selected, choose **Save → Route**. Put the downloaded
file beside the player and run `./windpost-player --route windpost-trial.fwpr`.
Use the name your browser gave the file.

**Save → Offline workshop** keeps both routes in one HTML file.
**Map** and **Recording** omit movement rules. The player uses the default
rules when you pass those separate files with `--map` and `--replay`.

## Crossing

Run `./crossing-player`. Move with A/D or the arrow keys. Tap Space to jump
and land on the last pier at the beacon. Press P to pause, R to restart or
Esc to quit. Use `./crossing-player --record > attempt.json` to save the
current attempt on exit. Always choose a fresh file. The shell overwrites
an existing redirect before the game starts.

Watch the same route with two movement rules. The first courier falls.
The second can still jump for three ticks after leaving a ledge.

```sh
./crossing-player --replay fall.json
./crossing-player --replay harbour.json
./wake explain fall.json 27
./wake explain fall.json 29
./wake explain harbour.json 29
./wake inspect fall.json 38
./wake compare fall.json harbour.json
./wake compare-all fall.json harbour.json
```

The courier walks off at tick 27. At boundary 28 the positions still
match. Only the second courier has jump grace left. Compare `support`
and `jump` at tick 29 to see why only the second jump succeeds.

`compare` finds the first world change at boundary 30 in the Y position.
`compare-all` includes the controller. It finds the change in grace at 28
and counts 12 differences across all 40 shared boundaries. The first
run ends at 39. The remaining 302 boundaries belong to the second run.

Open `jump.fw.json` in the separate Framewake Studio download to see the two
runs at boundary 38. Choose **Grace differs** to visit boundary 28.

See [Compare game recordings](../docs/compare.md) for the fields each game checks.
[Movement](../docs/movement.md) explains the jump. [Recordings](../docs/recordings.md)
and [Edits](../docs/edits.md) describe the file formats. Their build instructions
refer to the source tree. Here, use `./wake` and the supplied `harbour.json`.

## Export the sound of a replay

These commands need no sound device. Choose a new directory to keep the
WAV files separate from previous exports.

```sh
effects=$(mktemp -d)
./wake audio harbour.json > "${effects:?}/crossing.wav"
./post audio grace.fwpr > "${effects:?}/delivery.wav"
./firefly --audio climb.json > "${effects:?}/flight.wav"
printf 'Saved effects in %s\n' "$effects"
```

Each file contains stereo 16-bit PCM at 48 kHz. A tick lasts 800 stereo
frames. The commands include silent ticks and let the last effect finish.
Crossing appends half a second of audio even for an empty recording.
Firefly and Windpost require at least one played tick.

## Tidewatch

Run `./tidewatch-player`. Collect three lanterns and reach the green lighthouse.
The patrols move after the red warning. Move with WASD or the arrow keys.
Press Space to wait, Z/Y to undo or redo, X to swap voyages, 1–5 to select
a district, R to restart or Esc to quit.

Watch Gull Haven, then try a different move after the first pickup.
`gull-haven.png` shows that turn. Listen to the paddle in `paddle.wav`.

```sh
./tidewatch-player --replay gull-haven.json --pack default.twap
./logbook inspect gull-haven.json 2
./tidewatch-player --resume gull-haven.json 2
```

Add `--record > trial.json` to the last command to save your route on exit.
Press X to swap voyages after a different move. The file contains the
active route, including any turns that you can still redo.

Try the same change from the command line. A dot means wait one turn.

```sh
trial=$(mktemp) || exit 1
./logbook branch gull-haven.json 2 . > "$trial"
./logbook compare gull-haven.json "$trial"
```

## Edit Tidewatch art and sound

The default pack includes the 96 × 96 sprite sheet in `tidewatch.png` and
the paddle sound in `paddle.wav`. Give the wait action the paddle sound.
Press Space in the game to hear it.

```sh
./logbook set-effect default.twap 5 paddle.wav > trial.twap
./tidewatch-player --pack trial.twap
```

To change a sprite, edit a copy of `tidewatch.png`. Keep its dimensions
and use 8-bit RGB or RGBA without interlacing. Run
`./logbook set-atlas trial.twap edited.png > new-art.twap`. You can open
the pack in the offline browser game under **Logbook → Art & sound**.
