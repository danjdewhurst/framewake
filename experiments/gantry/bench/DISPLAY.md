# Measure Gantry playback

This test plays the same 1,286 controls at 60 ticks per second on Linux and
the web. The courier collects all five cells and makes the delivery. Allow
about 22 seconds on a fast machine. A slow machine can take longer.

Both probes work offline. Keep each run in the foreground. Record the
device, OS, GPU driver, browser version, power mode, monitor refresh rate
and display scaling with your results. Include the build revision. Close
other graphics workloads. Repeat at least three times under the same
conditions. Check the renderer in every report. Software renderers such as
llvmpipe and SwiftShader can test the recorder. They give no evidence for a
physical GPU.

## Linux x86-64

Keep the two shared libraries next to the executable. Use a graphical
desktop with SDL2 and OpenGL 3.3 core. Use `--display-1080p` for the 1920 × 1080 budget run. The original
`--display-probe` mode needs 1280 × 720 drawable
pixels. Do not set a software renderer or an offscreen video driver when
measuring a device.

```sh
./gantry-display --display-probe > linux.json && python3 display_report.py linux.json
```

The host requests a swap interval of one. The report gives the interval
returned by SDL. This does not prove that swapping waited for refresh.
Check the buffering mode too. Even an offscreen single buffer can report
interval one. Escape, closing the window, loss of
focus or a changed drawable cancels the run. Discard redirected output
if the command fails.

### Repeated 1080p playback

Run this separately from the asynchronous benchmark. Use a Linux desktop
with a 1920 × 1080 drawable and readable `/proc/self/statm`. The argument
sets a minimum of 1 to 28,800 seconds of active playback. Every run
finishes at least two complete deliveries. Use `1` for a smoke test of
about 43 seconds. For eight hours, run

```sh
./gantry-display --soak-1080p 28800 > soak.json && python3 display_report.py soak.json
```

One process keeps the player, GL context and the original reference
views. Each delivery reloads the same demo and verifies all 1,286 ticks
and the saved recording. Playback uses the host clock. The soak waits
for `glFinish` after every swap to bound queued rendering, even when an
offscreen driver reports interval one. This limits overlap between CPU
and GPU. Use the ordinary display probe to measure asynchronous playback.

Each delivery has its own 90-second watchdog and 32,768-frame limit.
The host reuses that storage and flushes a JSON summary row after each
delivery. Only a successful exit produces a complete report. A failure
or interruption can leave partial output. No recording is written.

The `kind: soak` report includes startup frames. Each row reports the
following measurements.

- `active_ms` runs from the first frame start through the final GPU wait.
  The top-level elapsed time also includes reference preparation, restarts
  and reporting between deliveries. Allow extra time for the final delivery.
- Frame intervals include the gap when restarting. The first frame in
  the process has no prior interval. Each row counts intervals above
  1000/60 ms and stalls of at least 100 ms. The summary shows the worst
  per-delivery p95 and the longest frame through the GPU wait.
- `gpu_samples` counts accepted asynchronous timer queries. A software
  driver can return valid samples. The renderer class flags common
  software names and marks other devices unverified. Check the vendor,
  renderer, context and SDL driver. No report qualifies hardware.
- Process RSS in KiB is sampled before the first delivery and after each
  delivery. The reported peak takes the largest of those estimates and
  Linux `ru_maxrss`. Review the series after warmup. These values include
  driver memory in the process and exclude dedicated GPU memory. A stable
  sample or a short run cannot establish the absence of leaks.

## Browser

Open `display.html` in a browser with WebGL 2. Set the window size before
you select **Run test**. Leave the tab visible. After delivery, select
**Save JSON**. To inspect the file, use Python 3.10 or newer.

```sh
python3 display_report.py gantry-web.json
```

The canvas uses the game's resolution limits of 1920 × 1080 and at most
two device pixels per CSS pixel. Check the actual size in the saved file.
A hidden tab, interrupted context or change to the drawing surface cancels
the test. You can also select **Cancel**. A partial run has no download.

The renderer field can include the GPU model. Inspect reports before sharing.

## What the numbers mean

Before timing, each host opens the bundled four-tick grace recording and
indexes all 1,287 boundary views. The timed run loads the engine demo,
checks its saved bytes against the recording and advances with the normal
playback clock. Every reached boundary must match the indexed courier,
step and tile view. The last view must be boundary 1,286, cell mask 31 and
status 3. The saved bytes must still match. This checks playback against
the same build's reference. Use a retained observation for comparison
across builds.

The single-delivery version 1 report stores each frame as an array in `frames`. Times are milliseconds.
An unavailable measurement is `null`. The `samples` field is GL's
multisample count for the default drawing buffer. Only Linux reports
`double_buffer`. The browser handles buffering itself.

| Index | Recorded value |
| --- | --- |
| 0 | Last boundary reached before drawing. A frame can show the same boundary again or advance several ticks. |
| 1 | Time between successive frame starts. The first interval is unknown. |
| 2 | Elapsed host time from frame start through draw submission, including catch-up, comparison, scene preparation and timer bookkeeping. |
| 3 | Linux wall time inside the SDL swap call. The browser owns presentation and exposes no swap duration here. |
| 4 | Asynchronous GL elapsed time for the scene upload and draw. The Linux host also draws its HUD. Browser page layout and compositing are outside this query. |

Linux uses SDL ticks and pays up to eight ticks of debt in a frame. The
browser uses the animation frame timestamp and pays up to twelve. The
interval clock starts when the host begins the frame, so it also captures
scheduling delays. Neither probe forces completion to collect a timer.
Unavailable, busy, invalid and still-pending GPU samples stay unknown.
A disjoint browser clock invalidates previously collected GPU samples.

The summary excludes the first 60 frames. It reports sample counts and
nearest-rank median, p95, p99 and maximum for each column. The interval count
above 1000/60 ms measures uneven host pacing against a 60 Hz budget.
Host, swap and GPU work can overlap. Do not add these columns or compare
different resolutions as if the workloads were identical.

Each single-delivery probe stops after 32,768 frames or 90 seconds. A stalled browser
can handle its timeout only when it next runs JavaScript. They cannot
measure light from a panel, actual presentation time or input latency.
Use a synchronized external input and optical measurement on physical
hardware for those tests.
