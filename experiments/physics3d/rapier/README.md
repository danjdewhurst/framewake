# Rapier 3D in offline Chrome and Node

**Reject this JS binding for authoritative simulation.** The published Wasm build replayed this fixture across both JS hosts and both Blood build modes. On both hosts, after removing ID 201 at tick 450 and spawning ID 202 at 451, `getRigidBody(oldHandle)` returned 202 despite different handles (`alias: true`). The [JS lookup](https://github.com/dimforge/rapier/blob/v0.36.0/bindings/typescript/src.ts/coarena.ts#L60-L70) indexes only the slot. Keep stable IDs outside Rapier and compare full handles before use. No engine integration.

The [native C probe](native/README.md) builds Rapier 0.36.0+c.0 from the
same revision. It produced 584 events against 612 here. These are separate
replay domains. Use only checkpoints created by the same binding and
build.

## What ran

Linux x86-64, Ryzen 7 3800X VM, Node 26.15.1 and offline sandboxed Chrome 159.0.8154.112. Each ran the same npm Wasm with Blood 0.0.25 dev and release, one simulation thread, no worker pool. Native Blood tests cover the rules only.

- Fixed 60 Hz. The 118 initial bodies include a falling box, ten stacks of ten sleeping boxes, a rotating platform with cargo, a sphere rolling down a slope, a sphere descending five steps, a descending and rising lift with rider, a 600 m/s CCD projectile hitting an 8 cm wall and a hinged door. These are motion checks. No character stair climbing, general walkability or joint stress test. The spheres can leave the floor.
- All 100 stack boxes slept within 0.1 m of their initial heights at tick 120. All five stored stair centres and half-heights matched the intended millimetre values rounded to f32 metres. Sphere 13 started contacts with steps 14–18 in order at ticks 13, 33, 75, 116 and 156.
- With continuous collision detection (CCD), projectile 10 moved from X = 15 to 19.865 m in tick 1. It reported a collision start with wall 9 at tick 2 and stayed below X = 20 m through tick 60. A fresh control world changed only `maxCcdSubsteps` to zero. The projectile cleared the wall at X = 21.667 m in tick 1 with no wall start in either of the first two ticks. In a separate Node dev check, disabling only the body flag still gave X = 19.865 m. The control tests world CCD.
- Node dev matched Node release, Chrome dev and Chrome release on every recorded field at **all 3,600 ticks**. Chrome sends raw row bytes in 100-tick batches. The first mismatch reports the configurations, tick, zero-based word, field and both bit patterns. This compares the same Rapier Wasm on one VM. It does not establish native, cross-version or parallel equality.
- Each configuration also matched its own reference on a fresh run and on **10 restores** at ticks 300 + 360k through 3,540, each continued to 3,600 (16,800 comparisons per configuration). Lift targets use integer millimetres including the lower stop, divided by 1,000 and rounded to f32.
- A fork at tick 300 set the rider's upward velocity to 6 m/s at tick 301. The collider distance was already 0.118 m at 301, while both runs reported support 5, normal Y = 1 and four solver points. The trial first reported no support at **302**, with a 0.234 m gap. The source still reported 5, 1 and four points. The output lists support ID, normal Y and point count in that order. The source continued to match every row. We forked independently from the original and repeat saves at tick 300. Both forks and all four configurations matched on fork length and every row from 301 through support loss. Each fork row includes the full trial state and events described below, followed by the f32 gap and source support ID, normal Y and solver point count. Chrome sends these rows as raw bytes too.
- Compare exact f32 bits for action, support ID, event count, selected normal Y and solver point count, then each stable ID in order with XYZ position, XYZW rotation, linear and angular velocity and sleep flag, then sorted collision events. One collider per ID. Blood packs `512*lowID + 2*highID + start` and retains duplicates. Drain stops before forgetting retired IDs. 612 events per reference. Blood accepts solver points with inward Y ≥ 0.7 and chooses the lowest ID. At tick 300 rider 6 had support 5, Y = 1 and four points. No full manifold, impulse or internal solver comparison per tick.
- Save the tick and ordered ID/handle pairs alongside trusted same-build bytes. Rebind in a fresh world with a fresh queue. Free both after use. [C](https://github.com/dimforge/rapier/blob/v0.36.0/bindings/c/src/pipeline.rs#L1317-L1375) prepends a 16-byte RPRS header. [JS](https://github.com/dimforge/rapier/blob/v0.36.0/bindings/typescript/src/pipeline/serialization_pipeline.rs#L125-L145) serializes a separate field list. Never exchange these blobs.

## Cost

After reference, repeat and continuations, median of three 3,600-tick batch means in ms/tick with release Blood. Baseline includes commands, steps and automatic event discard. Recording adds event drain, support, readback, row allocation and finite checks. Exclude setup, snapshots, host transfer and comparisons. Other jobs shared the VM during this run, so these times are indicative. Both paths checked collider map counts and matched final snapshot bytes and recorded runs also matched every row.

| Host | Baseline | Recording |
| --- | ---: | ---: |
| Node | 0.072 | 0.144 |
| Chrome | 0.070 | 0.138 |

The 25,607,388-byte original trace, 14,356-byte fork and 492,766–495,218-byte snapshots exclude JS metadata. Final linear memory capacities were 4,259,840 bytes for Rapier and 1,114,112 for Blood. The suite took 26.36 s with GNU time max RSS 444,888 KiB (largest process, not combined). No allocation counts. Release Blood build including queue wrapper took 0.30 s and produced 3,056 bytes. The npm archive is 1,470,336 bytes including a 3,105,893-byte Wasm after extraction. In-memory esbuild bundling with inline Wasm and fixture took 169 ms for 4,374,201 bytes. This suite measures the published Wasm only.

## Provenance and limits

[Rapier v0.36.0](https://github.com/dimforge/rapier/tree/b716d375efc0201003f0cd9ef7168eee0b62c177) matches [npm 0.21.0 gitHead](https://registry.npmjs.org/@dimforge%2frapier3d-deterministic/0.21.0). Its [generator](https://github.com/dimforge/rapier/blob/v0.36.0/bindings/typescript/builds/prepare_builds/src/main.rs#L51-L65) selects enhanced-determinism for this package. We checked registry integrity and source configuration without rebuilding Wasm. Preserve [input and insertion order](https://rapier.rs/docs/user_guides/javascript/determinism/).

[C 0.36.0+c.0](https://github.com/dimforge/rapier/blob/v0.36.0/bindings/c/VERSION) is a source version. [0.36.1+c.0](https://github.com/dimforge/rapier/blob/v0.36.1/bindings/c/VERSION) also exists. The [FFI manifest](https://github.com/dimforge/rapier/blob/v0.36.0/bindings/c/rapier3d-ffi/Cargo.toml) disables publication, defaults to dim3/f32 and requires opt-in `-DRAPIER_FEATURES=enhanced-determinism`. No [GitHub release](https://github.com/dimforge/rapier/releases) or crates.io rapier3d-ffi package found on 2026-12-28. The [native preparation script](prepare-native.sh) sets the feature directly in Cargo.

[Apache-2.0](https://github.com/dimforge/rapier/blob/v0.36.0/LICENSE) covers both bindings. No third-party files shipped here. Before distributing a bundle, include the licence, preserve applicable notices, mark changes to the Wasm loader and check bundled dependency licences and NOTICE obligations.

## Reproduce

From this directory with Blood 0.0.25, wasm-ld, Node/npm and Chrome with Uint8Array Base64 support, GNU time and Bash installed, prepare an isolated cache once online.

```sh
set -eu
work=$(mktemp -d "$HOME/.cache/rapier.XXXXXXXX")
(
  cd "$work"
  mkdir home
  curl -qfsSL https://registry.npmjs.org/@dimforge/rapier3d-deterministic/-/rapier3d-deterministic-0.21.0.tgz -o js.tgz
  echo '5dd4782c3e9b82a3dd8ab7a97f738f50086a0523753a8ea5684a2d1ba4dc2f9e  js.tgz' | sha256sum -c -
  tar xzf js.tgz
  env -i HOME="$work/home" PATH="$PATH" npm install --ignore-scripts --no-audit --no-fund \
    --registry=https://registry.npmjs.org playwright-core@1.56.1 esbuild@0.25.12
)
```

Then run offline in the same shell. The driver bundles in memory and evaluates on a blank page without a server. Times alternate baseline and recording.

```sh
timeout 300 ./run.sh "$work"
```
