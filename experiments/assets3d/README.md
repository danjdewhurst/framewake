# Parcel deck · Blender to offline assets

**Adopt build-time conversion for the next experiment. Revise before production.**
Keep GLB, PNG decoding and authoring metadata outside the runtime. Ship
validated local meshes, placements, texels and a separately versioned
collision contract. Load them through one Blood API on both hosts. The
fixture exercises #79 independently of the 2D workspace. It follows #76's
axes, authored IDs and simulation units. It uses a small software inspection
view in place of the #74 GL hosts to isolate import errors from GPU variation.

![After · offline Chrome](after/chrome.png)

[After · Linux framebuffer](after/original.png) · [After · touch, revised mesh](after/mobile.png)

## Reproduce on Linux x86-64

Start here with Blood 0.0.25, wasm-ld, Python 3.11+, uv, Bash, coreutils,
taskset and Chrome. Use a C11 compiler and curl for the optional cgltf
comparison. The following setup needs network access once. Wheels are
pinned by SHA-256 for CPython 3.11 on glibc x86-64. The private directory
holds the interpreter, Blender module, Playwright and all build products.

```sh
export D=$(mktemp -d "$HOME/.cache/assets3d.XXXXXXXX")
export UV_PYTHON_INSTALL_DIR="$D/python" UV_CACHE_DIR="$D/uv"
uv venv --python 3.11.18 "$D/venv"
uv pip install --python "$D/venv/bin/python" --only-binary :all: \
  --require-hashes --index-url https://pypi.org/simple -r wheels.txt
curl -fsSL https://raw.githubusercontent.com/jkuhlmann/cgltf/v1.15/cgltf.h -o "$D/cgltf.h"
bash run.sh
```

Omit curl to skip cgltf. The runner checks its hash before compilation.
Set CPUS to two allowed logical CPUs if 0,1 are unavailable. The script
limits Blood to two workers, checks and lints both packages, runs native
tests in development and release, builds native and Wasm libraries, and
checks the generated assets and offline Chrome. It uses aiq when installed.
Use normal Python assertion settings. Verification and timing stop early
if Python optimization disables assertions.

To replay offline, open `$D/out/deck.html` directly. It embeds both packs
and Wasm. Click, tap or press Enter on **Swap pointer**. For Linux, copy
`host.py`, `view.so`, `original.pack` and `visual.pack` together to a writable
directory and run `python3 host.py offline .` there. This uses the standard
library and writes two PNGs. No Blender, GLB, cgltf, display or server is
needed. The host assumes little-endian Linux x86-64. No live services run.

[Blender bpy 4.5.3 LTS](https://pypi.org/project/bpy/4.5.3/) is the official
GPL Blender build used only by the fixture author. The wheel download was
about 356 MiB. The pinned Linux wheel filename targets CPython 3.11.
Its internal `WHEEL` tag says `cp39-cp39`, so `uv pip check` reports a
platform mismatch. Import and all three exports ran with CPython 3.11.18.
This discrepancy needs resolution before wider distribution.
Playwright 1.56.0 (Apache-2.0) drives installed Chrome only
in tests. [cgltf 1.15](https://github.com/jkuhlmann/cgltf/tree/v1.15) is MIT
and stays in scratch storage. Retain its licence if distributed. Framewake
owns the converter, profile, tests, generated scene and pack reader. A
future importer maintainer must review exporter changes before repinning.
The existing draw PNG codec has a broader profile. This build-only reader
accepts one tightly bounded encoding so no image library crosses into Wasm.

## Authoring and compatibility

Run the exact exporter with `"$D/venv/bin/python" export.py "$D/out"`.
It resets the in-process scene. Use a fresh process. The operator in
[export.py](export.py) exports binary glTF 2.0 with +Y up, custom properties,
normals and UVs. Use metric metres, linked duplicates and a unique integer
`fw_id` in 1..2147483647 on every object, including parents. Preserve it
across renames and reordering. Never recycle an ID for an unrelated object.
Mark exactly one independent axis-aligned support box with Boolean
`collision=true`. Keep it out of visual geometry. Use opaque Principled
base colours or the generated nearest-filtered PNG with white tint.
Convert with the standard library alone.

```sh
python3 convert.py "$D/out/original.glb" "$D/out/original.pack"
```

* One default scene, connected forest of up to 64 nodes, TRS only. Blender
  (x, y, z) becomes (x, z, −y). Compose full parent matrices before rounding.
  Preserve reflections. Parent-only nodes are baked out. Only drawable and
  collision IDs survive. Names and mesh array positions have no identity.
* One embedded buffer, GLB ≤512 KiB and JSON ≤64 KiB. At most 16 meshes,
  64 accessors, 65 aligned tightly packed views and 16 materials. Each mesh
  has one primitive, ≤256 local vertices, float32 POSITION within ±16 m,
  unit NORMAL, TEXCOORD_0 in [0,1] and unsigned 16-bit triangle indices.
  At most 256 triangles after instancing. No skins, animation, compression,
  extensions, external files, sparse data or interleaving. The converter
  checks consumed fields and ignores descriptive bounds and PBR lighting
  hints. It does not certify arbitrary glTF conformance.
* Exactly one 32×32 RGB8 PNG with IHDR, one IDAT, filter 0, no interlace
  and IEND. Enforce CRCs and limit decompression to one byte beyond the
  expected output. Sample top-down sRGB pixels at the nearest texel.
  Ordinary re-encoded PNGs can fall outside this narrow export profile.
* FWA1 stores little-endian signed 32-bit words. Header words 0–10 are
  magic, exact word count, support ID, minimum XYZ, maximum XYZ, draw and
  mesh counts. Collision corners are in 36,000 units/m within ±50 m. The
  converter requires eight corners and two triangles sharing a diagonal
  on each of six faces. The box alone defines collision.
* Then 1,024 RGB words with red low, followed by sorted 14-word draws
  (ID, absolute mesh word offset, row-major 3×4 world affine). A mesh
  stores vertex and index counts, RGB, texture flag, eight words per
  vertex and local indices. Quantize vertex attributes and affine entries
  at 10,000 units per one, with matrix entries within ±32 and absolute
  quantized determinant ≥1,000,000. Reject collapsed triangles. Version
  changes require rebuilding from source. This format has no authenticity
  check or protection against valid but unintended content changes.

The converter writes a sibling temporary file and renames only after
conversion. The host supplies disjoint candidate and live buffers, at most
47,037 words each. On first load, every live word must be zero. A zero
length with any nonzero data is a corrupt pack (13). Serialize loads
between ticks. Blood validates the candidate and any live pack before
copying. A replacement must preserve the sorted draw IDs, their count
and all seven collision words. For a collision trial, check the intended
identities in the caller, then load into separate empty storage with fresh
state. Initial loading cannot compare identities across worlds.
Keep the old pack to undo a visual edit. Use the logical
length in word 1 after success. Bytes beyond it are unspecified. The ABI
requires exclusive mutable storage and a valid pack for stepping.

| Return code | Action |
| --- | --- |
| 0 | Use the accepted pack |
| 1–4 | Check version/length, support bounds, counts, colour or texture flag respectively |
| 5 | Check for duplicate or unordered draw IDs. Preserve each ID when replacing a live pack. |
| 6–7 | Fix singular or excessive transforms, or mesh offsets |
| 8–11 | Check mesh sizes, vertex attributes, triangle indices/area, or trailing words and mesh totals |
| 12–15 | Increase live storage, restore corrupt live data, start a collision trial, or reduce submitted triangles |

## Evidence and limits

On 28 December 2026, Blender I/O 4.5.48 exported three GLBs. The original
had nine nodes, five meshes including the support, seven draws referencing
four visual meshes, 84 submitted triangles and one grid texture. The 8×6 m
deck has a violet back-left and coral front-right corner. Cubes I and II
share a mesh beneath a rotated parent. II is mirrored. An asymmetric
orange pointer shows the visual edit. Blender makes names unique, so a
separate reimport deliberately duplicates all names and reverses the node,
root, child and mesh arrays with remapped references. The pack remained
byte-identical. The original pack SHA-256 was
`5ec6ef752539db1ec42dfb53936669b534f80d050cd3f050722a2d700a20dd88`.

[verify.py](verify.py) checks expected matrices, shared offsets, texels,
malformed chunks, hostile lengths and indices, non-finite coordinates,
cycles, missing geometry, extensions, external resources, bad PNGs and
capacity limits. Texture indices must be integers. JSON `false` cannot
select the first texture. Native tests reject every shorter prefix of a
small pack.
Rejected replacements preserve the full live buffer. A falling point
starts at 1 m and accelerates by −100 units/tick². Changing the pointer
before tick 13 preserved tick, Y, velocity and support ID after **every
tick 1–600** against the original and an independent formula. Landing
occurred at tick 27. A fresh trial raised support by 0.25 m and landed
at tick 23. This exercises a synthetic vertical rule only.

Sandboxed headless Chrome 159.0.8154.112 in offline mode requested only
the file URL. All 640×448 RGBA pixels matched Linux at initial load, click,
keyboard and touch. Desktop 840×660 and mobile 360×480 fit without overflow.
On both hosts, replacement rejected a bad final index, corrupt live data,
added, removed and changed draw IDs and a collision-only change. Each
rejection left live storage intact. For each run, Linux and Wasm agreed
on all four fields and matched the reference formula at ticks 1–600. These are
software framebuffer comparisons. GPU, driver, Windows, macOS, other
browsers, parallel simulation, checkpoint spikes and larger scenes remain
untested. No production package or 2D behavior changed.

The inspector interpolates vertex lighting across smooth faces. In a
single-triangle control with one up-facing and two horizontal normals,
cycling the starting index changed 60,096 pixels with the old first-corner
rule and zero with interpolation. The flat faces of the deck retained
their exact pixels. [Before](lighting-before.png) · [After](lighting-after.png)

### Costs

Ubuntu 26.04.1 x86-64 VM, Ryzen 7 3800X, Python 3.14.4 harness, Blood
0.0.25 release cdylibs, GCC 15.2 C11 -O2 -fPIC, wasm-ld 21.1.8. One
calling thread. Median of nine batches after 20 warmup calls. Each batch
ran 200 calls or 20 full conversions. Timings include Python dispatch,
FFI where applicable and result checks. Inputs were resident. File I/O,
Blender startup, rendering and compilation were excluded. Peak RSS covers
the whole fresh Python process per row including imports and setup.

| Work on original | µs/call | Peak KiB | Allocations / requested bytes per call |
| --- | ---: | ---: | ---: |
| Blood GLB query | 7.661 | 17,600 | 16 / 11,288 |
| cgltf GLB query | 33.990 | 17,624 | 73 / 42,649 |
| Python full conversion | 1,588.163 | 21,772 | unknown |
| Blood pack validation | 1.567 | 17,620 | 0 / 0 |
| Blood compatible replacement | 3.071 | 17,616 | 0 / 0 |

Both [parser probes](probe) sum the same 180 indices to 2,070. Blood
decodes selected JSON fields and reads contiguous indices. cgltf builds
a richer graph and calls cgltf_validate. Neither probe produces a usable
scene or checks the complete authoring contract. Only full conversion
compares every output byte. The replacement baseline also checks the live
pack and explicitly writes 8,244 bytes. Blood std.perf reported zero
buffer copies for all three Blood rows. It excludes those explicit writes
and other threads. cgltf uses counted allocator callbacks. C and Python
copy counts are unknown. Do not infer a general parser ranking.

The original GLB was 9,492 bytes. Its pack was 8,244 bytes. The native
library was 95,224 bytes, Wasm 12,058 bytes and both variants in one
HTML file 41,256 bytes. With warm caches on a shared host, the native
Blood build took 1.06 s, Wasm 0.51 s, the parser 0.17 s and cgltf 1.49 s. These include queue wrapper overhead. Cold build costs are
unknown. Keep the converter replaceable. Revisit broader PNG support,
validation of real artist exports and shared rendering before promotion.
