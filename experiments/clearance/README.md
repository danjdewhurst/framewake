# Clearance

A moving platform carries a courier through three gates. At boundary 63
the courier is inside the loading bay. At 64 the bay no longer exists.
The recording still identifies the trigger that the courier left.

## Open the inspector

Use the [repository toolchain](../../README.md#quick-start), Bash and
`wasm-ld`. Run from the repository root. Choose a new output directory
with an existing parent.

```sh
mkdir -p target
bash experiments/clearance/build.sh target/clearance
```

Open `target/clearance/clearance.html` locally in a WebGL 2 browser.
Keep `NOTICES.txt` with it. The viewer includes the recording code,
shaders and scene. It needs no server, asset download or account.

![After, the courier enters the loading bay](views/transfer-after.png)

## Reproduce the exit

1. Select **Enter 47**. The **Captured** panel shows the arrival event
   for trigger 32. The platform is body 11. Step forward once for
   `Stay`.
2. Select **Exit 64**. The scene and the query omit the deleted bay.
   The captured exit retains ID 32. Step back one tick to see the last
   occupied boundary. Turn off **Overlays** and repeat.
3. At 47, set **Width** to **2.8 m**. Select **Record trial**. The
   courier is already inside at 47. The rail and rider follow the same
   path. Select **Exit 38**. The courier exits the entry gate and
   enters the bay at the same boundary. Select **Service · 4**
   and record again. The rider accepts
   layers 1 and 2, so both bay markers disappear.
4. Select **Restore original**. The original recording opens at the same
   boundary. This discards the trial. A failed replacement keeps the
   active recording. A failed draw restores the last successful query,
   camera and boundary. If the redraw also fails, the picture stays
   hidden until the next successful draw. Reloading starts with the original.

Drag the picture to orbit or focus it and press A or D. Press Space to
play or pause. Use the left and right arrow keys to step. The slider
selects any of the 121 recorded boundaries. Playback uses elapsed time
at 60 ticks per second. A slow display can skip presentations.

## Explain a hit

**Spatial query** reconstructs the scene at the selected boundary.
The layer mask, self-exclusion switch and result limit affect this
query only. They leave the captured trigger events intact.

- **Ray** runs from the courier's centre towards the end stop. At 47,
  the courier rejects itself and the scanner fails the mask. Enable
  **Service** to include the scanner.
- **Sweep** moves the courier's box along that straight line. Contact
  with a face counts, including the supporting platform at zero.
  At 47 with the default filters, set **Limit** to 1. The two lists
  retain one hit each. Four more intersections do not fit.
- **Overlap** tests the courier's box at rest. The yellow belt marks
  the volume. Touching the platform gives no positive overlap.
  Clear **Exclude courier** to include the courier's own box.

Each list sorts by first contact along the path, then by ID. Percentages
are rounded for display. Point at a row to see its exact fraction.
Green and red edges identify listed hits and rejections. Grey includes
misses and omitted results. A limit of zero keeps the totals only.
The [controller guide](../../controller3d/README.md#inspect-a-boundary)
describes the query and event contracts.

## Reproduce the checks

Install Chrome and cache Python Playwright for `uv` before disconnecting.
The script uses the local compiler, `uv run --offline` and sandboxed
headless Chrome. Give it a different output directory.

```sh
bash experiments/clearance/build.sh --check target/checked-clearance
```

The [recording](take.blood) advances the real controller. Its
[tests](take_tests.blood) check every transition on the original run
and continue from nine checkpoints using the saved actor, bay presence and inside IDs.
The [inspector](inspect.blood) exports 112 words per query. Words 0–47
represent the recording and setup. The rest describe the reconstruction.

The [host check](check.py) compares all 112 words from Linux and Chrome
for 2,904 queries across four recordings. Chrome visits the boundaries
out of order. Both hosts generate geometry with overlays off and on.
The check compares recorded data, query results and event order across
hosts after each overlay mode, including the two events at 38 with a
truncated results list. Pixel checks cover browser orbit, overlays,
failed seeks, failed shape changes and failed replacement.
There is no Linux window or cross-device image claim for this viewer.

### Existing controller workload

On a shared 12-vCPU Linux x86-64 VM with a Ryzen 7 3800X, we compared
Blood 0.0.25 native release builds of the [3,600-tick reference](../physics3d/baseline/README.md)
before and after the controller change. Each pair used the same inputs.
We alternated the order and discarded two warmup pairs. The ten measured
pairs produced the same 5,231,820 bytes. Median stepping time rose from
4.649 to 4.694 ms per run. Recording went from 4.809 to 4.796 ms.
A batch of 10,000 checkpoint round trips went from 3.703 to 3.695 ms.
The simulation thread reported zero heap allocations, heap bytes and
buffer copies. These figures cover the existing controller workload. They exclude the new
inspector, browser and rendering.
