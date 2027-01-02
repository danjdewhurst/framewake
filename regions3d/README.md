# Levels in regions

`regions3d` splits a 3D level into squares that come and go while a game
runs. It also draws the level with few calls. You need Blood 0.0.25. The
package has no files, clock, threads or device. A host reads the packs and
[effects3d](../effects3d/README.md) draws the lists.

Try [Longshore](../experiments/longshore/README.md). A courier runs
along 24 columns of coast, on Linux and in an offline page. Slow the disk,
fly the camera away and seek. The game stays the same at every tick.

## Keep the two questions apart

1. **Which regions does the game use in this tick?** `map.changes` answers
   from the place of the actor and the list of awake regions. It reads the
   map only, which is always there.
2. **Which regions are in memory?** The shelf answers from a budget, the
   camera and what has arrived.

A game must never use the second answer for a rule. If a tick needs a
region that is not here, do not do that tick yet. So a slow disk changes
when a player sees a tick, and not what happens in it.

```blood
namespace game

pub fn wake(m: regions3d.Map, shelf: regions3d.Shelf, mut awake: Vec<u32>, x: i32, z: i32) -> bool {
    let out: Vec<regions3d.Change> = []
    let reach = regions3d.Reach { on: 432_000, off: 720_000 }
    if !m.changes(awake,x,z,reach,mut out) { return false }
    let next: Vec<u32> = []
    for a in awake {
        let sleeps = false
        for c in out { if c.tile == a && !c.on { sleeps = true } }
        if !sleeps { next.push(a) }
    }
    for c in out { if c.on { next.push(c.tile) } }
    // Wait, and leave everything as it was.
    for a in next { if !shelf.has(a) { return false } }
    awake = move next
    true
}
```

`changes` gives the sleepers first, in the order in which they woke. Then
come those that wake, the nearest first and the lower number first if two
are as near. Distances are whole numbers, so this is the same on every
computer. Save the awake list in its order with the state of the game.
Record the changes, and compare them in a replay. The difference between
`on` and `off` stops a region from changing at every step on an edge.

## Load within a budget

`map.shelf(budget,must)` returns nothing if the budget has no room for the
`must` heaviest regions. Give the most regions that one tick can need. For
each frame do this:

1. Call `shelf.plan(map,must,eyes)`. The regions of `must` come first, in
   your order. Then come those within `near` metres of an eye, the nearest
   first. A region that is here stays until it is beyond `far`, if there
   is room. If one of `must` has to wait for room, nothing else is asked for.
   Let `near` be at least `sight` + 1.5 × the margin, as things can stand
   beyond a corner of their square. Add some metres for a camera that moves.
2. Take `shelf.drop(map)` until it is empty. Free what you keep for each
   region.
3. Take `shelf.ask(map)` until it is empty, and start to read each pack.
   At most `flight` are on their way.
4. Give each pack to `shelf.arrive(map,tile,bytes)` when it comes. Give an
   empty list if it could not be read. A damaged pack changes nothing and
   the shelf asks again. After three attempts `shelf.broken(tile)` is
   true. `shelf.retry()` starts again. If the device has no room for a
   region that arrived, call `shelf.refuse(map,tile)`. That counts as a
   failed attempt too. The count starts again when the region goes.

`budget.bytes` counts the packs of all regions that are here or on their
way. It is never exceeded. The shelf keeps the data of each region once.
The device has the ground a second time, as it is in the pack.

A thing is `Id { tile, thing }` for as long as the map has it. It keeps
this name through unloading and seeks. `shelf.find(map,id)` returns
`.Here(thing)`, `.Away` or `.Never`.

## Draw what the camera sees

`lister.write(map,shelf,camera,options)` makes the rows and groups for
`.Copies` in effects3d. Use `map.lister(copies)` once for the storage. A
frame then takes nothing from the heap. It returns nothing if there are
more copies than that.

- **`batch`** puts equal shapes together. Each shape and level is one draw.
  The ground of each region has its own mesh and is one draw as well.
- **`cull`** leaves out what is outside the view. It tests the box of a
  region first, and then a ball around each thing. A ball that touches the
  view counts as inside.
- **`levels`** takes the simplest level whose error is at most `pixels` on
  the screen. `measure` finds the error of each level in metres, from the
  surfaces. So no distances need tuning.
- **`sight`** leaves out things beyond this many metres. Hide the end with
  haze.

Switch them off one at a time to compare the pictures. `counts.missing` is
the number of regions within `sight`, with their margin, that the camera
would see but that are not loaded.
Show it while you choose a budget. `map.pick(shelf,ray)` finds the nearest
thing on a ray with the full shapes, whatever level is drawn.

Measured errors have limits. `measure` samples the corners, edge middles
and centres of triangles, so a small detail between them can differ more.
It knows nothing about colour or shading. Look at the result of a new
shape with its levels on and off.

## Make the packs

A tool fills a `Map` with the shapes that all regions share, and a
`Region` for each square. Set `map.entries[i]` from `map.describe(region)`
and write `map.encode()` and each `region.encode()` to files. `extra` is
yours in both, for example for what is solid. The
[generator of Longshore](../experiments/longshore/make/files.blood) does
this from code.

Each pack has a checksum and the map has the checksum of each pack. So a
damaged pack and one of another build are refused. `map.open` also checks
that everything is inside its square and box, and that no triangle is
outside the ball that its shape claims. Things can reach over the edge by
`margin`. Culling counts on that. The error of each level is taken as the
file gives it.

| Limit | Value |
| --- | ---: |
| Regions in a map | 4,096 |
| Things in a region | 8,192 |
| Shapes, and levels of each | 256, 4 |
| A pack | 32 MB |
| Side of a square | 1 to 1,000 m |

Squares lie on the ground plane. There are no regions above each other, no
turned or leaning copies other than around the upright axis, and no
blending between levels. Occlusion is not tested, so a region behind a
hill is drawn.

Run `blood test regions3d --engine native --release` for the tests. They
compare culling, picking, the shelf and the waking order with a plain
version of each rule, at the edges too.
