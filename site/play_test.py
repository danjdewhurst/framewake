"""Play the built release from dist/ in Chrome, offline and without a server."""

from hashlib import sha256
import mimetypes
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from play_checks import exercise

ROOT = Path(__file__).resolve().parent / "dist"
ORIGIN = "https://framewake.test"
GAMES = ("blood-rush", "windpost", "firefly", "tidewatch", "crossing",
         "ledges", "mote", "motion", "studio")


def local(route):
    url = urlsplit(route.request.url)
    path = (ROOT / url.path.lstrip("/")).resolve()
    if path.is_dir():
        path /= "index.html"
    if url.hostname != "framewake.test" or not path.is_relative_to(ROOT) or not path.is_file():
        return route.abort()
    route.fulfill(path=path, content_type=mimetypes.guess_type(path)[0] or "application/octet-stream")


def loaded(page):
    page.wait_for_load_state()
    page.evaluate("Promise.all([...document.images].map(i => i.decode()))")


def leave_wide(frame, touch):
    page = frame.page
    exit_link = page.locator(".shrink")
    expect(exit_link).to_be_in_viewport(ratio=1)
    assert page.locator("iframe").evaluate("""i => {
        const game = i.getBoundingClientRect()
        const exit = document.querySelector(".shrink").getBoundingClientRect()
        return game.width === innerWidth && game.bottom === innerHeight
            && game.top === exit.bottom && game.top <= 36
    }""")
    if touch:
        exit_link.tap()
    else:
        exit_link.click()
    expect(page.locator(".expand")).to_be_in_viewport()
    assert frame.evaluate("window.persist") == 42


def rush(frame, touch):
    def press(name):
        button = frame.locator("#" + name)
        if touch:
            button.tap()
        else:
            button.click()

    def advance(count):
        frame.evaluate("n => advance(n)", count)

    def check(name, text):
        control = frame.locator("#" + name + ":visible")
        expect(control).to_have_text(text)

    frame.page.locator(".expand").click()
    press("audio")
    press("start")
    check("lane", "Original")
    advance(69)
    check("context", "Original / tick 409 / 0 pts")
    press("rewind")
    advance(10)
    check("boundary", "Tick 229 / 409 · 50 HP")
    press("take")
    if touch:
        press("cycle")
        press("cycle")
        press("trigger")
    else:
        frame.page.keyboard.press("3")
        frame.page.keyboard.press("f")
    advance(30)
    check("score", "000100")
    if touch:
        press("pause")
    else:
        frame.page.keyboard.press("p")
    check("context", "Take 02 / tick 409 / 100 pts")
    leave_wide(frame, touch)
    check("context", "Take 02 / tick 409 / 100 pts")
    press("watch")
    advance(69)
    check("boundary", "Tick 409 / 409 · 0 HP")
    press("back")
    check("context", "Take 02 / tick 409 / 100 pts")


def reopen_sample(frame, touch):
    page = frame.page

    def activate(control):
        control.scroll_into_view_if_needed()
        expect(control).to_be_in_viewport(ratio=0.98)
        if touch:
            control.tap()
        else:
            control.click()

    activate(page.locator(".bar a[href='#controls']"))
    link = page.get_by_role("link", name="Download a sample run")
    link.scroll_into_view_if_needed()
    expect(link).to_be_in_viewport()
    name = "foundry-retry.fwru"
    expect(link).to_have_attribute("download", name)
    # Chrome's download manager bypasses offline routing. Fetch the link through
    # the same local route as the page, then use the real sandboxed file picker.
    original = bytes(link.evaluate("""async link => {
        const response = await fetch(link.href)
        if (!response.ok) throw Error(response.status)
        return Array.from(new Uint8Array(await response.arrayBuffer()))
    }"""))
    activate(page.locator("a[href='#game']:visible"))
    expect(page).to_have_url(ORIGIN + "/play/blood-rush/#game")
    with page.expect_file_chooser() as picker:
        activate(frame.locator("#openRun"))
    picker.value.set_files({"name": name,
                            "mimeType": "application/octet-stream", "buffer": original})
    expect(frame.locator("#context")).to_have_text("Take 02 / tick 409 / 100 pts")
    activate(frame.locator("#compare"))
    expect(frame.locator("#scope")).to_have_text("Compared boundaries 0–409. 180 states differ.")
    activate(frame.locator("#healthChange"))
    expect(frame.locator("#which")).to_have_text("Original")
    expect(frame.locator("#boundary")).to_have_text("Boundary 313 · 25 HP")
    activate(frame.locator("#switchLane"))
    expect(frame.locator("#which")).to_have_text("Take 02")
    expect(frame.locator("#boundary")).to_have_text("Boundary 313 · 50 HP")
    activate(frame.locator("#back"))
    activate(frame.locator("#dismiss"))
    activate(frame.locator("#testRule"))
    expect(frame.locator("#recorded")).to_have_text("Recorded at tick 229 · 25 damage")
    activate(frame.locator("#runTest"))
    activate(frame.locator("#healthChange"))
    expect(frame.locator("#boundary")).to_have_text("Boundary 313 · 50 HP")
    activate(frame.locator("#switchLane"))
    expect(frame.locator("#which")).to_have_text("Trial")
    expect(frame.locator("#boundary")).to_have_text("Boundary 313 · 25 HP")
    activate(frame.locator("#back"))
    with page.expect_download() as trial:
        activate(frame.locator("#saveTrial"))
    # Captured from the release sample using the native trials tool.
    expected = "8ad55710cfae7d86f11d5bfcc4029091df70f9cebc18b1a288f0c097e11e40aa"
    assert sha256(trial.value.path().read_bytes()).hexdigest() == expected
    activate(frame.locator("#dismiss"))
    activate(frame.locator("#ruleBack"))
    activate(frame.locator("#watch"))
    frame.evaluate("advance(69)")
    expect(frame.locator("#boundary")).to_have_text("Tick 409 / 409 · 0 HP")
    activate(frame.locator("#back"))
    activate(frame.locator("#recordings"))
    with page.expect_download() as saved:
        activate(frame.locator("#saveRun"))
    assert saved.value.path().read_bytes() == original


def open_player(page, slug, touch):
    page.locator(f'.games a[href="/play/{slug}/"]').click()
    loaded(page)
    expect(page).to_have_url(f"{ORIGIN}/play/{slug}/")
    expect(page.locator("script")).to_have_count(0)
    iframe = page.locator("iframe")
    expect(iframe).to_be_visible()
    frame = iframe.element_handle().content_frame()
    frame.wait_for_load_state()
    assert frame.evaluate("self.origin") == "null", slug
    assert frame.evaluate("document.fullscreenEnabled"), slug
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), slug
    assert page.locator(".bar").evaluate(
        "bar => [...bar.children].every(e => e.offsetHeight <= bar.clientHeight)"), slug
    frame.evaluate("window.persist = 42")
    if slug == "blood-rush":
        expect(page.get_by_text("Experimental 3D", exact=True)).to_be_in_viewport()
    page.locator(".bar a[href='#controls']").click()
    expect(page.locator("#controls")).to_be_in_viewport()
    page.locator("a[href='#game']:visible").click()
    page.locator(".expand").click()
    leave_wide(frame, touch)
    return frame


def test_browser(browser, touch):
    viewport = {"width": 390, "height": 844} if touch else {"width": 1360, "height": 880}
    context = browser.new_context(viewport=viewport, is_mobile=touch, has_touch=touch,
                                  offline=True, reduced_motion="no-preference")
    context.route("**/*", local)
    page = context.new_page()
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("requestfailed", lambda r: errors.append((r.url, r.failure)))
    page.goto(ORIGIN + "/")
    page.locator(".hero .buttons a").first.click()
    expect(page).to_have_url(ORIGIN + "/play/blood-rush/")
    loaded(page)
    page.locator(".bar a[href='/play/']").click()
    loaded(page)
    expect(page.locator(".games a")).to_have_count(len(GAMES))
    for slug in GAMES:
        if slug == "blood-rush":
            # Only drive the game clock. The outer page and Playwright use real time.
            page.add_init_script("""
                if (location.pathname.startsWith("/play/blood-rush/") && parent !== window) {
                    let n = 0, frames = []
                    performance.now = () => n
                    const present = window.requestAnimationFrame.bind(window)
                    window.requestAnimationFrame = fn => frames.push(fn)
                    window.advance = async count => {
                        while (count-- > 0) {
                            // Let Chrome present each frame. Queuing the whole replay
                            // can stall the next page on a software renderer.
                            await new Promise(present)
                            n += 100
                            for (const fn of frames.splice(0)) fn(n)
                        }
                    }
                }
            """)
        frame = open_player(page, slug, touch)
        if slug == "blood-rush":
            rush(frame, touch)
        elif not touch:
            if slug == "crossing":
                frame.locator("#full").click()
                frame.wait_for_function("!!document.fullscreenElement")
                frame.locator("#full").click()
                frame.wait_for_function("!document.fullscreenElement")
            exercise(frame, slug)
        page.locator(".bar a[href='/play/']").click()
        expect(page).to_have_url(ORIGIN + "/play/")
        loaded(page)
        assert not errors, (slug, errors)
        print(slug, viewport["width"], "passed", flush=True)
    page.goto(ORIGIN + "/play/blood-rush/#wide")
    expect(page.get_by_text("Experimental 3D", exact=True)).to_be_in_viewport()
    frame = page.locator("iframe").element_handle().content_frame()
    frame.evaluate("window.persist = 42")
    leave_wide(frame, touch)
    expect(page).to_have_url(ORIGIN + "/play/blood-rush/#game")
    reopen_sample(frame, touch)
    assert not errors, errors
    context.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    with sync_playwright() as p:
        options = ["--use-angle=swiftshader"] if "--swiftshader" in sys.argv[1:] else []
        chrome = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True, args=options)
        for touch in (False, True):
            test_browser(chrome, touch)
        chrome.close()
