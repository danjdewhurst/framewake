# Player saves

Try the two-scene lighthouse example on [desktop](cli/README.md) or in
[offline Chrome](web/README.md) from a source checkout. The first step
collects a key and three measures of oil at the quay. The second spends
the key and one measure to light the tower beacon. Loading resumes at the
saved checkpoint. It needs no input history, engine snapshot or replay.
Keep controls, language and audio preferences in separate host storage so
changing slots leaves them alone.

## Use the slot protocol in another game

Give the game its own save directory or browser key prefix. Use one
writer per slot. Read both banks before changing either. Pass empty bytes
for a missing bank and one invalid byte for a present but empty or oversized
bank. Stop on an I/O error. Each bank holds at most 128 bytes.
Keep that limit fixed for this format. Larger formats need a separate
directory or key prefix so older builds cannot replace them as damaged.

- On load, call `saves.select(a, b, accepts)`. Supply a pure validator that
  decodes the game payload and checks the resulting world. Decode the
  selected bank's bytes from offset 12 up to the final four bytes. Publish
  the candidate only after every check succeeds. Keep the current world
  if either step fails.
- On save, call `saves.prepare(a, b, payload, accepts)` with the same
  validator. Write the returned bytes to the indicated bank only. Report
  success after storage succeeds. The first write targets bank 0.
- The [lighthouse rules](game.blood) show how to keep migrations in the
  game. Replace these rules and the host's calls to them for your project.

## Format and migration

A bank contains ASCII `FWPS`, a nonzero little-endian u64 generation,
1–112 game bytes and a little-endian CRC32 of all preceding bytes.
CRC32 detects accidental damage. Validate fields even when it matches.

The sample writes ASCII `LAMP` followed by seven single bytes in order.
Schema 2 and content revision 3 identify the current layout. Scene 1
allows checkpoints 0 and 1. Scene 2 allows checkpoint 2. The remaining
fields are keys (0–4), oil (0–12) and beacon state (0 or 1).

The synthetic schema 1 fixture uses content revision 1, scene IDs 10
and 20, half measures of oil and no beacon field. Migration maps the
scenes to 1 and 2, halves the oil count and sets the beacon for scene 2.
An odd count fails because conversion would lose progress. Loading never
rewrites a file. The next successful save writes the current format to
the other bank.

## Recover a slot

Load selects the highest usable generation. The `recovered` flag means
the other bank exists but failed validation. It may have held newer progress. After an interrupted write,
try loading again. Back up both banks before saving again. The next save
can replace a damaged bank. If a bank has a valid checksum and generation
but fails game validation, saving stops to preserve that version. Try
the game build that wrote it or continue in a fresh slot. Equal usable
generations are ambiguous. If neither copy loads or there is a tie,
restore a known good backup or start a new slot. Two banks cannot recover
a deleted directory or cleared browser storage.

A missing bank looks like an unused bank. If a file or key is deleted,
loading may silently resume at an earlier checkpoint. Copy both banks
together with the game closed.

Run the shared, desktop and bridge tests from the repository root.

```sh
blood test saves savegame saveweb --engine native
blood test saves savegame saveweb --engine native --release
```
