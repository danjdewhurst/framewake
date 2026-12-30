# Mote

Guide a spirit across a pond. Light all three lanterns in any order.
Each lantern lights when you come within eight pixels of its centre.

## Run the demo

Use Blood 0.0.25 and Clang. Run commands from the generated project root.
In a Framewake checkout, run them from the repository root and prefix the
source paths below with `minimal/`.

```sh
blood run demo.main --release
```

This needs no display or SDL. The demo follows a fixed route, saves the
state at tick 120 and replays the last four inputs in memory. It prints

```text
All lamps lit at tick 124. Replay from tick 120 matched the final state.
```

## Play

On Linux x86-64 with the SDL2 runtime and a display, run

```sh
blood run moteplay.main --release
```

Move with the arrow keys or WASD. Press R to restart or Escape to quit.
The game pauses when the window loses focus. To test the same route
through SDL without a display, run

```sh
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy blood run moteplay.main --release -- --smoke
```

## Keep a run across builds

Before you change the pond, save its 124 inputs and 125 observations.
Use a new filename for each run. Shell redirection replaces an existing file.

```sh
blood run demo.main --release -- --record > original.mote
blood run demo.main --release -- --compare original.mote
blood run demo.main --release -- --inspect original.mote 123
```

The first command writes a binary recording. The next two print JSON.
Boundary zero is the starting state. Input 123 takes the spirit from
boundary 123 to 124. The last boundary has no next input.
To keep your own flight on Linux, run

```sh
blood run moteplay.main --release -- --record > flight.mote
```

Quit with Escape or close the window to finish writing. Pressing R starts
a new recording. The file contains the last attempt only. You can play
past 36,000 ticks (ten minutes at 60 Hz), but you must restart to save a
complete run after that.

Opening a recording uses the current starting state and replays only the
recorded directions. It never rewrites your file. The comparison checks X,
Y and then the lit lantern bits at each shared boundary, including zero.
`count` counts changed boundaries. `first`, `field` and `last` locate the
first change, its first field and the last change. An early win can leave
extra original boundaries. These are unpaired. Inspecting one shows
`null` for the replay. A valid comparison exits successfully even when
`equal` is false.

New recordings use MOTR v2. They store the controls, observations and a
small set of rule settings. This build reads both versions. Keep the
original v1 file for use with Framewake 0.29.0 or earlier. Those players
cannot open v2 files.

In `--compare` and `--inspect`, the current build computes
`won` for both observations. The file must have the same pond dimensions
and lantern count. The loader checks length, checksum, order, ranges
and the first all-lit ending. Those checks
cannot establish which rules produced the original. Recordings cannot
start outside the pond or continue past the first all-lit boundary.
An incompatible edit stops export before writing any recording bytes.

In Blood, `Tape.record` refuses to append to a decoded flight. Use
`branch` or `replay` to obtain a new tape under the current settings.
`reset` discards the old flight and starts again at boundary zero.

## Check the settings

Before you replay a file, check which settings the other build saved.

```sh
blood run demo.main --release -- --rules original.mote
```

This command reads the recording without running its controls. Compare
`recorded` with `current`. Each lists speed in pixels per tick, the squared
lighting distance (`threshold_squared`) in pixels², the pond edge inset
in pixels and the lantern centres in order. An absent centre is `null`.
For a v1 recording, `recorded` and `equal` are both `null`.

The report describes the settings, including ones this flight never
tested. Moving a lantern can leave a short flight unchanged. Conversely,
custom movement code can alter a flight without changing these values.
Use `--compare` to test the observations. The recording contains no
source code or artwork. Loading it never changes this build's settings.

### Read the bytes

Both versions start with `MOTR`, then five little-endian u32 values for
version, width, height, lantern count and input count. Read the initial
observation, then one direction byte and one observation per input. Bits
0 through 3 mean left, right, up and down. The other bits must be zero.
An observation has three little-endian u16 values (tick, X, Y) followed
by a little-endian u64 mask. Bit zero is the first lantern.

After the last observation, v2 stores speed, squared lighting distance
and inset as little-endian signed i32 values. Each lantern then takes
nine bytes in index order. A presence byte of 1 precedes X and Y as
signed little-endian i32 values. An absent centre uses nine zero bytes.
Version 1 omits this entire section.

Both versions end with the little-endian CRC32 of all preceding bytes.
For the three-lantern pond, a flight of `N` inputs occupies `42 + 15N`
bytes in v1 and `81 + 15N` in v2. The 36,000-input limit applies to both.

## Compare two recordings

Use this when you have two files and want to know what changed in them.
Neither file needs its original build. To try it, keep `original.mote` from
above and fly left for one step after boundary 123.

```sh
blood run demo.main --release -- --retry original.mote 123 left > trial.mote
blood run demo.main --release -- --diff original.mote trial.mote
blood run demo.main --release -- --diff-at original.mote trial.mote 124
```

The two histories share boundaries 0 through 124. Their incoming controls
first differ at 124. The original moved right to (272, 48) and lit the
last lantern. The trial moved left to (268, 48) and left it dark.

`--diff` reads the stored data without running the game. To see what
this build would do with one recording, use `--compare` instead.

- `left_end` and `right_end` are the final boundary numbers.
  `shared_boundaries` includes boundary zero and `common_through`.
  `unmatched_left` and `unmatched_right` count any later boundaries.
- `input` compares the four directions that led **into** each shared
  boundary after zero. For example, `input.first` of 124 refers to
  the step from 123 to 124. Opposite directions can cancel in the
  game and still show up as different controls.
- `state` compares position and lit lanterns, including at boundary zero.
  `field` is the first changed field in order of X, Y and lantern bits.
  The comparison ignores settings. Neither format stores a win flag.
- Each section counts changed boundaries once. `first`, `last` and
  the two values at the first change are null when `count` is zero.
  A valid comparison exits successfully. `equal` requires matching
  lengths, observations and inputs.

In Blood, use `left.diff(right)` on two decoded tapes. In the browser
module, `game.diff(left, right)` takes two `Uint8Array` recordings and
returns the same report as the CLI. It leaves the active flight alone.

Use `--diff-at` for one boundary. Each side has a saved `state` (tick, X,
Y and lit bits) and the incoming `input`. At the start, both inputs and
`input_equal` are null. Beyond one flight's end that side and both
comparison flags are null. Beyond both ends the command fails. Check
`input_equal` and `state_equal` separately. A match here says nothing
about the rest of the recording.

Use `left.diff_at(right, boundary)` in Blood. In the browser module,
`game.openPair(left, right)` returns the summary and retains the decoded
tapes. Call `game.pairAt(boundary)` for the same result as `--diff-at`.
Copy the pixels returned by `game.pairPixels("left", boundary)` before
asking for the right side. Call `game.closePair()` when finished.

### Find where two paths meet again

Starting with `original.mote`, make two short flights. Use unused output
names. The spirit moves up then right in A, and right then up in B.

```sh
blood run demo.main --release -- --retry original.mote 0 up right up right > high.mote
blood run demo.main --release -- --retry original.mote 0 right up right up > low.mote
blood run demo.main --release -- --next-gap high.mote low.mote 0
blood run demo.main --release -- --next-gap high.mote low.mote 2
```

The first search finds a difference at 1 and a match at 2. The second
finds a difference at 3 and a match at 4. Each search starts at the
given shared boundary, inclusively. If it falls inside a gap, the
result includes the whole gap, even the part before the search.

- `position` compares X and Y. `state` also compares which lanterns are
  lit. Two paths can meet while their lanterns still differ. Use
  `--diff` or `--diff-at` to compare the controls.
- `first` and `last` are the inclusive bounds of the contiguous
  difference. `rejoin` is the next matching boundary. A null `rejoin`
  means the gap continues through `common_through`, the shorter flight's
  end. Anything beyond it is unknown.
- A null `position` or `state` means that comparison matches from
  `from` through `common_through`. The CLI and `game.pairGap(from)`
  reject a search outside the shared interval. Open the pair first.

In Blood, use `left.next_gap(right, from, true)` for positions and
`false` for positions with lanterns. Check that both tapes include
`from` first. This lower-level function returns `.None` both outside
the interval and when it finds no difference.

## Explain one step

Use the recording above. To see how the spirit reached boundary 124,
run

```sh
blood run demo.main --release -- --explain original.mote 124
```

The input here is the one **into** 124. It moved the spirit right from
(270, 48) to (272, 48). In contrast, `--inspect` shows the **next**
input, which is absent at the end of this recording.

- `original_before` and `original` give the recorded positions, ticks and
  lit bits. The recording has no win rule. Only `replay_before` and
  `replay` include this build's `won` result.
- `step.requested` and `step.clamped` are movement in pixels before and
  after the pond bounds. The lantern checks use zero-based IDs. A check
  with no `position` used the final replay position. An edited rule that
  checks a different point reports it explicitly.
- In the stock game the last lantern is at (280, 48). Its squared
  distance and squared limit are both 64. The test includes equality,
  so `lit_this_step` is true. The file cannot tell you which test an
  older build made.

Boundary zero has no previous states, input or step. Past an early replay
win, the original can still have a step. The replay and its checks are
`null`. The preceding replay state appears only if that boundary existed.
The command evaluates just the prefix to the requested boundary.

## Try a lantern move

A preview changes one lantern centre for one replay. It uses the current
start, movement and light rule. It leaves the source recording and game
code alone. Only a saved move persists as a new recording.

In the browser, choose **Runs → Rule settings**. Select a lantern. Enter
whole pixels in the pond (X 0–319, Y 0–179). When the file contains a
different, usable centre, **Use recorded** copies those coordinates into
the fields. Nothing moves until you choose **Preview move**.

- **A** replays the original controls with the current pond.
- **B** replays the same controls with the new centre. **Step through**
  draws the moved lantern only in B. Use **Save move** to download B.
- **Back** or Escape returns to the same boundary. Change a coordinate
  to repeat the experiment. **Save original** still gives the input file.

To run the same test offline with the [saved demo](#keep-a-run-across-builds),
use fresh output filenames. The first two commands write binary data.
The last two print JSON.

```sh
blood run demo.main --release -- --replay original.mote > current.mote
blood run demo.main --release -- --move-lamp original.mote 2 284 48 > moved.mote
blood run demo.main --release -- --diff current.mote moved.mote
blood run demo.main --release -- --explain-lamp original.mote 2 284 48 124
```

The command takes a zero-based lantern ID, X and Y. ID 2 is **Lantern 3**
in the browser. An absent lantern, unchanged centre or out-of-bounds
pixel fails before any recording bytes are written. Centres can overlap.

With the 124-input demo, both spirits reach (272, 48). Only A lights all
three lanterns. Moving the last lantern four pixels further right leaves
B outside the eight-pixel limit. The preview adds no inputs. For a longer
recording, B can use inputs beyond A's win. Each run stops at its own
first win or the end of the original controls.

**Step through** shows the check that led into the selected boundary.
At 124, A is eight pixels from lantern 3. Its squared distance is 64,
exactly the limit, so the lantern lights. B is twelve pixels away.
Its squared distance is 144, so the lantern stays dark. **Already lit**
means the lantern was on before this step. If your rule moves again
after checking the lantern, **Checked from** shows the position used.

`--explain-lamp` takes the original input file, the same move arguments
and a boundary. It returns a zero-based `id`, the `boundary` and one check
per side (`left` and `right`). Each check includes the centre, position,
squared distance, squared limit and the flags `lit_before` and
`lit_this_step`. Both checks are `null` at the start. A side that already
ended has no check at a later boundary. Asking past both ends fails.

In Blood, pass a validated `mote.LanternMove` to `Tape.move_lamp`. The
result is sealed. Its MOTR v2 settings include the new centre. Reopening
that file compares its saved observations with the current game. To keep
the new centre in the game, [edit the pond](#move-the-last-lantern).

## Change one input

Start with `original.mote` from [Keep a run across builds](#keep-a-run-across-builds).
Choose a fresh output name. The shell truncates the destination even if
the edit fails.

```sh
blood run demo.main --release -- --replace original.mote 120 up > turn.mote
blood run demo.main --release -- --diff original.mote turn.mote
```

Input 120 moves the spirit from boundary 120 to 121. This edit changes
right to up. In the stock demo, the controls differ only at 121. The
positions differ at 121 through 124 because the last three right inputs
still run. The edited flight ends with two lanterns lit.

With an older recording, `--diff` also reports differences caused by
changes to the game. To isolate your edit, open the original in this
build and choose **Save replay**. Give that replay to `--diff` as the
first file. Keep the original as the input to `--replace` so delayed
wins can use any remaining controls. In Blood, compare the tapes from
`original.replay()` and `original.replace_input(index, input)` after
checking that both returned `.Some`.

The index starts at zero. Use the same [directions as a retry](#retry-from-a-saved-boundary).
The game runs from today's spawn, changes one input and keeps the later
controls until the first win or the end of the file. Delaying a win can
bring previously unplayed controls back into use. An unchanged input,
a missing index or a win before the selected step produces an error and
no recording. To replace the whole ending, use `--retry`.

In the browser, open the recording in **Runs**, go to boundary 121 and
choose **Step details**. Under **Try instead**, choose **Up → Preview**.
A is the replay under today's rules. B changes input 120 under the same
rules. **Step through** opens the first difference. **Save edit** downloads
B as a new `.mote` file. **Back** or Escape returns to the log. Your live
flight and original recording stay intact.

The editor is available on replay steps, including a step that wins.
The starting position and unpaired tail have no replay step to change.
The JS method `game.replaceInput(index, mask)` returns independent recording
bytes. Combine left (1), right (2), up (4) and down (8). Zero means still.
An invalid mask or rejected edit throws `RangeError`.

## Retry from a saved boundary

Start with the demo recording from [Keep a run across builds](#keep-a-run-across-builds).
Use a new output path for each attempt. Shell redirection truncates an
existing file before the game can read it.

```sh
blood run demo.main --release -- --retry original.mote 123 still right > later.mote
blood run demo.main --release -- --inspect later.mote 124
```

The retry starts at the current spawn and plays the first 123 saved
inputs under the current rules. It replaces the rest of the flight with
one tick of waiting and one tick to the right. In the unchanged pond the
spirit lights the final lantern at 125. The original still wins at 124.

Give one word per new tick. Use `still`, `left`, `right`, `up`, `down`,
`up-left`, `up-right`, `down-left` or `down-right`. An invalid input,
an input after a win or a result longer than 36,000 ticks rejects the
whole retry. Errors go to stderr. No partial recording goes to stdout.

On Linux with SDL2, continue the same prefix with the keyboard.

```sh
blood run moteplay.main --release -- --resume original.mote 123 --record > played.mote
```

Play begins when the window opens. The previous buttons start released.
Close the window or press Escape to finish saving. Omit `--record` to
play without saving. Both commands need a boundary present in the file
where the current game can still advance and record another tick.

## Share a browser game

Add LLVM's `wasm-ld` to your build tools. From the generated
project root, run

```sh
mkdir -p target
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build moteweb --target wasm32-unknown-unknown --emit cdylib --release -o target/mote.wasm
blood run webexport.main -- mote
```

Open `target/mote.html` in a browser with WebAssembly. Send just that
file to a friend. It works offline without a server. To keep a copy under
a new name, run `blood run webexport.main -- mote first-pond.html` with an unused path.

Hold a lantern to guide the spirit to it. Drag to steer or use the arrow
keys, WASD or the touch pad. Press P or Escape to pause and R to restart.
Choose **Resume** after switching tabs. The browser supplies events and
elapsed time. The same Blood player as the desktop game advances the pond.

## Compare flights in the browser

1. Choose **Runs** to pause. **Save live** downloads the current attempt as
   a `.mote` file. You can save before reaching the last lantern.
2. Open another build of the pond. Choose **Runs → Open .mote** and
   select the recording. The original and replay appear side by side.
   A bad file leaves the last comparison and live run intact.
3. Use **First change** to return to the earliest difference. Step one
   boundary at a time with the arrows, drag the slider or type a boundary
   number. **Next** shows the directions for the following tick. When a
   replay wins early, the remaining original boundaries have no partner.
4. **Save original** keeps the recording as opened. **Save replay**
   downloads the result under this build. **Live** returns to the
   paused attempt. Close the log with the cross or Escape and choose
   **Resume** to keep playing.

Both views draw the current pond. For example, if you move a lantern,
the old and new images show its new location. The recorded position and
lantern bits on the left still belong to the original game. Files from
the browser work with `--compare`, `--diff`, `--diff-at`, `--next-gap`, `--inspect`, `--explain`,
`--replace`, `--replay`, `--move-lamp`, `--retry` and the SDL
player's `--resume` on the command line.

Expand **Rule settings** to see what the original saved alongside this
build's values. Changed rows appear in gold. **Not recorded** means the
old file has no settings. **Save original** preserves the file version
and bytes. **Save replay**, live trials and input edits use this build's
settings. [Preview a move](#try-a-lantern-move) to compare two runs
with one different centre.

Choose **Step details** to see the input into this boundary, the two
paths and the replay's lantern checks. Step or drag to follow the checks
as you move. **Lit now** marks a lantern that turned on in this step.
The table numbers lanterns from 1. The [JSON report](#explain-one-step)
numbers them from 0. Choose **Show views** to return to the pictures and
save either flight.

Choose **Compare file** and select a second recording. A is the
original on the left, or the paused live flight if you chose **Live**.
B is the file you just selected. This [comparison](#compare-two-recordings)
reads both histories as saved. Choose **Step through** to see both
recorded positions at the first change. Use the arrows or slider to
move through the two flights, or enter a boundary number. **In** shows
the controls that led into this boundary. The pictures use the current
pond. A missing view means that flight ended earlier.

The shortcuts jump to the first change in controls, the first change
in position or lanterns, or the first boundary with only one flight.
When the observations differ, choose **Split & rejoin** at any shared
boundary. Choose a split to jump to its start. **Meet at** goes to the
next matching position. If the lanterns make a difference, a separate
**Position + lights** row shows when the positions and lit lanterns match. Search
again there to find the next split. The search stops at the last
shared boundary.

**Show summary** returns to the report. **Back** or Escape returns to
the same boundary and view in the flight log. The second file never
replaces the first.

## Take control of a replay

1. Open **Runs**. Choose a boundary in the replay. In the unchanged demo,
   try 123, one tick before the final lantern lights. You can also use
   your current run to try an earlier move.
2. Choose **Take control**. The pond pauses at the selected boundary
   under this build's rules. Choose **Resume** and fly a different route.
   The trial includes every replayed input up to that point. It starts
   with no buttons held.
3. Choose **Trial** to pause. Choose **Compare** to check the trial
   against the original you started from, including its earlier inputs.
   **Save live** downloads the flight you left.
   **Save trial** downloads the new route. Close the panel and choose
   **Resume** to continue the trial.
4. **Discard trial** returns to your live flight. **Keep trial** replaces
   it with the new route. An imported comparison stays available either
   way. Choose **Runs → Live** to review the flight you kept.

Step back if the replay has won, has no observation at that boundary or
has reached 36,000 ticks. A trial that runs past the recording limit
cannot be saved or kept. You can still discard it. Finish the trial
before restarting or opening another file.

If the pond cannot draw a frame, the flight stops. Choose **Retry
drawing** to show the current flight again, then **Resume** to move.
You can still open **Trial** to save or discard the attempt.

The page keeps these flights in memory. Opening another file or choosing
**Live** replaces the comparison. Restarting replaces the live flight.
Save any recordings you want to keep before replacing them, closing the
page or reloading it.

## Check the browser build

Use Node.js 24 for these checks. The recording tests use `node:zlib`'s
`crc32`. Run `node web/parity.mjs` to compare the native demo with the
compiled WebAssembly. It checks every state and pixel through tick 124,
then checks a moved lantern's recording and last frame. To check the
original controls and build before editing,
run `node web/test.mjs` and `node web/build_test.mjs`. With Playwright for
Python and Google Chrome installed, `python3 web/play_test.py` also plays
the page with keyboard and touch input.

## Move the last lantern

Open `game/game.blood`. In `lamp`, change the last centre from
`x: 280, y: 48` to `x: 284, y: 48`. Run the demo again. It exits with
status 1 and no success message. At tick 124 the spirit is at (272, 48),
twelve pixels away. It moves two pixels right per tick.

If you saved the demo above, compare it with this build.

```sh
blood run demo.main --release -- --rules original.mote
blood run demo.main --release -- --compare original.mote
blood run demo.main --release -- --inspect original.mote 124
blood run demo.main --release -- --explain original.mote 124
```

The third centre changed from (280, 48) to (284, 48). Only boundary 124
differs in the observed flight. Both positions are (272, 48). The original
lit mask is 7 (all three lanterns). The replay has 3 (only the first two).
Check the replay's third lantern in the explanation. Its squared distance
is now 144 and the limit is still 64. That check left the lantern dark.

The changed pond can continue from the old win. Add two more inputs.

```sh
blood run demo.main --release -- --retry original.mote 124 right right > farther.mote
blood run demo.main --release -- --inspect farther.mote 126
```

Change `DEMO_TICKS` from `124` to `126` in the same file. Run

```sh
blood run demo.main --release
```

The last lantern now lights at tick 126. The new demo's replay matches.
Comparing `original.mote` still stops at 124 because it contains no more
inputs.
In `headless/main_tests.blood`, change the tick in the test name and
assertion from `124` to `126` and the expected X position from `272` to
`276`. Check the route at 30, 60 and 144 frames per second.

```sh
blood test --engine native -k demo.
```

If you built the browser game, repeat the build and run
`node web/parity.mjs` again. The comparison now includes tick 126.
Open `original.mote` in the new browser game to see the change at 124.
Run `node web/parity.mjs original.mote` to check the saved flight's
comparison report and selected boundaries against the native build too.
To undo the exercise, restore the original values in both files and
rebuild any copies you want to change back.

## Where to edit next

- `game/game.blood` defines movement, lamp positions and demo inputs.
- `scene/paint.blood` draws the pond from the current game state.
- `controls/player.blood` turns key events, pointer targets and time into ticks.
- `web/pond.mjs` connects the browser controls to the Blood player.
- `headless/main.blood` checks the final state without opening a window.

When changing the lamp count, update `LAMPS` and `lamp` together. The
browser reads the count from the game. The recording stores a 64-bit mask.
This game uses the next bit to compute a win, so keep 1–63 lanterns.
The supplied artwork fills 320 × 180 pixels. Larger ponds have a dark
margin. MOTR records positions up to 65,535 on each axis.

If you read `LampCheck.distance_squared` from Blood, use `i64` instead of
`i32`. A long distance can exceed a signed 32-bit integer. Convert
`threshold_squared` with `.to_i64()` before comparing. The recording
format and existing centre coordinates stay the same.

The generated project includes the engine and desktop dependencies in
`vendor/`. Their licence is in `vendor/LICENSE`.
