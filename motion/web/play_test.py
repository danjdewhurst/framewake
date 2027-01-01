"""Test the self-contained Motion inspector against the native FWMR tool."""

from pathlib import Path
from struct import pack, pack_into, unpack_from
from subprocess import run
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def one_tick(fall, ceiling):
    # Use the native example's 10 by 3 grid. Stand under a low ceiling or
    # leave a single floor tile with a large horizontal then vertical move.
    terrain = 52 + unpack_from("<I", fall, 8)[0]
    data = bytearray(fall[:terrain])
    pack_into("<IiiiiiiiII", data, 12, 1, 8, 8, 8, 8, 16, 24, 8, 0, 0)
    data[88:] = bytes(terrain - 88)
    data[88 + 21 * 3:88 + 22 * 3] = b"\x01\x00\x01"
    if ceiling:
        data[91:94] = b"\x01\x00\x01"
    data.append(4 if ceiling else 2)
    data += pack("<iiiiIIB", 8, 8, 0, 0, 0, 0, 3 if ceiling else 1)
    if ceiling:
        data += pack("<iiiiIIB", 8, 8, 0, 0, 0, 0, 11)
    else:
        data += pack("<iiiiIIB", 24, 32, 16, 24, 0, 0, 0)
    return bytes(data)


def two_hops(press_again):
    # An 8×8 body lands on y=16. A buffered press and a second press
    # produce the same hop, including the pending count at each boundary.
    terrain = pack("<4sIIIiiiiH2xHB", b"FWTM", 1, 1, 1, 24, 8, 0, 16, 1, 1, 1)

    def pose(y, vy=0, pending=0, flags=0):
        return pack("<iiiiIIB", 8, y, 0, vy, 0, pending, flags)

    landing = pose(8, 4, pending=1, flags=1)
    hop = pose(4, -4, flags=8) + pose(4)
    poses = pose(4) + (landing + hop) * 2 + pose(8, 4, flags=1)
    inputs = bytes([4, 4 if press_again else 0, 0]) * 2 + bytes(1)
    header = pack("<4sIII7iII", b"FWMR", 1, len(terrain), len(inputs), 8, 4, 8, 8, 1, 4, 4, 0, 1)
    return header + terrain + inputs + poses


def missed_on_drop():
    # Step off the top, lose grace, then press too soon for the lower platform.
    cells = [b"\x00\x00\x00"] * 24
    cells[2] = cells[23] = b"\x01\x00\x01"
    terrain = pack("<4sIIIiiiiH2x", b"FWTM", 1, 2, 12, 1, 1, 0, 0, 1) + b"".join(cells)
    inputs = bytes([2, 0, 4, 0, 0])
    header = pack("<4sIII7iII", b"FWMR", 1, len(terrain), len(inputs), 0, 0, 1, 1, 1, 1, 1, 1, 1)
    states = [(0, 0, 0, 0, 0, 0, 1), (1, 1, 1, 1, 1, 0, 4),
              (1, 3, 0, 2, 0, 0, 0), (1, 6, 0, 3, 0, 1, 0),
              (1, 10, 0, 4, 0, 0, 1), (1, 10, 0, 0, 0, 0, 1)]
    return header + terrain + inputs + b"".join(pack("<iiiiIIB", *p) for p in states)


def examples(root, native):
    def generate(*args):
        run([native, *args], cwd=root, check=True, timeout=10, capture_output=True)
        return (root / args[-1]).read_bytes()

    fall = generate("--record", "fall.fwmr")
    trial = generate("--retry", "fall.fwmr", "grace", "1", "retry.fwmr")
    buffered = generate("--retry", "fall.fwmr", "buffer", "4294967295", "buffer.fwmr")
    size, ticks = unpack_from("<II", fall, 8)
    poses = 52 + size + ticks
    spawn = bytearray(fall[:52 + size] + fall[poses:poses + 25])
    pack_into("<I", spawn, 12, 0)
    bad = bytearray(fall)
    bad[poses + 12 * 25 + 24] ^= 4
    return fall, trial, buffered, bytes(spawn), bytes(bad)


def load(page, button, data, name="input.fwmr"):
    with page.expect_file_chooser() as event:
        page.locator("#" + button).click()
    event.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})


def check_saved(page, side, data, touch=False):
    with page.expect_download() as event:
        button = page.get_by_role("button", name=f"Save {side} as an FWMR recording")
        if touch:
            button.tap()
        else:
            button.press("Enter")
    download = event.value
    assert download.suggested_filename == f"motion-{side}.fwmr"
    saved = download.path().read_bytes()
    assert saved == data
    return saved


def check_width(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator("#view").evaluate(
        "c => c.getBoundingClientRect().right <= innerWidth && c.clientWidth > 0"
    )


def collisions(page, fall):
    loc = page.locator
    load(page, "open", one_tick(fall, True), "ceiling.fwmr")
    expect(loc("#filename")).to_have_text("ceiling.fwmr")
    expect(loc("#cause")).to_contain_text("supports this jump press")
    expect(loc("#cause")).to_contain_text("ceiling stopped all upward movement")
    loc("#next").click()
    expect(loc("#pose tr").filter(has_text="Ceiling").locator("td").first).to_have_text("Yes")
    expect(loc("#pose tr").filter(has_text="Jumped").locator("td").first).to_have_text("Yes")

    # Capture only the selected runner's stroke, without relying on pixel
    # colours, the grid scale or the canvas device-pixel ratio.
    page.evaluate("""() => {
        const ctx = document.getElementById("view").getContext("2d")
        window.segments = []
        for (const name of ["moveTo", "lineTo"]) {
            const fn = ctx[name]
            ctx[name] = function(x, y) {
                if (this.lineWidth === 2.5) window.segments.push([x, y])
                return fn.call(this, x, y)
            }
        }
    }""")
    load(page, "open", one_tick(fall, False), "corner.fwmr")
    expect(loc("#filename")).to_have_text("corner.fwmr")
    expect(loc("#cause")).to_contain_text("loses ground contact")
    start, corner, end = page.evaluate("window.segments.slice(-3)")
    assert start[0] < corner[0] == end[0] and start[1] == corner[1] < end[1]


def jump_changes(page, bad, touch):
    loc = page.locator
    original, trial = two_hops(False), two_hops(True)
    load(page, "open", original, "hops.fwmr")
    expect(loc("#filename")).to_have_text("hops.fwmr")
    expect(loc("#jumpSummary")).to_be_hidden()
    load(page, "compare", trial)
    expect(loc("#result")).to_have_text("All shared poses match")
    expect(loc("#first")).to_be_disabled()
    expect(loc("#different")).to_be_disabled()
    expect(loc("#jumpResult")).to_have_text("2 jump changes in 7 shared ticks")
    expect(loc("#jumpA")).to_have_text("Buffered press")
    expect(loc("#jumpB")).to_have_text("New press")
    expect(loc("#now")).to_have_text("1")
    button = loc("#jumpChange")
    for tick in ["4", "1"]:
        if touch:
            button.tap()
        else:
            button.press("Enter")
        expect(loc("#now")).to_have_text(tick)
        expect(loc("#decision tr").nth(2).locator("td")).to_have_text(["buffer", "press"])
    load(page, "compare", bad)
    expect(loc("#error")).to_contain_text("previous view is still open")
    button.click()
    expect(loc("#now")).to_have_text("4")
    check_saved(page, "B", trial, touch)
    load(page, "compare", original)
    expect(loc("#jumpResult")).to_have_text("Jump decisions match on 7 shared ticks")
    expect(button).to_be_hidden()
    expect(loc("#jumpSources")).to_be_hidden()
    loc("#discard").click()
    expect(loc("#jumpSummary")).to_be_hidden()
    check_saved(page, "A", original, touch)


def inspect(page, files):
    fall, trial, buffered, spawn, bad = files
    loc = page.locator
    expect(loc("#now")).to_have_text("12")
    expect(loc("#result")).to_have_text("Grace changes at boundary 12")
    expect(loc("#detail")).to_contain_text("9 of 21 shared poses differ")
    expect(loc("#jumpResult")).to_have_text("1 jump change in 20 shared ticks")
    expect(loc("#jumpA")).to_have_text("No jump")
    expect(loc("#jumpB")).to_have_text("New press")
    expect(loc("#decision tr.changed th")).to_have_text(["Support", "Jump", "Requested", "Resolved"])
    expect(loc("#cause")).to_contain_text("Grace lets")
    expect(loc("#pose tr.changed th")).to_have_text(["Grace left"])
    check_saved(page, "B", trial)
    loc("#a").press("Enter")
    expect(loc("#cause")).to_contain_text("no support")
    check_saved(page, "A", fall)
    loc("#different").click()
    expect(loc("#now")).to_have_text("13")
    expect(loc("#pose tr").first.locator("td")).to_have_text(["(34, 13)", "(34, 8)"])
    loc("#prev").click()
    loc("#next").click()
    loc("#first").click()
    expect(loc("#now")).to_have_text("12")
    loc("#cursor").press("End")
    expect(loc("#decision tr")).to_have_count(0)
    expect(loc("#next")).to_be_disabled()
    loc("#jumpChange").press("Enter")
    expect(loc("#now")).to_have_text("12")
    loc("#cursor").press("End")
    loc("#play").click()
    expect(loc("#play")).to_have_attribute("aria-label", "Pause")
    loc("#play").click()
    expect(loc("#play")).to_have_attribute("aria-label", "Play")
    loc("#jump").click()
    expect(loc("#now")).to_have_text("12")
    loc("#cursor").press("ArrowRight")
    loc("#discard").click()
    expect(loc("#now")).to_have_text("13")
    expect(loc("#b")).to_be_hidden()
    expect(loc("#tickTitle")).to_have_attribute("colspan", "2")
    expect(loc("#a")).to_be_focused()

    for invalid in ["", "-1", "1e2", "1.5", "4294967296", "10000000000"]:
        loc("#ticks").fill(invalid)
        loc("#ticks").press("Enter")
        expect(loc("#invalid")).to_be_visible()
        expect(loc("#b")).to_be_hidden()
    loc("#rule").select_option("buffer")
    loc("#ticks").fill("4294967295")
    loc("#ticks").press("Enter")
    expect(loc("#b")).to_be_visible()
    expect(loc("#ticks")).to_be_focused()
    loc("#jump").click()
    expect(loc("#cause")).to_contain_text("buffered")
    check_saved(page, "B", buffered)
    loc("#rule").select_option("grace")
    loc("#retry").click()
    expect(loc("#filename")).to_have_text("grace-1.fwmr")
    check_saved(page, "B", trial)

    for button, data, message in [
        ("open", bad, "boundary 12 in wall"),
        ("compare", bad, "boundary 12 in wall"),
        ("open", fall[:-1], "Invalid movement"),
        ("open", b"", "up to"),
        ("compare", bytes(1_132_722), "up to"),
    ]:
        load(page, button, data)
        expect(loc("#error")).to_contain_text(message)
        expect(loc("#progress")).to_be_hidden()
        expect(loc("#now")).to_have_text("12")
        expect(loc("#filename")).to_have_text("grace-1.fwmr")
    check_saved(page, "B", trial)

    # Make the file read finish after cancellation and after a replacement.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        window.restoreRead = () => { File.prototype.arrayBuffer = read }
        File.prototype.arrayBuffer = function () {
            if (this.name !== "late.fwmr") return read.call(this)
            return new Promise(resolve => { window.finish = async () => resolve(await read.call(this)) })
        }
    }""")
    for button in ["cancel", "demo"]:
        load(page, "open", spawn, "late.fwmr")
        expect(loc("#progress")).to_be_visible()
        expect(loc("main")).to_have_attribute("inert", "")
        expect(loc("#compare")).to_be_disabled()
        loc("#" + button).click()
        expect(loc("#progress")).to_be_hidden()
        page.evaluate("async () => { await window.finish(); await new Promise(requestAnimationFrame) }")
        expect(loc("#now")).to_have_text("12")
        expect(loc("#filename")).to_have_text("grace-1.fwmr")
        expect(loc("#error")).to_be_hidden()
        expect(loc("#compare")).to_be_enabled()

    load(page, "open", spawn, "late.fwmr")
    expect(loc("#compare")).to_be_disabled()
    page.evaluate("window.finish()")
    expect(loc("#filename")).to_have_text("late.fwmr")
    page.evaluate("window.restoreRead()")
    expect(loc("#compare")).to_be_enabled()
    load(page, "open", spawn, "spawn.fwmr")
    expect(loc("#filename")).to_have_text("spawn.fwmr")
    expect(loc("#result")).to_have_text("Spawn pose verified")
    for control in ["cursor", "play", "prev", "next", "jump"]:
        expect(loc("#" + control)).to_be_disabled()
    load(page, "compare", fall)
    expect(loc("#detail")).to_contain_text("B has 20 unpaired poses")
    expect(loc("#jumpResult")).to_have_text("No shared ticks to compare jumps")
    expect(loc("#jumpChange")).to_be_hidden()
    expect(loc("#first")).to_be_disabled()
    loc("#a").click()
    loc("#next").click()
    expect(loc("#b")).to_have_attribute("aria-pressed", "true")
    expect(loc("#sceneNote")).to_contain_text("A ended at boundary 0")
    expect(loc("#pose tr").first.locator("td").first).to_have_text("—")
    loc("#discard").click()
    expect(loc("#now")).to_have_text("0")
    load(page, "open", fall, "long-" + "x" * 170 + ".fwmr")
    expect(loc("#end")).to_have_text("20")
    load(page, "compare", spawn)
    expect(loc("#detail")).to_contain_text("A has 20 unpaired poses")
    loc("#cursor").press("End")
    expect(loc("#sceneNote")).to_contain_text("B ended at boundary 0")
    loc("summary").click()
    expect(loc("#settings")).to_be_visible()
    for font in ["16px", "32px"]:
        page.evaluate("(size) => document.documentElement.style.fontSize = size", font)
        for width in [320, 350, 411, 581, 741, 960, 961, 1024, 1211, 1440]:
            page.set_viewport_size({"width": width, "height": 720})
            check_width(page)


def touch_controls(page, files):
    loc = page.locator
    for w, h in [(320, 568), (568, 320), (390, 844), (844, 390)]:
        page.set_viewport_size({"width": w, "height": h})
        check_width(page)
        loc("#first").tap()
        loc("#next").tap()
        expect(loc("#now")).to_have_text("13")
        loc("#discard").tap()
        expect(loc("#b")).to_be_hidden()
        loc("#retry").tap()
        expect(loc("#now")).to_have_text("12")
        expect(loc("#b")).to_have_attribute("aria-pressed", "true")
        loc("#a").tap()
        loc("#jump").tap()
        expect(loc("#cause")).to_contain_text("no support")
        check_width(page)
    check_saved(page, "A", files[0], touch=True)


def choose_timing(page, drop, buffered, touch):
    loc = page.locator
    if touch:
        page.set_viewport_size({"width": 320, "height": 568})
    load(page, "open", drop, "drop.fwmr")
    expect(loc("#filename")).to_have_text("drop.fwmr")
    loc("#rule").select_option("retime")
    expect(loc("#from")).to_have_value("2")
    expect(loc("#ticks")).to_have_value("1")
    choices = loc("#timings button")
    expect(choices).to_have_text(["Jump at 1", "Press at 3 · Jump at 4"])
    expect(choices.first).to_have_attribute("aria-pressed", "true")
    check_width(page)

    loc("#from").fill("4")
    expect(loc("#timings")).to_be_hidden()
    loc("#from").fill("2")
    loc("#ticks").fill("2")
    expect(choices.first).to_have_attribute("aria-pressed", "false")
    if touch:
        choices.last.tap()
    else:
        choices.last.press("Enter")
    expect(loc("#ticks")).to_have_value("3")
    expect(choices.last).to_have_attribute("aria-pressed", "true")
    expect(loc("#b")).to_be_hidden()
    check_saved(page, "A", drop, touch)
    if touch:
        loc("#retry").tap()
    else:
        loc("#retry").press("Enter")
    expect(loc("#filename")).to_have_text("jump-2-to-3.fwmr")
    expect(loc("#from")).to_have_value("2")
    expect(loc("#ticks")).to_have_value("3")
    expect(choices.last).to_have_attribute("aria-pressed", "true")
    loc("#cursor").press("End")
    expect(loc("#now")).to_have_text("5")
    if touch:
        choices.first.tap()
    else:
        choices.first.press("Enter")
    expect(loc("#ticks")).to_have_value("1")
    expect(loc("#b")).to_have_attribute("aria-pressed", "true")
    expect(loc("#now")).to_have_text("5")
    expect(loc("#filename")).to_have_text("jump-2-to-3.fwmr")
    check_saved(page, "B", buffered, touch)
    loc("#rule").select_option("buffer")
    expect(loc("#timings")).to_be_hidden()
    load(page, "open", buffered, "accepted.fwmr")
    expect(loc("#filename")).to_have_text("accepted.fwmr")
    loc("#rule").select_option("retime")
    expect(loc("#timings")).to_be_hidden()
    check_width(page)


def move_press(page, files, early, late, touch):
    loc = page.locator

    def activate(key):
        button = loc("#" + key)
        if touch:
            button.tap()
        else:
            button.press("Enter")

    fall, trial, _, spawn, _ = files
    if touch:
        page.set_viewport_size({"width": 320, "height": 568})
    activate("demo")
    expect(loc("#filename")).to_have_text("grace-1.fwmr")
    loc("#rule").select_option("retime")
    expect(loc("#from")).to_have_value("12")
    expect(loc("#ticks")).to_have_value("11")
    check_width(page)
    for key, value in [("from", "11"), ("from", ""), ("ticks", "12"), ("ticks", "1.5"),
                       ("ticks", "20"), ("ticks", "-1"), ("ticks", "4294967307")]:
        loc("#" + key).fill(value)
        activate("retry")
        expect(loc("#invalid")).to_be_visible()
        expect(loc("#" + key)).to_be_focused()
        loc("#" + key).fill("12" if key == "from" else "11")
    check_saved(page, "B", trial, touch)
    activate("retry")
    expect(loc("#filename")).to_have_text("jump-12-to-11.fwmr")
    expect(loc("#result")).to_have_text("Position Y changes at boundary 12")
    expect(loc("#now")).to_have_text("12")
    expect(loc("#from")).to_have_value("12")
    expect(loc("#ticks")).to_have_value("11")
    expect(loc("#pose tr").first.locator("td")).to_have_text(["(32, 11)", "(32, 7)"])
    check_width(page)
    check_saved(page, "B", early, touch)
    activate("jumpChange")
    expect(loc("#now")).to_have_text("11")
    expect(loc("#cause")).to_contain_text("ground supports")
    # An expired press moved one tick later still expires. Neither poses
    # nor decisions differ. Show the changed input, even after seeking away.
    activate("next")
    activate("next")
    loc("#ticks").fill("13")
    activate("retry")
    expect(loc("#filename")).to_have_text("jump-12-to-13.fwmr")
    expect(loc("#result")).to_have_text("All shared poses match")
    expect(loc("#detail")).to_contain_text("from tick 12 to 13")
    expect(loc("#now")).to_have_text("12")
    expect(loc("#decision tr").first.locator("td")).to_have_text(["Right + Jump", "Right"])
    downloaded = check_saved(page, "B", late, touch)
    activate("discard")
    expect(loc("#now")).to_have_text("12")
    expect(loc("#b")).to_be_hidden()
    check_saved(page, "A", fall, touch)

    load(page, "open", downloaded, "late.fwmr")
    expect(loc("#filename")).to_have_text("late.fwmr")
    activate("jump")
    expect(loc("#now")).to_have_text("13")

    # A moved press can be moved back after reopening the actual trial.
    load(page, "open", early, "early.fwmr")
    expect(loc("#filename")).to_have_text("early.fwmr")
    loc("#rule").select_option("retime")
    expect(loc("#from")).to_have_value("11")
    loc("#ticks").fill("12")
    activate("retry")
    expect(loc("#filename")).to_have_text("jump-11-to-12.fwmr")
    check_saved(page, "B", fall, touch)

    if touch:
        page.set_viewport_size({"width": 568, "height": 320})
    load(page, "open", two_hops(True), "adjacent.fwmr")
    expect(loc("#filename")).to_have_text("adjacent.fwmr")
    loc("#rule").select_option("retime")
    expect(loc("#from")).to_have_value("0")
    expect(loc("#ticks")).to_have_value("2")
    loc("#ticks").fill("1")
    activate("retry")
    expect(loc("#invalid")).to_contain_text("without a jump press")
    expect(loc("#b")).to_be_hidden()
    check_width(page)
    for data, hint in [(spawn, "no jump presses"), (one_tick(fall, True), "Every tick")]:
        load(page, "open", data, "single.fwmr")
        expect(loc("#rule")).to_have_value("grace")
        expect(loc("#filename")).to_have_text("single.fwmr")
        loc("#rule").select_option("retime")
        expect(loc("#hint")).to_contain_text(hint)
        expect(loc("#retry")).to_be_disabled()
        loc("#rule").select_option("buffer")
        expect(loc("#retry")).to_be_enabled()
        expect(loc("#ticks")).to_be_enabled()
        expect(loc("#source")).to_be_hidden()
        check_width(page)


def keep_focus(page, fall, bad):
    # Inert and disabled controls lose focus while a recording is checked.
    # Cancellation and failure must return it, unless the user has moved on.
    loc = page.locator
    load(page, "open", fall, "focus.fwmr")
    expect(loc("#filename")).to_have_text("focus.fwmr")
    loc("#rule").select_option("grace")
    ticks = loc("#ticks")

    def start():
        # Hold an unreadable copy of A until the test calls finish().
        page.evaluate("""() => {
            const send = Worker.prototype.postMessage
            Worker.prototype.postMessage = function(request) {
                Worker.prototype.postMessage = send
                window.finish = () => send.call(this, {...request, original: request.original.slice(0, 4)})
            }
        }""")
        ticks.fill("1")
        ticks.press("Enter")
        expect(loc("#progress")).to_be_visible()
        expect(loc("body")).to_be_focused()

    start()
    loc("#cancel").press("Enter")
    expect(loc("#progress")).to_be_hidden()
    expect(ticks).to_be_focused()
    start()
    page.evaluate("finish()")
    expect(loc("#error")).to_contain_text("Invalid movement recording.")
    expect(ticks).to_be_focused()
    start()
    loc("#open").focus()
    page.evaluate("finish()")
    expect(loc("#error")).to_contain_text("Invalid movement recording.")
    expect(loc("#open")).to_be_focused()
    load(page, "compare", bad)
    expect(loc("#error")).to_contain_text("boundary 12 in wall")
    expect(loc("#compare")).to_be_focused()


def change_input(page, files, waited, trimmed, extended, touch):
    loc = page.locator

    def activate(key):
        button = loc("#" + key)
        if touch:
            button.tap()
        else:
            button.press("Enter")

    if touch:
        page.set_viewport_size({"width": 320, "height": 568})
    fall, _, _, spawn, _ = files
    load(page, "open", fall, "fall-again.fwmr")
    expect(loc("#filename")).to_have_text("fall-again.fwmr")
    activate("jump")
    activate("prev")
    loc("#rule").select_option("set")
    expect(loc("#ticks")).to_have_value("11")
    expect(loc("#right")).to_have_attribute("aria-pressed", "true")
    activate("right")
    expect(loc("#hint")).to_contain_text("B · None")
    size = page.viewport_size
    for width in [size["width"], 741, 960, 961, 1040, 1041]:
        page.set_viewport_size({"width": width, "height": size["height"]})
        check_width(page)
        assert loc("#retry").evaluate("""button => {
            const form = button.closest(".retry")
            const space = form.getBoundingClientRect().right - button.getBoundingClientRect().right
            return space >= parseFloat(getComputedStyle(form).paddingRight)
        }""")
    page.set_viewport_size(size)
    activate("retry")
    expect(loc("#filename")).to_have_text("set-11.fwmr")
    expect(loc("#result")).to_have_text("Position X changes at boundary 12")
    expect(loc("#now")).to_have_text("11")
    expect(loc("#right")).to_have_attribute("aria-pressed", "false")
    check_saved(page, "B", waited, touch)
    for bad in ("-1", "", "0.1", "21", "4294967307"):
        loc("#ticks").fill(bad)
        activate("retry")
        expect(loc("#invalid")).to_be_visible()
        expect(loc("#ticks")).to_be_focused()
    check_saved(page, "B", waited, touch)
    loc("#ticks").fill("12")
    expect(loc("#press")).to_have_attribute("aria-pressed", "true")
    expect(loc("#right")).to_have_attribute("aria-pressed", "true")
    # Make the next worker receive an unreadable copy of A. The form is
    # valid and the request reaches the real worker and Blood verifier.
    page.evaluate("""() => {
        const send = Worker.prototype.postMessage
        Worker.prototype.postMessage = function(request) {
            Worker.prototype.postMessage = send
            send.call(this, {...request, original: request.original.slice(0, 4)})
        }
    }""")
    activate("retry")
    expect(loc("#error")).to_contain_text("Invalid movement recording.")
    expect(loc("#now")).to_have_text("11")
    check_saved(page, "B", waited, touch)
    activate("a")
    check_saved(page, "A", fall, touch)
    activate("b")
    # B can have a different future. Trim the original from the displayed pose.
    loc("#rule").select_option("truncate")
    expect(loc("#keys")).to_be_hidden()
    expect(loc("#ticks")).to_have_value("11")
    loc("#ticks").fill("19")
    activate("retry")
    expect(loc("#filename")).to_have_text("truncate-19.fwmr")
    expect(loc("#now")).to_have_text("19")
    expect(loc("#detail")).to_contain_text("A has 1 unpaired pose")
    check_saved(page, "B", trimmed, touch)
    check_width(page)
    activate("discard")
    check_saved(page, "A", fall, touch)
    load(page, "open", trimmed, "short.fwmr")
    expect(loc("#filename")).to_have_text("short.fwmr")
    loc("#cursor").press("End")
    loc("#rule").select_option("set")
    expect(loc("#hint")).to_contain_text("Append")
    activate("right")
    activate("retry")
    expect(loc("#detail")).to_contain_text("B has 1 unpaired pose")
    activate("next")
    expect(loc("#sceneNote")).to_have_text("A ended at boundary 19")
    check_saved(page, "B", fall, touch)
    loc("#rule").select_option("truncate")
    loc("#ticks").fill("0")
    activate("retry")
    expect(loc("#filename")).to_have_text("truncate-0.fwmr")
    check_saved(page, "B", spawn, touch)
    load(page, "open", spawn, "spawn.fwmr")
    expect(loc("#filename")).to_have_text("spawn.fwmr")
    loc("#rule").select_option("set")
    for key in ["right", "left", "press"]:
        activate(key)
    expect(loc("#hint")).to_contain_text("Left + Right + Jump")
    check_width(page)
    activate("retry")
    expect(loc("#filename")).to_have_text("set-0.fwmr")
    check_saved(page, "B", extended, touch)
    activate("discard")
    check_saved(page, "A", spawn, touch)


def full_recording(page, fall):
    # The entire 256 by 256 map is solid except for the spawn cell.
    data = bytearray(fall[:88])
    pack_into("<II", data, 8, 36 + 3 * 256 * 256, 36_000)
    pack_into("<II", data, 60, 256, 256)
    data += b"\x01\x00\x01" * (256 * 256)
    cell = 88 + 3 * (256 + 1)
    data[cell:cell + 3] = bytes(3)
    data += bytes(36_000)
    data += pack("<iiiiIIB", 8, 10, 0, 0, 0, 0, 5) * 36_001
    assert len(data) == 1_132_721
    load(page, "open", bytes(data), "full.fwmr")
    loc = page.locator
    expect(loc("#end")).to_have_text("36000", timeout=30_000)
    loc("#cursor").press("End")
    expect(loc("#now")).to_have_text("36000")
    loc("#rule").select_option("set")
    loc("#retry").click()
    expect(loc("#invalid")).to_contain_text("full")
    expect(loc("#b")).to_be_hidden()
    loc("#rule").select_option("buffer")
    loc("#retry").click()
    expect(loc("#detail")).to_contain_text("0 of 36001", timeout=30_000)
    expect(loc("#jumpResult")).to_have_text("Jump decisions match on 36000 shared ticks")
    loc("#discard").click()
    expect(loc("#now")).to_have_text("36000")
    check_saved(page, "A", data)


def from_lab(page, source, lab):
    page.goto(lab)
    loc = page.locator
    loc('[data-press="11"]').click()
    loc("#rules").click()
    loc("#buffer").click()
    loc("#inspect").click()
    recordings = []
    for side in ["A", "B"]:
        with page.expect_download() as event:
            loc("#save" + side).click()
        recordings.append(event.value.path().read_bytes())
    page.goto(source)
    expect(loc("main")).to_be_visible()
    load(page, "open", recordings[0], "ledge.fwmr")
    expect(loc("#filename")).to_have_text("ledge.fwmr")
    load(page, "compare", recordings[1], "trial.fwmr")
    expect(loc("#result")).to_have_text("Buffered press changes at boundary 12")
    expect(loc("#cause")).to_contain_text("uses a buffered press")
    loc("#rule").select_option("buffer")
    loc("#retry").click()
    expect(loc("#filename")).to_have_text("buffer-1.fwmr")
    check_saved(page, "B", recordings[1])
    loc("#a").click()
    check_saved(page, "A", recordings[0])


def main():
    if not __debug__:
        raise SystemExit("Motion checks need assertions. Run with python3 -E and without -O.")
    source = Path(sys.argv[1]).resolve().as_uri()
    native = Path(sys.argv[2]).resolve()
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        files = examples(Path(tmp), native)

        def moved(tick):
            name = f"moved-{tick}.fwmr"
            run([native, "--retime", "fall.fwmr", "12", str(tick), name], cwd=tmp,
                check=True, timeout=10, capture_output=True)
            return (Path(tmp) / name).read_bytes()

        early, late = moved(11), moved(13)
        (Path(tmp) / "spawn.fwmr").write_bytes(files[3])
        edits = []
        for args in [("--set", "fall.fwmr", "11", "0", "wait.fwmr"),
                     ("--truncate", "fall.fwmr", "19", "trim.fwmr"),
                     ("--set", "spawn.fwmr", "0", "7", "extend.fwmr")]:
            run([native, *args], cwd=tmp, check=True, timeout=10, capture_output=True)
            edits.append((Path(tmp) / args[-1]).read_bytes())
        drop = missed_on_drop()
        (Path(tmp) / "drop.fwmr").write_bytes(drop)
        run([native, "--retime", "drop.fwmr", "2", "3", "buffered.fwmr"], cwd=tmp,
            check=True, timeout=10, capture_output=True)
        buffered = (Path(tmp) / "buffered.fwmr").read_bytes()
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        for mobile, check in [(False, inspect), (True, touch_controls)]:
            errors = []
            page = browser.new_page(offline=True, has_touch=mobile, is_mobile=mobile)
            page.set_default_timeout(6000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
            page.goto(source)
            expect(page.locator("main")).to_be_visible()
            check(page, files)
            jump_changes(page, files[-1], mobile)
            move_press(page, files, early, late, mobile)
            choose_timing(page, drop, buffered, mobile)
            keep_focus(page, files[0], files[-1])
            change_input(page, files, *edits, mobile)
            if not mobile:
                collisions(page, files[0])
                full_recording(page, files[0])
                if len(sys.argv) > 3:
                    from_lab(page, source, Path(sys.argv[3]).resolve().as_uri())
            assert not errors, errors
            page.context.close()
        browser.close()
    print("Motion passed offline keyboard, touch, failure recovery and native recording checks.")


if __name__ == "__main__":
    main()
