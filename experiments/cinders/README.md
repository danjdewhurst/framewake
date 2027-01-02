# Cinders

One particle effect in two games: smoke that never stops, sparks for each
landing and a trail behind the jumper. Pause on a landing, step back and the
sparks are gone. Step on and the same ones return.

| Gantry, tick 103 | Skyhook, tick 328 |
| --- | --- |
| ![After · the courier lands on the second deck with sparks and a trail](gantry.png) | ![After · the pilot lands on the pad while the lift smokes](skyhook.png) |

[effect.blood](effect.blood) is the same for both games. A game only says where
things are, in [games.blood](games.blood). Both play a fixed recording and are
not changed. The particles are from [particles3d](../../particles3d/README.md).

## Play offline

Use Linux x86-64 with Blood 0.0.25, a C compiler, `wasm-ld` and Bash. The window
needs the SDL2 and libGL runtime libraries and OpenGL 3.3. The page needs WebGL 2.
Build from the repository root into a new directory.

```sh
bash experiments/cinders/build.sh ../cinders
../cinders/cinders
```

Open `../cinders/cinders.html` in a browser. Everything is in that file.

| To | In the page | In the window |
| --- | --- | --- |
| Pick a game | Gantry, Skyhook | 1, 2 |
| See the jump that falls | It falls, or T | T |
| Play, or go one tick | Space, arrow keys | Space, arrow keys |
| Look around | Drag | Drag |
| Hide particles, or count them for each pixel | Without, Layers | V |
| Fill the pool, or reset | Fill to 16,384, Reset all | L, O |

The panel of the page also sets seed, births, life, capacity, space and what
happens without room, for each part. A value that does not work says why, and
the effect stays as it was. Clear **Pictures of the games** to see soft discs in
place of two missing pictures.

## Try a landing twice

1. Choose **Skyhook** and go to tick 321. There are no sparks yet.
2. Go to 322. The landing makes 120 sparks.
3. Choose **It falls**. The rule gives one tick less grace, so the late jump
   misses. This take has no landing and no sparks.
4. Choose **It lands** again. The sparks are there once.

The two takes share their first ticks. [track.blood](track.blood) keeps the
places and landings of those, forgets the rest, and adds what the other take
does.

## Check it

```sh
bash experiments/cinders/build.sh --regression
bash experiments/cinders/build.sh --check ../cinders-checked
```

The first command needs Node.js and no screen. The second also needs Python,
Playwright and Chrome, and no network. It prints the numbers below.

- **Same particles.** Linux and Wasm agree on 2,329 ticks bit by bit. That is
  every tick of both takes of both games as made, and every seventh at the
  limit. A checksum covers each particle and each word of its frame. Wasm also
  goes backwards and in leaps.
- **Same game.** The same checksums come from a program with no graphics calls
  and from the two players after they drew. A test also plays both games with
  and without particles, and compares all that each tells about a tick.
- **Same picture.** Linux and Chrome differ by at most 0.16 of 255 in the mean
  over eight views and the one with missing pictures.
- **No trace.** Filling, sorting and drawing take nothing from the heap after the
  warm-up. Twenty viewers open, draw and close in the page, and its memory stays
  the same size. A lost device comes back with the same picture.

## What it costs

These are medians in milliseconds from one run of 24 pairs after six to warm
up, at 640 × 360. Each pair draws the same tick with and without particles, in
turns. The host was a shared virtual machine on an AMD Ryzen 7 3800X. Both
devices were software: llvmpipe with two threads, and SwiftShader in Chrome 159.
So they say nothing about a graphics card, and there was none to test.

| Host, game and tick | Alive | Fill | Write and submit, without → with | Until the pixels are back, without → with |
| --- | ---: | ---: | ---: | ---: |
| Linux, Gantry 103 | 369 | 0.07 | 5.92 → 6.59 | 6.93 → 8.47 |
| Linux, Skyhook 328 | 380 | 0.07 | 4.34 → 4.35 | 5.25 → 7.44 |
| Linux, Gantry 322, limit | 16,384 | 1.83 | 6.37 → 9.65 | 7.48 → 13.24 |
| Linux, Skyhook 322, limit | 16,384 | 1.85 | 5.11 → 13.53 | 6.14 → 187.34 |
| Chrome, Gantry 103 | 369 | 0.10 | 0.90 → 1.00 | 39.50 → 39.75 |
| Chrome, Skyhook 328 | 380 | 0.20 | 0.85 → 0.90 | 16.65 → 20.15 |
| Chrome, Gantry 322, limit | 16,384 | 3.20 | 1.10 → 3.65 | 36.05 → 44.75 |
| Chrome, Skyhook 322, limit | 16,384 | 3.20 | 0.80 → 3.50 | 14.55 → 127.60 |

The last column with particles includes the fill. The one before it does not.

| Game and tick | Pixels with particles | Layers on those, mean | Layers, most |
| --- | ---: | ---: | ---: |
| Gantry 103 | 2.6 % | 9.6 | 55 |
| Skyhook 328 | 5.3 % | 18.9 | 64 |
| Gantry 322, limit | 1.9 % | 7.3 | 23 |
| Skyhook 322, limit | 10.8 % | 543.5 | 4,466 |

At the limit in Gantry the camera has left the smoke behind. In Skyhook 11,200
large puffs stand in one column, and drawing them takes over 100 ms on both
devices. So 16,384 is a limit for the pool and not a promise for a frame. Count
layers with large particles, and measure on your own device.

A viewer with a full pool keeps 7.7 MB for the scene, particles and their words,
apart from the recording. The pictures and the depth of the scene take 1.7 MB on
the device at this size. Particles send 240 bytes each in a frame, so 3.9 MB at
the limit. These sizes do not grow while it plays.

## Not here

Particles do not hit walls, take light or cast shadows. They sort by their
centres, so two large ones that cross can be in the wrong order. There is no
editor to place sources, and no other system or graphics card was tested.
