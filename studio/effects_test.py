"""Build all three web games first. Drive their unmodified offline pages in Chrome."""

from math import isclose
from pathlib import Path

from playwright.sync_api import sync_playwright


# Keep the device clock independent of the frame timestamp. Sources remain
# active until explicitly stopped or until the test delivers an ended event.
CLOCK = """
let ms = 0, id = 0
const frames = new Map()
performance.now = () => ms
window.requestAnimationFrame = fn => { frames.set(++id, fn); return id }
window.cancelAnimationFrame = key => frames.delete(key)
window.advance = (seconds, audio = seconds) => {
    ms += seconds * 1000
    device.currentTime += audio
    const pending = [...frames.values()]
    frames.clear()
    for (const fn of pending) fn(ms)
}
window.sources = []
window.AudioContext = class {
    constructor() { window.device = this }
    currentTime = 10
    state = "suspended"
    buffers = 0
    resume() { this.state = "running"; this.onstatechange() }
    suspend() { this.state = "suspended"; this.onstatechange() }
    createBuffer() { return {id: this.buffers++, copyToChannel() {}} }
    createBufferSource() {
        return {
            connect() {},
            start(at = 0) {
                this.at = at
                this.now = device.currentTime
                sources.push(this)
            },
            stop() { this.stopped = true }
        }
    }
}
window.events = () => sources.map(v => [v.buffer.id, v.at, v.at - v.now, !!v.stopped])
"""


def load(browser, game):
    page = browser.new_page(offline=True, viewport={"width": 1440, "height": 900})
    page.add_init_script(CLOCK)
    page.set_default_timeout(5000)
    page.goto(Path(f"target/{game}.html").resolve().as_uri())
    button = "#soundToggle" if game == "framewake" else "#audio"
    page.locator(button).click()
    page.wait_for_function("window.device?.state === 'running'", polling=20)
    return page


def check(page, cues, rate=1):
    events = page.evaluate("events()")
    assert [e[0] for e in events] == [clip for tick, clip in cues], events
    for (_, at, delay, stopped), (tick, _) in zip(events, cues):
        assert 0 <= delay <= 0.15 / rate and not stopped, events
        assert isclose(at - events[0][1], (tick - cues[0][0]) / (60 * rate), abs_tol=1e-8), events


def crossing(browser):
    for hz in (15, 30, 60, 144):
        page = load(browser, "crossing")
        page.locator("#watch").click()
        page.evaluate("hz => { for (let i = 0; i < hz * 6; ++i) advance(1 / hz) }", hz)
        ticks = [30, 50, 77, 95, 121, 143, 169, 186, 210, 233, 253, 271, 300, 323]
        check(page, [(tick, i % 2) for i, tick in enumerate(ticks)] + [(341, 3)])
        page.evaluate("sources[0].onended(); window.dispatchEvent(new Event('blur'))")
        assert page.evaluate("!sources[0].stopped && sources.slice(1).every(v => v.stopped)")
        page.close()


def windpost(browser):
    page = load(browser, "windpost")
    assert page.evaluate("events()[0].slice(0, 2)") == [4, 0]  # Immediate speaker feedback
    page.locator("#restart").click()
    page.locator('[data-brush="5"]').click()
    box = page.locator("#screen").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 4.5 / 27, box["y"] + box["height"] * 9.5 / 15)
    page.locator("#keysTab").click()

    def jump(tick):
        page.locator("#scrub").evaluate("""(el, tick) => {
            el.value = tick
            el.dispatchEvent(new Event("input"))
        }""", tick)
        page.locator('[data-bit="4"]').click()

    # The stamp at (4,9) is collected on boundary 4. Move the jump by one tick.
    for tick in (2, 3):
        jump(tick)
        page.locator("#restart").click()
        page.locator("#play").click()
        page.evaluate("sources.length = 0; advance(0); advance(0.067)")
        check(page, [(tick + 1, 0), (4, 1)])
        page.locator("#play").click()
        assert page.evaluate("sources.every(v => v.stopped)")
        jump(tick)
    page.locator("#original").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0); for (let i=0; i<15; ++i) advance(1/15)")
    check(page, [(60, 2)])
    page.locator("#trial").click()
    assert page.evaluate("sources[0].stopped")
    page.close()


def firefly(browser):
    page = load(browser, "firefly")
    page.locator("#watch").click()
    page.evaluate("advance(0); for (let i=0; i<300; ++i) advance(1/15)")
    ticks = [55, 145, 280, 400, 515, 625, 725, 820, 910, 995, 1075, 1145]
    check(page, [(tick, 0) for tick in ticks] + [(1200, 2)])
    page.locator("#audio").click()
    assert page.evaluate("sources.every(v => v.stopped)")
    page.locator("#watch").click()
    page.evaluate("sources.length = 0; advance(0); for (let i=0; i<15; ++i) advance(1/15)")
    assert page.evaluate("sources.length === 0")
    page.locator("#audio").click()
    page.evaluate("for (let i=0; i<22; ++i) advance(1/15)")
    check(page, [(145, 0)])
    assert page.evaluate("device.buffers === 3")
    page.close()


def studio(browser):
    page = load(browser, "framewake")
    # A short jump lands on tick 3. A buffered press jumps again on tick 4.
    page.locator("#rule-jump_speed").fill("1")
    page.keyboard.press("Enter")
    page.locator("#inputTab").click()
    page.locator("#logTick").fill("0")
    page.keyboard.press("Enter")
    for tick in (0, 2):
        page.get_by_role("button", name=f"Jump at tick {tick}", exact=True).click()
    page.locator("#inspectTab").click()
    for rate in (1, 2, 0.5, 0.25):
        page.locator("#start").click()
        page.select_option("#speed", str(rate))
        page.locator("#play").click()
        page.evaluate("rate => { sources.length = 0; advance(0.067 / rate) }", rate)
        check(page, [(1, 0), (3, 1), (4, 0)], rate)
        page.locator("#play").click()
        assert page.evaluate("sources.every(v => v.stopped)")
    page.select_option("#speed", "1")
    page.locator("#start").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0.017); device.suspend(); advance(0.034, 0)")
    assert page.evaluate("sources.length === 1 && sources[0].stopped")
    page.evaluate("device.resume(); sources.length = 0; advance(0.017)")
    check(page, [(4, 0)])
    page.locator("#start").click()
    assert page.evaluate("sources[0].stopped")

    # The device jumps ahead between the jump and landing. Start a new
    # interval from currentTime, with the next jump one tick after landing.
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0.017); advance(0.05, 2)")
    assert page.evaluate("sources.shift().stopped")
    check(page, [(3, 1), (4, 0)])
    page.locator("#take").click()
    assert page.evaluate("sources.every(v => v.stopped)")
    page.locator("#discard").click()

    # Drain a second of debt on a stalled device. Only the current batch
    # can remain queued. A new live take must start with an empty clock.
    page.locator("#start").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(1); advance(0, 0)")
    assert page.evaluate("sources.length > 0 && sources.every(v => v.stopped)")
    page.locator("#start").click()
    page.locator("#take").click()
    page.keyboard.press("Space")
    page.evaluate("sources.length = 0; advance(0.067)")
    check(page, [(1, 0), (3, 1)])
    assert page.evaluate("events()[0][2] <= 0.021")
    page.locator("#discard").click()
    assert page.evaluate("sources.every(v => v.stopped)")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        for test in (crossing, windpost, firefly, studio):
            test(browser)
            print(test.__name__, "passed in Chrome", browser.version)
        browser.close()
