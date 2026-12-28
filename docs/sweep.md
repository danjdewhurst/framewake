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

## Check a platform path

Use `platform_overlap(body, end, trigger)` for pickups along the path
of a character that has already resolved collisions with the level.
Pass the starting box and the final top-left **position**. A wall might
have shortened the requested motion. The trigger stays still.

```blood
test "collect on the platform path" {
    let unit = framewake.Vec2 { x: 1, y: 1 }
    let body = framewake.Solid { position: framewake.Vec2 {}, size: unit }
    let end = framewake.Vec2 { x: 4, y: 4 }
    let corner = framewake.Solid { position: framewake.Vec2 { x: 4, y: 0 }, size: unit }
    let middle = framewake.Solid { position: framewake.Vec2 { x: 2, y: 2 }, size: unit }
    assert framewake.platform_overlap(body, end, corner) == .Some(true)
    assert framewake.platform_overlap(body, end, middle) == .Some(false)
}
```

The box moves horizontally to (4, 0), then vertically to (4, 4). A
straight sweep between these endpoints would hit the middle and miss
the corner. Both paths require positive area. Each includes the start
and end. Invalid sizes return `.None`.

[Windpost](../windpost/game/run.blood) checks this path for each stamp
that remains on the map. The query leaves collection order and scoring
to the game.

## Exact comparison

For a straight sweep, work on each axis separately. First
compute the times when the projected intervals overlap.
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
