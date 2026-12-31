# Framewake Studio

Open [the offline editor](../docs/play.md#try-framewake-studio) in a browser or [build it locally](README.md#build). Studio starts in the Crossing editor. The file includes the Blood simulation, the renderer and a complete example. Nothing is uploaded. Save your work before closing or reloading the page.

In a local build, choose **Game projects** to [inspect Mote and Crossing](PROJECTS.md) in the same view. On a phone, open the project menu first. Each game supplies its scene hierarchy, components and breakpoints. Return with **Editor** or **Esc** to continue the Crossing project below.

To build a new 2D level, choose [**Scene builder → New project**](LEVELS.md). This opens a separate workspace. **New scene** on the Crossing menu still starts a flat pier.

## Find the missed jump

Open the project menu next to the Framewake logo and choose **Load harbour demo**. The original falls. The trial uses the same buttons with three extra ticks of jump grace. Turn on **Ghost** to draw the other actor at the same boundary. The ghost disappears when the other run has no sample.

The first change in the controller happens two ticks before the first change in position. Use the buttons in **Compare runs** to visit each change.

| Choose in Compare runs | What to check |
| --- | --- |
| Left platform | Tick 27 ends at boundary 28. The courier is airborne. |
| Grace differs | At boundary 28 the original has no grace left. The trial has three ticks left. The positions still match. |
| Jump pressed | Pause at boundary 29. Tick 29 uses Right and Jump in both runs. |
| Position Y differs | At boundary 30 the original is at Y 190. The trial is at Y 177. |

Choose **Jump pressed**. In **Inspector**, look below the input buttons. Select **Original**. The courier has no ground or grace, so the jump fails. The press stays buffered for three ticks. Select **Trial**. Two ticks of grace remain, so the courier jumps immediately. The position above the input is the starting position. The explanation shows where the tick ends.

![Jump pressed at tick 29 with two ticks of grace left](../docs/studio-decision.png)

To inspect the step off the pier, choose **Left platform** and press **←** once. To inspect the landing, enter boundary 49 in the trial. The platform shortens the fall from ten pixels to seven. Ordinary walking omits the downward pull that the floor cancels each tick.

The inspector explains one played tick while paused. The final boundary has no next tick, even if the recording has unused inputs. Finish a live take before inspecting its ticks. On a [touch screen](../docs/studio-decision-touch.png), scroll down to read the explanation below the game.

A tick advances the game once. Boundary 0 is the spawn. Boundary 30 shows the result of tick 29. Each highlighted row shows the value in **Original** followed by the value in **Trial**. Select the row to inspect that boundary.

Studio checks the [courier](../docs/compare.md) at every shared boundary. It compares position, velocity, contacts, jump state, grace, buffered presses and outcome. The separate world comparison stops at the first difference in position or velocity. If both comparisons find the same first change, Studio shows it once. Neither comparison checks the buttons, movement rules or scenery directly.

Here the courier differs at 12 of the 40 shared boundaries. Choose **Last at 39** to inspect the fall. The trial continues for 302 more boundaries and reaches the beacon at 341. Those extra boundaries have no counterpart. A difference still counts when the two runs later agree.

Select **Trial**. Change **Jump grace** to 0 in **Inspector**. Both recordings now fall. Undo restores the successful trial. Rule, input and scene edits replay the whole recording from spawn. They keep any inputs after an early fall.

## Follow a field change

Choose **Field causes** in the project menu. Select the second **Damage**
row in **Watchpost · Hit in cover**. Follow **#8 Hit test** to see where
the east sentry saw the runner four ticks earlier. [Trace the health
loss](../docs/causes.md) or open a field trace from another game.

Studio pauses the current project while the panel is open. The examples
and imported traces stay separate from the Crossing recordings and undo
history. Use **Save JSON** in the panel to keep the report.

## Inspect a sound

In the harbour demo, choose **Audio** and **First sound difference**.
Tick 29 starts at audio frame 23,200. Original has no new sound. Trial
starts the courier's jump. Choose **Listen** to enable sound and play
that clip in isolation. The playhead stays at 29. Choose **Next sound**
to inspect the wooden landing at tick 49. Original has ended by then.

**Previous sound** and **Next sound** follow the selected run. The first
difference compares the effect triggered on each tick played by both runs.
A tick with no new event can still contain an earlier sound's tail. The
waveform scales each mono clip to its own peak. Compare the dBFS values
for absolute sample peaks before mixing. The inspector reads
the [synthesis settings](../docs/foley.md) used to make it.

**Playback** shows the last attempt to schedule this event during replay.
A late start can skip the attack or the entire clip. A scheduled sound can
still be cancelled by a seek or pause. Studio cannot tell what reached the
speakers. Listening to one clip leaves the replay observations unchanged.
These observations stay in memory and reset when Studio rebuilds the runs.

## Try your own controls

Choose a run. Drag its timeline or enter a boundary. **Take control** keeps all completed inputs through that point. If the chosen run has ended in a fall, arrival or the time limit, a take starts at the spawn.

- The **Ready** state waits for your first input. Choose **Jump pressed** in Trial before starting a take, then press Space and hold Right to cross the gap. Press P or the play button to start without moving.
- Hold Left or Right, or A or D. Tap Space to jump. Touch controls also work. A short jump press between ticks still counts.
- Press P to pause or resume. Losing focus pauses the take. Release and press movement keys again after a pause.
- **Keep trial** replaces the trial with the prefix and your recorded inputs. It drops later inputs. Undo recovers the previous trial.
- **Discard** or Escape returns to the previous view, boundary and input selection. Neither run changes.

## Edit a level

Choose **New scene** in the project menu for a flat pier, or select **Trial** in an existing project. Choose the **Scene** tab. Select a pier on the canvas or in the object list. Drag it to move it. Drag its lower-right handle to resize. For exact values enter the coordinates and choose **Apply geometry**. The numeric fields are a draft until you apply them.

![A selected pier and its dimensions in the Scene tab](../docs/scene-editor.png)

Move a pier to carry its supported spawn and beacon with it. Drag the spawn or beacon to snap to the nearest supporting surface under the marker. **+ Pier** adds a platform near the centre of the current view. Use the camera slider to reach other parts of the course. **Follow actor** recentres once.

An invalid change leaves the last valid scene in place. The editor checks support, clearance and [geometry limits](../docs/recordings.md#editing-the-course). It cannot guarantee that a jump is possible. Try the route before sharing it.

In **Inputs**, select a tick and toggle Left, Right or Jump. Opposite directions cancel. Jump is a press on that tick. Use **Append tick** to add a neutral input or **Trim here** to remove the selected tick and all later inputs. Unplayed inputs remain editable after a fall. Both recordings can hold up to 36,000 ticks each.

## Save, compare and share

**Original** is locked for ordinary edits. Use **Make trial the original** to replace it deliberately. **Restore original as trial** discards trial changes. The project menu also lets you import a recording into the trial alone. Undo and redo keep up to 32 changes in memory, including project replacements. Loading a new project does not save the previous one to disk.

| Action | Result |
| --- | --- |
| Open | Read a project or use one Crossing recording for both sides. |
| Save | Download a project with both recordings, the active side, project name, selected boundary and any applied clip. Undo history is excluded. |
| Export → Playable game | Download a standalone HTML game with the selected scene and recording. Anyone with the file can read its inputs. |
| Export → Recording | Download the selected [Crossing JSON](../docs/recordings.md), including unused inputs. |
| Export → Current frame | Save the game view as a 480 × 270 PNG without the ghost, guides or controls. |
| Export → Edit clip | Trim a replay, set camera keys and download a silent animated PNG. |
| Export → World timeline | Save resolved movement in [FWTL](../docs/recordings.md#framewake-timeline-version-1). The archive lacks raw buttons and scenery. It cannot reopen the project. |
| Export → Problem report | Download both recordings at the selected boundary with a note and a comparison summary. |

Save starts a browser download. Check that the file arrived before closing. Keep older downloads to recover work after a reload. Open a saved project with **Open** inside Studio.

### Direct a replay

Choose **Trial** in the harbour demo. Open **Export → Edit clip**.
The clip starts with the courier's usual follow camera. Use the slider,
step buttons or boundary field to select a shot.

1. Enter boundary 10. Choose **Set in**. Set camera X to 0 and choose **Add key**.
2. Enter 58. Set X to 50 and add another key. **Smooth pan** eases into this key.
3. At 121 add a key at X 260. At 159 choose **Set out** and add a key at X 355.
4. Choose **Play clip** from the end to preview all 150 frames.
5. Choose **Export APNG** to download the animation. Choose **Apply to project** to keep the edit. Then save the project.

X is the left edge of the camera in world pixels. One key holds a fixed
shot. A **Cut** holds the previous shot until the selected key. Select a
diamond by boundary in **Go to key** to update or remove it. Use **Reset
to follow** to remove all keys. Add or update the key before seeking
elsewhere. The clip can hold 128 keys.

The track and trim apply to both runs. Opening a shorter take limits the
trim to its last playable boundary. Keys outside that take are retained.
Close or press Escape to discard the draft. An applied edit is one undo
step. Neither action moves the game's selection. The track does not change
inputs, poses, the normal follow camera or a playable game export.

The animation loops at 480 × 270 with one image per boundary, including
both endpoints. Each frame requests 1/60 second. Viewers may play it more
slowly. Preview speed and display refresh do not affect the exported frames.
Choose up to 600 frames per download. Export stops if the compressed data
would exceed 64 MiB. **Cancel** stops rendering and keeps the draft open.

#### Optional MP4 with game audio

To add sound to the example above, install FFmpeg with H.264 and AAC
encoding and [build wake](#use-a-project-from-the-command-line). Use an
empty directory for the outputs. Name the downloaded project
`harbour.fw.json` and the animation `harbour.apng`. Run these commands
with `wake` on the path. They use only local data.

```sh
wake extract harbour.fw.json trial > harbour.json
wake audio harbour.json > harbour.wav
ffmpeg -nostdin -n -ignore_loop 1 -i harbour.apng -i harbour.wav \
  -vf 'setpts=N/(60*TB)' -r 60 \
  -af 'atrim=start_sample=8000:end_sample=128000,asetpts=PTS-STARTPTS' \
  -c:v libx264 -pix_fmt yuv420p -threads 2 -c:a aac harbour.mp4
```

For another trim, use the same recording and side as the exported frames.
At 48 kHz each tick lasts 800 sample frames. Multiply the first boundary
by 800 for the start. Add one to the last boundary before multiplying by
800 for the exclusive end.

### Report a missed jump

Choose **Jump pressed** in the harbour demo. Select **Export → Problem report** and describe the expected jump. **Download** saves `review.json` with both complete recordings, including unused inputs, rules and scenery. **Copy for agent** copies the summary, note and reproduction commands. Attach the downloaded file when sharing the text. If the clipboard is unavailable, the file alone contains the evidence. Check the project name, recordings and note before sharing.

Open the file in Studio to replay the selection, or run `wake review review.json` with the [command-line tool](#use-a-project-from-the-command-line). Studio recomputes the comparison. The optional `review` object contains `note` and `summary` for readers. Reopening and saving the project discards that object. Keep the downloaded report if you need the note. Reporting leaves the undo history and unsaved changes intact.

On a phone, scroll to the tools below the game. The game stays visible above the controls in portrait. Help is in the project menu on small screens.

![Comparing a jump on a narrow touch screen](../docs/studio-touch.png)

## Keyboard

| Key | Action |
| --- | --- |
| Left or Right | Step one boundary outside a take. |
| Home or End | Move to the first or last boundary. |
| Space | Play or pause with the timeline focused. Activate a focused button. Jump during a take. |
| P | Play or pause. |
| Ctrl or Command + Z | Undo. Add Shift to redo. |
| Ctrl or Command + S | Save the project. |
| / | Show help outside a take. |

## Use a project from the command line

Build `wake` from the repository root. Use fresh output paths. Shell redirection truncates an existing output before the program starts.

```sh
mkdir -p target
blood build wake.main --release -o target/wake
target/wake demo > target/harbour.json
target/wake set target/harbour.json grace 0 > target/fall.json
target/wake pair target/fall.json target/harbour.json 38 > target/jump.fw.json
target/wake extract target/jump.fw.json original > target/original.json
target/wake extract target/jump.fw.json trial > target/trial.json
target/wake compare target/original.json target/trial.json
target/wake compare-all target/original.json target/trial.json
```

Open `target/jump.fw.json` in Studio. The second recording is selected. Omit the boundary to start at 0. Use [a patch](../docs/edits.md) to change geometry, rules and inputs in one validated operation.

A version 1 project is a UTF-8 JSON object up to 526,336 bytes. It contains `framewake_studio` equal to 1, a nonblank `name` of up to 60 Unicode code points, two Crossing documents named `original` and `trial`, a `view` of `original` or `trial` and a nonnegative integer `boundary`. The selected recording must reach that boundary. The loader rejects invalid recordings, duplicate required fields and unsupported versions before replacing either run.
