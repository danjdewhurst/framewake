# Mix a crossing on the night ferry

Move between two harbour bells and listen for the radio. Try an edit
that removes the next calls, then restore the original while the music
keeps playing. The 16-second sound check runs offline. Blood generates
the score, the bells and the radio signal.

## Listen in a browser

Use Blood 0.0.25, its Wasm target and `wasm-ld`. From the repository root,
run these commands and open `target/mix.html` directly.

```sh
blood build mix --release --target wasm32-unknown-unknown --emit cdylib --frozen -o target/mix.wasm
blood run webexport.main --frozen -- mix
```

![After · Night ferry with its three mixer strips](../docs/mix-1440-after.png)

1. Select **Play**. The first bell sounds at tick 15. The two bells
   alternate every 120 ticks. The radio starts at ticks 60, 300, 540
   and 780. At 60 ticks/s, one tick contains 800 stereo frames.
2. Move **West to east** towards a bell. Increase **Distance** until both
   are out of range. The lights show which bell is scheduled, even on mute.
3. Turn up **Music ducking**. Each unmuted radio interval lowers the music.
   Set **Fade** before changing a volume. The fade starts at the current
   gain. Mute switches at the next rendered sample. Each **Low-pass**
   slider increases smoothing from zero.
4. Select **Try without radio** before the last call starts. The current
   call can finish. **Discard trial** restores the original at the current
   frame. A call that spans that frame resumes partway through. Rewind
   or seek back across a start to hear it again from the beginning.
5. Select **Save here** to use the levels, mutes, filters and ducking
   next time. Local storage for a file URL depends on the browser.
   **Download** saves the same settings as JSON for **Open mix** or the
   command line. Audio, trials, fade duration and position stay out of it.

[After · phone layout](../docs/mix-390-after.png)

The built-in score plays a two-second intro and loops the next eight
seconds. **Load music** loops a whole local file. Supply signed little-endian
16-bit PCM WAV at 48 kHz with a standard 44-byte header, one or two channels
and at least 2,048 frames. **Load voice** accepts up to five seconds of mono
PCM WAV at the same rate and depth, at most 512 KiB. Keep the files unchanged
during playback. A replacement must open and fill its first buffer before
it replaces the current preview. A successful replacement returns to
the start and keeps the mix.

## Write the same mix on Linux

Build the native renderer and give it a new output path on a filesystem
that supports hard links. Use a dash to keep a built-in source.

```sh
blood build ferry.main --release --frozen -o target/ferry
work=$(mktemp -d)
target/ferry "$work/ferry.wav"
# With a downloaded mix and your own music
target/ferry "$work/custom.wav" music.wav - night-ferry.mix.json
```

The renderer holds the listener at the centre and uses the original
schedule. A complete render writes 768,000 stereo frames and reports
12 cue starts with no missing music. The output appears only after the
temporary file is complete. An existing output or symlink stays intact.

## Connect the mixer to a game

Use [sound.BusMix](../sound/score.blood) for a bounded cue sheet and
a separate music source. [Desk.open](desk.blood) shows the setup.
[Tick-based effects](../docs/cues.md) cover short cues submitted as
the simulation runs.

- Give a [track](../sound/stream.blood) a nonzero project, asset and
  revision from the asset record. Specify a half-open loop in source
  frames or leave it unset for a single play. Keep the file in the host.
  The playback clock accepts up to 24 hours at 48 kHz.
- Reserve up to 16,384 stereo frames, 64 mono clips of at most 240,000
  samples each and 128 starts in playback order. Give each start a
  unique nonzero ID. A trial may reuse an ID at the original frame only.
  Use a new ID to move an onset. A positional start has a centre and radius.
  Gain falls by the squared fraction of the radius and reaches zero
  at the edge. Horizontal offset also pans the sound.
- Ask for a range with `request`. Return the exact request with PCM
  via `fill` or little-endian bytes via `bytes`. Reads stop at loop
  boundaries. An obsolete destination, revision or seek fails without
  advancing the queue. The [browser adapter](bridge.blood) can match
  the unplayed end of a delayed read against a fresh request at the
  current destination. The ferry holds 8,192 frames (32 KiB) and reads
  up to 4,096 at a time (16 KiB stereo). The browser keeps loops of
  at most 16 KiB in one host buffer to avoid repeated short reads.
- Call `render` with space for up to 2,048 interleaved stereo frames.
  Keep file access outside it. Missing music becomes silence while effects
  stay on schedule. `pause` holds the clock, fades and read cursor.
  Pass `false` for a missing device to advance silently. A seek flushes
  the queue, meter totals and filter history and applies the target gains.
- `branch` keeps earlier starts and replaces future ones. `discard`
  restores the original sheet at the same frame and clears the voice
  and effects filter tails. Music continues and any ducking releases
  at its usual rate.
  The trial and listener are independent of saved volumes.

## Read the meters

The position is the next frame to render. **Cue starts** counts onsets
even while muted or disconnected. **Underruns** counts gaps in the music
queue. **Missing** counts frames in those gaps. **Silent** counts frames
advanced without a device or rejected at submission. It excludes blocks
that the device accepted before it disappeared. Intentional silence
after a track ends counts as neither a gap nor a device failure.

The browser schedules blocks of up to 1,024 frames, aiming about 80 ms
ahead with at most six buffers. A late submission means Web Audio's clock
has passed the end of the previous scheduled block. It starts a fresh
queue without replaying old blocks. Pause suspends queued sound. A seek
or device change drops it. If audio fails, the preview continues silently.
A pending file read cannot stall the silent clock. Clear **Silent
playback** to refill the queue and retry from the current position.
These measurements stop at sample generation and scheduling. They
cannot measure when a speaker plays the sound.

## Verify the result

After building both targets, run the following from the root. The browser
test uses Playwright and sandboxed Chrome with the network disabled.

```sh
blood check sound mix mix/cli webexport --frozen
blood lint sound mix mix/cli webexport --frozen
blood test sound mix mix/cli webexport --engine native --frozen --dev
blood test sound mix mix/cli webexport --engine native --frozen --release
node mix/engine_test.mjs
node mix/transport_test.mjs
python3 -IB mix/play_test.py
target/ferry --profile
```

The native and packaged Wasm tests compare every sample for the built-in
score, a short mono loop and a stereo loop with a replacement call and
changed settings. One delayed read skips 1,512 frames in a single gap.
A longer stall followed by repeated 30 ms reads checks sample continuity
after recovery. A simulated device tests interrupted startup, late
submission, loss during a range read, recovery and a rejected buffer.
A 48 ms loop checks both stereo channels with delayed file access. Chrome also closes a real Web Audio context. The
[allocation test](../sound/score_tests.blood) measures the calling thread
over 100 warmed 512-frame fills and renders with two simultaneous clips.
It requires zero managed heap allocations and zero buffer copies.

On an AMD Ryzen 7 3800X Linux VM with Blood 0.0.25 in release mode,
the [comparison](cli/profile.blood) alternated 15 pairs and discarded the
first four. Each pass rendered 32 blocks of 1,024 stereo frames with
identical centred clips at unity, silent music and no filters or ducking.
Every output sample matched. Median times per block exclude setup, file
access and device submission.

| Simultaneous clips | Existing Mixer | BusMix |
| ---: | ---: | ---: |
| 1 | 5.3 µs | 25.1 µs |
| 16 | 33.7 µs | 62.9 µs |
| 128 | 247.2 µs | 340.4 µs |

The extra work buys separate strips and meters. The existing short-effect
mixer remains available. A block represents 21.33 ms of audio.
