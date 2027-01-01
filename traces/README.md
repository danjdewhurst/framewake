# Traces of ticks, frames and memory

Find the tick that made a frame late. A trace holds the time of each tick,
frame, worker and draw, with the allocations and copies of each. Every sample
has the tick number that a recording uses, so a spike leads to a moment that
you can replay.

![A trace with a slow tick 300, the samples around it and the picture of that tick](../docs/traces.png)

## Try it

Build the offline page and the tool from the repository root. They need Blood
0.0.25 and `wasm-ld`.

```sh
export BLOOD_OFFLINE=1 BLOOD_WASM_LD="$(command -v wasm-ld)"
mkdir -p target
blood build traceweb --target wasm32-unknown-unknown --emit cdylib --release -o target/trace.wasm
blood run webexport.main -- trace
blood build traces/cli --release -o target/trace
```

Open `target/trace.html` in Chrome. It flies 4,096 starlings for 600 ticks.

1. Choose **CPU work at tick 300**, then **Capture**. Wait ten seconds. The
   page opens the tick that stands out most.
2. Look at **Around tick 300**. The long bar is the tick. Drawing in the same
   frame took its usual time.
3. Choose **Run B**, set the fault to **None** and capture again. Choose
   **Compare**. Both runs made the same output, so their times compare.
4. Choose **Save trace** to keep a run, or **Export JSON** to open it in a
   local viewer of Chrome trace events.

The tool makes and reads the same files without a browser.

```sh
target/trace capture target/plain.fwtc
target/trace capture target/slow.fwtc cpu
target/trace report target/slow.fwtc
target/trace around target/slow.fwtc 300
target/trace compare target/plain.fwtc target/slow.fwtc
target/trace export target/slow.fwtc target/slow.json
target/trace overhead
```

The faults are `cpu`, `draw` and `allocation`. The tool never replaces a file.

## Read a trace

- **A tick is not a frame.** The tool shows 50 frames for 60 ticks, so some
  frames hold two. The `tick` samples hold simulation cost. The `frame` sample
  holds all work of one frame. In the browser, `interval` is the time from one
  picture to the next. Most of it is waiting.
- **A spike** took more than four times the median of its kind and at least
  0.1 ms. An allocation spike made more than 16 allocations and more than four
  times the median. A memory spike grew by more than a quarter. A busy host
  makes spikes of its own. Capture twice before you blame a tick.
- **The plot and the comparison** use the longest sample of a kind in each
  tick. A tick with an unknown time does not compare.
- **The samples around a tick** include all work of the frames that held them.
  A frame and its drawing carry the last of their ticks.
- **A full trace** replaces its oldest samples and counts them. The page
  marks the ticks that it lost.
- **A missing number** never reads as zero. Each lane says what it measures.
  A device time that never came stays unknown.
- **Output** is a digest of every tick and of the last picture. Do not compare
  the times of runs whose output differs.

## Use it in a game

Copy the source files of `traces/` without its folders. Add the package to
your workspace and dependencies. The [flock](lab/flock.blood) and the
[capture tool](cli/capture.blood) show each step.

```blood
let all = traces.Cover { time: true, allocations: true, copies: true, bytes: true }
let trace = traces.Trace.new([traces.Lane { name: "Game", device: .Cpu, cover: all }], ["tick", "draw"], 32768)?
let pen = traces.Pen.new(move trace, true)
pen.at(frame, tick)
let from = pen.begin()
game.step(input)
pen.end(from, 0, 0)
```

- **Warm up first.** Run some ticks, then call `restart`. The trace reserved
  its room in `Trace.new`, so a warm capture allocates nothing. It keeps up to
  65,536 samples.
- **Turn it off** with `false`. The pen then reads no clock and keeps nothing.
  Tracing never changes what the game does.
- **Workers.** Counters belong to one thread. Take `traces.mark()` and
  `Mark.sample` on the worker and keep the sample with its work. Add it after
  the threads join. `crew` gives each thread a lane.
- **Devices.** Add a sample with `known: false`, keep the number that `add`
  returns and call `settle` when the device answers.
- **Files** are checked before they load and hold no picture or input. Call
  `describe` to name the workload, build, host, clock and output. The tool and
  the page name a build by the checksum of their own program.

## What is measured

| | Linux tool | Offline page |
| --- | --- | --- |
| Ticks and frames | Nanoseconds | The browser's clock. Headless Chrome steps by 0.1 ms. |
| Workers | One lane for each thread | None. One thread does all the work. |
| Drawing | Software drawing | Software drawing and the WebGL calls |
| GPU time | Not measured. The tool opens no device. | WebGL timer queries where the browser has them |
| Allocations, copies | Blood code on each thread | Blood code only |
| Memory | Resident bytes and their peak | Size of the module's memory |

Copies count the buffers that Blood duplicates. They leave out copies inside
the system, the browser and the graphics driver.

`trace overhead` runs the flock without a fault and with each one. Each case
runs five times with the capture off and five times with it on, in turns and
after a warmup. The tool fails unless every tick and every picture of all runs
is the same. A frame's time covers its ticks with their digests, its drawing and all
that the capture adds. It leaves out the digest of the picture and the start
and end of a capture. One result on an AMD Ryzen 7 3800X virtual machine with 12
threads, shared with other work, from the build above:

| Case, 2,500 frames each | Median off | Median on | 99th percentile off | 99th percentile on |
| --- | --- | --- | --- | --- |
| No fault | 224 µs | 238 µs | 987 µs | 1,293 µs |
| CPU fault | 274 µs | 286 µs | 1,728 µs | 2,311 µs |
| Drawing fault | 278 µs | 275 µs | 2,236 µs | 2,377 µs |
| Allocation fault | 282 µs | 292 µs | 2,490 µs | 2,097 µs |

The median grew by at most 14 µs for about 25 samples in a frame. The other
numbers differ more between two runs of one case than between off and on.

## Gaps

- No GPU time from a real device has been checked. Headless Chrome on the
  test host offers no timer query. The test uses a fake device clock with late
  answers and a break.
- The traces of Studio projects and of the 3D renderer do not exist yet. Their
  hosts can use the same package.
- The tool has run on Linux only. The page has run in Chrome only.

## Test

```sh
blood test traces murmuration traceweb --engine native --release
python3 traces/web/browser_test.py target/trace
```

The browser test needs Playwright and Chrome.
