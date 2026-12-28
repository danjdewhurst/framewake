# Try a movement rule offline

Use Python 3.9 or later on Linux or macOS with Blood 0.0.25 and Clang.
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

```sh
python3 retry.py --flight target/first.json --fork 90 game/rule.blood assist.blood.example
```

Each build uses a fresh copy of the same six headless packages. Only
`game/rule.blood` changes. The launcher keeps the recording bytes and
validated baseline in memory and prints the baseline before running
candidates. It writes no result files. A failed candidate leaves the
other trials available. Any failure gives a nonzero exit status.

The comparison checks the initial firefly and every pre-fork trace. It
counts each differing boundary once across all shared tick reports,
including inputs, firefly boxes, requested and resolved movement, score,
status and ordered events. An early loss leaves unmatched baseline
boundaries. Equal traces say nothing about hidden state or future inputs.

Recordings and rules are limited to 65,536 bytes each. The source snapshot
allows 256 files, 1 MiB each and 4 MiB total. Each build has 180 seconds.
Each replay has 10 seconds. Both have a 4 MiB output limit.
