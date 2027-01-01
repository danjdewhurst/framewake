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
    night.drawn_by("Software")
    expect(page.locator("#device")).to_be_hidden()
    gone = int(night.fact("Tick"))
    night.tick(gone + 20)
    assert night.fact("Draw calls") == "none"
    expect(notice).to_contain_text("The device came back at tick", timeout=10000)
    night.drawn_by("WebGL 2")
    night.tick(560)
    # Count the flames' green on the screen. Nothing else in the yard has it.
    page.get_by_label("Lights").uncheck()
    page.get_by_label("Colour grade").uncheck()
    green = page.evaluate("""() => new Promise(done => requestAnimationFrame(() => {
        const copy = document.createElement("canvas"); copy.width = 320; copy.height = 180
        const flat = copy.getContext("2d"); flat.drawImage(document.querySelector("#device"), 0, 0)
        const data = flat.getImageData(0, 0, 320, 180).data
        let n = 0; for (let i = 0; i < data.length; i += 4) if (data[i] === 40 && data[i + 1] === 255 && data[i + 2] === 90) n++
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
        phone(browser, shots)
        browser.close()
    print("The Nightwatch page passed.")


main()
