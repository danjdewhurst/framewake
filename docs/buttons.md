# Edit a recording

A `framewake.Buttons` value describes one simulation tick. Left and right
are held directions. Jump is a press for that tick. Two adjacent jump
presses are valid. If a device reports held buttons, use
[`Controls.sample` and `Controls.consume`](../engine/controller.blood)
to collect presses before you record them.

## Move a jump two ticks earlier

In [Windpost](../windpost/README.md), the courier leaves the first island at
boundary 47. The press at tick 51 is too late. This function replays the
same map with a press at tick 49 and leaves the original tape intact.

```blood
fn retry(map: framewake.TileMap) -> Option<windpost.Run> {
    let original = windpost.demo()
    let trial = framewake.edited_buttons(original, [
        framewake.ButtonEdit.Set { tick: 49, buttons: framewake.Buttons { right: true, jump: true } },
        framewake.ButtonEdit.Set { tick: 51, buttons: framewake.Buttons { right: true } }
    ], windpost.LIMIT)?
    windpost.Run.replay(map.fork(), trial)
}
```

On the seed 42 map the first different pose is at boundary 50. The
original falls at 60. The trial delivers the letter at 583. Keep all 583
inputs, even when the first run ends early. A repair can use the rest.

## Edit rules

- `ButtonEdit.Set` replaces one full sample. Setting tick `tape.len()`
  appends one sample. Larger indices would leave a gap and fail.
- `ButtonEdit.Truncate` keeps the ticks before the supplied boundary.
  Boundary zero clears the tape. A boundary past the end fails.
- `edited_buttons` applies each change in order to one private copy.
  A later change sees earlier appends and truncations. An invalid change
  rejects the whole batch. The input and every intermediate tape must fit
  the caller's tick limit. An empty batch returns a copy.
- `edit.apply(mut tape, limit)` changes a caller-owned vector directly.
  A failed operation leaves that vector unchanged. For several operations
  on a live recording, use `edited_buttons` and keep the previous run
  until replay succeeds.

These operations change only the recording. A game sets its own limit,
validates its level and decides which state to compare after replay.
Run edits outside the simulation loop. Copying a tape and appending to a
full vector can allocate.

## Exchange samples

`buttons.mask()` returns a byte. Left adds 1, right adds 2 and jump adds
4. Neutral is 0. The recording keeps both directions when both are held.
`framewake.Buttons.from_mask(value)` accepts a `u64` and rejects values
above 7. Pass the whole number so 256 cannot wrap to neutral.

[Crossing](recordings.md) stores masks as JSON numbers. Windpost stores
the ASCII digits `0` through `7`. The Windpost command and workshop replace
existing ticks only. This keeps a mistyped index from lengthening the route.

[Blood implementation](../engine/button_tape.blood) · [Boundary tests](../engine/button_tape_tests.blood)
