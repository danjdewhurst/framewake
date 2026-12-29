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

![The patrol warning at turn seven in Salt Lock](../docs/tidewatch-linux.png)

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
Blocked moves leave both voyages intact.

The Linux player stores [checkpoints](../docs/replay.md) at turns 0, 120,
240, 360 and 480. Undo restores the nearest one and replays at most 119
orders on a separate board. A checkpoint belongs to the exact starting
chart, including the original gates and lanterns. The voyage file still
contains only the district, orders and format version. Opening it validates
all orders, including the ones after the selected turn.

Each voyage reserves its board and undo buffers at startup. A branch
reuses the spare voyage's buffers when it belongs to the same district.
If there is no spare or it belongs to another district, the player
allocates a new set before replacing it.

The player runs offline. It ignores gameplay presses while unfocused or
while Ctrl, Alt or a GUI key is down. It continues silently if audio is
unavailable or queuing fails during play.

## Record a route and try another move

Use fresh output paths. A shell redirect truncates an existing file before
the player starts. Build Logbook once and generate the first solution.

```sh
blood build logbook.main --release -o target/logbook
voyages=$(mktemp -d)
target/logbook demo 0 > "$voyages/original.json"
target/tidewatch-player --resume "$voyages/original.json" 2 --record > "$voyages/trial.json"
```

The game opens just after the first pickup. **Turn 2/22** means the
recording has 20 more orders. Press Space to wait, then Esc to quit.

```sh
target/logbook compare "$voyages/original.json" "$voyages/trial.json"
target/tidewatch-player --resume "$voyages/trial.json" --png > "$voyages/trial.png"
```

The first difference is at turn 3. Open either recording in the browser's
**Logbook** or pass it to `--resume` to play from its end. You can supply a
turn from zero to the last recorded turn. The player validates the entire
voyage, including the redo orders, before opening a window.

To record from a fresh board, use `target/tidewatch-player --record` with
a new output path. On Esc or window close, `--record` writes the active
voyage to stdout. This includes the redo orders. The previous voyage and
the current cursor stay in memory only. Without `--record`, both routes
disappear on exit. If presentation fails during live recording, the player
tries to write the last valid voyage and returns a failure status.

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
456 × 312 frame to stdout. Cancelling playback before capture reports an
error. With `--resume`, the same flag captures the selected turn immediately
and exits. The board uses Logbook's animation clock of eight ticks per order.
Place `--pack PACK` before `--png` or `--record`. The pack stays separate
from the recorded orders.

## Offline checks

The smoke run injects SDL key presses and releases, including a branch and
swap in Salt Lock. It checks the final board and exits. The script uses
Python 3.9+ with the standard library. It builds a temporary helper with
Blood 0.0.25 to decode the player and Logbook PNGs, compare every RGBA
pixel on the board and repaint the top 24 rows of the atlas. It also
checks recording, resume, replay, invalid inputs and missing drivers.

```sh
blood check tidewatch_player
blood lint tidewatch_player
blood test tidewatch_player --engine native
blood test tidewatch_player --engine native --release --guard
blood build logbook.main --release -o target/logbook
env -u DISPLAY SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
  timeout 10 target/tidewatch-player --smoke --png > target/After.png
env -u DISPLAY python3 -I -S -B tidewatch-player/smoke.py target/tidewatch-player target/logbook
```
