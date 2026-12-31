# Windpost

Deliver a letter across eight islands and collect six stamps. The recorded
courier falls off the first ledge. Try the same jump with one extra tile.

Use Blood 0.0.25 and Clang. Run all commands from this directory. The
engine sources are in `vendor/`. The project needs no Framewake checkout
or network connection.

## Compare two runs without a display

```sh
export BLOOD_OFFLINE=1
blood run post.main --release
```

Tick 46 moves the courier off the short ledge. Boundary 47 is the first
different pose. On the original map the jump at tick 51 comes too late.
The courier falls at boundary 60. With the extra tile the same recording
delivers all six stamps at boundary 583.

Build the command-line tool to try your own edits. Use separate output
files. The shell truncates an existing file before the command runs.
Discard the output of any failed command.

```sh
mkdir -p target
blood build post.main --release -o target/post
route=$(mktemp -d)
target/post generate 42 > "${route:?}/original.fwtm"
target/post demo > "${route:?}/demo.keys"
target/post paint "$route/original.fwtm" 9 10 1 > "${route:?}/trial.fwtm"
target/post compare "$route/original.fwtm" "$route/trial.fwtm" "$route/demo.keys"
target/post inspect "$route/trial.fwtm" 52 "$route/demo.keys"
```

This adds grass at cell (9, 10). Return to the original map to undo it.
The comparison covers only boundaries where both recordings have a pose.

## Change a rule and try the same jump

Keep the original map and recording. Bundle them as a route, then give
the courier five ticks of grace after walking off a ledge.

```sh
target/post route "$route/original.fwtm" "$route/demo.keys" > "${route:?}/fall.fwpr"
target/post tune "$route/fall.fwpr" grace 5 > "${route:?}/jump.fwpr"
target/post compare "$route/fall.fwpr" "$route/jump.fwpr"
target/post explain "$route/fall.fwpr" 51
target/post explain "$route/jump.fwpr" 51
target/post inspect "$route/jump.fwpr" 52
```

The grace counters differ at boundary 47. Read `support` and `jump`
in each tick report. One tick of grace remains in the trial at tick 51,
so the controller accepts the press. At boundary 52 the courier has
jumped. The same 583 inputs now deliver all six stamps. Use the
fall route again to undo the rule change. See `windpost/route.md` for
the other rules and the file format.

To find which controls reproduce an expired press after a walk-off, use
`post reduce-jump`. See **Isolate a missed jump** in `windpost/route.md`.
It writes a new route and keeps every input after the press expires. Retest the full route
after fixing the jump.

## Play on Linux

Use little-endian Linux x86-64 with libdl and SDL2 2.0.18 or later in
the 2.x series. SDL2 loads at runtime.

```sh
mkdir -p target
blood build postplay.main --release -o target/windpost-player
target/windpost-player
```

Move with the arrow keys and jump with Space. Press P to pause. Use
comma and period to step back and forward. Press T to retry from a
running pose. Press V to switch between attempts. Escape quits.

To play a repaired recording, use the map and buttons from the first
exercise in the same shell.

```sh
target/windpost-player --map "$route/trial.fwtm" --replay "$route/demo.keys" --at 52 --boxes
target/windpost-player --route "$route/jump.fwpr" --at 52 --boxes
```

## Build the offline browser workshop

Put LLVM's `wasm-ld` and Blood with its license files on PATH.

```sh
mkdir -p target
export BLOOD_WASM_LD="$(command -v wasm-ld)"
blood build postweb --target wasm32-unknown-unknown --emit cdylib --release -o target/windpost.wasm
blood run webexport.main -- windpost
```

Open `target/windpost.html` directly in a WebAssembly browser. Choose
**Trial**, then **Place grass** and **First difference**. Undo the tile.
In **Inputs**, choose **Move jump to 49** to try an earlier jump instead.
Choose **Swap inputs** to restore the buttons. In **Rules**, choose
**Set grace to 5**. Read the decision for tick 51, then select
**Original** to see why the same press failed.

Choose **Save → Route** to download the selected map, rules and full
recording together. Run `target/post explain FILE 51` on this file
or open it in the player with `target/windpost-player --route FILE`.
**Open → Route in Trial** keeps the original. **Route as Original and
Trial** replaces both sides and clears edit history.
Choose **Save → Offline workshop** to keep both runs in a separate HTML
file. Rebuilding replaces the generated page.

## Swap the art and sound

In the browser, choose **Open → Art & sound**. Preview **Dusk** and play
one effect. Try **Open PNG**, **Open WAV** or **Open pack**. Cancel to
discard the preview. **Apply to both** updates the sheet and effects at
the current boundary. It preserves both routes and the edit history.
**Save → Art & sound** exports the current pack. A saved workshop includes
the pack. A saved route does not.

After building `target/post` and the browser module, try another pack.
Keep the files from the earlier exercises. Dusk gives the courier a
plum cap and softens all five effects. Both routes keep the same inputs
and movement rules.

```sh
target/post pack dusk > "${route:?}/dusk.wpap"
target/post check-assets "$route/dusk.wpap"
target/post --assets "$route/dusk.wpap" frame "$route/jump.fwpr" 52 > "${route:?}/dusk.png"
blood run webexport.main -- windpost "$route/dusk.html" "$route/dusk.wpap"
```

Open `dusk.html` directly. To use the same pack on Linux, run
`target/windpost-player --assets "$route/dusk.wpap" --route "$route/jump.fwpr"`.
Omit the pack to return to the original look and sound.

To make your own pack, export the sheet and one sound. Edit either file
before the last two commands. Always redirect into a new file. A shell
can erase an existing file before the command runs.

```sh
target/post atlas "$route/dusk.wpap" > "${route:?}/sheet.png"
target/post effect "$route/dusk.wpap" jump > "${route:?}/jump.wav"
target/post set-atlas "$route/dusk.wpap" "$route/sheet.png" > "${route:?}/art.wpap"
target/post set-effect "$route/art.wpap" jump "$route/jump.wav" > "${route:?}/mine.wpap"
```

Keep the 240 × 24 sheet in ten 24 × 24 cells. Use a noninterlaced RGB8
or RGBA8 PNG without tRNS. Effects named `jump`, `stamp`, `fall`,
`delivery` and `tile` take mono 48 kHz PCM16 WAV files with a 16-byte
`fmt ` chunk and one data chunk of 1 to 24,960 samples. Limit each PNG
or WAV to 1 MiB.

For a Bloodsynth game export in `Game`, find the event IDs in
`Game/Manifest.json`. For example, map `leap` and `paper tap` to two
effects in a new pack.

```sh
target/post import-bloodsynth "$route/dusk.wpap" Game jump leap stamp "paper tap" > "${route:?}/game.wpap"
target/post check-assets "$route/game.wpap"
```

Use schema 1 mono emitters within the same WAV limits. The command checks
each selected file against its manifest digest. It writes the pack only
if all mappings succeed. Sounds start at the game tick, independent of
the original scene timing and motion. Use the previous pack to undo.

## Change the game

- Edit the islands in `windpost/game/islands.blood`.
- In `windpost/game/run.blood`, find `default_rules` and change `jump_speed`
  from 9 to 10. Rebuild `target/post`. Repeat the `inspect` command from
  the first exercise. At boundary 52 the courier is one pixel higher.
  Vertical velocity changes from −9 to −10. Restore 9 and rebuild to
  reproduce the original jump.
- Edit the courier in `windpost/scene/courier.blood` or the sound effects
  in `windpost/scene/effects.blood`. Rebuild the workshop
  after source changes.

Test the original project before changing the rules. Tests use the
original jump timing and recorded poses. On Linux x86-64, include the
desktop player in the checks.

```sh
blood check
blood lint
blood test --engine native
blood test --engine native --release
blood test --engine native --release --guard
```

On other hosts, select the portable packages. Blood 0.0.25 also runs
tests of dependent packages, so filter the native tests by namespace.

```sh
blood check framewake draw sound assets windpost post postscene postweb
blood lint framewake draw sound assets windpost post postscene postweb
blood test --engine native --release -k framewake. -k draw. -k sound. -k assets. -k windpost. -k post. -k postscene. -k postweb.
```

After building both `target/post` and the browser workshop, check the
WebAssembly game, the saved page and agreement with the native game.
Use Node.js 24 or another version with `node:zlib` CRC32 support.

```sh
node windpost/web/test.mjs
node windpost/web/build_test.mjs
node windpost/web/parity.mjs target/post
```

On Linux with SDL2 and GNU coreutils, test both programs without a display.
Build the two programs above first. The scripts run through `sh`.

```sh
sh windpost/headless/smoke.sh target/post
sh windpost/player/smoke.sh target/windpost-player
```

To test the workshop in Chrome, install the Playwright Python package
and Chrome. Run `python3 windpost/web/play_test.py` after building the page.
