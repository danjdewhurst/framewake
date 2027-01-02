# Hoist

What may a physics solver decide in a game that has to replay? In this yard a load
swings from a crane into a stack of crates. Then you climb what is left of it. The
crates come from [Jolt](https://github.com/jrouwe/JoltPhysics). The person comes from
the [character controller](../../controller3d/README.md), and no solver moves them.

![After · Tick 620. A person stands on a crate of a stack that fell over. Green frames mark what is solid for the person, and orange ones what moves. A panel says that they stand on crate 4 at 1.60 m, and that 10 of 20 bodies are solid.](stand.png)

The [track](track.md) is a second place, with a cart on springs and a person whose body
falls and gets up again. It asks the same question.

## The answer

**A solver may tell the game where something lies. It may not move anybody.** Use it
like a player's keys: as something that comes in once a tick and is recorded.

1. The solver does its tick. The game reads the result as a list of bodies.
2. A body that sleeps and lies flat becomes **solid**. The game keeps a box of it in
   whole units. It has the height of the body and fits into it from above.
3. The controller walks on those boxes and on the walls. It knows nothing else.
4. A body that has gone one centimetre from its box is solid no more. Who stood on it
   falls.

So a run is its keys and those boxes. This recording of 16 seconds has 47 of them in a
file of 15 kB, with a checksum for each tick and one for the whole file. It plays again **without any solver**.
That is the fallback for a device that cannot run one, and for the day when a new build
of the solver gives other results.

| What | May it count in the game? |
|---|---|
| A body that sleeps and lies flat | Yes, as a box |
| A ray or a shove that hits a body | Yes, as its ID, if the game records what it does with it |
| A moving, leaning or round body | No. It is only a picture, and the person goes through it |
| The rope, the door, the bolts and how hard they hit | No |
| The list of touching bodies | No. It [can outlive the support](../physics3d/README.md#a-contact-can-outlive-support) |

What a solver does to a *moving* body can still change the game later, as it decides
where the crates come to rest. That is why the boxes are in the file.

## Build and play

Use Linux x86-64 with SSE4.2, Blood 0.0.25, `wasm-ld`, Clang++, GNU Make, Bubblewrap, a C
compiler, SDL2 and OpenGL 3.3. Get the sources of the solver once. Only this step uses
the network, and it checks each archive.

```sh
cache=$(mktemp -d "$HOME/.cache/framewake-jolt.XXXXXXXX")
bash experiments/physics3d/jolt/prepare.sh "$cache"
bash experiments/hoist/build.sh "$cache" "$HOME/hoist"
```

Open `hoist.html` in a browser with WebGL 2. It has the solver in it, and needs no
server and no network. Or run `hoist`.

| Do | Page | Window |
|---|---|---|
| Walk | Arrow keys or W A S D, or buttons | The same keys |
| Jump | Space | Space |
| Drive the crane | Q, E | Q, E |
| Shove what is in front | F | F |
| Fire a bolt | R | R |
| Drop the load | X | X |
| Play or pause | P | P |
| One tick | Comma and full stop, or buttons | Comma and full stop |
| Other take | Recording, Your run | Tab |
| Play again and compare each tick | **Check** | C |
| Go on without the solver | **Solver** | V |
| Show what is solid, and why not | **Solid** | B |
| Look around, come nearer | Drag, wheel. Also [ and ] | Drag, wheel |
| Save and open a run | **Save**, **Open** | – |

Any of the first keys starts your run from the tick on the screen. The recording stays.

## See a guarantee end

![After · Tick 206. The load hits the stack, and the log says at which tick each crate is no longer solid. Only two crates below and the barrels still have green frames.](swing.png)

1. Go to tick 206. The load has just hit the stack. The log has the tick at which each
   crate stopped being solid.
2. Go to tick 620. The person stands on crate 4. Choose **Solver** to turn it off, and
   press a key. The pile stands still now, and the person walks on the same crates.
3. Choose **Solver** again and go back to tick 620. Press X. The load falls, and the
   crate goes from under the person.
4. Choose **Check**. The solver plays your run again from its first tick and compares
   each bit of each body. It says so if it could not compare all of them.

## What holds, and what does not

These come from runs in [trace.mjs](trace.mjs), [alone.mjs](alone.mjs) and
[verify.py](verify.py). "Same" means each bit: every number of the game, place, turn,
speed, sleep, touching pairs and hits.

- **Hosts.** Linux and WebAssembly have the same 13,112 ticks of ten runs, and one of
  them has the full 2,400. Linux also goes on from three saved states that the solver in
  WebAssembly wrote.
- **Workers.** With 0, 1, 3 and 8 worker threads Linux has the same ticks. The page uses
  none.
- **Branches.** Two ends of the same start are the same again in a new world. So are two
  runs from the recording one after the other, and new ends from ticks 1,690 and 2,395.
- **Saved states.** A session keeps one each second, and goes on from there. Twelve
  ticks were tried, also at the edges of those seconds. A state needs the same bodies and joints
  in the same order, and the same build of the same solver. It is never in a file.
- **No solver.** All ten runs give the same game from keys and boxes alone, in every
  number that the next tick needs. Seven more runs, with other keys, are the same on both
  hosts. If the solver was off for a part of a run, it stays off there when you open the
  file.
- **Damaged files.** A file is played on the side first. Its boxes must come one at a
  time, and none may come to rest in the person. If it is no good, nothing changes.
- **Another result.** If a solver gives one bit that is not in the file, the page says
  from which tick on, and the boxes of the file go on. A saved state that leads to
  another result is not used any further. What a check said goes when its run gets
  other ticks.
- **A solver that fails** stays off, and the game goes on with what was solid. Without a
  result, what is solid is drawn at its box. If the last place was less than 2 cm from
  there, it keeps its turn and that place. At 2 cm or more it is upright. What moved
  stays where it was. If it could have come to rest, it has a grey frame, as an old place.
- **Fast bodies.** A bolt goes four metres in a tick and stops at a fence of four
  centimetres. It goes through without `fast` in its part.
- **The same questions.** Rays, moving boxes and standing boxes went to the solver and to
  the controller, with layers, masks and one excluded body as in `controller3d`. In the
  stack that stands, both gave the same 929 hits. In the pile that fell over the solver
  also hits what leans. Ask the controller for all that must count.

## Each solver

[solver.h](solver.h) is all that the game knows of a solver. [jolt.cpp](jolt.cpp) and
[rapier.c](rapier.c) are behind it. [solvers.py](solvers.py) tries one operation at a
time and says what came out.

| Operation | Jolt 5.5.0 | Rapier, C binding |
|---|---|---|
| Boxes, balls, cans, pills, wedges | Yes | Yes |
| Point joint, hinge with limits, longest rope | Yes | Yes |
| Shortest rope, joint to the world | Yes | **Not supported** |
| Stop a fast body at a thin wall | Yes, only with `fast` | Yes, also without it |
| Rays, moving boxes, standing boxes, filters | Yes | Yes |
| Way out of an overlap | Yes | **Not supported** |
| Questions before the first tick | Yes | **Not supported** |
| Worker threads | Yes, same result | **Not supported** |
| Count what memory it asks for | Yes | **Not supported** |
| Push at a place, limits of a limb | Yes | **Not supported** |
| Play the yard twice, go on from a saved state | Same bits | Same bits |
| Play the saved run of Jolt | Same bits | Same game, by its boxes |
| The same bodies as the other solver | No | No |
| Linux and web from one source | Yes | Not with this binding |

"Not supported" is about these adapters and bindings. Rapier itself may do more. A light
ball on a one metre arm went about three degrees past its hinge limit in Jolt, so do not
count on limits to the degree. A rope gave up to 3 cm in either direction before it held.

Build the Rapier adapter with the cache from its
[own guide](../physics3d/rapier/native/README.md):

```sh
cc -std=c11 -O2 -fPIC -shared -I"$rapier/ffi/bindings/c/include" experiments/hoist/rapier.c \
    -L"$dir" -lrapier3d_ffi -lm -Wl,-rpath,'$ORIGIN' -o "$dir/solver.so"
python3 -IB experiments/hoist/solvers.py "$dir"
```

`$dir` has `hst.so` from the build and `librapier3d_ffi.so` from the cache.

## What it costs

`build.sh --check` prints these. They are from a virtual machine with an AMD Ryzen 7
3800X and other work on it, Chrome 159 and release builds. A tick has the commands, the
step of the solver and reading all bodies. Times are milliseconds.

| | Median | 99 of 100 | Most | With 15 or more awake, median |
|---|---:|---:|---:|---:|
| Linux, on the calling thread | 0.013 | 0.084 | 0.130 | 0.044 |
| Linux, 1 worker | 0.024 | 0.095 | 0.128 | 0.056 |
| Linux, 3 workers | 0.047 | 0.121 | 0.461 | 0.081 |
| WebAssembly in Node | 0.018 | 0.100 | 0.279 | 0.056 |

Chrome only tells tenths of a millisecond. There the median was under one tenth, 99 of
100 ticks took at most 0.2 ms, and the slowest took 0.3 ms. With other heavy work on the
machine, single ticks took up to 16 ms on Linux and 4 ms in Chrome. At most 25 bodies were awake.
Workers cost more than they save in a yard of this size.

| | With Jolt | Without |
|---|---:|---:|
| A tick of the game, Linux | 0.031 ms | 0.0028 ms |
| A tick of the game, Chrome | 0.047 ms | 0.0041 ms |
| Wasm memory for the game and the solver | 38.6 MB | 2.9 MB |
| Linux library | 1,374,616 bytes more | 640,168 bytes |
| WebAssembly | 1,258,368 bytes more | 503,326 bytes |
| Solver ready on the page | 8 ms | – |

Without a solver, the time is for opening a file, which plays each tick twice. The memory
is what the modules took in Chrome while they only played. To draw, the page reserves
another 2.6 MB on both sides, and Chrome needs more for its own work and for WebGL.

The page is one file of 2.8 MB with the track in it, and it has the licences of Jolt and of the run time that
its compiler adds. Jolt asked for memory twice in a median tick and five
times in 99 of 100. So it breaks the rule of the engine that a warm tick asks for none.
A saved state is at most 8,228 bytes. The Rapier library has 8,798,408 bytes.

## Use it in your game

- Keep a solver out of the engine, the templates and the shipped runtimes unless your
  game needs it. This experiment adds none of them.
- Keep the person in `controller3d`. Give the solver a led body for them that is a little
  smaller, so that they do not wake what they stand on.
- Give each body your own ID. Do not store handles of the solver.
- Build the solver with its option for the same results on all hosts, and compare them
  on each host that you ship.
- Record the boxes. Then an update of the solver cannot break a saved run.
- Test the game without the solver. That is what a player gets when it fails.

## Check it

```sh
bash experiments/hoist/build.sh --check "$cache" "$HOME/hoist-check"
```

This needs Node, Python 3.10 or later with Playwright, and Chrome. It does all of the
above but the comparison of both solvers. Then it compares five pictures of both hosts,
and uses the page with keys, pointer and touch. It does the same for the track. It turns the solver off and on, opens
files that are no good, takes the graphics device away, and tries five window sizes and
a browser that has no solver. Use `--regression` with no directory for the part that
needs no solver and no screen. CI runs that part.

[recording.json](recording.json) is the recording as a file. `--check` fails if the
solver no longer gives the same one.

## Limits

- Only Linux x86-64 and Chrome on the same machine were tried. Other processors, other
  browsers and phones can give other bits. Then the boxes in the file go on.
- A moving body never stops or carries the person. They go through it, and the solver
  pushes it away. Use a mover of `controller3d` for a lift.
- A box in the game has its sides along the axes. A crate that is turned on the spot has
  a smaller one, up to 30 percent, so its corners are not solid.
- A body can lean by one and a half degrees and still be solid. Then the edge of its box
  stands up to 23 mm out of it. A box that stays while its body settles can be another
  10 mm off.
- Two crates that lean on each other are never solid, also when they are still.
- A run has at most 2,400 ticks. A new tick after one without a solver has none either.
- The window opens no files. Its keys and mouse have no test.
