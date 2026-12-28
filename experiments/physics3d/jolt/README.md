# Jolt offline probe · #78

**Limit Jolt to decorative dynamics.** The fixture can replay across Linux and Chrome. Its contact stream alone cannot explain when a character loses support. At tick 91 body 2 goes to sleep at y = 0.480000 on the floor. Jolt sends a stop for pair 1/2. This is a documented consequence of sleep in [ContactListener.h](https://github.com/jrouwe/JoltPhysics/blob/23dadd0e603f1b321142d4c74df07fce85064989/Jolt/Physics/Collision/ContactListener.h). A gameplay controller would need to distinguish sleep from separation and verify support independently. Keep solver motion out of the authoritative movement rules.

## Reproduce

Use Linux x86-64 with SSE4.2, user namespaces for Bubblewrap, Bash, GNU Make, binutils, Clang++, standard C++ headers, GNU time and coreutils, curl, tar, xz, Node, Google Chrome and Blood 0.0.25. Run from this directory. Use the sibling Rapier probe's Blood package. On a standalone experiment branch, the fallback reads those two files from local commit `1440986fdf80223dd4ee102352d4ab5dec788b3c`.

```sh
work=$(mktemp -d "$HOME/.cache/framewake-jolt.XXXXXXXX")
bash prepare.sh "$work"
bash run.sh "$work"
```

Only preparation uses the network. It verifies three archive hashes before extraction, with no install scripts. Start with a fresh cache after changing flags or dependencies. Keep the cache private. The build and native test see /usr, Node, this directory read-only and the writable cache in a network-isolated namespace. The browser driver uses a clean environment, a fresh offline context and sandboxed headless Chrome. It checks for exactly one request, the local HTML file. Each HTML contains the solver, Blood Wasm, glue, Jolt licence and synthetic test. It runs headlessly and reports to the console. No server, display or external assets are needed.

- [Jolt 5.5.0](https://github.com/jrouwe/JoltPhysics/tree/23dadd0e603f1b321142d4c74df07fce85064989), MIT. The source archive is 18,854,313 bytes. Both bindings compile the same 133 translation units and this C++ adapter. There is no third-party JavaScript wrapper or prebuilt solver.
- [Emscripten 4.0.15](https://github.com/emscripten-core/emsdk/blob/4.0.15/emscripten-releases-tags.json), Linux SDK build `b412b6307e541b93dd93f01b61181e15c17302ec`, 353,229,388 bytes. The driver reports `09f52557f0d48b65b8c724853ed8f4e8bf80e669`. Build tools and runtime components have separate licences. Playwright Core 1.56.1 (Apache-2.0) is test-only. Review bundled runtime notices before redistribution.
- C++17, single precision, `JPH_CROSS_PLATFORM_DETERMINISTIC`, deterministic simulation checked at runtime, `-ffp-contract=off -msse4.2 -DNDEBUG -fno-exceptions -fno-rtti`. Wasm32 adds `-msimd128`. Both print Jolt's configuration. Release pairs `-O3` with Blood release. Dev pairs `-O0` with Blood dev, with Jolt assertions still off. The browser has no workers. Native uses either a synchronous job system or the calling thread and two pool workers.

## What passed

All six configurations (two build modes × native serial, native with two workers and offline Chrome) matched every reference row, repeat and continuation with no missing fields. Each trial changed only the fork. The padded export SHA-256 was `1d1e71c49e44b37f1c0ffdc21f47d63d909c3132d3d259671e91c291606675c3`. Blood check, lint and all three native policy tests passed in the cache, with tests run in both modes.

## What is compared

The scene mirrors the Rapier fixture, with one 1/60 s update per tick. It includes a falling box, ten columns of ten boxes, a rotating platform with a passenger, a descending and returning lift, rolling spheres on a slope and down five stairs, a 600 m/s linear-cast projectile against an 8 cm wall, a hinged door, sleep, spawn and removal. Checks sample motion at ticks 60 and 120. Shapes use a 1 cm convex radius on boxes. Solver defaults such as damping and friction differ between candidates. The tasks are comparable. Trajectories can differ. The fixture does not test player stair climbing.

Blood drives the lift, entity actions, support threshold, tie break, pair encoding and sort. The adapter translates actions into solver calls. Workers capture full body IDs and contact data under a lock. After Update joins, the caller maps them to synthetic stable entity IDs, including one just-retired body for removal events. Blood orders up to 512 changes, retaining duplicates. Support uses the upward component into rider 6 and nonempty manifold points from added or persisted contacts. These are pre-solve points. There is no impulse check. The probe handles one shape per entity and one support manifold per pair. It has no general compound or sleeping support policy.

Every row contains action, support ID, change count, selected normal Y and point count. Then for every live entity in ID order it contains ID, position XYZ, quaternion XYZW, linear and angular velocity XYZ and dynamic sleep bit. Sorted start/stop keys follow. Fields are finite binary32 values. Comparisons use exact bits, including signed zero. The external comparison includes row lengths and zero padding. Internal caches, rejected candidates and solver impulses are outside the comparison.

The reference runs from ticks 1 to 3,600. The repeat forks at tick 300. The trial changes rider velocity and must change its height at 301. The untouched repeat must still match through 3,600. Ten checkpoints at 300 + 360k for k = 0..9 all have support 5, normal Y = 1 and four points. Each restore compares every tick from the next tick through 3,600, totalling 16,800 comparisons. A fresh world rebuilds constraints and body slots by replaying only topology actions before RestoreState. SaveState is private to the same build and fixture. No bytes are transferred across builds. A failed restore aborts the probe without modifying the source world. Arbitrary edits, untrusted snapshots and cross-version restore are unsupported.

The world owns bodies, shapes and the hinge. Filters and callbacks outlive the physics system. A world owns its 8 MiB scratch allocator and borrows the job system. The caller owns the recorder streams and trace storage. Native calls a Blood shared library through its generated header. Chrome calls a second Wasm instance through JS and frees its 2 KiB event scratch. Each page owns both memories. The slot for 201 is reused by 202 at tick 451. The old BodyID fails lookup on that reuse. A separate churn test demonstrates aliasing on reuse 256 because the [sequence number](https://github.com/jrouwe/JoltPhysics/blob/23dadd0e603f1b321142d4c74df07fce85064989/Jolt/Physics/Body/BodyID.h) wraps. Entity 201 remains absent. Do not publish raw BodyIDs as durable handles.

## Measurements

Linux x86-64 VM, Ubuntu 26.04.1, AMD Ryzen 7 3800X, Clang 21.1.8, Node 26.15.1, Chrome 159.0.8154.112, Blood 0.0.25. All timings are indicative on a shared host. No Windows, macOS, ARM, mobile, other browser or browser worker measurements.

The timed release batches follow the reference, repeat, trial and all continuations. Each cell is the median of three 3,600-tick batch means. Baseline includes action calls, topology edits, solver and callback capture. Recording adds entity mapping, Blood decisions, sorted events, readback, finite checks and writes to preallocated rows. World setup, checkpoints, comparisons and trace export are outside both tick timings. Baseline checks only the final row. Recording checks every row. The two checkpoint columns show maximum wall time over ten separate samples including the first use. Restore includes fresh world creation and topology reconstruction.

| Release target | Baseline µs/tick | Recording µs/tick | Save max ms | Rebuild + restore max ms |
| --- | ---: | ---: | ---: | ---: |
| Native serial | 35.072 | 37.050 | 0.104 | 0.185 |
| Native + two workers | 52.381 | 57.997 | 0.068 | 0.206 |
| Chrome serial | 35.056 | 38.667 | 0.500 | 0.400 |

These are single-suite observations. A separate Chrome trial saw a 6.5 ms first save. Chrome has coarse timers. Most boxes sleep quickly, so this measures neither 100 continuously active bodies nor a worst-case tick.

- Each 3,600-tick batch had 7,206 calls to Jolt's allocate, aligned allocate and reallocate hooks across all solver threads. They requested 7,082,724 bytes native or 7,082,660 bytes Wasm, with or without recording. This excludes scratch suballocations, STL, Blood, JS and browser allocations. It does not measure live heap size.
- Recording wrote 25,608,044 bytes of field data, including 776 changes. Browser event sorting copied 6,208 bytes between Wasm memories (776 four-byte keys in both directions). Native sorts in place. These counts exclude internal solver copies. Each fixed trace export is 33,163,200 bytes including lengths and padding. Ten solver streams range from 15,605 to 15,979 bytes each, excluding scene construction and tick metadata.
- Native suite peak RSS was 71,240 KiB serial and 71,432 KiB with workers, including two trace buffers. Browser linear memory capacity was 134,217,728 bytes for the solver and fixture plus 1,114,112 for Blood. Browser RSS is unknown.
- Native executable 1,683,056 bytes plus Blood library 82,424. Offline HTML 1,723,502 bytes including the 3,056-byte Blood module encoded as base64. Cold release core builds took about 112 s native and 102 s Wasm at two jobs, including queue wrapper and excluding SDK preparation. Compiling and linking the adapter against cached cores took 2.7 s and 7.4 s respectively. All dependencies and outputs stay outside the repository.
