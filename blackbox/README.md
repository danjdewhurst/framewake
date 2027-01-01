# Follow a crash to its source

A game stops on somebody else's computer. A report leads you back to the source
line, the tick and the last state before it. Nothing in it is a guess.

A recorder keeps the last ticks in a file of 176 KiB while the game runs. A
second process waits for the game to end and writes the report. It stays on that
computer until the player looks at it and hands it on.

## Try it

Chimes is [Mote](../minimal/README.md) with a sound for each lantern, and with
one mistake. Build it, the developer's tool and the symbols from the repository
root. You need Blood 0.0.25 on Linux.

```sh
export BLOOD_OFFLINE=1
mkdir -p target
blood build chimes.main --release --symbols -o target/chimes
blood build boxtool.main --release -o target/blackbox
target/blackbox keep target/chimes . target/chimes.symbols
strip target/chimes
target/chimes play target/reports
```

`strip` takes the symbols out of the program that players get. It keeps the ID
of the build. The game flies for two seconds and stops:

```text
The program stopped with bounds_check in chimes.pitch at blackbox/chimes/chimes.blood:15: index 2 out of bounds for len 2
Tick 123 started and did not finish.
It held Right.
Tick 122 is the last complete one. It led to boundary 123.
Values there: x 270, y 48, lanterns 3, pitch 659.
```

Look at what a copy would hold, then write it:

```sh
target/chimes show target/reports/report-0001.json
target/chimes export target/reports/report-0001.json report.json
```

As the developer, find the source and repeat the failure:

```sh
target/blackbox explain report.json target/chimes.symbols .
target/chimes replay report.json
```

```text
Stack, innermost first:
  #0 chimes.pitch at blackbox/chimes/chimes.blood:15, built into chimes.play
     > 15 | fn pitch(lantern: u64) -> u32 { PITCHES[lantern] }
Events:
  Tick 123: Lantern 3 lit, decided by chimes.Chimes.step at blackbox/chimes/chimes.blood:18

123 ticks had the same state.
The same failure: bounds_check in chimes.pitch at blackbox/chimes/chimes.blood:15, in tick 123.
```

Give `PITCHES` a third number, build again and replay the same report. It now
says that this is another build, that 123 ticks were the same, and that nothing
failed.

To see the flight in [Studio](../studio/PROJECTS.md), turn its inputs into a
recording. This works for a report that starts at tick 0.

```sh
target/chimes inputs report.json inputs.json
target/wake studio record mote flight.fwrn inputs.json
```

## Stop at the line

Blood's `--symbols` adds DWARF for a debugger. `--dev` keeps every variable and
call. GDB 17.1 was tested. `debug` repeats the inputs of a report in one process
without a recorder, so a breakpoint meets the game itself.

```sh
blood build chimes.main --dev --symbols -o target/chimes-dev
gdb --args target/chimes-dev debug report.json
```

```text
(gdb) break blackbox/chimes/chimes.blood:15 if lantern == 2
(gdb) run
Breakpoint 1, chimes.pitch (lantern=2) at blackbox/chimes/chimes.blood:15
(gdb) bt
#0  chimes.pitch (lantern=2) at blackbox/chimes/chimes.blood:15
#1  0x... in chimes.Chimes.ring (c=..., lit=4) at blackbox/chimes/chimes.blood:26
#2  0x... in chimes.Chimes.tick (c=..., bits=2) at blackbox/chimes/chimes.blood:65
(gdb) up
(gdb) info locals
i = 2
(gdb) print c->mote
$1 = {tick = 124, position = {x = 272, y = 48}, lit = 7}
```

- **Breakpoints** take a source path as the build saw it, from the directory of
  `blood build`. Add a condition such as
  `if c->mote.tick == 72` to stop in one tick.
- **Variables.** `info args`, `info locals` and `print` show parameters and
  locals. A parameter that Blood borrows is a pointer, so write `c->mote`.
- **Stop at any trap** with `rbreak ^__blood_trap_`, then `up` to the caller.
- **A release build** with `--symbols` works too. It builds small functions into
  their callers, and some variables are gone.
- **A page.** `--symbols` on a Wasm build names the functions in the browser's
  stack. Blood 0.0.25 writes no lines or variables for Wasm. Repeat the inputs
  in a native build to get those.

## Use it in a game

Copy the source files of `blackbox/` and `blackbox/host/`. Add both packages to
your workspace. [Chimes](chimes) is a whole example.

1. Describe the game with `About`: its name, its version, the version of its
   saves, its buttons, up to 12 values and up to 32 events. Each event names the
   function that decides it.
2. Handle the words `game JOURNAL` and `game JOURNAL REPORT` in `main`. Pass all
   other words to `boxhost.command`. It has `play`, `recover`, `show`, `export`,
   `replay` and `inputs`.
3. Put the recorder around each tick:

```blood
let box = boxhost.Recorder.open(path, boxhost.identify(about()))?
// For each tick:
if box.wants_save(tick, first) { let _ = box.save(tick, game.save()) }
box.begin(tick, buttons)
let lit = game.step(buttons)
if lit { box.event(0) }
game.ring()
box.end(game.values(), game.digest())
// Only when the game is over:
box.finish()
```

Keep an event as soon as the game decides it. A failure in the same tick then
still shows it. `save` takes up to 4,072 bytes and the recorder asks for one
every 512 ticks. A game with longer saves gets reports that nobody can replay.

The recorder maps its file, so a tick costs a few stores and no system call.
`target/chimes cost target/cost.fwbox` runs a million ticks with and without it.
On an AMD Ryzen 7 3800X virtual machine that other work shared, a release build
took 7.4 ns for each tick without it and 55.3 ns with it, as the median of five
runs. Both ended in the same state. Only the save allocates, twice each.

## What a report holds

| Part | From |
| --- | --- |
| Build | The linker's ID in the program. Only a build with `--symbols` has one. |
| Ending | The exit code or signal that the second process saw |
| Failure and stack | The message that Blood wrote when the program stopped. The stack has places in the program, not addresses of that computer. |
| Ticks | The last complete one, the one that never finished and the number of damaged records |
| Inputs | Every one since the older of two saves, at most 1,024, with a checksum of the state after each |
| Values and events | The last 64 ticks and the last 64 events |
| Log | The last 4 KiB of standard error. The game's own file for it grows with what the game writes, until the game ends. |

A report has at most 256 KiB. `play` keeps the last eight in its directory. The
directory that it makes, its reports and its journal are open to their owner
alone.

- **Nothing is sent.** No package here has access to a network. `export` writes
  a file, and you decide what happens to it.
- **An export leaves out the log** and turns paths such as `/home/name/file`
  into `<path>`. `show` prints the exact bytes first. Read them. A game's own
  words in a failure's detail can still name somebody.
- **Choose more or less** with `--with log` and
  `--without inputs,values,stack,detail`. Without inputs, nobody can replay it.

## What it does not claim

- **Another build.** `explain` compares the IDs and stops before it looks up an
  address. `replay` runs and says that its result belongs to another build.
- **Changed or missing sources.** The symbols hold a SHA-256 checksum of each
  source file. `explain` still names the place, and shows the text only if the
  file is the same. It shows none for Blood's own library.
- **A run that was cut off.** If the second process stops first, `recover` and
  the next `play` make a report from the journal. It says that nobody saw the
  end. A record that was only half written is counted as damaged.
- **A signal or an exit code** without a message from Blood is all that the
  report has then. It gives no reason. The log may hold the game's own words.
- **Small functions.** The stack names the innermost function of each address
  and the one that it was built into. It skips those between them. GDB shows all.

`chimes` and `explain` run on Linux. They read `/proc` and 64-bit ELF with the
DWARF 4 that Blood 0.0.25 writes. macOS, Windows and the browser have no
recorder yet. A tick that never ends makes no report until somebody stops the
game.

## Check it

```sh
blood test blackbox boxhost chimes --engine native --release
python3 -IB blackbox/check.py
```

The tests cut journals short, flip 3,000 bits and damage a program file 20,000
times. The check plays Chimes where only the programs and the system's libraries
exist, without a source, a compiler or a network. It follows the report to its
source, tries another build, changed sources and missing ones, and kills the
game, the second process and both. Where a system allows no such place, it uses
an empty directory and says so.
