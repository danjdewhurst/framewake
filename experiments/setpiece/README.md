# Setpiece: 3D scenes in Studio

Build a place once, use it many times and play it at once. This studio page
edits the scenes of two games. In **Causeway** you walk over islets, light
beacons and reach a gate. In **Swift** you fly a bird through hoops. They
have different rules and different shapes. They share the editor and the
file format of [layout3d](../../layout3d/README.md).

![After · an islet is selected in Causeway, with its handles and its values](studio.png)

## Open it

You need Linux with Bash, Blood 0.0.25, a C compiler, `wasm-ld`, SDL2 and
OpenGL 3.3. Give the build a new directory.

```sh
bash experiments/setpiece/build.sh ../setpiece-built
```

Open `../setpiece-built/setpiece.html` in a browser with WebGL 2. All is in
this file and it needs no network. To play a saved project in a window:

```sh
../setpiece-built/setpiece ../setpiece-built/causeway.scene3d.json
```

## Change a level

1. Choose an islet in the picture. The whole copy is selected. Click again
   to go one scene deeper, to its lamp and then to the light.
2. Drag an arrow to move it. **Turn** and **Size** have their own handles.
   **World** and **Own** choose the axes. Hold Shift to drag without steps.
3. Press **Play**. The game starts from what a save would hold. If something
   is in the way, such as a missing start, the page selects it and says why.
4. Press **Stop**. The project is as it was.

| To do | Pointer or touch | Keys |
| --- | --- | --- |
| Select | Click, or the list on the left | |
| Move, turn, size | Drag a handle | W, E, R, then the arrows in the picture |
| World or own axes | **World**, **Own** | Q |
| Look around | Drag the background | |
| Move the view | Right button, or two fingers | |
| Zoom | Wheel, or two fingers | |
| Show the selection | **Frame**, or double-click | F |
| Undo, redo | **Undo**, **Redo** | Ctrl Z, Ctrl Shift Z |
| Duplicate, delete | The buttons on the right | Ctrl D, Delete |
| Leave a drag, or select nothing | | Escape |

## Use a scene again

Islet is a scene, and the crossing has three copies of it. Each copy has a
lamp, which is a scene too.

- Choose a part of a copy and change a value. Only this copy changes, and
  the list shows a dot. All else still follows the source. **↺** takes the
  value of the source again.
- **Open the source** to change all copies. Move the stone of Islet, and
  all three stones move.
- **Make a scene** turns a thing with all that is inside it into a scene.
  Nothing looks different. Now you can add more copies.
- A scene cannot be inside itself, also not through another one.

**Save** gives you a `.scene3d.json` file, and **Open** takes one. Chrome asks
where to put it, and then the project is saved. Another browser downloads it
and cannot tell if that went well. So the page asks you to look, and it
counts the project as saved when you say so. The page tells the games apart
by the file. **Export game** gives one page with just
the game, for someone without the studio. It works offline.

## How it holds together

- `causeway/` and `swift/` are the two games. Each has a kit of shapes and
  reads a stage of `layout3d`. They know nothing about the studio.
- `view/` has the shapes, the picture, the camera and the calls. The
  studio, the exported page and the Linux window all draw with it.
- `studio.mjs` is the page around the picture. It sends commands, and the
  engine decides. `play.mjs` has the keys and the clock.

To add a game, write its kit and its `start` and `tick`, and add it to
`Theme` in `view/viewer.blood`. The editor needs no change.

[Relay](../relay/README.md) keeps its own
[studio](../studio3d/README.md). It compares two recorded runs of one
station. Use that to study a jump, and this to build scenes.

## Check it

```sh
bash experiments/setpiece/build.sh --regression
bash experiments/setpiece/build.sh --check ../setpiece-checked
```

The first needs no screen. It tests the packages and plays both games for
1,800 ticks on Linux and in Wasm. All of the state must agree after each tick. The second also uses
the page in Chrome with pointer, keys and touch. It edits both games, saves
them and opens them again. Then it compares 32 pictures of the saved scenes
and the games, on Linux and in Chrome. It needs Chrome and Playwright.

## Limits

- Causeway takes level stones in quarter turns only, since its controller
  knows boxes along the axes. The game tells you which stone is wrong.
- There are no materials or models to import here. The shapes are made in
  code.
- There is no save in the background. The page asks before you leave with
  changes.
- We tried Linux and Chrome, with software graphics. A phone was a narrow
  window with touch events, not a real one.
