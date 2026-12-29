# Skyhook player

Open the failed jump in 3D. Inspect the last step off the lift, try a different
rule and keep the original recording. You can also fly the course yourself.

![After · The original jump at tick 266](after/miss.png)

## Build the offline viewer

From the repository root, use Bash, Blood 0.0.25 with its licence files,
`wasm-ld` and Python 3. Choose an output directory that does not exist.

```sh
bash experiments/skyview/build.sh --web ../skyhook-player
```

Open `../skyhook-player/skyview.html` directly in a WebGL2 browser with
WebAssembly. The page embeds the game, shaders, font and notices. It runs
without a server or network. Keep `NOTICES.txt` with copies.

## Build the Linux player

For Linux x86-64 use Bash, Python 3, Blood 0.0.25, a native C toolchain
and the SDL2 (2.0.18 or later) and OpenGL runtime libraries. Run from the repository root.
The output directory must be new. A desktop session needs a GL 3.3 core
context with unsigned normalized RGB channels of at least 8 bits each
and a depth buffer of at least 24 bits.

```sh
bash experiments/skyview/build.sh --linux ../skyhook-linux
../skyhook-linux/skyhook-player
```

Use **1** for Sample, **2** for Practice and **H** for controls. Click or
drag the timeline. **Home** selects tick zero. **R** opens the practice reset
dialog. **Enter** replaces the practice run and **Esc** keeps it. Close the
window to exit. The timeline shortcuts below also work on Linux. The
on-screen movement pad, touch controls and X edge distance are browser features.

For a bounded check on a machine with SDL2 offscreen and Mesa software GL, run

```sh
env -u DISPLAY SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 \
  ../skyhook-linux/skyhook-player --smoke
```

This displays five frames in a hidden window and exits. It checks the original
miss, both repaired docks and the return to the original after each trial.
The [SDL2 and GL adapter](native/device.c) handles window events, time and
drawing. Blood owns the controls, scene, inspector and game. Runtime library
names are resolved when linking. The player needs no private shared library.

![After · Skyhook in the Linux player](after/linux.png)

[Docked on Linux](after/linux-dock.png) · [Minimum window size](after/linux-small.png)

## Inspect the miss

1. Start in **Sample**. Input 265 has just run at tick 266. The rider missed
   the jump and buffered the press. **Recorded outcome** shows what happened
   later, at the end of the run.
2. Press **E**. Input 261 was the first step off the lift. The rider still has
   three ticks of grace. Step forward with **→**. At tick 265 grace is gone.
   On the next tick the press arrives. The original falls at tick 304.
3. Press **G** at tick 266. The same press launches with one grace tick left.
   Press **L** to inspect first contact with the dock. The rider stops in the
   ring for eight ticks and docks at tick 351.
4. Press **Esc** while paused. The original returns at tick 266. Press **M**
   to move the lift five centimetres along X at the first step off it. This
   delays the departure by one tick. The original grace rule now works.

The slider counts completed ticks. A marker names the zero-based input and
selects the tick just after it. **J** selects the first press. **End** selects
the last recorded tick. **P** plays or pauses. **Q** switches between 60 and
15 ticks per second. **←** and **→** pause and step. Drag to orbit, press
**V** to follow the rider and **C** to reset the angle. Press **?** for help
in the browser or **H** on Linux.

[Grace trial at the same tick](after/grace.png) · [Phone layout](after/phone.png)

## Fly the course

Select **Practice**. The first 240 inputs are neutral. The lift is ready and
the clock is paused at quarter speed. Hold **D** to start. Tap **Space** near
the edge. Keep moving right until you line up with the ring, then hold **W**
to fly towards it. Release to stop. **A** and **S** move in the opposite
directions. The browser controls also accept touch.

Only the live end of the original accepts movement. Scrubbing and playback
leave future inputs intact. Playback stops at the recorded end. Pause to try
an edit. A trial reuses the available inputs up to the first finish or the
360-input limit. A short practice run can end in midair. Discard the trial
to keep playing at the original tip. Switching modes keeps both recordings.
**New practice run** asks before replacing practice. Closing either player
or reloading the page loses the recordings.

## Check the player

```sh
bash experiments/skyview/build.sh --check
```

Use the prerequisites for both builds, SDL2 offscreen, Mesa software GL,
Chrome with WebGL2, `uv` and a cached Playwright Python package.
The command checks and lints a temporary offline workspace and runs
development, release and guarded release tests.
It tests the shipping Linux executable. A separate build pushes events through
the real SDL queue under a controlled clock, checks for visible geometry and
compares complete frames after discard, focus loss and reset cancellation.
It compares native and Wasm command results and snapshots. It then drives the
packed page in offline Chrome, including touch, graphics recovery and a live
dock. Browser tests set elapsed time explicitly. They do not measure display
performance or cover physical phones.

The [Blood player](../skyhook/README.md#record-and-inspect-a-session) owns
the simulation, edits and clock. Linux applies each input at its SDL timestamp
to millisecond precision, clamped to the interval still to simulate. The
browser sends elapsed time before each input change. Losing focus pauses and
clears held controls. The renderer
reads a selected moment. The helmet, beams and lights illustrate the course.
The collision stage uses boxes. **Lift edge · X** measures the signed gap
from the trailing X face of the rider's box to the positive X edge of the lift.
Vertical contact and Z overlap are separate tests.
