# Compare a jump on two Blender decks

Open two decks, replay one set of controls and see where the courier
first hits a different surface. Delay the jump by one tick and compare
the two attempts on the revised deck. Save the investigation and undo
the delay after reopening it on another machine. This experiment uses the
[headless jump](../deckjump/README.md) and Gantry's Blood renderer.

## Run offline

Build on Linux with Bash, Blood 0.0.25, its native compiler and linker,
`wasm-ld`, Python 3.11 or later and the usual GNU command line tools.
Even a web-only build runs the
[Blood importer](../assets3d/README.md) under `~/.cache`.
Start at the repository root with a new output directory.

```sh
bash experiments/jumpview/build.sh --web ./jump-out
```

Open `jump-out/jumpview.html` in a browser with WebAssembly and WebGL 2.
It includes the three samples, renderer, font and notices. You can move
just this file to another machine. No server is needed.

### Linux desktop

To build both versions on Linux x86-64, also install a C11 compiler
named `cc`, SDL2 2.0.18 or later and libGL. The desktop window requires
OpenGL 3.3 core. Keep `jump.so` beside `jumpview`.

```sh
bash experiments/jumpview/build.sh --both ./jump-desktop
cd jump-desktop
./jumpview
```

The desktop opens at the same blocked step. Press **C** three times
for the side view. Press **T** to read the full trace. Press **T**
again to return. The short bar ends where a run stopped. The empty
pane has no readings beyond that point.

![After · Linux desktop at the first blocked step](after/linux.png)

Start with `./jumpview first.pack` to record your own A, or pass a
second pack to compare immediately. Drop one regular pack file on the
window to replace B. The desktop rejects symbolic links. Press **Esc**
to close the trace, discard B, then quit. **Q** quits directly.

Press **A** or **B** to save `original.gscn` or `revision.gscn` in the
working directory. The host writes a temporary file and links the
completed file to its final name. Use a directory that supports hard
links. Existing destinations stay intact. Move a previous export to
a new name before saving again.

[Trace at the minimum window size](after/linux-trace.png)

## Find the obstruction

1. Choose **Side**. At boundary 59 the gold courier clears the original
   deck. In B the red box blocks the courier. Its top is one square
   (25 cm) higher.
2. Choose **Trace**. Input 58 requested 2,700 units of forward motion.
   A moved all 2,700. B moved 1,200 before its right face reached deck
   90 at X = 163,800. Neither courier has floor support yet.
3. Close the trace and step right once. At boundary 60 the original
   lands. B keeps falling. Choose **Fall 98** and step forward again.
   Only A has an observation. The stripes mark its 82 unpaired boundaries.
4. Press **F** to return to 59. Choose **Scene** and select **Arrow only**.
   This pack has the raised sample's artwork and the original box.
   The courier and movement traces agree through 180. The downloadable
   recordings also match byte for byte.
5. Select **Raised deck**, then **Collider 1**. The first change to the
   world precedes the first change to the courier. The spawn view at
   boundary 0 still shows the Gantry course. Input 0 installs both decks.

![After · The revised deck limits forward motion on input 58](after/scene.png)

![After · The gold box meets the raised red collision surface](after/side.png)

## Try a later press

Start with the raised deck at boundary 59. Press **J** or choose
**Jump 1 tick later**. The inspector pauses. A now shows the previous
revision. B uses the same pack with just the jump press moved from
input 0 to input 1. The original pair stays available for undo.

![The two press timings at the raised edge](after/later.png)

1. Check **Support**. A hits the side after moving 1,200 units on X.
   B moves all 2,700 and lands on deck 90. A still falls at 98.
   Step past the fall. Only B has observations through 180.
2. Press **F** to see the first change at boundary 1. A jumps on input
   0. The launch platform stops B's downward movement for one tick.
   Step right to see B jump. The boxes match throughout the paired
   interval. In the browser, choose **Pinned 59** to return to the edge.
3. Save either run with its download arrow or press **A** or **B** on
   Linux. The filenames are `before.gscn` and `later.gscn`. The first
   matches the raised revision. Check both in the
   [terminal](../../release/gantry.md#land-on-the-same-raised-deck).
4. Press **J** again or **Esc** outside a dialog to restore the previous
   pair and selected boundary. Close the trace first with **Esc**.
   Undo the delay before changing or discarding a deck.

Try this with your own revision. A delay can still miss the deck.
Watch the contacts and the range each attempt reached.
[Linux example](after/linux-later.png) · [Phone example](after/phone-later.png)

## Reopen the same jump

1. Start with the sample pair at boundary 59. Press **J** for the later
   jump and **End** to see it standing alone at boundary 180. Select
   a view and adjust the camera.
2. Press **S**. The browser downloads `jump.fjmp`. On Linux, the
   inspector saves that name in the working directory. Move an earlier
   file first. The desktop keeps existing files intact.
3. Reopen the inspector. Drop the study on either pane or window.
   In the browser you can also choose **Open study** (**O**).
   On Linux you can start with `./jumpview jump.fjmp`.
4. Check that playback is paused at 180 with your camera and view.
   Press **J** to recover the original deck comparison at 59.

The same controls work for a single deck or a comparison without
a timing edit. **Save study** keeps the artwork, boxes, recipes,
observations, view and both positions when applicable. The destination
uses its own aspect ratio. Original file names, paths and open dialogs
stay on the source machine.

Opening a study replaces the entire session, including any previous
undo pair. Save your current work first. The inspector checks the
[complete file](../deckjump/STUDY.md) against a fresh replay and stages
the graphics before replacing the live views. A failed check or upload
keeps the existing recordings and undo available. A new build with
different results can reject an old study. You can also
[inspect and extract a study](../deckjump/README.md#keep-the-investigation)
with the matching terminal build.

## Try a local asset

[Convert a GLB](../assets3d/README.md) to a local FWA1 pack. Drop it on
A or use **Open original**. This records a new jump and clears B.
Drop a second pack on B or choose **Try revision**. Use the same support
ID for both decks. The [placement and input rules](../deckjump/README.md#try-another-deck)
are identical to the terminal tool. Press **Esc** outside a dialog to
discard B. Choose **Controls → Restore sample pair** to start over.

The inspector prepares and validates the replacement before switching.
If a file fails to load, the previous recordings and camera stay in place.
The download arrow in either pane saves a GSCN recipe for
[`yardcli`](../gantry/headless/README.md). Keep the pack separately for
its mesh and texture. For example, use the downloaded files in the same
directory as the CLI.

```sh
./yardcli --inspect revision.gscn 59
./yardcli --compare original.gscn revision.gscn
```

## Controls and scope

- Space plays or pauses. The arrow keys step one boundary. Home and
  End go to the endpoints. Drag the timeline to seek. Playback samples
  recorded boundaries at 60 ticks per second. A slow display can skip
  pictures without skipping simulation inputs.
- **F** goes to the first difference in constrained motion, or to the
  first changed box if there was no such difference. A contact can
  allow the full requested step. **Trace** shows the first contact,
  collider, movement trace and courier changes separately.
- Drag a scene to orbit both views. Scroll to zoom. The browser also
  supports **+** and **−**. **W** switches to the wide camera. **R**
  resets the camera.
- **C** cycles through the artwork, artwork with bounding boxes,
  solid bodies, and an orthographic side view. The side view includes
  solids that overlap the courier in Z. A face touching the courier's
  Z range without overlapping it is outside the section.
- **1**, **2** and **3** select the original sample, arrow edit and
  raised sample as B. The sample ID is 90. Deck comparisons repeat A's
  controls. All comparisons end at the shorter run's last observation.
- On Linux, **4** to **8** jump to the first changed box, actor,
  incoming trace, contact or support, and motion limit, in that order.
  A dash means no change in the paired interval. In the browser,
  open **Trace** to read all five marks.
- Movement uses 36,000 units per metre.
  The trace uses the same units per second for velocity.

[Small screen example](after/phone.png). The page stacks the two views
and scrolls on narrow screens. Use the headers and controls to scroll
past the orbit surfaces.

## Verify

`bash experiments/jumpview/build.sh --check` needs the desktop build
tools, SDL2 with the offscreen video driver, Mesa, Node.js, Chrome and
a locally cached `uv` Playwright package.
It runs check, lint, native development, release and guarded release
tests. It builds both headless tools and compares GSCN bytes, reads all
40 fields at 642 boundaries against GOBS and compares selected native
and Wasm camera and vertex streams. The offscreen desktop checks
playback, seeking, both pairs of saves, undo, both fall orders, file
drops and a failed texture upload. Offline Chrome exercises the actual
downloads, timeline, replacements, undo, rejected edits and WebGL recovery.
The tests exchange single, paired and timing studies between the
terminal, native library and WebAssembly. The Linux probe saves a study,
reopens it through the startup path and checks undo. To inspect a local
study offscreen, run the following from the desktop build directory.
Use a new output directory. The command writes the reopened frame, a
second frame after undo if applicable and a fresh copy of the study.

```sh
SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 ./jumpview --test jump.fjmp study-check
cmp jump.fjmp study-check/jump.fjmp
```

These checks do not establish physical GPU or display timing.
