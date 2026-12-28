# Measure a Firefly flight on the CPU

From the workspace root with Blood 0.0.25, run

```sh
blood run movement.flight.main --release
```

The benchmark runs offline without a window. It plays the same 1,200 inputs
from `game.demo` on three fresh games per pass. Each row times one operation
per input with `std.perf.now_ns()`.

| Row | Work inside the timer |
| --- | --- |
| `Game.step` | Advance the game one tick. |
| `Session.step` | Advance and record the input and ghost position. Capture a checkpoint every 120 ticks. |
| `Session.step+scene.paint` | Advance and record, then draw the resulting boundary once into a reusable 384 × 216 pixel buffer with the default overlay. |

Compare the first two rows to assess recording overhead. The third row
models one CPU frame at one tick per frame. At 60 Hz the whole frame has
16.67 ms (16,666,667 ns). The benchmark runs without pacing. It excludes
input polling, audio, presentation, file access and network activity.

One full warmup precedes three measured flights. Each path goes first once
in the measured flights. Each path reports 3,600 samples in total and
two subsets. The 30 checkpoint samples end at boundaries 120, 240, …, 1,200
across the three flights. The other 3,570 samples are ordinary ticks.
`Game.step` uses the same split for comparison and saves no checkpoints.

All times are elapsed nanoseconds per tick or frame, including dispatch and
clock overhead. The mean and median round down to whole nanoseconds. The
median averages the middle pair for even counts. The p95 uses nearest rank.
Check the maximum in each subset. The overall p95 can miss every checkpoint.
`slowest_pass` and `boundary` locate the first maximum across all samples
for that row. Both start at one. `over_60hz` counts samples longer than
one sixtieth of a second (at least 16,666,667 ns). Repeated spikes at the
same boundary are worth investigating. A slow sample alone cannot tell
you how much time the process spent waiting to run.

Scheduling and cache effects can obscure small differences. Compare repeated
release runs on the same hardware under similar load. Record the CPU, OS,
Blood version and build mode with results.

Setup, input selection, sample storage, checks and reporting are outside
the timer. Each path totals Blood's calling-thread heap allocations, allocated
bytes and buffer copies around the timed operations after warmup. A nonzero
total fails the run. These counters exclude other threads and do not measure
all memory traffic. Slow samples alone do not fail a run.

The benchmark checks `Game.same` at boundaries 0 through 1,200, checks the
recording lengths and each newly appended input, and requires a win with
all 12 lights. After each pass, including warmup, it seeks both recorded
sessions to every boundary from 0 through 1,200. For each session a fresh
`Game` follows `game.demo` independently. The benchmark compares the restored
state with that game and rechecks every stored input. At exact checkpoint
boundaries `Session.seek` loads the saved state without replaying a suffix.
It checks the saved ghost position there and after each replayed step.
A missing last input also fails because boundary 1,200 is unreachable.

The benchmark reads and clears every rendered pixel after each tick.
Each frame must be opaque and nonuniform. Its 64-bit fingerprint must match
the warmup at the same boundary. The first and last fingerprints must differ.
The printed final fingerprint helps compare runs. These checks detect
missing work and repeatability failures. They cannot establish visual
correctness or verify file encoding and decoding.
