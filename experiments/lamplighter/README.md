# Lamplighter

Walk a character along a street at night, light four lamps and leap over the
water. Go back to any tick and try again from there. The recording stays.

![After · A lamplighter in a scarf raises an arm to a lit street lamp. Panels show the clip weights and the last marks.](street.png)

The character, its skeleton and its five clips come from Blender through the
[character importer](../../rig3d/README.md). The same Blood code runs in the
Linux window and in the page.

## Build and play

Use Linux x86-64 with Blood 0.0.25, `wasm-ld`, a C compiler, SDL2 and OpenGL 3.3.
From the repository root:

```sh
bash experiments/lamplighter/build.sh "$HOME/lamplighter"
```

Open `lamplighter.html` in a browser with WebGL 2. It needs no server and no
network. Or run `lamplighter`.

| Do | Page | Window |
|---|---|---|
| Walk | A and D, arrow keys or buttons | A and D |
| Run | Shift or Run | Shift |
| Raise the hand | E or Light | E |
| Leap | Space or Hop | Space |
| Play or pause | P | P |
| One tick | Comma and full stop, or buttons | Arrow keys |
| Other take | Recording, Your run | Tab |
| Joints | Joints | J |
| Look around, come nearer | Drag, wheel | Drag, wheel |

The page can also show one clip on its own and open another `.fwc` character. It
lists the weights and the last marks. The window has none of these.

## Try the leap again

The first leap of the recording, at tick 540, starts too early. It asks for
1.2 m and would end in the water, so the street stops it at the edge.

1. Go to tick 540.
2. Hold D until the character stands at the edge.
3. Press Space. This leap ends on the other side.
4. Select Recording. The old leap is still there.

## What to look for

- **The street owns the position.** [street.blood](street.blood) moves the
  character in whole numbers. A wall stops the legs. A leap only asks for its
  distance.
- **A lamp burns because of a mark.** The clip marks the tick where the hand is
  up. The rules light a lamp in that tick and no other.
- **Going back repeats nothing.** Footprints, dust and lamps come from recorded
  marks. Move the timeline back and they go. Move it ahead and the same ones
  are there again.
- **Joints.** Turn them on to see where each one is in the pose.
- **Clips blend.** The panel of the page shows the weight of each clip at this tick. The hand
  goes up while the legs walk or run.

![After · A leap over the water from the side, with the joints drawn over the body](joints.png)

A take has at most 3,600 ticks, one minute. A character for this street needs the
clips `idle`, `walk`, `run`, `greet` and `hop`, the joints `chest`, `foot.L`,
`foot.R` and `hand.R`, and at most 4,096 triangles and 64 joints. Another file is refused with a
reason, and the run goes on with the old one.

## Check it

```sh
bash experiments/lamplighter/build.sh --check "$HOME/lamplighter-check"
```

This needs Node, Python 3.10 or later with Playwright, and Chrome. Use `--regression` with no
directory for the part that needs no screen. It plays the recording and
3,300 random inputs in WebAssembly and with the Linux library. It compares the
state, the last marks, weights, joints and bounds of every tick bit by bit, and
a checksum of all points and normals. WebAssembly shows the ticks forwards,
backwards and in random order. Linux shows them forwards. Then it compares six pictures of the two
hosts and uses the page with keys, pointer and touch in five window sizes.
