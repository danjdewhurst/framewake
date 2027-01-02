# Framewake Studio 3D

Edit [Relay](../relay/README.md), play the level, compare a missed jump
and export an offline game. This experiment supports one station layout.
It runs in Chrome with WebAssembly and WebGL 2. To build scenes from parts
that you use again, with handles, see [Setpiece](../setpiece/README.md).

![After — a missed jump and a successful launch at boundary 350](after/desktop.png)

## Open the studio

From the repository root on Linux, use Blood 0.0.25, Bash, GNU coreutils
and `wasm-ld`. Give the build a new output directory.

```sh
bash experiments/studio3d/build.sh --web ../station-tools
```

Open `../station-tools/studio3d.html` directly. The player, editor, shaders
and simulation are in the file. Keep `NOTICES.txt` with it and with exported
games. Use assets you have permission to distribute.

## Find the late press

The example opens at boundary 350 with identical controls in both panes.
Drag either camera to orbit both views. Scroll over the scene to zoom.
Choose **Collision boxes** to see the collider edges.

1. Select **Player state 335**. The courier left the jump deck on input
   334. The original has three grace ticks left. The trial has five.
2. Select **Position 340**. Input 339 pressed Jump. The original buffered
   the press. The trial launched. Use **−1** and **+1** to check the
   incoming input at each boundary.
3. Choose **Replay**. The original falls at 369. The trial is airborne
   when the recorded controls end. A dash means the selected field stayed
   equal over the shared interval. It says nothing about later ticks.
4. Choose **Discard**. The original returns to boundary 350. Set
   **Grace ticks** to 5 and choose **Test edits** to recreate the trial.

**Player state** compares the controller state including velocity, carry,
grace and buffer. **Position** compares the lower corner of the actor.
**Support** compares the floor contact on the incoming step. **Launch**
compares the controller's jump decision. Each comparison starts at spawn.
The editor reports the first change for each group. It compares only the
interval reached by both runs.

## Build and play a level

- Enter whole centimetres. X goes right and −Z goes forward. Move the
  player's spawn, either plate or the lifting bridge. Change the origin
  of the jump deck to move its art and collider together. The second plate
  follows its top and Z centre. Set **Plate 2 X** independently.
- **Test edits** builds a fresh trial against the original controls.
  A rejected edit keeps both recordings. **Keep trial** replaces the
  original with the selected trial. Save first if you want both.
- **Play level** starts a separate recording at spawn on the tested
  layout. Use WASD or arrows to move. Space jumps. Light the gold plates
  in sequence and jump across the final gap. Press **P** to pause.
  **Back** restores the project. **Inspect run** replaces it with this
  recording. Each run is limited to five minutes.
- **Save project** downloads a local `.fws` file with the applied settings,
  packs, controls, selected tick and any trial. **Open** validates and
  replays both runs before replacing the current project. **Example**
  replaces the project with the late jump. Save before loading another
  project or closing the tab. Files are versioned recipes for compatible
  code. They do not preserve the observations of an older engine.
- **Export game** downloads `relay.html`. It includes the applied trial
  level when visible, otherwise the original. It contains neither player
  recording. The standalone player starts at spawn. Test that the new
  layout can be completed before distributing it.

[After on a phone-sized screen](after/phone.png) ·
[After exporting an edited station](after/export.png)

## Try a Blender deck

Studio accepts a validated FWA1 pack from the
[offline GLB converter](../assets3d/README.md). Each pack replaces the
jump deck with a mesh and one axis-aligned collision box. Its source
ID stays in the pack. Relay always uses contact ID 3 for this role.
The remaining objects in the mesh are decoration.

Build the parcel fixtures in a new absolute directory.

```sh
bash experiments/assets3d/stage.sh "$PWD/parcel-example"
```

1. Choose **Example**, then **Import .pack**. Open
   `parcel-example/original.pack`. Choose **Test edits**. Point the camera
   at **Jump deck** and enable **Collision boxes**. At Z −1800 cm the new
   deck leaves a gap at the bridge. The trial falls at 249, leaving
   120 unpaired ticks.
2. Change **Origin Z** to −1690 cm to align the near edge with the bridge.
   Test the edit and choose **Keep trial**.
3. Import `visual.pack` and test again. The arrow changes. All four
   comparison groups agree. Discard, import `trial.pack` and test.
   Raising the collision surface now changes the player's position.

The deck must fit within X ±10 m and Z −25 to −14 m. Its top must be
within 1 m of bridge height. The entire two-metre plate must fit on it.
Validation checks geometry and file structure. It cannot ensure a route
is winnable.

![After — the imported parcel deck leaves a gap before the second plate](after/deck.png)

## Check replay after changing the simulation

A project saves controls and settings. To retain what this build actually
did, capture the native replay before changing code. The Linux tool uses
Blood 0.0.25, Clang, Bash, GNU coreutils and GNU findutils. It runs offline
without a browser or a Wasm linker.

Save the project as `relay.fws`. Choose new output names. From the
repository root run these commands.

```sh
bash experiments/studio3d/build.sh --evidence ../station-before
../station-before/studio-evidence capture relay.fws prior.sobs
../station-before/studio-evidence compare prior.sobs
```

Build again in the checkout you want to test. Use the **new** executable
against the original capture. It reads the project embedded in the
capture. It never writes to the capture or opens a separate project.

```sh
bash experiments/studio3d/build.sh --evidence ../station-after
../station-after/studio-evidence compare prior.sobs
```

The [observation format and exit codes](evidence/README.md) explain
which changes are comparable. A match covers the original and any saved
trial independently through their respective ends. A failed comparison
leaves the result unknown.

## Verify the player

This check also needs Clang, uv, a cached Python Playwright package and Chrome.

```sh
bash experiments/studio3d/build.sh --check
```

The build stages Relay's game, player and tests unchanged with the
Studio modules in a temporary workspace. [Blood](project.blood) validates
level bounds, reconstructs the simulation and compares both timelines.
[Scene assembly](view.blood) uses the Gantry renderer and the deck viewer.
The editor and standalone player share the browser input and render path.

The check runs Blood check, lint and native development and release tests.
It compares all 72 Relay observation words from native forward playback
with the stored native evidence and reverse seeks in the offline Wasm
player. The example covers boundaries
0–369 in both runs. The parcel trial covers 0–249. These observations
include actor state, input, decisions and eight box bounds. They exclude
presentation and frame timing.

Chrome also exercises file rejection, byte-identical project round trips,
graphics context recovery, responsive layouts, touch emulation and keyboard
input. A scripted winning route drives the exported game with a controlled
clock. This does not qualify real touch devices or physical GPU performance.
