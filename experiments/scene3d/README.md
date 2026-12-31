# Scene storage and hierarchy

Gantry and Skyhook use a separate bounded 3D world. This experiment
builds a visual forest from the handles of the [shared package](../../scene3d/README.md).
It measures storage, edits and in-memory forks. It has no collision solver,
renderer, file format or clock.

| Model | Decision |
| --- | --- |
| Separate 3D world | Implemented. Independent capacity, run identity and checkpoint layout. Duplicates some 2D allocation logic. |
| Shared entities, separate spatial stores | Useful if one actor needs both representations. Each despawn and restore would have to coordinate membership and generations across both stores. Revisit with a mixed game. |
| Generic component world | Useful with many changing component sets. Requires rules for component registration, traversal, migration and checkpoint compatibility before it helps this small fixed workload. |

Only the first model was measured. No changes to the 2D engine's handles,
axes, dependency graph or recordings are required. The two worlds cannot
exchange handles or checkpoints. Keep any later conversion explicit.

[Run the scene store](../../scene3d/README.md) on its own or use the
[collision stage](../../stage3d/README.md) with a controller.
[smoke.blood](smoke.blood) exercises the store with a lift and rider.
The [renderer](../../renderer3d/README.md) uses the same hierarchy to draw and pick instances.

## Visual edits

[Create a forest](../../scene3d/instances.blood) with a fresh nonzero
session number. Instantiate a tree at consecutive addresses from 1 through
capacity. Retain the returned `Instance` or resolve another part by
address. The address is reusable. An old instance fails after removal,
even if a new part occupies the same address. Only a root can attach to
a live body. Several nodes can reference one model. The forest stores
no mesh data. Children inherit visibility.

Call `sync(world, false)` after simulation or visual changes and before
reading `pose`, `shown` or `draw_at`. A successful visual edit invalidates
published results. Simulation changes require an explicit sync.
Missing attachments hide the subtree and suppress its matrices. Rebuild
attachments from recording IDs after restore. [Traversal](../../scene3d/visuals.blood)
visits ascending addresses. A bounded iterative stack places ancestors
before children in the update order. A separate index keeps draw order
independent of parents. Topology changes rebuild both orders. Ordinary
updates scan it once and recompute dirty nodes, moved anchors and affected
descendants.

`transform` validates the new world matrices down to the last descendant.
`adopt` rejects missing parents, cycles and moving an attached root.
`Keep.Local` retains the local matrix. `Keep.World` computes inverse(new
parent world) × old world. [affine.blood](../../scene3d/affine.blood) retains the full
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
The renderer reverses mirrored winding and subtracts the camera position
before conversion to f32. Check the [position limits](../../renderer3d/README.md#change-a-pose)
before placing a model. Nonfinite derived poses are hidden.

`release` accepts leaves only. Reparent children explicitly before removal.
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
driver. The script checks the exported names for unchecked setters and runs
the native tests with `--release --guard`.
The final command builds `blood build scene3d.main --release`
and runs it through [summarize.py](summarize.py). Each build, test or
benchmark has a 120 s limit. Each Wasm invocation has a 30 s limit.

On 2026-12-30, check and lint were clean. All 21 native tests passed in
dev, release and guarded release. They cover a reverse-ID 10,000-deep
chain, reordered packed rows, invalid edits and divergent forks. Both
Wasm smoke checks passed.
Wasm did not run the full native test suite or timing harness.

## Measurements

Shared Ubuntu 26.04.1 KVM guest, Linux 7.3.0-23-generic, 12 virtual CPUs
reporting AMD Ryzen 7 3800X, 23 GiB RAM. Blood 0.0.25, native x86-64
default CPU, `--release` (O3, checked arithmetic). [main.blood](main.blood)
measures one calling thread with `std.perf.now_ns()`. Each size uses two
discarded warmups then nine samples. The table gives the median of eight
such medians, rounded to the nearest ns. The two binaries ran in alternating
order after one discarded pair. Short samples include clock and call overhead.
The final column shows the 10,000-node baseline from `1b1ddfd`.

| Operation | 100 | 1,000 | 10,000 | 10,000 before |
| --- | ---: | ---: | ---: | ---: |
| World reserve and spawn N | 746 | 6,470 | 65,350 | 62,406 |
| Forest reserve, add N and first sync | 6,370 | 67,121 | 745,905 | 413,400 |
| Edit 1% of nodes (leaves) and sync | 520 | 5,335 | 171,842 | 154,647 |
| Same sparse edits, force every matrix | 1,571 | 15,715 | 188,648 | 166,822 |
| Edit all nodes and sync | 9,285 | 95,402 | 1,295,231 | 230,773 |
| Same full edits, force every matrix | 9,270 | 101,831 | 1,369,228 | 218,728 |
| Reserve one empty checkpoint | 120 | 455 | 1,505 | 1,035 |
| Capture full world into reserved checkpoint | 370 | 3,695 | 106,402 | 97,021 |
| Restore into reserved world with new run | 371 | 3,560 | 44,841 | 46,531 |
| Remove N in original spawn order | 790 | 7,940 | 89,292 | 84,051 |
| Spawn N into recycled slots | 535 | 5,140 | 53,461 | 51,551 |

N bodies and N nodes form groups of one attached root and nine children.
All nodes share one mesh. Sparse edits change the Y translation of every
100th node, always a leaf. Full edits then change every local translation.
Each interval starts before the first edit and ends after sync. The forced
baseline alternates first and second on an equivalent forest. Both paths
check recomputation counts, every traversal ID, visibility and every matrix
entry outside timing. An independent expected height catches skipped
edits.

The baseline used the experiment's internal address setter. The public
operation resolves a live handle and checks the derived transform of
each affected node before changing the tree. An edit to a root checks
all nine children, even when another edit will move each one again.
At 10,000 nodes, editing every node and syncing took 1.30 ms against
0.23 ms before. The sparse pass took 0.172 ms against 0.155 ms.
The checked path costs more. Editing an ancestor of a long chain can
visit every descendant. Use actual game trees before setting budgets.

World construction and respawn include filling a preallocated caller handle
list. Other rows time the named operation alone, excluding setup, destruction,
reporting and cross-checks. Each restored world is compared with the source,
then checked again after the source has been emptied, refilled and restored.
Spawn results are checked against every input body.

| Capacity | World bytes/entity | Forest bytes/node | Checkpoint bytes/entity |
| --- | ---: | ---: | ---: |
| 100 | 134.96 | 423.12 | 134.96 |
| 1,000 | 128.024 | 416.040 | 128.024 |
| 10,000 | 128.0024 | 416.0040 | 128.0024 |

These are cumulative `std.perf.heap_bytes()` deltas divided by capacity,
including reserved scratch space and allocator rounding. They exclude
stack values, the caller list, mesh data and process overhead. They do
not measure RSS. A 100-element u64 vector and clone registered two heap
allocations, 1,840 bytes and one buffer copy before measurement.
`heap_allocs()` registered three allocations for each world or checkpoint
reservation and five for forest construction. The earlier forest
used four and reserved 296.0032 bytes per node at 10,000 nodes. The new
forest reserves scratch space, two orders, links and lifetime IDs.
Every other measured interval
reported zero heap allocations and zero bytes. All intervals reported zero
`buffer_copies()` on the calling thread. Explicit row and slot writes still
move data during capture and restore. The counters do not count those
writes or measure other threads.
