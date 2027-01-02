"""Operate the offline Streaks page in Chrome.

Usage: browser_test.py DIRECTORY [SCREENSHOTS]
The directory has the recordings of extensions/verify.py, made by the native program.
"""
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
PAGE = ROOT / "target/stretch.html"
SIZES = ((1366, 900), (768, 1024), (390, 844), (320, 568), (844, 390))
# The test alone moves the page's clock and calls its frames.
CLOCK = """
let now = 0, next = null
performance.now = () => now
window.requestAnimationFrame = f => { next = f; return 1 }
window.framesTo = (every, to) => { while (now + every <= to) { now += every; const f = next; next = null; f(now) } }
window.keyAt = (at, type, code) => { now = at; const e = new KeyboardEvent(type, {code, bubbles: true}); Object.defineProperty(e, 'timeStamp', {value: at}); document.body.dispatchEvent(e) }
"""


class Streaks:
    def __init__(self, browser, script="", size=(1100, 1120), **options):
        self.errors, self.asked = [], []
        self.page = browser.new_page(offline=True, viewport={"width": size[0], "height": size[1]}, **options)
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("request", lambda r: self.asked.append(r.url))
        if script:
            self.page.add_init_script(script)
        self.page.goto(PAGE.as_uri())
        expect(self.page.locator("#boot")).to_be_hidden()

    def press(self, name):
        self.page.get_by_role("button", name=name, exact=True).click()

    def to(self, at, every=1000 / 60):
        self.page.evaluate("([every, to]) => framesTo(every, to)", [every, at])

    def tick(self):
        return self.page.locator("output").inner_text()

    def saved(self):
        with self.page.expect_download() as file:
            self.press("Save the recording")
        return Path(file.value.path()).read_bytes()

    def close(self):
        self.page.close()
        assert not self.errors, self.errors
        assert all(url.startswith(("file:", "blob:", "data:")) for url in self.asked), self.asked


def built_in(browser, native):
    """The page makes the same file as the native program, at any frame rate."""
    for game, end, over in (("Mote", 124, 1), ("Crossing", 341, 3)):
        for every in (1000 / 144, 1000 / 60, 250):
            s = Streaks(browser, CLOCK)
            s.press(game)
            s.to(7000, every)
            assert s.tick() == f"Tick {end} of {end}", s.tick()
            expect(s.page.locator("#list button")).to_have_count(over)
            assert s.saved() == (native / f"{game.lower()}.fwrn").read_bytes(), (game, every)
            s.close()
    print("The page and the native program made the same recordings of both games, at 144, 60 and 4 frames a second.")


def trial(browser):
    """Look back, go on with other keys, and come back to the first run."""
    s = Streaks(browser, CLOCK)
    page = s.page
    s.press("Crossing")
    s.to(7000)
    first = s.saved()
    s.press("Play the same keys without it")
    expect(page.locator("#same")).to_have_text("The game did the same at all 342 boundaries, and its whole state was the same in 22 saves. Nothing of the package is there.")
    expect(page.get_by_role("button", name="Go on from here")).to_be_disabled()
    # A streak in the list leads to its last tick.
    page.locator("#list button").nth(2).click()
    s.to(7100)
    assert s.tick() == "Tick 298 of 341"
    expect(page.locator("#goal")).to_contain_text("Streak of 3, and 1 tick to make it longer.")
    page.locator("#at").fill("270")
    s.to(7200)
    assert s.tick() == "Tick 270 of 341"
    # Time stands still while somebody looks back.
    s.to(9000)
    assert s.tick() == "Tick 270 of 341"
    s.press("Go on from here")
    page.evaluate("keyAt(9001, 'keydown', 'ArrowRight')")
    s.to(9200)
    page.evaluate("keyAt(9201, 'keydown', 'Space')")
    page.evaluate("keyAt(9202, 'keyup', 'Space')")
    s.to(9600)
    # A tap between two frames is a jump. It came in time, so the streak has one more.
    expect(page.locator("#goal")).to_contain_text("Streak of 4")
    assert s.saved() != first
    s.press("Back to the first run")
    s.to(9700)
    assert s.tick() == "Tick 341 of 341" and s.saved() == first
    expect(page.get_by_role("button", name="Back to the first run")).to_be_disabled()
    s.close()
    print("A trial from tick 270 had a longer streak, and the first run came back to the byte.")


def sizes(browser, shots):
    for width, height in SIZES:
        touch = width < 1000
        s = Streaks(browser, size=(width, height), has_touch=touch)
        page = s.page
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        for control in page.locator("button:visible, input:visible").all():
            box = control.bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= width and box["height"] >= 44, (width, box)
        s.press("Play")
        if touch:
            expect(page.locator("#pad")).to_be_visible()
            page.get_by_role("button", name="Left", exact=True).tap()
        else:
            page.keyboard.press("ArrowLeft")
        page.wait_for_function("() => Number(document.querySelector('#at').value) > 20")
        # The keyboard alone can look back.
        page.locator("#at").focus()
        page.keyboard.press("Home")
        page.wait_for_function("() => document.querySelector('output').textContent.startsWith('Tick 0 of')")
        s.close()
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
        s = Streaks(browser, CLOCK)
        s.press("Crossing")
        s.to(7000)
        s.press("Play the same keys without it")
        s.page.locator("#at").fill("270")
        s.to(7100)
        s.page.screenshot(path=shots / "streaks.png")
        s.close()
        s = Streaks(browser, CLOCK, size=(390, 844), has_touch=True, is_mobile=True, device_scale_factor=2)
        s.to(1600)
        s.page.screenshot(path=shots / "streaks-phone.png", full_page=True)
        s.close()
    print("Keys, touch and five window sizes passed.")


if __name__ == "__main__":
    with sync_playwright() as pw:
        chrome = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        built_in(chrome, Path(sys.argv[1]))
        trial(chrome)
        sizes(chrome, Path(sys.argv[2]) if len(sys.argv) > 2 else None)
        chrome.close()
