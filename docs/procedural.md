# Generate a wingbeat and a chirp

Build the [moth example](../author/procedural.blood) with Blood 0.0.25
and Clang from the repository root. It runs offline without a display,
audio device or source assets. Each command writes one binary file to
standard output. Use a fresh directory to keep earlier exports.

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
printf '%s\n' "$out"
blood build author.procedural.main --release -o "$out/procedural"
"$out/procedural" sheet 0 > "$out/moth.png"
"$out/procedural" sound 0 > "$out/chirp.wav"
"$out/procedural" preview 0 > "$out/poses.png"
```

The 144 × 24 transparent PNG contains six 24 × 24 frames. The 48 kHz
mono WAV contains 9,600 samples, or 200 ms. The enlarged preview shows
the six poses across each row. With seed 0, the rows use seeds 0, 1
and 2. Try `sheet 1` for the turquoise moth. Edit `palette` to change
its colours, `paint_wings` to change its silhouette or `chirp` to
change the pitch sweep. The example accepts unsigned 64-bit seeds.

## Make a sprite sheet

[Sheet.generate](../draw/generate.blood) calls your painter once per
frame in [sheet order](sheets.md). It clears a reusable local buffer to
transparent black before each call. The view clips drawing at the cell
edges. Write straight RGBA8 pixels with red in the low byte. Return
`false` to discard the entire atlas. A failed callback cannot undo
changes you make to other state.

```blood
let sheet = draw.Sheet { width: 32, height: 8, frame_width: 8, frame_height: 8 }
let .Some(atlas) = sheet.generate(42) { frame, rng, view, pixels =>
    let star = draw.Rect { x: 2+frame.to_i32(), y: 3, width: 2, height: 2 }
    let blue = (rng.next() % 128).to_u8()
    view.fill(mut pixels, star, draw.rgba(255, 220, blue, 255))
} else { return false }
let anim = draw.Animation { first: 0, count: 4, ticks_per_frame: 3, looping: true }
return screen.animation(mut output, atlas, sheet, anim, elapsed, at, false)
```

Here `screen` is the destination view, `output` its pixel slice, `at` the
sprite's world position and `elapsed` the number of ticks since the
animation started. Build the atlas once, then reuse it each frame.
Dimensions must form a complete grid of at most 16,777,216 pixels.
Construction also needs one frame of scratch space.

A local [Random](random.md) stream supplies one seed per frame. Drawing
additional random details in one frame leaves every other frame's stream
unchanged. Choose shared traits such as colour outside the callback.
Keep this stream separate from game logic.

## Synthesize an effect

[Sound synthesis](../sound/synth.blood) produces a ready-to-mix signed
16-bit mono clip. The oscillator follows two parabolic half-cycles and
uses integer phase. Pitch changes linearly in whole hertz. Attack and
release specify the number of sample intervals before full volume and
after the sustain. Both endpoints are silent.

```blood
let tone = sound.Tone {
    samples: 9600, start_hz: 440, end_hz: 1320
    attack: 240, release: 9359, peak: 8192, noise: 6
}
let .Some(clip) = tone.synthesize(42) else { return false }
let bank = [move clip]
let mixer = sound.Mixer.new(bank, 1)
return mixer.play(0, 256, 0) is .Some(_) && mixer.mix(mut stereo)
```

Supply an even-length stereo slice. Keep the bank alive while the mixer
uses it. For tick-scheduled playback, submit the clip to [Cues](cues.md).
For files, use `sound.mono_wav` or package pixels and clips with
[assets.Pack](assets.md), subject to the smaller limits of that format.

The tone accepts 3 to 48,000 samples, pitches from 1 to 23,999 Hz and
a peak from 1 to 32,767. Both ramps must be positive. Their sum must
be less than the sample count. Noise ranges from 0 for a pure tone to
256 for noise alone. The unsigned 32-bit seed affects only the noise.
Invalid settings return `None` before allocating the clip.

## Use the generators in a game

New Firefly, Windpost and Mote projects include both generators in
`vendor/draw` and `vendor/sound`. Firefly and Windpost already depend on
both in their scene packages. Add `Dep { name: "sound" }` to the
dependencies in Mote's scene package before using synthesis. These
operations need no new platform capabilities. Keep generated buffers
outside the simulation. Prepare replacements before switching the
renderer or mixer to new assets.

Run `blood test author draw sound --engine native` to check frame isolation,
animation boundaries, rejection, seeded synthesis and PNG and WAV round trips.
