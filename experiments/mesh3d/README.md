# Compare a mesh update with a full rebuild

This experiment uses [geometry3d](../../geometry3d/README.md) with two
recorded jumps. It runs in an isolated workspace. It changes neither game
and adds no dependencies to the 2D workspace.

- **Gantry** draws the original block and beam stream, then draws the
  same triangles through `Mesh.publish_stream`. The experiment reuses
  the game's scripted course, camera and shaders.
- **Skyhook** uses the four-tick grace run with a press at input 265.
  A visual grid below the jump shows the rider's downdraft. It has no
  collision or simulation effect. Both paths publish the normal game
  stream. One also rebuilds the entire indexed grid every frame. The
  other retains the grid and replaces only the rows touched by the old
  or new downdraft.

## Run both checks

Use Linux x86-64 with Bash, GNU coreutils, Blood 0.0.25, Clang, a C11
compiler, `wasm-ld`, SDL2 with the offscreen driver, Mesa software GL
and Python 3.10 or later. The browser check uses Chrome with WebGL 2,
WebAssembly and typed array Base64 support, plus `uv` with Playwright
already cached. From the repository root, use a new directory.

```sh
set -eu
export BLOOD_OFFLINE=1
out=$(mktemp -d "$HOME/.cache/meshes.XXXXXXXX")
printf '%s\n' "$out"
bash experiments/mesh3d/build.sh "$out/build"
timeout 180 uv run --offline --no-project --with playwright python -IB \
  experiments/mesh3d/verify.py "$out/build" "$out/results"
```

The build checks and lints the temporary workspace and runs the mesh
and host tests in development, release and guarded release builds.
The probe reads [Gantry's snapshot](../gantry/view.blood) directly.
[One adapter](adapters/gantryart.blood) joins the art package in this
workspace and calls the same frame function as the host-only export. All game code, shaders and test inputs come from
the checkout.

Open `build/meshes.html` directly to see the two WebGL 2 results without
a server. The page runs the comparison on load. For Linux alone run the
following in the same shell. The executable looks for `mesh.so` beside it
and writes five bottom-up RGBA8 captures in the working directory.

```sh
mkdir "$out/linux"
(cd "$out/linux" && env -u DISPLAY SDL_VIDEODRIVER=offscreen \
  LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=2 "$out/build/meshes")
```

## What the verifier compares

Both hosts select Gantry boundaries 24–51 and Skyhook boundaries 260–287.
The first four selections in each game warm both paths. Each pair uses the
same selection. The draw order alternates. The verifier checks the selected
boundary, actor minimum XYZ, draw counts and upload ranges between Linux
and Wasm. It compares the complete non-indexed game stream, including the
camera header, and all 640 × 360 RGBA pixels **within each device** at
every boundary, including warmup. It checks the grid bounds, selected
corners, all packed attributes and the index list after a rejected edit.
It rejects a stale mesh key after reuse and a stale host handle after
reopening. Both hosts delete and check the GL objects.

The [grid](net.blood) has 48 × 48 cells, 2,401 vertices and 13,824 u32
indices. The shader reads UVs, a floating-point pressure and a 32-bit
integer stripe attribute. Separate CPU staging arrays and GPU buffers
keep the full rebuild from repairing a missing update. Both hosts compare all
13 packed words per vertex and the complete index list after each pair.
A browser control skips the first candidate index copy. It must fail
at boundary 260 and release the GL objects. The first frame uploads everything.
Later patches submit 19 or 20 complete rows and zero indices. Bounds
still scan the complete set of positions.

`results/results.json` holds all samples and medians. Each host saves
the Gantry writer reference and mesh image at 36, and the Skyhook
original, full rebuild and patch at 272. The PNG names start with
`linux-` or `web-`. The verifier also saves page captures at 1,440,
390 and 320 CSS pixels. The two selected candidate images must differ
between devices by less than two levels on average per RGB channel.
Individual pixels can differ substantially at edges. The remaining
boundaries have no cross-device pixel comparison.

## Reference views

| Gantry at 36, Linux writer | Skyhook at 272, WebGL 2 full rebuild |
| --- | --- |
| ![Courier leaving the freight lift](reference/gantry-linux.png) | ![Pilot above the deformed grid](reference/skyhook-web.png) |

Compare the [same Skyhook boundary without the grid](reference/skyhook-before.png).
The [comparison page](reference/comparison.png) shows both games with the
measurements from the same browser run.

## Measured costs

Blood 0.0.25 release on a shared Ubuntu 26.04 x86-64 VM reporting a
Ryzen 7 3800X. Linux used Mesa llvmpipe with LLVM 22.1.2 and two worker
threads. Offline Chrome 159.0.8154.112 used Vulkan SwiftShader. Each row
gives the median of 24 warmed draws. **Build** runs from the Blood frame
call through geometry generation, validation and host packing. **Frame**
starts at the same point and includes the clear, uploads, draws and
synchronous pixel readback. The measurements exclude seeking, comparison,
file I/O, the page layout and display presentation. Upload counts cover
vertex and index data, excluding uniforms.

| Device | Game and path | Build, ms | Frame, ms | Scene bytes | Grid bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| Linux | Gantry writer | 0.143 | 8.098 | 583,440 | 0 |
| Linux | Gantry mesh | 0.415 | 8.978 | 583,440 | 0 |
| Linux | Skyhook rebuild | 0.256 | 6.878 | 173,040 | 180,148 |
| Linux | Skyhook patch | 0.188 | 6.496 | 173,040 | 50,960 |
| Chrome | Gantry writer | 0.200 | 31.100 | 583,440 | 0 |
| Chrome | Gantry mesh | 0.500 | 32.950 | 583,440 | 0 |
| Chrome | Skyhook rebuild | 0.400 | 15.150 | 173,040 | 180,148 |
| Chrome | Skyhook patch | 0.300 | 15.400 | 173,040 | 50,960 |

The warm frames had zero Blood heap allocations, heap bytes and buffer
copies on the calling thread. A deliberate allocation and clone first
advanced all three counters. These counters exclude explicit writes into
reserved storage, JavaScript, SDL, GL and driver memory. The Gantry adapter
validates the stream, copies it into the slot and copies it back to the host
buffer. That extra work raised the measured build time on both devices.

The grid patch saved 129,188 upload bytes at the median. Timing varied
between runs. The patch reduced the Blood build time on both hosts.
Chrome took 0.25 ms longer through readback for the patch in this run. These software runs on a
shared VM cannot establish a general frame time improvement or a physical
GPU budget. All 56 frame pairs matched on each host. At the
selected boundaries the mean absolute Linux-to-Chrome RGB errors were
0.136 levels for Gantry and 0.143 for Skyhook.
