# Blood Rush

Blood Rush is an experimental first-person game in a foundry. One drone
locks onto your position. Shoot it or dodge its shot. A replacement
comes back from another angle. The clock runs for five minutes.

## Play offline

From the repository root on Linux, use Bash, Blood 0.0.25, Clang,
`wasm-ld`, Python 3.10 or later and an executable cache directory.
Choose a new output directory.

```sh
bash experiments/bloodrush/build.sh --web ../foundry
```

Open `../foundry/bloodrush.html` in Chrome with WebGL 2 and WebAssembly
enabled. You can disconnect before opening the file. It includes the
game, effects, font and credits. Keep `NOTICES.txt` with it when sharing.

### Change the outcome

1. Start a run and stand still. At tick 409 the fourth hit ends your run.
2. Select **Rewind**. Let the recording roll back three seconds to tick
   229. You have 50 HP.
3. Select **Take control**, press **3** for the rail gun and press **F**
   without moving your aim. The first drone bursts. Your score reaches
   100. Dodge or shoot the next one.
4. Press **P** to pause. Select **Watch original** to see the first run
   end at tick 409. Select **Back** to return to your retry.

The game keeps one original and one retry in memory. Rewind is a preview.
Back cancels it. Taking control again replaces the retry from the
selected tick onward. Starting a new run after confirmation, reloading
the page or closing it clears both runs.

## Controls

| Action | Keyboard and mouse | Touch |
| --- | --- | --- |
| Move and jump | WASD and Space | Left stick and Jump |
| Aim | Mouse, drag without pointer lock or use the arrows | Swipe the arena |
| Fire | Left mouse button or F | Fire |
| Switch | 1 Pulse, 2 Scatter, 3 Rail or the wheel | Swap |
| Pause | P or Escape | Pause |

The pulse gun fires quickly. Scatter covers a wider angle and does more
damage up close. Rail can destroy the first drone in one shot at the
starting damage setting. Move more than 1.2 metres after the red warning
to dodge a locked shot.

Pause to change run speed or shot damage. The next input records the
new settings. A recording uses the settings from its own inputs, even
if the retry uses different ones.

## Check the recording

Run the native and WebAssembly checks with Node.js 24. The browser
checks also require Playwright for Python and Google Chrome.

```sh
bash experiments/bloodrush/build.sh --check
python3 -EB experiments/bloodrush/browser_test.py "$PWD/../foundry/bloodrush.html"
python3 -EB experiments/bloodrush/audio_test.py "$PWD/../foundry/bloodrush.html"
```

Blood advances the world at 60 ticks per second. The host carries late
ticks forward and applies up to eight per frame. The tests compare the
same inputs across different frame schedules and seek through the
original after taking control. The browser checks use a controlled
clock, simulated touch input, a WebGL context loss and a 48 kHz offline
audio mix. They do not measure physical output latency or frame rate.

The arena tests run outside the 2D workspace. This first version has
one active drone and a flat floor. It has no score history across runs.

## Compare recorded frames

Follow the [steel material test](../material3d/README.md) to replay the
same approach, shot and wall close-up with two renderers. The probe uses
the packed player and replaces its menu and controls with recorded input.
It captures the world and gun without the HTML overlays.
