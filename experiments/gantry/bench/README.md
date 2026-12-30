# Gantry performance

For playback on a display, use the [display test](DISPLAY.md). That
test follows the host clock and leaves pending GPU durations unknown.
The benchmarks below measure a fixed workload in software and wait
for drawing to finish.

From the repository root with the [build prerequisites](../README.md)
and the local Playwright cache in place, run

```sh
bash experiments/gantry/build.sh --bench
```

This makes private release builds with Blood 0.0.25. It checks both
recordings before timing the run that delivers all five cells. The simulation
harness alone adds measurement exports. Its driver accepts `--quick` as the
last argument to `measure.py` for one warmup and one smoke pass. The build
script runs the full workload.

Both frame benchmarks print the total scene vertices and upload bytes
after warmup. Each of the 1,226 measured frames submits one scene batch
with 40 bytes per vertex. These totals exclude uniforms, the HUD and
driver copies. The hosts use different aspect ratios, so compare each
host with its own baseline.

## Method

The simulation test discards two passes and pools ten. Chrome runs
headless, sandboxed and offline on an empty local file for this test.
The frame test opens the actual packaged game.

- Each pass follows the same four-grace demo. Every lane must match the direct
  simulation and incoming trace at boundaries 0–1286. Linux and Chrome also
  compare all 14 actor words, tick, cells and status at every boundary.
- Single calls time gameplay with collision (`step`) and the same work with
  history (`record`). Both retain the trace. Every 120th resulting boundary
  saves a checkpoint. Compare p95 gameplay to 2,000 µs.
- Batch rows divide elapsed time by 128 independent runs at the same tick.
  Paired extra subtracts step from record **before** division and aggregation.
  Order alternates by tick and pass. Compare p95 extra to 500 µs. This estimates
  all additional Run work, including event tracking, state publication and
  storage. It also includes differences in cache use and harness bookkeeping.
- Rewind seeks from 1286 down to zero one boundary at a time. Each seek
  reconstructs up to 120 ticks to recover the incoming trace. Compare the median
  to 50,000 µs. Playback seeks forward one tick at a time to the exit.
  Branch+record creates a new run at 0, 60, …, 1260 and records one more input.
  Its timing includes reservation and prefix restoration. Disposal is untimed.
- The clock surrounds the exported call, including ctypes or JS/Wasm overhead.
  Setup, verification, Playwright transport, rendering and input devices are
  outside it. Blood simulation-thread counters include verification. A vector
  clone must raise all three counters. Reserved paths must stay at zero.
  Branch counts are totals per pass. Counters exclude host allocation, inline
  value copies and other threads.
- Times are µs, with arithmetic mean and nearest-rank percentiles. Chrome's
  coarse clock can report zero for short calls. Use batch means for scale.
  Paired differences can be negative from quantization and scheduling noise.
  Shared-host outliers remain in the results. These are simulation timings,
  with no measurement of frame presentation.

## Reference run on 28 December 2026

The reference was a shared Ubuntu 26.04 x86-64 VM on an AMD Ryzen 7
3800X with 12 logical CPUs and 23 GiB RAM. Linux used SDL2 offscreen
with llvmpipe (LLVM 22.1.2, GL 4.6 core, 24-bit depth, single buffer).
Chrome 159.0.8154.112 used ANGLE and SwiftShader. Both rendered in
software. The target was a 1280 × 720 window at 60 Hz with 60 simulation
ticks per second. These runs supplied one tick per frame independent of
renderer speed. They measure costs, not a paced 60 Hz display.

**Decision.** Gameplay, incremental history and scene preparation met their
p95 targets. Both software renderers missed 16.67 ms per completed frame.
There is no physical GPU result for the 12 ms graphics target. Keep the
split between simulation, inspection and rendering. Before setting a
hardware floor, repeat with a physical GPU, presentation enabled and
verified GPU timers. Include input latency, frame pacing and the compositor.

### Simulation

Both lanes agreed through the win. The positive control reported two
heap allocations, 1,840 bytes and one copy per host. After reservation,
the simulation thread reported zero for all three counters in ticks,
rewind and forward playback. Creating 22 branches per pass cost 44
allocations, 1,481,040 bytes and zero counted copies on each host.
These branches allocate independent histories. Median rewind was about
0.06 ms on Linux and 0.1 ms in Chrome. The largest Linux gameplay sample
exceeded 4 ms. The 2 ms criterion applies at p95. Chrome had 100 µs
timer resolution, so a zero in its table means less than one observed
clock step. Its 128-lane means give a better estimate for short calls.

| Linux simulation, µs | n | p50 | p95 | p99 | max |
| --- | ---: | ---: | ---: | ---: | ---: |
| ordinary step | 12760 | 1.890 | 3.050 | 4.220 | 4233.156 |
| ordinary record | 12760 | 1.931 | 3.120 | 4.670 | 381.805 |
| checkpoint step | 100 | 1.880 | 3.060 | 3.210 | 4.470 |
| checkpoint record | 100 | 2.000 | 3.320 | 3.520 | 3.840 |
| rewind | 12860 | 59.781 | 119.651 | 156.272 | 5256.950 |
| playback | 12860 | 1.909 | 3.120 | 4.290 | 26.840 |
| branch+record | 220 | 88.271 | 176.403 | 201.612 | 262.004 |
| ordinary batch step | 12760 | 0.923 | 1.494 | 1.683 | 60.804 |
| ordinary paired extra | 12760 | 0.060 | 0.239 | 0.398 | 54.036 |
| checkpoint batch step | 100 | 0.916 | 1.505 | 1.605 | 1.633 |
| checkpoint paired extra | 100 | 0.215 | 0.390 | 0.441 | 0.695 |

| Chrome simulation, µs | n | p50 | p95 | p99 | max |
| --- | ---: | ---: | ---: | ---: | ---: |
| ordinary step | 12760 | 0.000 | 0.000 | 100.000 | 100.000 |
| ordinary record | 12760 | 0.000 | 0.000 | 100.000 | 100.000 |
| checkpoint step | 100 | 0.000 | 0.000 | 0.000 | 100.000 |
| checkpoint record | 100 | 0.000 | 0.000 | 0.000 | 0.000 |
| rewind | 12860 | 100.000 | 200.000 | 200.000 | 300.000 |
| playback | 12860 | 0.000 | 0.000 | 100.000 | 200.000 |
| branch+record | 220 | 100.000 | 200.000 | 300.000 | 300.000 |
| ordinary batch step | 12760 | 1.562 | 1.563 | 2.344 | 8.594 |
| ordinary paired extra | 12760 | 0.000 | 1.562 | 1.563 | 10.938 |
| checkpoint batch step | 100 | 0.781 | 1.563 | 2.344 | 2.344 |
| checkpoint paired extra | 100 | 0.781 | 1.563 | 2.344 | 2.344 |

### Frames

Each host warmed up for 60 ticks. The next 1,226 frames include ten
checkpoints at 120, 240, …, 1200. With only ten samples the checkpoint
p95 and p99 both select the maximum. The tests check the winning state
on Linux and the entire saved recording in Chrome.

Linux CPU times cover only the calling thread. Frame wall time starts
before the tick and ends after scene and HUD drawing, swap and
`glFinish`. Input preparation and query retrieval are outside the clock.
The GL query measures elapsed scene and HUD work on llvmpipe. It omits
the swap. Another 600 seeks to checkpoint boundaries including view
extraction averaged 0.126 ms each.

| Linux frame, ms | n | p50 | p95 | p99 | max |
| --- | ---: | ---: | ---: | ---: | ---: |
| All · tick+view CPU | 1226 | 0.0137 | 0.0216 | 0.0271 | 0.0591 |
| All · scene prep CPU | 1226 | 0.1949 | 0.2823 | 0.4298 | 0.9697 |
| All · frame CPU | 1226 | 5.5924 | 7.5872 | 8.3131 | 11.8867 |
| All · frame wall | 1226 | 19.9631 | 41.5569 | 56.8698 | 141.9839 |
| All · GL scene+HUD | 1226 | 9.0583 | 29.0722 | 44.9534 | 126.4708 |
| Ordinary · tick+view CPU | 1216 | 0.0137 | 0.0218 | 0.0271 | 0.0591 |
| Ordinary · scene prep CPU | 1216 | 0.1943 | 0.2830 | 0.4298 | 0.9697 |
| Ordinary · frame CPU | 1216 | 5.5923 | 7.5913 | 8.3131 | 11.8867 |
| Ordinary · frame wall | 1216 | 19.9631 | 41.5733 | 56.8698 | 141.9839 |
| Ordinary · GL scene+HUD | 1216 | 9.0583 | 29.0722 | 44.9534 | 126.4708 |
| Checkpoint · tick+view CPU | 10 | 0.0152 | 0.0169 | 0.0169 | 0.0169 |
| Checkpoint · scene prep CPU | 10 | 0.2013 | 0.2566 | 0.2566 | 0.2566 |
| Checkpoint · frame CPU | 10 | 5.7196 | 6.5884 | 6.5884 | 6.5884 |
| Checkpoint · frame wall | 10 | 18.5627 | 41.2979 | 41.2979 | 41.2979 |
| Checkpoint · GL scene+HUD | 10 | 8.1359 | 29.4549 | 29.4549 | 29.4549 |

Chrome used a 1280 × 720 viewport. The HTML controls leave a 1280 × 548
WebGL2 surface. The harness invokes the keyboard handler with the winning
inputs, advances the application clock and times the frame with the real
wall clock. Tick and view count the Wasm calls. Scene preparation is
`art_frame`. Submission includes DOM changes and issuing the draw.
Readback adds a synchronous one-pixel `readPixels` to wait for rendering.
It can stall the pipeline. Neither number includes waiting for user input,
the next frame callback, compositing or scanout. The disjoint timer query
extension was unavailable. These timings use different completion points
from Linux, so they cannot rank the two platforms.

| Chrome frame, ms | n | p50 | p95 | p99 | max |
| --- | ---: | ---: | ---: | ---: | ---: |
| All · tick+view | 1226 | 0.000 | 0.100 | 0.100 | 1.300 |
| All · art_frame | 1226 | 0.300 | 0.500 | 2.300 | 6.100 |
| All · through submit | 1226 | 1.100 | 4.000 | 5.200 | 8.000 |
| All · through readback | 1226 | 155.400 | 234.000 | 285.600 | 336.400 |
| Ordinary · tick+view | 1216 | 0.000 | 0.100 | 0.100 | 1.300 |
| Ordinary · art_frame | 1216 | 0.300 | 0.500 | 2.300 | 6.100 |
| Ordinary · through submit | 1216 | 1.100 | 4.000 | 5.200 | 8.000 |
| Ordinary · through readback | 1216 | 155.300 | 234.600 | 285.600 | 336.400 |
| Checkpoint · tick+view | 10 | 0.000 | 0.100 | 0.100 | 0.100 |
| Checkpoint · art_frame | 10 | 0.300 | 0.600 | 0.600 | 0.600 |
| Checkpoint · through submit | 10 | 1.200 | 6.900 | 6.900 | 6.900 |
| Checkpoint · through readback | 10 | 157.400 | 204.800 | 204.800 | 204.800 |

In a shorter SwiftShader check we kept the same 60 warmup and 180 measured
inputs. At 1280 × 548 the p95 through readback was 227.9 ms with
antialiasing and 182.1 ms without. At 640 × 274 it was 104.2 and 61.8 ms,
respectively. Even the smaller surface missed the budget, so the demo
keeps its normal image quality. The shared host varied between runs.
Do not extrapolate the software results to a physical GPU.

### Camera-relative boxes

On 29 December 2026 we compared the new renderer with `a5b7f42` on the
same Ubuntu VM and software drivers described above. Both used Blood
0.0.25 release builds, the same 1,286-input delivery, one scene draw and
the original antialiasing settings. Each pair used the same simulation
snapshot. We alternated draw order and discarded 60 warmup frames per
build. These are wall times in milliseconds from scene preparation
through completion, excluding the tick. The Linux run included the HUD,
swap and finish. Chrome drew the scene alone through a one-pixel readback.

| Workload | Pairs | Prior p50 | New p50 | Prior p95 | New p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Linux 1280 × 720, each tick | 1,226 | 12.51 | 8.51 | 28.30 | 21.90 |
| Chrome 1280 × 548, every fourth tick | 306 | 156.4 | 104.0 | 210.8 | 137.6 |

A separate single-thread probe called the two art libraries in alternating
order for eight passes at a 1280 × 604 aspect ratio. Over 9,808 measured
frames per library the p95 CPU time fell from 224 to 147 µs. Across one
whole delivery, the stream shrank from 35,379,666 to 18,692,892 vertices.
The probe also emitted all faces in eye space and checked that every
omitted quad faced away and lay beyond the near plane. A second check varied
camera angle, distance, aspect ratio, ghost and inspection state over
10,288 views. It verified the same conditions for every removed vertex.

Moving the same course to either grid limit preserved every tested pixel
within each backend. Comparing versions can show small differences along
edges. Software timings vary on this shared host. Both p95 draw times
still exceed the 16.67 ms frame budget. Repeat on physical hardware
before setting a graphics requirement.

### Branching near capacity

A manual branch used to replay the shared prefix of both runs just to
locate the first missing boundary. The prefix is copied from the original,
so the next boundary is the first unpaired one until a new input is
recorded. A Linux release probe filled 36,000 idle ticks at grace three,
selected 35,999 and timed the branch command alone. After two warmups,
20 calls went from 67.178 to 0.111 ms median, 75.319 to 0.124 ms p95
and 79.319 to 0.155 ms maximum. Reversing the order gave the same
direction. Appending the last idle tick reproduced the saved bytes.
Discard restored the original bytes and selection. The capacity test
protects that behavior independently of the timings.

### Editable stages

Both `--check` and `--bench` compile [a private comparison](stages.blood).
It runs the same step against the scripted course and the
[editable scene](../headless/README.md#hold-the-lift). The check compares
the full trace and actor locally after each input. Linux and Chrome then
compare the 17 state words at every boundary through 91 and 1,286. Separate
runs check both vents and remove a lift on one branch.

One Blood 0.0.25 release run on a Linux x86-64 VM reporting an AMD Ryzen 7
3800X gave the following means in microseconds per exported tick. Chrome
159.0.8154.112 ran the Wasm build headless and offline on the same host.

| Host | Scripted | Editable |
| --- | ---: | ---: |
| Linux | 2.051 | 2.654 |
| Chrome | 1.734 | 2.566 |

The [driver](stages.py) alternates call order. It discards two warmups
and averages ten 1,286-tick deliveries. Calls include the Python or
JavaScript boundary and exclude setup, comparison, serialization and
rendering. The browser clock is coarse relative to a tick. Treat the
averages as estimates. Blood reported no heap allocations or buffer
copies on the calling thread over the measured steps and checks. The
positive control produced two allocations, 1,840 bytes and one copy.
Forking reserves new storage outside this interval.
## Edited scene exchange

Both `--check` and `--bench` run [exchange.py](exchange.py) with private Blood exports. The CLI saves
the lift at boundary 12. Offline Chrome imports the recipe and saves the
four-tick trial, which Linux reads back. Both directions compare canonical
files and 987 u32 words at each boundary, including spawn and the final
step. The fall ends at 92 and the trial ends at 1,286. For each file the
test seeks backwards through every boundary and checks a separate
forward run from spawn against those rows.

Each [observation](observation.blood) includes the actor, counters, full
incoming controller trace when present and all 32 collider slots. Slots
include filters, motion, origin and birth serial. Host-local run numbers
and handles are excluded. The harness reserves 5,081,076 bytes for the
1,287 rows. The game and the file contain no such table.

The test reports calling-thread Blood heap allocation count, requested
bytes and buffer copies. Import counts include decoding and building
checkpoints. A retry also counts cloning the recipe and building the
second run. Require positive allocations at import and cap cumulative
requested bytes at 256 KiB per demo run. Require zero additional
allocations and buffer copies across all seeks and the independent
forward pass after setup. These counters exclude the host's storage,
stack traffic, graphics and process memory. The adjacent stage benchmark
checks all three counters with an allocating copy.

Both hosts also reject truncation, an unknown simulation revision and
two removals of the same deck under a valid checksum. After rejection
the original and trial must keep their paused observations and handles,
encode the same files and reproduce their observations after a seek.
The exchange prepares the import and any rule retry in repeating
batches of 12, 1, 106, 1, 1 and 83 inputs. It checks progress on each
resume. This separates the lift replacement and both sides of boundary
120. A separate forward traversal supplies the reference.
Each host checks the full local lift recording key across seeks. It
checks the original again after the trial goes out of scope.
The same checks run after cancelling at boundary 120 and attempting to
finish an incomplete retry. Both cases must leave the paused source
and its bytes intact.
The same driver imports a scripted GTRY, holds the lift at 12 and
compares the trial to the original. It then removes an already collected
cell at 120 from the delivery. Both builds must agree on the encoded
trials, shared interval, unpaired tails and all three difference reports.
The test checks the removed cell against a full forward traversal and
reverse seeks. It also checks the paused state after discarding a trial
or refusing an invalid hold or removal. See the [expected results](../headless/README.md#edit-a-recording-and-compare-runs).

## Consecutive playback

The scene exchange also checks every `SceneRun.advance` result against
both an independent forward run and the checkpoint seeks. The timing
case uses a delivery with the lift held at 12 and cell 16 removed at 120.
Both methods import the same recipe, seek to spawn and verify 987 words
at each of 1,287 boundaries. One calls `seek` for each next boundary.
The other calls `advance` once per input. Both must preserve every field
and produce zero calling-thread Blood heap allocations, requested bytes
and buffer copies during traversal. Import and the initial seek precede
the counter interval.

The driver alternates method order with two warmups and eight measured
passes per method. It reports median milliseconds for the entire call,
including import, initial seek, observation checks and cleanup. It
excludes file I/O, host buffer preparation, Playwright transport, text
formatting and rendering. Linux uses a monotonic host clock and Chrome
uses `performance.now()`. The Chrome timer can round short intervals.

On a shared Linux VM with a Ryzen 7 3800X, Blood 0.0.25 release builds
took 129.50 ms with repeated seeks and 5.66 ms with stepping. Offline
Chrome 159 took 160.95 ms and 8.55 ms respectively. These are single
benchmark runs on a busy host. They do not establish a frame rate.

## Checkpoint spacing in a changing scene

Keep 120 ticks for now. Changing the interval trades memory for seek
time. It does little for the cost of replaying every input on open or
retry. Prepare a long recording outside the presentation loop. Keep the
old scene available until all edits and ticks have passed validation.

From the repository root, with the same tools as above, run

```sh
bash experiments/gantry/build.sh --intervals
```

This builds four private copies with only the replay interval changed.
Each build checks its actual interval and number of checkpoints. The
[fixture](interval_fixture.blood) walks the courier back and forth on a
lift for 36,000 ticks. The lift reverses 256 times. Each turn removes
and replaces the support under the same collision ID. This consumes all
512 edits and keeps 23 bodies alive. The retry changes grace from three
to four. It changes the rules in the trace but leaves the courier's path
unchanged.

### What gets checked

One Linux build runs the editable stage directly, without checkpoint
reads. It supplies the same 55,488-byte recipe and reference observations
to all eight builds. Before timing, each build checks 2,166 distinct
boundaries. These include spawn, the end, every multiple of 30, both
sides of each edit and the 512 random seeks used for timing. Every seek
must change the cursor and match all 987 observation words, including
the incoming step and all collider slots. The check also resolves the
full local recording key of every live body. Each retry must produce
fresh identities and match the direct four-grace **final** observation.
The source must still match at its selected boundary after disposal.
The direct path shares the controller and edit operations with playback.
The solver's physical accuracy is outside this check.

### Reference measurement

Blood 0.0.25 release on a shared Ubuntu 26.04 Linux x86-64 VM with a
Ryzen 7 3800X. The second host is offline Chrome 159.0.8154.112 on the
same VM. After qualification, discard two warmups. Rotate the four
intervals across eight measured passes. Each pass imports once, seeks
to the same 512 distinct targets in a seeded random order, then retries
once. Times include the native or Wasm call. Linux uses a monotonic
nanosecond clock. Chrome uses `performance.now()` and can round a short
call to zero. Use the means to interpret that column.

| Host | Ticks | Import bytes requested | Import median ms | Seek mean µs | Seek p95 µs | Retry median ms | Retry max ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Linux | 30 | 8,665,352 | 53.97 | 24.8 | 44.8 | 53.99 | 56.18 |
| Linux | 60 | 4,393,352 | 53.06 | 45.8 | 86.8 | 53.15 | 54.58 |
| Linux | 120 | 2,257,352 | 52.51 | 90.0 | 168.5 | 52.74 | 59.34 |
| Linux | 240 | 1,189,352 | 52.94 | 179.9 | 339.9 | 52.91 | 54.06 |
| Chrome | 30 | 8,617,232 | 67.30 | 29.9 | 100 | 66.85 | 68.70 |
| Chrome | 60 | 4,369,232 | 65.85 | 55.1 | 200 | 66.20 | 68.30 |
| Chrome | 120 | 2,245,232 | 66.60 | 112.2 | 200 | 65.80 | 66.80 |
| Chrome | 240 | 1,183,232 | 65.50 | 217.3 | 400 | 65.50 | 68.20 |

Import includes decode, full replay, checkpoint construction and the
boxed session. Each seek times only the export. The nearest-rank p95
uses 4,096 calls. Retry includes cloning, rebuilding, checking the end
and dropping the trial. The timings exclude host setup, transport, file
I/O, rendering and the reference table. The test measures one workload
on one VM. It gives no frame rate or device memory limit.

Bytes are cumulative Blood heap requests on the calling thread. They
exclude stack traffic, host allocations and allocator overhead. They
do not measure retained or peak memory. At 120 ticks, retry requested
2,252,416 bytes on Linux and 2,240,296 in Chrome. Seeks and their
checks recorded zero allocations, requested bytes and buffer copies in
all builds. A separate allocating clone must raise all three counters.

At 120 ticks each host used about half the import bytes of 60, and mean
seek cost was about half that of 240. Keep that compromise with the 2D
engine's existing interval. Median retry time exceeded the 16.67 ms
frame budget at every spacing on both hosts. Plan for multiple frames
when preparing a ten-minute recording.

## Historical observations

Run `bash experiments/gantry/build.sh --check` from the repository root.
The [GOBS checks](../OBSERVATIONS.md) compare the same grace trial through
the file tool, native library and offline Chrome. A separate test changes
the simulation and course revisions together. It raises jump speed from
216,000 to 216,600 units per second and moves the far edge of deck 15.
The revised tool rejects the old recordings as live runs. Against their
saved observations it reports the following changes.

| Boundary | First change | Recorded | Current |
| ---: | --- | ---: | ---: |
| 0 | Collider 15, `bounds.hi.x` | 4,888,800 | 4,892,400 |
| 1 | Trace, `rules.jump_speed` | 216,000 | 216,600 |
| 37 | Courier on the moving lift route, `bounds.lo.y` | −7,320 | −7,310 |
| 37 | Courier on the held lift route, `bounds.lo.y` | −1,020 | −1,010 |

For each route the tests require that the revised Wasm build and the
Linux terminal tool agree on the fields and values. Both deliveries
still end at 1,286.

The new tool recovers both routes from their captures. The checks compare
the resulting scene bytes, including the unused controls on a custom lift
run. A narrow vent between the two jump heights makes the new run stop
one tick earlier in one case and 1,248 ticks later in another. A pending
edit after the earlier stop must cause replay to fail. The new reader
still has to show the last recorded vent hit at boundary 38. A damaged
delta there must block inspection even at spawn. The ten-minute capture
below must reproduce the embedded scene and all 36,001 rows of its trace.

On 29 December 2026 the Blood 0.0.25 release builds ran on the shared
Ryzen 7 3800X Ubuntu x86-64 VM with Chrome 159.0.8154.112. The ten-minute
fixture replaces the lift 256 times using 512 edits. Both hosts wrote
the same 6,615,372 bytes and matched every field at all 36,001 boundaries.

| Host | Capture allocations | Capture bytes | Comparison allocations | Comparison bytes | Whole call, median ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Linux | 7 | 9,347,760 | 5 | 75,720 | 260.33 |
| Offline Chrome | 7 | 9,347,720 | 5 | 75,680 | 398.20 |

The median uses three calls after one warmup. Each call constructs the
fixture, plays it, seeks to the middle, captures the full run, compares
the supplied history, checks the cursor and copies the output to host
scratch. It includes the native or Wasm call overhead and excludes
file access, browser transport, host comparisons and rendering.
These operations belong outside the gameplay tick.

Counters cover Blood heap requests on the calling thread during capture
and comparison only. Both recorded zero Blood buffer copies. The final
transfer to host scratch is outside the counters. These bytes measure
cumulative requests. Peak memory is unknown. Reserving the entire format
limit requested 89,555,760 bytes on Linux and 89,555,720 in Chrome
for the same capture. The exporter now estimates 256 bytes per input
after the first row. Dense changes can grow the buffer.
