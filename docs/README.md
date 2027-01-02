# Documentation

Use the same Blood simulation in a browser, an SDL window or a test without a display. The API can change before 1.0. The [2D release checklist](stability.md) tracks compatibility, offline use and performance. [3D work](../experiments/README.md) is experimental.

## Quick start

[Try the editor and games](play.md) with one offline HTML download. To make a game, [install Blood and run the first example](getting-started.md#quick-start). A new project includes local engine packages and tests.

### Start your own game

[Create an editable project](getting-started.md#start-your-own-game) from the Linux download or build the generator from source. Use an empty destination. See the [project templates](../scaffold/README.md) and [upgrade instructions](../release/README.md#upgrade-an-edited-2d-game).

[Start from a blank project](../scaffold/latch/README.md). Find out why a
parcel went through a closed gate, try a rule change and save a regression test.

[Open your own game in Studio](getting-started.md#open-your-own-game-in-studio).
Start with Sled, keep a failure as a test and export one offline page.

[Save player progress](../saves/README.md) in named slots on desktop and offline web. Try a migration and recover a damaged slot.

## Build menus and dialogue

[Play the lamp pond](../menus/README.md) with a keyboard, finger or
controller. Change its language and text size, then build a menu of your own.
[Translate messages and draw them](../typeset/README.md) in Arabic, Hebrew,
Japanese, Cyrillic and Latin scripts.

## Frame a 2D scene

[Follow a walker through a forest](../view2d/README.md) with camera shots,
parallax layers and seeded particles. Edit them in Studio, then turn every
effect off and compare the two runs.

## Find a slow tick

[Capture 600 ticks of a flock](../traces/README.md) with a slow tick, a slow
draw or a burst of allocations. Open the spike at its tick and compare the run
with a clean one.

## Light a dark yard

[Play Nightwatch](../canvas2d/README.md) with lights, shadows and a flame shader
that you can edit. Turn the lights off or lose the graphics device, and the same
ticks still give the same state.

## Try Framewake Studio

[Compare the two jumps](play.md#try-framewake-studio) that ship with Studio. Jump grace changes how long the player can still jump after leaving a platform. Adjust it, take control of the trial and discard it to return to the recording.

[Inspect Mote and Crossing in one local Studio build](../studio/PROJECTS.md).
Pause on a field change or event, try an edit and save both recordings.
[Run the same investigation from a terminal](authoring.md#investigate-a-studio-game-project)
and export the recordings, decisions and frames.

[Paint a layered map in Studio Terrain](../studio/TERRAIN.md). Slice a sheet,
pack a sprite atlas and check the runner's landing on a one-way bridge.

[Animate a character and branch across a hit](../studio/ANIMATION.md),
[direct a replay clip](../studio/EDITOR.md#direct-a-replay),
[report a problem](authoring.md#review-a-studio-problem-report),
[try a different build](../rebuild/README.md) or
[generate artwork and sound](procedural.md) in a local checkout.

## Compare a flight in Mote

[Replay a route](play.md#compare-a-flight-in-mote) and move a lantern. Look for the first changed position and the first changed light. The paths can meet again before the end.

## Repair a route in Windpost

[Stop at a missed jump](play.md#repair-a-route-in-windpost) and inspect the terrain, the press and the landing. [Trace the same input without a display](authoring.md).

## Retry a flight in Firefly

[Change one movement rule](play.md#retry-a-flight-in-firefly) and replay the same controls. Save the original and the trial separately.

### Try a Blood rule on the same flight

[Inspect the saved Firefly comparison](play.md#try-a-blood-rule-on-the-same-flight) to see the trial rise two pixels at boundary 138.

## Play Tidewatch

[Step through a turn](play.md#play-tidewatch) and inspect the board before choosing a different move.

## Play Crossing offline

[Reach the beacon in a browser](crossing-tour.md#play-crossing-offline) with touch or a keyboard. Save the controls for a replay.

## Play Crossing on Linux

[Build the SDL player](crossing-tour.md#play-crossing-on-linux) and open a recording from the command line.

## Fix a jump

[Change a jump in Crossing](crossing-tour.md#fix-a-jump). Inspect and edit a recording, capture a frame and check sound effects.

### Inspect and edit recordings from the command line

[Replay a Crossing file](crossing-tour.md#inspect-and-edit-recordings-from-the-command-line) and check the state before and after a press.

### Capture a frame and sound effects

[Export an image and audio](crossing-tour.md#capture-a-frame-and-sound-effects) without a display or speakers.
[Inspect the first sound difference in Studio](../studio/EDITOR.md#inspect-a-sound),
[generate jumps and impacts](foley.md) or
[import Bloodsynth effects into Windpost](../windpost/README.md#import-bloodsynth-sound-effects).
[Browse and reimport project assets](../assettool/README.md) to see which
packs use a file and keep its credits when you move it.

### Export a game for three targets

[Build named presets](../profiles/README.md) in Studio or the CLI.
Replay the same two-level routes headless, in an SDL window or in one
offline HTML file. Cancel a pending replacement before it changes the game.

## Rewind a flight

[Branch the flight example](engine-guide.md#rewind-a-flight) in Blood. Replace future input on a copy and compare each shared world state.

## Engine guide

[Browse the engine by task](engine-guide.md#engine-guide). Start with the [clock](../engine/clock.blood), [input](input.md), [replay](replay.md), [pathfinding](grid.md) or [sound](cues.md).

### Find a collision between snapshots

[Check the path during a tick](engine-guide.md#find-a-collision-between-snapshots) when two aircraft pass through each other.

### Test a one-pixel landing

[Open Ledge lab](engine-guide.md#test-a-one-pixel-landing) to see how moving a platform by one pixel changes a landing.

### Inspect a saved jump

[Use Motion](engine-guide.md#inspect-a-saved-jump) to check a character's position and support one tick at a time.

### Repair a missed jump

[Replay a failed press](engine-guide.md#repair-a-missed-jump) with one extra tick of jump grace.

### Try a code change without restarting

[Rebuild a trusted local movement rule](engine-guide.md#try-a-code-change-without-restarting) in a paused flight on Linux.

## Inspect game-owned state

[Inspect Mote and Crossing](inspection.md) with the same offline tool.
Pick an entity, apply several edits together and compare the next tick.

## Change levels during play

[Follow two recorded round trips](scenes.md) in Mote and Crossing.
Prepare a level, cancel or enter it, then try the return journey on a branch.

## Search the 2D API

[Find a name or a working example](authoring.md#search-the-2d-api) in the checkout. Try a fixed clock, a replay branch, drawing or stale entity handles.

## Tests and benchmarks

[Run the verification commands](engine-guide.md#tests-and-benchmarks), [measure a flight](flight-benchmark.md) or [build the release](../release/README.md).

## Roadmap

The [development roadmap](https://github.com/danjdewhurst/framewake/issues/382)
lists the open work. This checkout already includes the
[shared 3D renderer](../renderer3d/README.md), [game state inspection](inspection.md)
and [asset management](../assettool/README.md). We compare rendering with Three.js,
authoring with Unity and Godot, and advanced graphics and animation with
Unreal Engine. The planned [third-person game](https://github.com/danjdewhurst/framewake/issues/424)
will test these workflows from an empty project to a playable build.

The [1.0 checklist](stability.md) covers the 2D engine and tools independently.
See [3D compatibility](../experiments/qualification.md) and the
[authoring experiments](authoring.md#evidence-for-authoring-tools) for
current capabilities and limits.

## Contributing

Read the [contribution guide](../CONTRIBUTING.md) and [report security issues privately](../SECURITY.md).

## Licence

[MIT](../LICENSE) © 2026 Daniel Dewhurst
