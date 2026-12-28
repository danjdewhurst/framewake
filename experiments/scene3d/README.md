# Scene storage and hierarchy

For Gantry, try a **separate bounded 3D world with a flat support relationship**.
Build an optional visual forest from its handles. The headless prototype
exercises storage, edits and in-memory forks. It has no collision solver,
renderer, file format or clock.

| Model | Decision |
| --- | --- |
| Separate 3D world | Implemented. Independent capacity, run identity and checkpoint layout. Duplicates some 2D allocation logic. |
| Shared entities, separate spatial stores | Useful if one actor needs both representations. Each despawn and restore would have to coordinate membership and generations across both stores. Revisit with a mixed game. |
| Generic component world | Useful with many changing component sets. Requires rules for component registration, traversal, migration and checkpoint compatibility before it helps this small fixed workload. |

Only the first model was measured. No changes to the 2D workspace, handles,
axes, dependency graph or recordings are required. The two worlds cannot
exchange handles or checkpoints. Keep any later conversion explicit.

## Using the package

[smoke.blood](smoke.blood) runs the public API on a lift and rider.
[world.blood](world.blood) stores signed i32 positions at 36,000 units/m,
within ±1,800,000,000 per axis. The caller supplies 60 Hz ticks. Use
right-handed axes, +Y up, −Z forward, and radians. Positions are integral.
A later controller must checkpoint its own tick, velocity, fractional
remainders and random state alongside this data.

1. Reserve `World.new(run, capacity)`. The owner must issue globally unique,
   increasing nonzero u64 run numbers within a comparison session, including
   for restores. The library checks the destination and checkpoint numbers
   on restore. It has no registry for unrelated worlds.
2. Call `spawn(Body)`. Use `Origin.Placed(Authored)` for a stable nonzero
   u32 scene ID, unique among live placements. Use `Origin.Spawned` with a
   nonzero authored source, tick and ordinal for dynamic provenance. The
   source may have disappeared. The caller owns the scene ID namespace.
3. Use opaque `Handle` values for operations within a run. Lookup checks run,
   slot, occupancy and generation. Removal swaps the last packed row into
   the gap and repairs its slot. Free slots are LIFO. Exhausted generations
   retire. Enumerate `at_slot` from zero to capacity for stable simulation
   order. Authored and recording searches are linear, so constructing many
   unique authored placements is quadratic. The benchmark uses dynamic
   births.
4. Call `set_support(rider, .Some(lift))` or clear with `.None`. Only a
   non-platform may ride a platform. `translate` validates each i64 sum
   before committing any i32 position. A lift scans all rows twice to move
   direct riders once. Removed support keys resolve to absence even after
   slot reuse. There is no simulation transform hierarchy.
5. Reserve `Checkpoint.new(capacity)`. Call `capture(world)`, then
   `restore(mut destination, fresh_run)`. A different capacity, uncaptured
   checkpoint or invalid run fails before replacement. Capacity is fixed.
   Restore preserves rows, support keys, slot generations, free order and
   spawn serial. `equivalent` compares these by slot, including birth IDs,
   ignoring run labels and packed order. It compares a single state.
   For a direct fork into existing storage, call
   `source.fork_into(mut destination, fresh_run)`. The capacity must
   match and the new run number must exceed both existing numbers.
   A refusal leaves the destination and its handles intact. On success
   resolve recording keys again to get handles for the new run.
6. Resolve a saved `Recording` (birth run and serial) to a fresh handle.
   `destination.inspect(source, handle)` reports `SameBirth` for a surviving
   birth, `SamePlacement` for another birth at the same authored ID, or
   `Missing`. Compare placements only within the same scene namespace.
   Dynamic spawns after a fork can share slot, generation, serial and even
   provenance while remaining distinct births. Never rebind a stale
   attachment on placement evidence alone.
7. For a seek between checkpoints, retain each `birth(handle)` when
   recording. Use `replay_spawn` only for those same recorded events, in
   order, after restoring into a fresh run. A different provenance or
   serial fails before allocation. The caller must keep the event with
   its own history. Matching IDs alone cannot prove ancestry or validate
   the body's state. Never accept a birth from a file or an unrelated
   world. New events after a fork use `spawn`.

## Visual edits

[visuals.blood](visuals.blood) reserves dense local `NodeId` addresses
from 1 through capacity. Zero means no parent. These are forest-local edit
addresses, reusable after removal. Discard old selections when rebuilding
a forest. Only roots can attach to a live body. Multiple nodes can reference
one mesh number. Visibility is inherited. The forest stores no mesh data.

Call `sync(world, false)` after simulation or visual changes and before
reading `matrix`, `visible` or traversal via `at`. A successful visual edit
invalidates published results. Simulation changes require an explicit sync.
Missing attachments hide the subtree and suppress its matrices. Rebuild
attachments from recording IDs after restore. Traversal visits ascending
IDs, emitting each unvisited ancestor first with a bounded iterative stack.
Topology edits rebuild the order. Ordinary updates scan it once and
recompute dirty nodes, moved anchors and affected descendants.

`reparent` rejects missing parents, cycles and moving an attached root.
`Keep.Local` retains the local matrix. `Keep.World` computes inverse(new
parent world) × old world. [affine.blood](affine.blood) retains the full
f64 basis and translation in metres so rotations under nonuniform or
negative scale preserve shear and reflection. Keep-world rejects invalid
attachments, nonfinite products, parents with indeterminate orientation
and absolute determinants below 1e−12. It recomputes both poses for every affected
descendant before committing. Any change of orientation or round-trip
error above 1e−9 per entry rejects the edit. A small error in a root
axis can otherwise shift a distant child.

Orientation uses the determinant after dividing each column by its
largest absolute component. This preserves tiny and large reflections.
A zero column or a normalised determinant within 1e−12 of zero counts
as indeterminate. Only a negative sign outside that tolerance gives
`mirrored() == true`. These are prototype cutoffs.
Keep-world uses temporary space proportional to the number of nodes.
This is an edit operation outside the timed update and simulation paths.
A later renderer must account for mirrored winding and camera-relative
conversion. Nonfinite derived poses are hidden.

Removal accepts leaves only. Reparent children explicitly before removal.
A failed edit leaves topology, local values and published results intact.
For undo, retain the previous parent and local matrix or removed leaf
specification. Restore in reverse edit order while the referenced objects
still exist. There is no multi-edit transaction. Visual edits borrow the
simulation read-only and stay outside checkpoints.

## Reproduce offline

Run from the repository root with Blood 0.0.25, its native and Wasm
toolchains, Bash, GNU timeout, Node and Python 3. No packages are fetched.

```sh
cd experiments/scene3d
./run.sh
```

[run.sh](run.sh) sets `BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_OFFLINE=1`,
uses aiq when installed and deletes temporary builds on exit. It runs
`blood check`, `blood lint`, then `blood test --engine native` with both
`--dev` and `--release`. Each mode also runs
`blood build scene3d --emit cdylib --target wasm32-unknown-unknown`
with the corresponding mode and a temporary output. Node instantiates
each import-free module and calls the same smoke check as the native
driver. The final command builds `blood build scene3d.main --release`
and runs it through [summarize.py](summarize.py). Each build, test or
benchmark has a 120 s limit. Each Wasm invocation has a 30 s limit.

On 2026-12-28, check and lint were clean. All 14 native tests passed in
dev, release and guarded release. They cover a reverse-ID 10,000-deep
chain, reordered packed rows, invalid edits and divergent forks. Both
Wasm smoke checks passed. To repeat the extra guarded run, use
`blood test --engine native --release --guard` from this package.
Wasm did not run the full native test suite or timing harness.

## Measurements

Shared Ubuntu 26.04.1 KVM guest, Linux 7.3.0-23-generic, 12 virtual CPUs
reporting AMD Ryzen 7 3800X, 23 GiB RAM. Blood 0.0.25, native x86-64
default CPU, `--release` (O3, checked arithmetic). [main.blood](main.blood)
measures one calling thread with `std.perf.now_ns()`. Each size uses two
discarded warmups then nine samples. Times are medians in **ns for the
entire listed operation**. Short samples include clock and call overhead.

| Operation | 100 | 1,000 | 10,000 |
| --- | ---: | ---: | ---: |
| World reserve and spawn N | 689 | 6,151 | 60,451 |
| Forest reserve, add N and first sync | 3,520 | 35,481 | 377,594 |
| Edit 1% of nodes (leaves) and sync | 440 | 4,700 | 55,721 |
| Same sparse edits, force every matrix | 1,430 | 14,040 | 146,351 |
| Edit all nodes and sync | 1,720 | 17,691 | 188,302 |
| Same full edits, force every matrix | 1,709 | 17,130 | 190,463 |
| Reserve one empty checkpoint | 100 | 210 | 349 |
| Capture full world into reserved checkpoint | 390 | 3,340 | 39,721 |
| Restore into reserved world with new run | 370 | 3,460 | 35,060 |
| Remove N in original spawn order | 940 | 7,520 | 76,641 |
| Spawn N into recycled slots | 500 | 4,760 | 49,731 |

N bodies and N nodes form groups of one attached root and nine children.
All nodes share one mesh. Sparse edits change the Y translation of every
100th node, always a leaf. Full edits then change every local translation.
Each interval starts before the first edit and ends after sync. The forced
baseline alternates first and second on an equivalent forest. Both paths
check recomputation counts, every traversal ID, visibility and every matrix
entry outside timing. An independent expected height catches skipped
edits. The 10,000-node sparse pass took 38% of the baseline time. The full
pass took 1.1% less time. These shared-host samples establish no general
full-update advantage.

The table records the run before the final singular-parent check. The
timed operations do not reparent nodes. With that check in place, a
second run on the same VM took 121,161 ns for the sparse pass versus
179,143 ns forced and 207,152 ns for the full pass versus 219,243 ns
forced at 10,000 nodes. In ten alternating pairs of the two builds
after two warmup pairs, the sparse pass varied from 74,481 to 179,522 ns
before the check and 52,511 to 207,923 ns after it. All output and
counter checks passed. Use the paired baseline on the target machine
before choosing a threshold for switching update strategies.

World construction and respawn include filling a preallocated caller handle
list. Other rows time the named operation alone, excluding setup, destruction,
reporting and cross-checks. Each restored world is compared with the source,
then checked again after the source has been emptied, refilled and restored.
Spawn results are checked against every input body.

| Capacity | World bytes/entity | Forest bytes/node | Checkpoint bytes/entity |
| --- | ---: | ---: | ---: |
| 100 | 134.96 | 300.80 | 134.96 |
| 1,000 | 128.024 | 296.032 | 128.024 |
| 10,000 | 128.0024 | 296.0032 | 128.0024 |

These are cumulative `std.perf.heap_bytes()` deltas divided by capacity,
including reserved scratch space and allocator rounding. They exclude
stack values, the caller list, mesh data and process overhead. They do
not measure RSS. A 100-element u64 vector and clone registered two heap
allocations, 1,840 bytes and one buffer copy before measurement.
`heap_allocs()` registered three allocations for each world or checkpoint
reservation and four for forest construction. Every other measured interval
reported zero heap allocations and zero bytes. All intervals reported zero
`buffer_copies()` on the calling thread. Explicit row and slot writes still
move data during capture and restore. The counters do not count those
writes or measure other threads.
