# Framewake for Linux

Start in this folder on Linux x86-64 with glibc 2.34 or later. The two games
also need SDL2 (2.0.18 or later in the 2.x series). All four programs run
offline. You can use the command-line tools without a display or SDL.

## Crossing

Run `./crossing-player`. Move with A/D or the arrow keys. Tap Space to jump
and land on the last pier at the beacon. Press P to pause, R to restart or
Esc to quit.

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
`tidewatch.png` shows that turn. Listen to the paddle in `paddle.wav`.

```sh
./tidewatch-player --replay gull-haven.json --pack default.twap
./logbook inspect gull-haven.json 2
./tidewatch-player --resume gull-haven.json 2
```

To keep an alternative ending, save to a fresh file. The shell overwrites
an existing redirect before the command starts. A dot means wait one turn.

```sh
trial=$(mktemp) || exit 1
./logbook branch gull-haven.json 2 . > "$trial"
./logbook compare gull-haven.json "$trial"
```
