# Gantry controller experiment

Use this axis-aligned controller for the next headless Gantry replay experiment. The actor rides a lift, leaves its edge on tick 6 and presses jump on tick 10. Three grace ticks produce a miss. Four make the same press eligible. The isolated package has no engine dependencies or root workspace entry.

## Reproduce offline

From the repository root on little-endian Linux with Blood 0.0.25, wasm-ld, Node and Python 3.10 or newer, run

```sh
timeout 240 experiments/controller3d/run.sh
```

The script sets `BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_OFFLINE=1`. It uses a fresh scratch directory under the user's cache and removes it on exit. Where available, `aiq run --` wraps each Blood command and the Python driver once. The commands inside this package are

```sh
blood check
blood lint
node --check wasm.mjs
for mode in dev release; do
    blood test --engine native "--$mode"
    blood build controller3d "--$mode" --emit cdylib -o "$work/$mode.so"
    blood build controller3d "--$mode" --emit cdylib --target wasm32-unknown-unknown -o "$work/$mode.wasm"
done
python3 -B compare.py "$work"
```

## Replay boundary

`tick(state, rules, input, scene) -> Option<Trace>` takes a single actor and a borrowed slice of authored bodies. Each body supplies start bounds, the whole tick's translation, a mutual layer/mask filter and a trigger flag. Static boxes have zero translation. Use a unique, stable nonzero u32 ID for each body. Zero means no contact. `inspect` validates and returns the initial support. `solve` accepts a world-space displacement including any platform carry and returns just the swept motion.

Commit `trace.next` and advance all body bounds by their deltas together only on success. On `.None` keep the original state, scene and input cursor. Every operation reads its inputs without mutating them. The trace export writes scratch memory. Discard the whole buffer if the export fails or traps.

`State.save` writes 14 u32 words. Store lower corner XYZ, upper corner XYZ, velocity XYZ, signed carry XYZ, remaining grace and pending press ticks, in that order. Preserve signed values by their bit patterns. `State.restore` checks length, carry and geometry against the supplied scene and filter. Save the tick index, rules, input stream and authored scene or deterministic platform phase separately. To try another grace rule, resume before departure. Editing the rule after departure cannot refill a running counter.

The trace contains the initial and resulting states, rules, input, initial support ID and displacement, eligibility, jump source, acceleration, requested motion, resolved bounds and motion, axis contacts, trigger IDs and departure flag. See [the field list](compare.py) for the 71-word layout. Jump source is 0 for none, 1 for press and 2 for buffer. The fixture tick index is the row number, starting at one.

## Tick order and bounds

1. Validate both corners at each endpoint. Use i32 positions in ±1,800,000,000 grid units on each axis, 36,000 units/m, right-handed +Y up and −Z forward. Widths must be positive. Use i64 for differences, speed sums, scaling and integration. Reject values outside the destination range before narrowing. Reject duplicate or zero IDs, more than 32 bodies, initial penetration of a matching solid, invalid input, invalid carry or invalid rules. Both masks must accept the other layer.
2. Exact foot height with positive X and Z overlap gives support. The lowest ID wins. Resolve a new press before a buffered press, using initial support or positive remaining grace. Apply that support's full translation for this tick, including on launch or reversal. The next free tick has no inherited platform velocity.
3. At 60 ticks/s approach the target speed on each horizontal axis by at most 36,000 units/s per tick. Default speed is 216,000 units/s. Round diagonal components using 707107/1000000. Integrate updated horizontal speed with a signed remainder modulo 60. Launch at 216,000 units/s, apply gravity of 7,200 units/s per tick and integrate the sum of old and new vertical speeds with a signed remainder modulo 120. Division truncates toward zero. Clear vertical carry on launch or support. A valid impulse must satisfy `2 * jump_speed - gravity >= 120` in i64. This gives at least one upward grid unit relative to the support on the first tick. A smaller impulse could spend its entire first tick in fractional carry, which floor contact would erase. Record acceleration separately from the jump impulse and contact response.
4. Sweep X, then Z, then Y. All bodies follow the same sequence. For each leg, use strict overlap on the two stationary axes. Each solid imposes an upper or lower displacement limit from its translated face. Clamp to their intersection. This also lets fast solids push a stationary actor. If the interval is empty, reject the tick as a crush. An exact fit is valid. Record the lowest ID per touching side **at the end of that leg**. Check velocity and fractional carry separately. Clear each component pointing into a blocking face. At a ceiling the midpoint displacement may still point up after the velocity has turned down. Keep the downward velocity. Final lower Y contact is ground and clears both vertical components.
5. Test each trigger along the resolved leg relative to its own translation. Require interior overlap. A complete crossing counts even when both endpoints are outside. Return each hit once per tick, sorted by ID with zero padding. Reject a fifth distinct hit. Triggers do not obstruct motion.
6. Walking off without launching starts the configured number of **subsequent** grace ticks. A rejected press remains available for the configured number of subsequent ticks. Landing can first use it on the next tick. Launch consumes both timers. Both defaults are three ticks.

## Workloads and checks

[Blood fixtures](fixtures.blood) use a 0.5 × 1.8 × 0.5 m actor. Each case runs for 120 ticks except the two specified below.

| Case | Workload |
| --- | --- |
| 0–7 | Start forward and turn clockwise in 45° increments between runs. |
| 8 | Rest on a stationary floor. |
| 9–10 | Walk off lift ID 5 at X = 12,600. Change grace from 3 to 4. |
| 11–13 | Buffer through landing, clip a jump at a ceiling, slide into a corner. |
| 14 | Two ticks. A one-unit solid travels 100,000 units/tick. It pushes the actor through two one-unit triggers and a masked wall. |
| 15 | Two coincident supports. Jump on the first descending tick. |
| 16–17 | Start at three world limits with a distant obstacle, then run a separate empty scene. |
| 18 | 100,000 continuous ticks. Two coincident lifts, four walls at ±72,000 on X and Z and two one-unit triggers across the origin. Turn clockwise by 45° every 43 ticks. Press jump every 73 ticks starting at tick 1. |
| 19 | Press on launch, on exact landing and on the first grounded boundary after landing. |

Lifts move up 300 units per tick for 60 ticks and down for 60. The controller tests also cover an uninterrupted descent, horizontal carry, fractional gravity, an exact fit, both mask directions, buffer expiry, zero grace, rejected checkpoints and one-unit support boundaries. The exported rejection probe checks geometry, counts, overflow and crush on all four builds.

Use the Linux dev headless run in authored order as the reference. Compare all words on each tick in both authored and reversed order. Run headless, then simulate 30, 60 and 144 Hz presentation. A frame adds 60 to integer debt, dispatches one tick per full refresh-rate divisor and retains the remainder. Before dispatch, check that cumulative ticks due times the refresh rate plus the remainder equal 60 times the number of frames. Check the final frame count against the ceiling of ticks × Hz / 60. Inputs depend only on tick. Restore each preceding row's saved state and check it before continuing. The driver changes scratch fill values and reports the first differing one-based tick, field and hexadecimal words. Four injected transient mismatches exercise that report.

For the intentional edit, the first rule difference is `rules.grace` on tick 1. The first state difference is `next.grace` on tick 6. On tick 10, `eligible` changes from false to true. Requested Y changes from −540 to +3,540 and the feet end at Y = 300 or 4,380. The original boundary is unchanged.

## Results on 28 December 2026

Linux x86-64 KVM guest, AMD Ryzen 7 3800X, Blood 0.0.25 (#e480e909), Ubuntu LLD 21.1.8, Node 26.15.1 and Python 3.14.4. Check and lint passed. All 23 native tests passed in dev, release and guarded release. All 71 fields matched across 102,162 ticks per configuration, four builds, four schedules and two scene orders. No unintentional divergence was found.

Median elapsed ns/tick over six measured calls per path. Warm both once, then alternate which goes first in each pair. Brackets show the minimum and maximum call averages.

| Target and mode | Solver baseline | Full controller including solver |
| --- | ---: | ---: |
| Linux dev (-O0) | 6,589.98 [6,539.30, 6,654.76] | 6,910.78 [6,849.70, 6,963.32] |
| Wasm dev (-O0) | 6,378.02 [6,363.41, 6,502.20] | 6,587.60 [6,543.11, 6,842.03] |
| Linux release (-O3) | 303.43 [295.17, 312.86] | 365.87 [364.33, 374.67] |
| Wasm release (-O3) | 388.54 [382.82, 430.10] | 494.03 [487.06, 513.59] |

Time a synchronous export over all 100,000 ticks of case 18. Each call starts from the same boundary. Both paths build the same scene, validate it, advance from their own previous bounds and write 19 motion words per tick. The solver reads pre-recorded world requests from the reference. The full controller computes them from the input stream. Compare all motion words with the reference after each call, including warmup. The timing includes the host call, fixture generation and output writes. It excludes scratch setup, checkpoint round trips, comparison, IPC, file access and counter reads. There is no prior 3D implementation here. The two paths share a solver and differ in request preparation, so subtracting the times cannot isolate decision cost.

Both native and Wasm positive controls allocated and cloned a vector. All three `std.perf` counters increased. The measured calls had zero heap allocations, zero allocated bytes and zero buffer copies on the calling thread. These counters exclude Python, Node, transport and other threads. They do not count ordinary scalar or struct assignments.

## Limits

These checks cover one compiler, CPU and Wasm runtime on a shared VM. Scheduling and JIT effects can change the timings. No GPU, actual display, browser, engine integration or worker concurrency was exercised. Fixed axis order defines a piecewise path. It can give a different corner result from a straight diagonal sweep. Authored bodies do not resolve against each other. Trigger hits have no persistent enter/exit state. ID validation is quadratic within the 32-body cap. Larger scenes, rotating platforms, slopes, rigid bodies, general physics and durable replay file compatibility remain open. Keep the explicit tick boundary and rerun the same traces before changing the sweep or lifting the caps.
