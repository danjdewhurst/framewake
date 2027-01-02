# Longshore

A courier runs 1.1 km along a coast, over crates, gaps and three ferries.
The level has 96 squares of 48 metres. They load and go while the game
runs, and never weigh more than 1.25 MB together. Slow the disk, fly the
camera away or seek. Each tick stays the same.

| Follow | Drone, with a slow disk |
| --- | --- |
| ![After · the courier runs along the boardwalk, and a map under the picture shows the loaded squares](follow.png) | ![After · the camera is far from the courier, and each has its own loaded squares](drone.png) |

The map under the picture shows what is loaded. Yellow squares are awake
in the game, with the order in which they woke. Hatched ones are on their
way. The level code is in [regions3d](../../regions3d/README.md).

## Play offline

Use Linux x86-64 with Blood 0.0.25, a C compiler, `wasm-ld` and Bash. The
window needs the SDL2 and libGL runtime libraries and OpenGL 3.3. The page
needs WebGL 2. Build from the repository root into a new directory.

```sh
bash experiments/longshore/build.sh ../longshore
../longshore/longshore ../longshore/level
```

Open `../longshore/longshore.html` in a browser. Everything is in that
file, with each square as a compressed pack of its own.

| To | In the page | In the window |
| --- | --- | --- |
| Choose a camera | Follow, High, Ahead, Drone | 1 to 4 |
| Play, or go one tick | Space, arrow keys | Space, arrow keys |
| Go to the start or the end | The bar | Home, End |
| Look around | Drag | Drag |
| Choose a thing | Click | Click |
| Turn off batches, culling or levels | Drawing | B, C, L |
| Slow the disk | Loading | S |

## See that loading changes nothing

1. Go to tick 5606. Regions 58, 34, 59 and 35 are awake, in this order. The
   ferry ahead started when its region woke, so the ticks matter.
2. Choose **Drone**. The camera is far away, and the courier keeps the
   squares around. The list is the same.
3. Set **Disk** to a second and a half and go to tick 9700. The page says
   which region the game waits for, and then goes on.
4. Set the disk back, go to 100 and return to 9700. The line **As recorded**
   stays. It compares each waking with the recording, and the whole state
   every 300 ticks.
5. Click a tree near the courier and go far away. The tree is away with its
   region and keeps its number. Go back, and the same tree is marked.

## How it works

- [game.blood](game/game.blood) has the rules. A region wakes within 12
  metres of the courier and sleeps beyond 20, so at most four are awake.
  A tick that needs a missing region does not happen yet.
- [player.blood](game/player.blood) plays [the recording](game/take.blood)
  and asks for regions. All within 60 metres of the courier come first,
  then all within 182 metres of the camera. A seek starts at a saved state,
  so it needs only the regions from there.
- [viewer.blood](view/viewer.blood) keeps the ground of each region on the
  device, and draws. It reads the game and does not change it.
- [files.blood](make/files.blood) makes the level from code and records the
  run with a small bot. There are no art files.

The Linux program reads packs on a second thread. Both hosts give at most
one region to the device in a frame.

## Measurements

On 2 January 2027, with the release build, at 640 × 360. The computer is a
virtual machine with 12 CPUs of an AMD Ryzen 7 3800X and no graphics card.
So both hosts draw in software: Linux with Mesa llvmpipe 22.1.2 on two
threads, and Chrome with SwiftShader. Expect other times on a graphics card,
and measure there before you set a budget.

Each row has the median of 60 frames, half a second apart, and the 95th
percentile in brackets. "Sent" ends when the calls return. "Read back" ends
when the picture is in memory, so it has all of the drawing.

| Follow camera | Draws | Triangles | Linux sent | Linux read back | Chrome sent | Chrome read back |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All three | 50 | 55,228 | 6.7 (8.9) ms | 17.1 (20.4) ms | 1.0 (2.1) ms | 35.4 (47.1) ms |
| No batches | 1,604 | 55,228 | 7.6 (9.3) ms | 18.5 (21.2) ms | 3.1 (4.1) ms | 37.7 (49.2) ms |
| No culling | 71 | 235,832 | 13.3 (15.8) ms | 23.9 (28.9) ms | 1.3 (1.8) ms | 57.3 (67.3) ms |
| No levels | 41 | 131,581 | 14.4 (17.6) ms | 29.0 (35.3) ms | 0.9 (1.4) ms | 43.5 (60.4) ms |
| None | 3,472 | 320,072 | 24.2 (27.8) ms | 38.1 (43.4) ms | 5.1 (7.6) ms | 75.5 (95.2) ms |

To list a frame takes 0.14 ms of this on Linux and 0.2 ms in Chrome. After
the warm-up, a frame takes nothing from the heap of the calling thread.

**What you can see of it.** The check compares 64 views from four cameras
along the whole run with each saving off.

- Culling changes no pixel.
- Batches change 13 pixels in all 64 pictures together, at most 2 in one.
  There two faces lie in one plane, and the last one drawn wins.
- Levels with an error of one pixel change 9 % of the pixels in the median
  view and 18 % in the worst. At most 0.8 % change by more than 24 of 255 in
  any colour.

**A cold start** loads 16 regions and draws the first picture. It takes 20 ms
on Linux, and 18 of them are the picture. In Chrome it takes 203 ms the first
time and 146 ms in the median after that. The files were in the cache of the
system, so this leaves out the disk. One more region costs about 0.02 ms on
Linux and 0.15 ms in Chrome.

**Memory** at tick 3000: the packs have 0.94 MB, the meshes on the device
1.06 MB and the whole Wasm memory 6.6 MB. The whole level has 2.57 MB. The
Linux program has 160 MB in all, mostly of the software driver.

## Check it

```sh
bash experiments/longshore/build.sh --regression
bash experiments/longshore/build.sh --check ../longshore-checked
```

The first needs no screen. It runs the tests and compares Linux with Wasm
for 3,368 frames, bit by bit. Then it plays again with late, lost and
damaged packs and with seeks. The second also draws on Linux and in Chrome,
turns each saving off and on, measures, and uses the page. It needs Chrome
and Playwright.

## Limits

- The course is flat boxes. The hills are only to look at, and the courier
  cannot leave the boardwalk.
- The run is recorded. There is no way to steer.
- Levels change at once, without a blend. With one pixel of error this is
  hard to see. With four it is not.
- The haze hides the end of what is loaded. With a slow disk you can see
  holes. The page counts them.
