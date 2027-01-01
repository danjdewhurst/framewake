"""Operate the offline Nightwatch page in Chrome.

Usage: browser_test.py [SCREENSHOTS]
"""

from pathlib import Path
import re
import sys

from playwright.sync_api import expect, sync_playwright

PAGE = Path(__file__).resolve().parents[3] / "target/night.html"

# Keep the state of each tick that the page shows.
WATCH = """() => {
    const facts = document.querySelector("#facts"), seen = window.seen = {}
    const note = () => { const all = facts.querySelectorAll("dd"); seen[all[0].textContent] = all[1].textContent }
    new MutationObserver(note).observe(facts, {childList: true, characterData: true, subtree: true})
}"""
NO_DEVICE = """(() => {
    const context = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function (kind, options) { return kind === "webgl2" ? null : context.call(this, kind, options) }
})()"""


# The test alone moves the page's clock and calls its frames.
CLOCK = """(() => {
    let time = 1000, calls = []
    performance.now = () => time
    window.requestAnimationFrame = call => calls.push(call)
    window.frameAt = at => { time = at; const due = calls; calls = []; for (const call of due) call(at) }
    const send = (at, target, event) => {
        time = at
        Object.defineProperty(event, "timeStamp", {value: at})
        target.dispatchEvent(event)
    }
    window.keyAt = (at, kind, code) => send(at, document.body, new KeyboardEvent(kind, {code, bubbles: true}))
    window.blurAt = at => send(at, window, new Event("blur"))
    window.hideAt = (at, hidden) => {
        Object.defineProperty(document, "hidden", {value: hidden, configurable: true})
        send(at, document, new Event("visibilitychange"))
    }
    window.facts = () => [...document.querySelectorAll("#facts dd")].slice(0, 2).map(d => d.textContent)
})()"""


class Night:
    def __init__(self, browser, width, height, script=None, **options):
        self.context = browser.new_context(offline=True, viewport=dict(width=width, height=height), **options)
        self.page = self.context.new_page()
        if script:
            self.page.add_init_script(script)
        self.errors, self.requests = [], []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("request", lambda r: self.requests.append(r.url) if r.url.startswith("http") else None)
        self.page.goto(PAGE.as_uri())
        expect(self.page.locator("#boot")).to_be_hidden()

    def button(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    def fact(self, name):
        return self.page.locator(f"#facts dt:text-is('{name}') + dd").inner_text()

    def tick(self, least):
        self.page.wait_for_function("least => Number(document.querySelector('#facts dd')?.textContent) >= least", arg=least, timeout=60000)

    def drawn_by(self, name):
        expect(self.page.get_by_role("radio", name=name)).to_be_checked()

    def close(self):
        width = self.page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
        assert width[0] <= width[1], width
        assert not self.errors and not self.requests, (self.errors, self.requests)
        self.context.close()


def shot(night, shots, name):
    if shots:
        night.page.screenshot(path=shots / name)


def watch(browser, shots):
    """Two demos, one left alone and one with everything that can go wrong."""
    alone = Night(browser, 1100, 900)
    alone.page.evaluate(WATCH)
    alone.button("Watch the demo").click()
    alone.tick(560)
    shot(alone, shots, "night.png")
    alone.tick(1000)
    expect(alone.page.locator("#goal")).to_have_text("Every brazier burns, and the ghosts are gone.")
    plain = alone.page.evaluate("seen")
    alone.close()

    night = Night(browser, 1100, 900)
    page = night.page
    notice, fault = page.locator("#notice"), page.locator("#fault")
    page.evaluate(WATCH)
    night.button("Watch the demo").click()
    night.drawn_by("WebGL 2")
    night.tick(60)
    batched = int(night.fact("Draw calls"))
    page.get_by_label("Batch sprites").uncheck()
    page.wait_for_function("most => Number(document.querySelectorAll('#facts dd')[3].textContent) > most", arg=batched * 10)
    page.get_by_label("Batch sprites").check()
    night.button("Compare with software").click()
    expect(notice).to_contain_text("with built-in effects")
    said = notice.inner_text()
    most = re.search(r"at most (\d+) of 255", said)
    assert "every pixel is the same" in said or int(most[1]) <= 4, said
    for name in ["Lights", "Colour grade"]:
        page.get_by_label(name).uncheck()
    expect(page.get_by_label("Shadows")).to_be_disabled()
    night.button("Compare with software").click()
    for name in ["Lights", "Colour grade"]:
        page.get_by_label(name).check()

    # A shader that does not compile leaves the last one that worked.
    code = page.get_by_label("Shader", exact=True)
    first = code.input_value()
    code.fill("ivec4 shade(ivec4 texel, ivec2 at, ivec2 size) {\n    return wrong;\n}")
    night.button("Apply shader").click()
    expect(fault).to_contain_text("ERROR: 0:2: 'wrong'")
    expect(fault).to_contain_text("The last shader that worked stays.")
    code.fill("")
    night.button("Apply shader").click()
    expect(fault).to_have_text("Write a shade function first.")
    code.fill("ivec4 shade(ivec4 texel, ivec2 at, ivec2 size) { return ivec4(40, 255, 90, texel.a); }")
    night.button("Apply shader").click()
    expect(fault).to_have_text("The flames use this shader.")

    # The device goes away and comes back with that shader.
    night.button("Lose the device").click()
    expect(notice).to_contain_text("The graphics device went away at tick")
    # Somebody writes a broken shader while there is no device.
    good = code.input_value()
    code.fill("nonsense")
    night.button("Apply shader").click()
    expect(fault).to_have_text("No device can compile it now. The next one will.")
    night.drawn_by("Software")
    expect(page.locator("#device")).to_be_hidden()
    gone = int(night.fact("Tick"))
    night.tick(gone + 20)
    assert night.fact("Draw calls") == "none"
    expect(notice).to_contain_text("The device came back at tick", timeout=10000)
    night.drawn_by("WebGL 2")
    expect(fault).to_contain_text("The last shader that worked stays.")
    # A good one that waited for a device is the one to fall back to. The page
    # gets it after the device is gone and before the event that says so.
    code.fill(good.replace("90,", "91,"))
    page.evaluate("""() => {
        window.gone = document.querySelector("#device").getContext("webgl2").getExtension("WEBGL_lose_context")
        gone.loseContext()
        document.querySelector("#apply").click()
    }""")
    expect(fault).to_have_text("No device can compile it now. The next one will.")
    night.drawn_by("Software")
    page.evaluate("() => gone.restoreContext()")
    expect(fault).to_have_text("The flames use this shader.")
    code.fill("nonsense")
    night.button("Apply shader").click()
    expect(fault).to_contain_text("The last shader that worked stays.")
    night.tick(560)
    # Count the flames' green on the screen. Nothing else in the yard has it.
    page.get_by_label("Lights").uncheck()
    page.get_by_label("Colour grade").uncheck()
    green = page.evaluate("""() => new Promise(done => requestAnimationFrame(() => {
        const copy = document.createElement("canvas"); copy.width = 320; copy.height = 180
        const flat = copy.getContext("2d"); flat.drawImage(document.querySelector("#device"), 0, 0)
        const data = flat.getImageData(0, 0, 320, 180).data
        let n = 0; for (let i = 0; i < data.length; i += 4) if (data[i] === 40 && data[i + 1] === 255 && data[i + 2] === 91) n++
        done(n)
    }))""")
    assert green > 50, green
    page.get_by_role("radio", name="Software").check(force=True)
    night.button("Reset").click()
    assert code.input_value() == first
    night.tick(1000)
    other = page.evaluate("seen")
    shared = set(plain) & set(other)
    assert len(shared) > 200 and all(plain[t] == other[t] for t in shared), len(shared)
    night.close()


def play(browser):
    night = Night(browser, 1100, 900, NO_DEVICE)
    page = night.page
    # Without a device, software draws from the start.
    expect(page.locator("#notice")).to_have_text("This browser has no WebGL 2. Software draws the yard.")
    night.drawn_by("Software")
    expect(page.get_by_role("radio", name="WebGL 2")).to_be_disabled()
    night.button("Apply shader").click()
    expect(page.locator("#fault")).to_have_text("No device can compile it now. The next one will.")
    # Text in the editor moves nobody, and an arrow key does.
    runs = []
    for press in [None, "wasd ", "ArrowLeft"]:
        night.button("Play").click()
        expect(page.locator("#goal")).to_contain_text("Light the five braziers.")
        # The last run is gone from the page.
        page.wait_for_function("() => Number(document.querySelector('#facts dd').textContent) < 100")
        page.evaluate(WATCH)
        if press == "wasd ":
            page.get_by_label("Shader", exact=True).press_sequentially(press * 3)
        elif press:
            page.keyboard.down(press)
        night.tick(150)
        if press == "ArrowLeft":
            page.keyboard.up(press)
        runs.append(page.evaluate("seen"))
    for other, same in [(runs[1], True), (runs[2], False)]:
        late = [t for t in set(runs[0]) & set(other) if 20 <= int(t) <= 150]
        assert late and all((runs[0][t] == other[t]) == same for t in late), (same, late)
    night.close()


def frames(browser):
    """The same presses at the same times, with frames of any length."""
    night = Night(browser, 800, 600, NO_DEVICE + ";\n" + CLOCK)
    nights = night.page.evaluate("""() => [[10], [100], [17, 5, 210, 41, 27]].map((lengths, round) => {
        const keys = [[90, "keydown", "ArrowLeft"], [333, "keyup", "ArrowLeft"], [334, "keydown", "KeyW"], [412, "keydown", "KeyD"], [655, "keyup", "KeyW"], [1012, "keyup", "KeyD"], [1100, "keydown", "KeyS"], [1101, "keyup", "KeyS"]]
        const start = 2000 + 3000 * round, seen = []
        frameAt(start)
        document.querySelector("#play").click()
        let at = 0
        for (let i = 0; at < 1500; i++) {
            // Each length ends a frame at every 300 ms, to compare there.
            const next = Math.min(at + lengths[i % lengths.length], 300 * (Math.floor(at / 300) + 1))
            for (const [when, kind, code] of keys) if (when > at && when <= next) keyAt(start + when, kind, code)
            frameAt(start + next)
            at = next
            if (at % 300 === 0) seen.push(facts())
        }
        return seen
    })""")
    assert [int(tick) for tick, _ in nights[0]] == [18, 36, 54, 72, 90], nights[0]
    assert nights[0] == nights[1] == nights[2] and len({state for _, state in nights[0]}) == 5, nights
    # A night of 30 ticks with something in the middle, at 0.25 seconds.
    lone, tap, press, away, hang, stall = night.page.evaluate("""() => [
        () => {},
        // A tap and the blur come between two ticks, so no tick sees it.
        at => { keyAt(at, "keydown", "ArrowLeft"); blurAt(at + 1) },
        // Here ticks see the key before the blur.
        at => { keyAt(at, "keydown", "ArrowLeft"); blurAt(at + 50) },
        // Nobody sees the page for ten seconds. The key does not stay down.
        at => { keyAt(at, "keydown", "ArrowLeft"); hideAt(at + 1, true); keyAt(at + 5000, "keydown", "KeyD"); hideAt(at + 10000, false) },
        // The page hangs for longer than 32 bits of microseconds, then a key.
        () => {},
        at => { keyAt(at + 4300000, "keydown", "ArrowLeft"); blurAt(at + 4300000) }
    ].map((act, i) => {
        const start = 100000 + 10000000 * i
        frameAt(start)
        document.querySelector("#play").click()
        frameAt(start + 251)
        act(start + 251)
        const late = [0, 0, 0, 9999, 4300000, 4300000][i]
        frameAt(start + late + 501)
        return facts()
    })""")
    assert lone[0] == "30" and tap == lone and away == lone, (lone, tap, away)
    assert press[0] == "30" and press[1] != lone[1], press
    assert int(hang[0]) == 4300501 * 60 // 1000 and stall == hang, (hang, stall)
    night.close()


def failure(browser):
    """A device that fails and that the browser does not take away."""
    night = Night(browser, 800, 600)
    night.button("Watch the demo").click()
    night.drawn_by("WebGL 2")
    night.page.evaluate("""() => {
        const all = WebGL2RenderingContext.prototype, real = all.getError
        all.getError = function () { all.getError = real; return 1281 }
    }""")
    expect(night.page.locator("#notice")).to_contain_text("The graphics device failed at tick")
    night.drawn_by("Software")
    night.tick(int(night.fact("Tick")) + 20)
    assert night.fact("Draw calls") == "none"
    assert night.page.evaluate("() => document.querySelector('#soft').getContext('2d').getImageData(0, 0, 320, 180).data.some((v, i) => i % 4 < 3 && v > 60)")
    night.close()


def solids(browser):
    """The host alone, with plans of solids and no picture at all."""
    night = Night(browser, 800, 600)
    source = (PAGE.parents[1] / "canvas2d/web/device.mjs").read_text()
    night.page.add_script_tag(content=source + "\nwindow.createDevice = createDevice")
    result = night.page.evaluate("""async () => {
        const code = Uint8Array.from(atob(document.querySelector("#module").textContent), c => c.charCodeAt(0))
        const api = (await WebAssembly.instantiate(code, {})).instance.exports
        api.__wasm_call_ctors()
        const id = api.night_new(), at = api.blood_alloc(65536, 16) >>> 0
        const text = what => { const n = api.night_text(id, what); api.night_take(id, at, n); return new TextDecoder().decode(new Uint8Array(api.memory.buffer, at, n)) }
        const [quadVertex, quadFragment, lightVertex, lightFragment, wholeVertex, postFragment, showFragment] = [0, 1, 2, 3, 4, 5, 6].map(text)
        const canvas = Object.assign(document.createElement("canvas"), {width: 8, height: 4})
        const device = createDevice(canvas, {quadVertex, quadFragment, lightVertex, lightFragment, wholeVertex, postFragment, showFragment}, [], 0)
        const plan = (colour, saturation, pictures = 0) => new Uint32Array([0x31503243, 8, 4, 0, 0xff000000, 0x808080, saturation, 0, 1, 1, 0, 0, 1, 0, pictures, 0,
            0, 0, 0, 1, 0, 8 | 4 << 16, 0, 8 | 4 << 16, 0, colour, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        const out = [], pixels = new Uint8Array(128)
        for (const [colour, saturation] of [[0xff0000ff, 256], [0xff00ff00, 256], [0xffff0000, 256], [0xff00ff00, 0], [0xff0000ff, 256], [0xff00ff00, 256]]) {
            const fine = device.draw(plan(colour, saturation)) && device.read(pixels)
            out.push([fine, ...pixels.slice(60, 63)])
        }
        return [out, device.draw(plan(0xff0000ff, 256, 7))]
    }""")
    assert result == [[[True, 255, 0, 0], [True, 0, 255, 0], [True, 0, 0, 255], [True, 149, 149, 149], [True, 255, 0, 0], [True, 0, 255, 0]], False], result
    night.close()


def phone(browser, shots):
    for width, height in [(390, 844), (320, 568)]:
        night = Night(browser, width, height, has_touch=True, is_mobile=True, device_scale_factor=2)
        night.button("Play").tap()
        for control in night.page.locator("button:visible, label:has(input):visible").all():
            box = control.bounding_box()
            assert box["height"] >= 44 and box["width"] >= 44, control.inner_text()
        night.tick(20)
        night.button("Up").tap()
        if width == 390:
            night.button("Watch the demo").tap()
            night.tick(260)
            shot(night, shots, "night-phone.png")
        night.close()


def main():
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as play_:
        browser = play_.chromium.launch(channel="chrome", chromium_sandbox=True)
        watch(browser, shots)
        play(browser)
        frames(browser)
        failure(browser)
        solids(browser)
        phone(browser, shots)
        browser.close()
    print("The Nightwatch page passed.")


main()
