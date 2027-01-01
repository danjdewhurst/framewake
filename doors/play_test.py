"""Play both packaged routes in offline Chrome with synthetic inputs and time."""

from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright


URL = Path("target/doors.html").resolve().as_uri()


def play(browser, width, height, touch, captures):
    context = browser.new_context(offline=True, has_touch=touch, viewport=dict(width=width, height=height))
    page = context.new_page()
    page.set_default_timeout(5000)
    page.clock.install(time="2026-01-01T12:00:00Z")
    page.clock.pause_at("2026-01-01T12:00:10Z")
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda m: errors.append(m.text) if m.type in ("warning", "error") else None)
    page.on("request", lambda request: requests.append(request.url))
    page.goto(URL)
    assert page.title() == "Scene replay · Framewake"
    expect(page.locator("main")).to_be_visible()
    wire = context.new_cdp_session(page) if touch else None

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def choose(name):
        item = button(name)
        item.tap() if touch else item.click()

    def at():
        return int(page.locator("#at").text_content())

    def pixels():
        return page.locator("canvas").evaluate("c => c.toDataURL()")

    def play_until(boundary):
        # An animation frame can fall on either side of a clock interval.
        # Press and capture on the same simulation tick in every viewport.
        for _ in range(40):
            if at() >= boundary:
                break
            page.clock.run_for(8)
        assert at() == boundary

    def check(name):
        page.evaluate("window.scrollTo(0, 0)")
        assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
            Array.from(document.querySelectorAll("button, dl div, p, .timeline, .controls"))
            .every(e => e.scrollWidth <= e.clientWidth + 1)"""), (width, name)
        if touch and name != "Mote":
            # Both the playfield and touch pad must fit without scrolling.
            assert page.evaluate("""() => ["canvas", "#pad"].every(selector => {
                const {top, bottom, width} = document.querySelector(selector).getBoundingClientRect()
                return top >= 0 && bottom <= innerHeight && width > 0
            })"""), (width, height, name)
        if captures:
            page.screenshot(path=captures / f"After-{name}-{width}.png", full_page=True)

    def save():
        with page.expect_download() as capture:
            choose("Save run")
        data = capture.value.path().read_bytes()
        assert data[:4] == b"FWRN"
        return data

    def upload(data):
        with page.expect_file_chooser() as chooser:
            choose("Open run")
        chooser.value.set_files({"name": "test.fwrn", "mimeType": "application/octet-stream", "buffer": data})

    def point(name, index):
        box = button(name).bounding_box()
        return dict(id=index, x=box["x"] + box["width"]/2, y=box["y"] + box["height"]/2)

    def fingers(action, points):
        wire.send("Input.dispatchTouchEvent", dict(type=action, touchPoints=points))

    def left():
        if touch:
            page.locator("#pad").scroll_into_view_if_needed()
            fingers("touchStart", [point("Left", 1)])
        else:
            page.keyboard.down("ArrowLeft")

    def release():
        if touch:
            fingers("touchEnd", [])
        else:
            page.keyboard.up("ArrowLeft")

    def jump():
        if touch:
            fingers("touchStart", [point("Left", 1), point("Jump", 2)])
            fingers("touchEnd", [point("Jump", 2)])
        else:
            page.keyboard.press("ArrowUp")

    expect(page.locator("#level")).to_have_text("Twilight Pond")
    assert at() == 40
    start = pixels()
    check("Mote")
    choose("Step")
    assert at() == 41 and pixels() != start
    expect(page.locator("#events")).to_contain_text("Unloaded Twilight Pond")
    choose("Return door")
    assert at() == 95
    choose("Step")
    assert at() == 96
    expect(page.locator("#score")).to_have_text("2 / 3")
    choose("First door")
    slider = page.get_by_label("Seek original boundary")
    slider.press("ArrowLeft")
    assert at() == 39
    slider.press("ArrowRight")
    assert at() == 40 and pixels() == start
    original = save()
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    assert page.evaluate("innerHeight + scrollY >= document.documentElement.scrollHeight - 1")
    choose("Take control")
    expect(slider).to_be_disabled()
    choose("Prepare")
    expect(button("Play")).to_be_disabled()
    expect(button("Step")).to_be_disabled()
    check("Prepared")
    choose("Cancel load")
    assert at() == 40 and pixels() == start
    choose("Prepare")
    choose("Enter door")
    expect(page.locator("#level")).to_have_text("Moonpool")
    expect(page.locator("#levelKey")).to_have_text("2 / 1314")
    expect(page.locator("#comparison")).to_contain_text("Field values match")
    check("Moonpool")
    left()
    page.clock.run_for(950)
    release()
    assert at() == 91
    expect(button("Play")).to_be_enabled()
    expect(page.locator("#score")).to_have_text("2 / 3")
    choose("Enter door")
    assert at() == 92
    expect(page.locator("#level")).to_have_text("Twilight Pond")
    expect(page.locator("#score")).to_have_text("2 / 3")
    choose("Restart level")
    expect(page.locator("#score")).to_have_text("0 / 3")
    assert at() == 93
    trial = save()
    assert trial != original
    choose("Discard trial")
    assert at() == 40 and pixels() == start and save() == original
    upload(trial[:-1])
    expect(page.locator("#notice")).to_contain_text("Could not verify")
    assert at() == 40 and pixels() == start and save() == original
    upload(trial)
    expect(page.locator("#branch")).to_have_text("Opened run")
    slider.press("End")
    assert at() == 93 and save() == trial
    choose("Demo")
    assert at() == 40
    choose("Take control")
    choose("Restart level")
    assert at() == 41
    expect(page.locator("#level")).to_have_text("Twilight Pond")
    expect(page.locator("#levelKey")).to_have_text("3 / 1314")
    choose("Discard trial")
    assert at() == 40 and save() == original

    if not touch:
        # Hold real File reads until released, independently of the game clock.
        page.evaluate("""() => {
            const read = File.prototype.arrayBuffer
            window.reads = []
            File.prototype.arrayBuffer = function () {
                return new Promise((resolve, reject) => reads.push(async fail => {
                    if (fail) reject(new Error("Delayed file error"))
                    else resolve(await read.call(this))
                }))
            }
            window.restoreReads = () => { File.prototype.arrayBuffer = read }
        }""")

        def finish(index=0, fail=False):
            page.evaluate("([i, fail]) => reads.splice(i, 1)[0](fail)", [index, fail])

        for newest_first in (False, True):
            upload(original)
            upload(trial)
            finish(1 if newest_first else 0)
            if not newest_first:
                assert at() == 40
            finish()
            assert at() == 0 and save() == trial
            choose("Demo")

        upload(original)
        upload(trial)
        finish(fail=True)
        expect(page.locator("#notice")).to_be_empty()
        finish()
        assert save() == trial
        choose("Demo")
        upload(trial)
        upload(original)
        finish(1, fail=True)
        finish()
        expect(page.locator("#notice")).to_contain_text("Could not verify")
        assert at() == 40 and save() == original

        for actions in [("Crossing", "Mote"), ("Step",), ("Return door",),
                        ("Take control", "Discard trial"), ("Play", "Pause")]:
            choose("First door")
            upload(trial)
            for action in actions:
                choose(action)
            selected = at()
            finish()
            assert at() == selected and save() == original, actions
        upload(trial)
        choose("Crossing")
        choose("Mote")
        finish(fail=True)
        expect(page.locator("#notice")).to_be_empty()
        upload(trial)
        with page.expect_file_chooser() as chooser:
            choose("Open run")
        chooser.value.set_files([])
        finish()
        assert at() == 40 and save() == original
        page.evaluate("restoreReads()")

    choose("Crossing")
    assert at() == 56
    before = pixels()
    upload(original)
    expect(page.locator("#notice")).to_contain_text("Could not verify")
    assert at() == 56 and pixels() == before
    choose("Take control")
    choose("Enter door")
    assert at() == 57
    expect(page.locator("#level")).to_have_text("West Causeway")
    expect(page.locator("#levelKey")).to_have_text("2 / 1826")
    left()
    play_until(70)
    jump()
    play_until(80)
    release()
    expect(page.locator("#score")).to_have_text("2")
    expect(page.locator("#events")).to_contain_text("71Jump 2")
    choose("Pause")
    check("Crossing")
    left()
    page.clock.run_for(800)
    release()
    assert at() == 108
    if touch:
        choose("Enter door")
    else:
        page.keyboard.press("e")
    assert at() == 109
    expect(page.locator("#level")).to_have_text("Old Harbour")
    expect(page.locator("#score")).to_have_text("2")
    choose("Restart level")
    expect(page.locator("#score")).to_have_text("0")
    expect(page.locator("#position")).to_have_text("48, 184 px")

    # A press starts play. Losing focus must clear both held and buffered
    # directions, cancel the pending frame and require explicit resume.
    left()
    page.clock.run_for(100)
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    stopped = at()
    pos = page.locator("#position").inner_text()
    page.clock.run_for(1000)
    assert at() == stopped
    expect(button("Play")).to_be_enabled()
    release()
    choose("Play")
    page.clock.run_for(200)
    assert at() > stopped
    expect(page.locator("#position")).to_have_text(pos)
    choose("Pause")
    trial_at = at()
    choose("Mote")
    assert at() == 40 and pixels() == start
    choose("Crossing")
    assert at() == trial_at
    choose("Discard trial")
    assert at() == 56 and pixels() == before
    choose("Play")
    page.clock.run_for(1100)
    choose("Pause")
    assert 71 <= at() <= 72
    slider.press("End")
    assert at() == 177
    choose("Replay")
    page.clock.run_for(200)
    choose("Pause")
    assert 1 <= at() <= 3
    # At the origin the numeric events are identical. Each project must
    # still label the first activation with its own level name.
    slider.press("Home")
    expect(page.locator("#events")).to_have_text("0Entered Old Harbour")
    choose("Mote")
    slider.press("Home")
    expect(page.locator("#events")).to_have_text("0Entered Twilight Pond")
    choose("Crossing")
    expect(page.locator("#events")).to_have_text("0Entered Old Harbour")
    assert not errors and requests == [URL], (errors, requests)
    context.close()
    print(f"Chrome {width}×{height}, touch={touch}. Both trips, cancellation, focus, files, seek and discard passed.")


def play_clock(browser):
    # An rAF timestamp may precede the event that started this interval.
    # Keep cancelled callbacks so we can also try one after a fresh Play.
    page = browser.new_page(offline=True)
    page.goto(URL)
    expect(page.locator("main")).to_be_visible()
    page.get_by_role("button", name="Take control").click()
    states = page.evaluate("""() => {
        const frames = []
        window.requestAnimationFrame = fn => frames.push(fn)
        window.cancelAnimationFrame = () => {}
        const at = () => +document.querySelector("#at").textContent
        const toggle = () => document.querySelector("#play").click()
        const seen = [at()]
        performance.now = () => 100
        toggle()
        frames.shift()(95)
        frames.shift()(113)
        seen.push(at())
        frames.shift()(117)
        seen.push(at())
        toggle()
        performance.now = () => 200
        toggle()
        frames.shift()(240)
        seen.push(at())
        frames.shift()(217)
        seen.push(at())
        return [...seen, frames.length]
    }""")
    page.close()
    assert states == [40, 40, 41, 41, 42, 1], states
    door_pause(browser)


def door_pause(browser):
    # One slow frame earns six ticks. Reaching a door on the first of them
    # pauses the trial. The other five are still owed after resuming.
    page = browser.new_page(offline=True)
    page.goto(URL)
    expect(page.locator("main")).to_be_visible()
    page.locator("#seek").fill("35")
    states = page.evaluate("""() => {
        const frames = []
        window.requestAnimationFrame = fn => frames.push(fn)
        window.cancelAnimationFrame = () => {}
        const at = () => +document.querySelector("#at").textContent
        const play = document.querySelector("#play")
        const key = (type, name) => window.dispatchEvent(new KeyboardEvent(type, {key: name, code: name, bubbles: true, cancelable: true}))
        document.querySelector("#branchAction").click()
        const seen = [at()]
        performance.now = () => 100
        key("keydown", "ArrowRight")
        key("keydown", "ArrowDown")
        frames.shift()(201)
        seen.push(at(), document.querySelector("#enter").disabled)
        performance.now = () => 300
        play.click()
        frames.shift()(300)
        seen.push(at())
        return seen
    }""")
    page.close()
    assert states == [35, 36, False, 41], states


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) == 2 else None
    if dest:
        dest.mkdir()
    with sync_playwright() as driver:
        chrome = driver.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        play_clock(chrome)
        for view in [(1366, 850, False), (390, 844, True), (320, 660, True),
                     (812, 375, True), (667, 320, True), (568, 320, True)]:
            play(chrome, *view, dest)
        chrome.close()
