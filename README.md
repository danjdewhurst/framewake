<h1 align="center"><img src="site/cube.svg" width="21" alt=""> Framewake</h1>

<p align="center">A game engine in Blood. Rewind to a bug, try a fix and keep the original run.</p>

<p align="center">
  <a href="https://framewake.ddewhurst.com/play/blood-rush/"><strong>Play Blood Rush</strong></a> ·
  <a href="https://framewake.ddewhurst.com/play/">Browse games</a> ·
  <a href="#quick-start">Quick&nbsp;start</a> ·
  <a href="docs/README.md">Documentation</a>
</p>

<p><a href="https://framewake.ddewhurst.com/play/blood-rush/"><picture><source media="(prefers-reduced-motion: reduce)" srcset=".github/blood-rush.png"><img src=".github/blood-rush.webp" width="100%" alt="A drone ends the run. The player rewinds three seconds, takes control and shoots first. Play Blood Rush."></picture></a></p>

**Blood Rush is an experimental 3D shooter.** Framewake targets 2D for 1.0. The API can still change.

Start a run and stand still until you lose. Choose **Rewind** and wait for **Tick 229 / 409 · 50 HP**. Choose **Take control**. Keep your aim steady and press **3**, then **F** to fire the rail gun. Press **P** and choose **Compare runs** to find the first change in score or health.

[Sample run](https://github.com/danjdewhurst/framewake/releases/download/bloodrush-v0.4.1/foundry-retry.fwru) · [Controls](experiments/bloodrush/README.md#controls) · [Offline download and notices](https://github.com/danjdewhurst/framewake/releases/tag/bloodrush-v0.4.1)

<!-- Keep older GitHub bookmarks beside the corresponding guides. -->
<a name="try-framewake-studio"></a>
<a name="fix-a-jump"></a>
<a name="repair-a-missed-jump"></a>

## Try a different jump

Open [Framewake Studio](https://framewake.ddewhurst.com/play/studio/). The player presses Jump two ticks too late. Turn on **Ghost** and choose **Position Y differs** to see how a few extra ticks of jump grace change the landing.

Set **Jump grace** to `0` in **Trial**. Press Enter and both players fall. Choose **Undo** to restore the fix. [Follow the jump tick by tick](docs/play.md#try-framewake-studio).

To try a different input under the same rules, open [Motion](https://framewake.ddewhurst.com/play/motion/). Choose **Example**. [Stop moving for one tick](docs/movement.md#change-the-approach) before the jump. See why the player can now launch from the edge.

From a [local Studio build](studio/README.md#build), choose **Export → Problem report** to [reproduce both runs offline](docs/authoring.md#review-a-studio-problem-report). Use [live control](live/README.md) to step through a recording or [try a new game build](rebuild/README.md) without losing the paused process.

In the same local build, choose [**Game projects**](studio/PROJECTS.md) to inspect Mote and Crossing. Pause when a lantern lights or the courier leaves a pier. Try a change and save both runs together. [Explain a tick and export evidence](studio/PROJECTS.md#explain-a-tick-and-export-evidence) in Studio or [use `wake studio` offline](docs/authoring.md#investigate-a-studio-game-project).

Choose [**Scene builder**](studio/LEVELS.md) to start a blank 2D project. Reuse [nested templates](studio/LEVELS.md#change-every-door-except-one), keep local overrides and replay an earlier playtest after the level changes. [Check your edits](studio/LEVELS.md#check-edits-before-you-save-them) against kept playtests before you save. Save the complete project offline. [Merge the changes of two designers](docs/merging.md), and look at each conflict before you choose.

[Embed a recording in your own page](embed/README.md) or search an offline catalogue of four games. Compare the jump input at tick 29 and the courier's height at boundary 30.

For a 3D jump, [open Studio 3D offline](experiments/studio3d/README.md).
Compare two runs of Relay, replace a deck and export a playable level.
See [3D compatibility and release checks](experiments/qualification.md)
before choosing a target.

<a name="start-your-own-game"></a>

## Build with Framewake

- **Find the first difference.** [Trace an early shipment in a new game](scaffold/latch/README.md). Compare inputs and game state one tick at a time, even when the two runs end with the same score.
- **Test without a screen.** Use the same simulation in a game window and in a command-line test. The simulation clock runs independently of the display.
- **Own the project.** [Create a game](docs/getting-started.md#start-your-own-game) with local Blood source, engine packages and tests. Play and edit offline. [Open it in Studio](docs/getting-started.md#open-your-own-game-in-studio) next to the built-in games.

## Quick start

On Linux x86-64, install [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25), Clang and Git. Run the [two-second flight](example/main.blood) without a display.

```sh
git clone https://github.com/danjdewhurst/framewake.git
cd framewake
blood run flight.main --release
```

At 30, 60 and 144 Hz, the pilot finishes at `(90, 225)` after 120 ticks. The example checks both serial and parallel movement.

Run `blood run patrol.main --release -- inspect 3` to [inspect two guards at a closed gate](docs/decisions.md). Follow their target choice, state changes and signals without a display.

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

## Examples

| Play in your browser | What to try | Source |
| --- | --- | --- |
| [Blood Rush](https://framewake.ddewhurst.com/play/blood-rush/) | Replay the same fight with weaker shots. | [Code](https://github.com/danjdewhurst/framewake/tree/bloodrush-v0.4.1/experiments/bloodrush) |
| [Framewake Studio](https://framewake.ddewhurst.com/play/studio/) | Change jump grace and compare both landings. | [Code](https://github.com/danjdewhurst/framewake/tree/v0.42.0/studio) |
| [Windpost](https://framewake.ddewhurst.com/play/windpost/) | Repair a ledge and replay the delivery. | [Code](https://github.com/danjdewhurst/framewake/tree/v0.42.0/windpost) |
| [Firefly](https://framewake.ddewhurst.com/play/firefly/) | Step back one tick before a collision. | [Code](https://github.com/danjdewhurst/framewake/tree/v0.42.0/starter) |
| [Tidewatch](https://framewake.ddewhurst.com/play/tidewatch/) | Collect three lanterns and undo a turn. | [Code](https://github.com/danjdewhurst/framewake/tree/v0.42.0/tidewatch) |
| [Crossing](https://framewake.ddewhurst.com/play/crossing/) | Jump across the platforms to the beacon. | [Code](https://github.com/danjdewhurst/framewake/tree/v0.42.0/crossing) |
| [Ledges](https://framewake.ddewhurst.com/play/ledges/) | Check when an early jump takes effect. | [Code](https://github.com/danjdewhurst/framewake/tree/v0.42.0/ledges) |
| [Mote](https://framewake.ddewhurst.com/play/mote/) | Light the lanterns over the pond. | [Code](https://github.com/danjdewhurst/framewake/tree/v0.42.0/minimal) |
| [Motion](https://framewake.ddewhurst.com/play/motion/) | Stop moving for one tick and land the jump. | [Code](https://github.com/danjdewhurst/framewake/tree/v0.42.0/motion) |

<a name="roadmap"></a>

## Go further

[Play Beacon Bay offline](actions/README.md) on Linux or in a browser. Remap a controller, light three buoys and replay the run on the other device.

[Mix the night ferry](mix/README.md). Move between bells, preview a change to the radio calls and save the mix or render a stereo WAV.

[Take a player through a door and back](docs/scenes.md) in Mote and Crossing. Build the offline page from this checkout, try a different route and return to the original recording.

See the [development roadmap](docs/README.md#roadmap) for 3D, editor and platform plans and the 2D release checks.

[Example guides](docs/play.md) · [Record a run](docs/crossing-tour.md) · [Inspect a missed jump](docs/authoring.md) · [Engine guide](docs/engine-guide.md) · [2D release checklist](docs/stability.md) · [Offline downloads](https://framewake.ddewhurst.com/releases/)

<a name="contributing"></a>
<a name="licence"></a>

[Contribute](CONTRIBUTING.md) · [Report a security issue privately](SECURITY.md) · [MIT licence](LICENSE)
