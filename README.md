<h1 align="center"><img src="site/cube.svg" width="31" alt=""> Framewake</h1>

<p align="center">A game engine in Blood. Rewind to a bug, try a fix and keep the original run.</p>

<p align="center">
  <a href="https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/framewake.html"><strong>Play Studio (2D)</strong></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/README.md">Docs</a>
</p>

![A drone closes in across Foundry 07 in Blood Rush, an experimental Framewake shooter](.github/blood-rush.png)

*Blood Rush, an experimental 3D shooter in development. Framewake targets 2D for 1.0.*

## Try a different jump

Open the [Studio download](https://github.com/danjdewhurst/framewake/releases/download/v0.38.0/framewake.html) in a browser. It runs offline. The player presses Jump two ticks after walking off a platform. With the same inputs, one run ends in a fall and the other clears the gap.

1. Turn on **Ghost** and choose **Left platform**. The two players are still in the same place.
2. Choose **Jump pressed**. The trial allows a jump for a few extra ticks after leaving the edge.
3. Set **Jump grace** to `0` in **Trial**. Both players fall. Undo the change to see the successful jump again.

The recording lets you test the rule without having to repeat the timing by hand. You can also **Take control** at the missed jump and try a different input. **Discard** returns to the recording.

## Build with Framewake

- **Find the first difference.** Compare positions, inputs and game state one tick at a time, even when the two runs end in the same place.
- **Test without a screen.** Use the same simulation in a game window and in a command-line test. The simulation clock runs independently of the display.
- **Own the project.** [Create a game](docs/getting-started.md#start-your-own-game) with local Blood source, engine packages and tests. Play and edit offline.

## Quick start

On Linux x86-64, install [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25), Clang and Git. Run the [two-second flight](example/main.blood) without a display.

```sh
git clone https://github.com/danjdewhurst/framewake.git
cd framewake
blood run flight.main --release
```

At 30, 60 and 144 Hz, the pilot finishes at `(90, 225)` after 120 ticks. The example checks both serial and parallel movement.

## Go further

[Play the examples](docs/play.md) · [Inspect a missed jump](docs/authoring.md) · [Engine guide](docs/engine-guide.md) · [2D release checklist](docs/stability.md) · [Latest release](https://framewake.ddewhurst.com/releases/)

[Contribute](CONTRIBUTING.md) · [Report a security issue privately](SECURITY.md) · [MIT licence](LICENSE)
