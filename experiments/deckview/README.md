# Deck frames

This experiment prepares a perspective view of a local [FWA1 deck](../assets3d/README.md)
in Blood. It uses the camera and vertex format of
[Gantry art](../gantryart/README.md). The current checks end at the
submitted vertices and texels. [#164](https://github.com/danjdewhurst/framewake/issues/164)
also tracks drawing the result on Linux and the web.

## Run offline

Use Linux x86-64, Blood 0.0.25, Clang, `wasm-ld`, Python 3.11 or later
and Node with WebAssembly. From the repository root, run

```sh
bash experiments/deckview/build.sh --check
taskset -c 2 bash experiments/deckview/build.sh --bench
```

For the timing run choose an available logical CPU. Both commands
use a private directory in `~/.cache` and remove it on exit. They
convert four local GLBs, check the source and pack digests, and build
native and WebAssembly release libraries. The check also runs Blood
check, lint and the development, release and guarded release tests.
Neither command needs a window, graphics driver or Blender.

The [independent calculation](oracle.py) derives each indexed vertex
from integer matrix products and solves for the transformed normal.
It checks the positions against the fitted centre and one common scale.
Six poses per pack cover perspective, tall and wide surfaces, an
underside view and zoom. The [Wasm host test](wasm_test.mjs) compares
each used frame byte and every texel to native output, then tries to
replace a working deck with invalid input.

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

Pass four finite floats. Start with `[1.1, 0.56, 1, width / height]`.
Yaw and pitch are radians with absolute limits of 6.284 and 1.571.
Positive pitch looks down. Zero yaw looks along +X. Zoom spans 0.25 to 4.
It changes the focal length. Aspect spans 1/64 to 64.

The camera targets the centre of the bounds of all referenced positions.
The diagonal fits inside a sphere of radius one. This keeps orbit distance
constant through a rotation and fits every corner at 1×. Blood applies
the inverse transpose to normals, including the determinant sign for a
reflection. It centres the positions and subtracts the eye in f64 before
writing f32 vertices. Neither the support ID nor the collision box moves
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
