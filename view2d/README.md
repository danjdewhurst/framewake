# 2D cameras, layers and particles

Follow a character, frame a clearing, scroll a forest and scatter leaves.
This Blood package reads finished game states and never changes them. Turn
every effect off and the same inputs still give the same run.

![The walker at the hollow tree, with the fireflies' birth area selected](../docs/view2d-hollow.png)

## Try Fernway

[Build Studio](../studio/README.md#build), open `target/framewake.html` and
choose **Game projects → Fernway**. The page works offline.

1. Press **Play**. The camera follows the walker, shakes at the hard landing
   at boundary 273 and zooms in at the hollow tree.
2. Select **Effects**, turn off **All effects** and choose **Apply changes**.
   **Compare runs** reports 0 of 491 changed boundaries.
3. Choose **Discard**. Select **Trees**, set **Depth** to 90 and apply. The
   trees now scroll almost as fast as the ground. An **Order** of 5 moves
   them in front of it.
4. Select **Leaves**, turn off **Rebuild after a seek** and apply. Set
   **Effects → Preview a seek to** to 270. At 270 the air is empty and the
   leaves return over the next ticks.

Without a browser, save a frame for any display shape or measure the cost.

```sh
export BLOOD_OFFLINE=1
mkdir -p target
blood build hollow.main --release -o target/hollow
target/hollow frame 480x270 400 target/wide.png
target/hollow frame 390x844 400 target/phone.png
target/hollow frame 480x270 400 target/plain.png --plain
target/hollow cost
```

![The same boundary on a wide and a tall display](../docs/view2d-shapes.png)

## Use it in a game

Copy `births/`, and `view2d/` without its `fernway` and `hollow` folders, next
to your `draw` package. Add both to your workspace and `view2d` to your
dependencies.
[Fernway](fernway) shows each step. Its [rules](fernway/world.blood) do not
mention the camera. Its [look](fernway/look.blood) holds the authored
settings and its [stage](fernway/paint.blood) paints a boundary.

- **Follow.** Call `Camera.step(shot, target)` once after each tick and keep
  one `Pose` per boundary. A `Shot` sets the zoom, dead zone, catch-up, look
  ahead and blend time. Reading an earlier pose needs no replay.
- **Transitions.** Pass a different `Shot`. The camera eases from the visible
  pose, even during another blend. `hold` frames a fixed point. A `blend` of
  0 cuts.
- **Bounds and displays.** `Pose.frame(design, output, bounds)` fits the whole
  design area into any output and shows more of the world along the longer
  side. It stays inside the bounds and centres a level that is too small. The
  corner sits on a whole world pixel, so layers never jitter against each
  other. `Frame.locate` gives the output pixels that show a world rectangle,
  or nothing when none do. `Frame.project` also places things out of view.
- **Shake.** `Pose.shaken(shakes, boundary, amount)` offsets one frame and
  leaves the camera alone. Keep the list in boundary order. Pass 0 for
  players who turn shake off. Offer that choice in your game.
- **Layers.** `Screen.layer` gives the coordinates for each `Layer`. Depth 1000
  moves with the world, smaller depths lie further back and larger depths
  pass in front. `paint_order` sorts by `order` and keeps the list order
  for equal values. Paint copies -1 to `Layer.copies` of a repeated image.
- **Particles.** `Pool.fill(emitters, cues, boundary, seek)` replaces the pool
  with the particles at a boundary. Add a cue for each game event, such as
  a landing, with `Cues.push`. Call `Pool.clear` while effects are off.

Keep poses, cues, pools and looks out of saved game state. A replay builds
them again from the recorded ticks.

## Seeds and seeking

Every emitter needs an explicit `seed` and a range of lifetimes. A particle's
path depends only on its emitter, its birth and its age, so a seek needs no
warm-up. Choose what the viewer sees after one.

| Policy | After a seek |
| --- | --- |
| `Rebuild` | The same particles as uninterrupted play |
| `Restart` | Empty at first. It matches uninterrupted play again after the longest life |

Pass `.Some(boundary)` of the last seek, or `.None` before the first one. Only
`Restart` uses it. It leaves out every particle born at or before the seek.

## Limits and cost

A pool holds up to 4,096 particles and a life lasts up to 600 ticks. `fill`
refuses emitters whose steady births could exceed the pool, before it
writes anything. Cues share the remaining room. Each cue reserves its whole
burst, newest first. A burst that does not fit whole is left out and
`Pool.dropped` counts its particles. A seek can hide a burst but never frees
its room.
`Cues.push` refuses a cue that is out of order and more than 4,096 cues within
600 ticks. Shake uses the newest 64 impacts within 600 ticks. Zoom ranges
from 25% to 800%.

Measured with `target/hollow cost` at 480 × 270. The release build used one
thread of a virtual machine on an AMD Ryzen 7 3800X. The machine was busy
with other work, so the slowest frames include waiting. Each run took 2,000
samples per row after 200 warm frames. The table shows the worst value of
six runs. Two runs gave the long tail in the last row. In the other four,
its 99th percentile stayed below 1.25 ms and its slowest frame below 2.6 ms.

| Work | Median | 99th percentile | Slowest |
| --- | --- | --- | --- |
| Fill 4,096 steady particles | 0.25 ms | 0.30 ms | 5.72 ms |
| Fill from 3,600 live cues | 0.25 ms | 0.42 ms | 6.96 ms |
| Frame without effects | 0.13 ms | 0.29 ms | 3.09 ms |
| Frame with Fernway's effects | 0.47 ms | 0.81 ms | 2.44 ms |
| Frame with 4,096 particles | 0.82 ms | 4.07 ms | 20.50 ms |

The times cover painting into memory and exclude presentation. Outside the
timer, the program compares every fill and frame with one from new storage. The
measuring thread made no heap allocation and no managed buffer copy. That
count leaves out pixels: scaling a frame writes repeated rows with a plain
memory copy. A full pool reserves 128 KiB. Studio reserves a new stage for
each frame it shows, so measure the game itself for its budget.

Run `blood test view2d fernway --engine native --release` for the checks.
They compare direct seeks with uninterrupted play, keep the walker in view
on five display shapes at every boundary and compare the walk with all
effects disabled.
