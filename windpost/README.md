# Windpost

Deliver a letter across eight floating islands. Collect the six stamps on
the way. The first island is missing one tile. The recorded courier falls
before the jump button takes effect.

From the repository root, use Blood 0.0.25 and Clang. The game and the
comparison run offline without a display.

```sh
blood run post.main --release
```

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
60. The map and the input file are separate. A change to an unvisited
tile can leave every pose unchanged.

## Repair the route

Build the [command-line tool](headless/main.blood) once. Use a new
directory for the outputs. Redirection replaces an existing file before
the command starts. Never redirect onto an input file.

```sh
mkdir -p target
blood build post.main --release -o target/post
route=$(mktemp -d)
target/post generate 42 > "$route/original.fwtm"
target/post demo > "$route/route.keys"
target/post inspect "$route/original.fwtm" 47
target/post paint "$route/original.fwtm" 9 10 1 > "$route/trial.fwtm"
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
  `compare ORIGINAL TRIAL [INPUTS]` use these samples when you omit the last
  argument. `inspect` rejects boundaries after the run ends.
- `paint MAP X Y FRAME` uses zero-based cell coordinates. Frame 0 clears a
  cell. Frames 1 to 4 are solid grass, flowering grass, soil and rock.
  Frame 5 is a passable stamp. A valid map need not have a solution.

## Save a frame or sound

Continue in the same shell with the files from the repair. At boundary 58
the courier is still rising on the trial and falling on the original.

```sh
target/post frame "$route/original.fwtm" 58 > "$route/fall.png"
target/post frame "$route/trial.fwtm" 58 "$route/route.keys" > "$route/jump.png"
target/post sound 0 > "$route/jump.wav"
```

| Before the repair | After the repair |
| --- | --- |
| ![The original at boundary 58](../docs/windpost-fall.png) | ![The trial at boundary 58](../docs/windpost.png) |

`frame MAP BOUNDARY [INPUTS]` writes a 432 × 240 RGBA PNG. It follows
the courier and uses the same input and boundary rules as `inspect`.
The [renderer](scene/paint.blood) takes its camera, motion, pickups and
animation time from the chosen boundary. The display rate has no effect.

`sound INDEX` writes a mono 48 kHz, 16-bit PCM WAV. Choose 0 for a jump,
1 for a stamp, 2 for a fall, 3 for delivery or 4 for a tile edit. Blood
[generates the effects](scene/effects.blood) locally.

## File formats

Maps are [FWTM version 1](../docs/tile-archive.md) with 80 columns, 15 rows,
16 × 16 cells, origin (0, 0) and five frames. Each file is 3,636 bytes.
Frame numbers must agree with the collision flags above. Keep (3, 9)
and (76, 9) empty for the courier and mailbox. Keep the two cells directly
below them solid. There can be at most 32 stamps. The `inspect` mask numbers
them in row-major order starting at bit zero. Compare pickups by position
when edits move those bits.

Each input file holds 0 to 1,800 ASCII digits, one per tick. An optional
final LF or CRLF is allowed. Add 1 for left, 2 for right and 4 for a jump
press. Opposing directions cancel. For example, `2262` means four ticks
moving right with a jump on the third tick. Keep unused inputs after a
fall. The same controls may carry the courier further on the next map.

The [simulation](game/run.blood) runs at 60 ticks per second. The body is
10 × 14 units. Speed is 2 units per tick. Jump speed is 9 and gravity is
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
