# Put a replay on your page

Keep your own navigation, layout and text. Mount a silent replay next
to an article, or put two runs side by side. Use the same recorded
Mote and Crossing projects as Studio or the same Gantry and Blood Rush
scenes as [Lookout](../experiments/lookout/README.md).

![After, Crossing and Gantry beside the searchable catalogue](catalogue-after.png)

## Build one local directory

Use Linux, Blood 0.0.25, Clang, `wasm-ld`, Node.js 20 or newer, Bash
and GNU coreutils. Run from the checkout root with a new destination.
The builder needs a local compiler installation with its notices.
It runs offline and refuses an existing output.

```sh
out=$(mktemp -d)
bash embed/build.sh "$out/site"
printf '%s\n' "$out/site/index.html"
```

Open `index.html` from disk. Filter by name or tag and load a game into
A or B. Each **Source** link opens a local copy of that game's Blood
code. **Open file** accepts a Mote or Crossing project recording
(`.fwrn`) or a saved trial (`.fwtrial`). The catalogue shows the trial
side for that extension. A failed replacement leaves the active player
in place. Pending players stay hidden and cannot receive input. A slow
load leaves focus on a newer selection. If WebGL 2 is unavailable at
startup, choose **Load Mote in 2D** in the [empty slot](unavailable-after.png).
File contents stay in this browser.

Choose **Compare a jump**. Both pictures show boundary 30.
The courier is at Y 177 on the left and 190 on the right. Open
**Show all changes**. Step back one tick on either side and choose
**Match ticks**. At boundary 29, only the next input differs. A sends
Right and Jump (6). B sends Right (2). That command produces the next
boundary. The trial ends at 39 and the original continues to 341.

[After, jump observations](jump-after.png) · [After, phone](phone-after.png)

Other outputs are independent of the catalogue.

| File | Use |
| --- | --- |
| `framewake.mjs` and `NOTICES.txt` | Copy both into your site. Serve the module as JavaScript. It carries both Wasm binaries, shaders and styles. |
| `minimal.html` | [Small site example](minimal.html) with an ordinary relative import. Most browsers restrict module imports from a file URL. |
| `offline.html` | [The same example](minimal-after.png) with the module inlined. Open directly from disk. |
| `lookout.html` | Existing standalone 3D viewer with scene selection, lens controls and picking. Open directly from disk. |

No fetch, account, audio device, external library or worker is needed
by the module. The page must allow WebAssembly and the player's embedded
styles. The two 3D scenes also require WebGL 2.

## Mount and release

```html
<div id="demo"></div>
<script type="module">
import {mount} from "./framewake.mjs"

const host = document.querySelector("#demo")
const player = await mount(host, {source:"gantry", tick:455})
player.focus()
player.play()
// When your page removes this section, call player.dispose().
</script>
```

Use a regular HTML container in the same document, at least 180 CSS
pixels wide. The returned promise resolves after the selected boundary
has loaded. An error rejects the promise. A mount owns one shadow host
and preserves the container's existing children. Use one active or
pending mount per container. A second mount can use any other container.

| Option | Default | Contract |
| --- | --- | --- |
| `source` | `"mote"` | Choose `"mote"`, `"crossing"`, `"gantry"`, `"blood-rush"` or a `Uint8Array` with one compatible 2D project. Bytes are copied on entry. Limit 4 MiB. |
| `trial` | `false` | Choose the original or request the trial from a paired file. Requesting an absent trial fails. |
| `tick` | `0` | Initial integer boundary from zero through the selected recording's end. |
| `signal` | none | Aborting an `AbortSignal` cancels a pending mount or disposes its viewer. Late completions release their own resources. |

| Operation | Result |
| --- | --- |
| `player.state` | Fresh snapshot with `game`, `tick`, `end`, `trial`, `status`, `playing`, `lost` and `error`. Listen on the host for `framewakechange`. Its `detail` has the same shape. |
| `player.resize()` | Repaint at the host's current size. Returns backing `width` and `height`. CSS scales pixel art at the original resolution. A resize observer also fits 3D to the display up to 1920 × 1080. |
| `player.focus()` | Focus only this canvas. Space or Enter toggles playback. Left and Right step. Home and End seek. Drag a 3D picture or press A and D to orbit. Tab reaches the buttons and slider. |
| `player.play()` | Play at 60 ticks per second. Restart at zero from the end. A delayed frame selects the boundary due at that time. |
| `player.pause()` | Account for elapsed time, retain partial ticks and stop. Hiding the document also pauses. |
| `player.seek(n)` | Pause at an integer boundary and clear partial time. An invalid boundary throws before stopping playback. |
| `player.compare(other)` | Compare observations at the two current boundaries. Neither viewer moves. |
| `player.dispose()` | Stop playback and release listeners, observer, session, GPU resources and the owned child. Repeated disposal is safe. Other operations then throw. |

A context loss pauses only that 3D viewer. Recovery redraws the recorded
boundary from its retained CPU state, even if a frame was due before
the loss event arrived. Playback stays paused. The orbit
and the display size never change the recording. Dispose a viewer before
removing its host from a long-lived page. The player keeps handled canvas
shortcuts and native control keys from bubbling to the page. If the
site intercepts keys during capture, exclude the player in that handler.

## Compare one boundary

```js
const source = new Uint8Array(await file.arrayBuffer())
const a = await mount(left, {source})
try {
    const b = await mount(right, {source, trial:true})
    try {
        const result = a.compare(b)
        if (result.equal === null) console.log(result.reason)
        else console.log(result.scope, result.tick, result.differences)
    } finally { b.dispose() }
} finally { a.dispose() }
```

Different games, versions or ticks give `equal: null`. A comparable
pair returns a boolean and a list of differences with `id`, `name`,
`left` and `right`. Inspect the `scope` before reporting a match.

- Mote and Crossing compare inspector fields by entity and field,
  status, next input mask and ordered boundary events.
- Gantry compares 64 integer view fields and Blood Rush compares 30.
  Camera and graphics state are outside this comparison.

No other boundary, hidden simulation state or future input is checked.
Use [Studio](../studio/PROJECTS.md) for an investigation over a full run.

## Verify offline

The browser test needs Chrome, Python and Playwright in the local
`uv` cache. It intercepts the site example's module request with the
local file. It opens standalone pages from disk. No server is started.

```sh
uv run --offline --no-project --with playwright python -IB embed/check.py "$out/site"
bash experiments/lookout/build.sh --check
```

The [test](check.py) checks 467 status values and RGBA frames against
Studio, compares 12 WebGL images against Lookout and exercises context
loss, keyboard, touch, file replacement, scrolling and resizing. The
[lifetime test](lifetime.js) counts callbacks and observers across
cancellation, disposal and 16 repeated mounts. It checks for audio
creation. Heap retention is unmeasured.

On a Ryzen 7 3800X Linux VM with Chrome 159 and SwiftShader, release
Wasm at 480 × 270 gave these median wall times in milliseconds per
seek, draw and one-pixel readback. Each pass visited six boundaries.
The test alternated player order for two warmup passes and ten measured
passes. Browser compositing and display were outside the interval.

| Scene | Standalone | Embedded |
| --- | ---: | ---: |
| Gantry | 3.03 | 2.94 |
| Blood Rush | 6.52 | 6.73 |

Each row measures one viewer. With both embedded viewers in the same
document, the median for one pair of seeks, draws and readbacks was
8.99 ms. The paired test alternated which viewer went first and checked
the same 12 images against Lookout. Repeating on the shared host gave
4.93 and 4.83 ms for Gantry, 9.22 and 9.44 ms for Blood Rush, and
13.37 ms for the pair. Test the intended number and size of viewers on
the target GPU.
