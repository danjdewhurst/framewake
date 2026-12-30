# Studio 3D · Why did the courier miss the jump?

Open `studio3d.html` directly in Chrome with WebGL 2 enabled. This
experimental editor includes the Relay game, simulation and artwork.
It works offline without a server. The optional evidence tool runs on
Linux x86-64 with glibc 2.34 or later.

## Try the same jump twice

1. Choose **Open** and select `example.fws`. The two runs start the
   comparison at tick 350. Drag the scene to orbit. Scroll to zoom.
2. Select **Player state 335**. The original has three grace ticks
   after stepping off the deck. The trial has five.
3. Select **Position 340**. Both runs pressed Jump on input 339.
   Only the trial launches. Choose **Replay** to watch the original
   fall at 369. The recording ends before the trial lands.
4. Choose **Discard** to return to the original. Set **Grace ticks**
   to 5 and choose **Test edits** to reproduce the change.

## Replace the jump deck

Choose **Example** and then **Import .pack**. Select `original.pack`,
converted from the Blender parcel deck. Choose **Test edits**. Select
**Jump deck** and enable **Collision boxes**. The gap at the bridge
causes a fall at tick 249. Only the original has the last 120 ticks.
Set **Origin Z** to −1690 cm and test again to close the gap.

Choose **Play level**. Move with WASD or the arrow keys. Light both
gold plates in order and press Space to jump to the exit. Press P
to pause and **Back** to return. **Save project** keeps the applied
levels and recorded controls. Save before you close the tab, replace
the project or choose **Keep trial**. **Export game** downloads a
playable HTML file with the trial level if visible, otherwise the
original. Keep `NOTICES.txt` with each HTML file you distribute.

## Check the saved run in a terminal

From this extracted directory, use a new output name for each capture.

```sh
./studio-evidence compare example.sobs
./studio-evidence capture example.fws replay.sobs
cmp example.sobs replay.sobs
```

Both runs should match all 72 words at every boundary from 0 to 369.
A project stores a recipe. A capture includes that recipe and the native
observations made when the capture was created. To check your own
change, capture the saved project before updating. Run the new tool's
`compare` command on the old capture. Exit 0 means a match. Exit 1
reports the first changed field in each affected run. Exit 2 means
the comparison is unavailable, including an incompatible or incomplete
recording. The tool leaves the capture unchanged. It does not compare
rendering, timing or a previous browser session.
