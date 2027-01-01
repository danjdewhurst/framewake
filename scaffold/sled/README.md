# Sled

Push a sled across the ice and let it coast into the shelter. This
project holds the game, the tools that debug it and the players that
share it. You need Blood 0.0.25 and Clang. Everything works offline.

```sh
export BLOOD_OFFLINE=1
blood test --engine native
mkdir -p target
blood build wake.main --release -o target/wake
target/wake studio record sled target/demo.fwrn
```

The demo pushes for five ticks. The sled stops in the shelter at
boundary 65. Use a new filename for each command that writes a file.

## Break it and keep the failure

Slicker ice carries the same five pushes over the edge. Field 11 on
entity 1 is the sled's **Glide**.

```sh
mkdir target/cases
cat > target/slick.json <<'JSON'
{"version":1,"target":{"game":1000,"build":1,"schema":1,"content":1},"boundary":16,
 "change":{"Fields":{"rows":[{"entity":{"birth_run":1,"serial":1},"field":11,"value":{"U32":{"0":20}}}]}}}
JSON
target/wake studio edit target/demo.fwrn target/slick.json target/slick.fwtrial
target/wake studio compare target/slick.fwtrial
target/wake studio explain target/slick.fwtrial 16 original
target/wake suite save target/slick.fwtrial target/cases/slick.fwcase
target/wake suite run target/cases target/report
```

At tick 16 the ice slows the original sled from 5 to 4. The trial keeps
its speed. The suite replays the trial, prints the first difference and
exits 1. A fixed game exits 0. Exit 2 means some evidence is missing.
The trial holds both runs, so the original stays as it was. Keep your
own cases in a folder you commit. Git ignores `target/`.

## Open the game in Studio

Build the game as a module. This also needs LLVM's `wasm-ld`.

```sh
export BLOOD_WASM_LD="$(command -v wasm-ld)"
blood build projects --target wasm32-unknown-unknown --emit cdylib --release -o target/sled.wasm
```

1. Open a local Framewake Studio page from the same release as this project.
   Choose **Game projects**.
2. Choose **Open** and select `target/sled.wasm`. Sled joins the list of games.
3. Choose **Open** again and select `target/slick.fwtrial` or
   `target/report/report.json`. A report pauses at its first failure.

Keep the `.wasm` file extension. Studio runs only files with that name and
reads every other file as data. It checks a module before it changes the
open project. It refuses a
damaged file, a module for another Studio version and a game whose number
or name is already in the list. Reload the page to open a rebuilt module.
Save your trial first. A module is a program. Open only modules you trust.
It runs without access to files or the network.

## Share a build

`presets.json` has three presets.

| Preset | Output |
| --- | --- |
| `check` | Headless player for Linux x86-64, as a TAR |
| `window` | Player with controls for Linux x86-64 and SDL2, as a TAR |
| `page` | One HTML file for desktop and phone browsers |

Run these on Linux x86-64 with `BLOOD_WASM_LD` still set.

```sh
blood build parcel.main --release -o target/parcel
target/parcel prepare presets.json target/game.fwkit
target/parcel export target/game.fwkit page target/sled.html
target/parcel export target/game.fwkit check target/check.tar
mkdir target/check
tar -xf target/check.tar -C target/check
(cd target/check && ./play)
```

The player prints **Verified boundaries 0–65 of sled**. Open
`target/sled.html` and choose **Take control** to drive. Hold the right arrow
to push and the left arrow to brake, or hold the buttons on the page. In Studio, choose
**Export → Export presets** and open `target/game.fwkit` to change a
preset or export the page there.

Each preset's `budget` limits the size of the packaged recording in bytes.
A longer recording can need more. Raise it up to 4194304.

Each build includes the licences of Framewake and Blood. Add your own
credits to `presets.json`.

## Make it your game

| File | What it holds |
| --- | --- |
| `game/rules.blood` | One tick of the game |
| `game/paint.blood` | The picture of a finished tick |
| `game/world.blood` | The game number and name, its fields, settings and demo |
| `player/keys.blood` | Keys for each button |
| `presets.json` | Title, credits and export presets |

1. Change `GAME` and `NAME` in `game/world.blood`. Use a number from 1000
   up. Framewake keeps the numbers below 1000. Two games you open together
   need different numbers and names.
2. Replace the recording name `sled` in `presets.json` with your `NAME`
   in lowercase. The name can hold ASCII letters, digits and hyphens.
   Use the same name after `wake studio record`.
3. Change the rules, the fields and the demo. Update `game/game_tests.blood`.
   Raise `BUILD` when a rule changes an old result, `CONTENT` when the
   built-in level changes and `SCHEMA` when the fields change. The tools
   then refuse older recordings with a clear reason.

A project holds one game with a fixed set of entities. A recording can
have 1,024 ticks, 8 buttons and 64 fields, of which 24 can change during
play. A frame can have 129,600 pixels. The game draws pixels and has no
sound. Edit the files in `vendor/` only if you want to maintain your own
copy of the tools. `vendor/projects/registry.blood` connects them to the game.
