# Relay

Restore power to a tidal station. Step on two pressure plates, raise the
bridge, jump the last gap and reach the green beacon. This experimental
first-person game runs from a local HTML file. It uses the public Blood
controller, collision stage, clock and replay packages.

![After — Relay at the first pressure plate](after/desktop.png)

## Play offline

From the repository root on Linux, use Blood 0.0.25, Bash, GNU coreutils
and `wasm-ld`. Choose an unused output directory.

```sh
bash experiments/relay/build.sh --web ../tidal-station
```

Open `../tidal-station/relay.html` in Chrome with WebAssembly and WebGL 2.
Keep `NOTICES.txt` alongside it when sharing. No server is needed.

- Choose **Play**. Move with WASD, the arrow keys or the touch controls.
  Press Space or tap **Jump** to launch. The camera always faces the
  beacon. On the map your position is white and unused plates are gold.
- Step on the left plate. Wait for the bridge to rise. Cross the centre
  of the bridge and step on the right plate. Run forward and jump from
  the yellow stripes. The plates stay active once pressed.
- Press **P** or use **Pause** to stop. Drag the timeline to rewind.
  **Replay** follows recorded controls to the end. **Take control** starts
  a separate retry from a past boundary. **Discard** returns to the
  paused original. **Solution** plays a complete sample.
- **New run** clears all in-memory recordings. Closing the page also
  clears them. Each live run is limited to five minutes at 60 Hz.
  Samples preserve the live run. Selecting another sample replaces the
  previous sample and any open trial.

## Investigate a fall

Choose **Late jump**. The courier walks off the second deck on input
334. The press on input 339 misses with three ticks of grace. The
courier falls at boundary 369.

Leave **Grace** at 5 and choose **Test rule**. Select **First position
change**. The same press launches the courier and first changes position
at boundary 340. Compare only the shared interval. The trial is still
airborne when the inputs end at 369. It has no recorded landing.
**Discard** returns to the original fall. Choose **Back to run** to
restore your live recording.

![After — the trial launches at boundary 340](after/trial.png)

## How it works

[Game.step](game.blood) moves the bridge and door with the actor.
Ground contacts and sensor hits latch the switches. [Player](player.blood)
reserves a checkpoint every 120 ticks. A seek restores a scratch stage,
replays the suffix and swaps it into view after validation. A rule trial
rebuilds its own history from boundary zero. A retry copies the selected
prefix. The host holds opaque handles to each run.

The [web host](player.js) maps keys and touch events to input masks.
The [renderer](scene.js) reads all eight boxes from Blood, adds decorative
structures and draws one instanced mesh. Graphics context loss pauses the
run. The player rebuilds graphics resources on restoration. No WebGL
resources enter the checkpoints.

## Verify

```sh
bash experiments/relay/build.sh --check
```

This also needs Clang, Chrome, uv and a cached Python Playwright package.
The check runs Blood check, lint and native development and release tests.
It compares native forward playback against reverse seeks in the offline
Wasm player. Each observation has 72 words covering the actor, box bounds,
incoming controls, contact and jump fields, progress and cursor. The
solution covers boundaries 0–411. The fall and five-tick trial both cover
0–369. The browser check also exercises input, pause, focus loss, trial
discard, taking control, simulated context loss and responsive layouts.

[After on a narrow screen](after/mobile.png). Emulated touch and a
software renderer cannot establish physical device performance.
