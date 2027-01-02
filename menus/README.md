# Menus and dialogue

Build menus that a player can use with a keyboard, mouse, finger or
controller, in their own language and at a text size they can read. Your game
describes each screen in Blood. This package lays it out, moves the focus,
draws it and reports names and values for a screen reader.

![A lamp keeper talks in German after Mote lights the first lamp](../docs/menus-dialogue.png)

## Try the lamp pond

```sh
export BLOOD_OFFLINE=1 BLOOD_WASM_LD="$(command -v wasm-ld)"
mkdir -p target
blood build lampweb --target wasm32-unknown-unknown --emit cdylib --release -o target/lamps.wasm
blood run webexport.main -- lamps
```

Open `target/lamps.html` in Chrome. It works offline.

1. Hold **Right** and **Up** until Mote lights the lamp on the left. Oona, the
   lamp keeper, talks to you.
2. Press **Escape** and open **Settings**. Change the language, the text size,
   the contrast and the motion. Each change shows at once.
3. Write your name. Oona uses it at the next lamp.
4. Open **Satchel** and scroll the list.

| Device | Move | Choose | Go back or pause |
| --- | --- | --- | --- |
| Keyboard | Arrow keys or **Tab** | **Enter** or **Space** | **Escape** |
| Controller | D-pad or left stick, shoulder buttons step through | **A** | **B**, or **Start** to pause |
| Mouse or finger | Scroll with the wheel or a drag | Click or tap | The button on screen |

With a controller, choose the name field to open keys on the screen.

Without a browser, save a picture of any page or check the translations.

```sh
blood build lampcli.main --release -o target/lampcli
target/lampcli frame settings ar 390x844 target/settings.png --text 200 --contrast
target/lampcli check
target/lampcli cost
```

## Use it in a game

Add `menus`, `typeset`, `draw` and `framewake` to your dependencies. Build a
`Screen` from your own state after each event and pass it to one `Menu`.

```blood
const RESUME: u32 = 1
const VOLUME: u32 = 2

struct Pause { menu: menus.Menu, volume: i32 }

fn Pause.refresh(mut p: Pause, fonts: typeset.Fonts) -> bool {
    let s = menus.Screen.new(1, "Paused")
    s.heading("Paused")
    s.button(RESUME, "Continue")
    s.slider(VOLUME, "Volume", p.volume, 0, 100, 10, "${p.volume}%")
    p.menu.show(fonts, move s, menus.Look {}, 960, 540)
}

// Returns false when the menu should close.
fn Pause.input(mut p: Pause, fonts: typeset.Fonts, input: menus.Input) -> bool {
    match p.menu.input(input) {
        .Back => return false
        .Press { id } => if id == RESUME { return false }
        .Change { id, value } => if id == VOLUME { p.volume = value }
        _ => {}
    }
    p.refresh(fonts)
}
```

Draw your game first, then call `Menu.paint`. While a menu is open, call
`Menu.advance` with real milliseconds before each picture. Do this with reduced
motion too, because it also shows what scrolled. [The demo's
screens](demo/screens.blood) show every control.

- **Layout.** `column`, `row`, `flow` and `list` hold other parts until
  `close`. A row stacks when its parts do not fit. A screen that is too tall
  scrolls.
- **Focus.** It follows reading order and returns to the same control when
  the player comes back. A long dialogue opens at its first line. **Accept**
  shows a hidden button before it presses it. A screen that the player opens
  again starts with its old focus in view, not at its old scroll position.
- **Text entry.** A field holds one line with a character limit. Send `Text`
  for typed letters, or `Write` when the platform has its own field. Show
  `Screen.keys` while `Menu.typing` names a field.
- **Hosts.** Call `input` with positions in view pixels. Ignore the repeats of
  a direction that was already down when a menu opened. `Menu.report` follows
  the panel while it moves.
- **Look.** `text` scales from 100% to 200%. `density` is the display's pixel
  ratio. `contrast` uses black, white and yellow. `still` turns off sliding.
  `right` mirrors the layout. Follow the player's system settings on the
  first visit, as [the page](web/lamps.mjs) does.

`Screen.valid` refuses controls without a name, repeated IDs and values out of
range. `Menu.show` then returns false and keeps the old screen. It also refuses
a view under 160 layout pixels or lists too deep for the width.

## Keep menus out of the replay

`Menu`, `Look`, the language and the player's name are presentation. Do not
put them in game state or a recording. [The demo session](demo/session.blood)
stops ticks while a menu is open and passes it no game input. It keeps the
clock, so a pause does not lose part of a tick.
[A test](cli/main_tests.blood) plays one route twice. One run opens menus and
changes the language, text size and name throughout. Both recordings are the
same bytes.

## Screen readers and platform gaps

`Menu.report` lists every part in reading order with its role, name, value and
place. A host copies that into its platform's own controls.

| Host | Support |
| --- | --- |
| Web page | Real HTML controls lie over the picture. They carry roles, names, values, language and direction. Browser focus and menu focus stay together. The browser's text field handles composition and a phone's keyboard. |
| SDL2 window | None. SDL2 has no way to reach a screen reader. You can send `Menu.report` to your own speech output. |

Know these limits before you rely on it:

- The browser test reads roles, names, values and focus in Chrome. Nobody has
  tested the page with NVDA, JAWS, VoiceOver, TalkBack or Orca yet.
- Only the menus are accessible without sight. The pond itself is not.
- The picture ignores the system's forced colours. Use **High contrast**.
- The text setting stops at 200%. The browser zoom can enlarge the page further.
- The controller test uses a simulated standard gamepad, not a physical one.
- The translations were written for this demo. Native speakers have not
  reviewed them.
- [Some scripts](../typeset/README.md#what-it-covers) cannot be shaped yet.

Normal colours keep text at a contrast of at least 4.5:1 and edges at 3:1. High
contrast raises text to 7:1. Every control is at least 44 pixels high and wide
at 100%. A disabled control also loses its box, so colour is not its only sign.

## Cost

One release run of `lampcli cost` took 2,000 samples at 960 × 540 on one
thread of a shared virtual machine. Drawing the open settings menu took a median
of 98 to 113 µs and 174 µs at p99, without a heap allocation. That excludes the
game's own picture. Changing one setting lays the screen out again. It took a
median of 66 to 238 µs and 361 µs at p99, with about 700 to 2,000 allocations.

## Check it

```sh
blood test --engine native typeset menus
python3 -IB menus/web/browser_test.py target/shots
```

The browser test needs Playwright and Chrome. It opens the page offline and
uses a keyboard, mouse, touch and a simulated controller on four display sizes.
