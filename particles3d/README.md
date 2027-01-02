# 3D particles

Show smoke, sparks and trails over a recorded 3D game. The particles of a tick
follow from the recording, the seeds and the tick alone. So you can pause, step
back or try another jump, and every burst is there once.

Try [Cinders](../experiments/cinders/README.md) first. It puts one effect over
two games. This package is experimental and apart from the 2D release.

## Add an effect to your game

Copy `births/` and `particles3d/` next to the engine packages and add both to
your workspace. Add `particles3d/draw/` if you draw with
[effects3d](../effects3d/README.md). A headless game needs neither.

1. **Describe the parts.** An `Emitter` with `every` makes births at a steady
   pace. One without it makes a birth for each burst that you record.

   ```blood
   let parts = [
       particles3d.Emitter { seed: 41, every: 1, life: particles3d.Span { lo: 80, hi: 120 }, capacity: 120, lift: 900 }
       particles3d.Emitter { seed: 7, count: 90, life: particles3d.Span { lo: 20, hi: 40 }, capacity: 270, lift: -60_000, drag: 20 }
   ]
   ```

2. **Say where things were.** Give each part a `Way`. Call `Way.push` with the
   place of the source after each tick, or use `Way.still` if it never moves.
3. **Say what happened.** Call `Bursts.push` with the recorded event, such as a
   landing, its tick and its place. Do not use the picture or a clock for it.
4. **Show a tick.** Call `Pool.fill(parts,ways,bursts,boundary)`. Read the
   particles from `Pool.live`.
5. **Branch.** Call `Way.keep` and `Bursts.keep` with the last tick that both
   runs share. Then push what the new run does.

Nothing flows back. The game never reads a particle, so it plays the same with
effects, without them, and with no screen.

| Setting | What it does |
| --- | --- |
| `seed` | Picks all random numbers of a part. Each birth has its own stream. |
| `life` | Shortest and longest life, 1 to 600 ticks. |
| `space` | `World` particles stay where they were born. `Local` ones go with the source. A local burst keeps its distance from it. |
| `capacity` | Room for this part only. Other parts never take it. |
| `overflow` | `KeepNew` ends the oldest births early. `KeepOld` leaves new births out. |
| `reach` | Half the size of the box where particles are born. |
| `x`, `y`, `z`, `outward` | Ranges for the first speed, in thousandths of a unit for each tick. |
| `lift`, `drag` | `lift` adds to the speed along Y in each tick. `drag` takes thousandths of the first speed away. It does not slow what `lift` added. |

[births](../births/births.blood) has the seeds and the rhythm. The
[2D particles](../view2d/README.md) use the same code.

## Draw them

`Painter.write` sorts the particles from far to near and makes a square for
each that looks at the camera. Put the draw from `particledraw.draw` after your
scene. It reads the depth of the scene, so walls hide particles and smoke fades
softly where it meets a floor. Particles do not hide each other by depth, and
they take no light from the scene.

Tell `particledraw.arguments` which camera drew the scene: `.Perspective` or
`.Parallel`, with its near and far plane. The two keep depth in different ways.

Add pictures to a `Sheet` by name. Each is 64 × 64 bytes of cover. A `Look`
names its picture with `Sheet.find`. If it is not there, you get a soft disc and
the name is in `Sheet.missing`. So a missing file never stops a game.

Close the renderer to free the picture on the device. `Sheet`, `Pool` and
`Painter` are ordinary values and go with their owner.

## What a seek can and cannot show

A seek costs the same as the next tick. It gives the same particles, bit by bit,
as if you had played up to there. This has limits:

- A steady `World` particle needs the place of its source at its birth. A `Local`
  one needs it now, and a local burst both. If your way does not go that far,
  those particles are left out, and `Filled.unknown` counts them.
- A trail spreads the particles of a birth over the tick before it. The first
  place of a way has no tick before, so they all start there. Push one place more
  at the front if you need that birth exactly.
- Particles know nothing of walls. They fly through a floor until they fade.
- A changed setting applies to the whole recording, the past too. Call
  `Bursts.admit` after you change the count, longest life, capacity or overflow of
  a part with bursts. It decides again which ones have room. Until then `fill`
  and `push` refuse that part.
- Each birth keeps its room for the longest life of its part, even when its own
  particles end sooner. So a pool can look less than full.
- `Filled.crowded` counts the particles of births without room. It includes
  those that would have ended by then.

## Limits

A pool holds up to 16,384 particles and a birth up to 4,096. There is room for
4,096 bursts in 600 ticks. `fill` refuses parts that ask for more than the pool
has, and keeps what it showed before. Positions reach 27 km from the origin at
36,000 units to a metre.

The count is not the whole cost. Large particles that lie behind each other
cost far more to draw than to compute. See
[what it costs](../experiments/cinders/README.md#what-it-costs) on two software
devices. Keep smoke small, short or thin where the camera comes near.

## Check it

```sh
export BLOOD_OFFLINE=1
blood test births particles3d particledraw --release
bash experiments/cinders/build.sh --regression
```

The tests show ticks in every order and compare them. They play a branch against
a run that only ever went that way. A slow list of births checks which ones a
full pool keeps, also after a setting has changed. Others cover both spaces, the
numbers for speed, and values that are refused. `build.sh --check` draws one
particle before and behind a wall with both kinds of camera.
