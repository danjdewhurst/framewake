# Beacon Bay

Sail close to each of the three buoys. When **Signal now!** appears, send
a signal to light that buoy. The run starts on the first game input and
ends when all three lights are on or after two minutes of play.

The [game](bay) runs in Blood on both hosts. The [Linux adapter](linux)
reads SDL2 events. The [web adapter](web) passes browser events to the same
code compiled to WebAssembly. Both draw the harbour from shapes and the
built-in font. A recording works on either host without the original
controller or its settings.

**After · Offline browser**

![Beacon Bay with three unlit buoys, direction buttons and a Signal button](screens/web.png)

## Build and play

Start in the repository root on little-endian Linux x86-64. Use Blood
0.0.25 and Clang. The Linux player uses the existing [desktop host](../desktop/README.md)
and SDL2 2.0.18 or later in the 2.x series. The browser build needs
`wasm-ld` on the build machine. Both builds work offline.

```sh
set -e
export BLOOD_OFFLINE=1
out=$(mktemp -d)
printf '%s\n' "$out"
blood build bayplay.main --release -o "$out/bayplay"
"$out/bayplay" --profile "$out/controls.fwam" --save "$out/sail.fwrn"
```

Close the window to save. Choose a **new** run path separate from the
controls file. The Linux player checks the paths before opening the window.
It writes the recording to a temporary file and publishes it only when
complete. If another program takes the name during play, the save fails
and the other file stays intact. Omit `--save` for in-memory replay only.

The default controls file is `beacon-bay.fwam` in the current directory.
Changes replace that file atomically. If a profile is invalid, keep it
and give `--profile` a fresh path.

In the same shell, build the single offline page. To build only the web
version, run the setup lines above through `printf`, then this block.

```sh
export BLOOD_WASM_LD="$(command -v wasm-ld)"
mkdir "$out/target"
blood build bayweb --target wasm32-unknown-unknown --emit cdylib --release -o "$out/target/bay.wasm"
blood build webexport.main --dev -o "$out/webexport"
"$out/webexport" --in "$out" bay
```

Open `target/bay.html` from the printed directory in Chrome. The exporter
checks the module against a fresh build and embeds the code, style and
licence notices. You can move the HTML file by itself. No server, network
connection or account is required.

## Play with different devices

| Input | Sail | Signal | Menu |
| --- | --- | --- | --- |
| Keyboard | Arrows | Space | Esc or Enter |
| Mapped gamepad | Left stick or D-pad | A (south) | Start |
| Mouse | Hold the primary button on an arrow | Click Signal | Click Controls |
| Touch | Hold one or two arrows | Tap Signal | Tap Controls |

Slide between directions, or steer with a stick while tapping Signal.
The small square at the top right shows the movement used for the last
tick. The buttons show digital actions and the current device's bindings.
A second hint appears when a tap and a click on the same zone differ.

Choose **Controls**. Use the arrows or the D-pad to move and adjust.
The left stick also navigates menus. Press Enter or A to select. Press
Esc or B to go back. The menu keeps these bindings after a remap. Touch
or click a row to select it. Use the chevrons to change a setting.

1. Select the device. Select **Signal** and press a letter, an arrow or
   Space on the keyboard. For a gamepad use A, B, X, Y, LB, RB or a D-pad
   direction. For the mouse or touch, choose one of five numbered zones.
2. If that input already controls another action, confirm **Swap** or
   choose **Cancel** to keep both bindings. Esc or Start cancels capture.
3. Pick the left or right stick, a dead zone from 0% to 95% and sensitivity
   from 25% to 200%. The defaults are left, 15% and 100%. Choose **Done**.
   **Reset controls** asks before restoring all defaults.

For **Swap**, **Reset controls** and **New run**, wait for the question to
appear. Then press Enter or A again, or select the on-screen answer.
Presses queued before the question appears cannot confirm it, even if
they come from another device.

The browser saves remaps locally when it can. Local file storage varies
by browser and file location. Under **Transfer controls**, use **Save
controls** and **Open controls** to keep or move the same 96-byte FWAM
profile that Linux reads. A failed write leaves the remap in this session.
An invalid import leaves the active bindings unchanged.

**After · Gamepad controls**

![Gamepad controls with X for Signal, right stick, 20% dead zone and 125% sensitivity](screens/controls.png)

**After · [Keyboard conflict](screens/conflict.png) and [touch remap on a narrow screen](screens/touch.png)**

### Device limits

Keyboard labels name physical positions on a US keyboard. Gamepad labels
use standard positions. SDL needs a mapped controller. The browser reads
standard Gamepad API mappings and may require a button press first. It
cannot see a tap that starts and ends between two device polls. If one
connected pad takes over a button from another in the same poll, the
action stays held. An observed press and release between simulation ticks
survive together for one tick. Analogue axes use the most recent sample.

The [action map](../docs/actions.md#named-buttons-and-analogue-axes)
accepts eight active slots per device class. SDL uses one mouse slot.
Disconnecting a pad or releasing a finger leaves other sources active.
Losing focus pauses the game and clears held input, pending taps and clock
debt. In the browser, Tab moves focus out of the game. Focus the game
again, release and press controls afresh, and centre a held stick to resume.
After focus loss or a menu, each held axis re-arms inside its dead zone
or within 5% of centre, whichever is wider. During play, the configured
dead zone and sensitivity apply even to small movements.

Importing controls cancels pending binding, swap and reset prompts.
A rejected file keeps the current bindings. Opening a file picker can
move focus away and cancel a pending binding or swap before the file
is read. At the end of a run, the
highlights and axis indicator keep showing the final recorded sample,
even after a focus change or a visit to Controls.

## Replay a run on the other host

Choose **Replay** to watch. **Again** restarts playback. **Return** resumes
the original live run at its saved boundary. **New run** asks before
discarding a live run. Save a copy first if you want to keep it.

In Chrome, choose **Open run** and select `sail.fwrn` from the Linux example.
Choose **Save run** to download the current recording. Both hosts save the
viewed recording during playback. Set `run` to the downloaded file.
Use `--verify` without a display, or `--open` to watch it in a window.

```sh
run="$HOME/Downloads/beacon-bay.fwrn"
"$out/bayplay" --verify "$run"
"$out/bayplay" --open "$run" --profile "$out/controls.fwam"
```

**After · Linux at the final live tick**

![The Linux player at tick 153 with all three beacons lit](screens/desktop.png)

**After · The same run in the browser without a gamepad**

![Offline replay at tick 153 with confirmation that boundaries 0 through 153 matched](screens/replay.png)

### What the recording proves

[Session.advance](bay/session.blood) consumes one resolved sample at each
60 Hz tick. A display frame may advance zero to four ticks. Excess time
stays in the clock during play. A pause starts a new timing interval.
A short digital tap reaches the first pending tick. A held action continues
on later ticks. Digital directions override the stick on their own axis.

[Beacon Bay's FWRN schema](bay/run.blood) uses game 398, version 1.
Each tick stores held, pressed and released as three bytes. Bits 0 to 4
mean Left, Right, Up, Down and Signal. Two signed little-endian 16-bit
values carry Sail X and Sail Y in thousandths of full travel. There are no
device IDs, raw events or remaps in the run. At every boundary including
zero, the game saves both positions in 1/500 pixel units, the lit mask
and pulse timer. A full 7,200-tick run is 331,299 bytes.

Opening a run checks its envelope, schema, input ranges and each saved
state against a fresh simulation before switching the viewer. The button
edges must account for the entire change from the previous held mask or
from a full input reset. The first invalid input or divergent checkpoint
rejects the file. This verifies the recorded actions and game state.
It cannot recover the original devices, the cause of a reset, event
ordering within a sample or unobserved activity.

## Repeat the checks

Use the build outputs above. The browser check also needs Python 3,
Playwright for Python and installed Chrome with sandbox support. They are
test tools. The SDL tests use dummy video and audio and a virtual controller.

```sh
set -- actions/map actions/bay actions/linux actions/web webexport
blood check "$@" --all-errors
blood lint "$@"
blood test "$@" --engine native --dev
blood test "$@" --engine native --release
blood test "$@" --engine native --release --guard
python3 -IB actions/verify.py "$out/bayplay" "$out/target/bay.html" --shots "$out/shots"
```

[The comparison](verify.py) drives both players through a 153-tick route.
It compares all 7,137 recording bytes with an independent implementation,
including the 153 action samples and 154 states. It replays each host's
file on the other host, checks a browser profile on Linux and compares
the final live and replay pixels at 360 × 392. A second browser run fills
all 7,200 ticks. Linux checks every boundary and the browser rejects an
oversized file while keeping the full run. The checks also cover save path
conflicts, storage failure, gamepad handoffs, simultaneous confirmations,
hotplug, mouse button chords, releases after the final tick, focus, touch
and scrolling. Omit `--shots` to skip writing captures. All views are new
and use synthetic data.

The scripted browser route controls the frame clock and Gamepad API.
A second check uses the browser clock. The SDL route sends synthetic
events through the actual queue. These checks do not establish physical
controller mappings, touchscreen behaviour on hardware or browser support
outside Chrome.
