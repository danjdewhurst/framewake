"""Run from the project root after building target/mote.html. Requires Playwright and Chrome."""

from pathlib import Path
from struct import pack, pack_into
from zlib import crc32

from playwright.sync_api import expect, sync_playwright


# Supply animation timestamps only. The host and Wasm still handle all inputs and time.
FRAMES = """
let now = 0, serial = 0
const callbacks = new Map()
window.requestAnimationFrame = fn => { callbacks.set(++serial, fn); return serial }
window.cancelAnimationFrame = id => callbacks.delete(id)
window.elapse = ms => {
    now += ms
    const pending = [...callbacks.values()]
    callbacks.clear()
    for (const fn of pending) fn(now)
}
"""


def ticks(page, count):
    page.evaluate("""n => {
        elapse(0)
        for (let i = 0; i < n; i++) elapse(i % 3 === 2 ? 16 : 17)
    }""", count)


def spirit(page, x, y):
    # The two teal mouth pixels start one row below the spirit's centre.
    mouth = page.locator(".pond canvas").evaluate("""(c, [x, y]) =>
        [...c.getContext("2d").getImageData(x, y + 1, 2, 1).data]""", [x, y])
    assert mouth == [33, 100, 120, 255] * 2, (x, y, mouth)


def progress(page, lit):
    expect(page.locator("#lamps .lit")).to_have_count(lit)
    expect(page.locator("#status")).to_have_text([
        "Light the three lanterns", "Two lanterns left", "One lantern left", "All three lanterns lit!"
    ][lit])


def keyboard(page):
    key = page.keyboard
    initial = page.locator(".pond canvas").evaluate("c => c.toDataURL()")
    for right, up, down in [("ArrowRight", "ArrowUp", "ArrowDown"), ("d", "w", "s")]:
        key.down(right)
        key.down(up)
        ticks(page, 28)
        key.up(up)
        progress(page, 1)
        key.down(down)
        ticks(page, 30)
        key.up(down)
        ticks(page, 18)
        progress(page, 2)
        key.down(up)
        ticks(page, 44)
        key.up(up)
        ticks(page, 3)
        spirit(page, 270, 48)
        progress(page, 2)
        ticks(page, 1)
        progress(page, 3)
        expect(page.locator("#hold")).to_be_disabled()
        ticks(page, 8)
        spirit(page, 272, 48)
        key.up(right)
        key.press("r")
        progress(page, 0)
        assert page.locator(".pond canvas").evaluate("c => c.toDataURL()") == initial

    key.press("a")
    ticks(page, 3)
    spirit(page, 22, 132)
    key.down("ArrowLeft")
    ticks(page, 2)
    page.evaluate("dispatchEvent(new Event('blur')); elapse(60000)")
    expect(page.locator("#status")).to_have_text("Flight paused")
    spirit(page, 18, 132)
    key.press("p")
    ticks(page, 3)
    key.up("ArrowLeft")
    spirit(page, 18, 132)
    key.press("p")
    expect(page.locator("#resume")).to_be_visible()
    page.locator("#resume").click()
    key.press("d")
    ticks(page, 2)
    spirit(page, 20, 132)


def fit(page):
    assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
        document.documentElement.scrollHeight <= innerHeight + 1"""), page.viewport_size
    for element in page.locator(".pond canvas, button:visible, #status, #lamps").all():
        expect(element).to_be_in_viewport(ratio=1)


def touch_input(page):
    session = page.context.new_cdp_session(page)

    def finger(event, selector=None, x=.5, y=.5):
        points = []
        if selector:
            box = page.locator(selector).bounding_box()
            points.append({"x": box["x"] + x * box["width"], "y": box["y"] + y * box["height"]})
        session.send("Input.dispatchTouchEvent", {"type": event, "touchPoints": points})

    return finger


def touch(page):
    finger = touch_input(page)
    expect(page.locator("#pad")).to_be_visible()
    fit(page)
    finger("touchStart", '#pad [aria-label="Up"]')
    ticks(page, 3)
    spirit(page, 24, 126)
    finger("touchMove", '#pad [aria-label="Right"]')
    ticks(page, 3)
    spirit(page, 30, 126)
    finger("touchCancel")
    ticks(page, 3)
    spirit(page, 30, 126)
    expect(page.locator("#pad .active")).to_have_count(0)

    # Release each source first. The other must keep steering until it too is released.
    for cancel_first, x in [(True, 42), (False, 54)]:
        page.keyboard.down("ArrowRight")
        finger("touchStart", '#pad [aria-label="Right"]')
        ticks(page, 3)
        if cancel_first:
            finger("touchCancel")
            ticks(page, 3)
            page.keyboard.up("ArrowRight")
        else:
            page.keyboard.up("ArrowRight")
            ticks(page, 3)
            finger("touchEnd")
        ticks(page, 3)
        spirit(page, x, 126)
    page.locator("#restart").tap()
    spirit(page, 24, 132)

    for width, height in [(400, 300), (568, 320), (844, 390)]:
        page.set_viewport_size({"width": width, "height": height})
        expect(page.locator("#pad")).to_be_hidden()
        fit(page)
    # Holding just inside the first lantern used to leave the spirit
    # outside the activation radius because steering stopped too soon.
    for lit, (x, y) in enumerate([(76, 80), (176, 136), (280, 48)], 1):
        finger("touchStart", ".pond canvas", x / 320, y / 180)
        ticks(page, 60)
        finger("touchEnd")
        progress(page, lit)
        expect(page.locator("#lamps svg").nth(lit - 1)).to_have_class("lit")
    fit(page)


def recordings(page, touch):
    def press(name):
        item = page.locator("#" + name)
        item.tap() if touch else item.click()

    def save(name):
        with page.expect_download() as event:
            press(name)
        assert event.value.suggested_filename.endswith(".mote")
        return Path(event.value.path()).read_bytes()

    def load(data, button="openRun", filename="flight.mote"):
        with page.expect_file_chooser() as event:
            press(button)
        event.value.set_files({"name": filename, "mimeType": "application/octet-stream", "buffer": data})

    pair = page.locator("#pairLog")

    def delay_read(data, button="compareFile"):
        page.evaluate("""() => {
            delete window.finishRead
            const read = File.prototype.arrayBuffer
            File.prototype.arrayBuffer = function() {
                File.prototype.arrayBuffer = read
                return window.delayed = new Promise(resolve => {
                    window.finishRead = () => resolve(read.call(this))
                })
            }
        }""")
        load(data, button)
        page.wait_for_function("!!window.finishRead", polling=10)
        expect(page.locator("#runBusy")).to_be_visible()

    def finish_read():
        page.evaluate("async () => { finishRead(); await delayed }")
        expect(page.locator("#runBusy")).to_be_hidden()
        expect(page.locator("#at")).to_be_enabled()

    def back(opener="compareFile"):
        expect(page.locator("#pairBack")).to_be_focused()
        if touch:
            press("pairBack")
        else:
            page.keyboard.press("Escape")
        expect(pair).to_be_hidden()
        expect(page.locator("#" + opener)).to_be_focused()
        expect(page.locator("#recorder")).to_be_visible()

    def position(value):
        expect(page.locator("#at")).to_have_value(str(value))
        expect(page.locator("#scrub")).to_have_value(str(value))

    def paintings():
        return page.locator("#recorder .lanes canvas").evaluate_all("items => items.map(c => c.toDataURL())")

    def fail_paint():
        page.evaluate("""() => {
            const proto = CanvasRenderingContext2D.prototype
            const draw = proto.putImageData
            proto.putImageData = function () {
                proto.putImageData = draw
                throw Error("drawing interrupted")
            }
        }""")

    def recover(name):
        fail_paint()
        press(name)
        expect(page.locator("#status")).to_have_text("Could not draw the pond")
        expect(page.locator(".pond canvas")).to_be_hidden()
        expect(page.locator("#runs")).to_have_text("Trial" if name == "take" else "Runs")
        expect(page.locator("#resume")).to_have_text("Retry drawing")
        press("resume")
        expect(page.locator(".pond canvas")).to_be_visible()

    press("restart")
    press("runs")
    position(0)
    expect(page.locator("#scrub")).to_be_disabled()
    if touch:
        press("explain")
    else:
        expect(page.locator("#closeRuns")).to_be_focused()
        page.keyboard.press("Shift+Tab")
        expect(page.locator("#explain")).to_be_focused()
        page.keyboard.press("Enter")
    expect(page.locator("#stepTitle")).to_have_text("Starting positions")
    expect(page.locator("#incoming")).to_have_text("No input yet")
    expect(page.locator("#editStep")).to_be_hidden()
    expect(page.locator("#checks")).to_be_hidden()
    if touch:
        press("explain")
    else:
        page.keyboard.press("Space")
        expect(page.locator("#explain")).to_be_focused()
        expect(page.locator("#details")).to_be_hidden()
    empty = save("saveOriginal")
    assert len(empty) == 81
    load(empty, "compareFile")
    expect(pair.locator("#leftName")).to_have_text("Live flight")
    expect(pair.locator("#pairSummary")).to_have_text("Flights match")
    expect(pair.locator("#inputs p")).to_have_text("No shared inputs")
    expect(pair.locator("#pairTail")).to_be_hidden()
    press("pairStep")
    expect(pair.locator("#pairAt")).to_have_value("0")
    expect(pair.locator("#pairNext")).to_be_disabled()
    expect(pair.locator("#pairPrevious")).to_be_disabled()
    expect(pair.locator(".pairJumps button:visible")).to_have_count(0)
    expect(pair.locator("#findGap")).to_be_hidden()
    pair.locator("#pairBack").focus()
    back()
    press("closeRuns")
    press("resume")
    page.keyboard.down("d")
    ticks(page, 3)
    page.keyboard.up("d")
    press("runs")
    position(3)
    original = save("saveOriginal")
    assert len(original) == 81 + 3 * 15 and original[:4] == b"MOTR"
    assert save("saveReplay") == original
    # Earlier players stored observations only. Keep those bytes on
    # download. Replaying creates a v2 file with this build's settings.
    delta = page.locator("#ruleDelta")
    settings = page.locator("#ruleInfo")
    expect(delta).to_have_text("All match")
    legacy = bytearray(original[:-43])
    pack_into("<I", legacy, 4, 1)
    legacy += pack("<I", crc32(legacy))
    load(bytes(legacy))
    expect(delta).to_have_text("Not recorded")
    assert save("saveOriginal") == legacy
    assert save("saveReplay") == original

    # Changing just the third declared centre does not change the
    # observed three-step path. Report each comparison independently.
    moved = bytearray(original)
    pack_into("<i", moved, len(moved) - 12, 284)
    pack_into("<I", moved, len(moved) - 4, crc32(moved[:-4]))
    load(bytes(moved))
    expect(delta).to_have_text("Lantern 3 differs")
    expect(page.locator("#verdict")).to_have_text("All observations match")
    summary = settings.locator("summary")
    summary.tap() if touch else summary.press("Enter")
    row = settings.locator("tbody tr.different")
    expect(row).to_have_count(1)
    expect(row.locator("td")).to_have_text(["(284, 48)", "(280, 48)"])
    lamp = settings.locator("#lampNumber")
    x = settings.locator("#lampX")
    preview = settings.locator("#previewLamp")
    expect(lamp).to_have_value("2")
    expect(x).to_have_value("280")
    expect(preview).to_be_disabled()
    for bad in ["", "3.5", "-1", "320"]:
        x.fill(bad)
        expect(preview).to_be_disabled()
    press("useCentre")
    expect(x).to_have_value("284")
    expect(preview).to_be_enabled()
    press("previewLamp")
    expect(pair.locator("#pairSummary")).to_have_text("All observations match")
    expect(pair.locator("#rightName")).to_have_text("Lantern 3 · (284, 48)")
    expect(pair.locator("#saveEdit")).to_have_text("Save move")
    assert save("saveEdit") == moved
    pair.locator("#pairBack").focus()
    back("previewLamp")
    lamp.select_option("0")
    expect(x).to_have_value("80")
    expect(preview).to_be_disabled()
    expect(settings.locator("#useCentre")).to_be_hidden()
    x.fill("81")
    assert page.locator("#recorder").evaluate("el => el.scrollWidth <= el.clientWidth")
    press("previous")
    position(2)
    # A correct checksum cannot rescue an invalid presence flag.
    broken = bytearray(moved)
    broken[-13] = 2
    pack_into("<I", broken, len(broken) - 4, crc32(broken[:-4]))
    load(bytes(broken))
    expect(page.locator("#runError")).to_be_visible()
    position(2)
    expect(row).to_be_visible()
    expect(lamp).to_have_value("0")
    expect(x).to_have_value("81")
    assert save("saveOriginal") == moved
    assert save("saveReplay") == original
    summary.tap() if touch else summary.press("Space")
    expect(row).to_be_hidden()
    expect(page.locator("#replay .direction")).to_contain_text("right")
    # A historical X observation differs for only one tick. Checking
    # just the end would incorrectly show a match.
    changed = bytearray(original)
    pack_into("<H", changed, 24 + 14 + 1 + 2, 27)
    pack_into("<I", changed, len(changed) - 4, crc32(changed[:-4]))
    load(bytes(changed))
    position(1)
    expect(page.locator("#verdict")).to_contain_text("X position first differs at 1")
    expect(page.locator("#original .position")).to_contain_text("27")
    expect(page.locator("#replay .position")).to_contain_text("26")
    press("explain")
    expect(page.locator("#incoming")).to_have_text("Input · right")
    expect(page.locator("#pastPath")).to_have_text("(24, 132) → (27, 132)")
    expect(page.locator("#nowPath")).to_have_text("(24, 132) → (26, 132)")
    # Compare against today's replay (26), not the imported position (27).
    # Replace the first right with still. Both later rights must survive.
    select = page.locator("#replacement")
    expect(select.locator("option[value='2']")).to_be_disabled()
    expect(page.locator("#previewInput")).to_be_disabled()
    select.select_option("0")
    press("previewInput")
    expect(pair.locator("#leftName")).to_have_text("Current replay")
    expect(pair.locator("#rightName")).to_have_text("Input 0 · Still")
    expect(pair.locator("#saveEdit")).to_have_text("Save edit")
    expect(pair.locator("#observations span")).to_have_text(["(26, 132) · None lit", "(24, 132) · None lit"])
    expected = bytearray(original)
    expected[38] = 0
    for i in range(3):
        pack_into("<H", expected, 38 + i * 15 + 3, 24 + 2 * i)
    pack_into("<I", expected, len(expected) - 4, crc32(expected[:-4]))
    assert save("saveEdit") == expected
    pair.locator("#pairBack").focus()
    back("previewInput")
    position(1)
    expect(select).to_have_value("0")
    press("explain")
    assert save("saveOriginal") == changed and save("saveReplay") == original
    press("explain")
    # Only the stored first X changed. Opposite keys later in the second
    # file cancel. Comparing just the last poses would miss both changes.
    other = bytearray(original)
    for i in (1, 2):
        other[38 + 15 * i] |= 12
    pack_into("<I", other, len(other) - 4, crc32(other[:-4]))
    filename = "keys-" + "x" * 160 + ".mote"
    load(bytes(other), "compareFile", filename)
    expect(pair.locator("#leftName")).to_have_text("flight.mote")
    expect(pair.locator("#rightName")).to_have_text(filename)
    expect(pair.locator("#saveEdit")).to_be_hidden()
    expect(pair.locator("#pairRange")).to_have_text("Shared boundaries 0–3")
    expect(pair.locator("#inputs p")).to_have_text("First change at 2 · 2 changed · last at 3")
    expect(pair.locator("#inputs span")).to_have_text(["right", "right + up + down"])
    expect(pair.locator("#observations p")).to_have_text("X first differs at 1")
    expect(pair.locator("#observations span")).to_have_text(["(27, 132) · None lit", "(26, 132) · None lit"])
    if touch:
        size = page.viewport_size
        for width, height in [(320, 568), (568, 320)]:
            page.set_viewport_size({"width": width, "height": height})
            assert pair.evaluate("el => el.scrollWidth <= el.clientWidth")
            for item in ["#inputs p", "#observations p", "#pairReport .scope", "#pairBack"]:
                row = pair.locator(item)
                row.scroll_into_view_if_needed()
                expect(row).to_be_in_viewport(ratio=1)
        page.set_viewport_size(size)
    press("pairStep")
    expect(pair.locator("#pairAt")).to_have_value("1")
    expect(pair.locator("#pairStatus")).to_have_text("Same controls · observations differ")
    expect(pair.locator(".position.changed")).to_have_text(["X 27 Y 132", "X 26 Y 132"])
    assert pair.locator("#left canvas").evaluate("c => c.toDataURL()") != pair.locator("#right canvas").evaluate("c => c.toDataURL()")
    expect(pair.locator("#pairScrub")).to_be_focused()
    press("findGap")
    expect(pair.locator("#gapPosition button")).to_have_text(["Split 1", "Meet at 2"])
    expect(pair.locator("#gapState")).to_be_hidden()
    pair.locator("#gapPosition button").last.press("Enter")
    expect(pair.locator("#pairAt")).to_have_value("2")
    expect(pair.locator("#findGap")).to_be_focused()
    press("findGap")
    expect(pair.locator("#gapRange")).to_have_text("Position and lights match from 2 through 3.")
    press("toState")
    expect(pair.locator("#gapResults")).to_be_hidden()
    # The second context can disappear without putImageData throwing.
    # Do not publish the first new painting or a misleading cursor.
    page.evaluate("""() => {
        const proto = CanvasRenderingContext2D.prototype
        const lost = proto.isContextLost
        let checks = 0, broken
        proto.isContextLost = function() {
            if (!this.canvas.isConnected && ++checks === 2) broken = this
            return this === broken
        }
        window.checkReplacement = () => {
            proto.isContextLost = lost
            return broken && !broken.canvas.isConnected &&
                document.querySelector("#right canvas") !== broken.canvas
        }
    }""")
    before = pair.locator("canvas").evaluate_all("a => a.map(c => c.toDataURL())")
    press("pairNext")
    expect(pair.locator("#pairProblem")).to_be_visible()
    expect(pair.locator("#pairAt")).to_have_value("1")
    expect(pair.locator("#pairScrub")).to_have_value("1")
    assert before == pair.locator("canvas").evaluate_all("a => a.map(c => c.toDataURL())")
    press("toInput")
    expect(pair.locator("#pairProblem")).to_be_hidden()
    expect(pair.locator("#pairAt")).to_have_value("2")
    assert page.evaluate("checkReplacement()")
    expect(pair.locator("#pairStatus")).to_have_text("Controls differ · same observations")
    expect(pair.locator(".direction.changed")).to_have_text(["In · right", "In · right + up + down"])
    expect(pair.locator(".position.changed")).to_have_count(0)
    assert pair.locator("#left canvas").evaluate("c => c.toDataURL()") == pair.locator("#right canvas").evaluate("c => c.toDataURL()")
    if touch:
        size = page.viewport_size
        for width, height in [(320, 568), (568, 320)]:
            page.set_viewport_size({"width": width, "height": height})
            assert pair.evaluate("el => el.scrollWidth <= el.clientWidth")
            press("pairStep")
            expect(pair.locator("#pairBack")).to_be_focused()
            expect(pair.locator("#pairBack")).to_be_in_viewport(ratio=1)
            press("pairStep")
            expect(pair.locator("#pairScrub")).to_be_focused()
            expect(pair.locator("#pairScrub")).to_be_in_viewport(ratio=1)
            for item in ["#left canvas", "#right .direction", "#pairScrub", "#toState", "#pairStep"]:
                row = pair.locator(item)
                row.evaluate("el => el.scrollIntoView({block: 'center'})")
                expect(row).to_be_in_viewport(ratio=1)
        page.set_viewport_size(size)
    else:
        pair.locator("#pairScrub").press("End")
        expect(pair.locator("#pairAt")).to_have_value("3")
        expect(pair.locator("#pairNext")).to_be_disabled()
        pair.locator("#pairAt").fill("4")
        pair.locator("#pairAt").press("Enter")
        expect(pair.locator("#pairAt")).to_have_value("3")
        pair.locator("#pairAt").fill("0")
        pair.locator("#pairAt").press("Enter")
        expect(pair.locator("#pairScrub")).to_have_value("0")
        expect(pair.locator("#pairPrevious")).to_be_disabled()
        expect(pair.locator(".direction")).to_have_text(["Start", "Start"])
    press("toState")
    press("pairPrevious")
    expect(pair.locator("#pairAt")).to_have_value("0")
    press("pairNext")
    press("pairStep")
    expect(pair.locator("#pairReport")).to_be_visible()
    expect(pair.locator("#pairBack")).to_be_in_viewport(ratio=1)
    back()
    # At 2 the positions meet, but B lit a lantern. The full state stays
    # unequal from 1 through the end. Searching again at 2 must include 1.
    lit = bytearray(original)
    for i in (2, 3):
        pack_into("<Q", lit, 24 + 15 * i + 6, 1)
    pack_into("<I", lit, len(lit) - 4, crc32(lit[:-4]))
    load(bytes(lit), "compareFile")
    press("pairStep")
    press("findGap")
    expect(pair.locator("#gapPosition button")).to_have_text(["Split 1", "Meet at 2"])
    expect(pair.locator("#gapState button:visible")).to_have_text("Split 1–3")
    expect(pair.locator("#gapState span").last).to_have_text("No rejoin by 3")
    if touch:
        size = page.viewport_size
        for width, height in [(320, 568), (568, 320)]:
            page.set_viewport_size({"width": width, "height": height})
            assert pair.evaluate("el => el.scrollWidth <= el.clientWidth")
            for selector in ("#gapPosition button:last-of-type", "#gapState button:first-of-type", "#pairStep"):
                item = pair.locator(selector)
                item.scroll_into_view_if_needed()
                expect(item).to_be_in_viewport(ratio=1)
        page.set_viewport_size(size)
    meet = pair.locator("#gapPosition button").last
    meet.tap() if touch else meet.press("Enter")
    expect(pair.locator("#findGap")).to_be_focused()
    expect(pair.locator("#pairAt")).to_have_value("2")
    expect(pair.locator(".lamplight.changed")).to_have_count(2)
    expect(pair.locator(".position.changed")).to_have_count(0)
    press("findGap")
    expect(pair.locator("#gapPosition span").last).to_have_text("Match from 2 to 3")
    pair.locator("#gapState button").first.click()
    expect(pair.locator("#pairAt")).to_have_value("1")
    pair.locator("#pairBack").focus()
    back()
    load(bytes(other[:-1]), "compareFile")
    expect(page.locator("#runError")).to_be_visible()
    expect(pair).to_be_hidden()
    expect(page.locator("#compareFile")).to_be_focused()
    with page.expect_file_chooser() as retry:
        page.keyboard.press("Enter")
    retry.value.set_files({"name": "retry.mote", "mimeType": "application/octet-stream", "buffer": original})
    back()
    position(1)
    expect(page.locator("#pastPath")).to_have_text("(24, 132) → (27, 132)")
    press("next")
    expect(page.locator("#stepTitle")).to_have_text("Step 1 → 2")
    expect(page.locator("#pastPath")).to_have_text("(27, 132) → (28, 132)")
    press("jump")
    position(1)
    press("explain")
    assert save("saveOriginal") == changed
    assert save("saveReplay") == original
    press("next")
    position(2)
    expect(page.locator("#recorder .lanes .changed")).to_have_count(0)
    at = page.locator("#at")
    at.fill("0")
    at.press("Enter")
    position(0)
    page.locator("#scrub").press("End")
    position(3)
    press("jump")
    position(1)
    load(original[:-1])
    expect(page.locator("#runError")).to_be_visible()
    position(1)
    assert save("saveOriginal") == changed
    # The second panel can fail after the first one was painted. The
    # cursor, images and both exports must still refer to the previous pair.
    before = paintings()
    page.evaluate("""() => {
        const get = HTMLCanvasElement.prototype.getContext
        let calls = 0
        HTMLCanvasElement.prototype.getContext = function(...args) {
            if (++calls === 2) {
                HTMLCanvasElement.prototype.getContext = get
                return null
            }
            return get.apply(this, args)
        }
    }""")
    load(empty)
    expect(page.locator("#runError")).to_contain_text("draw")
    position(1)
    assert paintings() == before
    assert save("saveOriginal") == changed
    assert save("saveReplay") == original
    press("next")
    press("previous")
    position(1)
    assert paintings() == before
    # A slow read resolving after the log was closed cannot replace the
    # pair on a later opening.
    for button in ("openRun", "compareFile"):
        delay_read(original, button)
        for name in ["saveOriginal", "saveReplay", "take", "compareFile"]:
            expect(page.locator("#" + name)).to_be_disabled()
        page.keyboard.press("Escape")
        expect(page.locator("#recorder")).to_be_hidden()
        expect(page.locator("#resume")).to_be_visible()
        press("runs")
        finish_read()
        expect(pair).to_be_hidden()
        expect(page.locator("#saveReplay")).to_be_enabled()
        position(1)
        assert save("saveOriginal") == changed
    # Do not let a modal blur commit a partially typed boundary. The
    # other navigation controls stay available while the file loads.
    delay_read(original)
    expect(at).to_be_disabled()
    finish_read()
    back()
    position(1)
    delay_read(original[:-1])
    press("next")
    page.locator("#next").focus()
    finish_read()
    expect(page.locator("#runError")).to_be_visible()
    expect(page.locator("#next")).to_be_focused()
    position(2)
    delay_read(original)
    load(changed)
    expect(page.locator("#runBusy")).to_be_hidden()
    finish_read()
    expect(pair).to_be_hidden()
    position(1)
    assert save("saveOriginal") == changed
    page.keyboard.press("r")
    page.keyboard.press("p")
    ticks(page, 5)
    # Resume the replay at X 26. The historical file says 27 and the
    # paused live player is at 30. All three must remain distinct.
    take = page.locator("#take")
    for bad in ("", "-1", "0.5", "4"):
        at.fill(bad)
        expect(take).to_be_disabled()
        take.scroll_into_view_if_needed()
        box = take.bounding_box()
        click = page.touchscreen.tap if touch else page.mouse.click
        click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        expect(page.locator("#recorder")).to_be_visible()
        expect(take).to_be_disabled()
    at.fill("2")
    expect(take).to_be_disabled()
    at.press("Enter")
    position(2)
    fail_paint()
    press("previous")
    position(2)
    expect(take).to_be_disabled()
    press("previous")
    position(1)
    expect(take).to_be_enabled()
    press("take")
    expect(page.locator("#status")).to_have_text("Trial paused")
    expect(page.locator("#restart")).to_be_disabled()
    page.keyboard.press("r")
    ticks(page, 5)
    spirit(page, 26, 132)
    press("resume")
    if touch:
        finger = touch_input(page)
        finger("touchStart", ".pond canvas", 26.5 / 320, 100.5 / 180)
    else:
        page.keyboard.press("ArrowUp")
    ticks(page, 1)
    if touch:
        finger("touchCancel")
    spirit(page, 26, 130)
    press("runs")
    expect(page.locator("#trialFrom")).to_have_text("Trial from 1")
    expect(page.locator("#liveLength")).to_have_text("3 ticks")
    expect(page.locator("#trialLength")).to_have_text("2 ticks")
    expect(page.locator("#openRun")).to_be_hidden()
    assert save("savePrevious") == original
    fork = bytearray(original[:38 + 15])
    pack_into("<I", fork, 20, 2)
    fork += pack("<BHHHQ", 4, 2, 26, 130, 0)
    fork += original[-43:-4]
    fork += pack("<I", crc32(fork))
    assert save("saveTrial") == fork
    press("compareTrial")
    expect(pair.locator("#rightName")).to_have_text("Trial from 1")
    expect(pair.locator("#inputs p")).to_have_text("First change at 2")
    expect(pair.locator("#observations p")).to_have_text("X first differs at 1 · 2 changed · last at 2")
    expect(pair.locator("#pairTail")).to_have_text("A only · boundary 3")
    # Reopen a comparison before the first close event is delivered.
    # Its handler must leave the newly decoded pair alive.
    pair.evaluate("""el => {
        const closed = new Promise(resolve => el.addEventListener("close", () => resolve(), {once:true}))
        el.close()
        document.getElementById("compareTrial").click()
        return closed
    }""")
    press("pairStep")
    press("toTail")
    expect(pair.locator("#pairAt")).to_have_value("3")
    expect(pair.locator("#left canvas")).to_be_visible()
    expect(pair.locator("#right canvas")).to_be_hidden()
    expect(pair.locator("#pairStatus")).to_have_text("A only · no comparison")
    expect(pair.locator("#findGap")).to_be_disabled()
    press("pairPrevious")
    press("findGap")
    expect(pair.locator("#gapPosition span").last).to_have_text("No rejoin by 2")
    expect(pair.locator("#gapResults")).to_be_visible()
    expect(pair.locator("#right canvas")).to_be_visible()
    pair.locator("#pairBack").focus()
    back("compareTrial")
    assert save("savePrevious") == original
    assert save("saveTrial") == fork
    page.keyboard.press("Escape")
    expect(page.locator("#status")).to_have_text("Trial paused")
    press("runs")
    recover("discardTrial")
    spirit(page, 30, 132)
    expect(page.locator("#restart")).to_be_enabled()
    press("runs")
    position(1)
    assert save("saveOriginal") == changed
    assert save("saveReplay") == original
    load(empty, "compareFile")
    expect(pair.locator("#pairTail")).to_have_text("A only · 3 unpaired boundaries, 1–3")
    back()
    delay_read(original)
    press("live")
    finish_read()
    expect(pair).to_be_hidden()
    position(3)
    assert save("saveOriginal") == original
    if touch:
        for width, height in [(320, 568), (568, 320), (844, 390)]:
            page.set_viewport_size({"width": width, "height": height})
            panel = page.locator("#recorder")
            assert panel.evaluate("r => r.scrollWidth <= r.clientWidth")
            page.locator("#at").scroll_into_view_if_needed()
            expect(page.locator("#at")).to_be_in_viewport(ratio=1)
    press("closeRuns")
    press("resume")
    ticks(page, 1)
    spirit(page, 30, 132)

    # Use the current demo as a source, then move its final observation
    # one input later as it might be in an older build.
    press("restart")
    page.keyboard.down("d")
    for direction, count in [("w", 28), ("s", 30), (None, 18), ("w", 44), (None, 4)]:
        if direction:
            page.keyboard.down(direction)
        ticks(page, count)
        if direction:
            page.keyboard.up(direction)
    page.keyboard.up("d")
    progress(page, 3)
    press("runs")
    demo = save("saveOriginal")
    assert len(demo) == 81 + 124 * 15
    late = bytearray(demo[:-43])
    pack_into("<I", late, 20, 125)
    pack_into("<Q", late, len(late) - 8, 3)
    late += pack("<BHHHQ", 2, 125, 274, 48, 7)
    late += demo[-43:-4]
    late += pack("<I", crc32(late))
    load(bytes(late))
    expect(page.locator("#interval")).to_contain_text("1 unpaired")
    position(124)
    # A two-pixel move needs the original's last input, beyond the win.
    summary.tap() if touch else summary.press("Enter")
    expect(settings.locator("#useCentre")).to_be_hidden()
    lamp.select_option("2")
    x.fill("282")
    press("previewLamp")
    expect(pair.locator("#rightEnd")).to_have_text("125 ticks")
    expect(pair.locator("#leftEnd")).to_have_text("124 ticks")
    press("pairStep")
    expect(pair.locator("#pairAt")).to_have_value("124")
    expect(pair.locator("#left .lamplight")).to_have_text("Lit 1 · 2 · 3")
    expect(pair.locator("#right .lamplight")).to_have_text("Lit 1 · 2")
    left_check = pair.locator("#left .lampCheck")
    right_check = pair.locator("#right .lampCheck")
    expect(left_check.locator("strong")).to_have_text("Lit now")
    expect(left_check.locator(".centre")).to_have_text("Lamp (280, 48)")
    expect(left_check.locator(".distance")).to_have_text("Distance² 64 = 64")
    expect(right_check.locator("strong")).to_have_text("Still dark")
    expect(right_check.locator(".centre")).to_have_text("Lamp (282, 48)")
    expect(right_check.locator(".distance")).to_have_text("Distance² 100 > 64")
    reading = pair.locator('[role="status"] #lampReading')
    expect(reading).to_contain_text("A. Lit now. Squared distance 64, limit 64.")
    expect(reading).to_contain_text("B. Still dark. Squared distance 100, limit 64.")
    expect(pair.locator("#pairScrub")).to_have_accessible_description(
        "Same controls · observations differ Lantern 3. A. Lit now. Squared distance 64, limit 64. "
        "B. Still dark. Squared distance 100, limit 64."
    )
    if touch:
        initial = page.viewport_size
        for width, height in [(320, 568), (568, 320), (844, 390)]:
            page.set_viewport_size({"width": width, "height": height})
            assert pair.evaluate("r => r.scrollWidth <= r.clientWidth")
            for element in [left_check, right_check, pair.locator("#saveEdit")]:
                element.scroll_into_view_if_needed()
                expect(element).to_be_in_viewport(ratio=1)
        page.set_viewport_size(initial)
    cursor = pair.locator("#pairAt")
    cursor.fill("0")
    cursor.press("Enter")
    expect(pair.locator(".lampCheck:visible")).to_have_count(0)
    expect(pair.locator("#pairCaption")).to_have_text("No lantern check before the first step.")
    press("toTail")
    expect(left_check).to_be_hidden()
    expect(reading).to_contain_text("A. No step. B. Lit now.")
    expect(right_check.locator("strong")).to_have_text("Lit now")
    expect(right_check.locator(".distance")).to_have_text("Distance² 64 = 64")
    expect(pair.locator("#right .lamplight")).to_have_text("Lit 1 · 2 · 3")
    candidate = bytearray(late)
    pack_into("<i", candidate, len(candidate) - 12, 282)
    pack_into("<I", candidate, len(candidate) - 4, crc32(candidate[:-4]))
    assert save("saveEdit") == candidate
    pair.locator("#pairBack").focus()
    back("previewLamp")
    position(124)
    assert save("saveOriginal") == late and save("saveReplay") == demo
    summary.tap() if touch else summary.press("Space")
    # The incoming step used right. The finished replay has no next input.
    press("explain")
    expect(page.locator("#incoming")).to_have_text("Input · right")
    expect(page.locator("#motion")).to_contain_text("After bounds (2, 0)")
    expect(page.locator("#checks .justLit td")).to_have_text(["3", "(280, 48)", "64", "64", "Lit now"])
    expect(page.locator("#pastLights")).to_have_text("Lit 1 · 2")
    expect(page.locator("#nowLights")).to_have_text("Lit 1 · 2 · 3")
    if touch:
        for width, height in [(320, 568), (568, 320), (844, 390)]:
            page.set_viewport_size({"width": width, "height": height})
            assert page.locator("#recorder").evaluate("r => r.scrollWidth <= r.clientWidth")
            page.locator("#checks .justLit").scroll_into_view_if_needed()
            expect(page.locator("#checks .justLit")).to_be_in_viewport(ratio=1)
    expect(page.locator("#take")).to_be_disabled()
    # A winning input can be edited even though Take control is disabled.
    # The edit delays the win and exposes one more saved input.
    select.select_option("0")
    press("previewInput")
    expect(pair.locator("#pairTail")).to_have_text("B only · boundary 125")
    press("pairStep")
    expect(pair.locator("#pairAt")).to_have_value("124")
    expect(pair.locator(".lampCheck:visible")).to_have_count(0)
    expect(reading).to_have_text("")
    press("toTail")
    expect(pair.locator("#pairStatus")).to_have_text("B only · no comparison")
    edited = save("saveEdit")
    assert edited[-43:-4] == demo[-43:-4]
    assert edited[38 + 123 * 15:-43] == pack("<BHHHQ", 0, 124, 270, 48, 3) + pack("<BHHHQ", 2, 125, 272, 48, 7)
    pair.locator("#pairBack").focus()
    back("previewInput")
    position(124)
    press("next")
    position(125)
    expect(page.locator("#editStep")).to_be_hidden()
    expect(page.locator("#nowLights")).to_have_text("Unpaired")
    expect(page.locator("#nowPath")).to_have_text("Ended at 124")
    expect(page.locator("#checks tbody tr")).to_have_count(0)
    press("explain")
    expect(page.locator("#take")).to_be_disabled()
    expect(page.locator("#replay canvas")).to_be_hidden()
    expect(page.locator("#replay .position")).to_have_text("Ended at 124")
    expect(page.locator("#recorder .lanes .changed")).to_have_count(0)
    assert save("saveReplay") == demo
    press("jump")
    position(124)
    expect(page.locator("#replay canvas")).to_be_visible()
    expect(page.locator("#recorder .lamplight.changed")).to_have_count(2)
    press("previous")
    position(123)
    press("explain")
    expect(page.locator("#checks .justLit")).to_have_count(0)
    recover("take")
    spirit(page, 270, 48)
    press("resume")
    page.keyboard.press("ArrowLeft")
    ticks(page, 1)
    press("runs")
    expect(page.locator("#explain")).to_be_hidden()
    if touch:
        for width, height in [(320, 568), (568, 320), (844, 390)]:
            page.set_viewport_size({"width": width, "height": height})
            assert page.locator("#recorder").evaluate("r => r.scrollWidth <= r.clientWidth")
            page.locator("#keepTrial").scroll_into_view_if_needed()
            expect(page.locator("#keepTrial")).to_be_in_viewport(ratio=1)
    assert save("savePrevious") == demo
    kept = save("saveTrial")
    assert len(kept) == len(demo) and kept != demo
    recover("keepTrial")
    spirit(page, 268, 48)
    expect(page.locator("#status")).to_have_text("Flight paused")
    press("runs")
    position(123)
    expect(page.locator("#details")).to_be_hidden()
    expect(page.locator("#explain")).to_be_enabled()
    assert save("saveOriginal") == late
    press("live")
    assert save("saveOriginal") == kept
    press("take")
    press("resume")
    page.keyboard.down("ArrowRight")
    ticks(page, 2)
    page.keyboard.up("ArrowRight")
    progress(page, 3)
    press("runs")
    press("keepTrial")
    progress(page, 3)
    expect(page.locator("#restart")).to_be_enabled()
    press("runs")
    position(126)
    press("closeRuns")


def background(page, hidden):
    if hidden:
        page.add_init_script("Object.defineProperty(document, 'hidden', {value: true, configurable: true})")
    else:
        page.add_init_script("Object.defineProperty(document, 'hasFocus', {value: () => false, configurable: true})")
    page.reload()
    expect(page.locator("#resume")).to_be_visible()
    if hidden:
        page.evaluate("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")
    else:
        page.evaluate("delete document.hasFocus; window.dispatchEvent(new Event('focus'))")
    page.evaluate("elapse(60000)")
    expect(page.locator("#status")).to_have_text("Flight paused")
    page.locator("#resume").click()
    page.keyboard.press("ArrowRight")
    ticks(page, 3)
    spirit(page, 26, 132)


if __name__ == "__main__":
    url = Path("target/mote.html").resolve().as_uri()
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        for test, width, height in [(keyboard, 1280, 720), (touch, 390, 844)]:
            context = browser.new_context(offline=True, has_touch=test is touch, is_mobile=test is touch,
                                          viewport={"width": width, "height": height})
            page = context.new_page()
            page.set_default_timeout(5000)
            # Keep interception active between dialogs. A fast Enter on the
            # restored button can beat a fresh CDP subscription in headless Chrome.
            page.on("filechooser", lambda _: None)
            page.add_init_script(FRAMES)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.on("request", lambda req: errors.append(req.url) if req.url != url else None)
            page.on("websocket", lambda socket: errors.append(socket.url))
            page.goto(url)
            expect(page.locator(".pond canvas")).to_be_visible()
            progress(page, 0)
            test(page)
            recordings(page, test is touch)
            background(page, hidden=test is keyboard)
            context.close()
        assert not errors, errors
        print("Offline Mote controls, run comparison, recovery and layout passed in Chrome", browser.version)
        browser.close()
