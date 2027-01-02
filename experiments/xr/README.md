# A game in a headset

Can a Framewake game run in virtual reality, offline, and still replay tick by tick? This
experiment is a small game that does, and a list of what nobody has tried yet.

![After · Moorings in an emulated Quest 3, one picture for each eye. The player holds a lamp on a rod, below the beam with the hooks.](headset.png)

In **Moorings**, four lamps drift past on the water. You have a rod in each hand. Take a lamp
with the end of a rod and hang it on a hook, or throw it there.

## The decision

**Keep this as an experiment, and try it on a real headset before anything of it goes into the
engine.** The design holds: the head only looks, the hands are the input, and a recording plays
again without a headset. But no person has worn it. An emulator cannot say if the pictures come
in time or if somebody feels sick.

| Question | What we found |
|---|---|
| Does the game stay the same at each rate? | Yes, if the device saw the same. Each tick gets the hands and buttons of its own time, so the same movement at 60, 72, 90 and 120 pictures in a second is the same run. See [what a device does not see](#what-a-device-does-not-see). |
| Does a recording play again elsewhere? | Yes. The page and native Blood come to the same state after each tick. |
| Is there time for it? | Probably. See [the times](#times). No headset was measured. |
| Does it need the network? | Not for the game. A headset needs a secure address to open it, see [below](#without-a-network). |
| Is it comfortable? | Unknown. |

Go on if [an hour with a headset](#what-to-try-on-a-headset) shows no more than 1 late picture in
100, and nobody has to stop. Then the next step is a package with the two views and the hands, with
this game and one more as its users. If it does not, the screen version still has its use.

## Try it

You need Blood 0.0.25, `wasm-ld` and a browser with WebGL 2.

```sh
bash experiments/xr/build.sh "$HOME/moorings"
```

Open `xr.html`. It is one file, and it needs no server and no network.

- **On a screen** move the rod with a mouse or a finger. Press and hold to take a lamp, and let
  go at a hook. The arrow keys move the rod too, and the space bar holds.
- **In a headset** choose **Enter VR**. Hold the trigger or the grip to take a lamp. Press the
  thumbstick to put the middle of the floor where you stand.

Turn on **Record my hand motions** to keep a run. **Save** writes it to a file, and **Open** shows it
again. Move the slider to go to any tick. The same file plays without a display:

```sh
~/moorings/xrreplay play moorings.fwxr
```

It compares the state after each tick and names the first one that is different. `xrreplay sample
FILE` writes a recording of a player that is made of rules, so a test needs no movement of a person.

## The headset

We chose the **Meta Quest 3 with its own browser**. It needs no computer and no store, and its
maker has an emulator that runs in our checks. Nobody has tried Moorings on it yet.

| It needs | For |
|---|---|
| WebXR with `immersive-vr` | Two views and the place of the head |
| WebGL 2 and WebAssembly | The pictures and the game |
| One controller or two, with a grip and a trigger, and a place that the device tracks | The rods |
| A yes to `local-floor` | The floor as the headset measured or guessed it. If it says no, the game puts the floor 1.6 m below the point where the headset starts to measure, and that is near the eyes. |

Bare hands do not work. They need a further yes that gives a page each joint of each finger, and
this game has no use for that.

We use WebXR and not OpenXR, because the page and the recordings are there already. OpenXR on a
Quest needs Blood for Android on ARM, which is [another question](https://github.com/danjdewhurst/framewake/issues/427).
It would be worth it if WebXR drops pictures that a native game would not.

### Without a network

[WebXR works only on a secure page](https://www.w3.org/TR/webxr/#navigator-xr-attribute), from HTTPS or
from `localhost`.

- **With a cable** from a computer, and no network at all. Put the headset into developer mode, then:

  ```sh
  cd ~/moorings && python3 -m http.server 8080 --bind 127.0.0.1
  adb reverse tcp:8080 tcp:8080
  ```

  Open `http://localhost:8080/xr.html` in the headset. Meta [describes this](https://developers.meta.com/horizon/documentation/web/browser-remote-debugging/).
- **On its own**, from an [app that is installed from a page](https://developers.meta.com/horizon/documentation/web/pwa-webxr/).
  That needs HTTPS one time. If it then starts without a network is unknown.
- **From a file on the headset**: unknown.

## The head is not an input

The game gets two hands in whole millimetres, if each of them holds, and no more. The head, the eyes, the rate of the
device and the time of day stay outside. So these things cannot change a run:

| What happens | What the game gets |
|---|---|
| The head moves | Nothing. The two pictures are made from the newest head, and the hands in them are the newest ones too. |
| A picture comes late | All ticks that are due, each with the hands from its own time. A press that came with the picture counts only from there on. |
| The menu of the headset opens, or the page stands still for more than half a second | No ticks. The first one after that is marked, so a hand that is somewhere else by then does not throw. |
| The middle of the floor moves | The same mark. |
| A controller gets lost, or the device only guesses where it is, even for less than a tick | No hand. It holds its lamp for half a second more, and then the lamp falls. |

### What a device does not see

A page learns where the hands are once for each picture. Between two pictures the game takes the straight
line. If a hand went around a corner there, a device with more pictures in a second saw more of it, and
its run is not the same one. A button counts from the first picture that has it, so a press can come one picture later
than the finger. A press that is over before a picture is lost. A recording has what the game got, so it plays
again the same on each device.

## A recording is personal

How people move can tell who they are. So nothing is kept before the player turns it on, and turning it
off deletes what is there. A recording has the hands of each tick, 29 bytes, for up to ten minutes. It
never has the head, which would tell the height, or the eyes or the room. The page sends nothing.
Only **Save** puts a recording into a file. Ask before you give away one that is not your own.

## What was checked

`experiments/xr/build.sh --check` runs all of it. For the part with the headset, get
[IWER 2.10.0](https://github.com/meta-quest/immersive-web-emulation-runtime), the emulator of Meta (MIT):

```sh
npm pack iwer@2.10.0 && tar xf iwer-2.10.0.tgz
IWER="$PWD/package/build/iwer.min.js" bash experiments/xr/build.sh --check "$HOME/moorings"
```

- **In Blood**: the place of a point in each eye with edges that are not the same to the left and right, a new
  middle for each direction of the head, and recordings that are damaged. One run with a press and a throw, tick by
  tick at each rate and with late pictures. Each kind of pause, and a new middle in a late picture.
- **In Chrome with the emulator**: the two pictures are as far apart as the eyes. Taking, hanging and dropping a lamp. The menu,
  a headset that is hidden, a controller that is lost or only guessed, a new middle from the page and from the headset, no floor, no session, and the
  way back to the screen. Then native Blood plays the recording of all that again.
- **In Chrome without it**: a lamp that a mouse and a finger take and hang, and that the keys take down again. The times of more than ten minutes. A yes and a no to the recording, a page that stood
  still, and a graphics device that was lost.

Chrome draws in software here, and the emulator draws 60 pictures in a second and calls it 90. So its times say
nothing of a headset. It also calls each place a guess, so the check corrects that before it plays.

### Times

On a Ryzen 7 3800X that did other work too, with Linux x86-64. The Blood code is a release build.

| What | Time |
|---|---|
| One tick in native Blood, on one thread: the mean of 64,400, with the number of the state after each one | 0.3 µs |
| The corners of one picture in native Blood, on one thread: the mean of 660, and nothing is drawn | 13 µs |
| The work of the page for one picture of two eyes in headless Chrome 159: half of 300 took no more than | 0.2 ms |
| The same: 95 of 100 took no more than | 0.3 ms |

The work of the page is from the start of its callback to its end: the hands, the ticks, the corners and the calls to WebGL.
It counts in steps of 0.1 ms. Chrome draws after that, and a few times in a second the page writes its words. Neither is in it. A headset has another processor, so measure there.

## What to try on a headset

Nobody has done any of this yet. **Times** on the page counts all pictures, the late ones and the work
for each, and keeps them apart if the device changes its rate. They stay after you leave the headset. **Save these times** writes them to a file with the name of the browser.

1. Play for ten minutes at 72 and at 90 pictures in a second. Write down the late ones and how warm
   the headset gets.
2. Stand, sit, and turn around. Press the thumbstick, and then hold the button of the headset for a new middle.
3. Open the menu with a lamp in your hand. Take the headset off and put it on again.
4. Put one controller behind your back. Let its battery run out.
5. Hold a lamp still and look at it while you move your head. It should not shake or swim.
6. Record a run, save it and play it with `xrreplay`.
7. Ask two people who do not know the game how they feel after it.

Other headsets, other browsers, glasses that show the real room, and people who cannot use two hands or stand are not tried either.
