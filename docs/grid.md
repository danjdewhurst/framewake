# Grid navigation

Build one field per target. Each agent can then take one shortest step.

```blood
namespace maze

pub fn main() -> u8 {
    let .Some(grid) = framewake.Grid.new(3, 2) else { return 1 }
    if !grid.set_blocked(framewake.Vec2 { x: 1 }, true) { return 1 }
    if !grid.route_to(framewake.Vec2 { x: 2 }) { return 1 }
    let agent = framewake.Vec2 {}
    if grid.distance(agent) != .Some(4) { return 1 }
    if grid.next_step(agent) != .Some(framewake.Vec2 { y: 1 }) { return 1 }
    0
}
```

Add a dependency on `framewake`. Pass nonnegative `i32` dimensions to
`Grid.new`. It accepts up to 65,536 cells. All cells start open.
Coordinates start at zero in the top left. Empty grids have no valid cells.
Outside the grid, `passable` and `set_blocked` return false.

Call `route_to` after a wall changes or the target moves. A changed cell
invalidates the field immediately. A blocked or outside target returns false
and clears the previous result. Breadth-first search takes linear time in
the cell count and reuses the storage reserved at construction.

`distance` returns the number of cardinal steps as `Option<u64>`.
`next_step` returns an adjacent cell, preferring north, east, south, then west
on ties. At the target the distance is zero and there is no next step.
Both queries take constant time and return `None` for blocked, outside or
unreachable cells, or without a valid field.

[Follow the guards in Patrol](decisions.md) to share fields across agents,
choose between visible or audible targets and inspect a blocked route.
