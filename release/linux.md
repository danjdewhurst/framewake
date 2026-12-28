# Framewake for Linux

Start in this folder on Linux x86-64 with glibc 2.34 or later. The three games
also need SDL2 (2.0.18 or later in the 2.x series). All seven programs run
offline. You can use the command-line tools without a display or SDL.

## Create your own game

Choose a fresh directory name under an existing, trusted parent. Run
`./framewake new ../my-game`. This copies the Firefly project with its
game rules, art, effects, tests, guide and engine packages. The generator
refuses existing paths. If a write fails, inspect the partial directory
and use a fresh name.

To build and change your copy, install Blood 0.0.25 and Clang. From inside
`../my-game`, run `blood run headless.main --release`. Open the new
`README.md` for an exercise that changes the course. The programs in the
download already work without a compiler.

To share your game as one offline web page, install LLVM's `wasm-ld`
and Node.js. In your new project, follow **Share a browser game** in
`README.md`. The output is `target/firefly.html`.

## Firefly

Run `./firefly-player`. Steer with Up and Down or W and S. Fly through
eleven openings and collect up to twelve lights. Use P to pause or resume,
H to show the collision boxes and Escape to quit.

Try the two included flights. One hits a thorn and the other flies through.

```sh
./firefly --compare glide.json climb.json
./firefly-player --resume glide.json 143 --boxes
```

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
./wake inspect fall.json 38
./wake compare fall.json harbour.json
```

Open `jump.fw.json` in the separate Framewake Studio download to see the two
runs at boundary 38. For the file formats see [Recordings](recordings.md)
and [Edits](edits.md). Their build instructions refer to the source tree.
Here, use `./wake` and the supplied `harbour.json`.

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
