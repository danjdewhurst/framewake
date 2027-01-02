# Add a tool to Studio

A tool gives Studio an editor for some fields, or an importer for some files. It is a Blood
package in its own module, and Studio stays as it is. You add a tool to one project, and no
other project changes. Everything here works without a network.

There are two tools, and both serve two games:

- [`places`](places/places.blood) is a property editor. It shows where a thing is on a map.
  It works for the lanterns in Mote, the piers in Crossing and the camera in Fernway.
- [`fit`](fit/fit.blood) is an importer. It makes the one kind of sound that Windpost and
  Tidewatch read from nearly any PCM WAV file. The result can have half a second, which is
  what both games take.

![Studio with the map of a lantern in the inspector and two tools in the list](tools.png)

## Try it

Use Blood 0.0.25 and Clang at the repository root.

```sh
export BLOOD_OFFLINE=1 BLOOD_WASM_LD="$(command -v wasm-ld)"
mkdir -p target
out=$(mktemp -d)
blood build extensions/tool --release -o "$out/extend"
for name in places fit; do
  blood build $name --target wasm32-unknown-unknown --emit cdylib --release -o target/$name.wasm
  "$out/extend" pack . extensions/$name target/$name.wasm "$out/$name.fwtool"
done
blood build studio --target wasm32-unknown-unknown --emit cdylib --release -o target/studio.wasm
blood run webexport.main -- studio
printf '%s\n' "$out"
```

Open `target/framewake.html`, and choose **Game projects**. Under **Tools** choose **Add a
tool** and `places.fwtool`. Select **Lantern 2**, and drag the point on the map. The numbers
in the form follow. **Apply changes** makes a trial, as it does for numbers that you type.
With the keyboard, go to the point and use the arrow keys. Shift makes the steps eight times
as long.

Add `fit.fwtool`, choose **Choose a file** and then a WAV file. Listen to the result, and
save it. Put it into `sources/` of an [asset project](../assettool/README.md), and import it
there. The same importer works in a script, and makes the same bytes:

```sh
blood build extensions/fit/cli --release -o "$out/fit"
"$out/fit" "my sound.wav" my-sound-48k.wav
```

A tool that you add in the page is there until you close it.

## Keep tools with a project

```sh
"$out/extend" install "my game" "$out/places.fwtool"
"$out/extend" tools "my game"
"$out/extend" studio "my game" target/framewake.html "my game/target/studio.html"
```

`install` copies the file to `studio-tools/` in that project and puts its name, version,
licence, size and BLAKE3 digest into `studio-tools.json`. Keep both in version control.
`tools` compares each file with the list. `studio` writes a copy of the Studio page that has
these tools in it. It does not change the page that it reads.

| To | Do this |
| --- | --- |
| Upgrade | `install` the newer file. The old one stays in `studio-tools/`. |
| Go back | `install` the old file from `studio-tools/`. |
| Take it out | `remove "my game" places`. It removes the files of all its versions. A file that is no version of this tool stays. |

Only `studio-tools.json` counts, and it changes in one step. If the program stops halfway,
the project has the old list or the new one. If `remove` stops halfway, the same command
removes what is left. Run `studio` again after each change. `studio-tools/` must be a folder of
this project. If it is a link, no command touches it.

One version is one file. If you build a tool again with other bytes, give it a new version.

## When a tool does harm

Each tool runs in its own worker. It is WebAssembly with no imports, so it cannot reach the
page, a file, the network or the game. It gets a question and gives an answer.

| The tool | What you see |
| --- | --- |
| Crashes, or gives an answer that breaks the rules | It is **Stopped**, with the reason. Your trial, the form and the other tools go on. |
| Does not answer in time | The same, after 4 seconds for a panel, 15 for the start and 40 for a file. |
| Is for another contract | It does not get in. `extend` reads the number in the manifest and in the module, and Studio asks the module too. |
| Needs something from outside | It does not get in, and the message names it. |
| Is a newer version that does not start | If you add it in the page, the version that you have stays. `extend install` does not run a tool, so it cannot know. Then the page shows it as **Stopped**, and you go back with the file in `studio-tools/`. |
| Makes a sound or a picture that no game can read | It is **Stopped**, and you do not get the file. |
| Is damaged | It does not get in. If it is in a page already, the page opens without it. |

**Start again** gives a stopped tool a new worker. The game checks each value from a tool as
it checks what you type, so a tool cannot put in what the game refuses. It can still offer a
bad value that the game allows. Look at the numbers before you apply them. **Undo** takes
them back.

**To start without any tools**, put `#safe` at the end of the address of the page:
`studio.html#safe`. All tools are in the list, and all are off. Turn on one at a time to find
the bad one, and then `remove` it from the project. In a page that is open, `#safe` turns
them off too, and a tool that is still on its way does not come in.
`target/framewake.html` never has tools of its own, so that page is the second way back.

## Write one

Copy [`places`](places) or [`fit`](fit) into your project, with [`desk`](desk/desk.blood) and
the packages that it needs. Put the folders that only tools use, such as `extensions/desk` and
your tool, into `editor` in [`extensions.json`](README.md#pin-a-package). Then no game can link
them by mistake. Leave out what your game uses too, such as `draw` or `sound`, because no game
can be exported with a package from that list.

| | |
| --- | --- |
| **Editor** | `panel(ask)` gets the selected thing and the values of the whole scene, as the form shows them. It answers with a title, a line of text, a map for two number fields, and up to 16 buttons that fill in fields. It can answer with nothing. |
| **Importer** | `make(name, bytes)` gets one file of up to 8 MiB. It answers with a WAV or PNG file that the games read, or with the reason why not, in up to 400 bytes. |
| **Order** | Studio asks when the selection or a value in the form changes. A tool has one question at a time, and then gets the newest one. While a number in the form is not valid, and while a run plays, it gets none. |
| **State** | Keep none. Studio can start a tool again at any time, and nothing of it is in a recording. |

`extension.json` says what the tool is. `pack` refuses the package if it does not fit:

```json
{
  "format": 1, "kind": "editor", "name": "places", "version": "1.0.0",
  "about": "Put a thing in its place on a map", "contract": 1,
  "capabilities": [], "targets": ["studio"], "licence": "MIT", "licence_file": "LICENSE"
}
```

- `contract` is the number in `desk.blood`. It changes with any rule there, and then each tool
  needs a new build. There is no promise between contracts.
- `capabilities` is empty and `targets` has only `studio`. No other value works today.
- All packages that it needs must be in the project. The message has the way to one that is
  missing, such as `places > inspection`.
- `pack` cannot know that the module is a build of this package. Build it right before.

These are the only two places where a tool can go in. Each has one tool and two games that
use it. A third kind of tool needs its own two callers first.

## What a game gets

Nothing. A tool is no dependency of a game, and the editor folders are refused by
[`extend export`](README.md#pin-a-package). The check below builds a game before and after
it has tools, and the module, the page and the native archive are the same bytes.

## Check it

```sh
blood test extensions/desk extensions/places extensions/fit extensions/tool --engine native --release
python3 -IB extensions/tools_verify.py "$out/tools"
node studio/tools_test.mjs target/places.wasm
uv run --no-project --with playwright python -IB studio/tools_test.py "$out/tools"
```

`tools_verify.py` makes two games, and gives one of them tools. It upgrades them, goes back,
tries files that are broken and takes them out. It compares each file of both projects. It
puts one sound into the packs of Windpost and Tidewatch. The browser check uses those files,
and tools made by hand that crash, hang and lie. It needs Google Chrome.

Not tried: Windows, macOS, browsers other than Chrome, and a tool by somebody else. Studio
does not limit the memory of a tool. The browser does that, and then the tool stops. A digest
says that a file is the one that you chose, and not that it is good.
