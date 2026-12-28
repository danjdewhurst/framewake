# Measure a Firefly flight on the CPU

From the workspace root with Blood 0.0.25, run

```sh
blood run movement.main --release -- --flight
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
in the measured flights. The rows report elapsed nanoseconds for 3,600
individual ticks or frames, including dispatch and clock overhead. The
median averages the two middle samples. The p95 uses nearest rank. Read
the mean and maximum too, since p95 can miss periodic checkpoint costs.
Scheduling and cache effects can obscure small differences. Compare repeated
release runs on the same hardware under similar load. Record the CPU, OS,
Blood version and build mode with results.

Setup, input selection, sample storage, checks and reporting are outside
the timer. Each row totals Blood's calling-thread heap allocations, allocated
bytes and buffer copies around the timed operations after warmup. A nonzero
total fails the run. These counters exclude other threads and do not measure
all memory traffic. There is no time threshold.

The benchmark checks `Game.same` at boundaries 0 through 1,200, checks the
recording lengths and each newly appended input, and requires a win with
all 12 lights. It reads and clears every rendered pixel after each tick.
Each frame must be opaque and nonuniform. Its 64-bit fingerprint must match
the warmup at the same boundary. The first and last fingerprints must differ.
The printed final fingerprint helps compare runs. These checks detect
missing work and repeatability failures. They cannot establish visual
correctness or prove that a saved flight can be restored.
