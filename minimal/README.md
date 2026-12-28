# Mote

Guide a spirit across a pond. Light all three lanterns in any order.
Each lantern lights when you come within eight pixels of its centre.

## Run the demo

Use Blood 0.0.25 and Clang. Run commands from the generated project root.
In a Framewake checkout, run them from the repository root and prefix the
source paths below with `minimal/`.

```sh
blood run demo.main --release
```

This needs no display or SDL. The demo follows a fixed route, saves the
state at tick 120 and replays the last four inputs in memory. It prints

```text
All lamps lit at tick 124. Replay from tick 120 matched the final state.
```

## Play

On Linux x86-64 with the SDL2 runtime and a display, run

```sh
blood run moteplay.main --release
```

Move with the arrow keys or WASD. Press R to restart or Escape to quit.
The game pauses when the window loses focus. To test the same route
through SDL without a display, run

```sh
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy blood run moteplay.main --release -- --smoke
```

## Move the last lantern

Open `game/game.blood`. In `lamp`, change the last centre from
`x: 280, y: 48` to `x: 284, y: 48`. Run the demo again. It exits with
status 1 and no success message. At tick 124 the spirit is at (272, 48),
twelve pixels away. It moves two pixels right per tick.

Change `DEMO_TICKS` from `124` to `126` in the same file. Run

```sh
blood run demo.main --release
```

The last lantern now lights at tick 126. The replay still matches.
In `headless/main_tests.blood`, change the tick in the test name and
assertion from `124` to `126` and the expected X position from `272` to
`276`. Check the route at 30, 60 and 144 frames per second.

```sh
blood test --engine native -k demo.
```

To undo the exercise, restore the original values in both files.

## Where to edit next

- `game/game.blood` defines movement, lamp positions and demo inputs.
- `scene/paint.blood` draws the pond from the current game state.
- `controls/player.blood` turns key events and elapsed time into ticks.
- `headless/main.blood` checks the final state without opening a window.

The generated project includes the engine and desktop dependencies in
`vendor/`. Their licence is in `vendor/LICENSE`.
