# Compare game recordings

Use [ReplayComparison](../engine/compare.blood) when the game owns the
state or decides which fields matter. For two engine worlds recorded in
timelines, [Timeline.compare](../engine/timeline.blood) already finds the
first difference in a requested interval. For a single platform body,
[MovementRun.compare](movement.md#compare-two-runs-on-a-tile-map) checks
position and the full controller at every shared boundary.

Pass the last boundary of each run to `ReplayComparison.new<Field>`.
Boundary zero is the initial state. Two ends of `u64.MAX` would require
2⁶⁴ observations, so construction returns `.None` in that case.

[Windpost](../windpost/game/compare.blood) checks the courier at every
shared boundary. Its `changed` function compares collected stamp locations
because editing a map can renumber the stamps.

```blood
let .Some(scan) = framewake.ReplayComparison.new<Field>(a.end(), b.end())
    else { assert false }
for i in 0u64..=scan.common_through() {
    assert scan.observe(i, changed(a, a.poses[i], b, b.poses[i]))
}
let .Some(report) = scan.report() else { assert false }
```

Supply `.None` for agreement or `.Some(field)` for the first differing
field at that boundary. The field type must be `Copy`. A gap, repeat or
observation past the shared end returns `false` and leaves the scan unchanged.
The scan stores a fixed amount of data. It allocates no memory per observation.

Before boundary zero, `report()` returns `.None`. After that, `differences`
covers only zero through `compared_through`. In the [seven-tick Windpost
test](../windpost/game/run_tests.blood), position X first differs at 1.
Four boundaries differ, the last at 5. The runs agree again at 7.

[Logbook](../logbook/main.blood) stops at the first different board.
Any remaining shared boundaries are unknown. A complete shared match
requires both `differences is .None` and `compared_through == common_through`.
The counts `unmatched_a` and `unmatched_b` cover only the tails beyond
`common_through`, even when the scan stops early.

## Choose the fields

Each game defines what counts as a difference. The same inputs can produce
different states after a rule edit. Different inputs can also cancel out.

| Command | Fields checked | Where the scan stops |
| --- | --- | --- |
| [`wake suite run`](../docs/suite.md) | Saved Mote or Crossing fields and ordered events | End of the requested interval, with missing observations counted separately |
| [`wake compare`](recordings.md) | Engine world, including position and velocity | First difference or shared end |
| [`wake compare-all`](recordings.md#compare-every-recorded-state) | Courier position, controller state and outcome | Shared end |
| [`firefly --compare-all`](../starter/README.md#save-and-inspect-a-flight) | Status, score and actor slots, including empty slots | Shared end |
| [`post compare`](../windpost/README.md#try-a-longer-jump-window) | Courier pose, controller state, facing, collected stamps and status | Shared end |
| [`wake compare-jumps` and `post compare-jumps`](recordings.md#find-the-first-different-jump) | Accepted jump source on each played tick | Last shared tick, if any |
| [`motion --compare-jumps`](movement.md#inspect-a-saved-fall-from-the-command-line) | Accepted jump source reconstructed by the current build | Last shared tick, if any |

In Crossing, grace changes at boundary 28 in the harbour example. The two
worlds still agree there. The jump decision differs at tick 29. The worlds
first differ at boundary 30, after the jump.
In Firefly, the straight flight and demo first differ at 91. They differ
at 54 shared boundaries through 144. The demo continues for 1,056 more
ticks. Those later boundaries have no partner in the straight flight.
