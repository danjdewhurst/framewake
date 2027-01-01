# Framewake for Linux

Start in this folder on Linux x86-64 with glibc 2.34 or later. The four
graphical players also need SDL2 (2.0.18 or later in the 2.x series).
All programs run offline. The command-line tools work without
a display or SDL.

## Create your own game

Choose a fresh directory name under an existing, trusted parent.
Run one of the following commands.

```sh
./framewake new ../my-game
./framewake new ../my-platformer --template windpost
./framewake new ../my-pond --template minimal
./framewake new ../my-depot --template blank
./framewake new ../my-sled --template studio
```

The first command creates Firefly. The second creates Windpost with the
terrain and recording workshop. The third creates Mote, a small game about
lighting lanterns. Each game includes rules, tests, a guide and engine packages.
The fourth command creates a blank project with local engine packages,
recording and inspection tools, a clock test and a guide. Add your own
Blood files to `../my-depot/game`.
The fifth command creates Sled. Its guide shows how to open your own game
in a local Framewake Studio build, keep a failure as a test and share one
offline page.
The generator refuses existing paths. If a
write fails, inspect the partial directory and use a fresh name.

To build and change your copy, install Blood 0.0.25 and Clang. From inside
`../my-game`, run `blood run headless.main --release`. For Windpost, run
`blood run post.main --release` inside `../my-platformer`. For Mote, run
`blood run demo.main --release` inside `../my-pond`. To steer the spirit
with the arrow keys, run `blood run moteplay.main --release`. Open the new
`README.md` to try changing the game. The programs in the download already
work without a compiler.

To keep a Mote run before changing the game, use a fresh file in
`../my-pond`. Run `blood run demo.main --release -- --record > original.mote`.
After an edit, run `blood run demo.main --release -- --rules original.mote`
to compare saved settings with this build without playing the route.
New recordings use MOTR v2. Earlier v1 files still open. Their recorded
settings are unknown. Use the new player to open v2 files.

To preview a rule change, use fresh filenames. From the generated pond,
run `blood run demo.main --release -- --replay original.mote > current.mote`.
Then run `blood run demo.main --release -- --move-lamp original.mote 2 284 48 > moved.mote`.
Compare with `blood run demo.main --release -- --diff current.mote moved.mote`.
Lantern ID 2 is the third lantern. It stays dark at boundary 124 in the
moved flight. The game and the original file are unchanged.

To try a different finish with the stock game, run
`blood run demo.main --release -- --retry original.mote 123 left > trial.mote`.
Use a fresh filename for the trial. To compare the two saved flights, run
`blood run demo.main --release -- --diff original.mote trial.mote`.
The report compares the recorded controls and observations separately.
A changed button can leave the position and lit lanterns unchanged.
To inspect one boundary, run
`blood run demo.main --release -- --diff-at original.mote trial.mote 124`.
The report shows each recorded position, the lit lanterns and the
controls leading into that boundary. It marks missing values as null.
A boundary beyond both recordings fails.
To find the next stretch where the paths differ, run
`blood run demo.main --release -- --next-gap original.mote trial.mote 0`.
This checks positions and positions with lanterns separately. A null
`rejoin` means the difference lasts through the last shared boundary.
To replace a single input and play the remaining controls, choose a fresh
output path. Run
`blood run demo.main --release -- --replace original.mote 120 up > turn.mote`.
Input 120 leads into boundary 121. Compare the two files with
`blood run demo.main --release -- --diff original.mote turn.mote`.
After editing the game, run
`blood run demo.main --release -- --compare original.mote` to test the new rules.
The generated guide explains how to save a flight with the SDL player
and inspect the first changed boundary.

To share Firefly or Windpost as one offline web page, install LLVM's `wasm-ld`. Follow the browser build instructions in the new project's
`README.md`. Share `target/firefly.html` or `target/windpost.html`.

Open the separate `mote.html` download in a WebAssembly browser to play
offline. To share a changed copy, install the same browser build tools
and run these commands inside `../my-pond`.

```sh
mkdir -p target
blood build moteweb --target wasm32-unknown-unknown --emit cdylib --release -o target/mote.wasm
blood run webexport.main -- mote
```

Share `target/mote.html` on its own.

## Retry a missed jump

The supplied `fall.fwmr` records a 20-tick run. Inspect the fall, then
give the jumper one tick of grace. Choose a new filename for the trial.

```sh
./motion --inspect fall.fwmr
./motion --retry fall.fwmr grace 1 trial.fwmr
./motion --compare fall.fwmr trial.fwmr
./motion --compare-jumps fall.fwmr trial.fwmr
./motion --inspect fall.fwmr 12
./motion --inspect trial.fwmr 12
./motion --inspect trial.fwmr
```

`--compare` covers both runs through boundary 20. The first
difference is `grace` at boundary 12. All nine boundaries from 12 through
20 differ. Without a boundary, `--inspect` shows the final state. The
original falls to y = 55. The trial lands at y = 10.

`--compare-jumps` checks the 20 shared ticks. Only tick 12 differs.
The trial accepts a new press. This command shows the jump sources
reconstructed by the current build when verifying both recordings.

To recreate the original, run `./motion --record fresh.fwmr`. Both
`--record` and `--retry` refuse to overwrite an existing file.
Keep `fall.fwmr` to try another change. Crossing uses a separate
recording called `fall.json`.

## Inspect the fall in a browser

Open the separate `motion.html` download in an offline browser with
WebAssembly and local workers. It includes the same `fall.fwmr` as this
archive. Choose **Go to tick 12** in the jump summary. Select **Original**
and **Trial** to compare the decisions at the same boundary. Step forward
to see the effect of the extra tick of grace.

Choose **Open recording** for a file from your game. **Compare** checks
a second run. **Save** downloads the selected runner as a new FWMR file.
See [Inspect a jump offline](../docs/movement.md#inspect-a-jump-offline)
for the controls and the meaning of the path markers.

## Explore ledges in the browser

For a one-pixel landing experiment, open the separate `ledges.html`
download. It works offline. Switch between 12 px and 13 px at boundary
12. Choose **Inspect movement** to compare the landing and the next
jump. **Save map** keeps B’s collision grid. **Save JSON** keeps both
runs. Use **Open JSON** to check a report. Choose **Jump rules** to
give B a longer jump window on the same ledge. Choose **Restore file**
to return to the report you opened. The [movement guide](../docs/movement.md)
includes an early press and a late one.

To keep just one runner from a downloaded comparison, use its JSON
filename in place of `jump.json`. Choose new output paths.

```sh
./motion --from-lab jump.json A left.fwmr
./motion --from-lab jump.json B right.fwmr
./motion --compare left.fwmr right.fwmr
./motion --inspect right.fwmr 12
```

Both files include the terrain, controls and rules for that runner.
The JSON file stays intact. Keep it to reopen both runners in Ledge lab.

To reuse the map, read the [terrain file format](../docs/tile-archive.md).
The [tile map guide](../docs/tiles.md) explains collision. Use
[tile history](../docs/tile-history.md) to undo a brush stroke. To add art,
choose a [sprite sheet](../docs/sheets.md) and [draw the grid](../docs/draw-tiles.md).

## Firefly

Run `./firefly-player`. Steer with Up and Down or W and S. Fly through
eleven openings and collect up to twelve lights. Use P to pause or resume,
H to show the collision boxes and Escape to quit.

To measure a flight, keep the window focused with audio on.
Both commands warm up once, then verify
three flights against a headless game. Allow about 90 seconds each.

```sh
./firefly-player --benchmark climb.json
./firefly-player --benchmark-normal climb.json
```

The first command checks the 16.67 ms p99 budget for work from input
polling through presentation. Read `present_intervals` separately. These
gaps include the wait for the next frame and the headless checks. They
cannot measure display scanout. The second command counts ticks per
presentation with the normal scheduler. Use the return code to check
the whole run.

If a completed flight discards audio, standard error reports the first
affected batch. Use `boundary` for the simulation state at that pump and
`batch_ticks` for the number of ticks since the previous pump.
A later passing flight does not cancel a failure.

For the SDL setup, append `--device` after `climb.json` in either
benchmark command. Read the JSON after `data=` for each flight,
including warm-up (0). It records the active drivers, window, renderer
and display before measurement and after the final audio drain.
Check `keyboard_focus` at both ends. If it is `false`, focus the game
window and repeat the run. If it is `null`, check focus separately.
Unknown values are `null`. A dummy driver can report 60 Hz.
`driver=unverified` means you still need to check the hardware.
`redraw_requests` counts exposure and size changes during that flight.

Try the two included flights. One hits a thorn and the other flies through.

```sh
./firefly --compare glide.json climb.json
./firefly --compare-all glide.json climb.json
./firefly-player --resume glide.json 143 --boxes
```

At tick 90 the second flight climbs. The first position change appears
at boundary 91. The flights differ at 54 boundaries through 144, when
the first flight ends. The second has 1,056 more boundaries to inspect.

The screen matches `thorn.png`. The edges just touch at boundary 143.
Press Right to see the collision. Press Z to rewind one second, then
Right six times to reach boundary 90. Press P, then hold Up for about
a third of a second. The cyan ghost tracks the original until it ends.
Press X to swap flights. Use Left and Right to inspect single ticks.
R restarts and clears both runs.

**Find which controls matter.** Turn every idle tick in the losing flight
into a press of both buttons. Then ask Firefly to clear any controls it
can remove while keeping the collision with the same thorn on the same tick.

```sh
flight=$(mktemp -d)
tr . B < glide.json > "${flight:?}/both.json"
./firefly --reduce-loss "$flight/both.json" "$flight/reduced.json"
./firefly --explain "$flight/reduced.json" 143
```

Both buttons cancel each other. The report goes from 144 active ticks to
zero. The firefly still hits thorn 4 at tick 143. Try your own losing
flight with a fresh output name. The path and score can change.

**Try a movement rule.** The separate downloads `firefly.html` and
`firefly-assist.json` work without a compiler. Open the HTML file, choose
**Open** and select the JSON file. Both runs use the same buttons. The
trial first rises at boundary 138. At boundary 144 the original hits
a thorn. The trial is still flying when the recording ends.

You can check the same comparison in the terminal. Save
`firefly-assist.json` beside this guide and run

```sh
./firefly --show firefly-assist.json
```

Look for `after.position.y 104 -> 102` and seven differing boundaries.
Firefly replays both runs against its compiled course and verifies the
contacts and summary. Use a regular file up to 8 MiB. The command
rejects symbolic links. It needs no Python or compiler. It cannot tell
which rule produced the recorded moves.

To save a comparison with the compiled rule, use a fresh output name.

```sh
./firefly --record-retry glide.json 137 equal.json &&
    ./firefly --show equal.json
```

The stock rule leaves movement unchanged. Expect two losses at boundary
144 and zero differing boundaries. The flight must be a regular file
up to 65,536 bytes with an input at the fork. A save requires hard links
within the destination directory. The command refuses to replace a file
or link. To use your own rule, edit `game/rule.blood` in a generated
project and rebuild its headless executable. See the project's `RETRY.md`.

To reproduce the assist without editing your project, use Blood 0.0.25
and Clang in the generated Firefly project. Choose a new output name.
Use only trusted projects and rules. The build and the rule run with
your permissions.

```sh
mkdir -p target
blood run retry.blood -- --save target/trial.json assist.blood.example
```

Compare several trusted rules without saving a trial. The launcher
reports a failed rule and continues with the next.

```sh
blood run retry.blood -- game/rule.blood assist.blood.example
```

See `RETRY.md` for other recordings and the Python comparison tool.

**Find the collision offline.** Tick 143 takes the flight from boundary
143 to 144. The first two commands give the same JSON report.

```sh
./firefly --explain glide.json 143
./firefly --previous glide.json 144 thorn
./firefly --next glide.json 0 pickup
./firefly --next climb.json 0 win
```

At tick 143 the `events` list shows `contact` with the thorn followed by
`loss`. The thorn starts at x = 74. Its `target.motion` projects it to
x = 72. Read the contact event to see what the game detected during the
sweep. A projected box can miss a crossing or show a light already collected.
The firefly's `after` box and `resolved` motion show its actual movement.

`--previous` searches ticks strictly before the given boundary. `--next`
starts at that boundary. Use the returned `boundary` to continue forward.
The pickup is at tick 54 and the win is at tick 1199. Each query checks
the whole flight, including inputs after the requested tick. A valid
search with no match or `--explain glide.json 144` returns
`{"result":"missing"}`. Invalid flights, filters or boundaries beyond the
end give an error on stderr and no JSON.

**Pause on events in Linux.** Use the same filters for searches and
`--break`. Choose `any`, `contact`, `light`, `thorn`, `pickup`, `loss` or
`win`. The `light` and `thorn` filters select contacts with those actors.

```sh
./firefly-player --replay glide.json --break any --boxes
```

The replay pauses after the pickup at boundary 55. Press **]** to jump
to the loss at 144 and **[** to return to 55. Both keys skip the current
stop and stay paused. With no matching event the cursor stays put.
Press P to play through to the loss, then P again to let the replay close.
Each stop prints the tick's full `--explain` report to stderr. Put
`--break FILTER` after the flight selection and before `--boxes` or `--record`.
`--break` needs a window and cannot be used with `--png` or `--smoke`.

**Record a retry.** Use a fresh path. The shell overwrites an existing
output file before the game starts. Never redirect to the input file.
The first command starts paused at boundary 90. Press P and steer to
change the flight. Press Escape to write the full active flight to stdout,
including any recorded inputs after the cursor. The file omits the cursor
and the other flight. Keep stderr separate so reports stay out of the file.
If the window fails after loading, the player still tries to save the
flight and exits with an error.

```sh
./firefly-player --resume glide.json 90 --break any --record > retry.json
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
./post compare-jumps original.fwpr grace.fwpr
./post explain original.fwpr 46
./post explain original.fwpr 51
./post explain grace.fwpr 51
```

Add `--png` to either player command and redirect the output to a new file
for a still without a display. The jump comparison finds one difference
in the 60 shared ticks. In each `explain` report, read `support` and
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

**Isolate the miss.** In the separate `windpost.html` download, pause
Trial at tick 51. Choose **Inputs → Isolate missed jump**. The search
clears eight inputs through tick 55. Use **Swap inputs** to restore them.

Try the same search on the packaged route in the terminal.

```sh
miss=$(mktemp -d)
./post reduce-jump original.fwpr 51 > "${miss:?}/reduced.fwpr"
./post jump "$miss/reduced.fwpr" 51
```

The courier still walks off at tick 46. Tick 50 is the first unsupported
tick. The jump at tick 51 expires at tick 55. Later controls keep their
tick numbers, but the rest of the delivery can change.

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

### Try the Dusk pack

In the separate Windpost HTML download, choose **Open → Art & sound**.
Try **Dusk** or choose **Open pack** and select `dusk.wpap`. Choose
**Apply to both** to use the pack on both routes. To bring your own
changes back to Linux, choose **Save → Art & sound**. Use that file
in place of `dusk.wpap` below.

Run the same jump with a plum cap and quieter sound effects. Omit
`--assets` to restore the original art and sound. A route and a pack
are separate files. The same pack applies to both sides of a comparison.

```sh
./windpost-player --assets dusk.wpap --route grace.fwpr --at 52
./framewake assets windpost check dusk.wpap
art=$(mktemp -d) || exit 1
./post --assets dusk.wpap frame grace.fwpr 52 > "${art:?}/jump.png"
./post --assets dusk.wpap audio grace.fwpr > "${art:?}/delivery.wav"
./framewake assets windpost pack > "${art:?}/day.wpap"
./framewake assets windpost atlas dusk.wpap > "${art:?}/sheet.png"
./framewake assets windpost effect dusk.wpap jump > "${art:?}/leap.wav"
./framewake assets windpost set-atlas "$art/day.wpap" "$art/sheet.png" > "${art:?}/plum.wpap"
./framewake assets windpost set-effect "$art/plum.wpap" jump "$art/leap.wav" > "${art:?}/mine.wpap"
./windpost-player --assets "$art/mine.wpap" --route grace.fwpr
```

The last pack uses the Dusk sheet and jump with four daytime effects.
Keep the ten 24 × 24 cells in a single 240 × 24 RGB8 or RGBA8 PNG.
Use mono 48 kHz PCM16 WAV files with a 16-byte `fmt ` chunk and
one data chunk of 1 to 24,960 samples. Limit each
file to 1 MiB. Write each pack to a fresh path. The shell clears an
existing output file before `post` checks the inputs.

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
./wake compare-jumps fall.json harbour.json
```

The courier walks off at tick 27. At boundary 28 the positions still
match. Only the second courier has jump grace left. Compare `support`
and `jump` at tick 29 to see why only the second jump succeeds.

`compare` finds the first world change at boundary 30 in the Y position.
`compare-all` includes the controller. It finds the change in grace at 28
and counts 12 differences across all 40 shared boundaries. The first
run ends at 39. The remaining 302 boundaries belong to the second run.

`compare-jumps` finds the first different jump at tick 29. It distinguishes
a fresh press (`press`), an earlier press (`buffer`) and no accepted jump
(`none`). It checks all shared ticks, including the tick that ends play.

Open `jump.fw.json` in the separate Framewake Studio download to see the two
runs at boundary 38. Choose **Grace differs** to visit boundary 28.

See [Compare game recordings](../docs/compare.md) for the fields each game checks.
[Movement](../docs/movement.md) explains the jump. [Recordings](../docs/recordings.md)
and [Edits](../docs/edits.md) describe the file formats. Their build instructions
refer to the source tree. Here, use `./wake` and the supplied `harbour.json`.

## Investigate Studio game projects

Use `./wake studio` for Mote and Crossing recordings from **Game projects**.
Try a different direction on the tick when Lantern 2 would light.

```sh
out=$(mktemp -d)
./wake studio help
./wake studio record mote "$out/pond.fwrn"
./wake studio inspect "$out/pond.fwrn" 71
./wake studio explain "$out/pond.fwrn" 71
cat > "$out/turn.json" <<'JSON'
{"version":1,"target":{"game":1,"build":1,"schema":2,"content":1},
 "boundary":71,"change":{"Input":{"mask":1}}}
JSON
./wake studio edit "$out/pond.fwrn" "$out/turn.json" "$out/turn.fwtrial"
./wake studio compare "$out/turn.fwtrial"
./wake studio export "$out/turn.fwtrial" 72 "$out/lantern"
./wake studio record crossing "$out/harbour.fwrn"
./wake studio explain "$out/harbour.fwrn" 29
```

Open `turn.fwtrial` in Studio. Under **Compare runs**, choose **Explain
tick 71**. Lantern 2 lights at boundary 72 in Original and at 74 in
Trial. **Export evidence** downloads a JSON report at the selected
boundary. Keep the `.fwtrial` for replay. The CLI export also saves the
recordings and frames. Output paths must be new. Each version 1 reply
has `ok`, `code`, `message` and `data`. Exit 0 means success, including a
comparison with differences. Exit 1 means a refused request or input.
Exit 2 means an output failure. Discard incomplete output.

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
./logbook explain gull-haven.json 1
./logbook inspect gull-haven.json 2
./tidewatch-player --resume gull-haven.json 2
```

Turns start at zero. Turn 1 is the second order, from boundary 1 to 2.
In the JSON report, `N` moves the skiff from (3, 8) to (3, 7).
`Pickup` records the first lantern, then `Patrol` shows the patrol moving
from (2, 1) to (2, 2) without a capture. Use `inspect` for the resulting
board at boundary 2. Logbook validates the whole voyage, including later
orders. A bad voyage or a missing order (try turn 22) gives a diagnostic
on stderr, no JSON and exit status 1.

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
./framewake assets tidewatch check default.twap
./framewake assets tidewatch set-effect default.twap 5 paddle.wav > trial.twap
./tidewatch-player --pack trial.twap
```

To change a sprite, edit a copy of `tidewatch.png`. Keep its dimensions
and use 8-bit RGB or RGBA without interlacing. Run
`./framewake assets tidewatch set-atlas trial.twap edited.png > new-art.twap`. You can open
the pack in the offline browser game under **Logbook → Art & sound**.

## Experimental 3D

### Try a 3D jump in Skyhook

Run the same 360 planned controls with a change to the jump rule,
then a change to the lift. Neither command writes files.

```sh
./skyhook
./skyhook --shift-lift 261 5 266
```

The original rider steps off lift 11 on input 261. The jump press
on 265 comes one tick too late. The first command tries one extra
tick of jump grace. The second keeps the rule and moves the lift
five centimetres along X before input 261. The rider steps off one
tick later and docks at 351. Inspect the launch at boundary 266.

Try `./skyhook --shift-lift 261 3 262`. The lift moves, but the rider's
flight stays the same. A shift of five centimetres on input 262 would
overlap the rider. The game rejects that edit. It discards every trial.

To edit Skyhook, choose a fresh directory and run
`./framewake new ../my-lift --template skyhook`. Run `blood run skyhookcli.main --release` inside `../my-lift`.
The generated guide shows how to change the starting lift and test the
new level with the same controls.

### Check an experimental 3D asset

Use `./framewake assets glb check SOURCE.glb` with an export from Framewake's
experimental static Blender profile. Give each node a stable integer
`fw_id` and mark one independent axis-aligned box with `collision` set
to true. The importer accepts GLB files up to 524,288 bytes.
Run `./framewake assets glb build SOURCE.glb OUTPUT.pack` to write FWA1 to a
separate file and print the JSON report. A successful build replaces an
existing regular output file. Keep the original pack if you want to compare.

For repeated exports, use `./framewake assets glb reimport SOURCE.glb OUTPUT.pack`.
Use a private directory with one writer. The command
reuses a conversion when both file digests match its receipt. A changed
pack keeps the previous bytes at the reported `backup` path. Reimport the
earlier source to undo. Keep only receipts from your own trusted builds.
