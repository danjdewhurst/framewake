# Inspect a deck in 3D

Open a local [FWA1 pack](../assets3d/README.md) to see how its colours,
texture and scale look through [Gantry’s graphics path](../gantryart/README.md).
Blood validates the deck, fits the camera and prepares the triangles.
The Linux and web viewers use the same shaders. No server, account or
Blender installation is needed.

![After · The lighthouse in the offline viewer](after/light-1280.png)

## Run offline

Build on Linux x86-64 with Blood 0.0.25 and its notices, Clang, a C11
compiler named `cc`, `wasm-ld`, GNU coreutils, SDL2 2.0.5+
and the OpenGL runtime. The build runs the importer under `~/.cache`.
Use a new directory in an existing parent. From
the repository root, run

```sh
bash experiments/deckview/build.sh ./decks
./decks/deckview
```

The native viewer needs an OpenGL 3.3 core context. Keep `deck.so`
beside the executable. For the web viewer open `decks/deckview.html`
directly in a browser with WebAssembly and WebGL 2. The single file
includes both samples, the renderer and the notices under **Controls**.

| Action | Linux and web |
| --- | --- |
| Select lighthouse or parcel deck | Press **1** or **2** |
| Orbit | Drag or use the arrow keys |
| Zoom from 25% to 400% | Scroll or press **+** or **−** |
| Reset the camera | Press **R** |
| Replace the deck | Drop a single `.pack` on the viewer |

Linux also accepts a path at launch, for example
`./decks/deckview ./decks/original.pack`. Press **Esc** to quit.
The web viewer adds a file picker and pinch zoom. Dropping a bad pack
keeps the current model, texture and camera. Both viewers reject
multi-file drops as a unit. Opening a valid pack
resets the camera. The viewer never writes to the source file.

The grid sits below the visible geometry. It cannot tell you where the
player will land. The [asset test](../assets3d/README.md) changes only
the collision surface between the visual and trial packs. They look
identical here, but a falling point lands at tick 27 and 23 respectively.
The game and its recordings are independent of this viewer.

## Check and measure

Both commands also need Node with WebAssembly, Mesa with offscreen SDL2,
Chrome, Python 3.11 or later, `uv` and an offline cache of Python
Playwright. No display is needed.

```sh
bash experiments/deckview/build.sh --check
bash experiments/deckview/build.sh --bench
```

Both commands use a private directory in `~/.cache` and remove it on exit. They
convert four local GLBs with the [Blood importer](../assets3d/README.md),
check the source and pack digests, and build
native and WebAssembly release libraries. The check also runs Blood
check, lint and the development, release and guarded release tests.

The [independent calculation](oracle.py) derives each indexed vertex
from integer matrix products and solves for the transformed normal.
It checks the positions against the fitted centre and one common scale.
Six poses per pack cover perspective, tall and wide surfaces, an
underside view and zoom. The [Wasm host test](wasm_test.mjs) compares
each used frame byte and every texel to native output, then tries to
replace a working deck with invalid input.

The [graphics test](play_test.py) compares a 960 × 720 Linux RGB capture
with an offline Chrome readback for four packs and a synthetic chart.
It requires identical frame bytes and checks 20 interior samples against
independent colour and perspective calculations on each host. Across
the full image fewer than 2% of colour channels may differ by more than
two levels. This allows for antialiasing at edges. The test also covers
file replacement, context loss, resizing, a 16-bit WebGL depth attachment,
touch controls and scrolling.

For a single capture use
`SDL_VIDEODRIVER=offscreen ./decks/deckview --test ./decks/original.pack parcel.ppm`.
Use a new filename. This runs the native control checks, resets the
view and writes a binary RGB PPM.

## Frame contract

Both exported functions take a pointer and an element count for each
slice. Keep storage disjoint. Pass the exact length of the little-endian
pack in signed 32-bit words, up to 47,037. Both functions validate all
of FWA1 before writing. A rejected call leaves the supplied output intact.

- `deck_texture(pack, words, rgba, 1024)` returns true on success. Upload
  the 32 × 32 opaque RGBA8 pixels on open and after context restoration.
  The first row is the top of the image. Sample at the original UVs with
  nearest filtering and clamp-to-edge addressing.
- `deck_frame(pack, words, camera, 4, out, 7712)` returns the vertex count
  or zero on failure. Reserve 30,848 bytes once. Use the first 32 floats
  for the Gantry uniforms. Upload the next `count × 10` floats as triangles.
  There are at most 768 vertices. Material 0 uses RGB. Material 10 carries
  U, V and zero in the three colour lanes. Its UVs require perspective
  interpolation.

Pass four finite floats. The viewers start with `[2.1, 0.56, 1, width / height]`.
Yaw and pitch are radians with absolute limits of 6.284 and 1.571.
Positive pitch looks down. Zero yaw looks along +X. Zoom spans 0.25 to 4.
It changes the focal length. Aspect spans 1/64 to 64.

The camera targets the centre of the bounds of all referenced positions.
The diagonal fits inside a sphere of radius one. This keeps orbit distance
constant through a rotation and fits every corner at 1×. Blood applies
the inverse transpose to normals, including the determinant sign for a
reflection. It centres the positions and subtracts the eye in f64 before
writing f32 vertices. The grid reads the fitted visual half extents at
float offsets 20–22. Neither the support ID nor the collision box moves
the camera. Use the [landing test](../assets3d/README.md) for collision.

## Cost of preparing a frame

On 29 December 2026 a shared Linux x86-64 Ryzen 7 3800X VM ran the native
Blood 0.0.25 release library on one logical CPU. Python 3.14.4 measured
the median of nine batches of 500 calls after 32 warmups. Each result
includes the FFI call, pack validation and output writes. The frame and
texture calls are separate. File reads, comparison after each batch,
GPU uploads and presentation are outside these times.

| Pack | Vertices | Frame | Texels |
| --- | ---: | ---: | ---: |
| Parcel | 252 | 9.59 µs | 1.90 µs |
| Breakwater light | 750 | 25.97 µs | 3.68 µs |

Both functions have guarded budgets of zero Blood heap allocations and
zero buffer copies on the calling thread. The largest draw still writes
30,848 bytes. Opening a file also copies the candidate into Wasm memory.
The two pack slots let the host reject a candidate without losing the
current deck.

## Cost of drawing a deck

On the same VM the release viewers drew the default pose at 960 × 720
in software. These are mean times in microseconds. Linux used llvmpipe
with LLVM 22.1.2 for 4 warmups and 32 measured frames. Chrome
159.0.8154.112 used SwiftShader for 8 warmups and 64 measured frames.
Each run checked the final image against the initial image.

| Host | Deck | Prepare | Submit | Wait |
| --- | --- | ---: | ---: | ---: |
| Linux | Parcel | 16 | 73 | 1,862 |
| Linux | Lighthouse | 37 | 119 | 1,880 |
| Chrome | Parcel | 31 | 105 | 56,434 |
| Chrome | Lighthouse | 58 | 144 | 71,280 |

Preparation times the call into Blood with a resident pack. Submission
includes the vertex upload, the model and the grid. The wait forces
completion with `glFinish` on Linux and a one-pixel readback in Chrome.
Both can include scheduling delays on this shared machine. The web
timer is coarse. Neither host measured scanout or physical GPU time.
Interactive viewing does not request a readback on each draw.
