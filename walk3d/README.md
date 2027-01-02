# Let many walkers find their way in 3D

Give this package the boxes and ramps that your player collides with. It works out
where somebody of a given size can stand, and finds ways over slopes, steps, lifts
and ferries. Many walkers can share those ways. All of it is in whole numbers and
whole ticks. The same level, the same goals and the same ticks give the same result
on every host.

Try [Terrace](../experiments/terrace/README.md) first. There you shape a garden while
five gardeners walk in it. This package is experimental.

## Bake a level and send somebody

Lengths are units of the [controller](../controller3d/README.md): 36,000 in a metre.
A walker is an upright box, as your player is.

```blood
let level = walk3d.Level {
    area: walk3d.Area { west: 0, north: 0, cell: 18000, columns: 24, rows: 16 }
    boxes: [controller3d.Body { id: 1, bounds: controller3d.Bounds {
        lo: controller3d.V3 { y: -36000 }, hi: controller3d.V3 { x: 432000, z: 288000 }
    } }]
    ramps: [controller3d.Ramp { id: 2, uphill: .PositiveX, bounds: controller3d.Bounds {
        lo: controller3d.V3 { x: 144000, z: 72000 }, hi: controller3d.V3 { x: 216000, y: 36000, z: 144000 }
    } }]
}
let mesh = walk3d.bake(level,walk3d.Walker {})?
let planner = walk3d.Planner.new()
let crowd = walk3d.Crowd.new(mesh)
let log: Vec<walk3d.Event> = []
if !crowd.add(mesh,7,controller3d.V3 { x: 9000, z: 9000 }) { return false }
if !crowd.send(mesh,7,controller3d.V3 { x: 400000, z: 250000 }) { return false }
for tick in 0u64..600 { crowd.tick(mesh,mut planner,tick,[],mut log) }
```

`Walker` has the limits: width, height, highest step, steepest slope in percent, and
how far it goes in a tick. Set the step and the slope for your player's rules. Give it
the `filter` of your player too. Then it goes through what your player goes through.

- `mesh.cells` has one cell for each floor of each square. `verdict` tells why nobody
  can stand there: too steep, too low, too tight, or a ferry comes through. Draw it
  over your level.
- `planner.plan(…)` gives the quickest way and its ticks, and waits for ferries are
  in them. `mesh.gauge(…)` tells how long that way is, how far it goes up and down,
  its steepest slope, its highest step and its lowest ceiling. A step is how much it
  rises or falls in one stride, also on a slope, so compare it with the limit `step`.
  The strides to a ferry and off it are in these figures.
- Each way that the mesh offers was walked stride by stride against the solids. Each
  stride needs room for the whole body.

## Add a lift, a door and a cart

A `Ferry` goes between two places and waits at each. It carries one walker at a time.
The bake finds the cells from where somebody can get on and off. The time table is
part of the ferry. So a plan knows where it will be. Two ferries cannot come through
the same place, also at other times. The bake refuses that. Somebody who is wider than
the platform still has all their room on it.

Doors and carts are yours. Pass them to `crowd.tick` as `movers`, with the way that
they go in this tick. Give each of them an ID above zero. Ask `crowd.free(mesh, room)`
before you move one, and wait if the answer is no. Then somebody is there, or a ferry
comes through there. A walker that meets one waits for a moment. Then it looks for
another way, or waits on.

## Who goes first

Walkers take their turns in the order in which you added them. Each one takes the room
of its next stride before it goes, so no two are ever in the same place. If two want the
same place, the earlier one gets it. The other one waits beside it. If two meet head on,
the later one looks for a way around the way of the first. If two ways take the same
time, the fixed order of the cells decides. Nothing depends on threads or on memory.

## Change the level while they walk

```blood
let (next, renewed) = mesh.rebake(before,after)?
let again = crowd.adopt(mesh,next)?
```

`rebake` works out only the squares near a change. The result is that of a whole bake.
`renewed` counts what it did again. `adopt` keeps each way that still works and looks
again for the others. `again` has the IDs of those. It refuses, and tells who, if
somebody would stand in something, over a hole or on ground that is too steep for them.
It also refuses if somebody who gets on or off a ferry, or rides on it, would have no
place to go. Then the crowd is as it was. Both meshes must be of the same walker. Ask
`free` again for your doors and carts after it, as somebody may need more room now.

Keep the level, the goals and their ticks to replay. A `Crowd` is plain data. Clone it
to keep a tick.

## Check it

```sh
blood test walk3d --engine native
blood test walk3d --engine native --release
```

## Limits

- At most 65,536 squares and 16,384 solids. Nothing can be farther than 1,000,000,000
  units, or 27 kilometres, from the middle of the world.
- The search goes from the middle of a square to its eight neighbours. Then it cuts the
  corners where a straight line is free. So a way can be a little longer than the
  shortest one. A gap between the middles of two squares can be missed. Use smaller
  squares there.
- A walker is a box that does not turn, and it walks on boxes, ramps and ferries only. A
  triangle mesh needs boxes or ramps under it.
- Two walkers who meet in a passage as wide as one of them can only go on if one has
  another way or a free goal behind it. Nobody steps back to let the other one through.
- A ferry carries one walker, in the middle of it. It goes on by the clock and waits for
  nobody.
