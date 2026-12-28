# Gantry simulation benchmark

Use Blood 0.0.25, the local Playwright cache and installed Chrome on Linux.
Start in the runner's **private** workspace with `$work/gantry` prepared from
the same sources as the game. Set `$bench` to this directory's absolute path.
Only the benchmark build needs the additional exports.

```sh
cp "$bench/measure.blood" "$work/gantry/"
cd "$work/gantry"
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_JOBS=2 BLOOD_WASM_LD="$(command -v wasm-ld)"
~/.local/bin/aiq status
timeout 180 ~/.local/bin/aiq run -- blood build gantry --release --emit cdylib -o "$work/bench.so"
timeout 180 ~/.local/bin/aiq run -- blood build gantry --release --emit cdylib --target wasm32-unknown-unknown -o "$work/bench.wasm"
timeout 180 ~/.local/bin/aiq run -- uv run --offline --with playwright python -B "$bench/measure.py" "$work/bench.so" "$work/bench.wasm"
```

Append `--quick` for one warmup and one smoke pass. The default discards two
passes and pools ten. Chrome runs headless, sandboxed and offline on an empty
local file. Use the printed CPU, OS and browser version with each result.

- Each pass follows the same four-grace demo. Every lane must match the direct
  simulation and incoming trace at boundaries 0–1286. Linux and Chrome also
  compare all 14 actor words, tick, cells and status at every boundary.
- Single calls time gameplay with collision (`step`) and the same work with
  history (`record`). Both retain the trace. Every 120th resulting boundary
  saves a checkpoint. Compare p95 gameplay to 2,000 µs.
- Batch rows divide elapsed time by 128 independent runs at the same tick.
  Paired extra subtracts step from record **before** division and aggregation.
  Order alternates by tick and pass. Compare p95 extra to 500 µs. This estimates
  all additional Run work, including event tracking, state publication and
  storage. It also includes differences in cache use and harness bookkeeping.
- Rewind seeks from 1286 down to zero one boundary at a time. Each seek
  reconstructs up to 120 ticks to recover the incoming trace. Compare the median
  to 50,000 µs. Playback seeks forward one tick at a time to the exit.
  Branch+record creates a new run at 0, 60, …, 1260 and records one more input.
  Its timing includes reservation and prefix restoration. Disposal is untimed.
- The clock surrounds the exported call, including ctypes or JS/Wasm overhead.
  Setup, verification, Playwright transport, rendering and input devices are
  outside it. Blood simulation-thread counters include verification. A vector
  clone must raise all three counters. Reserved paths must stay at zero.
  Branch counts are totals per pass. Counters exclude host allocation, inline
  value copies and other threads.
- Times are µs, with arithmetic mean and nearest-rank percentiles. Chrome's
  coarse clock can report zero for short calls. Use batch means for scale.
  Paired differences can be negative from quantization and scheduling noise.
  Shared-host outliers remain in the results. These are simulation timings,
  with no measurement of frame presentation.
