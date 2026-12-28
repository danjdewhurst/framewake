# Tidewatch for Linux

Use Blood 0.0.25, Clang, libdl and the [desktop host](../desktop/README.md)
on little-endian Linux x86-64. Install the SDL2 runtime (2.0.18 or newer
in the 2.x series). Run from the workspace root.

```sh
mkdir -p target
blood build tidewatch_player.main --release -o target/tidewatch-player
target/tidewatch-player
```

Collect three lanterns and reach the green lighthouse. The first lantern
opens the striped gates. The red patrol warning means the boats will move
after your next order. Avoid their starting and ending cells. A blocked move
costs no time. You have 512 turns.

| Key | Action |
| --- | --- |
| Arrows or WASD | Move one cell per press |
| Space | Wait one turn |
| Z / Y | Undo / redo |
| X | Swap the current and previous voyages |
| R | Restart this district |
| 1–5 | Start a district from Gull Haven to Undertow Reach |
| Esc | Quit |

After undo, repeating an order follows the same route. A different legal
order keeps the original at the branch point. Press X then Y to resume it.
A new branch or replacing a nonempty voyage can displace the previous one.
Both routes live in memory and disappear on exit. The player reads local
files only. It can run offline and plays silently if audio is unavailable.

## Watch a voyage

```sh
target/tidewatch-player --demo
target/tidewatch-player --replay voyage.json
target/tidewatch-player --pack art.twap
target/tidewatch-player --replay voyage.json --pack art.twap
```

The demo sails Gull Haven. Replay validates all orders before opening SDL.
Both play to the last recorded turn and exit. Esc exits early. The player
accepts [Logbook](../logbook/README.md) and browser voyages (regular UTF-8
JSON files up to 4096 bytes) and TWAP packs (up to 324908 bytes).
The optional pack supplies both sprites and sound effects.

Append `--png` to a demo, replay or smoke run to write the last presented
456 × 312 frame to stdout instead of the summary. Its board uses Logbook's
animation clock of eight ticks per order. Use a new output path. The shell
truncates redirected files before the player starts.

## Offline checks

The smoke run injects SDL key presses and releases, including a branch and
swap in Salt Lock. It checks the final board and exits. The Python checks
need Python 3.9+ and Pillow. They compare the board with Logbook, change
the atlas, exercise replay and test invalid inputs and missing drivers.

```sh
blood check tidewatch_player
blood lint tidewatch_player
blood test tidewatch_player --engine native
blood test tidewatch_player --engine native --release --guard
blood build logbook.main --release -o target/logbook
env -u DISPLAY SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
  timeout 10 target/tidewatch-player --smoke --png > target/After.png
env -u DISPLAY python3 -B tidewatch-player/smoke.py target/tidewatch-player target/logbook
```
