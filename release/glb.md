# Framewake GLB converter and previewer for Linux x86-64

Check a small static model, build a Framewake FWA1 pack and render a PNG
offline. These experimental tools need glibc 2.34 or later. You can use
an existing export without Python, Blender, Blood or a game installation.

The separate `deck.html` download opens in Chrome without a server or a
Linux installation. The page contains its own renderer, two parcel decks
and the licences. It reads Framewake packs. Convert a GLB first.

## Try the lighthouse

Extract the archive in a new private directory. Open a terminal in
`framewake-glb-experimental-linux-x86_64`. Choose unused names for both outputs.

```sh
./glb check fixtures/beacon.glb
./glb build fixtures/beacon.glb light.pack
./asset-preview preview light.pack light.png
```

To inspect the model in the browser, open `deck.html`, choose **Open pack** and select `light.pack`.
Toggle **Fit** to compare the fitted and fixed views. **Parcel deck**
returns to the examples. Opening a pack leaves the file unchanged.

The two `glb` commands print the same JSON report. The first does all the work in
memory. The second also saves the pack. Look for 17 draw IDs, 11 meshes,
336 vertices, 250 submitted triangles and an 18,156-byte pack. Box 190
supports the player. Its top is at Y = 0. Divide collision coordinates by
36,000 to get metres. The box has no entry in `draw_ids`.

Open `light.png` in an image viewer. Look for a red and ivory lighthouse
and two mint arrows. The 640 × 448 view is fixed on the origin. A distant
model can fall outside the picture. The preview omits collision boxes.
Check the JSON report for collision coordinates.

To include the whole model, run
`./asset-preview preview --fit light.pack framed.png`. The camera centres
the drawn triangles, keeps the same angle and leaves a margin of at least
24 pixels. Edge-on faces may still be invisible. Omit `--fit` to compare
the positions of two exports with the same camera.

Use `./asset-preview preview SOURCE.pack NEW.png` to save another picture.
The output directory must exist and support hard links. The previewer
refuses existing names, including symbolic links. If the pack is invalid,
it creates no image. Remove the new PNG to discard a preview.

Replace `fixtures/beacon.glb` with your export. Quote paths that contain
spaces. Use UTF-8 paths. To build silently, use `./glb SOURCE.glb OUTPUT.pack`.
Prefix a source file named `check`, `build`, `reimport` or `pack` with `./`.

## Replace a pack

Keep your GLB and back up any existing pack. A successful build replaces
the old pack. Restore the backup to undo it. Use one writer and an existing
output directory. The converter refuses symbolic link destinations and
aliases of the source. It writes a temporary file beside the destination
and renames it only after the conversion and write succeed.

An invalid model or failed pack write returns 1 and leaves the old pack
intact. If writing the report fails after replacement, the command returns
2 and the new pack remains in place. Use `./glb pack SOURCE.glb` to send
raw pack bytes to a pipe. Use `build` to replace a file. Shell redirection
can truncate that file before validation.

## Update an export

Run `./glb reimport SOURCE.glb OUTPUT.pack` in a private, single-writer
directory with hard link support. A matching source and pack receipt
skips conversion. Keep only trusted receipts from your own builds.
When the pack changes, `backup` gives the path to the old bytes.
Reimport the previous GLB to undo. The `collision` field compares
the support ID and box bounds. Keep the GLB files for each revision.
Remove unwanted receipts and backups between imports.

## Export a first deck

1. In Blender, use metres. Make a 7 × 5 × 0.5 m cube centred at
   (0, 0, −0.25). Add an opaque Principled material. Enable backface
   culling. Add an integer custom property `fw_id` with value 10.
2. Duplicate it with Shift+D and cancel the move. On the copy, set
   `fw_id` to 90 and add a Boolean property `collision` set to true.
   This copy is the single axis-aligned support box.
3. Export as binary glTF 2.0 with +Y up, normals and custom properties.
   Keep translation, rotation and scale separate. For this solid deck
   disable UVs. Exclude lights, cameras, compression and animation.
4. Check the exported GLB. Expect a single draw ID of 10, 12 triangles
   and collision ID 90 with a maximum Y of zero.

Use one scene and one embedded buffer. Give every node a unique integer
`fw_id` from 1 to 2147483647. The limit is 512 KiB including at most
64 KiB of JSON. Allow up to 64 nodes, 2–16 meshes and up to 16 materials.
Use one indexed triangle primitive per mesh, at most 256 vertices per
mesh and 16-bit unsigned indices. Each visible instance counts toward
the 256 submitted triangles. Extensions and external files are unsupported.

For texture input use one untinted embedded 32 × 32 RGB8 PNG, UVs in
[0, 1] and Closest interpolation. The sampler needs `magFilter` 9728 and
`minFilter` 9984. Use filter 0 on every row, no interlacing, and only
IHDR, one IDAT and IEND. Re-encoding the PNG can change those settings.

## Check all four examples

Use a new directory for generated files. Run this from the kit directory.

```sh
mkdir results && (
    cd results || exit 1
    cp ../fixtures/* . || exit 1
    for name in beacon original visual trial; do
        ../glb build "$name.glb" "$name.pack" || exit 1
    done
    sha256sum -c SHA256SUMS
)
```

Expect nine matches. The four pack entries are expected outputs.
The hashes compare bytes. They cannot authenticate the download.

## Refresh two test images

Use `./asset-preview offline DIR` only in a private test directory with
the matching `original.pack` and `visual.pack` examples. It can replace
`original.png` and then `visual.png`. If the second update fails, the first
one stands. Back up both pictures first or use `preview` with new names.

## Notices

Framewake supplies the tools and synthetic fixtures under the MIT licence.
See `LICENSE` and the Blood notices in `blood/`. The fixtures came from
Framewake's authoring script using Blender bpy 5.2.6 and glTF I/O 5.2.42.
Blender is a separate GPL authoring tool and is absent from this kit.
