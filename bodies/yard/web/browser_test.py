"""Operate the offline scrapyard page and compare its recordings with the native game.

Usage: browser_test.py NATIVE_YARD [SCREENSHOTS]
"""

from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

PAGE = Path(__file__).resolve().parents[3] / "target/yard.html"


class Game:
    def __init__(self, browser, width, height, touch=False, **options):
        self.context = browser.new_context(offline=True, viewport=dict(width=width, height=height), has_touch=touch,
                                           is_mobile=touch, device_scale_factor=2 if touch else 1, **options)
        self.page = self.context.new_page()
        self.errors, self.requests = [], []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("request", lambda r: self.requests.append(r.url) if r.url.startswith("http") else None)
        self.page.goto(PAGE.as_uri())
        expect(self.page.locator("#boot")).to_be_hidden()
        self.canvas = self.page.get_by_role("application", name="Scrapyard", exact=True)

    def button(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    def ticks(self):
        now, end = self.page.locator("#position").inner_text().split(" / ")
        return int(now), int(end)

    def reach(self, tick):
        self.page.wait_for_function("t => parseInt(document.querySelector('#position').textContent) >= t", arg=tick)

    def text(self, name, value):
        expect(self.page.locator("#" + name)).to_have_text(value)

    def pixels(self):
        return self.canvas.evaluate("c => c.toDataURL()")

    def save(self, path):
        with self.page.expect_download() as file:
            self.button("Save run").click()
        file.value.save_as(path)
        return path.read_bytes()

    def seek(self, tick):
        self.page.get_by_role("slider", name="Tick").fill(str(tick))
        self.page.wait_for_function("t => document.querySelector('#position').textContent.startsWith(t + ' /')", arg=tick)

    def close(self):
        width = self.page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
        assert width[0] <= width[1], width
        assert not self.errors and not self.requests, (self.errors, self.requests)
        self.context.close()


def native(yard, *args):
    return subprocess.run([yard, *map(str, args)], check=True, capture_output=True, text=True, timeout=60).stdout


def desktop(browser, yard, work, shots):
    game = Game(browser, 1280, 900)
    page = game.page
    # The demo that the browser records has the native world at every tick.
    game.button("Load the demo").click()
    game.text("notice", "The demo is ready. Choose Roll.")
    assert game.ticks() == (0, 720)
    native(yard, "demo", work / "native.fwrn")
    # The tool never writes over a file, such as the source of a branch.
    kept = (work / "native.fwrn").read_bytes()
    for args in (["demo"], ["branch", work / "native.fwrn", 300], ["frame", work / "native.fwrn", 168]):
        for out in (work / "native.fwrn", f"{work}/./native.fwrn"):
            assert subprocess.run([yard, *map(str, args), str(out)], capture_output=True, timeout=60).returncode == 1
    assert (work / "native.fwrn").read_bytes() == kept
    game.save(work / "web.fwrn")
    said = native(yard, "compare", work / "web.fwrn", work / "native.fwrn")
    assert "Compared boundaries 0 to 720. 0 and 0 ticks" in said and "The inputs are the same.\nThe worlds are the same." in said, said
    # The picture of one tick is the same too, so transforms agree after drawing.
    game.seek(150)
    native(yard, "frame", work / "native.fwrn", 150, work / "150.png")
    same = page.evaluate("""async data => {
        const image = new Image(); image.src = "data:image/png;base64," + data; await image.decode()
        const other = document.createElement("canvas"); other.width = 480; other.height = 270
        const c = other.getContext("2d"); c.drawImage(image, 0, 0)
        const left = c.getImageData(0, 0, 480, 270).data
        const right = document.querySelector("canvas").getContext("2d").getImageData(0, 0, 480, 270).data
        return left.every((value, n) => value === right[n])
    }""", __import__("base64").b64encode((work / "150.png").read_bytes()).decode())
    assert same
    # Roll, stop and step with the keyboard.
    game.canvas.focus()
    page.keyboard.press("Space")
    game.reach(160)
    page.keyboard.press("Space")
    expect(game.button("Roll")).to_be_enabled()
    at = game.ticks()[0]
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowRight")
    game.text("position", f"{at - 1} / 720")
    expect(game.button("Fire")).to_be_disabled()
    if shots:
        game.seek(168)
        page.evaluate("scrollTo(0, 0)")
        page.screenshot(path=shots / "yard.png")
    # Play on from a tick. The first run stays, and the page names the split.
    game.seek(40)
    game.button("Play on from here").click()
    expect(game.canvas).to_be_focused()
    page.keyboard.press("Space")
    game.reach(60)
    expect(page.locator("#kept")).to_contain_text("The other run has 720 ticks. The two differ first at tick 4")
    game.text("shots", "1")
    game.button("Switch runs").click()
    game.text("notice", "Switched to the other run.")
    assert game.ticks()[1] >= 720
    game.button("Watch run").click()
    game.text("mode", "Recording")
    game.seek(720)
    game.button("Back to live").click()
    # Damage and foreign files change nothing.
    good = (work / "native.fwrn").read_bytes()
    for name, data in {"cut.fwrn": good[:-1], "bad.fwrn": good[:9000] + bytes([good[9000] ^ 4]) + good[9001:], "empty.fwrn": b""}.items():
        (work / name).write_bytes(data)
        before = game.ticks()[1]
        page.locator("#file").set_input_files(work / name)
        game.text("notice", "This file is not a complete scrapyard recording. Nothing changed.")
        assert game.ticks()[1] >= before
        game.button("Watch run").click()
        game.text("mode", "Recording")
        game.button("Back to live").click()
        game.text("mode", "Live")
    page.locator("#file").set_input_files(work / "native.fwrn")
    game.text("notice", "Every tick of this file replays to the same result.")
    # Play by hand with a held key, a tap and the on-screen buttons. The
    # native game then replays the browser's run.
    game.button("New run").click()
    game.canvas.focus()
    page.keyboard.down("ArrowUp")
    page.wait_for_function("() => parseInt(document.querySelector('#aim').textContent) >= 45")
    page.keyboard.up("ArrowUp")
    game.button("Fire").click()
    game.text("shots", "1")
    game.button("Release barrel").focus()
    page.keyboard.press("Enter")
    expect(game.button("Release barrel")).to_be_disabled()
    expect(game.canvas).to_be_focused()
    game.reach(200)
    game.save(work / "hand.fwrn")
    assert "Every contact, joint and transform matches" in native(yard, "verify", work / "hand.fwrn")
    game.close()


def splinters(browser, work):
    """Cosmetic bodies change the picture and never the recording."""
    game = Game(browser, 1000, 800)
    box = game.page.get_by_role("checkbox")
    expect(box).to_be_checked()
    game.button("Load the demo").click()
    game.text("mode", "Recording")
    # Stop a rolling film with splinters in the air. A seek to the same tick
    # shows the same yard without them.
    for shown in [True, False]:
        box.set_checked(shown)
        game.seek(54)
        game.button("Roll").click()
        game.reach(66)
        game.button("Stop").click()
        expect(game.button("Roll")).to_be_enabled()
        at, rolled = game.ticks()[0], game.pixels()
        game.seek(at - 1)
        game.seek(at)
        assert at < 80 and (game.pixels() != rolled) == shown, (at, shown)
    assert game.save(work / "splinters.fwrn") == (work / "web.fwrn").read_bytes()
    game.close()
    calm = Game(browser, 1000, 800, reduced_motion="reduce")
    expect(calm.page.get_by_role("checkbox")).not_to_be_checked()
    calm.close()


def phone(browser, shots):
    game = Game(browser, 390, 844, touch=True)
    for button in game.page.locator("button:visible").all():
        box = button.bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44, button.inner_text()
    game.button("Fire").tap()
    game.text("shots", "1")
    game.button("Raise").tap()
    aim = game.page.locator("#aim")
    game.page.wait_for_function("() => document.querySelector('#aim').textContent !== '35°'")
    assert 36 <= int(aim.inner_text()[:-1]) <= 50
    game.reach(70)
    if shots:
        game.page.screenshot(path=shots / "yard-phone.png")
    game.button("Watch run").tap()
    game.text("mode", "Recording")
    game.seek(30)
    game.button("Play on from here").tap()
    game.reach(40)
    game.close()
    small = Game(browser, 320, 568, touch=True)
    small.close()
    wide = Game(browser, 844, 390, touch=True)
    wide.close()


def speed(browser):
    game = Game(browser, 1000, 800)
    game.button("Load the demo").click()
    game.text("mode", "Recording")
    print(game.page.evaluate("""async () => {
        const range = document.querySelector("#tick"), times = []
        for (let n = 0; n < 200; n++) {
            range.value = n * 3 % 720
            const start = performance.now()
            range.dispatchEvent(new Event("input"))
            times.push(performance.now() - start)
            if (n % 20 === 0) await new Promise(requestAnimationFrame)
        }
        times.sort((a, b) => a - b)
        return "Seek in the browser: median " + times[100].toFixed(1) + " ms, p99 " + times[198].toFixed(1) + " ms"
    }"""))
    game.close()


def main():
    yard = Path(sys.argv[1]).resolve()
    shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as play:
        browser = play.chromium.launch(channel="chrome", chromium_sandbox=True)
        desktop(browser, yard, Path(temp), shots)
        splinters(browser, Path(temp))
        phone(browser, shots)
        speed(browser)
        browser.close()
    print("The scrapyard page passed.")


main()
