"""Run python3 -E browser_test.py /absolute/path/to/bloodrush.html offline."""
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright


# Give the player six ticks per frame, within its eight-tick catch-up limit.
# Playwright's own actionability checks still use the browser's real clock.
CLOCK = """
let now = 0, frames = []
performance.now = () => now
window.requestAnimationFrame = callback => frames.push(callback)
window.advance = count => {
    while (count-- > 0) {
        now += 100
        for (const callback of frames.splice(0)) callback(now)
    }
}
"""


def play(page):
    def check(mode, **labels):
        actual = page.locator("body").get_attribute("data-mode")
        assert actual == mode, (actual, page.locator("body").inner_text())
        for name, expected in labels.items():
            node = page.locator("#" + name)
            assert node.is_visible(), name
            value = node.text_content()
            assert value == expected, (name, value, expected)

    def advance(frames):
        page.evaluate("n => advance(n)", frames)

    def tap(name):
        page.locator("#" + name).tap()

    page.locator("body[data-mode]:not([data-mode=boot])").wait_for(state="attached")
    check("title")
    tap("audio")
    assert page.locator("#audio").get_attribute("aria-pressed") == "false"
    tap("start")
    check("play", lane="Original", hp="100", gun="Pulse")
    tap("cycle")
    # Sample the canvas before Chrome discards the WebGL drawing buffer.
    assert page.evaluate("""() => {
        advance(1)
        const ctx = document.createElement("canvas").getContext("2d")
        ctx.drawImage(document.querySelector("#arena"), 0, 0, 32, 32)
        return new Set(new Uint32Array(ctx.getImageData(0, 0, 32, 32).data.buffer)).size > 1
    }"""), "Blank arena"
    check("play", gun="Scatter")
    page.keyboard.press("p")
    check("pause", context="Original / tick 6 / 0 pts")
    advance(10)
    tap("resume")
    page.keyboard.press("3")
    advance(1)
    check("play", gun="Rail")
    # A stuck aim key would turn the player away from the drone before the retry.
    page.keyboard.down("ArrowLeft")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    check("pause", context="Original / tick 12 / 0 pts")
    page.keyboard.press("Escape")
    check("pause", context="Original / tick 12 / 0 pts")
    advance(10)
    page.keyboard.press("p")
    advance(12)
    page.keyboard.up("ArrowLeft")
    check("play", clock="04:59", hp="100")
    assert page.locator("#lock").is_visible()
    advance(55)
    check("end", heading="Signal lost", context="Original / tick 409 / 0 pts")

    tap("rewind")
    check("scrub", boundary="Tick 409 / 409 · 0 HP")
    assert page.locator("#take").is_disabled()
    advance(10)
    check("scrub", boundary="Tick 229 / 409 · 50 HP", review="Play")
    tap("take")
    check("play", lane="Take 02", gun="Rail", hp="50")
    tap("trigger")
    advance(30)
    check("play", hp="50", score="000100")
    tap("pause")
    retry = "Take 02 / tick 409 / 100 pts"
    check("pause", context=retry)

    tap("watch")
    check("watch", lane="Original", boundary="Tick 0 / 409 · 100 HP")
    assert page.locator("#take").is_hidden()
    advance(68)
    check("watch", boundary="Tick 408 / 409 · 25 HP", score="000000")
    advance(1)
    check("watch", boundary="Tick 409 / 409 · 0 HP", score="000000", review="Replay")
    tap("back")
    check("pause", context=retry)
    tap("resume")
    check("play", lane="Take 02", hp="50", score="000100")


def recover(page):
    def interrupt():
        page.evaluate("""() => {
            const gl = document.querySelector("#arena").getContext("webgl2")
            window.device = gl.getExtension("WEBGL_lose_context")
            device.loseContext()
        }""")
        expect(page.locator("#status")).to_be_visible()

    def restore():
        page.evaluate("device.restoreContext()")
        expect(page.locator("#status")).to_be_hidden()

    def try_while_lost(button):
        control = page.locator("#" + button)
        control.focus()
        interrupt()
        expect(control).to_be_disabled()
        page.keyboard.press("Enter")
        page.evaluate("advance(60)")
        restore()
        expect(control).to_be_enabled()
        page.evaluate("advance(1)")

    # Lose the device with a live score. Verify that the replacement device
    # redraws this paused boundary and leaves the recording available.
    page.locator("#start").click()
    page.keyboard.press("3")
    page.mouse.down()
    page.evaluate("advance(1)")
    page.mouse.up()
    expect(page.locator("#score")).to_have_text("000100")
    interrupt()
    expect(page.locator("#context")).to_have_text("Original / tick 6 / 100 pts")
    restore()
    page.evaluate("advance(60)")
    expect(page.locator("body")).to_have_attribute("data-mode", "pause")
    page.locator("#rewind").click()
    expect(page.locator("#boundary")).to_have_text("Tick 6 / 6 · 100 HP")
    expect(page.locator("#score")).to_have_text("000100")

    # Take a different route, then lose the context with the destructive
    # restart button focused. Enter must not discard either recording.
    page.locator("#seek").press("Home")
    page.locator("#take").click()
    page.evaluate("advance(1)")
    page.keyboard.press("p")
    expect(page.locator("#context")).to_have_text("Take 02 / tick 6 / 0 pts")
    page.locator("#restart").click()
    try_while_lost("restart")
    page.keyboard.press("Escape")
    expect(page.locator("#context")).to_have_text("Take 02 / tick 6 / 0 pts")
    # Neither entering replay nor resuming it should consume the time the
    # device was unavailable. Use the keyboard on a previously focused button.
    try_while_lost("watch")
    expect(page.locator("body")).to_have_attribute("data-mode", "pause")
    page.locator("#watch").click()
    try_while_lost("review")
    expect(page.locator("#boundary")).to_have_text("Tick 0 / 6 · 100 HP")
    expect(page.locator("#review")).to_have_text("Play")
    page.locator("#review").click()
    page.evaluate("advance(1)")
    expect(page.locator("#boundary")).to_have_text("Tick 6 / 6 · 100 HP")
    expect(page.locator("#score")).to_have_text("000100")


if not __debug__:
    raise SystemExit("Assertions must be enabled")
url = Path(sys.argv[1]).as_uri()
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
    for check, width, height in ((play, 390, 844), (recover, 1280, 720)):
        page = browser.new_page(offline=True, has_touch=check is play, reduced_motion="no-preference",
                                viewport={"width": width, "height": height})
        page.set_default_timeout(10000)
        errors, requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on("request", lambda request: requests.append(request.url))
        page.add_init_script(CLOCK)
        page.goto(url)
        try:
            check(page)
        except Exception:
            print(page.locator("body").inner_text(), errors, requests, file=sys.stderr)
            raise
        assert not errors, errors
        assert requests == [url], requests
        print("Chrome", browser.version, "offline", check.__name__, "passed")
        page.close()
    browser.close()
