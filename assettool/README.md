# Browse and reimport project assets

Use the command line to import files and save settings. Preview the result
in the generated browser. Both work offline. Games still load their
[ordinary packs](../docs/assets.md) without running the tool.

## Start with two games

Run from the root of a trusted Framewake checkout on Linux with Blood
0.0.25 and Clang. Use a filesystem with symbolic links and atomic rename.
Give each independent project a different nonzero ID.

```sh
set -e
export BLOOD_OFFLINE=1
work=$(mktemp -d)
tool="$work/assettool"
post="$work/post"
tide="$work/tide"
blood build assettool.main --release -o "$tool"
"$tool" init windpost 903 "$post"
"$tool" init tidewatch 701 "$tide"
"$tool" sync "$post"
"$tool" sync "$tide"
printf '%s\n' "$post/current/index.html" "$tide/current/index.html"
```

Open a printed file directly in your browser. Choose **Images** and
toggle **1:1** to check pixels. Choose **Audio**, select a clip and press
**Play**. Search by path, ID, source, credit, licence or pack.
**Used by** lists dependent packs and slots. **Save PNG** and **Save WAV**
give you the processed media.

![After · Tidewatch sheet, import settings, identity and credits](../docs/assets-browser-after.png)

## Try a quieter jump

Keep the shell variables above. Place a new file in `sources/`.
Register it under a new ID with gain, source, licence and attribution.

```sh
mkdir "$post/sources/foley"
cp "$post/sources/jump.wav" "$post/sources/foley/hop.wav"
"$tool" import "$post" 7 foley/hop.wav 40 "Framewake · Windpost jump" MIT "Copyright (c) 2026 Daniel Dewhurst"
"$tool" sync "$post"
```

Reload the page. Select `foley/hop.wav`. Its gain is 40% and no pack
uses it yet. Use `set-pack` to create a second pack or replace the
inputs of an existing pack. Start with the sheet ID. List effect IDs in
[Windpost order](../docs/assets.md#windpost) or
[Tidewatch order](../logbook/README.md#tidewatch-assets).
The order of `files` does not assign slots.

```sh
"$tool" set-pack "$post" quiet 1 7 3 4 5 6
"$tool" sync "$post"
"$tool" set "$post" 7 65
"$tool" status "$post"
"$tool" sync "$post"
"$tool" status "$post"
```

The first status names the changed setting. It lists `quiet.wpap` under
`rebuild` and `windpost.wpap` under `reuse`. The second reports
`current`. To undo, set ID 7 back to 40 and sync again.

## Move a file and watch for changes

```sh
mv "$post/sources/foley/hop.wav" "$post/sources/foley/leap.wav"
"$tool" relink "$post" 7 foley/leap.wav
"$tool" sync "$post"
"$tool" watch "$post" 60
```

`relink` updates the path while retaining the ID, provenance and settings.
For a batch move, edit all the paths together in `project.json`.
The watcher checks immediately and waits one second between checks.
Choose 1 to 86,400 checks. While it runs, save a new sound at the same
path. Reload `current/index.html` after the next successful import.

Each scan prints its plan as JSON **before** publishing. `status` makes
no changes. Check the exit code of `sync` or `export` before using the
result. Missing or invalid files produce an error on stderr. The watcher
retries on the next pass and exits with the last pass's status. It checks
bytes even if a timestamp is unchanged.

Keep `project.json` and `sources/` in version control. Two people can
[merge their versions](../docs/merging.md#sounds-and-pictures). The tool stages
a complete build in a private directory under the project. It rechecks
the manifest and sources before switching the relative `current` link.
A failed import or write leaves the previous build available.
Use one publisher per project. There is no locking or power-loss guarantee.
Each watcher keeps its last two complete builds and leaves earlier
sessions alone. It skips cleanup if it cannot verify the directory identity
and the bytes of every file. It moves the candidate aside, checks it
again and removes only named products. Extra files are preserved. A separate
`sync` retains prior builds. When clearing old `.assets.*` directories,
keep the one named by `readlink "$post/current"`.

<img src="../docs/assets-audio-after.png" width="320" alt="After · Windpost fall waveform and credits on a narrow screen">

## Export packs and notices

```sh
"$tool" export "$post" "$work/delivery"
"$tool" export "$tide" "$work/harbour"
blood build post.main --release -o "$work/post-cli"
blood build logbook.main --release -o "$work/logbook"
"$work/post-cli" check-assets "$work/delivery/windpost.wpap"
"$work/logbook" check-assets "$work/harbour/tidewatch.twap"
```

`export` validates the current sources and writes the packs,
`index.json` and `NOTICES.txt` to a **new** directory. Choose a UTF-8
path outside `current` and the managed build directories. The command
resolves symbolic links and checks the destination’s directory identities.
Check the credits for every project entry, including
spares. Add the full terms in `licences` before importing a file under
a different licence. Keep the notices with the packs. WPAP and TWAP
carry only pixels and samples.

The local page embeds all previews and packs, including unused previews.
**Save pack** downloads the version shown, even after a new import.
Use **Notices → Save text** to get its credits. The source directory
and browser stay out of exports.

## File and identity rules

- Use [compatible PNG and WAV inputs](../docs/assets.md#limits), up to
  1 MiB each. PNG opacity is 0–100%. It scales straight alpha to the
  nearest byte. WAV gain is 0–200%. It rounds toward zero and clips to
  the signed 16-bit range. Both default to 100% in a new project.
- Use schema 1, up to 128 KiB, 1–32 files, 1–8 packs and 1–16 licences.
  Supply a source, attribution and licence name of up to 512 bytes each.
  Each licence needs its text, up to 32 KiB.
- Use relative paths under `sources/`. Use ASCII letters, digits, spaces,
  dots, hyphens and underscores. Use up to eight components of 80 bytes
  each and 240 bytes overall. Avoid leading and trailing spaces or dots.
  Pack names are single components. Symbolic links, duplicate file
  identities, case collisions and repeated inputs within a pack fail.
- Use stable nonzero unsigned 64-bit IDs. Never give a retired ID to
  a different asset. Each entry has an `inspection.Asset` key with
  `project`, `id` and `revision`. The revision comes from the source byte
  digest, import settings and importer version. Paths and credits do
  not affect it. Restoring the same bytes and settings restores the
  revision. A PNG comment edit can change the revision while leaving
  packed pixels identical.
- The index records the full BLAKE3 source digest, metadata, reverse
  `used_by` list and each pack's ordered input keys. Reuse requires
  matching decoded pixels and samples. A stale index cannot validate a pack.

## Use the library in another host

The [assetindex package](../assetindex/catalog.blood) needs no host
capabilities. Decode a [Project](../assetindex/project.blood) with
`Project.decode(bytes)`. Pass a trusted game layout to
`Catalog.new(move layout, move project)`. Read the validated IDs and
paths from `catalog.project().files`. Keep them separately while you
call `catalog.add(id, bytes)` for each bounded source.

Use `catalog.index()` after all imports. `index.resolve(key)` rejects
missing, stale and foreign references. `catalog.preview(key)` returns a
processed PNG or WAV. `catalog.pack(name, previous)` returns bytes and
a reuse flag. Pass `[]` for a fresh build. Keep the live pack until
all candidates succeed. See the [two adapters](games.blood) and
[custom layout test](../assetindex/catalog_tests.blood).

## Verify

Use Python 3.10 or newer for the filesystem comparison. The last command
also needs Playwright and Chrome. It runs headless with the sandbox enabled
and the network offline.

```sh
blood check assetindex assettool
blood lint assetindex assettool
blood test assetindex assettool --engine native
blood test assetindex assettool --engine native --release --guard
python3 -IB assettool/verify.py "$tool" "$work/post-cli" "$work/logbook"
python3 -IB assettool/play_test.py "$tool"
```
