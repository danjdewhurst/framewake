# A collision stage for one actor

`stage3d` combines the [controller](../../controller3d/README.md) with the
[scene store](../scene3d/README.md). The caller supplies the starting
actor, up to 32 boxes and the rules and inputs for each tick. The game
owns the path of each lift, the meaning of each trigger and when to stop.

From this directory, run `bash run.sh` with Blood 0.0.25. It copies the
three local packages into a temporary workspace and runs check, lint,
native development, release and guarded release tests. It needs no
display, network or 2D engine.

## One tick

1. Create a `Stage` with a fresh, nonzero run number, a
   `controller3d.State` and its collision filter. Place the level at
   boundary zero with `place`. Each body needs a distinct nonzero ID.
2. Call `advance(rules, input, moves)` once per tick. Pass `[]` to
   repeat the bodies' default displacements. To steer a lift, pass a
   `Move` with its live handle and this tick's displacement. Zero stops
   the lift for one tick. The next tick uses the default again.
3. On success, read the returned controller trace. The actor and all
   boxes are now at the next boundary. Trigger IDs are in ascending
   order with zero padding. Use the new rules' filter for any further
   insertions. On failure, the actor, boxes, time and filter stay as they
   were. Examples include an expired or duplicate handle, crossing a
   world limit and hitting more than four distinct triggers.

`body(handle)` returns world bounds and the default displacement. Apply
the same planned moves when drawing or recording an upcoming step.
Use `at_slot` over `0..CAPACITY` for enumeration. A vacant slot inside
that range is normal. Keep the handle for edits. Reusing a collision
ID or slot after removal never revives its old handle.

## Branch and restore

Issue a new increasing run number for each construction, fork and
restore. Keep one counter outside the histories. `fork_into` and
`Checkpoint.restore` reuse a destination's reserved storage. A refused
number leaves that destination intact. After success, resolve a saved
`Recording` to get a local handle. A stale handle cannot cross histories.

`checkpoint()` captures the actor, boxes, collision filter, tick and
spawn order. Use `capture` to refresh the same storage. Save the game's
score, input position and pending edits alongside it. Feed the same
step function the recorded inputs to seek forward.

For an edit, use `spawn` or `remove`. A failed operation leaves the
stage unchanged. For an all-or-nothing group, apply the edits to a fork
and adopt it only after every edit succeeds. Use `replay_spawn` only
with the `Birth` kept for that exact event. The stage checks the source
ID, tick, spawn order and serial. Those checks cannot establish that
the caller chose the right history or geometry.
