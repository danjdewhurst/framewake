# 2D lights, materials and batches

Draw sprites, tiles, lights and shadows on a graphics device, or in software
when there is none. This Blood package turns a frame into one flat plan.
OpenGL, WebGL 2 and a software painter all follow it. None of them can change
the game.

![Nightwatch on WebGL 2, with a brazier, three ghosts and the keeper's lantern](../docs/canvas2d.png)

## Try Nightwatch

Build the offline page and the tool from the repository root. They need Blood
0.0.25 and an LLVM `wasm-ld`.

```sh
export BLOOD_OFFLINE=1
mkdir -p target
blood build nightweb --target wasm32-unknown-unknown --emit cdylib --release -o target/night.wasm
blood run webexport.main -- night
blood build canvas2d/night/cli --release -o target/night
```

Open `target/night.html`. It works offline.

1. Choose **Play** and light the five braziers. Move with the arrow keys or
   WASD, and press Space next to a brazier. **Watch the demo** plays itself.
2. Turn **Lights**, **Shadows** and **Colour grade** off and on. **State** is a
   checksum of the game, and none of them changes it.
3. Turn off **Batch sprites**. Each sprite and tile now has a draw call of its
   own, and the picture stays the same.
4. Choose **Compare with software**. The page draws this tick both ways and
   counts the pixels that differ.
5. Choose **Lose the device**. Software takes over on the next frame. Two
   seconds later a new device gets all of the art again.
6. Move the **Flame material** sliders, or edit the shader and apply it. A
   shader that does not compile shows its error, and the last one that worked
   stays.

The tool draws the same yard without a window.

```sh
target/night frame 560 yard.png         # software
target/night frame 560 yard.png --gpu   # OpenGL
target/night compare
target/night cost
```

## Use it in a game

Copy the source files of `canvas2d/` without its folders. Add the package to
your workspace, next to `framewake` and `draw`. Copy `canvas2d/gl` for Linux or
`canvas2d/web/device.mjs` for a page. [Nightwatch](night) uses all of them. Its
[rules](night/watch.blood) know nothing of pictures, and its
[look](night/look.blood) fills the canvas.

```blood
let art = canvas2d.Art.new()
let yard = art.atlas(112, 16, move tile_pixels)?
let hero = art.atlas(64, 40, move hero_pixels)?
let hurt = art.material(canvas2d.Material { effect: .Flash { amount: 200, colour: 0xffffffff } })?
let canvas = canvas2d.Canvas.new(320, 180, 4096)?
let (plan, painter) = (canvas2d.Plan.new(canvas), canvas2d.Painter.new(canvas))
let picture = Vec.filled(320*180, 0u32)

// For each frame, after the ticks.
canvas.begin(canvas2d.Scene { ambient: 0xff302820, tick })
canvas.look(camera)
canvas.tiles(art, yard, sheet, map)
canvas.sprite(art, canvas2d.Sprite { atlas: hero, source, at, material: hurt })
canvas.light(canvas2d.Light { at: lamp, radius: 90, colour: 0xff4090ff, size: 3 })
canvas.occlude(wall)

// Draw on the device, or in software if that fails.
plan.fill(canvas, art)
if !device.draw(plan) { painter.paint(canvas, art, mut picture) }
```

- **Order.** Quads draw in the order of the calls. Neighbours that share an
  atlas and a shader share one draw call, so put the sprites of a scene in few
  atlases. A solid rectangle joins any batch.
- **Clip and camera.** `look` sets the world position of the top left and
  `clip` a rectangle of the canvas, for what follows. The package cuts each
  quad on the processor, so a clip needs no extra draw call. Lights ignore it.
- **Materials.** `Flash`, `Wave`, `Dissolve` and `Outline` work in every
  renderer. Change their numbers with `Art.tune`, which allocates nothing.
- **Shaders.** A material can have GLSL of its own. Write
  `ivec4 shade(ivec4 texel, ivec2 at, ivec2 size)`. It can read `params`,
  `tick` and `texel_at(ivec2)`. Error lines count from your first line. The
  material's effect stays in use in software and on a device that refuses the
  shader.
- **Lights.** A channel of 128 is full light and 255 almost doubles the colour.
  `ambient` is the light away from every lamp. An unlit sprite ignores both.
- **Shadows.** `occlude` adds a box. Pixels inside it stay lit, so a wall shows
  its face. A lamp with a `size` has a soft edge.
- **Grade.** `Post` sets the saturation and a vignette for the whole picture.

| Limit | |
| --- | --- |
| Canvas | 2,048 × 2,048 pixels |
| Quads | 65,536, set when you create the canvas |
| Atlases | 16, each up to 4,096 × 4,096 pixels |
| Materials | 32, each with up to 8,192 bytes of GLSL |
| Lights | 64, with a radius up to 1,024 pixels |
| Occluders | 1,024, and 64 for each light |

What finds no room is left out and counted in `Canvas.dropped` and
`Plan.lost`. A canvas and a plan reserve their memory at the start.

## Recover from a lost device

Keep the `Art`. It holds every picture and material, so a new device needs
nothing else. `draw` returns false for a device that failed or that holds other
pictures. Paint that frame in software, close the device and open a new one when
you can. In a page, the browser says when with `webglcontextlost` and
`webglcontextrestored`.

A device opens even if it refuses a material's shader. It returns the message
and uses the effect of that material. `load` compiles a changed shader while
the game runs. Call it for each one that changed. On Linux, `draw` refuses the
plan until you have. In a page, the last shader stays until then.

## What each host can do

| | Linux | Web page | Software |
| --- | --- | --- | --- |
| Needs | `libEGL.so.1` with EGL 1.5, OpenGL 3.3 | WebGL 2 | Nothing |
| Batches, lights, shadows, effects, grade | Yes | Yes | Yes |
| GLSL materials | Yes | Yes | Uses the effect |
| Shows the picture | Copy it with `Device.read` and present it with the [desktop host](../desktop/README.md) | In its canvas | Any `draw` target |

The Linux device has no window. It asks for a display without surfaces first
and for the default one next. It finds the libraries when it opens, so a game
starts without them and can use software. The driver stays loaded after the
device closes. macOS and Windows have no native device yet. Use the page or
software there.

## How the pictures compare

The software painter is the reference. All of its formulas use whole numbers,
and the shaders repeat them. Devices blend translucent pixels with their own
rounding, which is the only source of a difference. `night compare` fails above
4 of 255 and names the tick and the pixel.

- Opaque scenes are equal in every pixel. The tests draw 60 random scenes with
  clips, flips, tints, effects, lights, shadows and grades.
- One translucent layer differs by at most 1 of 255. Layers add up, and a grade
  can double the sum.
- The whole demo, 240 pictures, differs in 0.16% of its pixels, each by 1.
- Batches change no pixel in any test.
- Without lights and effects, the painter draws exactly what `draw.View` draws.

## Which work gains from a device

`target/night cost` draws identical canvases in software, with one draw call
for each quad and in batches. It checks that the pictures agree. This is a
release build on a shared virtual machine with an AMD Ryzen 7 3800X and 12
threads. **It has no graphics card.** Mesa's llvmpipe runs OpenGL on all
threads, and the painter uses one. A real card moves the "drawn" times, so run
the tool on yours.

Each cell has the median and the 99th percentile in milliseconds. "CPU" covers
the plan and the calls. "Drawn" also waits until the device is done. Neither
has the copy back from the device or the time to show the picture.

| Scene | Quads | Software | One call each: calls, CPU, drawn | Batched: calls, CPU, drawn |
| --- | --- | --- | --- | --- |
| The yard, 320 × 180, with its lights | 275 | 3.1 / 3.5 | 277, 2.2 / 4.8, 2.5 / 5.6 | 4, 1.8 / 3.8, 2.1 / 4.3 |
| Tiles, 2,000 sprites | 2,792 | 1.6 / 2.6 | 2,792, 2.8 / 3.7, 5.0 / 7.4 | 2, 1.8 / 2.8, 4.0 / 7.0 |
| Tiles, 16,000 sprites | 16,792 | 8.7 / 12.4 | 16,792, 16.1 / 21.3, 31.5 / 45.7 | 2, 10.5 / 13.6, 24.8 / 32.8 |
| 2,000 sprites, every fourth from the other atlas | 2,792 | 1.7 / 3.0 | 2,792, 11.8 / 16.4, 12.6 / 17.7 | 1,001, 11.5 / 22.5, 12.5 / 24.3 |
| 2,000 sprites, 24 lights, 60 boxes | 2,792 | 47.1 / 51.4 | 2,793, 13.0 / 16.0, 15.8 / 18.8 | 3, 12.5 / 22.0, 15.4 / 26.7 |

The last four scenes are 640 × 360. After the warmup, the thread that draws
makes no Blood heap allocation in any of the three. What the driver and its
threads allocate is not measured. The yard has 1,000 samples, the last scene 60
and the others 300.

- **Lights and shadows** gain most. They cost work for each pixel, and software
  misses the 16.67 ms of a 60 Hz frame here.
- **Plain sprites and tiles** need no device at this size. One thread of
  software is faster than llvmpipe.
- **Batches** cut the CPU time by about a third when sprites share an atlas.
  With every fourth sprite from another atlas, 1,001 calls remain and the gain
  is gone. Pack sprites that mix into one atlas.

## Check it

```sh
blood test canvas2d nightwatch nightweb --engine native --release
blood test canvas2dgl --engine native --release --tag gl
python3 canvas2d/night/web/browser_test.py
```

The `gl` tests need EGL and OpenGL 3.3, and no display. On Ubuntu, install
`libegl1` and `libgl1-mesa-dri`. The page test needs Chrome and
[Playwright](https://playwright.dev/python/).
