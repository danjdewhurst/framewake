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

## Change the rule and keep the controls

If you edited `game/rule.blood`, [save a trial with the compiled
rule](RETRY.md#save-a-trial-using-the-compiled-rule). You can record
and inspect trials without Python.

On Linux, try a different movement rule from boundary 137. Use a
trusted project and rule. The rule runs with your permissions. From
a generated Firefly project, run

```sh
mkdir -p target
blood run retry.blood -- --save target/trial.json assist.blood.example
```

From the engine checkout, prefix the script and rule with `starter/`.
Use a new filename each time. The first change is at boundary 138.
With the same buttons, the original loses at 144 and the assisted
firefly is still flying. Your source files stay unchanged.

To compare both rules without saving, run
`blood run retry.blood -- game/rule.blood assist.blood.example`
in the generated project. The launcher prints one baseline and a
result for each valid rule.

See [Try a movement rule offline](RETRY.md) for your own recordings,
the macOS commands, multiple candidates and the limits of the check.

To check the saved trial against your own course, run
`blood run headless.main --release -- --show target/trial.json`.
Firefly replays every tick and checks the contacts before showing
the comparison. It uses the recorded moves after the fork, even if
you have since changed the rule.

## Explain a tick or find an event offline

Build the headless tool and create two recordings in a fresh directory.
The first contains 144 neutral inputs. The second follows the demo route.

```sh
mkdir -p target
blood build headless.main --release -o target/headless
target/headless --straight > target/straight.json
target/headless --demo > target/demo.json
target/headless --previous target/straight.json 144 thorn
target/headless --explain target/straight.json 143
target/headless --previous target/straight.json 143 pickup
target/headless --next target/demo.json 0 win
```

The first two queries return the same tick. The thorn starts at (74, 100)
and moves two pixels left. The firefly stays at (64, 104). Contact precedes
loss. The earlier pickup is at tick 54. The demo wins at tick 1199 with
12 lights.

- `--explain FILE TICK` reads one input and its effects, even on a quiet tick.
- `--previous FILE BOUNDARY FILTER` finds the last matching tick strictly
  before the boundary.
- `--next FILE BOUNDARY FILTER` finds the first match at or after the
  boundary. Continue from the returned `boundary` to skip that match.

Use `any`, `contact`, `light`, `thorn`, `pickup`, `loss` or `win`. Light and
thorn select contacts with those actors. Each query validates the entire
file, then reconstructs the evidence with the current game rules.

Each successful command prints one JSON object. A `ready` result includes
the input at `tick`, the firefly boxes `before` and `after`, its `requested`
motion after screen limits and its actual displacement (`resolved`).
Positions are top-left pixel coordinates. The resulting `boundary` is
`tick + 1`. It supplies the `score` and `status` (playing, lost or won).
The ordered `events` array includes every contact and response on that
tick. Each `target` gives the course index, starting actor box and requested
motion, even for a removed light. A win has a null target.

Boundaries range from zero through the number of inputs. Explaining the
final boundary or finding no match returns `{"result":"missing"}`.
An event buffer too small for the full tick returns `{"result":"overflow"}`
without partial evidence. The tool reserves the full course limit.
Invalid arguments, out-of-range boundaries and unreadable or invalid files
(including inputs after a loss) produce a diagnostic on stderr, no JSON
and exit code 1.

In JavaScript, the game returned by `createGame` in `web/engine.mjs`
has three equivalent queries. They read the active recording, including
the future after a rewind, and leave both flights at their current cursors.
They return the same report objects as the command line. Invalid filters
and boundaries throw `RangeError`.

```js
const loss = game.previousEvent(game.state().end, "loss")
if (loss.result === "ready") {
    const earlier = game.previousEvent(loss.tick, "pickup")
    const step = game.explain(loss.tick)
    const later = game.nextEvent(loss.boundary, "any")
    console.log(earlier, step, later)
}
```

To stop during play, replace one call to `game.step(up, down)` with
`game.stepWatching("thorn", up, down)`. Use `game.replayWatching("thorn")`
to follow the recording without adding inputs. The filter names are the
same as for search. An invalid filter throws before taking a step.

Both methods return `"advanced"` for an ordinary step or `"hit"` for a
match. Stop the current batch on a hit. Read the whole step with
`game.explain(game.state().tick - 1)`. A result of `"end"` means no
step was taken. On `"overflow"` the game advanced but the events did
not fit. Do not repeat the input.

`game.ticks(elapsedNanos)` takes the whole batch from the clock. If a
breakpoint stops the loop after step `i` (starting at zero), call
`game.deferTicks(count - i - 1)` once, where `count` was the batch size.
Resume the same flight with `game.ticks(0)` to collect pending work
without counting time spent paused. Call `game.resetClock()` after a
seek, swap, replacement or change between live play and replay.

## Isolate the controls that reproduce a loss

A long recording can hide the few inputs that matter. Build the headless
player and try this 151-tick example in a fresh project on Linux.

```sh
mkdir -p target
blood build headless.main --release -o target/headless
{
    printf '{"firefly":1,"inputs":"'
    printf 'UDB%.0s' $(seq 20)
    printf '%.0s.' $(seq 30)
    printf 'UUUUUU'
    printf 'B%.0s' $(seq 54)
    printf 'D"}\n'
} > target/noisy.json
target/headless --reduce-loss target/noisy.json target/small.json
target/headless --explain target/noisy.json 150
target/headless --explain target/small.json 150
```

The search leaves seven of the 121 active inputs. Both recordings hit thorn
4 on tick 150. Each cleared sample becomes `.` so later controls keep their
tick numbers. A press of both buttons counts as one active sample. Earlier
motion, other events and score can change. Use `--compare-all` to see where.

`--reduce-loss FILE NEW_FILE [BUDGET]` reads a regular two-field flight
ending in a thorn collision. Use a fresh output name. It saves a playable
flight without replacing an existing file, then prints one JSON line with
the tick, thorn index, active counts (`initial`, `remaining`), `attempts`
and `complete`. If printing fails, check the file before trying again.
The budget limits replay attempts (1 to 4096, default 4096), including
the original. A partial result still reproduces the loss. When complete,
clearing any one remaining sample changes the outcome. A different
combination might use fewer inputs.

From Blood, `Session.reduce_loss(budget)` works on the whole active flight.
It returns the thorn index and search result without moving the cursor or
replacing the spare flight. To test a fix, use the saved flight with
[`--flight` and your rule](RETRY.md).

## Share a browser game

With Blood 0.0.25, Clang and LLVM's `wasm-ld`, build one HTML file.
These commands run in a generated project. In the Framewake checkout,
use `starter/web/` in place of `web/` in all commands below.

```sh
mkdir -p target
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build firefly_web --target wasm32-unknown-unknown --emit cdylib --release -o target/firefly.wasm
blood run webexport.main -- firefly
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
Swap and save again to keep both. **Open** accepts the same flight JSON as
`target/play --resume`. A failed import keeps your flights. Restarting,
opening a valid flight or reloading the page clears both old slots.

### Compare a rule in the browser

Save a trial with [the compiled rule](RETRY.md#save-a-trial-using-the-compiled-rule),
[the Linux launcher](RETRY.md#try-one-rule-without-editing-your-project)
or [the Python launcher](RETRY.md#save-and-inspect-one-comparison).
In the browser game, choose **Open** and select the comparison
JSON. The game pauses and replays both runs separately. Neither flight slot
changes. A report that the game cannot reproduce is rejected.

The viewer selects the first changed boundary, or the fork if both runs
agree. In the example, tick 137 ends at boundary 138. The original stays
at Y 104 while the trial rises to Y 102. Select **End 144** to see the
thorn contact. Turn off **Close-up** to see the full frames.

Drag the slider or press ← and → to step. Use **[** and **]** to visit
the changed steps marked in gold. Grey marks show where only the original
has a step. **Escape** closes the viewer. The page never runs the rule
source and cannot tell which rule produced a file.

### Inspect a flight in the browser

Open **Events** with the pulse button or **E**. Choose **Any event**,
turn on **Auto-pause**, then close the panel and choose **Play**.
Leave the controls alone. The first stop shows tick 54 and its result
at boundary 55. Resume to reach the thorn at boundary 144.

The list shows contacts and responses in game order. For the first
contact, the two diagrams show a close-up at the start and projected
end of the sensor sweep. The mint box is the firefly. The other box
is a thorn or a light. Positions give the top-left corner in pixels.
The projection can include a light the game removed. Boxes can also
cross between the two pictures.

Use **Previous** and **Next**, or **[** and **]**, to visit matching
steps in the active recording. A jump selects the boundary after that
step. A missing match leaves the flight alone. Drag the timeline to
inspect a quiet step. Boundary zero has no previous step.

The filter affects navigation and automatic stops. It never hides part
of a tick. Close the panel with **E**, **Escape** or the close button
to reach all playback controls on a small screen. The dot on **Events**
means automatic stops are still on. They apply to play, replay and the
demo. Changing the filter or turning off automatic stops leaves both
recordings intact.

### Rebuild after a course change

After changing the course, rerun both build commands. The demo may no
longer finish. Update `game.demo` to fit your rules. The default output
can replace a previous marked build. Keep hand edits elsewhere. To write
a separate copy, pass a new filename as in `blood run webexport.main -- firefly target/dusk.html`.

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

### Stop on a gameplay event

Add `--break FILTER` after the flight selection and before `--boxes` or
`--record`. Use `any`, `contact`, `light`, `thorn`, `pickup`, `loss` or `win`,
as in the offline queries. Breakpoints require an interactive window.
They cannot be combined with `--smoke` or `--png`.

```sh
target/play --break any --record > target/flight.json
target/play --replay target/flight.json --break thorn --boxes
target/play --resume target/flight.json 90 --break loss
target/play --demo --break win
```

In the first command, fly straight. The pickup at tick 54 pauses play at
boundary 55. Press **P** to continue to the loss at tick 143, boundary 144.
Each stop writes one JSON line to stderr, identical to `--explain` for
that tick. **Escape** closes the player and leaves the recording on stdout.

The pause clears queued sound, including the triggering effect. Resume
keeps any unplayed ticks from that frame. If one or three ticks remain,
the Linux player adds a silent audio block before the first resumed tick
so the next slow frame has time to arrive.

While paused, press **[** or **]** to jump to the previous or next matching
boundary in the active recording. Each jump reports the selected tick and
keeps the game paused. A missing match leaves the cursor in place.
Demos and replays also wait at a final hit. Press **P** to let them close.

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

## Measure a flight

Use the release builds above. Keep the player focused at its initial
window size with audio on. Each command plays the same 20-second flight
four times. Allow about 90 seconds per command.

```sh
target/headless --demo > target/climb.json
target/play --benchmark target/climb.json
target/play --benchmark-normal target/climb.json
```

Both commands require all 1,200 demo inputs. The header identifies the
original file by SHA-256. The first flight warms up the player. Each of
the next three must match a headless game at all 1,201 boundaries, collect
12 lights and win. A missing tick, audio queue overflow, allocation or
buffer copy fails the run. Follow the exit status even if some flights pass.

If a completed flight discards queued audio, look for `First audio overflow`
on standard error. It gives the flight number (0 for warm-up), the boundary
at the end of the first affected batch and the number of ticks in that
batch. For example, `boundary=151 batch_ticks=3` means the player
pumped audio after ticks 148 through 150.

The next line, `Audio backlog`, gives the device queue in bytes and whether
the mixer already held an extra 3,200-byte block. `elapsed_ms` is the time
between player clock reads, including any wait. `debt_before` and
`debt_after` count whole ticks still owed before and after scheduling
that batch. A short frame that starts with debt can catch up several ticks.
Paced mode schedules one tick and carries no debt. This snapshot cannot
identify the cause of a stall or which samples reached the speakers.

`--benchmark` schedules one tick and one presentation per frame at
60 Hz. Late frames stay in the sample. The `work` line measures input
polling through return from presentation in nanoseconds. It excludes
pacing and reference checks. The nearest-rank p99 must stay at or below
16,670,000 ns. `over_budget` counts samples above this limit.
`missed_deadlines` counts presentations that returned after the next
scheduled start. `present_intervals` measures the 1,199 gaps between
returns. This includes pacing and checks. It cannot measure display scanout.
`max_boundary` identifies the first boundary with the longest time.

`--benchmark-normal` runs the normal scheduler. Read `ticks_per_present`
as pairs of batch size and presentation count. A slow frame can require
several ticks before the next draw. Both modes count Blood heap activity
and buffer copies on the main thread, including reference checks, from the
start of the flight through the last state check. The counters exclude
driver and audio device work, startup, final audio drain and reporting.

### Record the SDL setup

Add `--device` after the filename for either benchmark.

```sh
target/play --benchmark target/climb.json --device
target/play --benchmark-normal target/climb.json --device
```

Each completed flight adds one `device` line. Flight 0 is the warm-up.
Read the JSON after `data=`. The `start` sample precedes measurement.
The `end` sample follows the final audio drain. Check the SDL version,
video and audio drivers, renderer, window dimensions, output pixels,
display mode and reported refresh rate. An unknown value is `null`.
Check `keyboard_focus` for the game window in both samples. If it is
`false`, restore focus and repeat the run. If it is `null`, verify focus
separately. These observations do not affect the exit code. A focus loss
event still interrupts the benchmark.

A display can change between samples. `redraw_requests` counts expose
and size-change events, including during the drain. It does not count
presentations.

If either sample names a dummy video or audio driver, the line reports
`driver=dummy`. Other runs report `driver=unverified`. Even a dummy
display can report 60 Hz. Confirm the physical setup, visible frames
and audible playback separately. The benchmark exit code checks the
flight and its measured work.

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
node web/evidence_test.mjs
node web/parity.mjs target/play target/firefly.wasm
python3 web/play_test.py
```

The tests compare status, score and position at every boundary of four
flights, including an empty recording. They compare tick and event reports
with the native tool, including both sides of a branch. They also compare
nine frames and the three effects before mixing. Chrome runs offline and
checks touch, keyboard, replay, branching, rule comparisons and file recovery.
Pass the saved assist example as `python3 web/play_test.py target/trial.json`
to check the native output in Chrome. To check just
the WebAssembly session, run
`node web/test.mjs` after building the module.
