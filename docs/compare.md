# Compare game recordings

Use [ReplayComparison](../engine/compare.blood) when the game owns the
state or decides which fields matter. For two engine worlds recorded in
timelines, [Timeline.compare](../engine/timeline.blood) already finds the
first difference in a requested interval.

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
