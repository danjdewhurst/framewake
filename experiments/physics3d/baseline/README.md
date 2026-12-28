# Blood controller reference for #78

Keep `controller3d.tick` for axis-aligned actor movement and replay. This run cannot rank rigid-body solvers. It omits the largest workload in the Rapier and Jolt probes, the 100-body stack.

## Reproduce offline

Use little-endian Linux, Blood 0.0.25, wasm-ld, Chrome and uv with Playwright already cached. From the repository root run

```sh
experiments/physics3d/baseline/run.sh
```

The script creates a temporary workspace with the controller and this package. It exposes the existing private trace writer in the temporary copy. It runs Blood check and lint. In both dev and release modes it runs the native tests and builds Linux and Wasm libraries. Playwright opens a local file in sandboxed, offline, headless Chrome. No server or third-party physics code is required.

The verifier uses the Linux release run as the reference. In each build, Blood restores the ten checkpoints at ticks 300, 660, …, 3,540. It compares each remaining row through tick 3,600 with the uninterrupted trace from that build. The driver then compares each full trace, all ten checkpoints, the final save and the jump trial row at tick 301 with the reference, byte for byte. This checks 16,800 continuation ticks per build against the same reference without transferring duplicate rows. A match shows agreement for this scene and input sequence. A bug common to all builds could still pass.

Look for `All four runs matched` and a zero exit status. Every target records two untimed runs from the initial state. The comparison includes every row, the ten checkpoints, the final save and the trial. Only release builds run the timed batches. Both modes check that the clone control increases all three counters.

## What runs

The scene uses +Y up, 60 ticks/s, gravity −9.81 m/s² and 36,000 units/m. It matches the box geometry and starting positions for floor 1, drop 2, lift 5, rider 6, wall 9 and stairs 14–18. Lift centre Y starts at 3,400 mm, descends 20 mm/tick to 1,000 mm and returns in 120 more ticks. Convert the full target in mm to grid units before taking the delta.

Four independent actors and one optional actor sweep against nine authored boxes. The sphere substitutes are cubes with half-width equal to radius. Shot 10 starts at 600 m/s, crosses added trigger 19 and stops at the 80 mm wall on tick one. Actor 13 moves at 2 m/s down all five steps and eventually leaves the finite floor. Actor 201 enters at 150 and retires at 450. Actor 202 reuses the empty slot at 451 and retires at 900. The checkpoint checks the ID against the cursor. There is no handle allocator here.

No actor interactions, spheres, rolling, rotated ramp, spinning platform, hinge, sleeping, friction or stack. Contacts are per-axis face IDs and swept trigger hits, without manifold points or start/stop callbacks. The trial presses jump at 301 with a 6 m/s launch relative to lift motion. Its lower Y contact clears. The original retains contact 5 through tick 3,600.

## Results

Linux and Chrome in dev and release matched every word at ticks 1–3,600, including before/after state, inputs, rules, support, contacts, triggers, tick, action, lift target and actor IDs. They also matched the trial, checkpoints, final save and all replayed rows. Each trusted checkpoint takes 288 bytes for cursor, optional ID and five 14-word state slots. The fixed scene and input program live in the binary. The trace takes 5,227,200 bytes (363 words/tick).

Release, one simulation thread, Ryzen 7 3800X KVM guest, Linux x86-64 and Chrome 159.0.8154.112 Wasm. Median microseconds per operation across nine batches after two warmups, with batch min–max in brackets.

| Target | Step per tick | Record per tick | Restore + save per checkpoint |
| --- | ---: | ---: | ---: |
| Linux | 1.345 [1.317–1.382] | 1.412 [1.374–1.764] | 0.396 [0.378–0.543] |
| Chrome | 1.750 [1.722–1.778] | 1.889 [1.833–2.250] | 0.450 [0.440–0.510] |

One host call includes initialization, 3,600 scene updates and a final save. Step checks final state only. Record also writes every row and ten checkpoints. The driver compares those outputs after timing. A separate call chains 10,000 validated restores and saves across the ten checkpoints. Individual save and restore costs remain unknown.

Blood reported zero heap allocations, heap bytes and buffer copies in every measured batch on both targets. A clone control increased all counters. Counters exclude host work, reserved output, stack traffic and ordinary field writes. Timings exclude comparison, transport and rendering. These measurements cover this fixture only.
