# Keep a reported failure as a test

Open [the example report](suite-report.json) in [Studio](../studio/PROJECTS.md#open-a-regression-report).
Use **Open** in the editor or in **Game projects**. Choose the local JSON
file. Studio needs no server or source tree. A report contains the inputs,
scene settings and failed assertion for each first difference.

| Failed case | Tick to inspect | Result |
| --- | --- | --- |
| `lantern.fwcase` | 71 | At 72 the spirit reaches X 164. Original reached 168. |
| `missed-jump.fwcase` | 29 | At 30 the courier has no Jump event. Evidence ends at 39. |
| `pier.fwcase` | 27 | The courier's Y first differs at 28. The runs agree again after 50. |

Choose **Failed case** to switch between failures. Use **Boundary** to see
the result and **Tick** to return to the input. Choose **Explain tick** to
see the decision in the replay. At boundary zero there is no previous tick.
Studio requires one observed build, schema and content revision per game.
It checks the report totals, selected fields and events, and coverage
counts before displaying a result. It replays each selected difference
with its embedded game before opening a new session. The report alone
cannot replay passing cases. An incompatible or fixed build can refuse
a stale report. Keep work saved before reloading. Studio holds eight imported
sessions, including the distinct failures you open.

## Save the cases

Run from the checkout root with Blood 0.0.25 and Clang. Use one shell
and a fresh output directory. The following example recreates the report
from the [Mote and Crossing experiments](authoring.md#investigate-a-studio-game-project).
You can also use a recording or trial saved in Studio.

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
printf '%s\n' "$out"
mkdir "$out/cases"
blood build wake.main --release -o "$out/wake"
"$out/wake" studio record mote "$out/pond.fwrn"
"$out/wake" studio record crossing "$out/harbour.fwrn"
cat > "$out/turn.json" <<'JSON'
{"version":1,"target":{"game":1,"build":1,"schema":2,"content":1},"boundary":71,
 "change":{"Input":{"mask":1}}}
JSON
cat > "$out/fall.json" <<'JSON'
{"version":1,"target":{"game":2,"build":1,"schema":2,"content":1},"boundary":29,
 "change":{"Fields":{"rows":[{"entity":{"birth_run":1,"serial":1},"field":11,"value":{"U32":{"0":0}}}]}}}
JSON
cat > "$out/pier.json" <<'JSON'
{"version":1,"target":{"game":2,"build":1,"schema":2,"content":1},"boundary":28,
 "change":{"Fields":{"rows":[{"entity":{"birth_run":1,"serial":21},"field":3,"value":{"I32":{"0":138}}}]}}}
JSON
"$out/wake" studio edit "$out/pond.fwrn" "$out/turn.json" "$out/turn.fwtrial"
"$out/wake" studio edit "$out/harbour.fwrn" "$out/fall.json" "$out/fall.fwtrial"
"$out/wake" studio edit "$out/harbour.fwrn" "$out/pier.json" "$out/pier.fwtrial"
printf '%s\n' '{"version":1,"first":29,"through":341,"fields":[],"events":true}' > "$out/jumps.json"
printf '%s\n' '{"version":1,"first":40,"through":341,"fields":[],"events":true}' > "$out/tail.json"
"$out/wake" suite save "$out/pond.fwrn" "$out/cases/pond.fwcase"
"$out/wake" suite save "$out/turn.fwtrial" "$out/cases/lantern.fwcase"
"$out/wake" suite save "$out/pier.fwtrial" "$out/cases/pier.fwcase"
"$out/wake" suite save "$out/fall.fwtrial" "$out/cases/missed-jump.fwcase" "$out/jumps.json"
"$out/wake" suite save "$out/fall.fwtrial" "$out/cases/tail.fwcase" "$out/tail.json"
```

A standalone `.fwrn` pins its current behaviour. Save it with the build
that can still validate the recording. For a `.fwtrial`, **Original**
provides the expected observations. **Trial** supplies the scene and
inputs to replay, even when the bookmark selects Original. Staged buttons
do not count. Use a pair when you already have the expected and failing
runs. Saving always requires a new filename. Review changes to expectations
like any other test change.

The optional final argument names a JSON file. By default, the case checks
all recorded dynamic fields and ordered game events from spawn through the
last observed boundary of Original. Set `first` and `through` to an inclusive
interval inside that run. Select at least one field or events. Use
`wake studio inspect FILE` for entity and field IDs. For example, this
checks Lantern 2's light for five boundaries and ignores the event stream.

```json
{"version":1,"first":70,"through":74,"fields":[{"entity":{"birth_run":1,"serial":12},"field":3}],"events":false}
```

## Run offline and keep the failing step

```sh
status=0
"$out/wake" suite run "$out/cases" "$out/native" > "$out/stdout.json" || status=$?
test "$status" -eq 1
cmp "$out/native/report.json" "$out/stdout.json"
cmp "$out/native/report.json" docs/suite-report.json
status=0
"$out/wake" suite run "$out/native" "$out/repeated" || status=$?
test "$status" -eq 1
```

The example deliberately exits 1. One case passes, three fail and one
has missing evidence. `cases` lists every `.fwcase` in bytewise filename
order. The runner checks every requested boundary. For each selected
domain, `same`, `changed` and `unknown` count boundaries. `first` and
`last` mark changes. One changed field makes that whole boundary differ.
When several changes coincide, the first field in selection order takes
precedence over the event list. An observed empty list means silence.

- **Pass (0)** requires complete agreement in every case.
- **Failure (1)** means at least one observed difference. A failure can
  also have missing evidence. The missed jump differs at 30. Its remaining
  302 event observations from 40 through 341 are unknown.
- **Missing (2)** means there was no observed difference and some evidence
  was unavailable. The tail-only case never observes a shared boundary.
  A damaged case, changed or truncated input, changed level data or an
  incompatible game, build or schema also blocks a pass. Check `reason`.
  Command errors, including an empty suite, also exit 2.

Both runners require a new report directory. They write `report.json`
last. Each `failure-N.fwcase` uses the one-based position in the report.
It contains the scene, inputs through the failing step and one expected
field or event list at that boundary. Run the output directory to replay
only those failures. You can also open a single failing case in Studio.
The report embeds the same cases under `repro`. Keep the full suite for
later changes and the original recordings for longer runs and saved bookmarks.

## Compare native and Wasm

Build [Studio](../studio/README.md#build) with LLVM's `wasm-ld`.
Node runs the embedded Blood project module from the offline page.

```sh
mkdir -p target
export BLOOD_WASM_LD="$(command -v wasm-ld)"
blood build studio --target wasm32-unknown-unknown --emit cdylib --release -o target/studio.wasm
blood run webexport.main -- studio
status=0
node tools/suite.mjs "$out/cases" "$out/wasm" target/framewake.html || status=$?
test "$status" -eq 1
diff -r "$out/native" "$out/wasm"
```

For a [project of your own](../scaffold/sled/README.md), use its `wake`
and pass its game module, for example `target/sled.wasm`, in place of
`target/framewake.html`. Open the module in Studio before the report.

[The native and Wasm test](../tools/suite_test.mjs) compares both output
directories and the checked-in example. [The changed-build test](../tools/suite_builds.py)
temporarily changes Mote for one boundary and moves a Crossing pier in a
private copy. It also checks a changed game ID and build number.
[The browser test](../studio/suite_test.py) requires Python
Playwright and installed Chrome. It runs the same cases with networking off.

```sh
node tools/suite_test.mjs "$out/wake"
python3 -IB tools/suite_builds.py "$out/wake"
python3 -IB studio/suite_test.py --wake "$out/wake"
```

## What the case preserves

[Version 1](../studio/projects/case.blood) stores the recording's initial
checkpoint, including unused input after a terminal step, and selected
observations in compact JSON. `expected[0]` corresponds to `observe.first`.
Values follow the selected field order. Events exclude initial entity births.
Keep the generated encoding. The reader rejects changed key order,
duplicate keys and extra data in case files. Studio also reads reports
whose JSON keys were reordered by a build tool. Each case uses the fixed roster of its game.
The [runner](../studio/projects/suite.blood) checks the content version
and a CRC32 of built-in simulation level data and recorded settings.
A separate length and CRC32 check the input. In both saved and reduced
cases, `expected_crc` covers the compact JSON for `target`, `observe` and
`expected` in that order without separators. A damaged assertion counts
as missing evidence. These checks detect accidental changes. They do not
authenticate files or cover artwork and audio.
For an earlier case with a missing or obsolete `expected_crc`, save it again from the verified recording
or trial. Rerun the suite to regenerate the report.

Use one directory with 1–128 regular `.fwcase` files, each up to 512 KiB.
The runner skips other suffixes and counts unreadable cases as missing.
It does not follow case symlinks or descend into folders. Names must be
UTF-8 and at most 255 bytes. A recording can have 1,024 inputs. Observation
requests may use up to 64 KiB and 24 distinct dynamic fields.
The report limit is 4 MiB. Review case names, inputs and settings before
sharing a report.

## Studio captures

These synthetic captures show the same prefix at the producing tick.
Before, the recording was opened manually. After, Studio opened the
first difference from the example report.

| Session | Before | After |
| --- | --- | --- |
| Mote at 71, 1440 × 900 | [Before](suite-mote-desktop-before.png) | [After](suite-mote-desktop-after.png) |
| Crossing at 29, 390 × 844 | [Before](suite-crossing-phone-before.png) | [After](suite-crossing-phone-after.png) |
