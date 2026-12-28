# Movement numerics experiment

This is an isolated measurement for Framewake #73. All three candidates repeated exactly on the tested host. Their gameplay results differed. A positive height of 1.27 micrometres kept the f32 jumper airborne for one extra tick on every jump.

## Reproduce

Run from the repository root on little-endian Linux with Blood 0.0.25, wasm-ld, Node.js, Python 3 and NumPy with extended-precision long double. The package stands alone outside the workspace member list. It needs no network access.

```sh
OPENBLAS_NUM_THREADS=1 BLOOD_OFFLINE=1 timeout 230 experiments/numerics/run.sh
```

The script sets `BLOOD_THREADS=2`, runs `blood check`, `blood lint`, `node --check wasm.mjs` and `python3 -B test_compare.py`. From this directory, the test and build commands for a fresh temporary directory `$work` are

```sh
for mode in dev release; do
    blood test --engine native "--$mode"
    blood build numerics "--$mode" --emit cdylib -o "$work/$mode.so"
    blood build numerics "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
python3 -B compare.py "$work"
```

The runner removes the libraries and reference traces on exit. Node instantiates each import-free Wasm module. Python loads the native libraries with ctypes. Both call the same Blood exports.

## Workloads and comparison

One tick is 1/60 s. Coordinates are right-handed in metres, +Y up and −Z forward. Each scenario starts at the origin. Each call starts a fresh run.

- Cases 0–7 walk at 6 m/s for 100,000 ticks **each**. Start forward and turn clockwise in 45° increments when viewed from above. Compare X and Z and, for fixed movement, both signed fractional remainders. The independent reference multiplies elapsed time by the normalized direction. Error is horizontal Euclidean distance.
- Case 8 launches at 6 m/s every 61 ticks for 10,000 jumps. Apply −12 m/s² with midpoint velocity. Clamp height and velocity to zero at or below the floor. The extra tick allows a late contact before the next launch. Compare height and vertical velocity. At one-based cycle tick k, reference height is max(0, k(60−k)/600) m. Velocity is (30−k)/5 m/s until contact at tick 60, then zero.
- Case 9 moves along X at +2.3 m/s for 60 ticks and −2.3 m/s for 60 ticks, for 10,000 cycles without resetting position. Compare X and the velocity used that tick. Reference X is min(k, 120−k) × 23/600 m. The fixed step divides exactly, so platform carry stays zero.
- Case 10 repeats 10,000 cycles of 37 ticks out and 37 back at 82,801 units/s. The reversal happens with a nonzero remainder. Check X, velocity and signed carry after every fixed step against an independent integer calculation. The reference distance in metres is min(k, 74−k) × 82,801 / (60 × 36,000).
- Five additional f64 probes rotate a point with nonzero X and Y about +Y by 0, ±π/2, π and 0.37 radians, then translate it. Compare world coordinates, normalized camera ray and projected coordinates. The camera looks down −Z with a square viewport, π/2 vertical field of view and depth in [0,1]. Python checks the nine fields against independent trigonometry and projection within 1e−12 absolute error.

For each candidate and scenario the first native debug trace is the baseline. Compare every post-tick word of all subsequent runs against it, including the sign of zero. The tick index determines the input and phase. A mismatch stops the run with the mode, target, scenario, run, first one-based tick, field and hexadecimal words. Two comparator tests inject differences that disappear before the last tick. A third corrupts the velocity of a late jump after the first cycle. Only after these comparisons does NumPy measure drift against closed forms in extended precision. Exact agreement lets one trace represent all matching runs.

## Bounds and failure

The fixed scale is 36,000 units/m. Positions are i32 with a ±50,000 m experiment limit. Use i64 for position updates, velocity sums and carry arithmetic before narrowing. At 6 m/s the speed is 216,000 units/s. Round each diagonal component once to 152,735 units/s. Divide the signed speed plus carry by 60 toward zero and retain the remainder (−59 through 59). The harness also checks every fixed movement field against integer division of total elapsed displacement. Jump velocity starts at 216,000 units/s and decreases by 7,200 units/s each tick until contact. Both midpoint and position divisions are exact for this workload.

The float candidates use their own precision throughout integration. Reject non-finite state and magnitudes above 50,000 in the output units. Reject invalid scenarios, empty or incomplete rows and longer traces than specified above. On any false return or trap discard the entire scratch trace, including any prefix already written. No live world is modified. Geometry rejects invalid coordinates, lengths below 1e−9 m for normalization, yaw outside [−π,π], and points outside the frustum or depth interval [0.1,1000] m before projection.

The harness has coarse regression limits based on these runs. Maximum walk errors are limited to 5 mm for fixed, 10 m for f32 and 1 micrometre for f64. Jump and platform errors are limited to 1e−5 m and 1e−5 m/s. The fractional reversal allows up to one grid unit of position error for i32 and requires the exact integer state, including the carry. A positive height at tick 60 requires an airborne velocity within 1e−5 m/s of −6 m/s. The report still measures the full error against the grounded reference. Ground contact is mandatory by tick 61. These limits describe this experiment only. They do not define acceptable engine error.

## Observations on 28 December 2026

Linux x86-64 KVM guest, AMD Ryzen 7 3800X, Blood 0.0.25 (store #e480e909), wasm-ld 21.1.8, Node 26.15.1, Python 3.14.4 and NumPy 2.3.5. Ten native tests passed in each mode. Both targets rejected out-of-range inputs in the exported limits probe. All six runs per target and mode matched exactly over 3,350,000 ticks per candidate per run and all five view probes.

Maximum absolute position error in metres across the full interval, plus the count of late landings

| Candidate | Cardinal | Diagonal | Jump | Platform | Late / 10,000 |
| --- | ---: | ---: | ---: | ---: | ---: |
| i32 | 0 | 0.00427401 | 0 | 0 | 0 |
| f32 | 5.64102 | 8.68010 | 1.26660e−6 | 7.08898e−7 | 10,000 |
| f64 | 1.88484e−8 | 1.48008e−8 | 3.22483e−15 | 1.95395e−15 | 0 |

The f32 cardinal error peaked at tick 81,864 and ended at 1.44336 m. At jump tick 60 its velocity was still −5.99999762 m/s. Peak platform return errors were 0, 8.94070e−8 and 2.22045e−16 m respectively. The fixed diagonal walk peaked at 4.274 mm of drift at tick 99,989. The diagonal speed is rounded once, so carrying fractions of that rounded speed cannot eliminate the error.

On the 74-tick reversal, the fixed position error peaked at 59/60 of one grid unit (0.027315 mm) at tick 73. Both position and carry returned exactly to zero on every cycle. The maximum f32 and f64 errors were 4.817e−7 m and 9.965e−16 m. Neither float returned to exactly zero on every cycle.

Elapsed ns/tick in one run. Each cell gives **native / Wasm**.

| Build | Candidate | Walk | Jump | Platform | Reversal |
| --- | --- | ---: | ---: | ---: | ---: |
| Debug | i32 | 79.76 / 71.47 | 17.17 / 19.22 | 40.60 / 38.15 | 42.52 / 38.03 |
| Debug | f32 | 12.17 / 8.38 | 14.29 / 9.71 | 13.71 / 10.43 | 14.80 / 9.47 |
| Debug | f64 | 13.05 / 10.38 | 15.23 / 10.25 | 14.10 / 10.11 | 15.26 / 9.69 |
| Release | i32 | 4.60 / 4.66 | 5.12 / 5.26 | 3.64 / 3.91 | 3.98 / 4.08 |
| Release | f32 | 2.11 / 3.87 | 5.36 / 4.42 | 3.20 / 5.04 | 3.11 / 4.05 |
| Release | f64 | 2.33 / 4.40 | 6.13 / 4.99 | 3.31 / 4.40 | 3.32 / 4.38 |

Time one synchronous export call per full trace, including checks and writes into preallocated memory. Exclude allocation, sentinel fill, transport, comparison and reference calculation. Discard one warmup and take the median of five calls. Average the eight directional medians for walking. Fixed walking writes 16 bytes/tick including carry, f32 writes 8 and f64 writes 16. The shared VM and JIT can affect timings. These are traced workload costs. There is no existing engine implementation of this experiment to time as a baseline.

Both targets first allocate and clone a vector to check that all three Blood counters increase. The five measured calls per workload and target had **zero heap allocations, zero allocated bytes and zero buffer copies** on the calling thread. The counters exclude Python, Node, Wasm transport, code generation and worker threads. Node waits for a request before starting each trace so comparison of the last trace cannot overlap the next timed call.

## Recommendation

Use signed i32 positions and signed fractional carry for the next 60 Hz controller experiment. Within ±50 km on each axis the grid resolves 1/36 mm. That resolution does not bound error over a long walk. Keep carry in checkpoints and replay comparisons. Use i64 for differences and updates. Check the range before narrowing. A squared diagonal across the full playable area can overflow i64, so bound relative inputs before multiplication or use checked wider arithmetic.

The f64 candidate tracked the reference closely and is worth retaining for geometry or a future physics comparison. The f32 candidate changes the contact tick on this simple jump. Limit it to camera-relative rendering here. See [the coordinate tests](../coordinates/README.md) and [the optional math package](../math-probe/README.md).

## Limits

This evidence covers one CPU, compiler and Wasm runtime. Other architectures, browsers, compiler versions, worker schedules, arbitrary input changes, near-limit sustained motion, contact resolution beyond a flat floor, moving riders, arbitrary-axis rotations and repeated transform composition in a controller remain untested. The five view probes here cover f64 only. Untraced throughput and whole-engine frame cost remain unmeasured. The result applies to these controllers and exact inputs.
