# Indexed instances

A standalone headless measurement for Framewake #74. Blood builds the mesh,
moves each tile and checks every pixel. The two hosts submit the same data
and shader bodies. This isolates draw submission for one mesh and one
material. The scene has no depth, lighting, textures, culling or presentation.

## Reproduce

Start here on Linux x86-64 with Blood 0.0.25, wasm-ld, a C11 compiler,
Python 3, GNU timeout, SDL2 with offscreen support, OpenGL 3.3 core, Node,
Playwright available to `require("playwright")` and Chrome with WebGL 2.

```sh
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2 LP_NUM_THREADS=2
blood check
blood lint
blood test --engine native
blood test --engine native --release
python3 test_report.py
./build.sh
env -u DISPLAY python3 test_native.py
env -u DISPLAY ./run.sh
```

The build links the installed runtime sonames and writes to ignored
`target/`. Keep `instances` beside `tiles.so`. The browser test runs
`instances.html` from disk in sandboxed offline Chrome. It needs no server.
The page embeds Wasm and exposes `run()` for the test harness. Check both
renderer names in the report before comparing runs. The native failure test
uses temporary preloaded stubs to force program, shader and readback errors.

Finish the build before starting a run. The script copies the packages into
a temporary directory and runs those copies sequentially with 60 and 90 second
limits. GNU timeout sends SIGKILL two seconds after SIGTERM if the probe
is still running. Each probe does 42 readbacks. Both probes must exit
successfully and pass validation before the script atomically replaces
`target/measurement.json`.
It holds both raw sample logs in nanoseconds and the sizes of the copied files.
The evidence for each host includes its renderer and verified RGB8 format
without multisampling. Native records the GL version and peak process RSS
in KiB. Web records the Chrome version and Wasm linear memory size in bytes.
These memory measurements cover different resources.
An interrupted run leaves the previous measurement intact. Run `python3 report.py`
to check pairing and print the saved evidence, medians and sizes, even after
a rebuild. Older measurements show `evidence unavailable` for missing details.

## What is measured

- Each 16 × 16 cell contains a moving 10 × 10 tile. Its 66 vertices and
  300 u16 indices form 100 triangles. Each covers one sample. Integer x/y
  translations and a two-byte ID occupy four floats per instance. Motion
  repeats every five ticks. Each path warms up at ticks 0–1 and measures
  ticks 2–6. The first path alternates each tick.
- The baseline sets a constant vertex attribute and draws once per tile.
  Instancing streams the same records in one buffer update and draws once
  with divisor one. Per frame the baseline sends 160, 16,000 or 160,000
  bytes as attribute values. Instancing uploads the same number of buffer
  bytes. These are API payloads. Driver copies and command overhead are unknown.
- Both use a 1600 × 1600 viewport with scissor and readback rectangles of
  160 × 16, 1600 × 160 and 1600 × 1600. After each draw sequence Blood checks
  the entire rectangle, including borders, against the tick and ID independently
  of the uploaded data. SDL requests and checks eight bits per RGB channel
  and zero multisample buffers and samples. Tests corrupt a single sample,
  ID and tick.
- Build measures the Blood frame call. CPU submission measures elapsed time
  from the first attribute update through the last draw return, including any
  driver stalls. GL time uses TIME_ELAPSED around submission. WebGL requires
  EXT_disjoint_timer_query_webgl2. A missing timer or disjoint sample yields
  `n/a`. The through-read interval starts with submission and ends when RGBA
  readback returns. It includes synchronization and 1024 bytes per instance.
  Clear, setup and pixel checks are outside all intervals. Intervals overlap.
  A zero median prints as `<clock`.
- Both hosts sample the calling thread's Blood `std.perf` counters immediately
  before the build clock starts and after the through-read clock stops. This
  covers generation, submission and readback. Timer retrieval and pixel
  verification follow the second snapshot. Counter reads are outside the
  timings. The counters exclude C, JavaScript, drivers and other threads.
  Before warmup, each host requires a Blood vector allocation and clone to
  increase all three counters.

## Evidence from 28 December 2026

Release Blood 0.0.25 and C -O2 on a shared Linux KVM guest with 12 Ryzen
7 3800X vCPUs. Both renderers used software. SDL requested GL 3.3 and got
Mesa 26.2.4 llvmpipe GL 4.6 core with two workers, RGB 8/8/8 and no
multisampling. Chrome 159.0.8154.112 used
ANGLE SwiftShader. Every pixel check passed on both paths. As a negative
control, reducing the instanced index count from 300 to 297 made both hosts
reject the first incomplete frame. A native build requesting four samples
got one multisample buffer with four samples and stopped before drawing.

Median milliseconds, **individual draws / one instanced draw**. Chrome
showed 0.1 ms clock steps. Its zero medians appear as <0.1 below.

| Host | Instances | Triangles | CPU submit | GL timer | Through readback |
|---|---:|---:|---:|---:|---:|
| SDL | 10 | 1,000 | 0.065 / 0.060 | 0.00002 / 0.00003 | 0.232 / 0.182 |
| SDL | 1,000 | 100,000 | 13.29 / 13.06 | 0.197 / 0.210 | 18.59 / 17.63 |
| SDL | 10,000 | 1,000,000 | 87.42 / 74.25 | 68.26 / 59.98 | 94.28 / 85.42 |
| Web | 10 | 1,000 | <0.1 / <0.1 | unavailable | 0.7 / 0.5 |
| Web | 1,000 | 100,000 | 0.3 / <0.1 | unavailable | 16.7 / 15.5 |
| Web | 10,000 | 1,000,000 | 1.4 / <0.1 | unavailable | 206.6 / 221.9 |

At one million triangles the native instanced median was lower through readback.
Chrome spent less time submitting but took longer through readback. Five samples
on shared CPUs cannot establish a speedup. The tiny llvmpipe timer readings
show why its query alone cannot account for CPU rendering. No hardware GPU,
mobile device or sustained frame rate was measured.

- Native peak process RSS was 241,448 KiB. Wasm linear memory stayed at
  11,468,800 bytes after setup. Each host reserves 160,000 record bytes and
  10,240,000 readback bytes. GL buffer storage is 1,128 static mesh bytes plus
  160,000 stream bytes. Framebuffer, driver and total browser memory are unmeasured.
- Each host recorded zero Blood heap allocations, allocated bytes and buffer
  copies across its 30 warmed samples. The positive control passed on both.
- Uncompressed local packages total 153,120 bytes native (26,936 executable
  plus 126,184 library) and 17,612 bytes offline HTML (includes 8,248 bytes
  of Wasm before base64). These include the counter control. System libraries,
  browser and test runner excluded.
