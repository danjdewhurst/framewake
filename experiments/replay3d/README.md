# Gantry replay experiment

**Adopt the 120-tick engine baseline for the next Gantry prototype.** Both
targets met the interaction budgets with room to spare. Shorter intervals
cost more memory and prefix-copy time. At 240 ticks the longest suffix
doubles for modest savings in this three-slot world. Keep rebuilding after
a rule edit separate from switching between prepared runs.

## Reproduce offline

On little-endian Linux with Blood 0.0.25, wasm-ld, Chrome, uv and a cached
Playwright for Python 3.10+, run from the repository root

```sh
timeout 600 experiments/replay3d/run.sh
```

The script copies local Blood sources into a disposable workspace under
`~/.cache`. The workspace supplies scene3d's toolchain pin. It runs
`blood check`, `blood lint`, native tests in dev and release, then builds
`--release --emit cdylib` for Linux and `--target wasm32-unknown-unknown`.
Blood runs offline with two threads and two jobs. A sandboxed headless
Chrome page runs the import-free Wasm offline. No page server is needed.
The script uses aiq when available and limits each heavy command to 180 s.

## What survives a save

`FW3R` v1 uses little-endian integers. After the magic come eight u32s
(format, simulation, coordinate convention, units/m, Hz, collision asset,
initial lift Y, scene capacity), eight controller rule words, a u64 SplitMix64
state, 14 actor words and a u32 input count. Each tick adds one byte.
The low nibble is `x+1 + 3*(z+1)` with axes −1..1. Bit 4 is the jump edge,
bits 5–6 are absolute gameplay yaw in quarter turns and bit 7 must be zero.
A final CRC32 covers all preceding bytes. The limit is 100,000 ticks or
100,140 bytes. CRC detects damage and provides no authentication.

Asset 1 fixes the start pose, lift, deck and spawn schedule. Coordinates are
right-handed, +Y up, −Z forward, 36,000 units/m at 60 Hz. Only grace (0..8),
seed and inputs vary. Opening validates size, CRC, compatibility, controller
state, exact spawn and every step in a candidate before replacing the run.
Tests also corrupt metadata, state and late input with a recomputed CRC.
Unknown versions have no migration. Inspection position, graphics, solver
scratch and replay checkpoints stay outside the file.

Share one `Runs` issuer across related worlds. `Run.record` appends at the
end. Leave the cursor alone to pause, `advance` one tick or `seek` via
`framewake.Replay` into scratch. `branch_into` copies the prefix into a
separate reserved run. `revise` replays from zero. Drop either trial to
discard it. Reopening rebuilds the index and permits further input up to
the caller's capacity. Tests seek every boundary 0..600, repeat seeks and
continue after reopening. Two dynamic scene markers spawn every 32 ticks
and leave two free slots. Restoring 120 then advancing to 129 reuses slot
2 first with serial 10. Handles from before restoration remain invalid.

Each run reserves one in-memory birth record per scheduled marker. A
seek reuses those records for the suffix after the checkpoint. A fork
copies them through the branch point. A selection made at 129 resolves
after a seek and in the shared prefix. The markers born at 161 on each
side remain distinct even with identical spawn order. A new rule trial
or file import creates independent births. A portable file cannot rebind
a selection from a previous session.

## Evidence

The actor walks off the descending lift on tick 6. Grace first differs at
boundary 6. At tick 10 the same press misses with three grace ticks and
launches with four. Omitting only the press changes pending at 10..12 and
then reconverges. Changing only gameplay yaw on input 129 changes lo.x at
130. Moving the inspection eye changes only the relative view. The paused
original retains its state and bytes during the trials and after discard.

`Run.compare` uses `ReplayComparison` from zero through the shorter end,
inclusive. It reports the first boundary and word index, last differing
boundary, count and unmatched lengths. Comparing 600 and 129 covered
0..129 with 471 original ticks unmatched. The native test also compares
100,000 and 99,999 ticks in both orders with just one difference at the
last shared boundary. No observation means unknown.
The 32 words in order are actor bounds (lo then hi), velocity and carry
(each XYZ), grace, pending, random low/high, lift Y, incoming input byte,
start support ID, walked-off flag, jump result, turn, then serial, source,
birth tick, ordinal and X for each marker slot. Zero serial means vacant.
Run-local IDs, generations and private allocator storage are excluded.
Compatibility and rules are file metadata. A rule edit can affect the
first observed state later than boundary zero.

Linux recorded grace 3 and Chrome recorded grace 4, both with seed 42.
Each host opened and re-encoded the other's files byte for byte. Temporary
traces matched every word at every boundary over **0..600, 0..3,600,
0..36,000 and 0..100,000** in both directions. The files are recipes.
Comparing historical behavior after changing the implementation requires
retaining the old executable or separate observations.

## Ten-minute measurements

Ubuntu 26.04 x86-64 VM, Ryzen 7 3800X, 12 vCPUs, 23 GiB, Chrome
159.0.8154.112. Same 36,000 inputs in all builds. Only the temporary
engine interval constant varies. Both native and Wasm check that constant.
Three warmups then 17 samples. Medians in µs per operation except memory
(bytes for two runs) and the full rule rebuild (ms).

| Target | Ticks | Bytes | Capture | Restore | Prefix | Near | Arbitrary | Longest suffix | Rebuild ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Linux | 30 | 1904144 | 0.176 | 0.147 | 142.674 | 3.323 | 3.044 | 5.933 | 8.00 |
| Linux | 60 | 1097744 | 0.171 | 0.149 | 79.464 | 6.283 | 5.961 | 11.534 | 8.39 |
| Linux | 120 | 694544 | 0.151 | 0.129 | 33.936 | 18.122 | 11.842 | 23.474 | 7.38 |
| Linux | 240 | 492944 | 0.144 | 0.121 | 21.532 | 40.521 | 23.275 | 46.62 | 7.14 |
| Chrome | 30 | 1711664 | 0.183 | 0.146 | 121.875 | 4.28 | 4.669 | 8.171 | 11.30 |
| Chrome | 60 | 1001264 | 0.159 | 0.134 | 65.625 | 8.171 | 8.171 | 16.342 | 10.70 |
| Chrome | 120 | 646064 | 0.177 | 0.146 | 37.5 | 25.292 | 17.51 | 35.019 | 11.80 |
| Chrome | 240 | 468464 | 0.159 | 0.122 | 21.875 | 57.977 | 34.241 | 67.315 | 10.30 |

Times span a single exported call including FFI, excluding preparation,
validation, file I/O, graphics and browser transport. Batches cover 4,096
steps, 16,384 captures or restores, 32 prefix copies through 35,999,
257 seeks or 65,537 swaps of ready runs at tick 10. For capture and
restore, alternate between ticks 10 and 42. Each destination starts at
tick zero. Check every result after the timed call. Each prefix has a
separate destination. Check its inputs and each copied checkpoint.
Nearby seeks move three ticks. Arbitrary targets sample both halves.
The longest suffix alternates 23,999 and 35,999. Each sample's final
row must equal the corresponding sequential Linux baseline. Rebuild
includes allocating, replaying with four grace ticks and replacing
the previous trial.

At 120 the median step and swap took 0.217 and 0.022 µs on Linux,
0.317 and 0.032 µs in Chrome. Across all intervals the maximum single
step or ready swap was 9.82 µs on Linux. Chrome rounded these calls to
zero at its 0.1 ms resolution (16.67 ms budget). Single calls on both
targets took at most 0.1 ms for nearby seeks (50 ms) and arbitrary
seeks including the longest suffix (100 ms). Rebuild took up to
10.82 ms on Linux and 14.30 ms in Chrome. Prepare it outside the frame.
The VM was shared. These samples give no real-time guarantee.

Calling-thread Blood heap allocation, byte and buffer-copy counters passed
a vector clone control. Two-run reservation includes both scratch worlds,
inputs, births and checkpoints. Allocation counts at 30/60/120/240 were
7,224/3,624/1,824/924 on each platform. Rebuild used half the corresponding
bytes and allocations. All other timed operations reported zero allocations
and bytes. All timed operations reported zero buffer copies. Explicit slot,
row and input writes still move data. Counters exclude stack, host memory,
other threads and RSS. Recheck larger worlds, graphics and real play before
choosing a production interval.
