# Crossing on Linux

This optional player targets Linux x86-64, Blood 0.0.25 and Clang. Build from the repository root. Only the executable needs SDL 2.0.18 or later in the SDL2 series (`libSDL2-2.0.so.0`). The build uses the local packages and libdl. It needs no SDL headers or downloads.

```sh
mkdir -p target
blood build player.main --release -o target/crossing-player
target/crossing-player
```

Move with Left and Right or A and D. Tap Space to jump. Reach the beacon while standing on the final platform. P toggles pause. Losing focus suspends play until focus returns. A manual pause stays in effect. Press movement keys again after pausing or changing focus. R starts a fresh attempt and discards the previous history. Escape and window close exit. The player ignores key presses with Ctrl, Alt or GUI held. Releases still clear held keys.

The window starts at 960×540 and scales the 480×270 RGBA frame by whole numbers with black borders. The minimum size is 480×270. The title shows pause, fall, arrival and the ten-minute history limit. Press R after a run ends.

The live clock uses SDL monotonic milliseconds. It spends up to four 60 Hz ticks per poll and retains remaining debt. Controls apply to the next unprocessed tick. Multiple Space taps before a tick count once. A pause excludes the paused interval and preserves existing clock debt.

SDL queues 48 kHz signed 16-bit stereo. Startup continues silently if the audio driver or device is unavailable. If an audio queue write fails, the player reports it once on standard error and continues play and recording without sound. Each completed tick supplies 800 stereo frames. If a catch-up batch would exceed the [device queue limit](../desktop/README.md#tick-based-playback), the player clears stale audio and queues the whole new batch. A pause, focus change or restart clears queued audio and active effects.

The demo and replay hold the final frame for at least 750 ms while the last effect plays. They wait up to three seconds for a stalled device. Pausing a replay at the end keeps the window open until you resume, restart or quit.

## Record or play a route

Run `target/crossing-player --record > target/attempt.json`. Play, then use Escape or close the window to write the current attempt. Restart discards earlier attempts. Use a new output path to protect existing files.

If presentation fails during `--record`, the player tries to write the current attempt through the last completed tick. It reports a successful recovery on standard error and exits with status 1. A failed write to standard output returns status 2.

- `--scene FILE` starts an interactive session using the supplied Crossing course and movement rules.
- `--record FILE` starts from that scene and writes a new JSON recording to standard output on exit.
- `--replay FILE` plays the recorded buttons until a fall, arrival or the end of the log. It prints the ending boundary and outcome. Escape stops early.

Use `wake inspect` on the saved file to examine a boundary or `wake set` to change a rule in a separate copy. All file arguments use the [Crossing format](../docs/recordings.md). Invalid input fails before opening SDL.

## Smoke test

```sh
env -u DISPLAY SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy timeout 15 target/crossing-player --demo
```

The demo pushes real SDL key events, including both edges of each Space tap before polling. It advances one tick per scripted frame, checks the consumed buttons against Crossing’s recorded route and exits after presenting arrival at boundary 341. It reports whether audio stayed available. A mismatched route, unavailable video or presentation error exits nonzero. Use an invalid audio driver to check silent fallback.

Run `python3 desktop/playback.py` to compare queued samples for one replay at 15, 30, 60 and 144 Hz with a simulated audio device.

Run `python3 player/recovery.py` from the repository root to test a device failure during play. It builds a temporary player with SDL dummy drivers. The test fails each of the first two audio writes in turn, with and without a later video failure. It sends Ctrl+R during the attempt and replays each saved route.

The [desktop host](../desktop/README.md) owns one window and one audio device. It loads a small SDL2 ABI subset at runtime, including the 56-byte event union and 32-byte audio specification. It does not target SDL3 or support device hot swapping.
