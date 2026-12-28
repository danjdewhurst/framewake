# Track a trigger across ticks

Set velocities and [sensors](sensors.md) before scanning. This alarm catches
a runner even though the runner starts and finishes clear of the beam.
Run this test in a package that depends on `framewake`.

```blood
test "runner trips the beam" {
    let w = framewake.World.new(2)
    let sensors: framewake.Components<framewake.Sensor> = framewake.Components.new(w)
    let alarm = framewake.Contacts.new(w, 1)
    let .Some(runner) = w.spawn(framewake.Vec2 {}, .Some(framewake.Vec2 { x: 10 })) else { assert false; return }
    let .Some(beam) = w.spawn(framewake.Vec2 { x: 5 }, .None) else { assert false; return }
    let size = framewake.Vec2 { x: 1, y: 1 }
    assert sensors.set(w, runner, framewake.Sensor { size, mask: 2 })
    assert sensors.set(w, beam, framewake.Sensor { size, layer: 2, mask: 1 })

    assert alarm.scan(w, sensors)
    assert alarm.scanned_tick() == .Some(0)
    assert alarm.events().len() == 1
    assert alarm.events()[0].pair == framewake.SensorPair { a: runner, b: beam }
    assert alarm.events()[0].phase == .Start
    w.step()
    assert alarm.scan(w, sensors)
    assert alarm.events().len() == 1 && alarm.events()[0].phase == .End
}
```

At boundary `t`, a successful scan predicts overlap anywhere during the
step from `t` to `t + 1`. It leaves the world at `t`. Read the borrowed
`events()` slice before the next scan or reset. Step with the same motion
and geometry so the prediction applies.

| Phase | Previous interval | Scanned interval |
| --- | --- | --- |
| `Start` | absent | present |
| `Stay` | present | present |
| `End` | present | absent |

A first scan treats previous contacts as empty. A pass through the beam
produces one start, then an end on the next clear scan. These events give
no exact impact time or guarantee of continuous overlap. Pairs follow
increasing slot order, first by `a`, then by `b`. When either generation
changes at the same slot pair, the old end comes first. An end can carry
a stale handle.

## Continuity and failure

Scan once per tick. Repeats, gaps, rewinds and a tick with no representable
successor return `false`. The same applies to mismatched capacities, invalid
live sizes and more than `max_pairs` overlaps. On failure, history, events
and `scanned_tick()` still describe the last success. Skip event handling.
Fix the input and retry the expected tick before stepping.

## Branch without firing twice

At a completed boundary, fork the world, sensor store and contact tracker
together. A pair that stays active in both branches produces `Stay` in
both. Turning away in just one branch produces `End` there. See the
[flight example](../example/pass.blood) for a crossing that only happens
on the original route.

```blood
let trial = w.fork()
let trial_sensors = sensors.fork()
let trial_alarm = alarm.fork()
```

Forking allocates fresh storage and copies the published pairs and
events. Keep it outside the tick. A tracker can only follow the world
it belongs to. Equal capacities and consecutive tick numbers cannot
identify a world.

Call `reset()` after a gap or when restoring a world without its matching
tracker. Reset clears history and events without emitting ends and returns
`scanned_tick()` to `.None`. The next scan treats every hit as a new start.

Choose a pair budget that fits in memory. The tracker reuses both
`SensorPairs` buffers and reserves space for twice `max_pairs` events.
This fits an end for every previous pair and a start for every new one.
The merge takes linear time in the two pair counts. A larger budget needs
a new tracker and starts a new history.
