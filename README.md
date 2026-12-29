<h1 align="center"><img src="site/cube.svg" width="21" alt=""> Framewake</h1>

<p align="center">A game engine in Blood. Rewind to a bug, try a fix and keep the original run.</p>

<p align="center">
  <a href="https://github.com/danjdewhurst/framewake/releases/download/bloodrush-v0.1.0/bloodrush.html"><strong>Download Blood Rush</strong></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/README.md">Docs</a>
</p>

<a href="https://github.com/danjdewhurst/framewake/releases/download/bloodrush-v0.1.0/bloodrush.html"><picture>
  <source media="(prefers-reduced-motion: reduce)" srcset=".github/blood-rush.png">
  <img src=".github/blood-rush.webp" width="100%" alt="In Blood Rush, a drone ends the run. The player rewinds three seconds, takes control and shoots first.">
</picture></a>

Open [the HTML file](https://github.com/danjdewhurst/framewake/releases/download/bloodrush-v0.1.0/bloodrush.html) offline in Chrome. Start a run and stand still until you lose. Choose **Rewind**, then **Take control**. Without moving your aim, press **3** for the rail gun, then **F** to fire. Press **P** and choose **Watch original** to see your first run. [Full controls](experiments/bloodrush/README.md#controls)

Blood Rush is an experimental 3D shooter. Framewake targets 2D for 1.0. The API can still change.

<!-- Keep older GitHub bookmarks beside the corresponding guides. -->
<a name="try-framewake-studio"></a>
<a name="fix-a-jump"></a>
<a name="repair-a-missed-jump"></a>

## Try a different jump

Open [Framewake Studio](https://github.com/danjdewhurst/framewake/releases/download/v0.39.0/framewake.html) offline. The player presses Jump two ticks too late. Turn on **Ghost** and choose **Position Y differs** to see how a few extra ticks of jump grace change the landing.

Set **Jump grace** to `0` in **Trial**. Press Enter and both players fall. Choose **Undo** to restore the fix. [Follow the jump tick by tick](docs/play.md#try-framewake-studio).

<a name="start-your-own-game"></a>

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

<a name="compare-a-flight-in-mote"></a>
<a name="repair-a-route-in-windpost"></a>
<a name="retry-a-flight-in-firefly"></a>
<a name="try-a-blood-rule-on-the-same-flight"></a>
<a name="play-tidewatch"></a>
<a name="play-crossing-offline"></a>
<a name="play-crossing-on-linux"></a>
<a name="inspect-and-edit-recordings-from-the-command-line"></a>
<a name="capture-a-frame-and-sound-effects"></a>
<a name="rewind-a-flight"></a>
<a name="engine-guide"></a>
<a name="find-a-collision-between-snapshots"></a>
<a name="test-a-one-pixel-landing"></a>
<a name="inspect-a-saved-jump"></a>
<a name="try-a-code-change-without-restarting"></a>
<a name="tests-and-benchmarks"></a>
<a name="roadmap"></a>

## Go further

[Play the examples](docs/play.md) · [Record a run](docs/crossing-tour.md) · [Inspect a missed jump](docs/authoring.md) · [Engine guide](docs/engine-guide.md) · [2D release checklist](docs/stability.md) · [Latest release](https://framewake.ddewhurst.com/releases/)

<a name="contributing"></a>
<a name="licence"></a>

[Contribute](CONTRIBUTING.md) · [Report a security issue privately](SECURITY.md) · [MIT licence](LICENSE)
