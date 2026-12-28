# Windpost for Linux

Use Blood 0.0.25, Clang and libdl on little-endian Linux x86-64.
Install SDL2 2.0.18 or later in the 2.x series to play. The
[desktop host](../../desktop/README.md) loads it at runtime.
From the repository root, run the following commands.

```sh
mkdir -p target
blood build postplay.main --release -o target/windpost-player
target/windpost-player
```

Run `target/windpost-player --help` to print the controls and options without opening SDL.

The courier waits on the original seed 42 route. Move or jump to start.
The clock runs at 60 ticks per second. Each frame advances at most four
ticks and keeps any remaining debt. Reach the mailbox within 1,800 ticks.
Try jumping a little earlier than the recorded courier on the first island.

| Key | Action |
| --- | --- |
| Left / Right or A / D | Hold to move. Opposing directions cancel. |
| Space, W or Up | Press to jump. Release before the next press. |
| P | Pause or resume. |
| H | Toggle collision boxes. |
| Comma / period | Pause and step one tick back / forward. |
| Z / X | Pause and step 60 ticks back / forward. |
| T | Take control of a replay or a paused attempt at a running boundary. |
| V | Switch between the original and trial after T. |
| G | Show or hide the other courier at the same boundary. |
| R | Discard the attempts in memory and restart the original game or file replay. |
| Escape | Exit. Closing the window also exits. |

The window title shows the current state. Losing focus suspends play and
releases controls. Returning restores the previous pause state. Press
movement keys again after a pause. Sound effects use the available audio
device. Play continues silently if audio fails.

## Replay and record

```text
windpost-player [--demo | --smoke | [--map FILE] [--replay INPUTS]] [--at BOUNDARY] [--boxes] [--record | --png]
```

`--demo` repairs the missing tile at (9, 10) on seed 42 and plays the
583-tick delivery. It holds the delivered frame for at least 750 ms
and waits up to three seconds for the audio to drain. Use `--boxes`
to start with the collision outlines visible.

Use the same [FWTM maps and input tapes](../README.md#file-formats) as
`post`. Omit `--map` for the unmodified seed 42 route. Omit `--replay`
to play live. A file replay stays open at its last boundary. Press T
during playback, while paused, or at the end of a tape if the courier
is still running. The game waits for movement or a jump. The new take
keeps the prefix through that boundary. R restores the original replay.

To retry a live run after a fall, press comma to step back. Go to the
last safe pose, press T and try a different move. The first T keeps your
whole live attempt as the original. Later takes replace the trial.
Seeking alone preserves the recording, including the part after the
cursor. P plays the saved steps. When playback catches up to an
unfinished live attempt it pauses before adding any new inputs.

V pauses at the same boundary on the other recording, or at its final
pose if that recording is shorter. The cyan ghost is visible only when
the other recording has a pose at the displayed boundary.

On exit, `--record` writes only the active tape and a newline to stdout.
A replay retains its entire tape, including unused ticks after a fall.
After T, the tape contains the prefix and your new inputs. Without
`--record`, stdout reports the current boundary, status and stamp count.
Redirect to a new path. The shell truncates an existing file before launch.
Discard output if the command fails.

```sh
blood build post.main --release -o target/post
route=$(mktemp -d)
target/post generate 42 > "$route/original.fwtm"
target/post paint "$route/original.fwtm" 9 10 1 > "$route/trial.fwtm"
target/post demo > "$route/demo.keys"
target/windpost-player --map "$route/trial.fwtm" --replay "$route/demo.keys" --record > "$route/take.keys"
target/post compare "$route/original.fwtm" "$route/trial.fwtm" "$route/take.keys"
```

## Inspect the jump

Use `--at` with `--replay` or `--demo` to start paused. The display shows
the boundary, position, stamp count and movement state. Add `--png` to
save that paused view without opening SDL. Use a new output path.

```sh
target/windpost-player --replay "$route/demo.keys" --at 47 --boxes --png > "$route/grace.png"
target/windpost-player --demo --at 52 --boxes --png > "$route/jumped.png"
```

| Original at 47 | Repaired at 52 |
| --- | --- |
| ![Three ticks of jump grace](../../docs/windpost-grace.png) | ![The first airborne pose](../../docs/windpost-jump.png) |

Try `target/windpost-player --replay "$route/demo.keys" --at 49`. Press T,
then press Right and Space together. This is the last tick when the
courier can still jump on the shorter ledge.

## Headless check

```sh
env -u DISPLAY SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy target/windpost-player --smoke
windpost/player/smoke.sh target/windpost-player
```

Smoke mode sends movement and jump events through SDL on the repaired
route. It advances one tick per loop without waiting for wall time and
renders selected frames. It checks every pose against the demo and the
complete tape on delivery. Smoke mode requires both SDL drivers and
returns nonzero on failure. The script also checks recording, startup
errors and invalid arguments with a five-second limit per launch.
