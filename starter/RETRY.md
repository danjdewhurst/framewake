# Try a movement rule offline

Use Python 3.9 or later on Linux or macOS. Building trials also requires
Blood 0.0.25 and Clang.
Only run projects and rules you trust. They compile to native code and run
with your permissions. The temporary workspace is not a sandbox.

From a generated Firefly project, run

```sh
python3 retry.py assist.blood.example
```

From the Framewake checkout, run

```sh
python3 starter/retry.py starter/assist.blood.example
```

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
python3 retry.py --flight target/first.json --fork 90 game/rule.blood assist.blood.example
```

Each build uses a fresh copy of the same six headless packages. Only
`game/rule.blood` changes. The baseline build supplies a rule that returns
normal motion so an unfinished local rule cannot break that build.
The baseline uses ordinary gameplay throughout. The candidate uses
`retry_motion` from the fork onwards. The launcher keeps the recording bytes and
validated baseline in memory and prints the baseline before running
candidates. By default it writes no result files. A failed candidate leaves
the other trials available. Any failure gives a nonzero exit status.

The comparison checks the initial firefly and every pre-fork trace. It
counts each differing boundary once across all shared tick reports,
including inputs, firefly boxes, requested and resolved movement, score,
status and ordered events. An early loss leaves unmatched baseline
boundaries. Equal traces say nothing about hidden state or future inputs.

Recordings and rules are limited to 65,536 bytes each. The source snapshot
allows 256 files, 1 MiB each and 4 MiB total. Each build has 180 seconds.
Each replay has 10 seconds. Both have a 4 MiB output limit.

To inspect a native report directly, build the headless tool and run
`target/headless --baseline target/straight.json 137`. The corresponding
`--retry` command runs the rule compiled into that binary. Both return
the original flight, fork, actual end and a complete array of tick reports.

To check the launcher without a compiler, run `python3 -B retry_tests.py`.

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
