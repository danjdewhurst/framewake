# Save the lighthouse game on desktop

With Blood 0.0.25, run this example from the repository root. It creates a
temporary slot and removes the files on exit.

```sh
bash .agents/with-scratch.sh bash -e <<'SH'
blood build savegame.main --release -o "$TMPDIR/savegame"
"$TMPDIR/savegame" new "$TMPDIR" trip
"$TMPDIR/savegame" play "$TMPDIR" trip
"$TMPDIR/savegame" play "$TMPDIR" trip
"$TMPDIR/savegame" load "$TMPDIR" trip
SH
```

For persistent progress, use `blood run savegame.main -- play DIR trip` with
an existing private directory. Use `new` once before the first `play`.
Use a lowercase ASCII letter followed by up to 31 lowercase letters,
digits, underscores or hyphens. Run one writer per slot at a time.

Each command prints the checkpoint. `new` creates checkpoint 0 only if
both files are absent. Each `play` loads the newest usable progress,
plays one step and saves. `load` only reads. The example prints 0, 1, 2, 2.

Blood's `Fs.write` flushes a temporary file, renames it over the selected
bank and syncs the directory. After an interruption, run `load` again.
If the newest bank was truncated or damaged, the previous checkpoint
can still load. If one file is unusable, `load` warns and `play` stops.
Copy both files (`trip.a` and `trip.b`) before running `recover DIR trip`.
This writes the usable checkpoint to the damaged bank without advancing.
It refuses to overwrite a checksummed incompatible save. Try the game
version that wrote that file. A storage error, such as a directory
in place of a file, stops the command. Fix the storage error before
retrying. If neither bank is usable, restore a backup or use a new slot.

To continue from the usable copy without changing either original file,
copy each bank into a separate empty directory under its original name.
Run `load` in each directory. Check the checkpoint in the directory that
loads successfully. Use `play` there to continue from that copy. Keep the
original pair for the version that wrote the incompatible bank.
