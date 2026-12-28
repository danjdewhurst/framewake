# Firefly

Fly through eleven gaps in the briars. Collect up to twelve golden lights.
A missed light costs a point. Flying into a thorn ends the run. A complete
flight takes 1,200 ticks at 60 Hz.

## Reproduce the first collision

Use Blood 0.0.25 and Clang. Run from the workspace root. The command-line
example needs no display or SDL.

```sh
blood run headless.main --release
```

Flying straight collects one light and hits the first lower thorn during
tick 143. The game stops at boundary 144. A boundary is the state before
the tick of the same number. The example rewinds to boundary 90, starts
climbing and follows a route that wins with all twelve lights. It saves
and replays the retry, then compares it with the original.

At boundary 91 the two Y positions are 104 and 102. Both flights were at
104 before the input at tick 90. Y increases downwards.

## Share a browser game

With Blood 0.0.25, LLVM's `wasm-ld` and Node.js, build one HTML file.
These commands run in a generated project. In the Framewake checkout,
use `starter/web/` in place of `web/` in all commands below.

```sh
mkdir -p target
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build firefly_web --target wasm32-unknown-unknown --emit cdylib --release -o target/firefly.wasm
node web/build.mjs
```

Open `target/firefly.html` locally. Share that file on its own. It contains
the compiled game, artwork, sounds, controls and licence notices. Playing
needs a WebAssembly browser. It works offline. Enable sound with the speaker
button. Choose **Play** and steer with **Up** and **Down** or the touch
buttons. **Watch demo** follows the supplied route.

Pause or finish a flight and drag the slider. **Watch** follows recorded
controls. **Fly** takes control at the selected tick. The first change
keeps the old flight in the other slot. Choose **Swap** to go back. With
both slots full, a changed input replaces the active flight's remaining
controls, even if you have swapped back to the original.
**Save** downloads the entire active flight including its recorded future.
Swap and save again to keep both. **Open** accepts the same JSON as
`target/play --resume`. A failed import keeps your flights. Restarting,
opening a valid file or reloading the page clears both old slots.

After changing the course, rerun both build commands. The demo may no
longer finish. Update `game.demo` to fit your rules. The default output
can replace a previous marked build. Keep hand edits elsewhere. To write
a separate copy, pass a new filename as in `node web/build.mjs target/dusk.html`.

## Play on Linux

Use Linux x86-64 and SDL2 2.0.18 or later in the 2.x series. The desktop
player loads SDL2 when it opens a window. An unavailable audio device
leaves the game playable in silence. Effects start on the tick that caused
them. Pausing, seeking, changing focus or branching clears pending sound.
After the last tick, a demo or replay holds the frame for at least 750 ms
and waits up to three seconds for audio to drain.

```sh
mkdir -p target
blood build play.main --release -o target/play
blood build headless.main --release -o target/headless
target/play --demo
target/play
```

| Key | Action |
| --- | --- |
| Up or W, Down or S | Climb or dive. Hold both to fly level. |
| P | Pause or continue. Press movement keys after resuming. |
| H | Toggle the current collision boxes. Wings and glows are decoration. |
| Left, Right | Pause and step back or follow one recorded input. |
| Z | Pause and rewind up to one second. |
| X | Swap the two flights and pause at the other cursor. |
| R | Restart and clear both flights. |
| Escape | Close the player. |

Try flying straight until the first collision. Press **H** and **Left**.
At boundary 143 the edges just touch. **Right** plays the collision again.
Press **Z**, then **Right** six times to reach 90. Press **P** and hold
**Up** for about a third of a second.

The first changed input keeps the old flight in the other slot. Its cyan
ghost shows where it was at the same boundary, through its last recorded
position. Matching positions share one sprite. Later changes replace the
active future and keep the other slot. Press **X** to check the original.
Losing focus suspends play and clears held keys.

## Save and inspect a flight

Use a fresh output path for each recording. Shell redirection truncates an
existing file before the player starts. Never redirect to the input file.

```sh
target/headless --demo > target/climb.json
target/headless --audio target/climb.json > target/climb.wav
target/play --record > target/first.json
target/headless --inspect target/first.json
target/headless --compare target/first.json target/climb.json
target/headless --compare-all target/first.json target/climb.json
target/play --resume target/climb.json 90 --record > target/second.json
target/play --replay target/second.json
```

- `--record` writes the entire active flight on exit, including the
  recorded future after a rewind. It omits the cursor, spare flight and
  display settings. If the display fails after a flight loads, the command
  still attempts to write it and exits with an error.
- `--resume FILE [TICK]` opens a paused flight at the selected boundary
  or its end. Use **P** to take control. `--demo` and `--replay FILE`
  play automatically and close at the end. They accept pause, boxes and
  quit, and ignore steering and edits.
- `--audio FILE` writes the whole flight's sound effects to standard output
  as a stereo 48 kHz, signed 16-bit PCM WAV. It runs offline without SDL.
  Each tick occupies 800 audio frames, including silent ticks. A pickup,
  thorn impact or win starts on the first frame of the tick that caused it.
  For example, the straight flight hits the thorn at tick 143, so the impact
  starts at frame 114,400. Effects play to the end even if the recording
  stops sooner. Empty and invalid flights produce no WAV.
- `--inspect FILE [TICK]` validates the complete recording before reading a
  boundary. `--compare A B` reports the first difference or the shared
  interval checked. It compares status, score and actor slots in order,
  including presence, kind, position and size. It ignores hidden engine
  state. Different inputs can produce identical visible states.
- `--compare-all A B` checks the same fields from boundary zero through
  the end of the shorter flight, even if the flights differ and later
  agree again. It reports the first and last differing boundaries and
  counts each differing boundary once. It lists extra boundaries in
  either flight as unmatched. Both commands leave the recordings intact.

For example, compare a straight flight that ends at 144 with the demo.
They differ at 54 boundaries, from 91 through 144. The demo has 1,056
more boundaries with no straight flight to compare against.

Use `--png` instead of `--record` to write a 384 × 216 still. This works
without a display. For an automated window test, `--smoke` uses the SDL
event queue and stops on the retry at tick 120.

```sh
target/play --resume target/climb.json 90 --boxes --png > target/paused.png
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy target/play --smoke --png > target/retry.png
```

## Restore a flight in memory

Save the game just before the first light. Step once to collect it, then
restore the saved game and try the same input again. Add this test to
the `game` package.

```blood
test "retry the first pickup" {
    let .Some(g) = Game.new() else { assert false; return }
    for _ in 0u64..54 { assert g.step(Input {}) }
    let saved = g.checkpoint()
    assert g.step(Input {}) && g.score() == 1
    let .Some(other) = saved.resume() else { assert false; return }
    assert other.step(Input {}) && g.same(other)
    assert g.restore(saved) && g.score() == 0 && g.actor(1) is .Some
    assert g.step(Input {}) && g.same(other)
}
```

A [checkpoint](game/checkpoint.blood) keeps the world, sensors, actor
handles, score and outcome for this build. Restore checks the state before
replacing the running game. A rejected restore leaves it unchanged.
The saved game remains available for another attempt. Keep the inputs
separately to replay a flight after closing the program.

## Change the game

Open [game.blood](game/game.blood). In `Game.new`, each course row gives
the tick when the light passes the firefly, its centre height and half the
height of the opening. Change the second row from `(150, 68, 32)` to
`(150, 68, 48)`. Fly straight again and check which thorn stops you.
Restore the original row before running the supplied tests.

[Session](game/session.blood) replays the buttons against the current game
rules. A file such as `{"firefly":1,"inputs":".UDB"}` records level, up,
down and both. Files must be UTF-8, at most 65,536 bytes and playable to
the end. They contain no course data or rule version. Keep a copy of the
source with a recording to reproduce it after a rule change.

Each flight reserves eleven in-memory checkpoints, from tick 0 to 1,200
in steps of 120. The session reserves a second game for seeks and swaps.
It validates the last checkpoint at or before the target and plays up to
119 inputs in that game. From the checkpoint through the target it checks
the firefly's position against the recorded ghost. Before replacing a
recorded input, the session checks the checkpoints it will keep and
reconstructs the fork from the nearest one. It compares that game with
the live game. A swap checks both the return path to the current
cursor and the destination. Earlier intervals are not replayed. If a
check fails, both flights and their cursors stay where they were.
Loading a file rebuilds the checkpoints from its inputs.

In Blood, call `session.swap()` to return to the other flight. After a
successful swap, `session.discard_spare()` drops the flight you just left
and frees that slot for the next edit. Both calls return false if there
is no other flight.

[Painting](scene/paint.blood) reads the game without advancing it.
[Controls](play/controls.blood) translate SDL key events into tick inputs.
[The command line](headless/main.blood) uses the same game and session.

```sh
blood check
blood lint
blood test --engine native
blood test --engine native --release --guard
```

## Check the browser build

Build the browser game and both native programs above first. Use Node.js
22 or later. The last check uses Python, Playwright and installed Chrome.

```sh
node web/build_test.mjs
node web/test.mjs target/headless target/firefly.wasm --native-sound
node web/parity.mjs target/play target/firefly.wasm
python3 web/play_test.py
```

The tests compare status, score and position at every boundary of three
sample flights. They also compare nine frames and the three effects before
mixing. Chrome runs offline and checks touch, keyboard, replay, branching
and file recovery. To check just the WebAssembly session, run
`node web/test.mjs` after building the module.
