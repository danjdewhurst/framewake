# Rapier C on Linux

Keep the binding as a native reference. The release solver repeated the
[shared fixture](../README.md#what-ran) with both Blood policies. Its
584 events differ from the 612 in the published JS probe. We have no
common authoritative stream or portable solver checkpoint for these
bindings. Keep that difference visible. Neither test establishes its
cause.

## Run it

Use Linux x86-64 with Blood 0.0.25, Bash, GNU coreutils and time,
Bubblewrap with user namespaces, Python 3.12 or later, curl, GCC and
a system Rust toolchain under `/usr`. Tested with GCC 15.2.0 and Rust
and Cargo 1.93.1. Run from this directory.

```sh
mkdir -p "$HOME/.cache"
cache=$(mktemp -d "$HOME/.cache/fw-rapier.XXXXXXXX")
bash ../prepare-native.sh "$cache"
bash run.sh "$cache"
```

Preparation fetches the [Rapier source](https://github.com/dimforge/rapier/tree/b716d375efc0201003f0cd9ef7168eee0b62c177)
and locked crates. To rebuild offline, make a new empty directory and
pass the first cache as a second argument.

```sh
copy=$(mktemp -d "$HOME/.cache/fw-rapier.XXXXXXXX")
bash ../prepare-native.sh "$copy" "$cache"
bash run.sh "$copy"
```

The script verifies the source archive and the local Cargo lockfile.
In the extracted copy it narrows the workspace to the C binding and
removes the root registry patches. Cargo resolves the remaining
dependencies from the lockfile. It builds the Rust library directly
with two jobs in a network namespace with no external connection. The
compiler sees the source as read-only. We used the upstream C headers
and kept the third-party code and binaries out of the checkout.

The solver reported **0.36.0+c.0**, enhanced determinism on, parallelism
and profiling off, four SIMD lanes and one world thread. The C harness
uses `-O3`. The two build modes change only the Blood policy. The
[upstream licence](https://github.com/dimforge/rapier/blob/v0.36.0/LICENSE)
is Apache-2.0. Review the locked dependencies and preserve all required
notices before distributing any binary. No binary is part of Framewake.

## Checks and ownership

- The C harness owns each world, event collector and serialized buffer.
  It frees them through the binding. The solver owns bodies, colliders
  and joints. A restored world rebuilds its map from saved entity IDs.
  The retired collider remains identifiable until the stop events drain.
  The stale body and collider handles failed lookup after reuse.
- A Blood library supplies the actions, lift positions, contact selection
  and event ordering. The harness compares the same fields as the JS
  probe by bits, including velocity, orientation, sleep and ordered
  events. It compares a fresh 3,600-tick run and 16,800 continuation
  ticks from ten checkpoints. The native builds also compare their
  emitted traces with each other. Snapshots never cross bindings.
- At tick 300 the lift supported the rider on four points. On the
  separate trial the rider jumped at 301. Support still reported the
  lift despite a 0.118 m gap. Support cleared at 302, with a 0.234 m
  gap. A contact report alone would grant an extra supported tick.
  The trial checks through support loss. The original continues from
  its own snapshot.
- Both policies produced 25,607,276 bytes for the reference rows. One
  complete reference read back 34,043,920 bytes of body states. The
  harness also checks the fall, sleep, rolling, stairs, hinge and
  projectile controls described in the fixture.

## Cost on this host

The Linux Ryzen 7 3800X VM ran the release Blood policy and release
solver at 60 simulated ticks per second. After the repeat and restore
checks, the median of three 3,600-tick means was **0.0277 ms/tick**
with the normal solver step and **0.0291 ms/tick** with readback and
trace construction. Each batch compared the final serialized world
outside the timer. Each recorded batch also compared every row. This
excludes setup, rendering and disk output. The difference is smaller
than run-to-run variation. There is no timing claim for gameplay.

In this run saves took 0.651–0.989 ms and occupied 492,762–495,838
bytes. Restoring a world and its mapping took 0.578–0.880 ms.
The process peaked at 82,116 KiB including reference and replay
storage. Solver allocations and internal copies were unmeasured.

The Rust release library was 8,798,408 bytes. It took 171 s to build
from a prepared source cache with no compiled objects. The release C
probe was 56,112 bytes and the Blood library 82,424 bytes. System
libraries, toolchains, build caches and debug artifacts are excluded.
