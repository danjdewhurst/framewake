# Recordings

A Crossing document stores a starting scene, one movement rule set and the raw buttons for every tick. A Framewake timeline stores an initial world and resolved velocity changes. Keep the document if you want to change a rule and try the same jump.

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

Coordinates measure pixels from the top left. Y increases downwards. `spawn` is the character's top left. `beacon` is a point on the destination surface. The character must stand over that point to finish. A fall ends when the character's top reaches `fall_y`. Playback stops at the first terminal result. Unused inputs remain in the document.

- Limit each UTF-8 file to 262,144 bytes, 128 solids and 36,000 inputs. The scene fits within 16,384 × 270 pixels. Spawn and beacon need support and clearance. Validation cannot establish whether a route is playable.
- Speed, gravity and jump speed accept integers from 1 to 64. Grace and buffering allow 0 to 120 extra ticks. The decoder rejects unknown versions. Extra JSON fields are ignored and disappear on export.
- `wake set` writes a validated replacement to standard output. Use a new output path. Redirecting onto the input file would truncate it before the command starts. To undo, discard the replacement.
- `wake inspect` reports the final outcome and the position at the selected boundary. `wake compare` checks the shared world interval until the first difference. It reports where comparison stopped, the full common interval and unmatched tails separately. It excludes controller state and scenery.
- Status 0 means the command succeeded. A reported divergence is a result. Status 1 means invalid arguments, input or simulation failure. Status 2 means output failed. Diagnostics go to standard error.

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
