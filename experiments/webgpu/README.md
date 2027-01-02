# WebGL 2 or WebGPU

Should a Framewake game draw with WebGPU? This page draws the same ticks of
[Gantry and Skyhook](../../lighting3d/README.md) with both, and takes devices away
from a game while it runs.

![After · Gantry at tick 60. The WebGPU device was lost, and WebGL 2 went on with the same tick.](lost.png)

## The decision

**WebGL 2 stays the only backend that Framewake supports. WebGPU stays this
experiment.** Nothing of it is in the engine, in a template or in an exported game.

| Question | What we found |
|---|---|
| Is it faster? | Not here. On this machine a frame took 1.2 to 1.5 times as long with WebGPU. |
| Does it need less memory? | No. The pages and textures are the same, and the graphics process of Chrome was four times as large. |
| Does it look the same? | Yes. The largest mean difference was 0.003 of 255. |
| Can every player use it? | No. Chrome gave this machine no adapter without special switches. So each game needs WebGL 2 as well. |
| What does it cost us? | A second driver, each shader twice, and each check on two devices. |

These times are from a processor that plays a graphics card. They say nothing about a
real one. Two things would open the question again:

1. Results from this page on real graphics cards, with a median frame that is at least a
   quarter shorter in one of the games.
2. A game that needs something that WebGL 2 does not have, such as compute shaders.

Until then the work goes into one renderer.

## Supported targets

| Target | WebGL 2 | WebGPU |
|---|---|---|
| Chrome on Linux x86-64, in software | Yes | Only with the switches [below](#try-it) |
| Chrome with a graphics card | Expected, see the [release checks](../qualification.md) | Not tried |
| Firefox, Safari, Edge, phones | Not tried | Not tried |
| Linux without a browser | OpenGL 3.3 | None. It would need Dawn or wgpu, see [the choices](../render3d/alternatives.md#integration-and-maintenance). |

## Try it

You need Blood 0.0.25, `wasm-ld` and a browser with WebGL 2.

```sh
bash experiments/webgpu/build.sh "$HOME/backends"
```

Open `webgpu.html`. It is one file, and it needs no server and no network.

1. Choose **Play**, and then **WebGPU** under **Backend**. If your browser cannot do it,
   the page says why. WebGL 2 goes on with the same tick.
2. Choose **Lose the device** while the game runs. Look at **Tick** and **State**.
3. Choose **Compare both**. It draws 13 ticks on each and shows where they differ.
4. **Save these results** writes them with the names of your browser and adapters. That
   file is what a decision for your hardware needs. It stays on your computer.

Add `#webgpu` to the address to start with WebGPU. On a computer without a graphics card,
start Chrome with these switches. Both backends then use the same software renderer:

```sh
google-chrome --enable-unsafe-webgpu --enable-features=Vulkan --use-vulkan=swiftshader \
    --use-angle=swiftshader --use-webgpu-adapter=swiftshader "file://$HOME/backends/webgpu.html"
```

They are for tests. Do not browse the web with them.

## How a game changes its device

Blood has the game, the camera, the list of passes and all numbers of a frame. A device
has only names for buffers and textures. When it is gone, `twin_lost` forgets those names,
and the page opens the next device. The game is not asked to do anything, so it cannot
lose a tick.

- [gpu.mjs](gpu.mjs) is a driver for WebGPU with the same calls as the one for
  [WebGL 2](../../effects3d/gl.mjs). It draws lists of triangles. It has no meshes and no
  copies between targets.
- [shaders.blood](shaders.blood) has each shader of `lighting3d` a second time, in WGSL.
  A test compares the names, types and textures of both. Only pictures can compare what
  they compute.
- A new device first has to finish a frame without a fault. Only then does it replace
  the old one.

WebGPU differs in four places that a second backend has to hide: textures begin at the
top, depth goes from 0 to 1, faults come later, and the device arrives after a promise.

## What was measured

Chrome 159 drew offline in a virtual machine with 12 processors of an AMD Ryzen 7 3800X
and no graphics card. Both backends used SwiftShader through Vulkan. Each row is for 13
ticks of a recording, at 800 by 450, with three frames at each. Each one waits until the device has
drawn. Times are milliseconds.

| Game and quality | Device | First frame | Median frame | Slowest | Page |
|---|---:|---:|---:|---:|---:|
| Gantry, High | 4.0 / 3.5 | 181.2 / 248.4 | 82.5 / 102.4 | 100.1 / 115.0 | 1.7 / 1.8 |
| Gantry, Standard | 4.0 / 1.9 | 158.1 / 202.4 | 65.4 / 81.4 | 70.5 / 93.5 | 1.4 / 1.8 |
| Gantry, Direct | 3.9 / 1.6 | 125.9 / 148.2 | 51.9 / 77.1 | 58.8 / 82.5 | 0.7 / 1.1 |
| Skyhook, High | 3.9 / 1.8 | 140.0 / 165.1 | 38.8 / 48.2 | 44.6 / 54.5 | 1.1 / 0.8 |
| Skyhook, Standard | 3.8 / 1.8 | 111.4 / 136.3 | 25.4 / 31.3 | 29.6 / 37.4 | 1.0 / 0.7 |
| Skyhook, Direct | 4.0 / 1.6 | 70.6 / 89.9 | 21.5 / 27.0 | 23.7 / 30.1 | 0.5 / 0.5 |

The first number is WebGL 2 and the second one WebGPU. "First frame" has the shaders in
it. "Page" is the work before the device begins. No WebGPU page could cache its shaders,
as the test always starts a new browser.

| After all 240 ticks of Gantry in High | WebGL 2 | WebGPU |
|---|---:|---:|
| Graphics process of Chrome | about 150 MB | about 600 MB |
| Process of the page | 47 MB | 47 MB |
| Textures | 4.99 MiB | 4.99 MiB |
| Upload for a frame of the comparison | 1.61 MiB | 1.61 MiB |
| Features that the browser lists | 31 | 21 |

The WebGPU half adds 12 kB of driver and 12 kB of shader text to the page.

## Check it

```sh
bash experiments/webgpu/build.sh --check "$HOME/backends-check"
```

This needs Chrome, and Python 3.10 or later with Playwright. It takes about eight
minutes. In both games it:

- compares 13 pictures in each of three qualities, and sees that another quality is not
  the same picture
- loses a WebGPU device with the button, ends the graphics process of the browser, and
  loses a WebGL 2 context, each while the game runs. Every tick is made once and in
  order. The state at the end and the last picture are those of a run without a loss.

In Gantry it also refuses WebGPU in six ways: no adapter, no WebGPU in the browser, no
device, no context for the canvas, a shader with a fault and no memory. Each one gives
WebGL 2 and the same game. With no device at all, the game goes on without a picture.
Then it uses the page with keys and touch at five window sizes. CI runs the parts that
need no browser.

## Limits

- No real graphics card was tried, so nothing here says how fast WebGPU is on one.
- Only the boxes, lights and filters of `lighting3d` were compared. Characters, particles,
  regions, water and the mirror of [Signal](../signal/README.md) have no WGSL.
- The largest difference in one channel was 168 of 255, in single pixels where an edge
  falls between two pixels.
- Memory of a graphics card was not measured. No browser tells a page about it.
