# Which parts of a jump need a rigid-body solver?

[Hoist](../hoist/README.md) answers this in a game with a stack, a swinging load
and a person. It has the supported subset, the costs and the fallback. Its
[track](../hoist/track.md) adds a cart on wheels and a person whose body falls.

Keep the Blood controller responsible for gameplay. Use the optional
solver adapters only for experiments with decoration that cannot change
a player's path, rules or recorded outcome. Keep solver state out of
portable recordings and out of the 2D engine.

## A contact can outlive support

The rider stands on lift 5 at tick 300. Restore that checkpoint in a
separate world. Launch the rider at tick 301 and compare against the
undisturbed ride.

| Probe | Trial at 301 | Trial at 302 | Decision |
| --- | --- | --- | --- |
| [Blood sweeps](baseline/README.md) | Floor contact clears immediately | Trial ends after the first step | Keep for axis-aligned actors. |
| [Jolt 5.5.0](jolt/README.md) | Four points remain with an 11.7 cm gap | Support clears | Consider decorative use only. |
| [Rapier C](rapier/native/README.md) | Four points remain with an 11.8 cm gap | Support clears | Keep as a native reference. |
| [Rapier JS](rapier/README.md) | Four points remain with an 11.8 cm gap | Support clears | Reject raw handles for gameplay. |

Blood launches relative to the lift. The solver trials set vertical
velocity in world space. That difference limits this comparison to the timing
of support decisions. A stored contact can also disappear when a body sleeps.
Record the gameplay rule, selected support and reason for losing it. Do
not infer permission to jump from the most recent callback alone.

Use stable authored entity IDs outside the solver. The JS binding returned
a replacement body for the retired body's handle. Jolt rejected the first
stale handle but accepted an alias after 256 reuses. The native Rapier
binding rejected the tested stale body and collider. None of these tests
proves indefinite handle validity.

## What matched

Each driver checks a fresh repeat of 3,600 steps at 60 Hz, then restores
at ticks 300, 660 and every 360 ticks through 3,540. It checks all 16,800
remaining steps against the uninterrupted run. Trials branch at 300.
Each probe documents the exact fields it compares. A match applies only
to those fields, inputs, builds and hosts.

- **Blood** matched Linux and offline Chrome in dev and release. A
  checkpoint was 288 bytes plus the shared scene and program.
- **Jolt** matched native serial, native with two workers and serial
  Chrome at both optimization levels. The same core and C++ harness
  build for both hosts. The full exported trace was 33,239,256 bytes.
- **Rapier** matched within each binding. The release C library with
  dev and release Blood matched on Linux. The published deterministic
  Wasm with each Blood mode matched between Node and offline Chrome.
  Event counts differed across bindings. The C and JS serializers also
  have different boundaries. Never load one binding's snapshot into the
  other.

The solver scenes exercise a falling box, ten columns of ten boxes,
a rotating platform, rolling on a slope and steps, a moving lift,
a fast projectile, a hinge, sleep, creation and removal. The controller
shares selected geometry and actions. It omits actor interactions,
rotation, hinges and stacks. There is no measured cost comparison for
a full game. Most stack boxes sleep early.

For integration cost, see the individual reports for versions, licences,
timings, memory and offline reproduction. The recording path includes
contact and body readback. The unrecorded path omits it. Compare these
paths within a probe. Wrappers, timing boundaries, allocations and
callback semantics differ across probes.

## Before considering gameplay integration

Require a separate support rule with tick-level tests for separation,
sleep and removal. Give each world its own generational identity map.
Version local caches by solver, build, scene and adapter. A portable
recording needs explicit authority outside those caches. Test a sustained
awake workload, actual target devices, cross-platform restoration and
bounded memory before setting budgets. The experiments add no dependency
to the engine, game templates or releases.
