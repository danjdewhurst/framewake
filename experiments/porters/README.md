# Porters

Two characters carry things along a quay. A lamp hangs at a belt, lies in a hand
or swings from a hook on a basket. Two people swap what they hold in one tick. Go
back to any tick, do something else, and the recording is still there.

![After · A lamplighter with a storm lamp and a basket on his back meets a ferryman with a boathook and a crate. A table lists what each has in hand, at the belt and on the back. A log below it gives the tick of each change.](quay.png)

The characters come from [Lamplighter](../lamplighter/README.md) and
[Towpath](../towpath/README.md). The
[character guide](../../rig3d/README.md#give-a-character-things-to-carry) tells how
to add sockets and items to your own game.

## Build and play

Use Linux x86-64 with Blood 0.0.25, `wasm-ld`, a C compiler, SDL2 and OpenGL 3.3.
From the repository root:

```sh
bash experiments/porters/build.sh "$HOME/porters"
```

Open `porters.html` in a browser with WebGL 2. It needs no server and no
network. Or run `porters`.

| Do | Page | Window |
|---|---|---|
| Walk | A, D, arrow keys or buttons | A, D |
| Run | Shift or Run | Shift |
| Take a tool from a peg, or hang it up | E or Peg | E |
| Move a tool between hand and belt | B or Belt | B |
| Give, take or swap with the other porter | G or Pass | G |
| Take a load from a stand, or put it down | L or Load | L |
| Move a tool between hand and basket | H or Hook | H |
| Play the other porter | Q or a name | Q |
| Play or pause | P | P |
| One tick | Comma and full stop, or buttons | Arrow keys |
| Other take | Recording, Your run | Tab |
| Save and load the game | In **Sockets** | F5, F9 |
| Follow both, or one of them | List | F |
| Axes of all sockets | Axes | J |
| Look around, come nearer | Drag, wheel | Drag, wheel |

A button is pale if it would do nothing here. That is so for all of them while the
list shows rest poses or a clip. To give something you must be near
each other, and the other one must be free.

## Move a socket

![After · Both characters in their rest poses. A panel beside them has the joint, the place and the grip of the ferryman's boathook as numbers. Three coloured lines show the axes of the socket in his hand.](sockets.png)

1. Choose **Sockets**. Pick a porter, a socket and an item to try in it. The three
   coloured lines are the axes of the socket.
2. Choose **Rest poses** or a clip in the list at the top to see it there. Choose
   **The quay** to see it in the game.
3. Change the joint, the place on the joint or the grip of the item. The picture
   follows at once. The game stays the same, since its rules never read a socket's
   place.
4. Save the sockets or the items as JSON. Put them in place of
   [the](lamplighter.sockets.json) [files](ferryman.sockets.json)
   [here](wares.json), and build again.
5. Export a character again from Blender and open its new pack. Both takes play
   again with it. If a joint of a socket is gone, or if a take cannot start with the
   new one, the page says so and keeps the old one.

## Try these

1. Go to tick 560 and press G. They swap lamp and boathook in tick 576. Go back to
   575: each still has his own.
2. Go back to 560 and press H instead. The lamp goes to the basket, and the swap is
   gone from the log. Choose **Recording**. It still has all of its ticks.
3. Go to the end of the recording. At tick 793 the ferryman tried to hang the lamp on
   his crate. A crate has no hook, and the log says so. Now press L. The lamplighter
   puts the other crate on top of his basket.
4. Save in the middle of a run, close the page and open the save. Everybody has the
   same things.

![After · Five pictures of one swap, from 12 ticks before to 12 ticks after. Lamp and boathook meet between two outstretched hands and go down with the other one.](swap.png)

## How it works

- [quay.blood](quay.blood) has the rules in whole numbers. They say who owns what. A
  thing changes its owner in the middle of an act of 32 ticks. The rules know no
  joint and no metre.
- [session.blood](session.blood) keeps each tick of both takes with what everybody
  has, and a log of the changes. A new file plays the same inputs again. If that
  fails, the old session stays.
- [stance.blood](stance.blood) makes the picture. It blends the clips, brings a hand
  to what it takes and lets the thing glide from the old place to the new one. The
  rules never read it.

## Check it

```sh
bash experiments/porters/build.sh --check "$HOME/porters-check"
```

This needs Node, Python 3.10 or later with Playwright, and Chrome. Use
`--regression` with no directory for the part that needs no screen. It plays the
recording and a run of 3,600 random inputs forwards, backwards and in random order.
It works out each socket again from the joints. An item is at most 0.00001 mm from
where its socket puts it, also while two clips blend. Linux and WebAssembly have
the same bits for the rules, the log, the save, the joints, the items and all
points.

`--check` also draws six ticks in the Linux window and in Chrome. Then it uses the
page with keys, pointer and touch, swaps, goes back and branches, moves sockets,
loads files that are no good, takes the graphics device away, and tries five
window sizes.

## Limits

- A take has at most 3,600 ticks, one minute.
- Only the left hand holds something. A long thing can go through a leg or a rail.
- After you load a save, a thing that was on its way is at its new place at once.
- The save is for these characters and items only. It keeps what everybody has, and
  not where a socket is.
- The window cannot change a socket.
