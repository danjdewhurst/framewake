# Build a level in Studio

[Build Studio](README.md#build) and open `target/framewake.html` in a browser with WebAssembly. Choose **Scene builder** in the toolbar. On a small screen, open the menu next to the Framewake logo first. The editor, sample game and art are in the file. You can disconnect from the network.

On first use, Studio opens **Glow garden**. Try **Play** in **Moonlit ruins**. Walk right to collect the first crystal. Go above the two stone columns for the second, then down the other side for the third. Enter the lit gate. Choose **Stop** and try **Sunken steps** under **Project files**.

![After — Glow garden with the selected player, object groups, scene files and tools](../docs/studio-levels-builder-after.png)

## Start with an empty scene

1. Choose **New project**. Enter a name and choose **Create project**. You get one empty scene.
2. Choose **Player** and click near the left edge. Choose **Crystal** and place one near the centre. Place a **Gate** on the right.
3. Select each object. In **Inspector**, set the player's Y to `96`, the crystal's Y to `96` and the gate's Y to `88`. Press Enter or choose **Update object** after each change. X and Y locate the top left in pixels.
4. Choose **Play**. Hold Right or D to collect the crystal and reach the gate. On a touch screen, hold a direction button below the scene.
5. Choose **Stop**. Choose **Save here**. Reopen Studio, choose **Scene builder → Open** and select your project under **Saved in this browser**. Use **Download** for a portable backup.

![After — a completed playtest in a project built from an empty scene](../docs/studio-levels-win-after.png)

**Play** starts the scene on screen. **Scene options → Set as start scene** controls which scene opens when you reload the project. Use **Add scene** to create another empty scene. **Scene options** also lets you rename, import, download or delete a scene. You must keep at least one. Deleting the start scene makes the first remaining scene the start.

The built-in playtest uses a top-down 2D game. A scene needs one player clear of walls and thorns. Walls block movement. Thorns return you to the start with your crystals. Trees are scenery. A gate opens when you collect every crystal and ends the playtest when you reach it. You can test movement without a gate. Each scene plays independently.

## Edit objects

- Drag an object to move it. Drag the lower-right handle of a wall or thorns to resize it. **Snap** offers 4, 8 or 16 pixels. **Off** gives single-pixel precision. The placement outline shows the result.
- To work with the keyboard, activate a tool, move its outline with the arrows and press Enter. With the scene or an object row focused, the arrows nudge the selection. Esc cancels placement or a drag.
- Choose **+ Group** in **Objects**. Select an existing object and choose the group in **Inspector → Group**. Choose **Scene root** to take it out. Select a group before placing a new object to add it as a child. A group's box encloses its contents. Drag the box to move all descendants together.
- **Move up** and **Move down** reorder siblings. Lower rows draw in front. Pick a covered object in **Objects**. **Duplicate** and **Delete** affect the entire selected branch. Undo restores a deletion in its old position.
- On phones, **Files**, **Objects**, **Inspector** and **Tools** jump to each panel. The scene stays in view on tall screens. During play, **Changes** replaces **Tools**.

[After — editing on a phone](../docs/studio-levels-touch-after.png)

| Operation | Shortcut |
| --- | --- |
| Duplicate or delete the selection | Ctrl D or Delete |
| Undo or redo | Ctrl Z or Ctrl Shift Z |
| Save here or save a copy | Ctrl S or Ctrl Shift S |
| Play, pause or resume | P |
| Move during play | Arrows or WASD |
| Step once while paused | Step button, or an arrow with the scene focused |
| Discard play, then return to Studio | Esc once for each action |

Use Command in place of Ctrl on macOS. In a text field the browser handles normal typing and text undo. **Reset** cancels the inspector draft. The inspector submits the name, group and transform together. If a value snaps back to its original position or size and nothing else changed, the inspector restores the displayed value without adding an undo step. For example, with 8 px snap, changing Scout's X from 40 to 41 leaves it at 40.

## Keep only the fields you choose

**Play** makes a separate copy. The inspector follows the player. The playtest panel shows the tick, crystals, resets and gate. Choose **Pause** or select an object to inspect it. A pause on focus loss clears held controls. Click **Step** to run one tick without movement, or focus the scene and use an arrow to move for one tick.

If you select a group and resume, the inspector tracks its bounds as the player moves. Collected crystals disappear from the canvas and show **Taken** in **Objects**. You can drag the player where a crystal used to be. Select the crystal in **Objects** to inspect it.

While paused, drag a wall or enter a new position and choose **Try transform**. Make all your changes before checking fields. **Live changes** refreshes with unchecked boxes after each edit. Check individual X, Y, width or height changes, even across several objects. Choose **Apply selected & stop**. The inspector selects the first object kept. Undo reverts the entire batch.

If the chosen combination would leave an object outside the scene or the player inside a wall, the editor keeps the paused copy for correction. **Stop** discards the copy. Ticks, pickups, resets and unchecked fields never enter the project. **Replay** after a win starts from the authored scene.

![After — keep the new Y while discarding X on a phone](../docs/studio-levels-apply-after.png)

## Save, recover and share files

**Save here** stores one project per name in this browser's IndexedDB. Access depends on the browser profile, file origin and storage permissions. A local save can disappear when browser data is cleared. If storage is unavailable, use **Download** and **Open → Open a project file**.

If two tabs open the same save, the second writer must still have the exact version last read. Studio compares the bytes and writes the new project in one transaction. An interrupted transaction leaves the previous save in place. Retry the save. If another tab has saved a newer version, use **Save a copy** under a new name or download your edits before reopening the newer save. Opening an unrelated file with the same name also protects the local save.

**Project files → Source** shows the readable project and each scene. Choose a file to inspect it or download it. Check that the download finished before closing the tab. A download leaves the local save and its indicator unchanged.

| File | How to use it |
| --- | --- |
| `*.fwproject.json` | Commit this complete UTF-8 file to source control. Use **Open** in Studio or in Scene builder. The project preserves all scene and object IDs. |
| `scene-<id>.fwscene.json` | Use **Scene options → Import a scene** to add a copy to a project. The importer gives it fresh IDs and rewrites group references together. |

The current format uses `framewake_project: 2`, a project name, `next_id`, a start scene ID and an ordered `scenes` array. Each scene contains an ID, name and ordered `entities`. Each entity has an ID, parent ID, name, kind and rectangle. Parent `0` means scene root. A group stores a zero rectangle and precedes its contiguous descendants. An individual scene file wraps a scene in `framewake_scene: 2` and `scene`.

The older flat format has `framewake_project: 1`, `name` and `entities` without parent fields. Opening it creates one scene above the highest object ID. It preserves object IDs and assigns each object to the root. Saving emits version 2. Unknown versions, missing references, duplicate IDs, cycles, invalid bounds and incomplete files fail before replacement.

A scene is 384 × 216 pixels. The limits are 16 scenes per project, 128 objects per scene including groups, eight nested groups, 40 characters and 120 UTF-8 bytes per name, and 1 MiB per file. Undo retains 32 changes in memory. Undoing an addition keeps the used IDs reserved. This can leave `next_id` changed and the project marked unsaved. Reopening clears history. Files omit selection, grid settings, playback and edit history.

## Use the editor without a browser

The [levels package](levels/package.blood) has no platform capabilities. Start with `levels.Editor.new`, `open` or `example`. Give each editor a different positive instance number. Send a [typed command](levels/editor.blood) with the current `stamp()`. Scene builder uses [inspection game ID](../docs/inspection.md#use-the-blood-api) 6 and schema 2. Rejected commands keep the old stamp, selection, live state and history. The [native editing tests](levels/editor_tests.blood) include complete examples.

The [tree operations](levels/tree.blood) use stable IDs and contiguous branches. Duplication and scene import share one ID remapping pass. These are independent copies. The [file schema](levels/files.blood) currently has no linked templates, tile layers, portals between scenes or 3D objects.

Read `project()` for the authored data. Use `scene()`, `status()` and `report()` for the current view. Use `advance(nanos, held, pressed)` during play. Masks use 1 for left, 2 for right, 4 for up and 8 for down. The 60 Hz clock serves up to eight ticks per call and retains debt. `frame()` returns the current stamp, play status and bounds of the player's ancestor groups. When the pickup count changes, read `pickups()` for all collected crystal IDs. `paint` fills a 384 × 216 RGBA8 buffer without advancing time.

For local persistence, pass the bytes observed in a read/write transaction to `prepare`. Use `.None` for an empty slot. Write only the approved bytes. Serialize edits during the transaction and call `acknowledge` with the prepared stamp only after commit. Skip acknowledgement on failure. The browser implements this protocol in [level_store.mjs](level_store.mjs).

## Check the editor

Run from the repository root after the [Studio build](README.md#build). The browser test requires Python Playwright and Chrome. It opens local files with networking disabled. An optional directory argument saves synthetic captures. The library command below targets Linux.

```sh
blood test studio/levels studio/projects studio/session studio webexport --frozen --engine native --dev
blood test studio/levels studio/projects studio/session studio webexport --frozen --engine native --release
blood test studio/levels studio/projects studio/session studio webexport --frozen --engine native --release --guard
node studio/levels_test.mjs
blood build projects --release --frozen --emit cdylib -o target/projects.so
python3 -IB studio/levels_compare.py target/projects.so
python3 studio/levels_test.py
```

The comparison reads the packaged Wasm and a native library. It checks the example project, the full reports and every RGBA pixel from boundary 0 through 193 of **Moonlit ruins**. It also checks the live view against each full report. The browser test follows a moving group, collects a crystal, drags the player underneath it and checks that snapping an unchanged position preserves redo. It also creates a level from scratch, wins, reopens a save, races two tabs, aborts an issued write, tries a damaged import, migrates a flat project and tests restricted storage.

To compare an earlier local Studio build, keep its HTML separately and run `node studio/levels_cost.mjs path/to/earlier.html`. The script alternates the two Wasm builds over Mote boundaries 0 through 124, verifies outputs and times seeks, reports and RGBA copies. It also repeats the 193-tick playtest. Timing excludes compilation, file reads, output checks and display.

The paired captures show the local Harbour demo at boundary 38. **Before** uses Studio at `197a4e69`. Both phone menus include **Field causes**.

| Scene builder entry | Before | After |
| --- | --- | --- |
| Desktop toolbar, 1440 × 900 | [Before](../docs/studio-levels-editor-before.png) | [After](../docs/studio-levels-editor-after.png) |
| Long project name, 691 × 600 | [Before](../docs/studio-levels-compact-before.png) | [After](../docs/studio-levels-compact-after.png) |
| Phone menu, 390 × 844 | [Before](../docs/studio-levels-menu-before.png) | [After](../docs/studio-levels-menu-after.png) |
