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

Version 1 stores each frame as an array in `frames`. Times are milliseconds.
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
nearest-rank median, p95 and maximum for each column. The interval count
above 1000/60 ms measures uneven host pacing against a 60 Hz budget.
Host, swap and GPU work can overlap. Do not add these columns or compare
different resolutions as if the workloads were identical.

The probes stop after 32,768 frames or 90 seconds. A stalled browser
can handle its timeout only when it next runs JavaScript. They cannot
measure light from a panel, actual presentation time or input latency.
Use a synchronized external input and optical measurement on physical
hardware for those tests.
