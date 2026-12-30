# Blood Rush

Blood Rush is an experimental first-person game in a foundry. One drone
locks onto your position. Shoot it or dodge its shot. A replacement
comes back from another angle. The clock runs for five minutes.

The optional [foundryview](foundryview/package.blood) package presents a live
game session in the [shared 3D viewer](../lookout/README.md#use-the-game-interfaces).
It supports both camera projections and object picking.

## Play offline

Download `bloodrush.html` and `foundry-retry.fwru` from the
[0.4.1 preview](https://github.com/danjdewhurst/framewake/releases/tag/bloodrush-v0.4.1).
Open the HTML in Chrome. Choose **Open run** and select the
`.fwru` file. At tick 409 the retry has
50 HP and 100 points. Choose **Watch original** to see the first
attempt end with zero HP, then **Back** to return to the retry.

### Compare two runs

With the sample open, choose **Compare runs**.
The first button and weapon changes occur at
tick 229. The first state and score changes follow at boundary 230.
Select the health change to see the original with 25 HP at boundary 313.
Choose **View take 02** to see 50 HP at the same boundary.

Use the slider to inspect the shared part of both runs. Anything after
the shorter run is unknown. **Back** returns to the list of changes.
Press Escape again to return to your run. Neither recording changes.
For your own game, pause after you have taken control of a rewind.

### Build from source

Build on Linux with Bash, Blood 0.0.25, Clang, `wasm-ld` and an
executable cache directory. The Blood packer bundles the shaders, code,
font and notices offline. Choose a new output directory and run this
command from the repository root.

```sh
bash experiments/bloodrush/build.sh --web ../foundry
```

Open `../foundry/bloodrush.html` in Chrome with WebGL 2 and WebAssembly
enabled. You can disconnect before opening the file. It includes the
game, effects, font and credits. Keep `NOTICES.txt` with it when sharing.

### Try coated armour and engine lights

Build the local player above. Append `?lighting=coated` to the HTML file
URL in Chrome. Remove the query and reopen the file for standard lighting.
Save your run before reloading. To compare, open the same recording and
select the same boundary in both players.

The optional shader uses the steel shader's GGX direct lighting and
Schlick Fresnel on the drone and weapon. The sky and horizon reflections
are approximate. The red lens and cyan engines light nearby armour.
The two engines also cast light onto the brushed floor. Each jet uses a
downward cosine distribution, inverse-square attenuation and a broad
reflection that follows the steel normal. Contributions fade to zero by
four metres. The lamps turn with the drone and disappear on the first
boundary after a kill. They use the recorded pose and add no render pass,
texture or saved state. They do not trace occlusion through geometry.

Run both probes from the repository root. Choose unused output directories.
On a host without a physical WebGL 2 device add `--swiftshader` to both.

```sh
probe=experiments/bloodrush/frames.py
game=../foundry/bloodrush.html
python3 -EB "$probe" "$game" ../standard --measure --check-light
python3 -EB "$probe" "$game" ../coated --measure --check-light --coated --against ../standard/run.json
```

Compare `043.png` in each directory. The coated probe checks for red
light near the lens and blue light on the floor at boundary 43. It
omits the gun in a separate check at boundary 44. With the drone gone,
the two world images must agree within one level per 8-bit channel.

On a shared Ryzen 7 3800X VM with Chrome 159.0.8154.112 and Vulkan
SwiftShader, Blood 0.0.25 release Wasm reproduced the same 108 states
and 216 camera headers. At 640 × 360 after 14 warmup frames, WebGL
timer queries across 108 world and weapon draws gave a median of 53.1 ms
for standard lighting and 59.1 ms for coated lighting. The p99 values
were 95.9 and 83.7 ms. The measurement excludes seeking, pixel readback
and the HTML overlay. These single software runs show a higher median
cost. They cannot establish a change in tail latency or predict performance
on a physical GPU. Standard lighting remains the default.

### Try a rule in the browser

Open the sample in the download or local build. Choose **Test a rule**.
The editor selects **Take 02** and the first changed input, tick 229.
Its recorded damage is 25. Leave **Damage** at 10 and choose **Run test**.

The score changes at boundary 230. Select **First health change** to
see 50 HP at boundary 313. Choose **View trial** to see 25 HP instead.
The weaker shot leaves the drone alive. The trial ends with zero HP
at boundary 409.

Choose **Back** to return to the results. **Save trial** downloads a
new recording with the selected source as Original and the experiment
as Take 02. **Discard** returns to the editor. **Back** there restores
your paused run, including any speed or damage changes you had queued.

You can use any recorded input tick, even without a retry. **Speed**
takes whole centimetres per second. The trial fixes just the selected
setting from that tick onward. If it ends sooner, the remaining ticks
are unknown. No input is added if the player survives longer.

### Replay one rule on Linux

Use Bash, Blood 0.0.25 and Clang with an executable cache. This build
works offline without a Wasm linker or browser. Download
[the sample](https://github.com/danjdewhurst/framewake/releases/download/bloodrush-v0.4.1/foundry-retry.fwru)
into the repository root. Choose unused output names.

```sh
bash experiments/bloodrush/build.sh --cli ../foundry-tools
../foundry-tools/trials --compare foundry-retry.fwru
../foundry-tools/trials --retune foundry-retry.fwru retry 229 damage 10 weak.fwru
../foundry-tools/trials --compare weak.fwru
```

The sample compares an idle run with a retry that fires at tick 229.
The second command to the tool keeps that retry as the new original
and replays its controls with weaker shots from tick 229. Open
`weak.fwru` in the player. At boundary 230 the original scores 100
points and the trial scores none. At 313 the original has 50 HP and the
trial has 25 HP.

Use `original` or `retry` to choose the source. Enter the zero-based tick
of a recorded input and a new `speed` (400–1400) or `damage` (10–50).
The file keeps both runs. Save to a fresh path. On a write error discard
the incomplete output. The source file stays intact.

`--compare` prints JSON. `compared_through` includes that boundary.
`unmatched_a` and `unmatched_b` count extra ticks beyond it.
`input` gives the first changed tick and its [field mask](#compare-a-retry-with-the-original).
`worlds` gives the first, last and total count of different boundaries.
`hp` and `score` give the first different boundary and both values.
Each is null if no difference was found in the shared interval.
A recording without a retry cannot be compared. A successful command
returns 0, a recording or file error returns 1 and a usage error returns 2.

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
the page or closing it clears both runs from memory.

### Save and reopen a run

Pause or finish a run. Choose **Run files** and
**Save run**. The browser downloads a `.fwru` file with the original
and any retry. Play a tick first to include the latest tuning changes.

Choose **Open run** on the title screen to resume from the saved tick.
A finished run opens on its result screen. You can watch the original
or rewind and take control again.

During a game, use **Run files** and **Open run**. Select **Save run**
to keep a copy before you choose **Replace**. **Cancel** keeps both
current runs, as does a failed load. To undo a replacement, reopen
your saved copy. The file stays on your device.

<img src="run-files.png" width="300" alt="Run files showing the original and retry at tick 409">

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

## Listen for the drone

Use stereo headphones. Start a run and turn right by a quarter turn.
The warning comes from your left. Face the drone again and walk towards it
to hear the next warning closer to the centre and louder.

The warning, metal hit and burst use the drone position and player view
at the start of each sound. The level is full within six metres and halves
at 18 metres. Turning after a sound starts leaves its tail in place.
Your gun, jump and damage sounds stay centred. Forward replay uses the
selected recording's positions. Dragging the timeline stays silent.

For custom hosts, `rush_clip` now returns dry dual-mono PCM. Call
`rush_route(id, clip, out, 2)` on the desk showing the cue to read its
two linear float32 gains, left then right. Apply them once at onset.
The call returns false for a stale handle, an unknown clip or a wrong
output length. Existing recordings need no conversion.

## Check the recording

Run the native and WebAssembly checks with Node.js 24. The browser
checks also require Python 3.10 or later, Playwright and Google Chrome.

```sh
bash experiments/bloodrush/build.sh --check
python3 -EB experiments/bloodrush/browser_test.py "$PWD/../foundry/bloodrush.html"
python3 -EB experiments/bloodrush/browser_test.py "$PWD/../foundry/bloodrush.html" --coated
python3 -EB experiments/bloodrush/audio_test.py "$PWD/../foundry/bloodrush.html"
```

Blood advances the world at 60 ticks per second. The host carries late
ticks forward and applies up to eight per frame. The tests compare the
same inputs across different frame schedules and seek through the
original after taking control. The browser checks use a controlled
clock, simulated touch input, actual downloads, a reload, invalid files,
a WebGL context loss and a 48 kHz offline audio mix. They do not
measure physical output latency or frame rate. On a test host without a
WebGL 2 device, append `--swiftshader` to each Python command above to
request software rendering in Chrome.

The arena tests run outside the 2D workspace. This first version has
one active drone and a flat floor. It has no score history across runs.

### Recording bytes for hosts

The player uses `rush_save` and `rush_load` to save and reopen runs.
Use `rush_max_bytes()` for the output capacity. Saving writes both live
histories, even when watching an earlier frame. It returns the byte count
or zero if the buffer is too small. A failed load leaves the current game,
preview and pending time untouched. A successful load replaces both runs,
clears the preview and clock, and selects the end of the active run. Save
the current game first to undo a replacement. Reset any queued device
input and stop old audio when accepting a load.

FWRU v1 starts with the four ASCII bytes `FWRU`. Six little-endian u32
words follow in order. They give the file version (1), simulation
revision (1), ticks per second (60), retry flag (0 or 1), original tick
count and retry tick count. A retry can be empty. Each count is at most
18,000. The original commands come first, then the retry commands. Each
command stores six little-endian i32 values in `rush_step` order. These
are buttons, turn, look, weapon, speed and damage. The last u32 is the
CRC32 of all preceding bytes. The largest file is 864,032 bytes.

The decoder replays every command from spawn. A recording describes
accepted inputs under one revision of the rules and arena. It does not
preserve discarded futures, the exact fork tick, unconsumed inputs,
device state or historical poses for comparison after a rules change.

### Test one rule on the same inputs

Use `rush_tuning(id, source, tick, out, 2)` to read the recorded speed
in cm/s and shot damage as two signed 32-bit integers. Tick 0 gives the
first command. The state before a tick can still show the preceding
command's values. This query leaves the selected view and clock alone.
It returns false without writing for a stale handle, missing run, tick
outside the recording or length other than two.

Call `rush_retune(id, source, tick, field, value, out, capacity)` to get
a separate FWRU pair. Use `rush_max_bytes()` for capacity. Choose the
original (0) or retry (1) as the source. The tick must identify a command
in that run. Tick 0 changes the first command. Field 0 sets speed
(400–1400) and field 1 sets damage (10–50). Both ranges are inclusive.

The selected run becomes A. B keeps the prefix before the tick, applies
the new value from that tick onward and replays the same controls. The
other setting keeps its recorded value on each tick. B stops at death or
when the saved commands run out. A longer life does not create new
commands. Use the comparison below to distinguish extra ticks from
differences in the shared interval.

The return value is the number of bytes written. A stale handle, missing
retry, invalid request or short buffer returns zero without writing.
Neither outcome changes the running game, preview, saved histories or
pending time. To inspect a trial, call `rush_open_replay(out, length)`
on the returned bytes. This gives you a separate handle or zero if
decoding fails. The replay has no sound bank. Use the live game's clips
and call `rush_drop` on the replay handle to discard it. The raw handle
accepts the usual game operations. The browser bridge exposes only
inspection, playback, saving and disposal on the trial.

Blood callers can use `Session.decode`, `Session.retuned_tape` and
`Session.compare` directly. For example, if a stationary player fires
the shotgun at the first incoming shot on tick 120, raising damage from
25 to 50 defeats the drone before it fires. At boundary 121, A has 75 HP
and no points. B has 100 HP and 100 points.

### Compare a retry with the original

After `rush_load` or a rewind and takeover, call `rush_compare(id, ptr, 14)`
to replay both histories from spawn. Give it space for 14 signed i32
values. It returns 1 on success. With no retry, a stale handle or the wrong
length it returns 0 and leaves the output untouched. It reads the live
histories even when you are watching an earlier frame. Run this check on
request. It steps both worlds once per shared input.

| Words | Meaning |
| --- | --- |
| 0–2 | Last compared boundary, extra original ticks, extra retry ticks |
| 3 | First different command tick |
| 4–6 | First and last different world boundaries, number of differing boundaries |
| 7–9 | First HP difference, original HP, retry HP |
| 10–12 | First score difference, original score, retry score |
| 13 | Fields changed on the first different command. Bits 0–5 follow the six command fields above. |

An absent tick, boundary or pair of values reads as `-1`. An empty count
or mask is zero. The comparison includes spawn and stops with the shorter
run. Extra ticks are unpaired. A different input can have no effect.
An equal final state can hide a temporary difference.

In `foundry-retry.fwru` the input changes at tick 229. At boundary 230
the original has 0 points and the retry has 100. Health first differs at
313, with 25 HP in the original and 50 HP in the retry.

## Compare recorded frames

Follow the [steel material test](../material3d/README.md) to replay the
same approach, shot and wall close-up with two renderers. The probe uses
the packed player and replaces its menu and controls with recorded input.
It captures the world and gun without the HTML overlays.

## Inspect a saved pixel

Build the reader with Blood 0.0.25. You can run it offline without
Python, Chrome or a graphics device. For a new capture, use a trusted
local player, Python 3.10 or later, Playwright and Chrome. Choose a new
output directory. On a host without a WebGL 2 device, add
`--swiftshader` to `save`, `check` or `measure` to use software rendering.

```sh
picker="$PWD/../foundry-pick"
(cd experiments/bloodrush/tools && blood build pick.main --release -o "$picker")
tool=experiments/bloodrush/pixels.py
game=../foundry/bloodrush.html
python3 -EB "$tool" save "$game" ../close-up --boundary 43
"$picker" ../close-up 160 90
"$picker" ../close-up 112 57
```

Open `../close-up/frame.png`. Count pixels from zero at the top left.
At boundary 43 the last completed tick is 42. On Chrome 159 with
SwiftShader the centre pixel belonged to the glowing eye of `drone/0`.
At (112, 57) the top two samples saw sky. The bottom two saw the metal
of the drone. The samples appear in reading order. On boundary 44 the
centre hit a beam of the explosion. A replacement drone gets its own
number. Object names apply within this history.

`save` can replay any boundary from 1 to 108 of the recorded approach.
The default image is 320 × 180. Use `--width 640` for 640 × 360.
Each saved pixel averages four sRGB byte samples with equal weight.
Colour and object ID come from the same fragment after depth testing.
The gun clears depth before it draws. Keep `capture.json`, `frame.png`,
`rgba.bin` and `tags.bin` together. The reader checks their recorded
file digests. It reads the sample planes directly. It hashes the PNG
without decoding it. It accepts up to 64 KiB of metadata and 4 MiB for
the PNG. A failed check or invalid coordinate returns a nonzero exit
status and no pixel. The files stay unchanged. This sampling pattern belongs to the capture. A browser
screenshot can use different antialiasing and include the HUD.

### Locate a bad frame

```sh
python3 -EB "$tool" check "$game" ../inspection
python3 -EB experiments/bloodrush/pixels_test.py
python3 -EB experiments/bloodrush/pick_test.py "$picker"
```

The last command compares the Blood reader with the independent
`pixels.py pick` reference on synthetic captures.

The browser test replays the same inputs in four arenas. It compares the ordinary
shader, inspection, a faulty shader and a fresh copy with the fault
removed. All 108 exposed states must agree. The test checks every colour
sample against ordinary rendering. It also compares ownership across
the three inspection runs. A single magenta drone at boundary 43 must
be the only difference. No other object's samples may change. After
repair every sample must match. The test writes `comparison.png` and
reports the affected boundary, producing tick, owner IDs, full pixels
and mixed edges in `capture.json`.

![Before, test fault and repair at boundaries 42 to 44](inspection.png)

### Measure inspection overhead

```sh
python3 -EB "$tool" measure "$game" ../plain plain
python3 -EB "$tool" measure "$game" ../tagged inspect
```

Both modes draw to the same size of single-sample offscreen target.
Inspection adds owner tags and a second RGBA8 attachment. The test
times scene submission, full colour readback including queued work,
then optional ID readback. It excludes seeking, image processing, file
output and display refresh. The normal player skips both readbacks.

Chrome 159.0.8154.112 used Vulkan SwiftShader on a shared Ryzen 7 3800X
host. Blood 0.0.25 built the release Wasm. Each session drew 14 warmup
frames and 108 recorded states at 640 × 360 for a 320 × 180 capture.
Four sessions per mode ran in the order AB, BA, BA, AB. Each row shows
432 samples in milliseconds. The p99 uses nearest rank.

| Operation | Median | p99 | Max |
| --- | ---: | ---: | ---: |
| A. Submit colour | 0.30 | 0.60 | 1.10 |
| B. Submit colour and IDs | 0.30 | 0.60 | 3.20 |
| A. Read colour | 47.85 | 109.20 | 115.30 |
| B. Read colour | 47.50 | 93.60 | 108.40 |
| B. Read IDs after colour | 0.60 | 3.30 | 5.10 |

Colour readback medians ranged from 40.35 to 60.45 ms across sessions.
The difference between pooled colour medians is smaller than this
variation. These timings cannot establish a speedup or physical GPU cost.
