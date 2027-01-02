# Import a static Blender environment

Use this experimental profile when a level needs a hierarchy, shared meshes
and material maps. The [small deck importer](../experiments/assets3d/README.md)
still builds FWA1 with at most 256 submitted triangles. This package builds
FWS2. Each reader accepts only its own format.

## Try the packaged scene

Run from the repository root with Blood 0.0.25 and an empty output directory.
Conversion and loading run offline. They do not need a display or Blender.

```sh
set -eu
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build scenery.main --release --frozen -o "$out/scenery"
tool=$out/scenery
source=scenery3d/glasshouse.glb
pack=$out/garden.fws
"$tool" check "$source"
"$tool" build "$source" "$pack" zlib mips
"$tool" inspect "$pack"
"$tool" build "$source" "$pack" raw base
"$tool" restore "$pack".previous.* "$pack"
```

The first build creates the pack. The second prints the exact backup path
in `publication.backup`. The wildcard in the last line assumes this new
directory has only that backup. For an existing project pass the path of
the desired backup. Restoring also backs up the current version.

- `check` converts in memory and reads the result. `inspect` reads a pack.
  Both print a JSON summary, including credit, bounds and the revision.
- `build` defaults to `zlib mips`. Choose `raw` for uncompressed texture
  bytes and `base` for the original level only. Geometry is unchanged.
  Choose both options in that order. An identical reimport returns
  `unchanged` without replacing the file.
- A changed pack must have the same project and scene IDs. The tool
  validates the new and old bytes before replacing the file. It writes
  an independent backup named with the old digest, then publishes the
  new file by atomic rename. A failed final rename can leave the backup.
  A missing source, invalid candidate, unreadable current pack or
  conflicting backup leaves the previous file in place.
- Use a private directory with one publisher. Use separate regular files.
  The tool rejects final symlinks and file aliases. It does not lock the
  directory against other writers. Keep the source and any revisions that
  existing recordings still use. Opening a replacement does not update
  a running game.

The [Glasshouse viewer](../experiments/glasshouse/README.md) draws this
same pack on Linux and offline in a browser.

## Prepare a Blender export

For an FBX file, see [Bring in an FBX file](../experiments/fbx/README.md).

1. Use one default scene. Give the scene five custom properties. Set
   `fw_project` to the project's numeric ID and `fw_id` to the scene ID.
   Set `fw_source`, `fw_licence` and `fw_credit` to nonblank text of at most
   512 UTF-8 bytes each. Exclude ASCII controls. The importer preserves
   these claims. Check the underlying rights before distributing assets.
2. Give every object, mesh data block and material a stable integer
   `fw_id`. Use values from 1 through 2,147,483,647. Keep each ID unique
   within its kind. Reuse a mesh data block across placements. Give the
   placements different IDs. Never recycle an ID for a different object.
3. Export glTF 2.0 binary with custom properties, Y up, normals, one UV
   set and tangents. Use triangles with an opaque material. Embed the
   textures as RGB8 or RGBA8 PNGs. Use translation, rotation and scale.
   Export all parents. Remove unused resources.
4. Turn off cameras, lights, skins, morph targets, animations, external
   resources and extension compression. For unsupported compressed input
   return to the original authoring scene. Export a plain GLB with the
   original PNGs and rebuild. A failed build cannot silently substitute
   a proxy mesh or missing map.

The [fixture generator](author.py) creates original meshes, images and
material data in an empty Blender process. It calculates world transforms
and bounds in Blender before export. Reproduce the reference with Blender
5.0.1 and a fresh directory. Later Blender versions can encode different
bytes.

```sh
root=$(mktemp -d)
blender --background --factory-startup --python-exit-code 1 --python scenery3d/author.py -- "$root/export"
cmp "$root/export/glasshouse.glb" scenery3d/glasshouse.glb
cmp "$root/export/blender.json" scenery3d/blender.json
```

## Integrate a game

Depend on `scenery3d` in a Blood workspace with the packages in
[its manifest](package.blood). It requires no host capabilities.
Pass bytes to `convert(glb, options)` at build time or use the CLI.
Pass the baked bytes to `load(pack)` before installing a level. Keep the
old scene and stage until both calls for the candidate have succeeded.

```blood
fn prepare(bytes: [u8], session: u64) -> Option<scenery3d.Stage> {
    let .Ok(scene) = try scenery3d.load(bytes) else { return .None }
    let lamp = scenery3d.Reference { project: 720, scene: 9000, kind: .Material, id: 106 }
    if scene.resolve(lamp) is .None { return .None }
    scene.stage(session)
}
```

Use a fresh nonzero session for each stage. Reserve `stage.words()` floats
before the frame loop and pass them to `stage.render(camera, mut buffer)`.
The result is the submitted vertex count. A short buffer fails.
`stage.pick(camera, x, y)` uses the [renderer](../renderer3d/README.md)
coordinates. An outer `.None` means an invalid query. An inner `.None`
means a valid miss. A hit returns an authored node ID. For two nodes at
the same distance, the smaller authored ID wins. Draw parts for the
same node retain their primitive order.

- Save a `Reference` with project, scene, kind and authored ID. Resolve it
  again on each import. A missing ID returns `.None`. Array positions,
  scene handles and texture indices belong to one loaded revision. To
  find a texture again, resolve its material and follow the channel.
- To require exact content, also compare `scene.summary().key` and keep
  the original pack. Its `inspection.Asset` revision uses the low 64 bits
  of the BLAKE3 digest of the complete pack, replacing zero with one.
  Preserve all integer bits when reading JSON. A reorder or a different
  storage choice can change this value. IDs still resolve across the edit.
- `nodes()` gives local and accumulated transforms, parent IDs and mesh
  IDs. `meshes()` identifies contiguous ranges in `primitives()`. Each
  primitive retains indexed positions, normals, UVs and tangent XYZ with
  handedness in W. `materials()` and `textures()` expose factors, maps
  and the decoded levels. `Texture.level(0)` is the original RGBA8 image.
- A stage binds one indexed mesh per primitive to shared scene instances.
  The current renderer expands triangles into a CPU stream for each frame.
  The default payload uses base colour. `.UV` passes UVs in the first two
  colour components to a custom shader. The stage does not automatically
  shade a physically based surface or submit hardware instanced draws.

## Supported subset and limits

Use the [glTF 2.0 specification](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)
for coordinate, component and material conventions. This profile accepts
a subset. Unknown keys, duplicate JSON members, extensions even if
optional, and unsupported encodings fail the import.

| Item | Limit or required representation |
| --- | --- |
| File | 32 MiB GLB, 2 MiB JSON, one embedded BIN chunk, 64 MiB FWS2 |
| Structure | One scene, 4,096 nodes, depth 64 including the root, no cycles or shared children |
| Transforms | TRS, finite translation within ±1,000,000 per component, absolute scale 0.000001 to 10,000, unit quaternion, invertible world transform |
| World | Basis, translation and referenced corners within ±1,000,000,000 per component |
| Mesh data | 512 meshes, 1,024 triangle primitives, 262,144 vertices, 1,572,864 indices counted across primitives |
| Submission | 16,384 primitive instances and 2,000,000 triangles after instancing |
| Layout | 4,096 accessors and 4,096 non-overlapping views, four-byte offsets, one tightly packed stream per view, no sparse data |
| Vertices | Float32 POSITION, NORMAL, TEXCOORD_0 and TANGENT. Exact float32 position bounds within ±1,000,000. UVs within ±65,536 |
| Triangles | Unsigned 8-, 16- or 32-bit indices, no primitive restart values or degenerate faces |
| Shading | 256 opaque metallic-roughness materials, including double-sided flag, base colour, emissive, normal, metallic-roughness and occlusion maps |
| Images | Up to 128 each of textures, images and samplers. Power-of-two dimensions through 2,048, at most 4,194,304 base pixels in total |
| Sampling | Repeat, linear, trilinear minification for a full chain. No other explicit sampler settings |
| Image format | Noninterlaced RGB8 or RGBA8 PNG. No colour profile conversion, palette transparency or JPEG |

Local scale limits apply together with the [scene transform checks](../scene3d/affine.blood).
The absolute determinant of an accumulated transform must be at least
10⁻¹². The absolute determinant after dividing each basis vector by its
largest absolute component must exceed 10⁻¹². A uniform scale of 0.00001
fails the first test.

Colour and emissive RGB use sRGB. Alpha, occlusion, roughness and
metalness are linear. The normal scale must be finite with absolute value
at most 16. Occlusion strength ranges from zero through one. The mip builder averages colour in linear light.
It renormalizes filtered normal vectors and uses positive Z when opposing
normals cancel. One image can serve multiple compatible channels.
Conflicting channel interpretations fail. Mips halve each dimension down
to one. Lossless zlib applies to each complete RGBA chain. Loading
inflates the chain in CPU memory. It does not reduce GPU storage.

FWS2 stores little-endian 32-bit words. Its header contains the ASCII
magic, flags (bit 0 for mips and bit 1 for zlib), source BIN length, JSON
length and a reserved zero. Padded source JSON follows. Each buffer view
has a length-prefixed payload in table order. Geometry keeps its source
bytes. An image payload starts with width and height followed by its
encoded chain. The final CRC32 covers all previous bytes. This is a damage
check. The reader also validates structure, lengths, ranges, material
bindings, geometry and hierarchy.

## Evidence and codec trade-offs

The [independent reader](verify.py) checks the GLB and baked bytes against
Blender's 258 transforms and world bounds. It reconstructs the triangle
streams and four texture chains independently. Reversing the node, mesh,
material, texture, image, accessor and view tables preserves references,
geometry and the picked node. An invalid replacement keeps the prior
pack. Tests exercise 4,096 and 4,097 nodes, depths 64 and 65, all three
index widths, 16,384 and 16,385 draws, four 1,024 × 1,024 maps and an oversized
combination, and both sides of the submitted triangle budget. These
bounds are validation ceilings. They do not promise a frame rate or that
all maxima fit in a browser at once.

The release [device and file checks](../experiments/glasshouse/README.md)
run without optional codec libraries. To compare alternative offline
decoders, install a C++17 compiler, Meshoptimizer and Draco development
libraries, the Basis Universal CLI and Python Pillow in a test environment.
Use the release CLI from the first example.

```sh
python3 -IB scenery3d/compare_codecs.py "$tool"
```

On a shared Linux x86-64 Ryzen 7 3800X VM, the six meshes had 1,296
vertices and 1,244 stored triangles. For comparison the probe expands
indices to 32 bits. The native C++ probe alternates the decoders for
three warmups and 21 timed runs. It includes output allocation. It
excludes file reads, compression and comparison. Each run preserves
every oriented triangle with its complete vertex attributes, allowing
a cyclic rotation of corners and a change of face order.

| Geometry | Bytes | Median decode | p95 |
| --- | ---: | ---: | ---: |
| Uncompressed comparison input | 77,136 | — | — |
| Meshoptimizer 0.22 | 45,438 | 33.88 µs | 40.72 µs |
| Draco 1.5.7, speed 5 without quantization | 63,092 | 292.66 µs | 321.47 µs |

Basis Universal 2.0.2 ETC1S at quality 180 stored the four 64 × 64
base images in 1,960 bytes of KTX2. After one warmup, the median of seven
runs was 0.043 ms for the sum of the CLI's ETC2 RGBA transcode timings.
Four single-threaded processes with PNG output took 586.45 ms in total
at the median. These boundaries measure different work. Alpha matched.
Mean absolute RGB errors were 0.75, 1.41, 1.86 and 2.56 levels out of 255.
The largest error was 22. This test excludes mips and GPU upload.

The following complete FWS2 measurements include starting the release
CLI, reading a local file, decoding and validating it and returning JSON.
The probe takes nine samples per option in alternating order after two
warmups. The timing differences are small relative to shared VM noise.

| Texture storage | Pack bytes | Decoded RGBA bytes | Median inspect |
| --- | ---: | ---: | ---: |
| Original level, raw | 181,148 | 65,536 | 5.33 ms |
| Original level, zlib | 126,944 | 65,536 | 4.76 ms |
| Full chain, raw | 202,988 | 87,376 | 5.23 ms |
| Full chain, zlib | 131,482 | 87,376 | 5.36 ms |

The offline path uses the standard Blood zlib implementation. Both hosts
can read identical texture bytes without a new decoder. Meshoptimizer
offers the smallest exact geometry result here. Adding its decoder to
both targets and managing compressed GPU formats are separate integration
costs. The alternative codecs run only in this comparison.
