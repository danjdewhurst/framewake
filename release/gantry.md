# Gantry · Why did the jump fail?

This is an experimental Framewake terminal tool for Linux x86-64.
Run it offline from this directory. It targets glibc 2.34 or later.
You need no compiler, display or graphics driver.

## Find the missed press

Run `./yardcli` for a summary. Then compare a moving lift with a lift
held still at boundary 12.

```sh
./yardcli --compare fall.gtry held.gscn
./yardcli --inspect held.gscn 12
./yardcli --inspect held.gscn 13
```

The first collider difference is deck 1 at boundary 13. Its next
vertical movement changes from −300 to zero. The original course ends
in a fall at 91. The held lift delays the fall until 92.

Both attempts below use the held lift and the same 1,286 controls.
The second allows one more tick to jump after leaving the platform.

```sh
./yardcli --inspect held.gscn 37
./yardcli --inspect delivered.gscn 37
./yardcli --explain-observations held.gobs delivered.gscn
```

Input 36 produces boundary 37. The first attempt has run out of grace.
The courier buffers the press and falls. The retry has one tick left.
The press launches the courier, who collects five cells and powers the
exit at 1,286.

The trace shows `rules.grace` changing from 3 to 4 at boundary 1.
The courier's `grace` counter first changes from 3 to 4 at 33.
All colliders match through 92.
The remaining 1,194 boundaries have no matching observation from the
fall. Their comparison is unknown.

## Try your own rule

Use new paths. A shell redirect truncates an existing file before
the command starts. Leave the original files in place.

```sh
./yardcli --retry held.gscn 4 > retry.gscn
./yardcli --trace retry.gscn 32 37
./yardcli --compare-observations held.gobs retry.gscn
./yardcli --observe retry.gscn > retry.gobs
```

Choose 0 through 8 grace ticks. Delete the two retry files to discard
your trial. The included `win.gtry` is the four-tick retry on the
original moving lift.

## Keep results across builds

GTRY stores the controls and grace rule. GSCN also stores ordered edits.
Each supplied recording has a matching GOBS file with the observed
courier state, incoming step and colliders at every reached boundary.
Use `--observe` with the original executable before replacing it.
Use `--explain-observations` with the new executable and a recording
it accepts. The command prints the first changed field and both values
for each group that differs. An absent collider has the value `absent`.
Use `--compare-observations` for the shorter report.
The controls and ordered edits must match exactly. A
different grace rule is allowed. Use `--compare` to replay two different
recipes in the current build.

Keep the build revision with your results. These file formats are
experimental. A checksum detects accidental changes. It cannot prove
which code produced a recording.
