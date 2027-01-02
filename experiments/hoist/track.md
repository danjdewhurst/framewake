# The track

Can a game have a cart with springs, and a person whose body falls, and still replay?
This is the second place of [Hoist](README.md). It has the same solver, session, file
and hosts as the yard. Choose **Track** on the page, or run `hoist --track`.

![After · Tick 720. The cart has hit the person, and they lie across it with an orange frame around each part of their body. The panel says that they are down for 22 ticks.](struck.png)

## The answer

**Yes, if the game takes only four things from the solver.** The file has them, so the
same game comes back without any solver.

| What the solver tells | What the game does with it |
|---|---|
| A body sleeps and lies flat | It is solid, as in the yard. That is also how you climb on the cart |
| The cart meets the person, and is faster than 1.2 m/s | The person falls |
| All parts of the person lie still | The person gets up, near their hips |
| The cart is in the next gate, or sleeps in the bay | The course goes on |

All else is for the picture: where an arm lies, how the cart leans, which can falls over,
and how hard it was hit. A run of 17 seconds is a file of 17 kB.

## Play

| Do | Keys | Buttons |
|---|---|---|
| Drive, and steer | W and S, A and D | Arrows, with **Drive** on |
| Brake | X | **Brake** |
| Walk | Arrow keys | Arrows, with **Drive** off |
| Jump, shove | Space, F | **Jump**, **Shove** |
| Let the person fall | T | **Trip** |

The other keys are [those of the yard](README.md#build-and-play).

1. Go to tick 131. The person trips, and from the next tick on the solver has the body.
   At tick 201 it lies still, and the person gets up.
2. Go to tick 698. The cart hits the person after the last gate. Go back 30 ticks and
   hold X. Now it stops before it meets them. The recording stays.
3. Go to tick 740, turn **Solver** off and press a key. Nobody knows now where the body
   would end, so the person gets up after 90 ticks.
4. At tick 872 the cart sleeps in the bay and is solid. The person climbs on it.

![After · Tick 1,020. The person stands on the cart in the bay. Green frames around the cart and the crates say that they are solid.](parked.png)

## The cart

The solver only has a box. Each of the four wheels is a ray in the game, from its mount
down to the fixed track. The [game](cart.blood) works out a push for each wheel, and the
solver gets it at the place where the wheel stands.

- **Suspension.** A spring and a damper, 22 cm of travel. A wheel never pulls down.
- **Steering.** The front wheels turn up to 31 degrees. What keeps a wheel from sliding
  and what drives it share one limit, 0.95 of the weight on it.
- **Brakes.** All four wheels. The hind wheels drive.

The wheels need only the last place and speed of the box. So there is no state to save,
and a tick after a seek is the same as one before it.

| | The cart | What it should be |
|---|---:|---:|
| Height when it stands | 0.460 m | 0.460 m, from its springs |
| Way to stop from 4.90 m/s | 1.82 m | 1.82 m, with the weight on its front wheels |
| Circle at full lock, 1.2 m/s | 2.65 m | 2.41 m, if no wheel slips at all |

## The person

Until they fall, the person is a controller and a clip, as in the
[character guide](../../rig3d/README.md). At the tick of the fall:

1. The pose of the clip gives eleven parts their place, turn and speed. The game keeps
   them as whole numbers, so each host gives its solver the same bits.
2. The solver has the parts from the next tick on, as fast as the person was, with a
   hinge in each elbow and knee and a limited ball joint elsewhere. The controller stands still and has no keys.
3. The parts get 45 to 300 ticks to come to rest. Then the game looks for room over the
   hips, near them, or where the fall began. It takes the first that is free.
4. The picture goes from the parts over a crouch back to the clip, in 54 ticks. The
   person has keys again after that.

[`Figure.lie`](../../rig3d/README.md#a-pose-from-somewhere-else) turns the joints of the
figure as the parts are. It moves only the hips, so no arm gets longer.

| | Result |
|---|---:|
| Most that a joint goes in a tick while the person walks | 16.8 cm |
| In the tick in which they trip | 8.7 cm |
| In the tick in which the cart hits them | 14.2 cm |
| While they get up | 6.1 cm |
| Most between the two sides of a joint in a fall | 4.4 cm |
| The same when the parts lie still | 0.2 cm |
| Middle of all parts in the air, from a parabola | 1.3 mm |

## What holds

"Same" means each bit: all numbers of the game, bodies, touches and hits.

- **Seek and branch in contact.** The recording goes on from ticks in the middle of both
  falls, while the parts touch the ground or the cart, and each later tick is the same.
  New runs from there are the same again in a new world.
  That counts for each joint of the figure too.
- **Hosts and workers.** Linux and WebAssembly have the same 5,337 ticks of six runs,
  with 0, 1, 3 and 8 workers. Linux also goes on from three states that the solver in
  WebAssembly wrote in the middle of a fall.
- **No solver.** The recording and eight runs with other keys have the same game on both
  hosts, 7,156 ticks.
- **Another result.** If a solver gives one bit that is not in the file, the page says
  from which tick on. What the file tells goes on.
- **Damaged files.** 32 were refused, such as a second hit while the person lies there,
  a place to get up that is in a wall, or a fall that is too short or too long.

A saved state of the solver needs the same build of it. A file needs none.

## What it costs

Mean of a whole tick over four seconds, in milliseconds. It has the game, the commands,
the step of the solver and reading all bodies. `build.sh --check` prints these. The
machine is that of [the yard](README.md#what-it-costs).

| | Linux, calling thread | Linux, 1 worker | WebAssembly in Node |
|---|---:|---:|---:|
| All stands still | 0.014 | 0.016 | 0.026 |
| The cart drives in a circle | 0.019 | 0.023 | 0.030 |
| The person falls | 0.022 | 0.024 | 0.035 |
| Both | 0.025 | 0.031 | 0.039 |

So a falling person costs about 0.008 ms and the cart 0.004 ms. The slowest step of the
solver took 0.1 ms on the calling thread. Workers do not pay here either. The figure, its
clips and the track are 0.23 MB of the WebAssembly and about 0.6 MB of the page.

## Limits

Use the cart and the falling person only as they are here. What is not in this list
has no test.

- **Solver.** Only [Jolt](jolt.cpp) has the two operations that this needs: a push at a
  place, and a joint with limits for a limb. The Rapier adapter has neither.
- **Wheels** see only the fixed track. No wheel stands on a crate or a can.
- **The cart carries nobody.** Who stands on it falls off when it starts. A person who is
  hit by a cart slower than 1.2 m/s stays on their feet, and it goes through them.
- **The fence** has no end above for the person, and none past its corners, so they stay
  on the track. They cannot stand on it, and nobody gets up behind it. The solver knows only the fence that you see.
- **Without a solver** the cart is drawn at its box when it is solid. It looks along X
  then, as its box does not say which end is the front.
- **The parts of one person** go through each other. An arm can lie inside a leg.
- **A hard hit** opens a joint by up to 4.4 cm for a few ticks. The skin hides that, as the
  figure keeps its own lengths.
- **Who gets up** cannot be hit for 54 ticks.
- **One cart and one person.** Nothing here was tried with more of them.
- Hosts and browsers are [those of the yard](README.md#limits).
