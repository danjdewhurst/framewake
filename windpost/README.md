# Windpost

Deliver a letter across eight floating islands. Collect the six stamps on
the way. The first island is missing one tile. The recorded courier falls
before the jump button takes effect.

Use the [offline route workshop](web/README.md) to paint terrain, move
the jump earlier, tune movement or record a new ending in a browser. Save
both runs in one HTML file or exchange a complete `.fwpr` route with the
Linux player and command-line tool.

From the repository root, use Blood 0.0.25 and Clang. The game and the
comparison run offline without a display.

```sh
blood run post.main --release
```

On Linux with SDL2, [play Windpost](player/README.md) or start a replay
at a chosen boundary. Rewind a live run, press T to try a different jump
and press V to return to the original attempt.

At boundary 46 both runs still have support. During tick 46 the courier
moves right from X = 143 to X = 145. On the shorter ledge, the courier
also drops one pixel. Boundary 47 is the first different pose.

| Boundary | Original | Repaired |
| ---: | --- | --- |
| 47 | Y = 147, off the edge, three grace ticks | Y = 146, grounded |
| 52 | The jump press at tick 51 was too late | The courier jumped |
| 60 | Fell below the screen | Still in flight |
| 583 | No recorded pose | Delivered with six stamps |

The [comparison](game/compare.blood) checks the position, velocity,
ground, ceiling and wall contacts, jump, grace and buffer state, facing,
collected stamp locations and status. It checks every common boundary
and reports the first changed field, the last differing boundary and the
number of differing poses. Here 14 poses differ from boundary 47 through
60. A change to an unvisited tile can leave every pose unchanged. The
comparison reports what happened in play. It does not compare the
underlying map, rules or input bytes.

## Repair the route

Build the [command-line tool](headless/main.blood) once. Use a new
directory for the outputs. Redirection replaces an existing file before
the command starts. Never redirect onto an input file.

```sh
mkdir -p target
blood build post.main --release -o target/post
route=$(mktemp -d)
target/post generate 42 > "${route:?}/original.fwtm"
target/post demo > "${route:?}/route.keys"
target/post inspect "$route/original.fwtm" 47
target/post paint "$route/original.fwtm" 9 10 1 > "${route:?}/trial.fwtm"
target/post compare "$route/original.fwtm" "$route/trial.fwtm" "$route/route.keys"
target/post inspect "$route/trial.fwtm" 52 "$route/route.keys"
```

`paint` writes a new map to standard output. To undo it, use the original
file. To redo it, use the trial. Rejected commands print an error to
standard error and return a nonzero status. Discard the output after
any failure. The no-argument example also checks [undo and redo](../docs/tile-history.md)
in memory.

- `generate SEED` takes a decimal integer from 0 to 18446744073709551615.
  A seed fixes the map for this version of the generator. Save the map to
  keep it across changes to generation.
- `demo` writes 583 control samples. Both `inspect MAP BOUNDARY [INPUTS]` and
  `compare ORIGINAL TRIAL [INPUTS [TRIAL_INPUTS]]` default to these samples.
  Give `compare` one input file to use it on both maps, or one per map.
  `inspect` rejects boundaries after the run ends.
- `paint MAP X Y FRAME ...` uses zero-based cell coordinates. Frame 0 clears a
  cell. Frames 1 to 4 are solid grass, flowering grass, soil and rock.
  Frame 5 is a passable stamp. Pass up to 1,200 triples in one stroke.
  Each coordinate and frame must be valid. The final map must pass the
  game rules. A valid map need not have a solution.

## Try a longer jump window

Bundle the original terrain and recording with the default movement
rules. In the same shell, increase jump grace from three ticks to five.

```sh
target/post route "$route/original.fwtm" "$route/route.keys" > "${route:?}/fall.fwpr"
target/post tune "$route/fall.fwpr" grace 5 > "${route:?}/grace.fwpr"
target/post compare "$route/fall.fwpr" "$route/grace.fwpr"
target/post explain "$route/fall.fwpr" 51
target/post explain "$route/grace.fwpr" 51
target/post inspect "$route/grace.fwpr" 52
```

Only the grace setting changes. The grace counters first differ at
boundary 47. At tick 51 the original has no support. The press enters
the buffer. The trial has one grace tick left and jumps immediately.
The original stops at boundary 60 and the trial delivers all six stamps
at 583.

Use `explain MAP TICK [INPUTS]` or `explain ROUTE TICK` to see the input,
contacts, jump decision and resolved movement as JSON. Tick 59 explains
the fall. There is a pose to inspect at boundary 60, but no tick 60 to
explain on that run. See the [movement trace guide](../docs/movement.md).

The [route guide](route.md) shows how to change terrain or inputs in a
complete route. The Linux player accepts `--route FILE` and writes the
active route with `--save-route`. A `.fwpr` file contains one run. Keep
the original to undo a change.

To find which controls reproduce an expired press after a walk-off, use
[`post reduce-jump`](route.md#isolate-a-missed-jump). It writes a new route
and keeps every input after the press expires. Retest the full route
after fixing the jump.

## Change the controls

Keep the map unchanged. Move the first jump from tick 51 to tick 49 on a
copy of the recording. Tick 49 is the last tick of grace on this ledge.

```sh
target/post input "$route/route.keys" 51 2 49 6 > "${route:?}/early.keys"
target/post compare "$route/original.fwtm" "$route/original.fwtm" "$route/route.keys" "$route/early.keys"
target/post inspect "$route/original.fwtm" 50 "$route/early.keys"
```

The recordings first differ at boundary 50. Eleven poses differ through
boundary 60. The new recording delivers all six stamps at boundary 583.
`input INPUTS TICK MASK ...` changes up to 1,800 samples in order. The
last write to a tick wins. A tick must already exist in the file.

To [record a new ending](game/take.blood), supply held buttons from a
running boundary. The first 49 ticks stay intact. Hold Right and Jump for
three ticks. Release Jump and keep moving right for three more ticks.

```sh
printf '666222\n' > "${route:?}/held"
target/post take "$route/original.fwtm" 49 "$route/route.keys" "$route/held" > "${route:?}/take.keys"
target/post inspect "$route/original.fwtm" 55 "$route/take.keys"
```

`take MAP BOUNDARY INPUTS HELD` uses the same digit format for both files.
In `HELD`, add 4 while the jump button is down. The recorder starts with
all buttons up and writes one press per rising edge. The six samples
above become `622222`. The output ends at boundary 55. An empty held
file trims the recording to the chosen boundary. Extra held samples
after a terminal pose cause the command to fail.

The [workshop](game/workshop.blood) keeps the original map, rules,
inputs and poses. A paint stroke or a map import updates the trial and replays its
inputs. Undo and redo move through the map edits using the latest trial
recording and movement rules. Replacing either leaves the map history intact. The
history holds 8,192 cell writes. An import counts only changed cells.
A stroke with no net change preserves redo. If an edit is invalid or too
large, both runs and their history stay intact.

## Save a frame or sound

Continue in the same shell with the files from the repair. At boundary 58
the courier is still rising on the trial and falling on the original.

```sh
target/post frame "$route/original.fwtm" 58 > "${route:?}/fall.png"
target/post frame "$route/trial.fwtm" 58 "$route/route.keys" > "${route:?}/jump.png"
target/post sound 0 > "${route:?}/jump.wav"
target/post audio "$route/original.fwtm" > "${route:?}/fall.wav"
target/post audio "$route/trial.fwtm" "$route/route.keys" > "${route:?}/delivery.wav"
target/post audio "$route/grace.fwpr" > "${route:?}/grace.wav"
```

| Before the repair | After the repair |
| --- | --- |
| ![The original at boundary 58](../docs/windpost-fall.png) | ![The trial at boundary 58](../docs/windpost.png) |

`frame MAP BOUNDARY [INPUTS]` writes a 432 × 240 RGBA PNG. It follows
the courier and uses the same input and boundary rules as `inspect`.
The [renderer](scene/paint.blood) takes its camera, motion, pickups and
animation time from the chosen boundary. The display rate has no effect.
When a high jump carries the courier above the view, an arrow marks its
column and shows its Y coordinate. The terrain stays in place.

`sound INDEX` writes a mono 48 kHz, 16-bit PCM WAV. Choose 0 for a jump,
1 for a stamp, 2 for a fall, 3 for delivery or 4 for a tile edit. Blood
[generates the effects](scene/effects.blood) locally.

`audio MAP [INPUTS]` and `audio ROUTE` write a stereo 48 kHz, 16-bit PCM
WAV offline without SDL. A map defaults to the demo inputs. A route uses
its saved inputs and movement rules. Empty recordings are rejected.

Each played tick occupies 800 audio frames. Effects start at the first
frame of the tick that caused them and mix equally into both channels.
For example, the fall at boundary 60 starts at frame 47,200 (tick 59).
The export includes silent ticks and lets overlapping effects finish.
Unused inputs after a fall or delivery add no time.

## Change the courier and sound

In the offline workshop, choose [Open → Art & sound](web/README.md#preview-art-and-sound).
Preview the sheet and hear an effect before you apply them to both
routes. Choose **Save → Art & sound** for a pack you can use on Linux.

Keep the route from [Repair the route](#repair-the-route). Apply the
Dusk pack to the same jump. The cap turns plum and the effects get softer.
Omit `--assets` to go back to the original.

```sh
target/post pack > "${route:?}/day.wpap"
target/post pack dusk > "${route:?}/dusk.wpap"
target/post check-assets "$route/dusk.wpap"
target/post --assets "$route/dusk.wpap" frame "$route/trial.fwtm" 58 "$route/route.keys" > "${route:?}/dusk.png"
target/post --assets "$route/dusk.wpap" audio "$route/trial.fwtm" "$route/route.keys" > "${route:?}/dusk.wav"
```

| Before · Day | After · Dusk |
| --- | --- |
| ![Red scarf and teal cap](../docs/windpost-day.png) | ![Gold scarf and plum cap](../docs/windpost-dusk.png) |

Mix the Dusk sheet and jump with the four remaining daytime effects.
To use your own art and sound, edit the PNG and WAV before the last two
commands. Redirect each result to a **new** file. The shell truncates a
redirection target even if validation fails.

```sh
target/post atlas "$route/dusk.wpap" > "${route:?}/sheet.png"
target/post effect "$route/dusk.wpap" jump > "${route:?}/leap.wav"
target/post set-atlas "$route/day.wpap" "$route/sheet.png" > "${route:?}/plum.wpap"
target/post set-effect "$route/plum.wpap" jump "$route/leap.wav" > "${route:?}/mine.wpap"
```

Keep all ten 24 × 24 cells in one 240 × 24 RGB8 or RGBA8 PNG. Each
effect (`jump`, `stamp`, `fall`, `delivery`, `tile`) takes a mono 48 kHz
PCM16 WAV with a 16-byte `fmt ` chunk and one data chunk of 1 to 24,960
samples. Each source file can be at most 1 MiB.
See the [pack format and cell order](../docs/assets.md#windpost).

Use the result with the [Linux player](player/README.md#art-and-sound)
or [build an offline workshop](web/README.md#use-a-different-pack).
A route stores the simulation inputs separately. Send the pack with the
route to reproduce the same look and sound.

## Import Bloodsynth sound effects

Use a [Bloodsynth game export](https://github.com/LordEmonad/bloodsynth/blob/dee673e5ee1f8ddbce69034b3a476ea050fd155a/docs/Game.md)
as a bank of one-shot sounds. In Bloodsynth, choose **Game · 5.1** in
Cues or run `bloodsynth game export Cues.json Game`. Keep the export
folder intact. Copy it to your offline machine. Windpost needs neither
Bloodsynth nor a Mac to read the files.

Open `Game/Manifest.json` and find the `id` of each event you want.
For example, if two IDs are `leap` and `paper tap`, start with the
daytime pack from [Change the courier and sound](#change-the-courier-and-sound).

```sh
target/post import-bloodsynth "$route/day.wpap" Game jump leap stamp "paper tap" > "${route:?}/game.wpap"
target/post check-assets "$route/game.wpap"
target/post --assets "$route/game.wpap" audio "$route/trial.fwtm" "$route/route.keys" > "${route:?}/game.wav"
```

Each pair names a Windpost effect and a case-sensitive event ID. Assign
each effect at most once. The same emitter can fill several slots. The
importer preserves the sprite sheet and unselected effects. It emits no
pack if any mapping fails. Always redirect to a fresh file. To undo the
change, use the previous pack.

The importer reads the schema 1 event index and verifies each selected
emitter’s name, byte count, BLAKE3 digest, frame count and WAV format.
Use mono 48 kHz PCM16 emitters up to 24,960 samples (520 ms). Shorten
longer cues before export. This operation uses the rendered waveform
with gain and trimming already applied. Windpost plays its first sample
at the triggering tick. Scene offsets, contact markers, trajectories and
surround mixes stay in Bloodsynth. For a full package check, run
`bloodsynth game verify Game` on the authoring machine. Keep the original
credits with the project when using recorded sounds.

## File formats

Maps are [FWTM version 1](../docs/tile-archive.md) with 80 columns, 15 rows,
16 × 16 cells, origin (0, 0) and five frames. Each file is 3,636 bytes.
Frame numbers must agree with the collision flags above. Keep (3, 9)
and (76, 9) empty for the courier and mailbox. Keep the two cells directly
below them solid. There can be at most 32 stamps. The `inspect` mask numbers
them in row-major order starting at bit zero. Compare pickups by position
when edits move those bits. A pickup follows the same path as tile
collisions. The courier moves horizontally, then vertically. Its box
must overlap the stamp on at least one of those two segments. Touching
an edge leaves the stamp in place.

Each input file holds 0 to 1,800 ASCII digits, one per tick. An optional
final LF or CRLF is allowed. Add 1 for left, 2 for right and 4 for a jump
press. Opposing directions cancel. For example, `2262` means four ticks
moving right with a jump on the third tick. Keep unused inputs after a
fall. The same controls may carry the courier further on the next map.

The [simulation](game/run.blood) runs at 60 ticks per second. The body is
10 × 14 units. By default, speed is 2 units per tick. Jump speed is 9 and gravity is
1. You can jump for three ticks after losing support. A press during a
fall stays buffered for four more ticks. Landing at the mailbox delivers
the letter. Leaving the map completely at either side or below ends the
run. An unfinished run times out at 1,800 ticks.

## Verify

```sh
blood check windpost postscene post
blood lint windpost postscene post
blood test windpost postscene post --engine native
blood test windpost postscene post --engine native --release --guard
windpost/headless/smoke.sh target/post
```

The smoke test uses a POSIX shell, common Unix tools and GNU `timeout`
or `gtimeout`. It checks import, inspection, editing, comparison, PNG and
WAV output, invalid files and output errors where `/dev/full` is available.
