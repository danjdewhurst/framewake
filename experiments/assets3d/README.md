# Check and build a Blender deck offline

Turn a small, static Blender export into a Framewake pack and check its
collision box. Both the converter and the native preview use Blood and
run offline. This is a build-time experiment for
[#162](https://github.com/danjdewhurst/framewake/issues/162), independent of the
2D engine. For an orbit camera and the same shaders as Gantry, open
the resulting pack in the [3D deck viewer](../deckview/README.md).
Use the [jump replay](../deckjump/README.md) to test the collision box
against recorded controls. The [Python reference kit](https://github.com/danjdewhurst/framewake/releases/tag/assets3d-v0.1.0)
includes the three parcel exports and the lighthouse.

This small FWA1 profile still caps each scene at 256 submitted triangles.
For larger static environments with shared meshes and material maps, use
the [FWS2 scene importer](../../scenery3d/README.md). For a character with a
skeleton and clips, use the [character importer](../../rig3d/README.md). Each
reader uses its own format.

![After · A red and ivory lighthouse on a quay with two mint arrows](after/beacon.png)

## Try a pack

On Linux x86-64 the [native converter kit](https://github.com/danjdewhurst/framewake/releases/tag/glb-v0.3.0)
contains `glb`, `asset-preview`, an [offline guide](../../release/glb.md)
and four examples. It uses the same importer and renderer as the source
builds below.

With a [source build of the Framewake CLI](../../scaffold/README.md#edit-game-assets-offline),
run `target/framewake assets glb check experiments/assets3d/fixtures/beacon.glb`
from the repository root. It supports the same `check`, `pack`, `build` and
`reimport` operations as the standalone converter below.

Run these commands in `experiments/assets3d` with Blood 0.0.25 and Bash
on Linux. The resulting converter needs neither Python nor Blender.
Replace `fixtures/beacon.glb` with your export when you are ready.

```sh
mkdir -p "$HOME/.cache"
D=$(mktemp -d "$HOME/.cache/assets3d.XXXXXXXX")
export D BLOOD_OFFLINE=1
(cd importer && blood build glb.main --release -o "$D/glb")
"$D/glb" check fixtures/beacon.glb
"$D/glb" build fixtures/beacon.glb "$D/light.pack"
```

**Check** runs the full conversion in memory. It writes no pack.
**Build** also writes a temporary file beside the destination, closes
it and renames it into place. Both print the same JSON for the same
input. Compare the SHA-256 values and byte counts to confirm which
source and pack you have. A successful build replaces an existing
regular file. Keep the old pack separately to undo a change. The output
directory must exist. The command rejects source aliases, directory-style
file names and symbolic link destinations. Invalid data or a failed write or rename leaves the
previous pack intact. Use a private directory with one writer.

The lighthouse has 18 nodes, 17 draws, 11 distinct visual meshes and
336 stored vertices. Linked duplicates count toward the 250 submitted
triangles. Support 190 spans `[-126000, -20160, -90000]` to
`[126000, 0, 90000]` at 36,000 units per metre. The pack is 18,156 bytes.
Its collision box and any parent-only nodes are absent from the draw list.

Use `"$D/glb" SOURCE.glb OUTPUT.pack` to build silently. Use
`"$D/glb" pack SOURCE.glb` to send the raw FWA1 bytes to standard output.
Use `build` when replacing a file. Shell redirection can truncate an
existing file before validation. Use UTF-8 file paths. Prefix a source file named `check`,
`build`, `reimport` or `pack` with `./`. Errors go to standard error with a nonzero
exit status. An error writing the report after a rename leaves the new
pack in place. The rename does not guarantee durability on power loss.

The independent [Python converter](convert.py) still accepts `check`,
`build` and the two-path form. To compare native output with the
reference without installing a browser or Blender, run
`python3 -EB test_importer.py "$D/glb"`. This checks pack bytes, JSON
reports, rejected input, aliases and failed publication.

## Reimport a changed export

Use the source build above and a private directory with one writer.
The published 0.2.0 and 0.3.0 kits predate this command. Keep the source GLBs
and the output on local storage. The converter copies a changed pack to an independent
backup before replacing it.

```sh
"$D/glb" reimport fixtures/original.glb "$D/parcel.pack"
"$D/glb" reimport fixtures/original.glb "$D/parcel.pack"
"$D/glb" reimport fixtures/visual.glb "$D/parcel.pack"
"$D/glb" reimport fixtures/trial.glb "$D/parcel.pack"
```

Read `status` and `collision` in the JSON output. The first call creates
the pack. The second reports `cached` and skips conversion. The third
reports `updated` with the `same` collision box. The fourth reports
`updated` with `changed` collision. The comparison covers the support
ID and its six bounds. An edit that produces identical pack bytes
reports `unchanged` and keeps the existing file in place.

Each conversion records the source and pack SHA-256 values in a sibling
named `OUTPUT.glb-v1-SOURCE_SHA256`. The converter hashes both files
before reusing a receipt. A missing receipt triggers a fresh conversion.
Trust only receipts from your own build directory. Use `check` for an
unconditional validation. A conflicting receipt stops the import. Move
it aside to rebuild. You can remove old receipts when no import runs.

When pack bytes change, the converter keeps the previous bytes at
`OUTPUT.PACK_SHA256.pack`. The JSON `backup` gives that path. Open it
in the deck viewer to inspect the previous revision. To undo the last
step and keep the trial too, reimport the earlier source.

```sh
"$D/glb" reimport fixtures/visual.glb "$D/parcel.pack"
```

Keep the backups you need and remove others explicitly. A backup
preserves the exact prior bytes, even if an outside edit damaged them.
The importer checks the old header and length. The viewer validates the
entire pack. Invalid GLB data, occupied backup names with different bytes
and failed publication leave the active pack intact. Do not hard-link the
active pack to its backup. Reimport rejects that alias. As with `build`, a
report write can fail after a successful rename.

## Preview with Blood

Continue in `experiments/assets3d` after building `light.pack` above.
On Linux x86-64, use Blood 0.0.25, Bash, GNU sed and GNU coreutils to build
the standalone previewer from the checkout. It uses the engine’s PNG
encoder. It needs no Python interpreter or shared `view.so` library.

```sh
bash preview.sh "$D/preview"
"$D/preview" preview "$D/light.pack" "$D/light.png"
```

The preview creates a new 640 × 448 PNG. Both commands require a new
output name on a filesystem that supports hard links. The previewer
refuses existing files and symbolic links at the output path.
The default view stays fixed at the origin so you can compare positions
between exports. If part of the model is missing, use the source build
to centre all visible meshes and leave at least 24 pixels of margin.

```sh
"$D/preview" preview --fit "$D/light.pack" "$D/framed.png"
```

The camera keeps its angle and scales both axes together. It ignores
unused vertices and the collision box. An edge-on face can still disappear.
Use the fixed camera to see a translation that fitting would hide.

![Before · The fixed camera crops a quay moved six metres right](fit-before.png)
![After · The fitted camera shows the entire quay](fit-after.png)

The pack reader checks the layout and loads a fresh scene before drawing.
A valid image alone cannot confirm where a character will land.

## Open the parcel viewer offline

The [GLB release build](../../release/README.md#native-glb-converter)
can publish `deck.html` alongside the Linux kit. The page includes its
own licences under **Licences and notices**.

To build it yourself, use the same source checkout, Blood 0.0.25 and `wasm-ld` on Linux.
From `experiments/assets3d`, build a new page in the scratch directory
above. This command needs no Python, Node.js or network access.

```sh
bash viewer.sh "$D/deck.html"
```

Open `deck.html` directly in Chrome. Click or tap **Swap pointer**, or
focus the button and press Enter. The page contains its renderer and
both parcel packs. Copy just the HTML file to use it offline. The build
requires a new output name and a filesystem that supports hard links.

Choose **Open pack** to preview a local FWA1 `.pack` file as a new
scene. The page fits the model to the frame. Toggle **Fit** to compare
it with the fixed camera. The page reads your file locally and never
writes to it.

Use **Try edit** to replace the current pack while keeping the same
draw IDs, support ID and collision bounds. The viewer checks and draws
the candidate before it changes the picture. If a file fails, the
previous picture and undo stay available. **Undo** restores the scene
and camera from before the last accepted edit. There is one undo step.
Opening a separate scene or returning to **Parcel deck** clears it.
The parcel remembers the pointer and camera you left.

To try this with the test files, open `original.pack`, try
`visual.pack` and then try `trial.pack`. The pointer changes once.
The viewer refuses the changed collision. Undo restores the first pointer.

![After · Open the lighthouse as a separate local scene](after/local.png)

To update the page after the full test below, use the private directory
that contains this revision’s `view.wasm`, `original.pack` and `visual.pack`. Reuse the
compiler cache across builds to reduce setup time.

```sh
VIEWERPACK_DB="$D/viewerpack-db" bash viewer.sh --bundle "$D/out"
```

This rebuilds the packer and page. It replaces a writable, regular
`deck.html`. Use one writer. The old `python3 host.py bundle DIR`
command now starts this build and requires Blood. The packer checks
the module header, section lengths and pack headers before publication.
Chrome validates the instructions and the renderer checks meshes when
it loads them. Keep the old page separately to undo a change.

## Make a first deck

1. In a new Blender project, use metric metres. Keep one cube. Give it
   dimensions 7 × 5 × 0.5 m and set its centre to (0, 0, −0.25).
2. Give it an opaque Principled material. Set a base colour and enable
   backface culling. Add the **object** custom property `fw_id` as an
   integer with value 10.
3. Make an independent duplicate with **Shift+D** and cancel the movement.
   On the duplicate, set `fw_id` to 90 and add the Boolean custom property
   `collision` set to true. Export both objects. Only the first is visible.
4. Export binary glTF 2.0 with +Y up, custom properties and normals. Turn
   off UVs for this example. Exclude lights, cameras, animation, skins,
   mesh compression and extra attributes. Leave the transforms in TRS form.
5. Run `check`. Expect one draw with ID 10, 12 submitted triangles and
   support 90. The maximum Y of the box must be zero.

Use stable, unique integer IDs in 1..2147483647 on all objects, including
parents. Preserve IDs across renames and reordering. Never recycle them
for unrelated objects. Keep one independent, axis-aligned support box.
Use linked duplicates for repeated visuals. For textured surfaces see the
[parcel example](#parcel-deck) and the exact profile below.

## Reproduce the tests

Use a private `D` outside the source tree, as above. Blood rejects
symbolic links such as a virtual environment's `lib64` inside a package.
The full Linux checks need
Blood 0.0.25, wasm-ld, Python 3.11+, Bash, coreutils, uv and Chrome.
The first setup downloads the Python interpreter and hashed test wheels
for CPython 3.13 on Linux x86-64. The tests use installed Chrome in a
sandbox with networking disabled. They never import Blender.

```sh
export UV_PYTHON_INSTALL_DIR="$D/python" UV_CACHE_DIR="$D/uv"
uv venv --python 3.13.18 "$D/venv"
uv pip install --python "$D/venv/bin/python" --only-binary :all: \
  --require-hashes --index-url https://pypi.org/simple -r wheels.txt
uv pip check --python "$D/venv/bin/python"
bash run.sh
```

The script uses `$D/out` for all test products. It checks source and pack
digests against [the reference list](fixtures/SHA256SUMS), checks and lints
the importer, pack reader, probe and staged preview workspace. It runs
native tests in development, release and guarded release, compares all
four decoded PNGs with the native renderer and checks Wasm against native
output. The benchmarks and builds use aiq when installed.
Use normal Python assertion settings. For an optional C11 comparison,
put [cgltf 1.15](https://github.com/jkuhlmann/cgltf/tree/v1.15)
`cgltf.h` in `$D` before running. The script checks its hash before compiling.

### Optional Blender regeneration

The [export script](export.py) creates only synthetic data. It resets the
in-process scene twice. Use the separate Python environment below.
Do not run it in an open Blender project. Set `CPUS` to two allowed logical
CPUs if 0 and 1 are unavailable.

```sh
uv venv --python 3.13.18 "$D/author"
uv pip install --python "$D/author/bin/python" --only-binary :all: \
  --require-hashes --index-url https://pypi.org/simple -r author.txt
uv pip check --python "$D/author/bin/python"
bash run.sh --regenerate
```

This command exports to a fresh directory and compares all four GLBs and
`grid.png` byte for byte. It leaves the reference files alone. The wheel
can report missing Draco and MeshOptimizer bridges. These fixtures use
neither compressor.

[Blender bpy 5.2.6](https://pypi.org/project/bpy/5.2.6/) is the optional GPL
authoring tool. Its Linux CPython 3.13 wheel passed `uv pip check`.
It replaces the 4.5.3 wheel whose internal CPython 3.9 tag disagreed with
the 3.11 filename. Playwright 1.56.0 (Apache-2.0) is a test dependency.
cgltf is MIT and stays in scratch storage. Retain its licence if distributing
it. Framewake owns the fixtures, converter, tests and pack reader. Review
exporter changes before repinning.

## Parcel deck

![After · offline Chrome](after/chrome.png)

[After · Linux framebuffer](after/original.png) · [After · touch, revised mesh](after/mobile.png)

After the full test, open `$D/out/deck.html` to
[compare both parcels](#open-the-parcel-viewer-offline).
To repeat the Linux rendering, run `"$D/out/preview" offline "$D/out"`.
Use a private working directory with one writer. This updates
`original.png` first. The tool refuses read-only targets and retains
existing file permission bits. It replaces `visual.png` only if the
second pack keeps the same object IDs and collision data. If that step
fails, the updated original stays in place. Fix the second pack and
rerun the command. The lighthouse runs separately in the browser test.

The old `python3 host.py preview DIR SOURCE.pack NEW.png` and
`python3 host.py offline DIR` commands now start the native tool at
`DIR/preview`. Use your own trusted build directory. For example, run
`bash preview.sh "$D/preview"` and use `"$D"` as `DIR`.

## Authoring and compatibility

* One default scene, connected forest of up to 64 nodes, TRS only. Blender
  (x, y, z) becomes (x, z, −y). Compose full parent matrices before rounding.
  Use compensated binary64 sums for dot products and determinant checks.
  This keeps cancellation at a rounding boundary independent of Python version.
  Preserve reflections. Parent-only nodes are baked out. Only drawable and
  collision IDs survive. Names and mesh array positions have no identity.
* One embedded buffer, GLB ≤512 KiB and JSON ≤64 KiB. 2–16 meshes,
  64 accessors, 65 aligned tightly packed views and 16 materials. Each mesh
  has one primitive, ≤256 local vertices, float32 POSITION within ±16 m,
  unit NORMAL and unsigned 16-bit triangle indices. Textured primitives
  require float32 TEXCOORD_0 in [0,1] and white tint. A solid primitive
  may omit its UVs. Present UVs must pass the same checks.
  At most 256 triangles after instancing. No skins, animation, compression,
  extensions, external files, sparse data or interleaving. The converter
  checks consumed fields and ignores descriptive bounds and PBR lighting
  hints. It does not certify arbitrary glTF conformance.
* With no texture, omit the image, sampler and texture arrays. The fixed
  texel table stays white. Missing UVs become zero. For textured decks,
  set **Image Texture → Interpolation** to **Closest** in Blender.
  Use one sampler with `magFilter` 9728 and `minFilter` 9984. Embed one
  32×32 RGB8 PNG with IHDR, one IDAT, filter 0, no interlace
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

The host supplies disjoint candidate and live buffers, at most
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

Blender I/O 5.2.42 exported all four fixtures on 29 December 2026.
The three parcel GLBs changed node order from Blender I/O 4.5.48.
Their FWA1 packs matched the earlier exports byte for byte. The
lighthouse uses only solid materials. Its six guide and arrow pieces
share a single mesh. Its lamp, roof and arrow passed colour checks.
Linux and Wasm matched every RGBA byte and all 600 states, including
support 190 at tick 27. Neither host let the lighthouse replace a live
parcel run.

The original parcel scene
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

### Python reference import cost

On 29 December 2026 a shared Ryzen 7 3800X Linux x86-64 VM ran Python
3.14.4 on one logical CPU. Each process measured nine batches of 20 calls
after 20 warmup calls. The table shows median milliseconds per call.
Each operation used the same 5.2.6 exports. The two parcel runs used
the order baseline, candidate, candidate, baseline. The lighthouse and
check command each had one run. The older converter required a texture.

| Operation | Parcel before | Parcel now | Lighthouse now |
| --- | ---: | ---: | ---: |
| Convert resident GLB and compare bytes | 1.812–1.867 | 1.766–2.387 | 3.530 |
| Read, convert, hash and compare report | — | 2.026 | 3.797 |
| Build from file through rename | 1.972–2.003 | 2.226–2.695 | 3.909 |

The build includes temporary file creation, excludes process startup,
JSON printing and physical disk flush, and checks the published pack
after each batch. Both measured parcel builds were slower. They now
check aliases, resolve the destination and generate both digests and
the report. Peak resident memory for the whole parcel build process
rose from 21.4–21.5 to 25.9 MiB. The new lighthouse build used 26.7 MiB.
Conversion without a report loads no digest library. None of this runs
during a tick. The timings vary with other work on this host.

To repeat after `bash run.sh`, use [bench.py](bench.py). For the
baseline, copy this harness into a scratch copy of the package at
`cfccdbd` and use the same `$D/out`. That version supports only
the `original` conversion and build rows in this table. Replace CPU 2
with another allowed CPU if necessary.

```sh
for mode in convert check build; do
    taskset -c 2 python3 bench.py "$D/out" "$mode" original
    taskset -c 2 python3 bench.py "$D/out" "$mode" beacon
done
```

In the separate release run of [bench.py](bench.py), validating and
replacing a resident lighthouse pack took 3.64 and 7.28 µs respectively.
Both reported zero counted Blood allocations or buffer copies on the
calling thread. Replacement still explicitly wrote 18,156 bytes.

### Earlier parser comparison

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
