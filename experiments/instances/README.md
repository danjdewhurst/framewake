# Indexed instances

A standalone headless measurement for Framewake #74. Blood builds the mesh,
moves each tile and checks every pixel. The two hosts submit the same data
and shader bodies. This isolates draw submission for one mesh and one
material. The scene has no depth, lighting, textures, culling or presentation.

## Reproduce

Build both hosts here on Linux x86-64 with Blood 0.0.25, wasm-ld, Bash,
GNU coreutils (including timeout), a C11 compiler, SDL2 with offscreen
support and OpenGL 3.3 core. The build uses Blood to pack the web page
and shaders. The measurement and test scripts also need Python 3, Node,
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
| SDL | 10 | 1,000 | 0.063 / 0.058 | 0.009 / 0.009 | 0.141 / 0.137 |
| SDL | 1,000 | 100,000 | 11.16 / 10.49 | 0.122 / 0.099 | 14.38 / 13.59 |
| SDL | 10,000 | 1,000,000 | 92.33 / 89.51 | 79.38 / 76.88 | 96.86 / 94.19 |
| Web | 10 | 1,000 | <0.1 / <0.1 | unavailable | 0.5 / 0.4 |
| Web | 1,000 | 100,000 | 0.3 / <0.1 | unavailable | 15.3 / 13.4 |
| Web | 10,000 | 1,000,000 | 1.0 / <0.1 | unavailable | 151.1 / 135.3 |

At one million triangles a single instanced draw had a lower through-read
median on both hosts in this run. Neither met 16.67 ms including readback.
Five samples on shared CPUs cannot establish a speedup. The llvmpipe
query alone cannot account for CPU rendering. No hardware GPU, mobile
device or sustained frame rate was measured.

- Native peak process RSS was 207,736 KiB. Wasm linear memory stayed at
  11,468,800 bytes after setup. Each host reserves 160,000 record bytes and
  10,240,000 readback bytes. GL buffer storage is 1,128 static mesh bytes plus
  160,000 stream bytes. Framebuffer, driver and total browser memory are unmeasured.
- Each host recorded zero Blood heap allocations, allocated bytes and buffer
  copies across its 30 warmed samples. The positive control passed on both.
- Uncompressed local packages total 153,280 bytes native (27,096 executable
  plus 126,184 library) and 17,856 bytes offline HTML (includes 8,248 bytes
  of Wasm before base64). These include the counter control. System libraries,
  browser and test runner excluded.
