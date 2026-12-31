# Firefly and the 2D candidate on 31 December 2026

[Issue #383](https://github.com/danjdewhurst/framewake/issues/383) stays
open. The [release checklist](stability.md) requires a physical Linux test
and verified public downloads. This was an offline rehearsal on a virtual
machine. It covers exactly [babfc8a](https://github.com/danjdewhurst/framewake/commit/babfc8ab6fca1aa19c178b03f749552ef847769c).
Later code, including the eventual merge, needs a fresh run.

## Inputs and build

Use the [release prerequisites](../release/README.md), the [published
0.38.0 files](https://github.com/danjdewhurst/framewake/releases/tag/v0.38.0)
in `../0.38.0`, destination paths that do not exist and a clean
checkout at
`babfc8ab6fca1aa19c178b03f749552ef847769c`. The published manifest had
SHA-256 `04517d2f3f7c3da172e2b59930150c05533445886e02bfc4eaf2fe576cc30239`.
All 11 entries passed strict verification. The Linux baseline was
`4726b2022571fc17691143aaff73d3183f59a0f21bb353333cc39d113e57258e`.

The KVM guest reported an AMD Ryzen 7 3800X, 12 logical CPUs, Ubuntu
26.04.1 x86-64, Linux 7.3.0-23-generic and SDL 2.32.10. Tools were Blood
0.0.25 (e480e909), Clang and LLD 21.1.8, Node 24.24.0, Python 3.14.4,
Playwright 1.66.1 and sandboxed headless Chrome 159.0.8154.112.
Blood ran offline with the verdict cache disabled and two jobs.

```sh
set -e
export BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1 BLOOD_THREADS=2 BLOOD_JOBS=2
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
(cd ../0.38.0 && sha256sum -c --strict SHA256SUMS)
blood check
blood lint
python3 -IB release/test_workspace.py
python3 -IB scaffold/test.py --2d
python3 -IB scaffold/test.py Scaffold.test_compatibility_launcher
bash release/test.sh --2d
bash release/test_flights.sh
bash release/test_compat.sh ../0.38.0/framewake-linux-x86_64.tar.gz
for workers in 2 4
do
    for mode in '--dev' '--release' '--release --guard'
    do
        BLOOD_THREADS=$workers blood test framewake --frozen --engine native $mode -k 'parallel movement follows'
    done
done
for profile in two full
do
    set --
    if [ "$profile" = two ]; then set -- --2d; fi
    out="../candidate-$profile"
    bash release/build.sh "$@" "$out"
    bash release/build.sh "$@" "$out-repeat"
    diff -r "$out" "$out-repeat"
    (cd "$out" && sha256sum -c --strict SHA256SUMS)
    bash release/test_candidate.sh "$@" ../0.38.0 "$out"
done
```

Both builds of each profile matched byte for byte. The ten downloads
outside the Linux archive matched across profiles. The Firefly player and
input inside both Linux archives also matched.

| Profile | SHA-256 of SHA256SUMS | SHA-256 of framewake-linux-x86_64.tar.gz |
| --- | --- | --- |
| 2D | `eccad27815379e3eaeb5f98e3ba71416c835d32d338278d334a25d8876ae5894` | `305b843d2795129e74537a8ed4ff48a4b148b16db401bb8cc52c8cadd35e0f50` |
| Full | `6cf66ade2b8e9892ec012b6c330066547b8d47be9893df8a20e71272baef7a16` | `b2ee8212ec5434b6ee700c4dee77c1a5190ddf1478fe4a8253802c94a088c0d7` |

## Results by gate

- **G1.** The two candidate runs preserved 290 declarations, 34
  implementations and five manifests. The current inventory records 42
  additions. Correcting its order made the generated comparison exact.
  The 69 command cases now expect one new Windpost asset help line for
  `import-bloodsynth`. Existing output must still match.
- **G2.** Both consumers read eight historical files and rejected invalid
  versions, lengths and limits. Upgrades of edited Mote, Firefly and
  Windpost projects passed, including conflict and rollback checks. The
  original Windpost bridge lacks `post_jump` and `post_reduce_jump`. The
  upgrade now changes the exporter contract only in the trial's vendor
  copy. Removing the older `post_explain` still failed and left the last
  page intact. The upgraded game matched 1,869 poses and stamp and cue
  masks, 17 RGBA frames and 191,520 PCM samples.
- **G3.** Native and Wasm matched the headless Firefly reference at every
  observed boundary through the win at 1,200 and the loss at 144,
  including replay from 137. Development and release covered 30, 60
  and 144 Hz and a stalled display. The parallel movement test matched
  serial execution with two and four workers in all three build modes.
- **G4.** Repeating the [Windpost web checks](../windpost/web/README.md)
  rebuilt the same page and passed 12 native tests per mode. In the
  [jump investigation](stability.md#windpost-jump), grip ended at 46.
  The jump at 51 missed the grace window ending at 50. Changing grace
  from three to five first changed the remaining grace at 47. The pilot
  landed at 69. **Use original** restored the original future. Rejected
  input stayed out and the short file left 52–60 unknown.
- **G5.** Two independent Codex testers received the full download set,
  the published instructions and tools in separate Linux environments
  with empty homes and caches, without network access. They checked all
  11 files against the manifest. Both used SDL dummy devices and offline
  Chrome. Repeat the [two edits](stability.md#repeat-the-two-edits).
  Moving Mote’s third lantern four pixels right left it unlit at
  boundary 124. Two additional right inputs won at 126. All 23 native
  tests selected by `-k demo.` passed per build. The 125 stock and 127 edited native states
  and RGBA frames matched Wasm. Browser downloads matched the respective
  recordings. The default HTML matched the shipped page. A custom output
  filename omitted the 54-byte generated-file comment. Its gameplay and
  saved files still matched.
  Firefly's wider opening moved the neutral loss from thorn 4 at 144
  to thorn 6 at 279. All 145 original and 280 edited RGBA boundaries
  matched native, Wasm and Chrome. Both recordings survived saving and
  reopening. The edited course refused the old assist without changing
  its last state. The original passed 89 guarded release tests. Only the
  added test ran after the course edit.
  The [minimum runtime check](stability.md#minimum-linux-runtime) used
  glibc 2.34 and SDL 2.0.18. With each archive hash above, run
  `bash release/test_minimum.sh --candidate SHA256 ROOT DOWNLOADS`,
  adding `--2d` before `--candidate` for 2D. All ten 2D and eleven full
  programs and both edits per profile passed.
- **G6 stays open.** See the measurements below.
- **G7 stays open for public verification.** The isolated 47-package 2D
  workspace passed all 807 tests in development, release and guarded
  release. The five 2D scaffold cases passed and the excluded compatibility
  launcher passed separately. The independent 2D download test passed,
  including the intended corruption failures. Both profiles passed the
  package, migration and replay checks. No candidate was published.

## Rebuild the two browser games

Follow the [game edits](stability.md#repeat-the-two-edits), replacing the
old Node page builders with the current commands below. Run each block
inside its own generated project both before and after the edit. Keep the
initial recording. Use the checked-in parity scripts with Node 24.

```sh
set -e
mkdir -p target
BLOOD_WASM_LD=$(command -v wasm-ld) blood build moteweb --target wasm32-unknown-unknown --emit cdylib --release -o target/mote.wasm
blood run webexport.main -- mote
node web/parity.mjs
```

For Mote, copy `target/mote.html` before rebuilding to preserve every
byte. Also run `node web/parity.mjs original.mote` on the edited build.

```sh
set -e
mkdir -p target
BLOOD_WASM_LD=$(command -v wasm-ld) blood build firefly_web --target wasm32-unknown-unknown --emit cdylib --release -o target/firefly.wasm
blood run webexport.main -- firefly
```

For Firefly, use the neutral comparison in the linked procedure with
the recording for that course. For the additional Chrome check, load the
same recording offline. Pause and press Home on the timeline. Read the
384 × 216 canvas with `getImageData` and compare the SHA-256 of its RGBA
bytes with the decoded native PNG at that boundary. Press ArrowRight
once per tick. Check both endpoints. Replay, save, then reopen the
download in a fresh page. Chrome omitted the terminal newline in the
native JSON. The content and decoded observations matched.

## Firefly timing on dummy devices

Use the [device commands](../release/README.md#check-the-firefly-device-reports)
with the two dummy environment variables above only to reproduce this
measurement. The release player's SHA-256 was
`083c2edd761e28f9c83a8ebfa151db2b03a74334fec27f239beba8cdc7b83f2c`
and `climb.json` was
`bd747ffeed8166f21e65eabcaf3fe937741ed44896525c50c8ba320610565b95`.
The 384 × 216 game used the software renderer at 768 × 432 in a window
of the same size. The virtual display reported 1024 × 768 at 60 Hz,
focus at the start and end of each flight and no redraw requests. There was no physical GPU,
display, keyboard or audio device under test.

Each protocol warmed up for one full flight and measured three. Every
measured flight matched all 1,201 reference boundaries, made 1,200 ticks
and reported zero dropped ticks, audio overflows, heap allocations, heap
bytes and buffer copies. These counters cover the simulation thread during
measurement. Driver and audio thread allocations were unmeasured.

Paced work spans input, simulation, drawing, sound submission and return
from presentation, excluding pacing sleeps. Each row has 1,200 samples,
one tick per presentation. Times are in ms. The p99 uses nearest rank.

| Flight | Median | p99 | Maximum | Peak boundary | Over 16.67 ms | Missed deadlines |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1.131530 | 3.740970 | 7.690692 | 458 | 0 | 0 |
| 2 | 1.011309 | 1.863285 | 3.885972 | 284 | 0 | 0 |
| 3 | 1.221802 | 4.398952 | 24.152429 | 537 | 1 | 1 |

The 1,199 intervals between returns include waiting. These counts measure
cadence separately from missed deadlines.

| Flight | Median ms | p99 ms | Maximum ms | Peak boundary | Over budget |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 16.663311 | 19.328977 | 23.278969 | 458 | 571 |
| 2 | 16.665011 | 17.940281 | 30.475605 | 536 | 566 |
| 3 | 16.667683 | 19.382402 | 41.613653 | 537 | 587 |

Normal mode reports batching. It does not report work times or deadline
counts. No presentation carried more than two ticks.

| Flight | Presentations | Zero ticks | One tick | Two ticks |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1,201 | 1 | 1,200 | 0 |
| 2 | 1,200 | 1 | 1,198 | 1 |
| 3 | 1,201 | 1 | 1,200 | 0 |

Both independent report readers refused the dummy driver. Repeat both
protocols on a named physical Linux system, then test keyboard input,
focus loss, resize, actual presentation and sound, and offline Chrome
on that system. Verify the public downloads against the exact tested
bytes before promotion.
