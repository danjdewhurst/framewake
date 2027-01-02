# Terrace

Shape a garden on two levels while five gardeners walk in it. The same plan gives
the ground they stand on and the places where they can go. Make a slope steeper at any
tick, see who has to find another way, and undo it. The recording is still there.

![After · A garden with a yard, a terrace two metres up and a pond. Green points and lines show where people can go. Coloured lines show the way of each of five gardeners. A list tells what each one does, and a log gives the last five events with their ticks.](garden.png)

The ways come from [walk3d](../../walk3d/README.md), and the ground is that of the
[character controller](../../controller3d/README.md). Use both in your own game.

## Build and play

Use Linux x86-64 with Blood 0.0.25, `wasm-ld`, a C compiler, SDL2 and OpenGL 3.3.
From the repository root:

```sh
bash experiments/terrace/build.sh "$HOME/terrace"
```

Open `terrace.html` in a browser with WebGL 2. It needs no server and no
network. Or run `terrace`.

| Do | Page | Window |
|---|---|---|
| Choose a gardener | Click one, or a name, or Q | Click one, or Q |
| Try a way | Click a place | Click a place |
| Send them there | Send, or S | S |
| Choose a tool | Buttons, or 1 to 9 | 1 to 9 |
| Use it | Drag over tiles | Drag over tiles |
| Use it with keys | Arrow keys, Shift for more tiles, Enter | – |
| Stop using tools | Send, or 0 | 0 |
| Open or shut the gate | Gate, or G | G |
| Undo, redo | Arrows at the top, or Ctrl Z and Ctrl Shift Z | Ctrl Z, Ctrl Shift Z |
| Play or pause | P | P |
| One tick | Comma and full stop, or buttons | Arrow keys, comma and full stop |
| Other take | Recording, Your run | Tab |
| Mesh, routes | Buttons | M, R |
| Look around, come nearer | Drag without a tool, or the right button. Wheel | The same |
| Slope, height, width and step | In **Limits** | – |
| Save and open the plan | In **Limits** | – |

Each change belongs to the tick on the screen. Your run plays again from there.

## Change a slope

![After · The same tick after the slope was made steeper. Red stripes cover it. Birch took the steps and is on the terrace already. Fir met Birch there and had to turn. The log says so.](slope.png)

1. Go to tick 300. Birch walks up the slope on the left.
2. Go back to tick 0. Choose **Raise**. The slope has four rows of two
   tiles. Drag over both tiles of the third row from below. That row is steeper than 60 percent now, so red stripes cover it. **Limits** tells
   that 24 of 864 squares were baked again.
3. Go to tick 300 again. Birch took the steps and met Fir there. The log
   tells who waited for whom, who turned, and at which tick.
4. Choose **Undo**. Each tick is as it was.
5. Go to a tick while Birch is on the slope and raise the tile under their feet. The page
   says why it cannot be, and nothing changes.

## Try a way first

![After · A white and blue line goes from Birch down the steps, over the pond on the punt and into the orchard. A panel has its length, its time, its steepest slope, its highest step, the room overhead and the rides.](try.png)

Choose a gardener and click a place. The panel compares the way with the limits. The
time has the waits for lift and punt in it. Somebody in the way can make it longer. Then
change a limit: with a step of 0.10 m nobody can use the steps, and with a height of
1.9 m nobody can go under the deck.

## How it works

- [garden.blood](garden.blood) makes boxes, ramps and ferries from the tiles, and has the
  tools. The controller, the mesh and the picture all use these solids.
- [run.blood](run.blood) plays a plan: the tiles, the limits, and what happens at which
  tick. It keeps the ticks before a change and plays the others again. At each tick it
  asks the controller what each gardener stands on. That must be the floor that the mesh
  gave them. The line **Player collision agrees** has the count of those checks.
- [session.blood](session.blood) has the recording, your run, and undo. A plan that fails
  changes nothing.

## Check it

```sh
bash experiments/terrace/build.sh --check "$HOME/terrace-check"
```

This needs Node, Python 3.10 or later with Playwright, and Chrome. Use `--regression`
with no directory for the part that needs no screen. It works out the ground from the
saved plan without the engine. Then it looks at each gardener at each tick. They must
stand on that ground, within the limits, and in nothing and nobody. It tries 160 random
changes, and compares each new mesh with a bake of the whole garden. It undoes and redoes
them and compares every tick. Linux and WebAssembly have the same numbers.

`--check` also draws six ticks in the Linux window and in Chrome. Then it uses the page
with keys, pointer and touch, edits and undoes, tries ways, changes limits, loads files
that are no good, takes the graphics device away, and tries five window sizes.

## Limits

- A run has 1,800 ticks, 30 seconds, and at most 400 changes. Undo goes back 100 times.
- Gate, cart, lift and punt have their own tiles. No tool can change those.
- Limits are for everybody and for the whole run.
- Two people who meet head on in a gap as wide as one of them can stay there, if neither
  has another way.
- A picture has at most 65,535 corners. People, ground and marks always have their
  place. With more than 25 planters each one gets fewer flowers. In a garden with steps,
  a planter and a deck on nearly every tile, some lines of the mesh and of long ways can
  be missing.
- The window takes no saved plan and no other limits.
