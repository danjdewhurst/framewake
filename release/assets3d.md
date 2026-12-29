# Framewake experimental 3D converter

Check a small, static GLB and build an FWA1 pack offline. This source
prerelease needs Python 3.11 or later and its standard library. You can
use an existing export without installing Blender, Blood or any packages.

## Try the lighthouse

Extract `framewake-assets3d-experimental.tar.gz` into a fresh, private
directory. Open a terminal there. On Linux, run the following commands.

```sh
cd framewake-assets3d-experimental
python3 -B convert.py check fixtures/beacon.glb
python3 -B convert.py build fixtures/beacon.glb light.pack
```

`check` converts in memory and writes no pack. `build` writes `light.pack`.
Both print the same JSON report, including byte counts and SHA-256 hashes
for the source and pack. Expect 17 draws, 11 visual meshes, 336 stored
vertices, 250 submitted triangles and an 18,156-byte pack. The collision
box has ID 190. Its top is at Y = 0. It does not appear in `draw_ids`.

Replace `fixtures/beacon.glb` with your local GLB path in both commands.
Quote paths that contain spaces. Check the IDs and collision bounds before
you build. Divide each coordinate by 36,000 to get metres.

## Keep the previous pack

Choose a new output name or back up the old pack first. A successful
build replaces an existing regular file. Restore your backup to undo it.
Keep the source GLB so you can rebuild if the experimental format changes.

Use one writer in an existing directory. The converter rejects symbolic
link destinations and paths to the input file itself. It closes a temporary
file beside the destination before renaming it into place. Invalid input,
a failed write or a failed rename leaves the old pack intact. Errors go
to standard error and return a nonzero exit status.

The legacy command `python3 -B convert.py SOURCE.glb OUTPUT.pack` builds
silently. Use `./check` or `./build` for a source named like a command.

## Export a first deck from Blender

1. Use metres. Make a cube 7 × 5 × 0.5 m centred at (0, 0, −0.25).
   Give it an opaque Principled material. Enable backface culling.
   Add the integer object custom property `fw_id` with value 10.
2. Duplicate it with **Shift+D** and cancel the move. Change the copy's
   `fw_id` to 90. Add the Boolean object property `collision` set to true
   on the copy only. This defines the one axis-aligned support box.
3. Export both objects as binary glTF 2.0 with +Y up, custom properties
   and normals. Keep translation, rotation and scale separate. Disable
   UVs for this solid deck. Exclude lights, cameras, animation, skins,
   compression and extra attributes.
4. Run `check` on the export. Expect draw ID 10, 12 submitted triangles
   and collision ID 90 with a maximum Y of zero.

Keep a unique, stable integer `fw_id` from 1 to 2147483647 on every
object, including parents. Use one scene and one embedded buffer.
The GLB limit is 512 KiB, including at most 64 KiB of JSON. Allow up to
64 nodes, 2–16 meshes and up to 16 materials. Each mesh needs one indexed
triangle primitive with at most 256 vertices and 16-bit unsigned indices.
Repeated visuals count each time toward the 256 submitted triangles.

For a textured deck, use one untinted embedded 32 × 32 RGB8 PNG and
UVs in [0, 1]. Set **Interpolation** on Blender’s **Image Texture** node
to **Closest**. The required sampler uses `magFilter` 9728 and
`minFilter` 9984. The PNG must be non-interlaced with filter 0 on every row
and only IHDR, one IDAT and IEND. Re-encoding can break these constraints.
External files and glTF extensions are unsupported.

## Run the offline tests

```sh
python3 -B test_convert.py
```

Keep Python assertions enabled. The tests need a temporary directory
that supports hard links and symbolic links. Expect a line ending in
`publication failures passed`. The tests check the four GLBs and
`grid.png`, build four packs in temporary storage and compare their
hashes with `fixtures/SHA256SUMS`. The `.pack` entries are expected
outputs. These files are generated during testing and are absent from
the archive.

## Scope and notices

This converter checks a limited export profile. It cannot certify general
glTF files or verify gameplay. No viewer, engine or Blender add-on is
included. The hashes let you compare bytes. They do not authenticate files.

Framewake supplies the converter, tests and synthetic fixtures under the
MIT licence. See `LICENSE` for the copyright and permission notice.
The fixtures were made with Framewake's authoring script using Blender
bpy 5.2.6 and glTF I/O 5.2.42. Blender is a separate GPL authoring tool
and is not included.
