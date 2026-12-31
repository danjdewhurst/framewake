# Why did the attack miss?

Tern starts an attack on Signal pier. A hit interrupts the blend one
tick before the strike. Open the original take, remove the hit from a
trial, and inspect the first change.

## Build

Use Blood 0.0.25, Clang and LLVM's `wasm-ld` from the repository root.

```sh
mkdir -p target
export BLOOD_WASM_LD="$(command -v wasm-ld)"
blood build animator --target wasm32-unknown-unknown --emit cdylib --release -o target/animation.wasm
blood run webexport.main -- animation
```

Open `target/animation.html` locally. This is a separate Studio page. The
engine, original artwork, example and notices travel in that file.
It needs no server, network or account. Keep a download before closing
the page. A reload starts again with the demo.

![Tern takes damage at boundary 41](../docs/animation-hit-after.png)

## Change one input

1. Use **Previous tick** to inspect boundary 40. The blend from Walk to
   Attack has reached 43.7%. The attack has reached local tick 6.
2. Go to boundary 41. **Hit** interrupts the blend. The new state has
   weight 33.3%. Damage fires on entry and health drops to 90. The old
   helmet cell remains visible until the destination reaches half weight.
3. Set **Input** to **No cue**. Choose **Remove cue**. Studio keeps
   boundaries 0 through 40 identical. At 41 the trial stays in Attack.
   Advance one tick. The Strike marker fires at 42. In the original the
   first strike is at 104.
4. Compare **Original** and **Trial** at 180. Both show seven steps.
   The original has one strike and 90 health. The trial has two strikes
   and 100 health. Try moving backwards and forwards over either marker.
   A seek reads a result without delivering an event.
5. Use **Save take** on each side. **Discard edits** returns to the
   original sequence at the boundary before your first edit. It clears
   the edit history after confirmation.

The transport uses a 60 Hz timeline. The number is the boundary after
processing a cue. A cue at 41 applies during the step from 40 to 41.
Boundary zero shows the initial pose. Click a state bar or diamond to
seek, drag the slider or type a boundary. Crowded diamonds stack in rows
at their exact ticks. Tab moves through each track in time order. Press
Enter or Space on a diamond to seek. Space plays or pauses when no
control has focus. Arrow keys step outside inputs and selectors.

## Author a clip

Select **Attack** to preview only that clip. Choose **Rig** to see
the parent links and the ten weighted vertices of the scarf. The gold
joint is the selected bone. In this view the tick number is local.
**Back to sequence** restores the sequence cursor. Switching takes keeps
the local tick when it exists in both clips. If the other clip ends
earlier, Studio stops at its last tick. When you preview a clip that
exists only in Trial, choosing **Original** or undoing the clip’s creation
takes you back to the sequence cursor.

![Attack pose, joint hierarchy, keys and marker at tick 8](../docs/animation-rig-after.png)

Damage follows the helmet. Strike extends from the wrist. The shadow
follows the hips horizontally and stays on the pier as Tern rises. This
test pose moves the hips 100 pixels right and 10 pixels up.

![The strike starts at Tern’s fist after translating the pose](../docs/animation-translated-after.png)

- Choose a bone and tick. **Pose key** edits the offset from the bind
  pose in pixels and clockwise degrees. The first key for a bone starts
  at zero. Adding a later first key inserts a neutral start.
- **Sprite key** changes the helmet cell. **Event marker** adds one Step,
  Strike or Damage at the selected tick. Reopen a key to change or remove
  it. Keep the starting sprite key and the starting pose of a keyed bone.
- **Clip settings** changes the name, duration and looping. Remove later
  keys before shortening a clip. The first state is the initial state.
- Try **Create a clip**. Name it **Bow** and leave it at 24 ticks.
  Select Helmet. At tick 7 add a pose key with rotation 34. Add a Step.
  Create a transition from Idle to Bow with trigger Rest and a seven-tick
  blend. Return to the sequence. Set Rest at boundary 1. Inspect the
  result at 8. Edit the transition to try a cut or remove the edge.

Each clip accepts one destination per trigger. An input wins over
completion. A loop cannot have a completion transition. When an edge
interrupts another blend, the source is the previous visible pose.
The incoming clip advances from tick zero during the blend. Only the
incoming clip can emit a marker on entry. A cue without an edge has no
effect on the state. The clip continues normally.

The editor verifies the entire replacement before accepting it. A failed
edit preserves both takes. Undo and redo retain up to 25 trial revisions
plus the original. Editing after undo discards the redo path. Comparing
the original locks its controls until you return to Trial.

## Save and inspect

**Save take** downloads a [recording](../docs/game-runs.md#fwrn-version-1) with its
source project, inputs, typed observations and marker events. **Export
JSON** downloads editable source. Both save the selected sequence,
including when you preview a clip alone. **Open** accepts either format.
Opening a take makes it the new original. It does not import undo history.
New edits use the next take number above all opened and created takes
in this tab. Numbering starts again on page reload. Use different names
for downloads from independent sessions.

Each take has its own recording header. Tern is born at boundary zero
with the same identity in every take. For the removed Hit,
`recording.Run.compare` reports a matching lifecycle at all 181 boundaries.
The input differs at tick 40. Fields and events first differ at boundary
41. The initial snapshot differs because it includes the edited project
and take number. There are no later snapshots.

Early trial files used the take number as Tern’s birth identity. Studio
accepts those files only if it can reproduce every byte with that
identity. Saving a new copy uses the shared identity. The source file
stays unchanged.

```sh
blood build poses.main --release -o target/poses
target/poses demo > target/tern.json
target/poses record target/tern.json > target/tern.fwrn
target/poses report target/tern.fwrn > target/tern-report.json
```

Use fresh destinations for shell redirections. A refusal returns 1.
An output failure returns 2. Discard partial output. Read
`shots[41].decision` for the source, destination, reason, interruption,
age, sample, weight and marker. Compare `local`, `joints`, `scarf`,
`cell` and `score` at the same boundary.

Version 1 uses game 7, a fixed nine-bone rig, atlas 1 revision 1,
four helmet cells and a three-second sequence. A project fits in 64 KiB.
A take fits in 512 KiB. The editor allows 32 states, 1–180 ticks per
clip and unique names up to 32 UTF-8 bytes. Each clip holds at most
512 pose keys, 128 sprite keys and 128 markers. The sequence has at most
one cue per boundary. The reader rebuilds the sequence and checks the
whole recording before replacement, including the original project.

## Reuse the runtime

The [clip clock](../clips/timing.blood) has no rendering dependency.
A length of N plays local ticks 0 through N−1. Looping wraps. A held
last pose emits no more markers. A blend of N ticks gives the first
destination pose a weight of 1/N, rounded down to thousandths.
Durations zero and one cut immediately.

Open a validated [graph](../pose2d/graph.blood) with
`pose2d.Player.open(move graph, cells, initial)`. Use
`player.frame().decision` once at entry, then `player.step(signal)`
once per simulation tick. Zero means no external input. Keep gameplay
changes with the tick. [The recorder](animation/trace.blood) is an
example. Studio prepares all 181 observations when you change the
project. Drawing never advances the player.

The [runtime](../pose2d/player.blood) accepts up to 12 bones, 3,600
ticks per clip and 256 edges. Put a parent before its children.
Local X and Y offsets are integers from −2,048 to 2,048. Rotation keys
range from −360 to 360 degrees. Interpolation uses signed integer
division toward zero and follows the authored angle. Looping poses
interpolate back to the first key. Sprites step between cells.

Call `player.skin()` once per pose. A [vertex](../pose2d/skin.blood)
has an unposed position, two bone indices and a weight for the second
bone in thousandths. The first bone gets the remainder. Fractional
pixels round towards the influence with the lower bone index so shared
vertices agree even if the influence order differs. The two scarf
bones share the centre column equally. The browser draws eight textured
triangles using the recorded positions.

## Verify

After both builds, use Node and Python Playwright with Chrome installed.

```sh
blood test clips pose2d studio/animation --engine native --release --guard
node studio/animation/engine_test.mjs
python3 -IB studio/animation/play_test.py
```

The native test checks the streaming player against every saved pose
under a zero allocation and buffer copy budget. The Node test compares
the complete native and Wasm reports and recording bytes. Chrome checks
all 181 poses in each take against the native report, including joint
transforms and weighted scarf vertices. At 30, 60 and 144 Hz and across
one-second stalls it checks the displayed source, destination, trigger,
interruption, weight, cell, event and score. It compares sampled canvas
images in the same browser and checks the shadow and effects after
moving joints. The phone test uses emulated touch.

![Animation timeline on a narrow touch screen](../docs/animation-phone-after.png)
