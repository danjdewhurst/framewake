"""Operate the offline Orchard page in Chrome.

Usage: browser_test.py [SCREENSHOTS]
"""

from pathlib import Path
import re
import sys

from playwright.sync_api import expect, sync_playwright

PAGE = Path(__file__).resolve().parents[3] / "target/orchard.html"

# Every sound that the page starts, without a loudspeaker.
SOUNDS = """(() => {
    window.played = 0
    const start = OscillatorNode.prototype.start
    OscillatorNode.prototype.start = function (...a) { played++; return start.apply(this, a) }
})()"""
# The test alone moves the page's clock and calls its frames.
CLOCK = """(() => {
    let time = 1000, calls = []
    performance.now = () => time
    window.requestAnimationFrame = call => calls.push(call)
    window.frameAt = at => { time = at; const due = calls; calls = []; for (const call of due) call(at) }
    window.keyAt = (at, kind, code) => {
        time = at
        const event = new KeyboardEvent(kind, {code, bubbles: true})
        Object.defineProperty(event, "timeStamp", {value: at})
        document.body.dispatchEvent(event)
    }
    // Frames at this rate between two moments, with the last one at the end.
    window.framesTo = (every, to) => { while (time < to) frameAt(Math.min(to, time + every)) }
})()"""


class Orchard:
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

    def number(self, name):
        return int(re.match(r"[\d,]+", self.fact(name))[0].replace(",", ""))

    def tick(self, least):
        self.page.wait_for_function("least => Number(document.querySelector('#facts dd')?.textContent.replace(',', '')) >= least", arg=least, timeout=60000)

    def slide(self, name, value):
        self.page.get_by_label(name).fill(str(value))

    def close(self):
        width = self.page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
        assert width[0] <= width[1], width
        assert not self.errors and not self.requests, (self.errors, self.requests)
        self.context.close()


def watch(browser, shots):
    """The pilot on a bad line: corrections, their details and a replay."""
    orchard = Orchard(browser, 1100, 1250, SOUNDS)
    page = orchard.page
    for name, value, said in [("Delay each way", 12, "200 ms"), ("Jitter", 9, "0–150 ms"), ("Lost", 15, "15%")]:
        orchard.slide(name, value)
        expect(page.locator(f"output:text-is('{said}')")).to_be_visible()
    page.get_by_label("Sound").check()
    page.wait_for_function("() => document.querySelectorAll('#list button').length >= 2", timeout=90000)
    orchard.tick(1200)
    expect(page.locator("#none")).to_be_hidden()
    first = page.locator("#list button").last
    first.click()
    expect(page.locator("#what")).to_contain_text("Your keys for it were")
    wrong = page.locator("#one tr.apart").first
    name, guess, real = wrong.locator("th, td").all_inner_texts()
    assert guess != real and f"{name}: {guess} → {real}" in first.inner_text()
    if shots:
        orchard.button("Pause").click()
        orchard.button("Replay the session").click()
        page.evaluate("document.activeElement.blur()")
        page.screenshot(path=shots / "orchard.png")
        orchard.button("Pause").click()
    # The one that is chosen stays chosen while others come, and can be let go.
    assert first.get_attribute("aria-pressed") == "true"
    first.click()
    expect(page.locator("#one")).to_be_hidden()
    assert orchard.number("Guesses right") > 100 and 0 < page.evaluate("played") <= orchard.number("Sounds")

    # One tick at a time, and nothing by itself.
    orchard.button("Pause").click()
    page.wait_for_timeout(100)
    now = orchard.number("Server tick")
    page.wait_for_timeout(300)
    assert orchard.number("Server tick") == now
    orchard.button("One tick").click()
    page.wait_for_function("t => document.querySelector('#facts dd').textContent.replace(',', '') === String(t)", arg=now + 1)
    orchard.button("Replay the session").click()
    expect(page.locator("#checked")).to_contain_text(f"All {now + 1:,} ticks of the server came out the same.")
    # A new session keeps the line, and the corrections of the old one are gone.
    orchard.button("Start again").click()
    page.wait_for_function("() => document.querySelector('#facts dd').textContent === '0'")
    expect(page.locator("#none")).to_be_visible()
    expect(page.locator("#list button")).to_have_count(0)
    assert page.get_by_label("Delay each way").input_value() == "12"
    orchard.close()


# Where the person of the page is in the picture, by their colour. The first seat is blue.
WHERE = """() => {
    const c = document.querySelector("#field"), all = c.getContext("2d").getImageData(0, 0, c.width, c.height).data
    const sums = {}
    for (let i = 0; i < all.length; i += 4) {
        const key = (all[i] << 16 | all[i + 1] << 8 | all[i + 2]).toString(16)
        if (!["2f6fb2", "d9822b", "7d4fa3"].includes(key)) continue
        const s = sums[key] ??= [0, 0]
        s[0] += i / 4 % c.width
        s[1]++
    }
    return Object.fromEntries(Object.entries(sums).map(([k, [x, n]]) => [k, x / n]))
}"""


def play(browser):
    """A key moves the person in the same tick, at any frame rate, and only with guesses."""
    ends = []
    for frame in (1000 / 30, 1000 / 60, 1000 / 144):
        orchard = Orchard(browser, 1100, 900, CLOCK)
        page = orchard.page
        run = lambda to: page.evaluate("([every, to]) => framesTo(every, to)", [frame, to])
        orchard.slide("Delay each way", 20)
        orchard.slide("Jitter", 0)
        orchard.slide("Lost", 0)
        orchard.button("Play").click()
        # Long enough for the lead to settle on this line.
        run(16000)
        expect(page.locator("#goal")).to_contain_text("Move with the arrow keys")
        before = page.evaluate(WHERE)
        page.evaluate("keyAt(16001, 'keydown', 'KeyA')")
        run(16101)
        near = page.evaluate(WHERE)
        page.evaluate("keyAt(16102, 'keyup', 'KeyA')")
        page.evaluate("keyAt(16103, 'keydown', 'KeyD')")
        run(16203)
        moved = [k for k in before if near[k] - before[k] < -20]
        # Six ticks of five pixels each. The other two have no reason to keep step with that.
        assert moved, (before, near)
        seen = orchard.fact("You see")
        # The server has not heard of it yet, so without guesses the person is where they were.
        page.get_by_label("Guess ahead").uncheck()
        run(16204)
        late = page.evaluate(WHERE)
        assert any(abs(late[k] - before[k]) < 1 for k in moved), (before, late)
        # And the page does not say that they see more than that.
        assert orchard.fact("You see").startswith("0 ticks") and not seen.startswith("0 ticks"), seen
        page.get_by_label("Guess ahead").check()
        run(16300)
        page.evaluate("keyAt(16300, 'keyup', 'KeyD')")
        # A tap that is over before the next frame still counts, and only once.
        page.evaluate("keyAt(16301, 'keydown', 'KeyW')")
        page.evaluate("keyAt(16302, 'keyup', 'KeyW')")
        run(20000)
        ends.append([orchard.fact(name) for name in ("Server tick", "You see", "Guesses right", "Ticks done again", "Datagrams lost", "Sounds")] + [near, late, page.evaluate(WHERE)])
        # Keys in a control do not move the person.
        page.get_by_label("Delay each way").focus()
        page.keyboard.press("ArrowRight")
        assert page.get_by_label("Delay each way").input_value() == "21"
        orchard.close()
    assert ends[0] == ends[1] == ends[2], ends


def stall(browser):
    """The server does not wait for a page that stands still, however the time is cut."""
    ends = []
    for parts in ([1500], [750, 750], [100] * 15):
        orchard = Orchard(browser, 1100, 900, CLOCK)
        page, at = orchard.page, 5000
        page.evaluate("framesTo(1000 / 60, 5000)")
        was = orchard.number("Server tick")
        for part in parts:
            at += part
            page.evaluate("at => frameAt(at)", at)
        assert orchard.number("Server tick") == was + 90
        ends.append([orchard.fact(name) for name in ("Server tick", "You see", "Guesses right", "Sounds")] + [page.evaluate(WHERE)])
        # Two hours at once are only the rest of the session.
        page.evaluate("frameAt(7200000)")
        assert orchard.number("Server tick") == 36000
        expect(page.locator("#goal")).to_have_text("Ten minutes are over. Start again.")
        orchard.close()
    assert ends[0] == ends[1] == ends[2], ends


def listen(browser):
    """Each sound plays, with guesses and without, and also two of them in one frame."""
    for guess in (True, False):
        orchard = Orchard(browser, 1100, 900, SOUNDS + ";" + CLOCK)
        page = orchard.page
        page.get_by_label("Guess ahead").set_checked(guess)
        page.get_by_label("Sound").check()
        # A slow page, so that more than one sound falls into a frame now and then.
        page.evaluate("framesTo(250, 60000)")
        assert page.evaluate("played") == orchard.number("Sounds") > 20
        # A correction of a guess that was hidden does not say that somebody saw it.
        page.locator("#list button").first.click()
        expect(page.locator("#what")).to_contain_text("came when you saw tick" if guess else "but you saw only snapshots")
        expect(page.locator("#what")).to_contain_text("moved you by" if guess else "you did not see that. In the picture, red")
        if not guess:
            assert orchard.fact("Sounds").endswith(", 0 of them wrong")
        orchard.close()


def small(browser, shots):
    for width, height in [(390, 844), (320, 568), (844, 390)]:
        orchard = Orchard(browser, width, height, has_touch=True, is_mobile=True, device_scale_factor=2)
        orchard.button("Play").tap()
        for control in orchard.page.locator("button:visible, label:has(input):visible").all():
            box = control.bounding_box()
            assert box["height"] >= 44 and box["width"] >= 44, control.inner_text()
        orchard.tick(60)
        orchard.button("Right").tap()
        orchard.button("Throw").tap()
        if width == 390:
            orchard.button("Watch the pilot").tap()
            orchard.tick(400)
            if shots:
                orchard.page.screenshot(path=shots / "orchard-phone.png")
        orchard.close()


def main():
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as play_:
        browser = play_.chromium.launch(channel="chrome", chromium_sandbox=True)
        watch(browser, shots)
        play(browser)
        stall(browser)
        listen(browser)
        small(browser, shots)
        browser.close()
    print("The Orchard page passed.")


main()
