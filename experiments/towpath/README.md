# Towpath

Two characters walk over two hills beside a canal. They have other bones, other
names and another rest pose, and play the same clips. Their feet stay on the
slope, and a hand takes a handle that moves. Go back to any tick, and turn the
correction off to see what it does.

![After · The ferryman holds a handle that moves along a line over his head. Behind him the lamplighter walks up a hill. A table shows the distances of their feet and hands in millimetres.](path.png)

The clips belong to the [Lamplighter](../lamplighter/README.md). A
[map](../../rig3d/ferryman.json) gives them to the ferryman, who has legs that are
1.463 times as long and rests with his arms down. The
[character guide](../../rig3d/README.md#give-the-clips-to-another-rig) tells how to
write a map and how to correct a pose in your own game.

## Build and play

Use Linux x86-64 with Blood 0.0.25, `wasm-ld`, a C compiler, SDL2 and OpenGL 3.3.
From the repository root:

```sh
bash experiments/towpath/build.sh "$HOME/towpath"
```

Open `towpath.html` in a browser with WebGL 2. It needs no server and no
network. Or run `towpath`.

| Do | Page | Window |
|---|---|---|
| Walk | D, right arrow or Walk | D |
| Run | Shift or Run | Shift |
| Take the next handle, and keep it | H or Take handle | H |
| Greet | E or Greet | E |
| Turn the correction off and on | C or Correct | C |
| Play or pause | P | P |
| One tick | Comma and full stop, or buttons | Arrow keys |
| Other take | Recording, Your run | Tab |
| Follow both, or one of them | List | F |
| Joints | Joints | J |
| Look around, come nearer | Drag, wheel | Drag, wheel |

The page also shows both rest poses, each clip on its own and the map. The window
has none of these.

![After · Both characters in their rest poses with their joints drawn over them. One has its arms aside, the other down. A panel beside them pairs the joints.](map.png)

## Try these

1. Go to tick 700 and turn the correction off. A foot goes into the hill and the
   hand lets go of its handle. Turn it on again. The tick is the same.
2. Go to tick 1400. The line of the lamplighter goes up to its wheel. His arm
   points at a handle that is too far up, and gets no longer.
3. Open the map and take **Aim** away from `arm.L`. The arm now keeps the
   difference between the two rest poses. Put it back.
4. Give `shin.L` no pair. The page names what is missing and keeps the last map.
5. Press D in the middle of the recording to play on from there. The recording
   stays.

## How it works

- [path.blood](path.blood) has the rules in whole numbers. It knows no joint. A
  handle pulls its walker along, whatever the hand on the screen does.
- [session.blood](session.blood) keeps each tick of both takes, and where each foot
  was put down. A new map or character plays the same inputs again. If that
  fails, the old session stays.
- [stance.blood](stance.blood) corrects a pose: first the feet, then the hips, the
  legs and the arm. The rules never read it.

## Measured

The check plays the recording and a run of 3,300 random inputs. It measures each
tick of both characters. Here are the worst ones in millimetres.

| | Lamplighter | without | Ferryman | without | Allowed |
|---|---:|---:|---:|---:|---:|
| A sole in the ground | 0.0 | 66.6 | 0.0 | 95.0 | 0.1 |
| A foot that is down slides along the path, at a walk | 0.0 | 9.0 | 0.0 | 11.2 | 1 |
| at a run | 0.1 | 7.7 | 0.0 | 9.4 | 1 |
| when the speed changes | 6.6 | 147.0 | 6.4 | 141.6 | 10 |
| A hand from a handle in its reach | 0.0 | 730 | 0.0 | 1,139 | 0.01 |

These are the joints, not the skin. The sole is a point below the ankle, so a
toe can still touch a hill that bends. A foot counts as down below half a
millimetre.

With the correction on or off, every tick has the same positions, speeds, handles
and weights. Two games that play the same inputs, one with it and one without,
stay the same too. Linux and WebAssembly have the same bits.

## Check it

```sh
bash experiments/towpath/build.sh --check "$HOME/towpath-check"
```

This needs Node, Python 3.10 or later with Playwright, and Chrome. Use
`--regression` with no directory for the part that needs no screen. It shows both
runs forwards, backwards and in random order, and compares joints, distances and
a checksum of all points with Linux. It also tries maps and characters that do not
fit.

`--check` also draws six ticks in the Linux window and in Chrome. Then it uses the
page with keys, pointer and touch, edits the map, loads files that are no good,
takes the graphics device away, and tries five window sizes.

## Limits

- A take has at most 3,600 ticks, one minute.
- Another ferryman needs the joints that [path.blood](path.blood) names, at most 32
  joints and 4,096 triangles.
- The ground is two smooth hills. The correction asks for its height and slope at
  each ankle. It knows no stones or stairs.
- A character cannot turn around here.
