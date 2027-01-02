# Share gameplay between games

A gameplay extension is a Blood package that a game links. It gets one call in each tick,
keeps its own state, and puts that state into the recording of the game. You can upgrade it
or take it out, and the old runs are still there.

[`streaks`](streaks/streaks.blood) is the first one. It counts what you do well in a row. In
Mote that is a lantern, and in Crossing a jump. Neither game knows of it.

![Crossing with a streak of three jumps](games/web/streaks.png)

## Try it

Use Blood 0.0.25 and Clang at the repository root. Nothing here needs a network.

```sh
export BLOOD_OFFLINE=1
blood build stretchweb --target wasm32-unknown-unknown --emit cdylib --release -o target/stretch.wasm
blood run webexport.main -- stretch
```

Open `target/stretch.html`. Choose a place under **Look back**, and then **Go on from here**.
**Back to the first run** throws that trial away, and the first run goes on as it did
before. **Play the same keys without it** compares the game with one that has no package.
It compares places and events at each boundary. It compares the whole state of the game in
each save, which is every 16 boundaries. It stops at the first boundary that differs. If it
comes to a boundary whose rows or events the recording does not know, there is no answer.
**Save the recording** gives the file that the program for the command line reads and writes:

```sh
out=$(mktemp -d)
blood build extensions/games/cli --release -o "$out/stretch"
"$out/stretch" crossing record > "$out/run.fwrn"
"$out/stretch" crossing seek 270 < "$out/run.fwrn"
"$out/stretch" crossing fork 270 2 2,2,2,6 < "$out/run.fwrn" > "$out/trial.fwrn"
"$out/stretch" crossing bare < "$out/run.fwrn" > "$out/bare.fwrn"
```

A boundary with the number 270 is the game after tick 270. `fork` goes on from there as run
2 with those keys, and then with the recorded ones. `bare` plays the keys without the package,
and refuses if that comparison finds a difference.

## The interface

It is as small as two games let it be. All of it is in
[`extension.blood`](extension.blood) and [`shelf.blood`](shelf.blood).

| | |
| --- | --- |
| **Registration** | The game names a type: `Play<Pond, streaks.Streaks>`. `extensions.Nothing` is a game without one. There is no list at run time, and nothing is found by name. |
| **Order** | The game moves first. Then each extension has its `step`, in the order of the calls in the game. It hears the signals of this tick from the game and from those before it, and from nobody else. The next tick starts with none. |
| **Signals** | The game says what happened, as a number and a place. What the number means is up to the game. An extension leaves those alone that it does not know. |
| **Things and events** | All take their numbers from one counter in the `Turn`. The game makes its things first, so they have the same numbers with any extension. |
| **Owned state** | The extension alone has it. The game gets rows to inspect and bytes to save. |
| **Failure** | `step` and `load` can say no, and a save can be too large: an extension has 4,096 bytes. The game tries each tick on a copy. If anybody says no, it throws the copy away, and the game and its recording stay as they were. |
| **Shutdown** | `close` comes once, in the last tick. It removes what is alive, and forgets what is still to come. Nothing can run after it, as there are no callbacks and no threads. |

A streak is over 46 ticks after the last good thing. So `streaks` has events that wait. Each
one has the handle of its marker, and not its place. When another marker is there by then,
the handle is stale, and the event does nothing. A save has no handles. It has the ticks that
are still to come, and loading makes the same handles again.

With more than one extension a game calls `step` for each, and puts each into the save with
`extensions.put`. The tests do that with two small ones. No game here has two yet.

## Versions

| Number | Change it when | What an old recording gets |
| --- | --- | --- |
| `contract` | `extension.blood` changes | It is refused by its label. |
| `schema` | The bytes of a save mean something else | It is refused by its label. |
| `content` | A rule or a number changes | It is refused by its label. |
| `build` | Anything else changes, such as the speed | It is played again and compared at each boundary. |
| `version` | You publish it | Nothing. It is for people. |

The label stands before the bytes in each save: name, contract, schema and content. A
program compares it before it reads one byte of the state. If you forget to change `content`,
the comparison finds that, and the recording is refused too. In both cases nothing is
loaded, and the file stays as it is.

The header of a recording has the build of the game times 1,000, and the build of its
extension in the last three digits. 1001 is the first build of both.

## Pin a package

A project has two files for its extensions at its root. You write `extensions.json`:

```json
{ "format": 1, "extensions": ["extensions/streaks"], "editor": ["studio", "inspector"] }
```

`editor` has the folders of the editor and of other tools. None of them may be in an export.
Each package has an [`extension.json`](streaks/extension.json) with its versions,
capabilities, targets and licence. Then:

```sh
blood build extensions/tool --release -o "$out/extend"
"$out/extend" pin .
"$out/extend" check .
"$out/extend" export . extensions/games/web web
```

`pin` writes `extensions.lock.json` with the size and the BLAKE3 digest of each file.
`check` compares the files with it. `export` does that too, follows the dependencies of a
package, and prints all that go into a build for `linux-x86_64` or `web`. Run it before you
build. All three refuse a package that

- has other capabilities in `extension.json` than in `package.blood`, or none there
- uses C code or a dependency that is not in this project, or needs a package that does.
  The game itself can have C code in its own packages
- names the target `web` and needs a capability, as an offline page has none to give
- is for another contract, or has no licence text
- needs a folder of the editor, with the way that leads to it.

The digest says that a file is the one that you pinned. It does not say that the package is
good. An extension is code of your game, so read it before you link it. The tool reads the
simple form of `workspace.blood` that this repository has. Write each folder in full, without `*`.

## Upgrade, take out, go back

Put the new files in place, and run `pin`. Build, and let the new program read your old
recordings. If it refuses them, put the old files and the old lock back. Nothing else has
changed.

To take `streaks` out of one program, the command line one, change `streaks.Streaks` to
`extensions.Nothing` in [`main.blood`](games/cli/main.blood), and remove its name from
`games/cli/package.blood`. The package can stay in the project for the others.

To take it out of the whole project, also do this:

1. Remove the page in `games/web`, as all of it is about this package. In your own game,
   change the type there too.
2. Remove `games/games_tests.blood`, and the `test_deps` line in `games/package.blood`.
3. Remove the folder `extensions/streaks`, and the names of both folders from `workspace.blood`.
4. Remove its name from `extensions.json`, and run `pin`.

`verify.py` does these steps in a copy with the packages of the two games. This repository
also names the page in `webexport`, in the release lists and in the tests of CI.

Your old recordings keep their labels. `labels` shows them, and `bare` gives the same game
without the package. Both work in a program that does not have it.

## Loading at run time

Framewake links extensions, and has no way to load one into a running game. Two games did
not need it:

- A build takes seconds, and a page cannot load native code at all.
- The compiler checks the types and the capabilities of a linked package. It cannot do that
  for a library that comes later.
- A replay needs one fixed program. A library that changes would need its own version in
  each recording.

Players who add packages to a finished game would be a reason to load at run time. That needs
an answer for trust, for the web and for draining calls before a library goes.
[`reload`](../reload/README.md) shows how far that goes today for one rule on Linux.

## Check it

```sh
blood test extensions extensions/games extensions/games/web extensions/tool --engine native --release
python3 -IB extensions/verify.py "$out/runs"
uv run --no-project --with playwright python -IB extensions/games/web/browser_test.py "$out/runs"
```

`verify.py` works in a copy. It builds both exports in a project without any editor folder.
It reads each boundary of both games with a newer build, tries an upgrade that is honest
about its new rules and one that is not, takes the package out and puts it back. The browser
check needs `target/stretch.html` and Google Chrome. It compares the recordings of the page
with those of the native program, byte for byte.

Not tried: Windows, macOS, and browsers other than Chrome. Tools for the editor are not part
of this. They need other calls, such as a panel, and no place in a save.
