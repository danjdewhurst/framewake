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

The built-in playtest uses a top-down 2D game. A scene needs one player clear of walls and thorns. Walls block movement. Thorns return you to the start with your crystals. Trees are scenery. An unlocked gate lights when you collect every crystal. Reach it to finish. A gate locked in the Inspector stays closed. You can test movement without a gate. Each scene plays independently.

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

## Change every door except one

1. Start a project called **The tide gates**. Rename the first scene **Workshop**. Add a gate and call it **Sun door**. Set X to 200 and Y to 88.
2. Select the gate. Open **Templates** below the Inspector. Choose **Use as template**.
3. Create an empty group called **Gatehouse**. In **Templates**, choose **Sun door** and set **Inside** to **Gatehouse**. Choose **Place linked copy**. You can add trees and walls to the group before you reuse it.
4. Select **Gatehouse** in Objects. Choose **Use as template**. Add two scenes called **Estuary** and **Old quay**. In each scene, add a player at X 72, Y 96. Place **Gatehouse** at the scene root. Each gate has a different ID.
5. Play **Old quay**. Hold Right until you win. Choose **Save playtest**, then **Stop**.
6. Select the gate in **Old quay** and choose **Lock gate**. Its lock now says **Local**. Select the X field under **Templates** and choose **Keep local**. This pins X even though it still equals the source value.
7. Follow the **Source** button twice to the original door. Rename it **North gate** and move it to X 208. Both placements inherit the name. Only the Estuary door moves. Play **Old quay** again to check that the gate stays closed.
8. Stop and download the project. Reopen it and check the same IDs. Choose **Open playtest** in Project files and select the earlier recording. The old gate still opens. Close the recording to continue editing.

### Apply and revert fields

Select the **local** fields you want to change. Studio shows the number of object values that each choice would change for each field. **Apply to source** updates the immediate source and all copies that inherit that field. When the source is a nested placement, the confirmation lists any new overrides on that placement. Follow **Source** again to edit the next level. **Revert** takes the current source values and updates any inheriting copies below this placement. Both actions restore inheritance for your selection. **Undo** restores the entire batch, including overrides and values in other scenes.

Names, X, Y, adjustable width and height, and gate locks can be inherited. Moving a group edits its children's coordinates. Other changes such as inserting a child into a linked branch, reordering part of it or deleting a source still in use fail together. **Detach placement** keeps the entire branch, its IDs and its values, and removes the link. Deleting a whole placement removes its links. Detach or remove all uses before changing the structure of a source. Undo can restore the links.

![After — locked door and two selected overrides in Old quay](../docs/studio-doors-overrides-after.png)

## Replay the original playtest

Use **Save playtest** while paused or after a win. A `.fwrn` file contains the resolved starting scene, each tick's movement input, position, crystal count, resets and win state. It supports up to 3,600 ticks (60 seconds). Play can continue past the limit. After a live transform or a longer run, start a new playtest to record again. A partial replay could give a different answer.

Use Studio’s **Open** button or **Open playtest** in Scene builder. Both check the complete file before showing a frame. It uses the stored scene, including its original object positions and gate states. Use the slider, **Previous tick**, **Next tick** or **Play**. The read-only viewer leaves the project, pending inspector edits and history alone. The revision label is the scene file's CRC32, with zero reserved. The recording has no gameplay event log. Before writing a file, Studio replays the input and compares all five fields with live observations after every tick. The reader rebuilds the evidence under the same rules and checks all bytes.

![After — previous win above the current locked door](../docs/studio-doors-replay-after.png)

## Check edits before you save them

1. Win a scene or pause it, then choose **Keep with project**. **Save here** stores the playtest with the project in this browser. A project can keep 32.
2. Stop and edit any scene or template. Open **Playtest checks** and choose **Check edits**. Studio replays each recording of an edited scene on the new version.
3. Read the first changed contact. **Before** and **After** open the two runs at that boundary.
4. Choose **Accept & save**, or **Revert to saved** to drop every edit at once. Undo brings the edits back.

![After — a lowered wall stops a run that used to win](../docs/studio-levels-checks-after.png)

| Result | Meaning |
| --- | --- |
| Not affected | The recording already used this version of the scene. Studio checks the file but has no edit to compare. |
| Pass | Every boundary and contact match. |
| Pass · changed | The path or a contact differs, but the result holds. A winning run still wins without extra resets. A run saved without a win still ends the same way. |
| Fails | A winning run loses its win or resets more often. A run saved without a win ends differently. The player cannot start. |
| Unknown | The scene, the player or the recording is missing. With `wake level check`, also if the saved project had removed the scene or player and the edited one has another under that number. |

A recording holds its whole scene, so that scene is its full list of dependencies. Studio finds linked copies through the saved and edited projects. It names edited scenes that no playtest covers, and edited colliders that no playtest touches. A pass says nothing about those. **Replay every playtest** ignores this selection and runs them all.

Accept saves the project and its playtests in one transaction. A passing playtest moves to the new scene and keeps one **Earlier** recording with the original content. A failing playtest stays as it was. Studio asks first if a playtest fails or an edited scene has none. If another tab saved first, nothing changes. Project downloads leave playtests out. Use **Download** beside each one.

The same check runs without a browser. Exit status 0 means a pass, 1 a failure and 2 a missing answer or an error. `accept` writes a new directory with the edited project, its playtests, the report and the previous revision under `before`. It writes nothing unless the check exits with 0. Add `--anyway` to keep a failure or an uncovered scene. The directory appears once it is complete. Choose a name that does not exist. A file, link or directory with files in it is never replaced. Your sources stay unchanged.

```sh
wake level example saved.fwproject.json
wake level record saved.fwproject.json walk.json playtests/ruins.fwrn
wake level check saved.fwproject.json edited.fwproject.json playtests
wake level accept saved.fwproject.json edited.fwproject.json playtests revision-2
```

`wake level help` also lists `merge`, `split`, `join` and `reserve`, for [the work of two people](../docs/merging.md).

`walk.json` holds `{"version":1,"scene":SCENE_ID,"inputs":[2,2,2]}` with one mask for each tick. Studio's playtest files work too.

## Keep only the fields you choose

**Play** makes a separate copy. The inspector follows the player. The playtest panel shows the tick, crystals, resets and gate. Choose **Pause** or select an object to inspect it. A pause on focus loss clears held controls. Click **Step** to run one tick without movement, or focus the scene and use an arrow to move for one tick.

If you select a group and resume, the inspector tracks its bounds as the player moves. Collected crystals disappear from the canvas and show **Taken** in **Objects**. You can drag the player where a crystal used to be. Select the crystal in **Objects** to inspect it.

While paused, drag a wall or enter a new position and choose **Try transform**. Make all your changes before checking fields. **Live changes** refreshes with unchecked boxes after each edit. Check individual X, Y, width or height changes, even across several objects. For a project with linked copies, check the number of other fields that will change in each scene. Studio lists new local fields by object ID. If you apply the same X to a source and a copy, the copy keeps that X on later source changes. Check only the source to keep X inherited. Choose **Apply selected & stop**. The inspector selects the first object kept. Undo reverts the entire batch.

Studio refuses a batch that would put an object outside the scene or block a previously valid player start in any scene. You can correct the paused copy. **Stop** discards it. Ticks, pickups, resets and unchecked live values never enter the project. Inherited values follow the new source. **Replay** after a win starts from the authored scene.

![After — workshop and estuary changes with an override in the third scene](../docs/studio-doors-effects-after.png)

![After — keep the new Y while discarding X on a phone](../docs/studio-levels-apply-after.png)

## Save, recover and share files

**Save here** stores one project per name in this browser's IndexedDB. Access depends on the browser profile, file origin and storage permissions. A local save can disappear when browser data is cleared. If storage is unavailable, use **Download** and **Open → Open a project file**.

If two tabs open the same save, the second writer must still have the exact version last read. Studio compares the bytes and writes the new project in one transaction. An interrupted transaction leaves the previous save in place. Retry the save. If another tab has saved a newer version, use **Save a copy** under a new name or download your edits before reopening the newer save. Opening an unrelated file with the same name also protects the local save.

**Project files → Source** shows the readable project and each scene. Choose a file to inspect it or download it. Check that the download finished before closing the tab. A download leaves the local save and its indicator unchanged.

| File | How to use it |
| --- | --- |
| `*.fwproject.json` | Commit this complete UTF-8 file to source control. Use **Open** in Studio or in Scene builder. The project preserves all scene and object IDs. Two people can [merge their versions](../docs/merging.md). |
| `scene-<id>.fwscene.json` | Use **Scene options → Import a scene** to add a copy to a project. The importer gives it fresh IDs and rewrites group references together. |

Projects without templates or locked gates keep `framewake_project: 2`, a project name, `next_id`, a start scene ID and an ordered `scenes` array. Each scene contains an ID, name and ordered `entities`. Each entity has an ID, parent ID, name, kind and rectangle. Parent `0` means scene root. A group stores a zero rectangle and precedes its contiguous descendants. An individual scene file wraps a scene in `framewake_scene: 2` and `scene`.

With templates or gate locks the project uses version 3. Its `library` lists template root IDs and instances in creation order. Each instance pairs the source and placement IDs of every member and stores an explicit list of overrides. The resolved objects remain playable without chasing links. A standalone scene exports only those objects and uses version 3 if any gate is sealed. Import a complete project to preserve links. If indenting a dense project would exceed 1 MiB, the editor emits compact JSON.

The older flat format has `framewake_project: 1`, `name` and `entities` without parent fields. Opening it creates one scene above the highest object ID. It preserves object IDs and assigns each object to the root. Saving emits version 2. Unknown versions, missing references, duplicate IDs, cycles, invalid bounds and incomplete files fail before replacement.

A scene is 384 × 216 pixels. The limits are 16 scenes per project, 128 objects per scene including groups, eight nested groups, 40 characters and 120 UTF-8 bytes per name, and 1 MiB per file. Undo retains 32 changes in memory. Undoing an addition keeps the used IDs reserved. This can leave `next_id` changed and the project marked unsaved. Reopening clears history. Files omit selection, grid settings, playback and edit history.

## Use the editor without a browser

The [levels package](levels/package.blood) has no platform capabilities. Start with `levels.Editor.new`, `open` or `example`. Give each editor a different positive instance number. Send a [typed command](levels/editor.blood) with the current `stamp()`. Scene builder uses [inspection game ID](../docs/inspection.md#use-the-blood-api) 6 and the project's format as its schema. Rejected commands keep the old stamp, selection, live state and history. The [native editing tests](levels/editor_tests.blood) include complete examples.

The [tree operations](levels/tree.blood) use stable IDs and contiguous branches. Duplication and scene import share one ID remapping pass. These are independent copies. The [file schema](levels/files.blood) stores all template definitions in the same project. There are no external scene dependencies. The [template tests](levels/templates_tests.blood) show how to publish a branch, instantiate it twice, transfer fields and refuse a cycle. Use `inheritance()` for the selected object's source, local values and impacts. A failed edit preserves the whole project.

`save_take()` returns the recording while `can_save_take()` is true. [Take.open](levels/takes.blood) replays and checks every boundary. Use `seek`, `status` and `paint` on that separate handle. [Review](levels/impact.blood) compares such recordings with the saved and edited projects. The recorded game is 6, build 1, schema 3. The scene snapshot supplies the content revision. Each recording has one root, independent of the editor instance.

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
python3 studio/templates_test.py
python3 studio/checks_test.py
```

The comparison reads the packaged Wasm and a native library. It checks the example project, the full reports, all recording bytes and every live and replay RGBA pixel from boundary 0 through 193 of **Moonlit ruins**. It also checks the live view against each full report. The browser test follows a moving group, collects a crystal, drags the player underneath it and checks that snapping an unchanged position preserves redo. It also creates a level from scratch, wins, reopens a save, races two tabs, aborts an issued write, tries a damaged import, migrates a flat project and tests restricted storage.

To compare an earlier local Studio build, keep its HTML separately and run `node studio/levels_cost.mjs path/to/earlier.html`. The script alternates the two Wasm builds over Mote boundaries 0 through 124, verifies outputs and times seeks, reports and RGBA copies. It also compares the 193-tick playtest if the prior build has Scene builder. Timing excludes compilation, file reads, output checks and display.

The paired captures show the local Harbour demo at boundary 38. **Before** uses Studio at `197a4e69`. Both phone menus include **Field causes**.

| Scene builder entry | Before | After |
| --- | --- | --- |
| Desktop toolbar, 1440 × 900 | [Before](../docs/studio-levels-editor-before.png) | [After](../docs/studio-levels-editor-after.png) |
| Long project name, 691 × 600 | [Before](../docs/studio-levels-compact-before.png) | [After](../docs/studio-levels-compact-after.png) |
| Phone menu, 390 × 844 | [Before](../docs/studio-levels-menu-before.png) | [After](../docs/studio-levels-menu-after.png) |

The gate captures use a synthetic Workshop in the same offline Chrome profile type. **Before** uses the Studio sources at `61379d61`.

| Gate inspector | Before | After |
| --- | --- | --- |
| Desktop, 1440 × 960 | [Before](../docs/studio-doors-1440-before.png) | [After](../docs/studio-doors-1440-after.png) |
| Phone, 390 × 844 | [Before](../docs/studio-doors-390-before.png) | [After](../docs/studio-doors-390-after.png) |
