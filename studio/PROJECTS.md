# Inspect a game project in Studio

[Build Studio](README.md#build) from this checkout with Blood 0.0.25.
Open `target/framewake.html` directly. Choose **Game projects** in the
toolbar. On a narrow screen, open the project menu next to the cube first.
The same offline page includes Mote, Crossing and
[Fernway](../view2d/README.md#try-fernway). [Open your own game](#add-a-game)
as a module from disk. You can switch between
them and return to the [Crossing editor](EDITOR.md) without losing a trial.

![After, Mote pauses as the second lantern lights at boundary 72](../docs/studio-projects-mote.png)

## Stop at a change

1. In **Mote**, select **Lantern 2** low over the water or expand
   **Lanterns** in **Scene**. The inspector shows its centre and light.
2. Choose **Lantern lit** in **Breakpoint**. Press **Play**. The game
   pauses at boundary 26 when Lantern 1 lights. **Run to break** visits
   the next match at 72. Lantern 2 is now lit.
3. Choose **Spirit · Position X** and run to the next change at 73.
   A field breakpoint compares each result with its preceding value.
   An event breakpoint matches that kind on any subject. Playback checks
   every crossed boundary, even when a display frame spans several ticks.
4. Step back to 72 or drag the slider. Stepping and scrubbing ignore
   breakpoints. Boundary 0 is the initial state. At boundary 71 the
   **Input** buttons show the controls for tick 71. That tick ends at 72.

Use **P** to play or pause, **←** and **→** to step, and **Home** and
**End** to jump to either end. Space plays or pauses while the slider
has focus. Form fields and buttons keep their normal keyboard behaviour.
Losing focus pauses playback. On a phone, use the buttons below the game
to jump between **Scene**, **Inspector**, **Input** and **Compare**.
Use **Editor** or **Esc** to leave the project view.

## Try one edit at a time

Choose **Discard** between experiments. Each edit replays from spawn.
In the **Trial** inspector and the list of run differences, the value
to the left of an arrow belongs to **Original**.
Choose a difference to select its tick or boundary.

| Project | Try this | First observed field change | Changed boundaries |
| --- | --- | --- | --- |
| Mote | At 71 turn off Right, turn on Left and choose **Apply input** | Spirit X at 72, 168 → 164 px | 53 of 125 |
| Mote | Set the spirit's **Lighting radius** to 1 | Lantern 1 at 26, lit → dark | 7 of 125 |
| Mote | Set Lantern 2 **Centre X** to 220 | Lantern 2 at 72, lit → dark | 53 of 125 |
| Crossing | At 29 turn off Jump and choose **Apply input** | Courier Y at 30, 177 → 190 px | 10 of 40 |
| Crossing | Set the courier's **Jump grace** to 0 | Grace left at 28, 3 → 0 ticks | 12 of 40 |
| Crossing | Set **Departure pier** width to 138 | Courier Y at 28, 185 → 184 px | 23 of 342 |

Use **Apply changes** or Enter to submit the selected entity's changed
settings together. **Reset** clears its unsubmitted values. Mote accepts
one moved lantern at a time. Crossing needs a supported spawn and beacon.
Try a departure width of 10. The game refuses the edit and restores the
accepted dimensions. The pending buttons and any redo entries survive.

![After, Crossing with jump grace removed at boundary 28](../docs/studio-projects-crossing.png)

To place a thing on a map, or to make a sound fit for a game, [add a tool](../extensions/TOOLS.md)
under **Tools**. A tool fills in the same form, and it can come from your own project.

**Compare runs** separates authored settings, played inputs, events and
observed field values. A rule can differ from spawn even when motion still
agrees. In the grace experiment, choose **First event change**. The trial
misses the jump at boundary 30 and retains a buffered press for three
ticks. It falls at 39. The original reaches the beacon at 341. The 302
boundaries after 39 have no counterpart and stay unknown. In the wider
pier experiment the last difference is at 50. Both runs arrive. The
comparison counts all differing boundaries, including temporary changes.

[After, compare the two runs on a phone](../docs/studio-projects-touch.png).

## Explain a tick and export evidence

Select the boundary **before** the step you want to check. In **Compare
runs**, choose **Explain tick**. On a phone, tap **Compare** below the game
first. Each column shows one recording. Within a column an arrow points
from the value before the step to its result. The game uses the recorded
buttons even if you have staged another input.

- In **Mote**, try the input change at 71 above. Both spirits start at
  X 166. Original moves right and lights Lantern 2 at boundary 72.
  Its squared distance is 64 px², exactly the limit. Trial moves left.
  Its squared distance is 144 px². Step to tick 73 and check the same row.
  The lantern lights at boundary 74, two ticks later.
- In **Crossing**, remove jump grace and select 29. Both runs play
  **Right + Jump**. Original has two ticks of grace and jumps on the press.
  Trial has no support. It buffers the press for three ticks.
  At 39, Trial has no outgoing tick. Select **Original** to inspect its
  next step. At 40 the trial observation is unknown.

[After, Mote at tick 71 on desktop](../docs/studio-explain-mote-desktop-after.png) ·
[After, Crossing at tick 29 on a phone](../docs/studio-explain-crossing-phone-after.png)

**Export evidence** pauses playback and downloads a version 1 JSON report.
It includes the actual selection, both available observations, the
recorded decisions and the comparison. A pixel count compares the two
frames at the selected boundary, before the explained step. A missing
frame leaves the count unknown. Export still works at the final boundary.
Neither operation changes the selection, staged input or undo history.

Keep the recording to replay the report. Use **Save trial** for both runs
and their bookmarks. With only Original, download its `.fwrn` under
**Recordings**. In a terminal with [`wake`](../docs/authoring.md#investigate-a-studio-game-project)
on the path, use the downloaded filename and a new directory. For the
Mote trial above, run these commands from the download directory.
If the browser added a number, replace `mote.fwtrial` with the actual
filename in quotes, for example `'mote (1).fwtrial'`.

```sh
wake studio inspect mote.fwtrial
wake studio explain mote.fwtrial 71 trial
wake studio compare mote.fwtrial
wake studio export mote.fwtrial 71 pond-evidence
```

The directory contains the recordings, JSON report, available frames and
a difference mask when both frames exist. The browser downloads just the
report for **Export evidence**. Open a recording or pair in Studio to
continue the investigation.

## Open a regression report

Use [`wake suite save` and `wake suite run`](../docs/suite.md) to keep
expectations with a recording and run a directory offline. Choose **Open**
and select the resulting `report.json` or [try this example](../docs/suite-report.json).
Studio replays the first failed assertion and pauses before the step that
produced it. Choose **Boundary** for the result or **Failed case** for
another failure. The report includes only the inputs up to each first
difference. Keep the complete recording for experiments beyond that point.

## Keep or discard a trial

- Toggling an input stages a replacement for the selected tick. **Clear**
  cancels it. Seeking to another boundary or changing sides clears it.
  **Apply input** consumes the staged buttons. A rule or level edit keeps
  them if the selected tick can still run.
- The first accepted edit creates a separate trial. Further edits build on
  it. **Original** stays read-only while a trial exists. **Undo** and
  **Redo** restore the corresponding selection and data. Use Ctrl Z and
  Ctrl Shift Z outside numeric fields. The history holds up to 32 edits.
- **Save trial** or Ctrl S downloads a `.fwtrial` with both complete
  recordings and both selections. **Open** validates both runs before
  selecting the new file. A reopened trial supports undo back to its
  original. Intermediate undo entries stay in the current session.
- **Discard** clears trial history and returns to the selection before
  the first edit. This includes the entity, boundary, breakpoint, staged
  input and complete original future. After discarding an input edit,
  use **Clear** to remove the restored draft.
- **Recordings** downloads either run as a standalone `.fwrn`. Open it
  as a new original at boundary 0. Studio keeps the built-in projects
  and up to eight imported files in memory. Save any work before reload
  or closing the page. Files stay on your device.

The project view uses its own recording schema. The earlier Crossing
editor still opens Crossing JSON and retains live play, sound and clip
editing. The [Pond recording example](../docs/game-runs.md) uses a
different schema with a random stream and pulse births and removals.
Use its reader for those files. Both examples use the same FWRN envelope.

Use [`wake studio` from a terminal](../docs/authoring.md#investigate-a-studio-game-project)
to record either project, inspect a saved selection, explain a tick,
edit a trial, compare both runs or export recordings, JSON and images.
Open the new trial in **Game projects** to continue editing.

## Add a game

Create a project with `framewake new DEST --template studio`. It builds
a game module, its own `wake` and its own exports. Follow
[the steps](../docs/getting-started.md#open-your-own-game-in-studio).
Framewake's source stays unchanged.

Choose **Open** in **Game projects** or in the editor and select the
`.wasm` file. Studio checks the module in a separate instance first. It
refuses each of these and leaves the open project, its trial and its
staged input alone.

- A file over 16 MiB, an incomplete module or one that imports host functions.
- A module built for a different Studio interface.
- A game whose number or name is already in the list.
- A game that cannot record, reopen and draw its own demo.

A recording, trial, case or report names its game by number. If that game
is missing, Studio asks for its module. Numbers below 1000 belong to
Framewake. Mote uses 1 and Crossing uses 2. A module stays open until you
reload the page. Reload to open a rebuilt one. Save your trial first.

A module is a program. Open only modules you trust. It has no access to
files, the page or the network. A faulty module can still use memory or
stop the page from responding.

### How a game connects

The reusable [workbench package](session/game.blood) depends on
[inspection](../docs/inspection.md) and [recording](../docs/game-runs.md).
It has no host capabilities. [The registry](projects/registry.blood) is the
only file that names games. It supplies their simulations, art, scene
declarations and initial data. A generated project has
[its own registry](../scaffold/sled/registry.blood) and the same tools. The
browser knows how to present those declarations. It has no game-specific
simulation or editing rules.

1. Implement `workbench.Game` in Blood. See [Pond](projects/pond.blood)
   for Mote, [Harbour](projects/harbour.blood) for Crossing and
   [Forest](projects/forest.blood) for Fernway. Keep each
   game's production step and renderer. Reserve pose storage in `start`.
   Validate settings together before returning the initial pose. `step`
   accepts one mask, advances once and appends ordered `recording.Fact.Event`
   values. `ended` stops play. `read` returns the current typed observation.
   `bounds`, `paint` and `status` read a completed pose at a requested
   boundary. Use the same camera for picking and painting. Return the
   paint order in `Rect.layer`. The largest layer wins a pick. Equal
   layers use the lowest entity serial. Record every matching event, even
   when the game plays only one sound for several transitions.
2. Return a `workbench.Scene` and a `workbench.Source`. Group
   `inspection.Subject` values for display. Use stable nonzero entity
   serials and field IDs. An editable field is an authored setting applied
   before spawn. Other fields are captured at every boundary. Supply
   one setting row per editable field, sorted by entity serial then
   field ID. Keep every input in `source.inputs`, even after a fall.
   Button index `i` has mask `1 << i`. Event index `i` has kind `i + 1`.
3. In a game or test, use `workbench.Session.new<MyGame>(scene, source,
   selection, instance)` directly. Build a separate candidate with
   `Session.open<MyGame>(scene, bytes, instance)` when loading a file.
   Use fresh increasing instance IDs, including on reopen. The
   [switch test](session/session_tests.blood) exercises the interface
   without a display or the two built-in games.
4. In a generated project, keep `World`, `scene()`, `demo()` and `level()`
   in the `game` package and build the module. To ship a game inside
   Studio itself, add its dependency to
   [the projects package](projects/package.blood) and its variant to
   [the registry](projects/registry.blood). Then rebuild Studio.
5. Compare every captured boundary with independent game play, including
   the input and event order. Check a rejected edit, an early end, a
   temporary difference and a restored future. See the
   [native reference tests](projects/reference_tests.blood) and
   [packaged module tests](projects_test.mjs).
6. For tick explanations, implement [`workbench.Trace`](session/report.blood).
   Use the production diagnostic step with the recorded input. Check its
   result against the next pose before returning the decision as JSON.
   Studio lists up to 32 values from the decision under **Explain tick**.
   Mote and Crossing have their own labels in [the inspector](project_inspector.mjs).

### Use the same operations without a browser

For the registered games add `Dep { name: "projects", caps: [.Stdio] }`,
`Dep { name: "workbench" }` and `Dep { name: "inspection" }` to the host
package. The Stdio capability comes from the existing Crossing package.
This function returns a complete trial at boundary 27.

```blood
fn missed_jump() -> Option<Vec<u8>> {
    let p = projects.Project.new(2, 1)?
    let grace = inspection.Row { entity: p.selection().entity, field: 11, value: .U32(0) }
    let cmd = workbench.Command { at: p.stamp(), action: .Edit { rows: [grace] } }
    if p.apply(cmd) is .Some { return .None }
    p.save_trial()
}
```

Use `Project.open(bytes, instance)` to read a standalone recording or a
pair. Pass `.Some(masks)` as a third argument to `Project.new` to record a
custom input stream from spawn. `describe()` returns the stable scene
declaration. `report()` gives the selection, current stamp, rows, events,
bounds, pending and recorded buttons, undo state and comparison as JSON.
`comparison()` returns typed
results. `compare_originals(other)` checks two standalone recordings.
`explain()` reports the recorded transition from the selected boundary,
including the game's decision. `evidence(at)` reads both takes without
seeking and returns the report data, available frames and difference mask.
`recording(false)` and `recording(true)`
return original and trial bytes. A [session](session/session.blood) also
exposes `run(trial)` for direct access to the shared evidence.

Submit a typed `Command` or use `workbench.Command.decode(text)` for the
same request from a tool. An accepted command consumes its stamp, including
a seek back to the same boundary. A stale request or failed batch keeps
the stamp, both histories and the current selection. `Advance` scans for
the next stop. `Seek` goes directly to a boundary. `Stage` sets the entire
mask. `ApplyInput` and `Edit` build a separate replay and compare it with
the immutable original before publishing. Always use the stamp from the
observation the edit was based on.

The [Wasm wrapper](project_engine.mjs) exposes the same operations in
JavaScript. `createProjects(bytes)` returns `games` and `open(idOrBytes)`.
`createShelf(bytes)` adds `install(module)`. It resolves to a function
that publishes the checked games, so a host can drop a late result. That
call returns `games` and a `remove` function for a host that cannot show them.
A handle provides `scene`, `state`, `query()`, `explain()`, `evidence()`,
`send(action, at)`, `recording(trial)`, `save()`, `paint(rgba)` and `close()`.
Use `query()` for a fresh report from Blood. `explain()` returns null at
the end of a take. `evidence()` returns the JSON report's `data` at the
current boundary. Use the active `state.at` for commands.
The wrapper checks exact integer representation. Release closed handles. A fresh session has a distinct
stamp even when its recording bytes match another session.

### Data and limits

- All games use FWRN v1. Mote has game ID 1, Crossing has ID 2 and
  Fernway has ID 401. Each uses build 1 and content 1. Mote and Crossing
  use schema 2 and Fernway uses schema 1. Each recording is an
  independent replay from spawn with root run 1 in its own file. The
  fixed roster uses birth run 1. A changed rule can affect the first
  tick, so the trial runs the entire simulation again. The common
  authored keys identify the same subjects in the two files.
- The only checkpoint is the canonical Blood JSON encoding of `Source`
  at zero. The interval is 1,025. Each played tick adds one input byte,
  ordered events and a complete set of dynamic rows. Opening recomputes
  the whole take and requires byte equality, including later evidence.
  The comparison covers the declared values, inputs and facts. Frames,
  sound, external resources and hidden game state are outside it.
- The [FWTR v1 container](session/files.blood) stores ASCII `FWTR`,
  version 1, the original and trial byte lengths, then the two FWRN
  files and the canonical JSON selections `origin` and `current`.
  A final CRC32 covers all earlier bytes. All four integers are
  little-endian unsigned 32-bit words. CRC32 detects accidental damage.
  Opening also validates both recordings and selections.
- This implementation handles a fixed roster, up to 1,024 ticks,
  8 buttons, 8 events per tick, 64 fields including at most 24 dynamic
  fields, and 129,600 pixels. Commands and the initial snapshot each
  have a 64 KiB limit. Files have a 4 MiB limit. The browser edits
  integer and boolean settings. Asset references are read-only there.
  Games with changing rosters, random streams or host effects need
  explicit recording support for those values before using this view.
