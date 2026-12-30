# Desktop host

Use Blood 0.0.25 on little-endian Linux x86-64 with Clang and libdl. Opening a window requires SDL2 2.0.18 or later in the 2.x series (`libSDL2-2.0.so.0`). Blood resolves SDL2 functions when you call `open`. Building a player requires no SDL headers or C wrapper.

When upgrading to desktop 0.12, use `Dep { name: "desktop", caps: [.Stdio], allow_ffi: true }`.
Add `.Stdio` to the caller's capabilities for diagnostics and `ffi: Ffi {}` to its
package for the outer `std.Unsafe` scope. Provide `desktop.Live` in the program's
entry point. Helpers still use `needs { desktop.Host }`.

```blood
pub fn main() -> u8 {
    provide { std.Unsafe } {
        provide { std.sys.SystemStdio, desktop.Live } {
            let audio = desktop.Host.open(c"Example", 456, 264)
            if audio < 0 { return 1 }
            defer desktop.Host.close()
            let pixels = Vec.filled<u32>(456*264, 0xff000000)
            if desktop.Host.present(pixels) != 0 { return 1 }
            return 0
        }
    }
}
```

## Lifetime

Use one window on the main thread. Make every call on that thread. The host owns SDL initialization and shutdown for the process. Do not share it with another SDL user. The game owns its clock, controls, simulation and buffers. SDL copies the title, pixels and samples during each call.

- `open(title, width, height)` takes a C string and two pixel dimensions in 1..4096 inclusive. It returns 1 with audio, 0 for silent playback or -1 on failure. A duplicate open fails and leaves the existing session intact. Only the successful opener should schedule a close.
- `close()` releases the session. Repeated closes are safe. Leaving the `desktop.Live` scope also closes any remaining session. Before opening and after closing, reads return zero, void operations do nothing and `key`, `present` and `queue` return -1.
- `title(c"...")` changes the caption. `present(pixels)` requires exactly width × height row-major u32 pixels with RGBA bytes in memory. It returns 0 on success or -1 on error. The software window starts at 2×, resizes down to 1× and scales by whole numbers with black borders.
- `now()` reads SDL monotonic milliseconds. `delay(ms)` waits in milliseconds.
- Drain `poll()` until it returns 0. SDL scancodes 1–511 mean press and their negatives mean release. Repeated keydowns are ignored. Codes 512–515 mean focus gained, focus lost, quit or close, and redraw respectively. `key(scan)` injects a signed key edge and returns 1 if accepted, 0 if filtered or -1 on error.
- Use `poll_game()` for a game that should ignore shortcuts. It skips presses with Ctrl, Alt or a GUI key held. Shift is allowed. Releases still arrive so a modifier change cannot leave an action stuck. Both polling calls drain the same queue.
- Audio starts paused. Use `pause(0)` to play and `pause(1)` to suspend. `queue(samples)` accepts exactly 1,600 interleaved i16 samples (800 left/right frames at 48 kHz). It returns 0 on success or -1 on error, including absent audio. `queued()` counts bytes. `clear()` discards pending sound. The caller limits queue depth. Device hot swapping is unsupported.

## Inspect the active device

To record a benchmark environment, provide `desktop.Measured` in place
of `desktop.Live`. It provides the same `desktop.Host` operations and
`desktop.Observation.device()`. The observation reads the window and
renderer owned by that host. It needs no window ID or keyboard focus.

```blood
// Call after a successful Host.open, outside the measured interval.
if desktop.Observation.device() is .Some(info) {
    std.sys.Stdio.eprintln(std.json.encode(info))
}
```

The result is `.None` before opening, after a failed initial open and
after closing. An open session returns an owned `desktop.Device`.
Its strings remain valid after closing. Missing queries, invalid sizes and
a zero refresh rate give `.None` for the affected fields (`null` in JSON).
When SDL exposes `SDL_GetWindowFlags`, `keyboard_focus` records the
input focus flag for this window. A visible window can have mouse focus
without keyboard focus. If the query is unavailable the field is `.None`.
Window size, renderer output pixels and display mode can differ.
The driver names come from SDL. A dummy display may report 60 Hz.

Reading device details looks up optional SDL symbols and copies names.
Keep this work outside the frame loop. Treat a snapshot as a record of
that instant. It cannot establish physical display or audio delivery.

## Tick-based playback

Crossing, Firefly and Windpost use `desktop.Track` with [sound.Cues](../docs/cues.md).
Keep the clip bank alive and unchanged. With an open audio device, call
`advance(mask)` once per simulated tick, including quiet ticks. Bit i starts
clip i at full gain and centre pan. Invalid clips and starts that exceed the
voice limit are skipped. The players allow up to four ticks per batch.

Call `pump(stopped)` once per host loop. Each completed tick contributes
800 stereo frames, even during catch-up. At an automatic stop, keep pumping
to finish the last voices. No more blocks follow the final tail. A failed
write clears playback and returns false. Continue the simulation silently.
Call `reset()` on manual pause, seek, focus changes, restart or fork and
before resuming a drained track. It pauses and clears SDL and discards
pending and active cues. Samples already sent to hardware cannot be recalled.

Playback normally starts after three blocks. A first batch of three or
four ticks gets two blocks of leading silence for slow hosts.
Short takes start immediately when stopped. Allow six blocks plus one
512-frame device read (5,312 frames, about 111 ms) in the queue.
The device reads 512 frames at a time. If one block cannot fit, the
mixer keeps it in its existing 800-frame buffer and queues it first on
the next pump with space. A reset clears that block too. If more than
one block would remain, discard the old device audio and queue the
buffered block followed by the new batch.
A stall can cause a gap. The simulation clock and inputs are unchanged.
Use `track.pump_counted(stopped, mut overflows)` to detect this case.
Start the counter at zero. Each forced queue discard increments it once,
up to the maximum `u64`. A deliberate reset leaves it alone. As with
`pump`, check the return value for device write failures.

To inspect the first discard, start with `let report = desktop.AudioOverflows {}`.
Pass it to `track.pump_measured(stopped, mut report)` on each pump.
Check `report.count` before reading `report.queued_bytes` and `report.buffered`.
The byte count comes from the device read that triggered the discard.
The buffered flag means the mixer also held a block from an earlier pump.
A reset leaves these values alone. Use a new report for a new measurement.

Run `python3 desktop/playback.py` from the repository root to compare all
three players with their WAV exports at 15, 30, 60 and 144 Hz. The test
loads a test SDL2 library that reads 512 frames at a time. It checks PCM,
queue depth, controls, stalls, missing audio and write failures. It also
tests a broken library, a missing symbol and cleanup after texture creation fails.
For Windpost it also compares the first displayed frame and all queued
samples at 60 Hz with the headless PNG and WAV for both Day and Dusk.

## Native smoke test

Run from the workspace root with SDL2 installed. The script copies the host and test into a temporary offline workspace. It selects dummy drivers, simulates missing drivers and checks both window sizes, event delivery, buffer rejection and repeated sessions. It resizes the window to nonintegral multiples of each logical size and checks every RGB pixel and the black borders at 1×, 2× and 3×.

```sh
desktop/smoke.sh --release
desktop/smoke.sh --release --guard
```

The [Crossing demo](../player/README.md#smoke-test) also exercises the Blood service through a package dependency.
