# Recordings

For a player resuming a game, use [player saves](../saves/README.md). They keep progress independently of the recording formats below.

A Crossing document stores a starting scene, one movement rule set and the raw buttons for every tick. A Framewake timeline stores an initial world and resolved velocity changes. Keep the document if you want to change a rule and try the same jump.

## Tile movement recording version 1

Use `.fwmr` for one controller starting at rest on a static tile map.
A [movement recording](movement.md#keep-a-tile-movement-recording)
stores the inputs that reached the simulation and the poses that came
out. Boundary 0 is the spawn. Input `i` takes pose `i` to pose `i+1`.
A recording with no inputs still has one pose.

Each integer occupies the stated number of bytes, least significant
byte first. Signed values use two’s complement. There is no padding.

| Byte offset | Contents |
| --- | --- |
| 0 | Four ASCII bytes `FWMR` |
| 4 | Version 1, u32 |
| 8 | Map length M in bytes, u32 |
| 12 | Tick count N, u32 |
| 16 | Starting X and Y, two i32 values |
| 24 | Body width and height, two i32 values |
| 32 | Speed, gravity and jump speed, three i32 values |
| 44 | Extra grace and buffer ticks, two u32 values |
| 52 | M bytes of [tile map data](tile-archive.md), including the FWTM header |
| 52 + M | N input bytes in tick order |
| 52 + M + N | N + 1 poses in boundary order, 25 bytes each |

Each input byte combines Left (1), Right (2) and a jump press (4).
Keep both direction bits when the player presses both. A pose starts
with position X, position Y, velocity X and velocity Y as i32 values.
Two u32 counters follow for remaining grace and a pending jump.
The last byte combines ground contact (1), ceiling contact (2), wall
contact (4) and a jump on the preceding tick (8). All unused bits
must be zero.

The file length must equal `52 + M + N + 25 × (N + 1)`. Reject any file
larger than `framewake.MOVEMENT_RECORDING_LIMIT` (1,132,721 bytes).
Use `std.sys.Fs.read_regular_bounded` or check for end of input after the
last allowed byte. Passing only a prefix to the verifier can hide trailing
data.
A map holds at most 65,536 cells and a run holds up to 36,000 ticks.
Apply the [movement rules](movement.md) recorded in the header and
check every field of every pose, including the first and last.
The first changed field follows the [pose comparison order](movement.md#compare-two-runs-on-a-tile-map).

A match means this build reproduces the recorded poses with the
supplied inputs, terrain and settings. It does not prove who created
the file. A different set of inputs can produce identical poses.
The file excludes timing between ticks, other actors, game events,
assets and host resources. The current build computes the decision
traces when it replays the inputs.

## Crossing JSON version 1

Use `wake demo` to generate a complete route. A small valid document looks like this.

```json
{
  "version": 1,
  "spawn": {"x": 8, "y": 184},
  "size": {"x": 12, "y": 16},
  "beacon": {"x": 60, "y": 200},
  "fall_y": 260,
  "solids": [{"x": 0, "y": 200, "width": 100, "height": 20}],
  "rules": {"speed": 3, "gravity": 1, "jump_speed": 10, "grace": 3, "buffer": 3},
  "inputs": [2, 2, 6, 2, 2, 0]
}
```

Each number in `inputs` combines the bits for one tick. Left is 1, right is 2 and a jump press is 4. Zero means no input. Opposite directions cancel. A held jump key produces one press. Input 0 advances boundary 0 to boundary 1.

Coordinates measure pixels from the top left. Y increases downwards. `spawn` is the character's top left. `beacon` is a point on the destination surface. The character must stand over that point at the end of a tick to finish. Boundary 0 is always playable, even when the character spawns over the beacon. A fall ends when the character's top reaches `fall_y`. Playback stops at the first terminal result. Unused inputs remain in the document.

Limit each UTF-8 file to 262,144 bytes, 128 solids and 36,000 inputs.

### Editing the course

Use integer pixels. All ranges below include both endpoints.

- For the character at spawn and each solid, set the top left to X from 0 to 16,383 and Y from 0 to 260. Width and height must be positive. Keep X + width at or below 16,384 and Y + height at or below 270. Character width (`size.x`) cannot exceed 480.
- Set `beacon.x` from 0 to 16,383 and `beacon.y` from `size.y` to 260.
- Set `fall_y` from 1 to 270. Both `spawn.y` and `beacon.y - size.y` must be strictly less than `fall_y`.
- At spawn, the character must clear all solids and rest on at least one solid for at least one pixel of its width. Solids may overlap each other.
- At the beacon, validation checks only the one-pixel column at `beacon.x`. A solid must support it at `beacon.y`, with `size.y` clear pixels directly above. The full character may still lack room to stand there. Validation cannot establish whether a route is playable.

### Rules and commands

- Speed, gravity and jump speed accept integers from 1 to 64. Grace and buffering allow 0 to 120 extra ticks. The decoder rejects unknown versions. Extra JSON fields are ignored and disappear on export.
- `wake set` writes a validated replacement to standard output. Use a new output path. Redirecting onto the input file would truncate it before the command starts. To undo, discard the replacement.
- `wake inspect` reports the final outcome and the position at the selected boundary. `wake compare` checks the shared world interval until the first difference. It reports where comparison stopped, the full common interval and unmatched tails separately. It excludes controller state and scenery.
- Status 0 means the command succeeded. A reported divergence is a result. Status 1 means invalid arguments, input or simulation failure. Status 2 means output failed. Diagnostics go to standard error.

Run `tools/smoke.sh target/wake` on a Unix host with `timeout` or `gtimeout` to test redirected files and exit codes. The script checks failed writes when `/dev/full` is available.

### Compare every recorded state

Use `wake compare-all A B`, `engine.compareAll(left, right)` in JavaScript or
`a.compare_all(b)` on two Crossing runs in Blood. The CLI and JavaScript
replay both documents first. The Blood method reads existing samples.

```sh
target/wake demo > target/harbour.json
target/wake set target/harbour.json grace 0 > target/fall.json
target/wake compare-all target/fall.json target/harbour.json
```

```json
{
  "first": 0, "common_through": 39, "compared_through": 39,
  "first_difference": {"boundary": 28, "field": "SampleField.Grace", "slot": null},
  "last_difference": 39, "different_boundaries": 12,
  "unmatched_a": 0, "unmatched_b": 302
}
```

The courier loses support at boundary 28. Only the successful run retains
jump grace. The first world difference appears at boundary 30 in
`Field.PositionY`, as reported by `wake compare` and `engine.compare`.
The fall ends play at 39. Only the successful run has boundaries 40 to 341.

The scan includes spawn and ends at the earlier final boundary. Even two
empty input lists compare boundary zero. Each differing boundary counts
once, including differences after the runs agree again. On a shared match,
`first_difference` and `last_difference` are null and `different_boundaries`
is zero. Check both unmatched counts before claiming the runs match in full.
Unused inputs after a fall or arrival add no boundaries.

If several fields differ together, the first wins in this order under
`SampleField` — `PositionX`, `PositionY`, `VelocityX`, `VelocityY`, `Grounded`,
`Ceiling`, `Wall`, `Jumped`, `Grace`, `Pending` (buffered jump) and `Outcome`.
The slot is null because the sample describes the courier. The scan excludes
buttons, level geometry, rules, rendering and anything outside the sample.
For example, pressing left and right together can match standing idle.

### Find the first different jump

```sh
target/wake compare-jumps target/fall.json target/harbour.json
```

```json
{
  "compared_ticks": 39,
  "first_difference": {"tick": 29, "a": "none", "b": "press"},
  "last_difference": 29, "different_ticks": 1,
  "unmatched_a": 0, "unmatched_b": 302
}
```

Both recordings press jump at tick 29. Only the second accepts the
press. Use `wake explain` on each side at that tick to check support.
`none` means no jump started. A new press (`press`) takes priority over
an earlier queued press (`buffer`). Two runs can have identical positions
and controller states but start the jump from different presses.

The scan checks ticks 0 through 38, including the fall. It ignores unused
input. The trial has 302 more ticks of play. A match gives null for both
differences and zero for `different_ticks`. If `compared_ticks` is zero,
there were no shared decisions to check. Use `compare-all` for state.

### Export sound effects

Run `wake audio SCENE` offline. Redirect standard output to a new WAV file.

```sh
target/wake demo > target/harbour.json
target/wake set target/harbour.json grace 0 > target/fall.json
target/wake audio target/harbour.json > target/harbour.wav
target/wake audio target/fall.json > target/fall.wav
```

The WAV contains 48 kHz signed 16-bit PCM with interleaved left and right samples. A jump, landing, splash or beacon on tick `t` starts at stereo frame `800 * t`. Overlapping effects use the demonstration's mixer and clipping rules.

Stepping down to a lower pier in one tick plays the landing sound once.
An arrival or fall takes priority. Replaying an older recording can add
this sound without changing the recorded inputs or the resulting positions.

Only played ticks count. The fall above plays 39 ticks and skips 302 unused inputs. Each export includes another 24,000 frames (half a second) so the final effect can finish. Empty inputs produce half a second of silence.

The command validates the recording and runs the simulation before writing any bytes. It streams the WAV one tick at a time. Discard an incomplete file if the write fails.

### Explain a movement tick

Use `wake explain SCENE TICK` to read one played tick as JSON. Compare the same press with and without grace.

```sh
target/wake demo > target/harbour.json
target/wake set target/harbour.json grace 0 > target/fall.json
target/wake explain target/harbour.json 27
target/wake explain target/harbour.json 29
target/wake explain target/fall.json 29
```

On tick 27 the character walks off the pier. On tick 29 both recordings have input 6 (right and jump). In the harbour recording, two grace ticks remain. The controller accepts the press and moves up 10 pixels. With grace set to zero, the character moves down 3 pixels and the press stays buffered for 3 ticks.

- `tick` selects the raw `input` mask. `before` and `after` give the boundary number, position (`x`, `y`), contact flags (`grounded`, `wall`, `ceiling`) and remaining `grace` and `buffer` ticks.
- `support` is `ground`, `grace` or `unsupported` at the start of the tick. `jump` identifies the accepted source (`press` or `buffer`) or `none` if no jump fired. A fresh press takes priority.
- `requested` and `resolved` give the X and Y displacement in pixels before and after collision handling. `walked_off` means ground contact ended without a jump. `outcome` is the result at the new boundary, using the same names as `inspect`.
- `landed` means the tick ended on the ground after starting in the air or moving down. A positive gravity request against a flat floor resolves to zero and does not count.

Contacts describe the pose at each boundary. A wall can be on either side. For example, tick 27 ends beside the pier with `wall` true even though the character moved the full requested distance.

The command replays the document with its own rules and leaves it unchanged. The tick that ends play is valid. The last boundary has no outgoing tick, even when unused inputs remain. For example, `wake explain target/fall.json 38` reports `Outcome.Fell`. Tick 39 fails with status 1 and empty standard output.

The [movement trace guide](movement.md) shows how to inspect a controller in Blood and verify the same report for solids or tiles.

## Framewake timeline version 1

Call `Timeline.serialize()` outside the tick loop. Restore with `Timeline.deserialize(bytes, limits)`. A successful decode returns a new timeline. A rejected decode returns `None` and leaves the live timeline intact. Switch only after checking the result. Keep the old timeline to undo a switch.

Set `ArchiveLimits` for the byte length, reserved world and input capacities, and number of ticks to replay. The optional `entity_steps` limit bounds live population times elapsed ticks. Choose limits that fit the host before opening files. A small file can describe a large reservation or a long interval.

The [codec](../engine/archive.blood) specifies the little-endian layout. It records the origin, slot generations, vacancy order, pending clock time and the entire velocity log, including future inputs. A load replays the processed prefix to reconstruct the live world and schedule cursor. A file with a valid structure can still describe a different simulation. The format contains no authenticity check or original per-tick observations.

`wake archive-info` accepts the smaller Crossing use case of one entity, 36,000 changes, 36,000 replay ticks and 1,200,000 bytes. No platform geometry, controller, device resources or callbacks enter the engine archive.

## Custom character sizes

The default 12 × 16 body uses a running courier. Other dimensions draw a box drone with the exact collision bounds. In the example below, the body is 32 × 20 at (48, 180). The floor begins at Y = 200.

| Before | After |
| --- | --- |
| ![The standard courier floats above the pier](resize-before.png) | ![The custom body stands on the pier](resize-after.png) |
