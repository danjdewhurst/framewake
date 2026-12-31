# Paint terrain and pack sprites in Studio

Open **Sundown Pass** to try a platform game. Watch the runner jump through
a wooden bridge. Change the bridge to a solid, replay the same buttons and
undo the change. You can also use your own PNGs and start an empty map.

![After — Sundown Pass with the tile palette, three layers and saved run](../docs/studio-terrain-map-after.png)

## Build the offline page

Use Blood 0.0.25, Clang and LLVM's `wasm-ld` from the checkout root.

```sh
export BLOOD_OFFLINE=1
export BLOOD_WASM_LD="$(command -v wasm-ld)"
mkdir -p target
blood build terrain --target wasm32-unknown-unknown --emit cdylib --release --frozen -o target/terrain.wasm
blood run webexport.main -- terrain
```

Open `target/terrain.html` in a browser with WebAssembly. The single file
includes the editor, level, sprites, game and notices. You can disconnect
from the network. The page does not autosave. Download changes before
closing the tab. This is a separate Studio page. [Scene builder](LEVELS.md)
continues to open its own project files.

## Check a landing

1. Choose **Collisions**. The coral boxes are solid. The mint lines catch
   a falling runner from above. The pale outline is the runner's body.
2. Choose **Replay**. The saved path crosses two gaps and ends at the gate.
   Drag the slider to pause. Use the buttons beside it to step. The counter
   shows completed ticks. Boundary 0 is the starting position.
3. At boundaries 6 and 7 the runner moves from X 31 to 33 across a tile seam.
   Y stays at 130 and **Grounded** stays on. The first jump starts on tick 36.
   The runner rises through the bridge and lands at boundary 48 at (115, 98).
4. Choose **Stop**. Pick **Footbridge** in the top row of **Tiles**. Choose
   **Edit**. Change **Collision** to **Solid box** and choose **Apply sprite**.
   Replay the same inputs. The first difference is at boundary 37. The
   runner hits the underside at Y 128. At boundary 48 the runner is on the
   lower floor at (115, 130).
5. Choose **Stop** and **Undo**. **Save level** downloads a `.fwterrain` file.
   Check that it finished. Reopen it with **Open** and replay to 48 again.
   The browser cannot confirm a download. The dot and the exit warning
   stay until you open a level or undo back to the original.

![After — the runner lands on the one-way bridge at boundary 48](../docs/studio-terrain-contacts-after.png)

**Play** records a fresh attempt from the start. Use the arrow keys or A and D
to move. Press Space to jump. Touch controls appear during play. **Pause**
and choose **Keep run** to replace the saved inputs in memory. Undo restores
the old ones. **Stop** discards the attempt. Focus loss pauses playback
and clears held buttons. A paused live step uses no buttons. Tab to a
play control and press Enter or Space to send a single tick of input.

A run holds up to 600 ticks at 60 Hz. Each input change and pause
advances the old buttons up to its event timestamp, even between display
frames. An event delivered after its tick was already drawn takes effect
at the next tick. The recorder never rewrites earlier input. A delayed
frame can advance through the remaining ticks in the tape. A live
recording needs one free undo step. A replay needs none.

Replay applies the saved buttons to the current level from the start.
Edits can change the result. Download the original before an edit if
you need both versions. The file carries one level and its input
sequence. Replaying computes the poses again.

## Paint a map

- **New → Blank map** keeps the sample sky, built-in tiles and inputs.
  Paint a floor below the runner. **New → Clear layers and keep atlas**
  removes all tiles in one undo step. It keeps imported art, the start
  and the saved run.
- Choose **Ground** for terrain. Choose **Back** for distant scenery or
  **Front** for details that cover the runner. The eye buttons hide artwork
  without changing movement. Select a hidden layer to show and edit it.
- **Paint** draws a stroke. **Meadow** joins its neighbours automatically.
  **Fill** replaces a connected region on one layer. Diagonal contact alone
  does not connect cells. **Erase** or the right mouse button removes tiles.
  **Pick** samples the current layer. **Start** moves the runner.
- A drag previews the whole stroke. Release to commit it. Esc, focus loss
  or dragging outside the map cancels it. Undo restores all affected cells
  and their joins. A rejected stroke preserves undo and redo.
- Turn on **Grid** to see cell boundaries. **Zoom** enlarges small tiles.
  Choose **Pan** to drag the view, then a brush to resume painting. **Fit**
  restores the full map. On tall phones the map stays visible as you scroll
  to the palette and layers.

[After — phone controls](../docs/studio-terrain-touch-after.png) ·
[After — choosing a layer on a phone](../docs/studio-terrain-layers-after.png)

| Shortcut | Action |
| --- | --- |
| B, F, E, I, S | Paint, fill, erase, pick, place the start |
| Arrows, Enter, Delete with the map focused | Move the cursor, apply the tool, erase one cell |
| G, C | Toggle grid or collisions |
| Ctrl Z, Ctrl Shift Z | Undo or redo |
| Ctrl S | Download the level |
| P, R, Esc | Play or pause, replay saved inputs, cancel or stop |

Use Command in place of Ctrl on macOS. The map has 24 columns and 12 rows.
Each cell is 16 × 16 pixels. The top left is (0, 0). Space outside the map
is open. If a solid covers the starting body, move **Start** or correct the
shape before playing.

## Slice a sheet and edit a sprite

To try this with the example art, choose **Meadow → Edit → Set PNG**.
This downloads all 16 variants as a 4 × 4 grid. Keep the frame size at
16 × 16 and check **Auto-tile set** when you import it. For an individual
sprite, choose **Sprite PNG**. Both downloads include the frame size in
the filename. These PNGs carry just the pixels. Keep the level file to
preserve the IDs, pivots and shapes.

1. Choose **Slice a sheet** and a non-interlaced RGB8 or RGBA8 PNG up to
   1 MiB. Use a tight grid. Enter the width and height of one frame,
   each from 1 to 32 pixels. The grid must cover the image exactly.
2. Check the previews. Ordinary frames start passable. To import a
   connected terrain set, check **Auto-tile set** and supply exactly 16
   frames. These start solid. Choose **Add 16 sprites** to import the set.
3. Choose a tile and **Edit**. In **Pivot**, tap a pixel edge on the enlarged
   sprite. That point aligns with the bottom centre of the cell. The
   default is the sprite's bottom centre, rounded left for odd widths.
4. Choose **Collision**. Drag a box on the sprite or select **One-way top**
   and drag a horizontal span. X and Y are relative to the sprite's top
   left. The bounds move with the pivot. **Apply sprite** updates every use.
   An auto-tile set shares one pivot and shape across all 16 variants.
5. Open **Sprite atlas**. Set **Width** to `53` and choose **Repack**. The
   source rectangles move. The placed artwork stays in the same world
   positions. Download **PNG** and **JSON** together after applying edits.

![After — selecting the crate and editing its pivot and solid box](../docs/studio-terrain-atlas-after.png)

![After — checking all 16 masks before adding a terrain set](../docs/studio-terrain-slice-after.png)

For an auto-tile sheet, number the frames 0 through 15, left to right and
then down. Add 1 for a matching left neighbour, 2 for right, 4 for above
and 8 for below. An isolated tile uses frame 0. A horizontal middle uses
3. A surrounded tile uses 15. Joins stop at the edges of each layer.

The atlas packs in increasing sprite ID order without rotation or padding.
A frame that does not fit begins a new row below the tallest frame in the
previous one. Width can be 32–512 pixels. Unused pixels are transparent.
The manifest gives the atlas dimensions and a rectangle, pivot and shape
for each ID. A nonzero `family` gives the ID for mask 0. Map cells store
this base ID. The renderer adds the mask at draw preparation time.

The editor allows 128 issued sprite IDs, including 35 built-in sprites.
Undoing a sheet removes it but reserves its IDs, even after reopening.
A different import cannot silently redirect a reference. The history has
space for 128 changes and 4,096 changed tile cells. Repeated visits
during one stroke count once.
No-op strokes consume nothing. At capacity, undo or download and reopen
the level for a fresh history.

## Edit and replay without a browser

From the checkout root, build the [native tool](terrain/cli/main.blood).
Write to new paths. Commands read one level on standard input, except
`example` and `blank`. A failed edit emits no replacement level.

```sh
set -e
out=$(mktemp -d)
printf '%s\n' "$out"
mkdir -p target
blood build terrainctl.main --release --frozen -o target/terrainctl
target/terrainctl example > "$out/pass.fwterrain"
target/terrainctl inspect < "$out/pass.fwterrain"
target/terrainctl trace < "$out/pass.fwterrain" > "$out/original.jsonl"
target/terrainctl edit '{"Pack":{"width":53}}' < "$out/pass.fwterrain" > "$out/packed.fwterrain"
target/terrainctl trace < "$out/packed.fwterrain" > "$out/packed.jsonl"
cmp "$out/original.jsonl" "$out/packed.jsonl"
target/terrainctl frame 48 collisions < "$out/packed.fwterrain" > "$out/landing.png"
target/terrainctl atlas < "$out/packed.fwterrain" > "$out/atlas.png"
target/terrainctl manifest < "$out/packed.fwterrain" > "$out/atlas.json"
target/terrainctl sheet 1 < "$out/packed.fwterrain" > "$out/meadow.png"
target/terrainctl blank > "$out/blank.fwterrain"
target/terrainctl slice "$out/meadow.png" 16 16 auto < "$out/blank.fwterrain" > "$out/tiles.fwterrain"
```

`inspect` lists logical and resolved IDs in Back, Ground, Front order.
Each layer is row-major. `trace` emits one JSON record per boundary.
`input` is the mask that produced the boundary. At spawn it is zero.
The bits are 1 for left, 2 for right and 4 for a jump press.

To paint two cells, pass one [typed action](terrain/editor.blood). More
actions in the same command apply in argument order.

```sh
target/terrainctl edit '{"Stroke":{"brush":{"layer":1,"tile":1,"fill":false,"cells":[{"x":8,"y":9},{"x":9,"y":9}]}}}' \
    < "$out/pass.fwterrain" > "$out/bridge.fwterrain"
```

Use layer 0 for Back, 1 for Ground or 2 for Front. Tile 0 erases a cell.
Use the base ID of a connected set to paint it. A fill requires one seed
cell and `"fill":true`. The [Blood editor](terrain/editor.blood) uses the
same validation in both hosts. It has no filesystem or display requirement.

`sheet ID` exports one sprite or the complete set for any of its 16
variants. In the example the imported set starts at ID 36. To import
ordinary frames, omit `auto` from the `slice` command.

## Level files and checks

The [FWTD v1 level](terrain/files.blood) stores the atlas width, issued
IDs, start cell and input count. An embedded [FWTM grid](../docs/tile-archive.md)
stacks the three layers vertically for a single [tile history](../docs/tile-history.md).
The level also stores the source RGBA words, settings, family IDs, reserved
slots, input masks and a CRC32. Collision comes from the Ground sprites.
The embedded grid stores no collision flags. Opening validates the complete
file, including all references, before replacing the editor. The file
omits history, view settings and an unkept attempt.

Run these checks after building the page and native tool. The comparison
uses Node.js 24 or later. The last test needs Python Playwright and Chrome.

```sh
blood check studio/terrain studio/terrain/cli webexport --frozen
blood lint studio/terrain studio/terrain/cli webexport --frozen
blood test studio/terrain studio/terrain/cli webexport --frozen --engine native --dev
blood test studio/terrain studio/terrain/cli webexport --frozen --engine native --release
blood test studio/terrain studio/terrain/cli webexport --frozen --engine native --release --guard
node studio/terrain/test.mjs target/terrainctl --profile
python3 -IB studio/terrain/play_test.py
```

The [native tests](terrain/play_tests.blood) compare the sample with
`MovementRun.record` on a separate collision grid. The [packaged comparison](terrain/test.mjs)
checks the level bytes, atlas PNG and JSON, poses and every displayed
RGBA pixel from boundary 0 through 161. It checks six collision overlays
and repeats the route with a 53-pixel atlas. The optional profile alternates
128- and 53-pixel layouts for three warmups and nine measured passes. It
reports median microseconds per tick for clock and simulation, then for
painting and copying the 384 × 192 RGBA buffer. It excludes file I/O,
output checks and browser presentation.

The [offline browser test](terrain/play_test.py) covers keyboard and touch
input, scrolling, focus loss, cancellation, capacity, rejected edits,
interrupted downloads and reload. A controlled clock compares the
recorded buttons with and without intermediate frames. Pass a new directory as its argument to save the
guide captures. All views on this page are new.
