"""Operate the offline menu page with a keyboard, mouse, finger, controller and accessibility tree."""

from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "target/lamps.html"

# A standard controller that the test drives.
PAD = """
window.pad = {connected: true, mapping: "standard", index: 0, id: "test", axes: [0, 0, 0, 0],
              buttons: Array.from({length: 17}, () => ({pressed: false}))}
navigator.getGamepads = () => [window.pad]
"""


# Record how much time the page gives to the game and to its menus.
TIMES = """
window.passed = {play: 0, menu: 0}
const instantiate = WebAssembly.instantiate
WebAssembly.instantiate = async (...args) => {
    const {instance} = await instantiate(...args), api = {...instance.exports}
    api.lamp_advance = (id, ms) => {
        const play = api.lamp_playing(id)
        passed[play ? "play" : "menu"] += ms
        const changed = instance.exports.lamp_advance(id, ms)
        if (play && !api.lamp_playing(id)) window.opened?.()
        return changed
    }
    return {instance: {exports: api}}
}
"""


class Game:
    def __init__(self, browser, width, height, shots=None, touch=False, **options):
        self.context = browser.new_context(offline=True, viewport=dict(width=width, height=height), has_touch=touch,
                                           is_mobile=touch, device_scale_factor=2 if touch else 1, **options)
        self.context.add_init_script(PAD)
        self.context.add_init_script(TIMES)
        self.page = self.context.new_page()
        self.errors, self.shots, self.touch = [], shots, touch
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.goto(PAGE.as_uri())
        expect(self.page.locator("#boot")).to_be_hidden()

    def role(self, role, name):
        return self.page.get_by_role(role, name=name, exact=True)

    def focused(self, name):
        self.page.wait_for_function(
            "name => (document.activeElement.ariaLabel ?? document.activeElement.textContent) === name", arg=name)

    # Click the picture, not the hidden control above it.
    def click(self, locator, along=.5, up=.5):
        box = locator.bounding_box()
        x, y = box["x"] + box["width"] * along, box["y"] + box["height"] * up
        self.page.touchscreen.tap(x, y) if self.touch else self.page.mouse.click(x, y)

    def press(self, *buttons):
        for button in buttons:
            self.page.evaluate("async n => { pad.buttons[n].pressed = true; "
                               "await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); "
                               "pad.buttons[n].pressed = false; "
                               "await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))) }", button)

    def pixels(self):
        return self.page.locator("#view").evaluate("async c => { await new Promise(r => requestAnimationFrame(() => "
                                                   "requestAnimationFrame(r))); return c.toDataURL() }")

    def shot(self, name):
        if self.shots:
            self.pixels()
            self.page.screenshot(path=str(self.shots / f"{name}.png"))

    def close(self):
        assert not self.errors, self.errors
        self.context.close()


def keyboard(browser, shots):
    game = Game(browser, 960, 600, shots, locale="en-GB")
    page, role = game.page, game.role
    # The button keeps the focus while the game runs.
    page.keyboard.press("Tab")
    game.focused("Pause")
    page.wait_for_timeout(200)
    game.focused("Pause")
    page.keyboard.press("Enter")
    expect(role("dialog", "Paused")).to_be_visible()
    game.focused("Continue")
    game.pixels()
    game.shot("paused")
    page.keyboard.press("ArrowDown")
    game.focused("Satchel")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    game.focused("Language")
    # Tab is the browser's own. It walks the same order and can leave the page.
    for name in ("Text size", "High contrast", "Reduce motion", "Your name", "Back"):
        page.keyboard.press("Tab")
        game.focused(name)
    page.keyboard.press("Shift+Tab")
    page.keyboard.type("Ana")
    expect(role("textbox", "Your name")).to_have_value("Ana")
    page.keyboard.press("Home")
    page.keyboard.type("J ")
    page.keyboard.press("End")
    page.keyboard.press("Backspace")
    expect(role("textbox", "Your name")).to_have_value("J An")
    # A composed character reaches the game once, when it is finished.
    client = page.context.new_cdp_session(page)
    client.send("Input.imeSetComposition", dict(text="に", selectionStart=1, selectionEnd=1))
    # A new layout in the middle of it leaves the browser's text alone.
    page.set_viewport_size(dict(width=900, height=600))
    game.pixels()
    expect(role("textbox", "Your name")).to_have_value("J Anに")
    page.set_viewport_size(dict(width=960, height=600))
    game.pixels()
    client.send("Input.insertText", dict(text="日"))
    name = role("textbox", "Your name")
    expect(name).to_have_value("J An日")
    # A click puts the browser's caret where the picture shows it.
    caret = "node => [node.selectionStart, node.selectionEnd]"
    game.click(name, .075, .7)
    assert 0 <= name.evaluate(caret)[0] < 3, name.evaluate(caret)
    page.keyboard.press("Home")
    page.keyboard.type("x")
    expect(name).to_have_value("xJ An日")
    page.keyboard.press("Backspace")
    page.keyboard.press("Control+a")
    game.pixels()
    assert name.evaluate(caret) == [0, 5]
    # A click takes the selection away, even where the selection starts.
    page.keyboard.press("Home")
    page.keyboard.press("Control+a")
    game.click(name, .02, .7)
    page.keyboard.type("x")
    expect(name).to_have_value("xJ An日")
    page.keyboard.press("Backspace")
    page.keyboard.press("End")
    size = role("slider", "Text size")
    size.focus()
    page.keyboard.press("ArrowRight")
    expect(size).to_have_attribute("aria-valuetext", "\u2068125\u2069%")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Space")
    expect(role("switch", "High contrast")).to_be_checked()
    game.shot("contrast")
    page.keyboard.press("Escape")
    game.focused("Settings")
    page.keyboard.press("Escape")
    game.focused("Lamp pond")
    page.reload()
    expect(page.locator("#boot")).to_be_hidden()
    page.keyboard.press("Escape")
    role("button", "Settings").click(force=True)
    expect(role("switch", "High contrast")).to_be_checked()
    expect(role("textbox", "Your name")).to_have_value("J An日")
    # Choose a right-to-left language. The names and the layout follow.
    role("slider", "Language").focus()
    for _ in range(3):
        page.keyboard.press("ArrowRight")
    expect(role("dialog", "الإعدادات")).to_be_visible()
    assert page.evaluate("[document.documentElement.lang, document.activeElement.ariaLabel]") == ["ar", "اللغة"]
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowLeft")
    expect(role("slider", "حجم النص")).to_have_value("150")
    game.shot("arabic")
    game.close()


def play(browser, shots):
    """Light the first lamp with the keyboard and talk to its keeper."""
    game = Game(browser, 960, 600, shots, locale="de-AT")
    page, role = game.page, game.role
    page.keyboard.down("ArrowRight")
    page.keyboard.down("ArrowUp")
    dialog = role("dialog", "Oona, Laternenwärterin")
    expect(dialog).to_be_visible()
    game.focused("Danke")
    # The held arrows still repeat. They must not reach the second answer.
    for _ in range(3):
        page.keyboard.down("ArrowRight")
    game.focused("Danke")
    page.keyboard.up("ArrowRight")
    page.keyboard.up("ArrowUp")
    text = page.locator("#" + dialog.get_attribute("aria-describedby"))
    expect(text).to_contain_text("Das ist die erste Laterne")
    game.shot("dialogue")
    frame = game.pixels()
    page.wait_for_timeout(200)
    assert game.pixels() == frame
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    expect(text).to_contain_text("Meine Großmutter")
    page.keyboard.press("Enter")
    game.focused("Laternenteich")
    game.close()


def controller(browser):
    game = Game(browser, 960, 600, locale="en-GB", reduced_motion="reduce")
    page, role = game.page, game.role
    game.press(9)
    game.focused("Continue")
    game.press(13, 15, 0)
    game.focused("Language")
    expect(role("switch", "Reduce motion")).to_be_checked()
    for _ in range(4):
        game.press(5)
    game.focused("Your name")
    game.press(0)
    game.focused("a")
    # The keys wrap after eight here, so "j" is under "b".
    game.press(0, 15, 0, 13, 0)
    expect(role("textbox", "Your name")).to_have_value("abj")
    game.press(1)
    game.focused("Your name")
    # Hold the stick. The focus moves again after a pause.
    page.evaluate("pad.axes[1] = -1")
    game.focused("Language")
    page.evaluate("pad.axes[1] = 0")
    game.press(1)
    game.focused("Settings")
    game.press(1)
    game.focused("Lamp pond")
    # Two buttons in one frame. The second must not act in the new menu.
    page.evaluate("async () => { pad.buttons[9].pressed = pad.buttons[13].pressed = true; "
                  "await new Promise(r => setTimeout(r, 100)); "
                  "pad.buttons[9].pressed = pad.buttons[13].pressed = false }")
    game.focused("Continue")
    # The page stalls for a second. A button then closes the menu. That second
    # never reaches the game, whichever device closes the menu.
    stall = ("async act => { const end = performance.now() + 1000; passed.play = passed.menu = 0; while (performance.now() < end); "
             "act === 'pad' ? pad.buttons[1].pressed = true : document.activeElement.dispatchEvent("
             "new KeyboardEvent('keydown', {code: 'Escape', bubbles: true})); "
             "await new Promise(r => setTimeout(r, 100)); pad.buttons[1].pressed = false; return passed }")
    for act in ("pad", "key"):
        passed = page.evaluate(stall, act)
        assert passed["play"] < 500, passed
        game.focused("Lamp pond")
        game.press(9)
        game.focused("Continue")
    # The focus moves in the frame of a press. The picture still has the ring on
    # the old button, so the press acts on neither.
    page.evaluate("""async () => {
        document.querySelector("[data-id='2']").focus({preventScroll: true})
        pad.buttons[0].pressed = true
        await new Promise(r => setTimeout(r, 100))
        pad.buttons[0].pressed = false
    }""")
    game.focused("Satchel")
    expect(role("dialog", "Paused")).to_be_visible()
    page.keyboard.press("ArrowUp")
    game.focused("Continue")
    # A button goes down in the frame that opens a dialogue, before anyone can
    # have seen it. It waits for the next press.
    game.press(1)
    page.evaluate("opened = () => { pad.buttons[1].pressed = true }; pad.axes[0] = .6")
    page.keyboard.down("ArrowUp")
    expect(role("dialog", "Oona, lamp keeper")).to_be_visible()
    page.keyboard.up("ArrowUp")
    page.wait_for_timeout(600)
    expect(role("dialog", "Oona, lamp keeper")).to_be_visible()
    page.evaluate("opened = null; pad.axes[0] = 0; pad.buttons[1].pressed = false")
    game.pixels()
    game.press(1)
    game.focused("Lamp pond")
    game.close()


def moving(browser, still):
    """A press during a scroll reaches the control that the picture shows."""
    game = Game(browser, 390, 400, locale="en-GB", reduced_motion="reduce" if still else "no-preference")
    page, role = game.page, game.role
    page.keyboard.press("Escape")
    game.focused("Continue")
    role("button", "Settings").evaluate("node => node.click()")
    expect(role("dialog", "Settings")).to_be_visible()
    page.wait_for_timeout(400)
    role("button", "Back").evaluate("""node => {
        node.focus({preventScroll: true})
        const canvas = document.querySelector("#view"), box = document.querySelector("[aria-label=Language]").getBoundingClientRect()
        canvas.setPointerCapture = () => {}
        const end = performance.now() + 100
        while (performance.now() < end);
        const at = {clientX: box.right - 30, clientY: box.bottom - 30, pointerId: 1, pointerType: "touch", isPrimary: true, bubbles: true}
        canvas.dispatchEvent(new PointerEvent("pointerdown", at))
        canvas.dispatchEvent(new PointerEvent("pointerup", at))
    }""")
    expect(role("dialog", "Einstellungen")).to_be_visible()
    # The focus is off the picture. A late frame must show it before A acts.
    page.wait_for_timeout(400)
    role("button", "Zurück").evaluate("""async node => {
        node.focus({preventScroll: true})
        const end = performance.now() + 100
        pad.buttons[0].pressed = true
        while (performance.now() < end);
        await new Promise(r => setTimeout(r, 300))
        pad.buttons[0].pressed = false
    }""")
    expect(role("dialog", "Einstellungen")).to_be_visible()
    game.pixels()
    game.press(0)
    game.focused("Einstellungen")
    game.close()


def finger(browser, shots, width, height):
    game = Game(browser, width, height, shots, touch=True, locale="ja-JP")
    page, role = game.page, game.role
    page.locator("#menu").tap()
    expect(role("dialog", "一時停止")).to_be_visible()
    game.click(role("button", "かばん"))
    bag = role("group", "かばん")
    expect(bag).to_be_visible()
    game.shot(f"satchel-{width}")
    client = page.context.new_cdp_session(page)

    def drag(x, y, by):
        send = lambda kind, at: client.send("Input.dispatchTouchEvent", dict(
            type=kind, touchPoints=[dict(x=x, y=at)] if at is not None else []))
        send("touchStart", y)
        for part in range(1, 9):
            send("touchMove", y + by * part / 8)
        send("touchEnd", None)

    first = bag.get_by_role("button").first
    box, inside = first.bounding_box(), bag.bounding_box()
    drag(box["x"] + 30, inside["y"] + inside["height"] - 20, -inside["height"])
    assert first.bounding_box()["y"] < box["y"] - 20
    expect(role("dialog", "かばん")).to_be_visible()
    last = bag.get_by_role("button").last
    for _ in range(8):
        box = last.bounding_box()
        if box["y"] + box["height"] <= inside["y"] + inside["height"]:
            break
        drag(box["x"] + 30, inside["y"] + inside["height"] - 20, 40 - inside["height"])
    game.click(last)
    expect(page.locator("#mirror p")).to_contain_text("リボン")
    page.keyboard.press("Escape")
    game.click(role("button", "設定"))
    size = role("slider", "文字の大きさ")
    box = size.bounding_box()
    game.click(size, .97, 1 - 20 / box["height"])
    expect(size).to_have_value("200")
    game.shot(f"settings-{width}")
    # A tap on a field gives it the real focus, which opens a phone's keyboard.
    field = role("textbox", "名前")
    for _ in range(8):
        box = field.bounding_box()
        if box["y"] + box["height"] < height - 70:
            break
        drag(width / 2, height / 2, -height / 4)
    game.click(field, .5, .7)
    assert field.evaluate("node => node === document.activeElement")
    box = field.bounding_box()
    assert box["height"] > 44 and box["x"] >= 0 and box["x"] + box["width"] <= width
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    # Hold a finger on the first lamp until Mote reaches it.
    view = page.locator("#view").bounding_box()
    wide = min(view["width"], view["height"] * 16 / 9)
    x = view["x"] + view["width"] / 2 + wide * (80 / 320 - .5)
    y = view["y"] + view["height"] / 2 + wide * 9 / 16 * (76 / 180 - .5)
    client.send("Input.dispatchTouchEvent", dict(type="touchStart", touchPoints=[dict(x=x, y=y)]))
    expect(role("dialog", "ランプ番のウーナ")).to_be_visible()
    client.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
    game.shot(f"dialogue-{width}")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    game.close()


def tiny(browser):
    """A stage below the menu's smallest layout still opens every page."""
    for scale in (1, 2):
        context = dict(locale="en-GB", touch=scale == 2)
        game = Game(browser, 150, 400, **context)
        game.page.keyboard.press("Escape")
        expect(game.role("dialog", "Paused")).to_be_visible()
        game.page.set_viewport_size(dict(width=120, height=300))
        game.pixels()
        game.page.keyboard.press("ArrowDown")
        game.focused("Satchel")
        game.page.keyboard.press("ArrowDown")
        game.page.keyboard.press("Enter")
        game.focused("Language")
        game.page.keyboard.press("ArrowRight")
        expect(game.role("dialog", "Einstellungen")).to_be_visible()
        game.close()


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as driver:
        chrome = driver.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        keyboard(chrome, folder)
        play(chrome, folder)
        controller(chrome)
        for still in (False, True):
            moving(chrome, still)
        tiny(chrome)
        for w, h in ((390, 844), (320, 568), (568, 320)):
            finger(chrome, folder, w, h)
        chrome.close()
    print("Keyboard, mouse, touch, controller, text entry, languages and saved settings passed")
