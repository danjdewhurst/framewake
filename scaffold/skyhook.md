# Skyhook

The rider steps off a moving lift, misses a jump and falls. Keep the
same controls and test two fixes. Give the rider one more tick to jump,
then try moving the lift instead.

This is a headless 3D game. The level uses axis-aligned boxes. The
simulation runs at 60 ticks per second. You need Blood 0.0.25 and
Clang. All packages are in this folder. You can work offline.

## Find the missed jump

Run these commands from this project's root.

```sh
export BLOOD_OFFLINE=1
blood check
blood lint
blood test skyhook --engine native --release
blood run skyhookcli.main --release
```

Input 261 takes the rider off lift 11. A boundary is the state before
the next input. At boundary 262 the original has three ticks of jump
grace. The trial has four. The jump on input 265 comes too late for
the original. At boundary 266 only the trial is rising.

Inspect the grace counter, then look at the landing. The arguments
are the jump input, trial grace and boundary to inspect.

```sh
blood run skyhookcli.main --release -- 265 4 262
blood run skyhookcli.main --release -- 265 4 347
```

The original falls at 304. Only the trial reaches 347. The rider has
stayed still in the beacon for four ticks. Eight ticks complete docking.

## Move the lift

Keep three grace ticks and the press on input 265. Move the lift
along X just before input 261. The second argument after the switch
is a signed offset in whole centimetres. Inspect boundary 266.

```sh
blood run skyhookcli.main --release -- --shift-lift 261 5 266
blood run skyhookcli.main --release -- --shift-lift 261 3 266
```

Five centimetres gives the rider one more tick on the lift. The rider
launches on input 265 and docks at 351. Three centimetres moves the
lift but leaves every rider state unchanged. A shift of five centimetres
on input 262 would overlap the falling rider. The game rejects it.
The command discards each trial. It never edits a source file.

## Change the starting level

Keep a copy of `game/game.blood` outside the game folder.
In `Game.new`, replace the lift bounds
`box(-54000, -9000, -42000, 54000, 0, 42000)` with
`box(-52200, -9000, -42000, 55800, 0, 42000)`. Each centimetre is
360 units. Adding 1,800 to both X coordinates moves the entire lift
five centimetres from the start.

```sh
blood run skyhookcli.main --release
```

Now both flights leave the lift on input 262 and dock at 351. Restore
the source before running the original level tests again.

## Build on the game

- Change the lift path, controls and docking rule in `game/game.blood`.
- Use `game/player.blood` for timed playback and live input.
  The `approach` function in `game/player_tests.blood` rides the lift,
  presses jump once and turns towards the beacon. Its inputs come from
  elapsed time and control changes. The test checks each input against
  the route that jumps on input 264.
- See `game/flight.blood` for the replay and checkpoint code. A retry
  uses the full plan, including inputs beyond the first fall.
- See `game/edit_tests.blood` for an example of keeping both flights,
  seeking backwards and removing an edit.
- Use `Session.live(3)` in `game/session.blood` to record your own inputs.
  See `game/session_tests.blood` for playback, retry and discard examples.
- Change the report in `headless/main.blood`. The simulation has no
  terminal or display dependency.
- Find the character controller, scene storage, collision stage and
  replay under `vendor/`. Their licence is in `vendor/LICENSE`.
