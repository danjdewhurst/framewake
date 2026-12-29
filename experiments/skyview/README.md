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
**V** to follow the rider and **C** to reset the angle. Press **?** for help.

[Grace trial at the same tick](after/grace.png) · [Phone layout](after/phone.png)

## Fly the course

Select **Practice**. The first 240 inputs are neutral. The lift is ready and
the clock is paused at quarter speed. Hold **D** to start. Tap **Space** near
the edge. Keep moving right until you line up with the ring, then hold **W**
to fly towards it. Release to stop. **A** and **S** move in the opposite
directions. The on-screen controls also accept touch.

Only the live end of the original accepts movement. Scrubbing and playback
leave future inputs intact. Playback stops at the recorded end. Pause to try
an edit. A trial reuses the available inputs up to the first finish or the
360-input limit. A short practice run can end in midair. Discard the trial
to keep playing at the original tip. Switching modes keeps both recordings.
**New practice run** asks before replacing practice. Closing or reloading the
page loses the recordings.

## Check the player

```sh
bash experiments/skyview/build.sh --check
```

This also needs a Linux x86-64 native Blood toolchain, Chrome with WebGL2,
`uv` and a cached Playwright Python package. It checks and lints a temporary
offline workspace and runs development, release and guarded release tests.
It compares Linux and Wasm command results and snapshots. It then drives the
packed page in offline Chrome, including touch, graphics recovery and a live
dock. Browser tests set elapsed time explicitly. They do not measure display
performance or cover physical phones.

The [Blood player](../skyhook/README.md#record-and-inspect-a-session) owns
the simulation, edits and clock. The browser sends elapsed time before each
input change. Losing focus pauses and clears held controls. The renderer
reads a selected moment. The helmet, beams and lights illustrate the course.
The collision stage uses boxes. **Lift edge · X** measures the signed gap
from the trailing X face of the rider's box to the positive X edge of the lift.
Vertical contact and Z overlap are separate tests.
