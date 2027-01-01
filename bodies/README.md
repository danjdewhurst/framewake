# 2D bodies, contacts and joints

Stack crates, roll a barrel, hang a bell on a rope and balance a seesaw.
This Blood package moves circles, boxes and convex polygons with whole
numbers only. The same inputs give the same world on every host, so a run can
be saved, searched and branched like any other Framewake game.

![A recording of the scrapyard at tick 168, with the bell swinging and the tower leaning](../docs/scrapyard.png)

## Try the scrapyard

Build the offline page from the repository root. It needs Blood 0.0.25 and
`wasm-ld`.

```sh
export BLOOD_OFFLINE=1 BLOOD_WASM_LD="$(command -v wasm-ld)"
mkdir -p target
blood build yardweb --target wasm32-unknown-unknown --emit cdylib --release -o target/yard.wasm
blood run webexport.main -- yard
```

Open `target/yard.html` in Chrome.

1. Choose **Load the demo**, then **Roll**. The first shot knocks the top
   crate off the tower and into the bell.
2. Drag the slider to tick 40 and choose **Play on from here**. Fire at
   another angle. The page names the first tick where the two runs differ.
3. Choose **Switch runs**. The first run is still there with all its ticks.
4. Turn **Show splinters** off and load the demo again. The recording is the
   same.

Work on the same recordings without a browser.

```sh
blood build bodies/yard/cli --release -o target/yard
target/yard demo target/demo.fwrn
target/yard verify target/demo.fwrn
target/yard branch target/demo.fwrn 300 target/branch.fwrn
target/yard compare target/demo.fwrn target/branch.fwrn
target/yard frame target/demo.fwrn 168 target/168.png
target/yard cost
```

## Use it in a game

Copy the source files of `bodies/` without its `yard` folder. Add the package
to your workspace and dependencies. The [scrapyard's rules](yard/yard.blood)
show each step.

```blood
let w = bodies.World.new(64, 512, framewake.Vec2 { x: 0, y: 250 })?
let ground = w.add(bodies.Spec { shape: .Box { width: 1000, height: 40 }, at: framewake.Vec2 { x: 240, y: 262 }, motion: .Fixed })?
let crate = w.add(bodies.Spec { shape: .Box { width: 20, height: 20 }, at: framewake.Vec2 { x: 300, y: 232 } })?
let moved = w.step()
```

- **Units.** Lengths are world units, `y` grows downwards and gravity is in
  thousandths of a unit per tick squared. Positions and speeds have 20 binary
  places: `UNIT` is one unit. Directions, spins and parts of a ray have 30:
  `ONE` is one. `Point.whole` rounds a position for drawing.
- **Shapes and materials.** A shape is a circle, a box or a convex polygon of
  up to eight corners. Mass and inertia come from its area and density. A
  contact takes the geometric mean of both frictions and the larger bounce.
- **Motion.** `Fixed` bodies stay. `Moving` ones follow `set_motion` and
  nothing pushes them, which suits lifts. `Free` ones answer to gravity,
  contacts, joints and `push`.
- **Filters.** Two bodies meet if each one's mask has a bit of the other's
  layer.
- **Joints.** A `Hinge` turns about one point and `drive` gives it a motor. A
  `Tie` keeps two points between two distances, for a rope or a rod.
- **Contacts.** `touches` lists the pairs of the last tick with a phase, a
  point, a normal and the push. Use the push to decide what broke or rang.
- **Queries.** `at`, `over` and `ray` find bodies at a point, in a rectangle
  and along a line.

Framewake's character and tile controllers do not use this package and
behave as before. To let crates react to a character, give it a `Moving` body
and set that body's velocity from the controller's movement in each tick.
Nothing pushes the character back.

## What a replay can rely on

`World.encode` writes every value that a later tick reads, including the
pushes that the next tick starts from. Equal bytes mean equal futures. `fork`
copies a world for a branch. `decode` refuses damaged bytes.

- **Order.** Slots give the order. `add` takes the lowest free slot. Each
  step solves joints in the order that they were made, then contacts by lower
  and higher slot. `touches`, `at` and `over` use slot order. A ray that
  meets two bodies at the same distance reports the lower slot. Add bodies in
  a fixed order, because another order can give another result.
- **Numbers.** There is no floating point. Products that need more than 64
  bits are scaled first, and values outside the limits below are refused or
  capped. The release tests run extreme masses, speeds and crowds with no
  overflow.
- **Failure.** `step` returns false if a body leaves the world or too many
  pairs come near each other. The world then stays at the tick before.

The tests save the scrapyard at every checkpoint, seek to every boundary,
compare each world with uninterrupted play and branch from it. The browser
test loads the same demo in Chrome and compares all 720 ticks with the native
recording. It also compares every pixel of one tick. Only Linux x86-64 and
Chrome's WebAssembly have been compared.

## Keep cosmetic physics apart

The [splinters](yard/debris.blood) use a second `World` with its own random
seed. They read the contacts of the game and the game never reads them. The
recording does not hold them, so they vanish after a seek and do not come
back at the same place. The world drops new splinters when it is full. Only
the game's own world has the guarantees above.

Use this split for anything that a player may turn off. The page turns the
splinters off at first for people who prefer reduced motion.

## Limits

| Limit | Value |
| --- | --- |
| Bodies and joints | 1,024 each |
| Pairs near each other | 8,192 |
| Distance from the origin | 16,384 units on each axis |
| Shape | 1,024 units wide and high, or a radius of 512 units |
| Speed and spin | 64 units and one radian per tick |
| Free body | Mass from 0.25 to 131,072 and at most 192 units from its centre to its edge |
| Ray | 1,024 units |

A tick has 4 to 64 steps. The fastest body sets the number, so that nothing
moves more than about a unit in one step. Fast projectiles therefore do not
pass through thin walls, but one fast body makes the whole tick cost more.

Contacts are slightly soft. A resting body sinks in by about an eighth of a
unit. A hard hit with no bounce still parts at about 5% of its speed. A rope
of ten links stretches by up to 2.5 units at each joint under a load of 50
times a link's mass. Use heavier links or a `Tie` to limit its length.
Resting bodies do not go to sleep, so they cost the same as moving ones.

## Cost

Measured with `target/yard cost` in a release build on one thread of a
virtual machine with an AMD Ryzen 7 3800X. The machine was busy with other
work. Each scene warms up for 240 ticks. The program then times 1,200 ticks.
The table shows the worst value of three runs.

| Work | Median | 99th percentile | Slowest |
| --- | --- | --- | --- |
| Wall of 25 crates | 0.24 ms | 0.34 ms | 1.49 ms |
| Wall of 100 crates | 1.10 ms | 1.52 ms | 2.15 ms |
| Pit of 200 balls and crates | 1.18 ms | 1.66 ms | 3.69 ms |
| Pit of 1,000 balls and crates | 7.48 ms | 10.81 ms | 22.39 ms |
| Bridge of 40 planks with 9 crates | 0.12 ms | 0.17 ms | 0.22 ms |
| Recorded scrapyard with 29 bodies | 0.11 ms | 0.73 ms | 1.17 ms |

The time covers one `World.step` and excludes drawing. The scenes made no
heap allocation on the measuring thread. The recorded yard covers the 720
ticks of the demo with its rules and recorder, which allocates about once per
tick. Its slowest ticks also write a checkpoint.

Run `blood test bodies scrapyard yardweb --engine native --release` for the
checks.
