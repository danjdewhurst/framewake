# Moving actor hits

Use these queries from `framewake` with two axis-aligned `Solid` boxes.

```blood
pub fn swept_overlap(a: Solid, da: Vec2, b: Solid, db: Vec2) -> Option<bool>
pub fn overlaps(a: Solid, b: Solid) -> Option<bool>
```

Pass both starting boxes and their requested displacements for one tick.
Each origin moves in a straight line from `position` to `position.plus(delta)`
as time runs from 0 to 1. Clamp each endpoint first, then interpolate both
axes together. Sizes stay constant. Only the origins have coordinate limits.

- `.None` means at least one width or height is zero or negative.
- `.Some(true)` means the boxes share positive area at some time, including
  the start or end. Two boxes that swap places can hit between ticks.
- `.Some(false)` includes sliding along an edge and touching at one corner.

`overlaps` uses zero displacement for both boxes. Neither query changes the
world or stops an actor. Use `platform_motion` to resolve one actor against
static solids. It rejects initial penetration and sweeps X first, then Y.
For example, a unit box moving from (0, 0) to (4, 4) crosses a stationary
unit box at (2, 2) on the straight path. The X-then-Y path misses it.

## Exact comparison

On each axis, compute the times when the projected intervals overlap.
A stationary projection either overlaps throughout the tick or rules out
a hit. For a moving projection, clip the entry and exit times to the tick.
The two axes must share an interval of positive duration. Equality alone
means contact. Positive area at either endpoint also persists inside the
tick because motion is continuous.

Each actor's clamped displacement stays within the signed 32-bit range.
Differences and edge calculations use `i64`. The largest relative speed is
2³² − 1. After clipping, each fraction has a numerator no larger than its
denominator. Cross multiplication therefore fits in `u64`. The query uses
constant space and needs no heap allocation.
