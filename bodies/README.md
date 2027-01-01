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

The tool never replaces a file. Choose a new name for each output.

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
- **Drag.** Each tick starts by removing `drag` thousandths of the velocity
  and spin. Gravity acts after that.
- **Filters.** Two bodies meet if each one's mask has a bit of the other's
  layer.
- **Joints.** A `Hinge` turns about one point and `drive` gives it a motor. A
  `Tie` keeps two points between two distances, for a rope or a rod.
- **Contacts.** `touches` lists the pairs of the last tick with a phase, a
  point, a normal and the push. Use the push to decide what broke or rang.
- **Queries.** `at`, `over` and `ray` find bodies at a point, in a rectangle
  and along a line. Rectangles start at one unit wide and high.

Framewake's character and tile controllers do not use this package and
behave as before. To let crates react to a character, give it a `Moving` body
and set that body's velocity from the controller's movement in each tick.
Nothing pushes the character back.

## What a replay can rely on

`World.encode` writes every value that a later tick reads, including the
pushes that the next tick starts from. Equal bytes mean equal futures. `fork`
copies a world for a branch. `decode` refuses a file that is cut short, has
parts that do not fit together or has a number outside the limits. It has no
checksum, so a changed byte can still give a valid but different world. Put the
bytes in a recording, as the scrapyard does, or add your own check. A
recording has a checksum, and a verified replay also compares every tick.

- **Order.** Slots give the order. `add` takes the lowest free slot. Each
  step solves joints in the order that they were made, then contacts by lower
  and higher slot. `touches`, `at` and `over` use slot order. A ray
  treats bodies within 1/16384 of a unit of the first hit as equally far, and
  reports the lowest slot of them. An edge counts as part of its body. Add bodies in
  a fixed order, because another order can give another result.
- **Numbers.** There is no floating point. Products that need more than 64
  bits are scaled first, and values outside the limits below are refused or
  capped. The release tests run extreme masses, speeds and crowds with no
  overflow.
- **Failure.** `step` returns false if a body leaves the world or too many
  pairs come near each other. The world then stays at the tick before.

The tests save the scrapyard's demo every 30 ticks, seek to each of its 720
ticks and compare the whole world with uninterrupted play. They branch at
six checkpoints and at twelve ticks between checkpoints, and play on to the same
end. Each recorded tick holds a 64-bit
hash of the world, and each checkpoint holds all of it. The browser test
compares those hashes for the same demo in Chrome with the native recording.
It also compares every pixel of one tick. Only Linux x86-64 and Chrome's
WebAssembly have been compared.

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
| Box and circle | 2 to 1,024 units wide and high, or a radius of 1 to 512 units |
| Rectangle for `over` | 1 to 1,024 units wide and high |
| Polygon | Three to eight corners with coordinates from -1,024 to 1,024 |
| Speed | 64 units per tick on each axis |
| Spin | One radian per tick, or less where the furthest edge would pass 64 units per tick |
| Free body | Mass from 0.25 to 131,072, at least one unit from its centre to each side and at most 192 units to its furthest edge |
| Ray | 1,024 units on each axis |

A tick has 4 to 64 steps. The fastest body sets the number, so that
bodies move about a unit or less in each step. At the very highest speeds a
body that also spins can move a corner by up to 2.5 units. Fast projectiles therefore do not
pass through thin walls, but one fast body makes the whole tick cost more.

A contact acts in the step that reaches it, up to about a unit before the
shapes meet, and uses the direction between them at that moment. A fast and
small body can therefore leave at a slightly different angle than an exact
hit would give. A body that passes by is not pushed. If it also spins, the
turn of its corners counts as part of its path.

Contacts are slightly soft. A resting body sinks in by about an eighth of a
unit. A hard hit with no bounce still parts at about 5% of its speed. A hinge
on a swinging arm of 180 units gives by up to a quarter of a unit. A rope
of ten links stretches by up to 2.5 units at each joint under a load of 50
times a link's mass. Use heavier links or a `Tie` to limit its length.
Resting bodies do not go to sleep, so they cost the same as moving ones.

## Cost

Measured with `target/yard cost` in a release build on one thread of a
virtual machine with an AMD Ryzen 7 3800X. The machine was busy with other
work, so the slowest ticks include waiting. Each scene warms up for 240 ticks. The program then times 1,200 ticks.
The table shows the worst value of three runs.

| Work | Median | 99th percentile | Slowest |
| --- | --- | --- | --- |
| Wall of 25 crates | 0.23 ms | 0.36 ms | 0.37 ms |
| Wall of 100 crates | 1.08 ms | 1.54 ms | 1.66 ms |
| Pit of 200 balls and crates | 1.16 ms | 1.40 ms | 2.83 ms |
| Pit of 1,000 balls and crates | 7.36 ms | 11.28 ms | 37.32 ms |
| Bridge of 40 planks with 9 crates | 0.13 ms | 0.19 ms | 0.23 ms |
| Recorded scrapyard with 29 bodies | 0.11 ms | 0.66 ms | 0.71 ms |

The time covers one `World.step` and excludes drawing. The scenes made no
heap allocation on the measuring thread. The recorded yard covers the 720
ticks of the demo with its rules and recorder. It plays each tick on a copy, so
that a refused recording leaves the yard as it was. That takes about 46 heap
allocations per tick. Its slowest ticks also write a checkpoint.

Run `blood test bodies scrapyard yardweb --engine native --release` for the
checks.
