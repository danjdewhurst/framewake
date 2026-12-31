# Tick-based sound effects

Use the [Night ferry sound check](../mix/README.md) to stream music,
mix dialogue and effects, move the listener or save a three-bus mix.

Use `sound.Cues` when a host can simulate several ticks before it produces
audio. Submit each effect with the tick that caused it. Render after all
events for the requested interval are known. At 60 Hz and 48 kHz, each
tick lasts `sound.FRAMES_PER_TICK` (800 stereo frames or 1600 samples).

This host advances ticks 40 through 43 before it renders one block.
The two effects start 2400 frames apart.

```blood
namespace demo

test "four ticks in one audio block" {
    let clips: Vec<Vec<i16>> = [[1200, -900], [600]]
    let effects = sound.Cues.new(clips, 2, 8, 40)
    let output = Vec.filled<i16>(6400, 0)
    assert effects.submit(40, 0, 256, -256)
    assert effects.submit(43, 1, 128, 256)
    assert effects.render(mut output) == .Some(0)
    assert output[0] == 1200 && output[1] == 0
    assert output[4800] == 0 && output[4801] == 300
}
```

- `Cues.new(clips, voices, capacity, tick)` borrows the mono clip bank
  and reserves voice slots and pending queue entries separately. The first
  frame starts at the given tick. Keep the bank alive and unchanged.
- `submit(tick, clip, gain, pan)` accepts equal or increasing ticks.
  Use a zero-based clip index, gain 0 to 256 and pan −256 to 256.
  It returns false without changing the queue for invalid controls, a
  missing or empty clip, a full queue, an earlier tick than the queue
  tail, or a tick whose first frame has already rendered.
- `render(mut output)` overwrites interleaved left and right samples.
  Blocks can split ticks. A cue starts only when its first frame is
  requested. Earlier submissions at the same tick get first choice of
  free voices. Active voices finish normally. Check `.Some(lost)` for
  the count of starts discarded in this block because all slots were
  busy or retired. Add the counts across blocks. No start is retried.
  An empty block returns `.Some(0)`. Odd sample counts and blocks that
  extend past the end of tick `std.u64.MAX` return `.None` and leave
  output and playback unchanged.
- `pending()` reports queued starts and voices with samples left to mix.
  It excludes output already written to the device.
- `reset(tick)` stops all voices, clears pending effects and returns to
  the start of that tick. It preserves storage and voice generations.
  Flush any audio already queued on the device separately when seeking.
