# Generate movement and impact sounds

Build the clip bank once when loading a level. The [sound package](../sound/foley.blood)
generates signed 16-bit mono samples at 48 kHz without a device or file access.

```blood
namespace demo

test "jump then land on the pier" {
    let clips = [sound.jump(210, 4769), sound.impact(.Wood, 210, 4769)]
    let cues = sound.Cues.new(clips, 2, 2, 29)
    assert cues.submit(29, 0, 256, 0)
    assert cues.submit(49, 1, 256, 0)
    let output = Vec.filled<i16>((20 * sound.FRAMES_PER_TICK + 4096) * 2, 0)
    assert cues.render(mut output) == .Some(0) && !cues.pending()
}
```

- `sound.jump(force, seed)` sweeps up from 290 to 870 Hz over 6,144 frames.
- `sound.impact(material, force, seed)` lasts 4,096 frames. Choose
  `.Wood`, `.Stone`, `.Metal` or `.Glass` for different body tones and resonances.
- Force is a `u8`. Zero produces a full-length silent clip. Higher values
  increase the level and brighten the attack. Adjust playback volume separately
  with the gain on [Cues.submit](cues.md).
- The `u64` seed selects the filtered noise. Use several seeds to prepare
  variations. Choose the clip from recorded events in a fixed order.
  Drawing a random number each time a frame displays would change a replay.

[Crossing](../crossing/effects.blood) uses the settings above for each jump
and landing. The original splash and beacon have their own recipes.
Recordings preserve the game inputs and rules. They do not store audio.
Save a [WAV](crossing-tour.md#capture-a-frame-and-sound-effects) if you
need to keep a particular render across changes to the synthesizer.

Run `blood test sound --engine native` to check the envelope, body tones,
jump sweep, peak levels, repeatability and split-block playback.
These checks cannot tell you whether a sound suits the scene.
