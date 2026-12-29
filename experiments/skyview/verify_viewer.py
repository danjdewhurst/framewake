"""Play the packaged Skyhook study offline through keyboard, touch and WebGL2."""
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright


def verify(page, path, shots):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
    # Set input timestamps deterministically, without replacing any game functions.
    page.add_init_script("window.ns = 0; performance.now = () => window.ns / 1e6")
    page.set_default_timeout(8000)
    page.goto(path.as_uri())
    page.wait_for_function("document.body.dataset.ready || !document.getElementById('notice').hidden")
    page.evaluate("document.fonts.ready")
    get = lambda name: page.locator("#"+name)
    press = page.keyboard.press
    click = lambda name: get(name).click()
    advance = lambda ns: page.evaluate("n=>window.ns+=n", ns)

    def check(at, headline=None):
        page.wait_for_function("t=>Number(document.getElementById('tick').textContent)===t", arg=at)
        assert get("notice").is_hidden(), get("notice").inner_text()
        assert get("scrub").input_value() == str(at)
        if headline:
            assert get("headline").inner_text() == headline, get("headline").inner_text()
        assert not errors, errors

    def capture(name):
        if shots:
            page.screenshot(path=shots/(name+".png"), full_page=True)
        return get("world").screenshot()

    check(266, "Jump missed")
    assert "4 ticks" in get("why").inner_text() and get("contact").is_disabled()
    assert get("graceLabel").inner_text() == "Grace at press" and get("grace").inner_text() == "0/3"
    original = capture("miss")
    click("edge")
    check(262, "Left the platform")
    assert get("grace").inner_text() == "3/3"
    press("ArrowLeft")
    check(261)
    click("next")
    check(262)
    press("j")
    check(266)
    click("follow")
    assert capture("rider") != original
    page.mouse.move(385, 290)
    page.mouse.down()
    page.mouse.move(490, 250, steps=4)
    page.mouse.up()
    rotated = get("world").screenshot()
    click("homeView")
    assert get("world").screenshot() != rotated
    press("v")
    check(266)
    for op in ("moreGrace", "moveLift"):
        click(op)
        check(266, "Jump launched")
        assert get("grace").inner_text() == ("1/4" if op == "moreGrace" else "1/3")
        assert "351" in get("result").inner_text()
        assert capture(op) != original
        click("contact")
        check(322)
        click("last")
        check(351, "Docked")
        assert get("dwell").inner_text() == "8/8"
        press("Escape")
        check(266, "Jump missed")
        assert get("world").screenshot() == original, "discard altered the original image"

    get("scrub").focus()
    press("Home")
    check(0, "On the lift")
    click("play")
    advance(10_000_000_000)
    check(304, "Rider fell")
    assert get("next").is_disabled()
    click("play")
    check(240)
    advance(16_666_666)
    press("p")
    check(240)
    press("p")
    advance(1)
    press("p")
    check(241)
    click("press")
    check(266, "Jump missed")

    # A lost device must pause the game and keep the recording available.
    click("play")
    page.evaluate("""() => {
        window.device = document.getElementById("world").getContext("webgl2")
            .getExtension("WEBGL_lose_context")
        device.loseContext()
    }""")
    get("notice").wait_for(state="visible")
    assert get("play").get_attribute("aria-label") == "Play"
    advance(1_000_000_000)
    page.evaluate("device.restoreContext()")
    get("notice").wait_for(state="hidden")
    check(266, "Jump missed")
    assert get("world").screenshot() == original

    click("practice")
    check(240)
    assert get("rate").get_attribute("aria-pressed") == "true"
    assert page.evaluate("document.activeElement.id") == "world"
    # With no live input yet, replay the trial from its first tick.
    click("moreGrace")
    click("play")
    check(0)
    advance(16_000_000_000)
    check(240)
    click("discard")
    check(240)
    get("practice").focus()
    press("Tab")
    assert page.evaluate("document.activeElement.id") == "help"
    press("Space")
    assert get("guide").is_visible()
    press("Escape")
    assert get("play").get_attribute("aria-label") == "Play"

    # Drive the early jump from the live tip. Release Space between ticks.
    press("q")
    page.keyboard.down("d")
    assert page.evaluate("document.activeElement.id") == "world"
    advance(400_000_000)
    page.keyboard.down("Space")
    advance(100)
    page.keyboard.up("Space")
    advance(316_666_567)
    page.keyboard.up("d")
    page.keyboard.down("w")
    advance(916_666_667)
    page.keyboard.up("w")
    advance(1_000_000_000)
    check(351, "Docked")
    capture("docked")
    click("sample")
    check(266, "Jump missed")
    click("practice")
    check(351, "Docked")
    click("restart")
    press("Escape")
    check(351)
    click("restart")
    page.locator('[value="reset"]').click()
    check(240)
    page.keyboard.down("d")
    advance(70_000_000)
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    page.keyboard.up("d")
    advance(1_000_000_000)
    check(241)
    assert get("play").get_attribute("aria-label") == "Play"
    # Even a long interval of replay time stops at the live tip.
    click("previous")
    check(240)
    click("play")
    advance(2_000_000_000)
    check(241)
    assert get("play").get_attribute("aria-label") == "Play"
    click("help")
    assert get("guide").is_visible()
    press("Escape")
    click("sample")
    check(266)

    for width,height in [(1000,625),(820,900),(390,844),(320,650)]:
        page.set_viewport_size(dict(width=width, height=height))
        page.evaluate("new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("Array.from(document.querySelectorAll('button')).every(b=>b.scrollWidth <= b.clientWidth+1)")
        check(266)
    page.set_viewport_size(dict(width=390,height=844))
    capture("phone")
    get("moveLift").tap()
    check(266, "Jump launched")
    assert get("world").bounding_box()["y"] >= -1
    get("discard").tap()
    check(266, "Jump missed")
    get("practice").tap()
    check(241)
    page.locator('[data-bit="16"]').tap()
    advance(70_000_000)
    check(242, "Jump launched")
    get("play").tap()
    check(242)
    assert not errors, errors
    print("Skyhook offline WebGL2, trial/discard, timeline, timed live dock, reset, focus and phone controls passed.")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) not in (2,3):
        raise SystemExit("Usage: python verify_viewer.py HTML [NEW_CAPTURE_DIRECTORY] (assertions required)")
    shots = Path(sys.argv[2]) if len(sys.argv)==3 else None
    if shots:
        shots.mkdir()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        try:
            page = browser.new_page(offline=True, has_touch=True, viewport=dict(width=1320,height=806))
            verify(page, Path(sys.argv[1]).resolve(strict=True), shots)
        finally:
            browser.close()
