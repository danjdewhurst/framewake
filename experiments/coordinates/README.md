# Coordinate experiment

At both ±50 km limits, storing world positions in f32 lost a 1 mm separation. For rendering, subtract the camera origin in i64 grid units or f64 metres, then convert the difference to f32. Keep that conversion one way. Both paths preserved the test separation to within 5 × 10⁻¹¹ m.

## Reproduce offline

Run from the repository root on little-endian Linux with Blood 0.0.25, wasm-ld, Node.js and Python 3.10 or later. No workspace or engine change is needed.

```sh
timeout 120 experiments/coordinates/run.sh
```

The script sets `BLOOD_OFFLINE=1` and `BLOOD_THREADS=2`. It runs `blood check`, `blood lint` and `node --check wasm.mjs`. From this package, with a temporary directory in `$work`, it then runs

```sh
for mode in dev release; do
    blood test --engine native "--$mode"
    blood build coordinates "--$mode" --emit cdylib -o "$work/$mode.so"
    blood build coordinates "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
python3 -B compare.py "$work"
```

Python calls the native exports with ctypes. Node runs the same calls in import-free Wasm. Each build runs all 78 cases twice in the same instance. Compare acceptance and every output word with the first native dev pass, including signed zero. Rejected calls must leave scratch output unchanged. The script deletes the temporary directory on exit.

## Results on 28 December 2026

Linux x86-64, Blood 0.0.25 (#e480e909), wasm-ld 21.1.8, Node 26.15.1 and Python 3.14.4. All six native tests passed in each mode. All 78 cases matched across these four builds.

The absolute grid round trip starts at the stored integer. At 49,999.998045 m, the stored value is 1,799,999,930 units. Converting that grid position to f32 metres and back gives 1,800,000,000 units. Skipping the grid store gives 1,799,999,859. Both signs are covered.

| World storage | Spacing at 50 km | Measured magnitude of a 1 mm inward step |
| --- | ---: | ---: |
| i32, 36,000 units/m | 0.0277778 mm | 36 units, 1.000000047 mm after conversion to f32 |
| f32 | 3.90625 mm | 0 mm |
| f64 | 7.276 × 10⁻⁹ mm | 0.9999999966 mm before conversion to f32 |

Spacing follows from the scale or binary exponent. The harness checks both signs against Python float and binary32 packing. At 49,999.999 m, converting through absolute f32 and back maps 1,799,999,964 units to 1,800,000,000. The world bounds use ±1,800,000,000 units. The full span needs i64 subtraction. Reject non-finite inputs and values beyond ±50,000 m **before** scaling or narrowing. Round the f64 product to nearest, with ties away from zero. Tests cover both sides of an exact half unit, one unit inside the limits, the next f64 outside and integers that would wrap into range.

The rendering probe uses metres, radians, right-handed +Y up and −Z forward. Apply yaw and translate by (1, 0.5, 0) m. Reject yaw outside [−π, π]. Clip in f32 before normalizing or projecting. The 0.1 m near plane excludes zero-length rays. Project with a square viewport, a π/2 vertical field of view, a 1000 m far plane and depth in [0, 1]. Then invert the rigid transform. The largest absolute component error against Python complex rotation, hypot and perspective was 4.77 × 10⁻⁷ across the ten accepted probes. The regression limit is 2 × 10⁻⁶ in each field's own units.

Starting at (3, 0, −4) m, apply 10,000 yaws of 0.01 rad and then 10,000 inverse yaws. Compare every X/Z pair with a single rotation by the cumulative angle. The i32 experiment rotates in f64 and rounds back to the grid after **each** step. A second reference rotates the previously rounded grid point with Python complex numbers and checks every X/Z pair in integer units.

For the f32 path, round the angle, sine, cosine, products and sums to binary32. Feed each rounded pair into the next turn and check every output. This fixture assumes separate products and sums. Fused operations or different trigonometric rounding may produce a different path.

| Storage | Peak error (m) | Final error (m) | Regression limit (m) |
| --- | ---: | ---: | ---: |
| i32 | 0.00168863 | 0.000911179 | 0.01 |
| f32 | 0.000788633 | 0.000788633 | 0.005 |
| f64 | 1.43470 × 10⁻¹² | 1.43470 × 10⁻¹² | 10⁻¹⁰ |

Repeated rounding can accumulate more than 1 mm of error even on a fine grid. Keep the original local point when evaluating a changing pose. These limits describe this workload only. It covers one host and runtime, yaw only and CPU arithmetic. It does not test GPU output or establish cross-platform determinism.

## Rendering choice

Use the scalar functions in Blood 0.0.25 for this reference. Keep conversion in a rendering adapter. Never restore world positions from the projected or camera-relative values. The [optional math probe](../math-probe/README.md) checks the separate first-party package with the same ±50 km origins. The [movement tests](../numerics/README.md) explain why we recommend the i32 grid for the controller experiment.
