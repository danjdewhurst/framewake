# Find actor pairs before a tick

Attach a `framewake.Sensor` to each actor that can take part. Set velocities
for the next tick, scan, then read the pairs before changing the world.
This example detects a runner crossing a pickup between ticks.

```blood
test "runner crosses a pickup" {
    let w = framewake.World.new(2)
    let sensors: framewake.Components<framewake.Sensor> = framewake.Components.new(w)
    let hits = framewake.SensorPairs.new(w, 1)
    let .Some(runner) = w.spawn(framewake.Vec2 {}, .Some(framewake.Vec2 { x: 10 })) else { assert false; return }
    let .Some(pickup) = w.spawn(framewake.Vec2 { x: 5 }, .None) else { assert false; return }
    let size = framewake.Vec2 { x: 2, y: 2 }
    assert sensors.set(w, runner, framewake.Sensor { size, layer: 1, mask: 2 })
    assert sensors.set(w, pickup, framewake.Sensor { size, layer: 2, mask: 1 })
    assert hits.scan(w, sensors)
    assert hits.pairs().len() == 1
    assert hits.pairs()[0] == framewake.SensorPair { a: runner, b: pickup }
    w.step()
}
```

The box starts at the entity's top-left position. Its width and height
must both be positive. A stationary entity has zero displacement.
[The sweep](sweep.md) follows both boxes to their clamped endpoints and
requires positive area. A shared edge or corner alone does not count.
For a stationary pickup along a resolved platform path, use
[`platform_overlap`](sweep.md#check-a-platform-path). Sensor scans
interpolate both axes at once.

Scanning leaves time and motion unchanged. Game code can remove pickups
after the scan. Use [Contacts](contacts.md) to track which pairs start,
stay or end across ticks.

`layer` and `mask` are `u32` bit sets. The defaults are layer 1 and all
mask bits set. Each actor's mask must share a bit with the other's layer.
A zero mask or layer excludes the actor from every pair.

## Results and limits

`SensorPairs.new(w, max_pairs)` reserves space for one body per world slot
and two buffers of `max_pairs` pairs. A world with room for 64 or more
entities also reserves seven `u64` indices per slot for the grid.
Choose a budget that fits in memory.
The worst case for N live sensors is N × (N − 1) / 2 pairs.

`scan(w, sensors)` returns `true` for a complete result, including an empty
one. Each pair occurs once with the smaller slot first. The list is sorted
by the first slot, then the second. Packed row order has no effect.
`pairs()` returns a borrowed slice of the last complete result. It starts
empty. Read it before the next scan. Keep the component store with its
world and fork both together. A capacity check cannot distinguish unrelated
worlds of equal size. Old generations left in the store are ignored.

A world or store capacity mismatch, an invalid live size (even if filtered
out), or one more hit than the budget returns `false`. The previous result
is unchanged and may now contain stale handles. Skip processing on failure.
Correct the input or create a larger query before retrying.

## How the scan finds candidates

Every scan visits the component slots and computes each active box's
clamped endpoint once. With fewer than 64 active boxes, it checks pairs
directly. It stops starting new pairs once no remaining mask accepts
any remaining layer. For example, a player in the first slot can touch
all 33 pickups without the scan comparing those pickups to one another.

Larger sets use a grid sized from the current swept widths and
heights. Each dimension covers at least 15/16 of the corresponding
spans. The cell can grow by up to two more powers of two to fit nearby
sizes. The scan checks boxes that exceed either dimension against all
other boxes.

Each query merges its grid candidates and any outliers in slot order.
Hash collisions can add candidates. The same mask and exact overlap tests
decide every reported pair. The grid uses reserved memory and needs no
sorting pass. Work can still grow with the square of the sensor count.
This can happen in a crowd, when many boxes are on the outlier list, or
when enough large boxes make a cell cover a cluster of small ones.

## Measure a scan

Run `blood run movement.sensors.main --release`. The [benchmark](../bench/sensors.blood)
times only `SensorPairs.scan` on the calling thread. Each layout has two
warmup ticks and 60 measured ticks. The report gives median and maximum
nanoseconds, total output pairs, heap allocations and buffer copies.
Setup, world movement and checking every pair against the expected order
are outside the timed interval. An incorrect result or any measured
allocation or buffer copy fails the run.

The layouts exercise moving pairs in a grid, one column, a single large
outlier, 18 distant large boxes, overlapping crowds, layer filters, a
player among 33 pickups and the transition between linear and indexed
scans. The crowd cases use 512 boxes because every
pair overlaps. The layered case uses 8,192 boxes and reports more than
one million pairs per tick. The timings exclude any game response to
those pairs.
