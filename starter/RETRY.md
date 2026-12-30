# Try a movement rule offline

Use Blood 0.0.25 and Clang on Linux or macOS. Only run projects and
rules you trust. They compile to native code and run with your permissions.

## Save a trial using the compiled rule

In a generated Firefly project, edit `game/rule.blood`. Keep the
`retry_motion` signature. To try the assist, copy the function body
from `assist.blood.example` into a fresh project. Leave the ordinary
movement code alone. Build once after each edit.

```sh
mkdir -p target
blood build headless.main --release -o target/headless
target/headless --straight > target/straight.json
target/headless --record-retry target/straight.json 137 target/trial.json &&
    target/headless --show target/trial.json
```

The binary needs no compiler or Python to save another trial. Replace
`target/straight.json` in the last command with any regular flight file
up to 65,536 bytes with exactly the `firefly` and `inputs` fields.
The final path component must not be a symbolic link.
The fork must name an input tick. The stock rule gives equal runs.
The assist first changes the height at boundary 138 and avoids the thorn.

Use a new output name for each attempt. The command validates the entire
flight, resumes a checkpoint and applies the compiled rule from the fork.
It records every baseline tick even if the candidate loses early. Invalid
motion or an incomplete replay produces no file. A successful save writes
one private file in the destination directory and prints nothing. It
requires hard links within that directory. A name already in use, including
a symbolic link, stays untouched. Remove the new file to discard the trial.
To revert the rule, restore your original function and rebuild.

## Try one rule without editing your project

On Linux, run this from a generated project with a new output name.

```sh
mkdir -p target
blood run retry.blood -- --save target/trial.json assist.blood.example
```

From the Framewake checkout, use `starter/retry.blood` and
`starter/assist.blood.example`. To choose the flight and the first tick
that can use your rule, run these commands from a generated project.

```sh
blood run headless.main --release -- --straight > target/straight.json
blood run retry.blood -- --save target/earlier.json \
    --flight target/straight.json --fork 90 assist.blood.example
```

The launcher builds the candidate once in a private directory beside
the new file. The directory must allow executables and hard links.
The same binary runs ordinary motion for the original and uses
`retry_motion` from the fork for the candidate. Keep other game code
unchanged while the command runs. The build uses only local packages.
The rule and flight must each be regular files up to 65,536 bytes.
Use `./` before a name that starts with a dash. The default flight
expects 144 neutral inputs. If you change the course, use `--flight`
with a recording from that course.

The launcher checks the report before it saves the file. A failed
build or rejected run leaves no trial. After a successful
save, the launcher prints `Saved` and the filename on standard error.
It then prints the comparison on standard output. A failure at this last
step leaves the saved file in place. Use the [inspection command](#save-and-inspect-one-comparison)
to read it again. Delete the trial to discard the experiment.

## Compare several rules without editing your project

On Linux, run this in a generated project. The first rule keeps the
original movement. The second tries the assist. Use trusted rules only.
Each rule runs with your permissions.

```sh
blood run retry.blood -- game/rule.blood assist.blood.example
```

From the Framewake checkout, prefix the launcher and both rules with
`starter/`. The launcher needs a temporary directory that permits
executables and hard links. It does not change the project or keep
any trial files.

On macOS, or for an independent comparison on Linux, use Python 3.9 or
later. Replace `blood run retry.blood --` with `python3 retry.py`.

The default flight has 144 neutral inputs. The original rule runs through
tick 136. The example starts assisting at tick 137. Look for the first
change at boundary 138. At boundary 144 the original has lost and the
assisted firefly is still playing. The recording ends there.

For your own experiment, use a copy of `game/rule.blood` outside the game
package. Keep its namespace and function signature. Pass one or more
candidate files. The fork is the first recorded tick that can use the new
rule. It must be less than the number of inputs.

The rule receives the firefly before the tick, the original buttons and
the normal vertical movement. Return `-2` to rise, `0` to hold level or
`2` to descend. The game rejects another speed or a move past the top or
bottom before taking the step. The runner keeps the original buttons.
Both runs use the same contact, pickup and loss code.

To try the baseline and the example rule on an existing recording, run

```sh
blood run retry.blood -- --flight target/first.json --fork 90 game/rule.blood assist.blood.example
```

Each build uses a fresh copy of the same six headless packages. Only
`game/rule.blood` changes. The baseline build supplies a rule that returns
normal motion so an unfinished local rule cannot break that build.
The baseline uses ordinary gameplay throughout. The candidate uses
`retry_motion` from the fork onwards. The launcher reads the flight once and prints
the baseline before running candidates. The Blood launcher checks each
recorded baseline against the original trace and replays each trial
with the baseline executable. If a candidate fails, the launcher reports
the rule on standard error and continues. Any failure gives a nonzero
exit status. A failed baseline stops the whole batch.

The comparison checks the initial firefly and every pre-fork trace. It
counts each differing boundary once across all shared tick reports,
including inputs, firefly boxes, requested and resolved movement, score,
status and ordered events. An early loss leaves unmatched baseline
boundaries. Equal traces say nothing about hidden state or future inputs.

Recordings and rules are limited to 65,536 bytes each. The source snapshot
allows 256 files, 1 MiB each and 4 MiB total. Each build has 180 seconds.
Each replay has 10 seconds. Each command can print up to 4 MiB. A private
comparison file can contain up to 8 MiB.

To inspect a native report directly, build the headless tool and run
`target/headless --baseline target/straight.json 137`. The corresponding
`--retry` command runs the rule compiled into that binary. Both return
the original flight, fork, actual end and a complete array of tick reports.

To check the Python launcher without a compiler, run `python3 -B retry_tests.py`.

## Save and inspect one comparison

Choose a new file in an existing directory. From the project directory run

```sh
mkdir -p target
python3 retry.py --save target/trial.json assist.blood.example &&
    python3 retry.py --show target/trial.json
```

Use exactly one rule with `--save`. You can also set `--flight` and `--fork`.
The runner validates both runs, writes and syncs a temporary file in the
destination directory, then publishes it with a hard link. The filesystem
must support hard links. An existing name, including a dangling symlink,
causes an error and stays untouched. Check the exit status before using
the result. An earlier file at that name still describes the earlier run.

Use `python3 retry.py --show FILE` alone for a check that needs only Python,
this script and the saved file.
It validates both traces and recomputes the comparison before printing
the summary. The label `Candidate` replaces the rule path. This checks
internal consistency, including continuous positions, legal vertical
motion, event pairs, scores and terminal outcomes. It does not replay the
course or check whether each contact was possible. It cannot authenticate
the file or prove that a particular rule produced the traces.

To verify the contacts against the course in a generated project, run

```sh
blood run headless.main --release -- --show target/trial.json
```

With the Linux download, use `./firefly --show FILE` without a compiler.
Use a regular file. The command refuses a symbolic link in the final
path component. It replays the baseline and the shared prefix with the
original buttons. From the fork it applies the saved vertical moves to
the trial while retaining those buttons. It checks every tick against
the compiled course, including any baseline ticks after the trial ends.
It prints a summary only when both complete traces and their comparison
match. It runs no candidate rule. A match cannot identify the rule
that made the file.

You can also [open the comparison in Firefly](README.md#compare-a-rule-in-the-browser).
The browser runs the original buttons in one WebAssembly instance.
In a second it follows the same buttons up to the fork, then uses each
recorded vertical move to drive the game. It restores the original button
labels and checks both reports for every recorded tick. It also checks
the end boundaries and recomputes the differences. This verifies that
the traces are possible under the bundled course. No Blood source is
loaded from the file.

### Evidence version 1

The file is one UTF-8 JSON object of at most 8 MiB. It contains only
these fields. Object key order has no meaning.

- `evidence` and `course` are both the integer 1.
- `flight` contains `firefly` (integer 1) and `inputs` (the complete
  string of 1 to 1,200 buttons, one of `.`, `U`, `D` or `B` per tick).
- `fork` is the zero-based first tick eligible for the candidate rule.
- `baseline` and `candidate` are arrays of the native retry version 1
  tick objects. Array index `i` holds tick `i` ending at boundary `i + 1`.
  Each array length is its end boundary. The baseline covers every input.
  The candidate can end early on a loss.
- `comparison` contains `differing` (count of unequal shared boundaries)
  and `unmatched` (number of baseline boundaries after the candidate end).
  `first` and `last` are the first and last differing shared boundaries.
  `field` is the first differing path at `first`, in native trace field
  order, for example `after.position.y` or `events[0].target.index`.
  Arrays compare shared elements before their length. `left` and `right`
  are the baseline and candidate values at that path. When all shared
  boundaries match, `first`, `last`, `field`, `left` and `right` are null.
