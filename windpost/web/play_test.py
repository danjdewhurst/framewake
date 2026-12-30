"""Run from the workspace root with target/windpost.html, Chrome and Playwright."""

from base64 import b64encode
import json
from pathlib import Path
from struct import iter_unpack, pack
from tempfile import TemporaryDirectory
from zlib import crc32

from playwright.sync_api import expect, sync_playwright

PAGE = Path("target/windpost.html").resolve()
FRAMES = """
let ns = 0, id = 0
const queue = new Map()
window.requestAnimationFrame = fn => { queue.set(++id, fn); return id }
window.cancelAnimationFrame = n => queue.delete(n)
window.elapse = amount => {
    ns += amount
    const pending = [...queue.values()]
    queue.clear()
    for (const fn of pending) fn(ns / 1e6)
}
"""


def load(browser, errors, touch=False, manual=True):
    context = browser.new_context(viewport={"width": 390 if touch else 1440, "height": 844 if touch else 900},
                                  offline=True, has_touch=touch, is_mobile=touch, accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(5000)
    if manual:
        page.add_init_script(FRAMES)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: errors.append(r.url) if r.url.startswith("http") else None)
    page.goto(PAGE.as_uri())
    expect(page.locator("main")).to_be_visible()
    return page


def advance(page, n):
    page.evaluate("""count => {
        elapse(0)
        while (count > 0) {
            const ticks = Math.min(count, 8)
            elapse(Math.ceil(ticks * 1e9 / 60))
            count -= ticks
        }
    }""", n)


def boundary(page, at):
    page.locator("#scrub").evaluate("""(el, n) => {
        el.value = n
        el.dispatchEvent(new Event("input"))
    }""", at)
    expect(page.locator("#tick")).to_have_text(str(at))


def save(page, button):
    page.locator("#save").click()
    with page.expect_download() as event:
        page.locator("#save" + button).click()
    if button == "Route":
        side = "trial" if page.locator("#trial").get_attribute("aria-pressed") == "true" else "original"
        assert event.value.suggested_filename == f"windpost-{side}.fwpr"
    return Path(event.value.path()).read_bytes()


def upload(page, data, kind="Keys", valid=True):
    page.locator("#open").click()
    with page.expect_file_chooser() as event:
        page.locator("#open" + kind).click()
    name = {"Map": "trial.fwtm", "Keys": "trial.keys", "Route": "trial.fwpr", "Both": "new.fwpr"}[kind]
    event.value.set_files({"name": name,
                           "mimeType": "application/octet-stream", "buffer": data})
    if not valid:
        expect(page.locator("#importError")).not_to_be_empty()
        page.keyboard.press("Escape")
    expect(page.locator("#importer")).to_be_hidden()


def point(page, x, y):
    box = page.locator("#screen").bounding_box()
    offset = int(page.locator("#pan").input_value())
    return (box["x"] + ((x + .5) * 16 - offset) * box["width"] / 432,
            box["y"] + (y + .5) * box["height"] / 15)


def fit(page, expanded=False):
    bad = page.evaluate("""expanded => {
        const root = document.documentElement
        const issues = []
        if (root.scrollWidth > innerWidth) issues.push("horizontal scroll")
        for (const el of document.querySelectorAll("button, canvas, input")) {
            if (!el.offsetWidth || el.closest("dialog")) continue
            const r = el.getBoundingClientRect()
            if (r.left < -1 || r.right > innerWidth + 1 || el.scrollWidth > el.clientWidth + 1 ||
                (expanded && (r.top < -1 || r.bottom > innerHeight + 1)))
                issues.push(el.id || el.textContent)
        }
        return issues
    }""", expanded)
    assert not bad, (page.viewport_size, bad)


def terrain(page):
    expect(page.locator("#tick")).to_have_text("46")
    expect(page.locator("#interval")).to_have_text("Compared 0–60 · 61 poses match")
    original = save(page, "Map")
    tape = save(page, "Keys")
    assert len(original) == 3636 and original[:4] == b"FWTM"
    assert len(tape) == 584 and tape[51:52] == b"6"
    page.mouse.click(*point(page, 9, 10))
    expect(page.locator("#bEnd")).to_have_text("583")
    expect(page.locator("#diff")).to_have_text("First difference · Position Y at 47")
    expect(page.locator("#interval")).to_have_text(
        "Compared 0–60 · 14 differ · Last at 60 · Unknown for boundaries 61–583")
    fixed = bytearray(original)
    pos = 36 + 3 * (80 * 10 + 9)
    fixed[pos:pos + 3] = b"\1\0\1"
    assert save(page, "Map") == fixed and save(page, "Keys") == tape
    page.locator("#diff").click()
    expect(page.locator("#tick")).to_have_text("47")
    expect(page.locator("#ghost")).to_have_attribute("aria-pressed", "true")
    boundary(page, 58)
    expect(page.locator("#position")).to_have_text("X 167 Y 104")
    paired = save(page, "Image")
    assert paired.startswith(b"\x89PNG")
    page.keyboard.press("g")
    plain = save(page, "Image")
    assert paired != plain
    page.locator("#original").click()
    expect(page.locator("#position")).to_have_text("X 167 Y 224")
    assert save(page, "Map") == original
    expect(page.locator("#take")).to_be_disabled()
    page.mouse.click(*point(page, 9, 10))
    assert save(page, "Map") == original
    page.locator("#trial").click()
    page.keyboard.press("Control+z")
    expect(page.locator("#bEnd")).to_have_text("60")

    # Drag across the courier's start. Protected cells reject
    # the entire gesture. A cancelled stroke also keeps redo available.
    page.mouse.move(*point(page, 2, 9))
    page.mouse.down()
    page.mouse.move(*point(page, 5, 9))
    page.mouse.up()
    expect(page.locator("#notice")).to_contain_text("No change")
    page.mouse.move(*point(page, 1, 1))
    page.mouse.down()
    page.mouse.move(*point(page, 14, 1))
    page.keyboard.press("Escape")
    page.mouse.up()
    assert save(page, "Map") == original
    page.keyboard.press("Control+Shift+z")
    assert save(page, "Map") == fixed
    page.keyboard.press("4")
    page.mouse.move(*point(page, 1, 1))
    page.mouse.down()
    page.mouse.move(*point(page, 12, 1))
    page.mouse.up()
    painted = save(page, "Map")
    assert painted[36 + 3 * 81:36 + 3 * 93] == b"\4\0\1" * 12
    page.locator("#undo").click()
    assert save(page, "Map") == fixed

    # Scroll to the final island and paint a cell with the camera away from zero.
    page.locator("#pan").focus()
    page.keyboard.press("End")
    expect(page.locator("#pan")).to_have_value("848")
    page.mouse.click(*point(page, 78, 5))
    assert save(page, "Map")[36 + (5 * 80 + 78) * 3] == 4
    page.locator("#undo").click()
    page.locator("#follow").click()
    page.keyboard.press("i")
    page.keyboard.press("h")
    assert save(page, "Image") != plain
    page.keyboard.press("i")
    page.keyboard.press("h")
    assert save(page, "Image") == plain
    page.locator("#screen").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("5")
    expect(page.locator("#cellNote")).to_contain_text("Cell (10, 8)")
    page.keyboard.press("Enter")
    marked = bytearray(fixed)
    marked[36 + 3 * (8 * 80 + 10)] = 5
    page.keyboard.press("Control+z")
    expect(page.locator("#cellNote")).to_contain_text("Cell (10, 8)")
    page.keyboard.press("Enter")
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+y")
    expect(page.locator("#cellNote")).to_have_text("Cell (10, 8) · Stamp")
    assert save(page, "Map") == marked
    page.locator("#undo").click()
    assert save(page, "Map") == fixed
    page.locator("#undo").click()
    page.locator("#screen").focus()
    page.keyboard.press(".")
    page.keyboard.down("Enter")
    page.keyboard.down("Enter")
    page.keyboard.up("Enter")
    expect(page.locator("#redo")).to_be_enabled()
    assert save(page, "Map") == original
    return original, bytes(fixed), tape


def recordings(page, original, fixed, tape):
    for data in [b"8", b"3\n3", b"2" * 1801, b"0" * 1803]:
        upload(page, data, valid=False)
    for data in [original[:-1], original + b"1", b"\0" * len(original)]:
        upload(page, data, "Map", valid=False)
    assert save(page, "Map") == original and save(page, "Keys") == tape
    expect(page.locator("#redo")).to_be_enabled()
    # Simulate a file that finishes reading after its dialog is dismissed.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function() {
            File.prototype.arrayBuffer = read
            return new Promise(resolve => { window.finishRead = () => resolve(read.call(this)) })
        }
    }""")
    page.locator("#open").click()
    with page.expect_file_chooser() as chooser:
        page.locator("#openKeys").click()
    chooser.value.set_files({"name": "stale.keys", "mimeType": "text/plain", "buffer": b"123"})
    page.keyboard.press("Escape")
    page.evaluate("finishRead()")
    assert save(page, "Keys") == tape
    page.locator("#keysTab").click()
    page.locator("#hint").click()
    expect(page.locator("#diff")).to_contain_text("Position Y at 50")
    expect(page.locator("#bEnd")).to_have_text("583")
    early = tape[:49] + b"622" + tape[52:]
    assert save(page, "Keys") == early and save(page, "Map") == original
    # A no-op import must keep the previous distinct recording.
    upload(page, early)
    page.locator("#previousKeys").click()
    assert save(page, "Keys") == tape
    boundary(page, 49)
    page.locator("[data-bit='4']").click()
    boundary(page, 51)
    page.locator("[data-bit='4']").click()
    assert save(page, "Keys") == early
    upload(page, fixed, "Map")
    assert save(page, "Map") == fixed and save(page, "Keys") == early
    page.locator("#undo").click()
    assert save(page, "Map") == original and save(page, "Keys") == early
    page.locator("#redo").click()
    boundary(page, 150)
    page.evaluate("document.body.dataset.doNotSave = 'foreign-content'")
    page.evaluate("document.getElementById('code').textContent += '\\n// foreign-content'")
    project = save(page, "Page")
    assert b"foreign-content" not in project
    with TemporaryDirectory() as tmp:
        saved = Path(tmp) / "my-route.html"
        saved.write_bytes(project)
        page.goto(saved.as_uri())
        expect(page.locator("#tick")).to_have_text("150")
        assert save(page, "Map") == fixed and save(page, "Keys") == early
        assert save(page, "Page") == project
        page.locator("#original").click()
        expect(page.locator("#tick")).to_have_text("60")
        assert save(page, "Map") == original and save(page, "Keys") == tape
        page.locator("#trial").click()
        page.locator("#undo").click()
        expect(page.locator("#undo")).to_be_disabled()
        assert save(page, "Map") == original and save(page, "Keys") == early
        page.locator("#keysTab").click()
        page.locator("#resetKeys").click()
        assert save(page, "Keys") == tape
    upload(page, b"")
    expect(page.locator("#play")).to_be_disabled()
    assert save(page, "Keys") == b"\n"
    upload(page, b"0" * 1800 + b"\r\n")
    page.locator("#bEnd").click()
    expect(page.locator("#tick")).to_have_text("1800")
    expect(page.locator("#take")).to_be_disabled()
    assert save(page, "Keys") == b"0" * 1800 + b"\n"
    for seed in ["-1", "18446744073709551616", "7.5", ""]:
        page.locator("#newMap").click()
        page.locator("#seed").fill(seed)
        page.locator("#generate").click()
        expect(page.locator("#seedError")).not_to_be_empty()
        page.keyboard.press("Escape")
        expect(page.locator("#tick")).to_have_text("1800")
    page.locator("#newMap").click()
    page.locator("#seed").fill("18446744073709551615")
    page.keyboard.press("Enter")
    expect(page.locator("#create")).to_be_hidden()
    expect(page.locator("#seedName")).to_have_text("Seed 18446744073709551615")
    assert save(page, "Map") != original and save(page, "Keys") == tape
    expect(page.locator("#undo")).to_be_disabled()
    page.context.close()


def pending_rule(page, touch=False):
    # On blur the new grace value turns Replay delivery into Set grace to 5.
    # A click that started on Replay must not silently reverse that edit.
    hint = page.locator("#hint")
    expect(hint).to_have_text("Replay delivery")
    grace = page.locator("#rule-grace")
    grace.fill("3")
    if touch:
        hint.tap()
    else:
        hint.click()
    expect(grace).to_have_value("3")
    expect(hint).to_have_text("Set grace to 5")
    hint.press("Enter")
    expect(grace).to_have_value("5")

    boundary(page, 100)
    grace.fill("3")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    expect(grace).to_have_value("3")
    expect(page.locator("#bEnd")).to_have_text("583")
    jump = page.locator("#nextPress")
    expect(jump).to_have_text("Jump press · 131")
    if touch:
        jump.tap()
    else:
        jump.click()
    # The shorter trial now ends at 60. Do not jump to the new destination.
    expect(page.locator("#tick")).to_have_text("60")
    expect(jump).to_have_text("Jump press · 51")
    hint.press("Enter")
    expect(page.locator("#tick")).to_have_text("51")


def jump_events(page, tape):
    timeline = page.locator("#jumpTimeline")
    expect(timeline).to_be_hidden()
    route = save(page, "Route")
    # Record the same failed jump from the ledge. A kept take ends at
    # the fall. Restore the full tape so the repair can play past it.
    page.locator("#take").click()
    page.keyboard.down("d")
    advance(page, 5)
    page.keyboard.press("Space")
    advance(page, 9)
    page.keyboard.up("d")
    expect(page.locator("#tick")).to_have_text("60")
    expect(page.locator("#outcome")).to_contain_text("Fell")
    page.locator("#keep").click()
    assert save(page, "Keys") == tape[:60] + b"\n"
    page.locator("#nextPress").click()
    expect(page.locator("#resolution")).to_have_text("Press expired Tick 55")
    page.locator("#keysTab").click()
    page.locator("#previousKeys").click()
    assert save(page, "Route") == route
    boundary(page, 46)
    page.locator("#nextPress").click()
    expect(page.locator("#selectedPress")).to_have_text("Trial press Tick 51")
    selected = page.locator(".readout, #inspection").all_text_contents()
    for name, tick in [("Walked off", 46), ("First unsupported", 50), ("Press expired", 55)]:
        button = timeline.get_by_role("button", name=f"{name} Tick {tick}")
        button.press("Enter")
        expect(page.locator("#tick")).to_have_text(str(tick))
        expect(page.locator("#scrub")).to_be_focused()
        expect(timeline).to_be_hidden()
        page.locator("#nextPress").press("Enter")

    page.locator("#rulesTab").click()
    grace = page.locator("#rule-grace")
    grace.fill("121")
    grace.press("Enter")
    expect(grace).to_have_value("3")
    expect(page.locator("#resolution")).to_have_text("Press expired Tick 55")
    assert save(page, "Route") == route
    # A blur changes the expiry on the same button. Never follow the new target.
    page.locator("#rule-buffer").fill("3")
    page.locator("#resolution").click()
    expect(page.locator("#tick")).to_have_text("51")
    expect(page.locator("#resolution")).to_have_text("Press expired Tick 54")
    page.locator("#resetRules").click()
    page.locator("#hint").click()
    expect(page.locator("#landing")).to_have_text("Landed Boundary 69")
    expect(page.locator("#unsupported")).to_be_hidden()
    expect(page.locator("#resolution")).to_be_hidden()
    page.locator("#diff").click()
    expect(page.locator("#tick")).to_have_text("47")
    page.locator("#nextPress").click()
    page.keyboard.press("Tab")
    expect(page.locator("#walkOff")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.locator("#landing")).to_be_focused()
    page.keyboard.press("Space")
    expect(page.locator("#tick")).to_have_text("69")
    expect(page.locator("#contacts")).to_contain_text("Ground")
    page.locator("#original").click()
    expect(page.locator("#tick")).to_have_text("60")
    expect(timeline).to_be_hidden()
    page.locator("#nextPress").click()
    expect(page.locator("#selectedPress")).to_have_text("Original press Tick 51")
    expect(page.locator("#resolution")).to_have_text("Press expired Tick 55")
    page.locator("#trial").click()
    page.locator("#take").click()
    expect(timeline).to_be_hidden()
    page.locator("#discard").click()
    expect(page.locator("#landing")).to_have_text("Landed Boundary 69")
    page.locator("#resetRules").click()
    assert save(page, "Route") == route
    expect(page.locator("#tick")).to_have_text("51")
    assert page.locator(".readout, #inspection").all_text_contents() == selected
    page.locator("#play").click()
    advance(page, 9)
    expect(page.locator("#tick")).to_have_text("60")
    expect(page.locator("#outcome")).to_contain_text("Fell")
    boundary(page, 51)
    upload(page, tape[:51])
    expect(timeline).to_be_hidden()
    expect(page.locator("#nextPress")).to_be_hidden()
    expect(page.locator("#interval")).to_have_text("Compared 0–51 · 52 poses match · Unknown for boundaries 52–60")
    upload(page, tape[:52])
    expect(page.locator("#jumpNote")).to_have_text("Pending · Result and landing unknown")
    expect(page.locator("#resolution")).to_be_hidden()
    page.locator("#rulesTab").click()
    grace.fill("5")
    grace.press("Enter")
    expect(page.locator("#jumpNote")).to_have_text("Landing unknown")
    expect(page.locator("#landing")).to_be_hidden()

    speed = page.locator("#rule-jump_speed")
    speed.fill("1")
    speed.press("Enter")
    upload(page, b"404000")
    boundary(page, 2)
    expect(page.locator("#landing")).to_have_text("Landed Boundary 6")
    timeline.get_by_role("button", name="Buffered launch Tick 3").click()
    expect(page.locator("#decision")).to_contain_text("Jumped from buffer")
    upload(page, b"404400")
    boundary(page, 2)
    expect(page.locator("#landing")).to_be_hidden()
    timeline.get_by_role("button", name="Press replaced Tick 3").click()
    expect(page.locator("#selectedPress")).to_have_text("Trial press Tick 3")
    expect(page.locator("#landing")).to_have_text("Landed Boundary 6")
    page.context.close()


def reduce_jump(page, tape):
    control, note = page.locator("#reduceJump"), page.locator("#reductionNote")
    original = save(page, "Route")
    page.locator("#keysTab").click()
    expect(control).to_be_hidden()
    boundary(page, 51)
    expect(control).to_be_visible()
    page.locator("#original").click()
    expect(control).to_be_hidden()
    page.locator("#trial").click()
    fit(page)

    # Control completion order without relying on how fast a CPU replays.
    page.evaluate("""() => {
        window.realWorker = Worker
        window.Worker = class {
            postMessage() { window.job = this }
            terminate() { this.closed = true }
        }
    }""")
    control.click()
    expect(control).to_have_text("Cancel search")
    control.click()
    expect(note).to_contain_text("cancelled")
    assert page.evaluate("job.closed")
    control.click()
    page.evaluate("job.onerror()")
    expect(note).to_contain_text("Both runs are intact")
    control.click()
    boundary(page, 50)
    assert page.evaluate("job.closed")
    boundary(page, 51)
    page.evaluate("""() => {
        job.onmessage({data: {result: {initial: 56, remaining: 1}, inputs: new Uint8Array([48])}})
        window.Worker = realWorker
    }""")
    assert save(page, "Route") == original
    expect(page.locator("#previousKeys")).to_be_disabled()

    # The real worker must run in a local, offline, re-exported page too.
    with TemporaryDirectory() as folder:
        saved = Path(folder) / "offline.html"
        saved.write_bytes(save(page, "Page"))
        page.goto(saved.as_uri())
        page.locator("#keysTab").click()
        control.press("Enter")
        expect(note).to_contain_text("Cleared 8 of 56 active inputs through tick 55")
        expect(page.locator("#tick")).to_have_text("51")
        expect(page.locator("#resolution")).to_have_text("Press expired Tick 55")
        reduced = save(page, "Route")
        expected = tape[:47] + b"0000" + tape[51:52] + b"0000" + tape[56:]
        assert save(page, "Keys") == expected
        assert reduced != original and reduced[:-583] == original[:-583]
        control.click()
        expect(note).to_contain_text("No inputs cleared")
        page.locator("#previousKeys").click()
        assert save(page, "Route") == original
        page.locator("#previousKeys").click()
        assert save(page, "Route") == reduced
        page.locator("#original").click()
        assert save(page, "Route") == original
    page.context.close()


def movement(page, original, fixed, tape):
    def field(name, value):
        control = page.locator("#rule-" + name)
        control.fill(str(value))
        control.press("Enter")

    fall = b"FWPR" + bytes([1, 2, 1, 9, 3, 4]) + (len(tape)-1).to_bytes(2, "little") + original + tape[:-1]
    grace = fall[:8] + b"\x05" + fall[9:]
    assert save(page, "Route") == fall
    expect(page.locator("#decision")).to_have_text("Walked off the platform · 3 ticks of grace")
    page.locator("#nextPress").click()
    expect(page.locator("#tick")).to_have_text("51")
    expect(page.locator("#decision")).to_have_text("No ground or grace · No jump")
    expect(page.locator("#destination")).to_have_text("Boundary 52 · X 155 · Y 167 · Buffered for 4 ticks")
    expect(page.locator("#nextPress")).to_be_hidden()
    page.locator("#rulesTab").click()
    expect(page.locator("#previousRules")).to_be_disabled()
    expect(page.locator("#hint")).to_have_text("Set grace to 5")
    page.locator("#hint").click()
    expect(page.locator("#diff")).to_have_text("First difference · Grace at 47")
    expect(page.locator("#decision")).to_have_text("1 tick of grace · Jumped on press")
    expect(page.locator("#destination")).to_have_text("Boundary 52 · X 155 · Y 152")
    assert save(page, "Route") == grace
    pending_rule(page)
    page.locator("#nextPress").click()
    expect(page.locator("#tick")).to_have_text("131")
    page.locator("#bEnd").click()
    expect(page.locator("#stepTitle")).to_have_text("Final boundary 583")
    expect(page.locator("#decision")).to_have_text("No next tick.")
    page.locator("#nextPress").click()
    expect(page.locator("#tick")).to_have_text("51")
    page.locator("#original").click()
    expect(page.locator("#rule-grace")).to_be_disabled()
    expect(page.locator("#rule-grace")).to_have_value("3")
    expect(page.locator("#resetRules")).to_be_disabled()
    assert save(page, "Route") == fall
    page.locator("#aEnd").click()
    expect(page.locator("#decision")).to_have_text("Remaining inputs were not played.")
    page.locator("#trial").click()
    page.locator("#previousRules").click()
    assert save(page, "Route") == fall
    page.locator("#previousRules").click()
    assert save(page, "Route") == grace
    page.locator("#resetRules").click()
    assert save(page, "Route") == fall

    for name, value in [("speed", 0), ("gravity", 17), ("jump_speed", 33), ("grace", 121),
                        ("grace", -1), ("buffer", "0.25"), ("buffer", "")]:
        field(name, value)
        expect(page.locator("#rulesNote")).to_contain_text("whole number")
    assert save(page, "Route") == fall
    # Digits in the numeric editor must not select brushes or start a take.
    speed = page.locator("#rule-speed")
    speed.select_text()
    speed.press_sequentially("15")
    speed.press("Escape")
    expect(speed).to_have_value("2")
    expect(page.locator("#rules")).to_be_visible()
    for name, value in [("speed", 16), ("gravity", 16), ("jump_speed", 32), ("grace", 0), ("buffer", 120)]:
        field(name, value)
    expect(page.get_by_role("button", name="Increase jump speed")).to_be_disabled()
    expect(page.get_by_role("button", name="Decrease jump grace")).to_be_disabled()
    assert save(page, "Route")[5:10] == bytes([16, 16, 32, 0, 120])
    page.locator("#resetRules").click()
    boundary(page, 51)
    page.locator("#play").click()
    expect(page.locator("#stepTitle")).to_have_text("Pause to inspect a tick.")
    expect(speed).to_be_disabled()
    advance(page, 1)
    page.locator("#play").click()
    expect(page.locator("#stepTitle")).to_contain_text("Tick 52")
    page.locator("#take").click()
    expect(page.locator("#inspection")).to_be_hidden()
    expect(speed).to_be_disabled()
    page.locator("#discard").click()
    expect(page.locator("#stepTitle")).to_contain_text("Tick 52")

    # Importing all three parts must keep terrain undo independent.
    altered = grace[:12] + fixed + tape[:-2] + b"1"
    upload(page, altered, "Route")
    assert save(page, "Route") == altered
    page.locator("#undo").click()
    page.locator("#keysTab").click()
    page.locator("#previousKeys").click()
    page.locator("#rulesTab").click()
    page.locator("#previousRules").click()
    assert save(page, "Route") == fall
    for kind in ("Both", "Route"):
        for data in (fall[:-1] + b"8", fall[:-1], fall + bytes(1800)):
            upload(page, data, kind, valid=False)
        expect(page.locator("#redo")).to_be_enabled()
        assert save(page, "Route") == fall
    upload(page, grace, "Both")
    expect(page.locator("#seedName")).to_have_text("Imported")
    expect(page.locator("#tick")).to_have_text("0")
    expect(page.locator("#redo")).to_be_disabled()
    assert save(page, "Route") == grace
    upload(page, fall, "Route")
    expect(page.locator("#aEnd")).to_have_text("583")
    expect(page.locator("#bEnd")).to_have_text("60")
    page.locator("#original").click()
    boundary(page, 131)
    project = save(page, "Page")
    with TemporaryDirectory() as tmp:
        saved = Path(tmp) / "two-routes.html"
        saved.write_bytes(project)
        page.goto(saved.as_uri())
        expect(page.locator("#tick")).to_have_text("131")
        assert save(page, "Page") == project
        assert save(page, "Route") == grace
        page.locator("#trial").click()
        assert save(page, "Route") == fall
        # Saved payloads from the map-and-keys format imply default rules.
        old = {"seed": "42", "side": 1, "tick": 51}
        for side in ("a", "b"):
            old[side + "Map"] = b64encode(original).decode()
            old[side + "Keys"] = b64encode(tape[:-1]).decode()
        source = PAGE.read_text()
        placeholder = 'id="project">null</script>'
        assert source.count(placeholder) == 1
        saved = Path(tmp) / "previous.html"
        saved.write_text(source.replace(placeholder, 'id="project">' + json.dumps(old) + '</script>'))
        page.goto(saved.as_uri())
        expect(page.locator("#tick")).to_have_text("51")
        assert save(page, "Route") == fall
    page.context.close()


def playback(page, tape):
    page.locator("#audio").click()
    expect(page.locator("#audio")).to_have_attribute("aria-label", "Turn sound off")
    page.keyboard.press("Space")
    advance(page, 14)
    expect(page.locator("#outcome")).to_contain_text("Fell")
    expect(page.locator("#take")).to_be_disabled()
    page.locator("#hint").click()
    page.locator("#restart").click()
    page.locator("#play").click()
    page.evaluate("elapse(0); elapse(1000000000)")
    expect(page.locator("#tick")).to_have_text("8")
    page.keyboard.press("p")
    page.evaluate("elapse(30000000000)")
    page.keyboard.press("p")
    page.evaluate("elapse(0)")
    expect(page.locator("#tick")).to_have_text("16")
    page.evaluate("for (let i = 0; i < 6; ++i) elapse(0)")
    expect(page.locator("#tick")).to_have_text("60")
    advance(page, 523)
    expect(page.locator("#outcome")).to_have_text("Letter delivered! · 6/6 stamps")
    expect(page.locator("#tick")).to_have_text("583")
    page.locator("#audio").click()
    page.locator("#undo").click()
    expect(page.locator("#tick")).to_have_text("60")
    page.keyboard.press(",")
    expect(page.locator("#tick")).to_have_text("59")
    page.keyboard.press(".")
    expect(page.locator("#tick")).to_have_text("60")
    boundary(page, 49)
    page.keyboard.press("t")
    for action in ["save", "open", "newMap", "original", "scrub", "undo", "redo", "pan"]:
        expect(page.locator("#" + action)).to_be_disabled()
    advance(page, 1)
    expect(page.locator("#tick")).to_have_text("49")
    page.keyboard.down("d")
    page.keyboard.press("Space")
    advance(page, 1)
    expect(page.locator("#motion")).to_have_text("Jump")
    page.keyboard.down("ArrowRight")
    page.keyboard.up("d")
    advance(page, 2)
    page.evaluate("dispatchEvent(new Event('blur')); elapse(60000000000)")
    expect(page.locator("#tick")).to_have_text("52")
    page.keyboard.up("ArrowRight")
    page.keyboard.press("w")
    advance(page, 4)
    expect(page.locator("#tick")).to_have_text("52")
    page.keyboard.press("p")
    advance(page, 1)
    page.keyboard.press("p")
    page.keyboard.down("a")
    advance(page, 4)
    page.keyboard.up("a")
    expect(page.locator("#tick")).to_have_text("53")
    page.keyboard.press("p")
    advance(page, 1)
    page.locator("#keep").click()
    assert save(page, "Keys") == tape[:49] + b"62200\n"
    page.locator("#keysTab").click()
    page.locator("#previousKeys").click()
    assert save(page, "Keys") == tape
    boundary(page, 49)
    page.locator("#take").click()
    page.keyboard.down("a")
    advance(page, 8)
    page.keyboard.up("a")
    page.keyboard.press("Escape")
    expect(page.locator("#tick")).to_have_text("49")
    assert save(page, "Keys") == tape
    page.locator("#take").click()
    page.keyboard.down("d")
    advance(page, 16)
    page.keyboard.up("d")
    expect(page.locator("#tick")).to_have_text("60")
    page.locator("#discard").click()
    assert save(page, "Keys") == tape
    page.context.close()


def touch_and_layout(page, tape):
    page.set_viewport_size({"width": 320, "height": 568})
    page.locator("#nextPress").tap()
    expect(page.locator("#jumpTimeline")).to_be_in_viewport(ratio=1)
    for w, h in [(320, 568), (360, 740), (390, 844), (540, 740), (768, 1024),
                 (971, 720), (1024, 768), (1280, 720), (1440, 900)]:
        page.set_viewport_size({"width": w, "height": h})
        fit(page)
        page.locator("#keysTab").tap()
        expect(page.locator("#reduceJump")).to_be_visible()
        fit(page)
        page.locator("#rulesTab").tap()
        fit(page)
        page.locator("#tilesTab").tap()
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator("#unsupported").tap()
    expect(page.locator("#tick")).to_have_text("50")
    page.locator("#nextPress").tap()
    page.locator("#rulesTab").tap()
    page.get_by_role("button", name="Increase jump grace").tap()
    page.get_by_role("button", name="Increase jump grace").tap()
    expect(page.locator("#bEnd")).to_have_text("583")
    expect(page.locator("#decision")).to_contain_text("Jumped on press")
    page.locator("#landing").tap()
    expect(page.locator("#tick")).to_have_text("69")
    expect(page.locator("#scrub")).to_be_in_viewport()
    pending_rule(page, touch=True)
    page.locator("#resetRules").tap()
    page.locator("#tilesTab").tap()
    boundary(page, 46)
    page.evaluate("window.scrollTo(0,0)")
    box = page.locator("#pan").bounding_box()
    page.touchscreen.tap(box["x"] + box["width"] / 4, box["y"] + 10)
    assert abs(int(page.locator("#pan").input_value()) - 104) <= 3
    page.locator("#follow").tap()
    page.touchscreen.tap(*point(page, 9, 10))
    expect(page.locator("#bEnd")).to_have_text("583")
    page.locator("#diff").tap()
    expect(page.locator("#tick")).to_have_text("47")
    page.locator("#expand").tap()
    page.locator("#take").tap()
    for w, h in [(568, 320), (667, 375), (740, 360), (844, 390), (390, 844), (320, 568)]:
        page.set_viewport_size({"width": w, "height": h})
        fit(page, expanded=True)
    page.set_viewport_size({"width": 740, "height": 360})
    cdp = page.context.new_cdp_session(page)

    def press(which):
        rect = page.locator(f"[data-key='{which}']").bounding_box()
        return {"x": rect["x"] + rect["width"] / 2, "y": rect["y"] + rect["height"] / 2, "id": which}

    def send(event, points):
        cdp.send("Input.dispatchTouchEvent", {"type": event, "touchPoints": points})

    right, jump = press(2), press(4)
    send("touchStart", [right])
    advance(page, 2)
    send("touchStart", [right, jump])
    advance(page, 3)
    send("touchEnd", [])
    advance(page, 1)
    page.locator("#keep").tap()
    page.locator("#expand").tap()
    page.set_viewport_size({"width": 390, "height": 844})
    assert save(page, "Keys") == tape[:49] + b"6220\n"
    for opener, dialog in [("license", "notices"), ("help", "guide"), ("save", "exporter"), ("open", "importer")]:
        page.locator("#" + opener).tap()
        box = page.locator("#" + dialog)
        expect(box).to_be_visible()
        assert box.evaluate("el => el.scrollWidth <= el.clientWidth")
        box.evaluate("el => el.scrollTop = el.scrollHeight")
        page.keyboard.press("Escape")
        expect(box).to_be_hidden()
    page.context.close()


def art_editor(page):
    def button(name):
        return page.locator("#" + name)

    def editor():
        button("open").click()
        button("openAssets").click()
        expect(button("day")).to_be_enabled()

    def read(name):
        with page.expect_download() as event:
            button(name).click()
        return Path(event.value.path()).read_bytes()

    def put(name, data, kind):
        with page.expect_file_chooser() as event:
            button(name).click()
        event.value.set_files({"name": "trial." + kind, "mimeType": "application/octet-stream",
                               "buffer": data})

    # Cache the original sounds before editing. Record the actual buffers
    # handed to Web Audio for preview and for the last tick of the fall.
    page.evaluate("""() => {
        const ids = [...document.querySelectorAll("[id]")].map(node => node.id)
        if (new Set(ids).size !== ids.length) throw Error("Duplicate ID")
        const start = AudioBufferSourceNode.prototype.start
        AudioBufferSourceNode.prototype.start = function(...args) {
            window.played = Array.from(this.buffer.getChannelData(0), n => n * 32768)
            return start.apply(this, args)
        }
    }""")
    button("audio").click()
    expect(button("audio")).to_have_attribute("aria-label", "Turn sound off")
    day = save(page, "Assets")
    button("hint").click()
    fixed = save(page, "Route")
    button("original").click()
    boundary(page, 55)
    original = save(page, "Route")
    first = save(page, "Image")
    editor()
    expect(button("day")).to_have_attribute("aria-pressed", "true")
    expect(button("applyArt")).to_be_disabled()
    sheet = read("getSheet")
    jump = read("getClip")
    # A device can fail before a buffer source starts. Stopping such a
    # source would raise InvalidStateError on the next edit.
    page.evaluate("""() => {
        const proto = AudioBufferSourceNode.prototype, start = proto.start
        proto.start = function() {
            proto.start = start
            throw new DOMException("Preview failed", "InvalidStateError")
        }
    }""")
    button("hearClip").click()
    expect(button("artStatus")).to_contain_text("Sound preview unavailable")
    button("dusk").click()
    expect(button("artStatus")).to_contain_text("Dusk")
    tinted = read("getSheet")
    assert tinted != sheet
    page.keyboard.press("Escape")
    assert save(page, "Image") == first and save(page, "Assets") == day

    editor()
    put("loadSheet", tinted, "png")
    expect(button("artStatus")).to_contain_text("Loaded the courier")
    button("clip").select_option(label="Fall")
    put("loadClip", jump, "wav")
    expect(button("artStatus")).to_contain_text("Loaded the fall")
    assert read("getClip") == jump and read("getSheet") == tinted
    for name, data, kind, hint in [
            ("loadSheet", jump, "png", "240 × 24"),
            ("loadClip", jump[:-1], "wav", "48 kHz"),
            ("loadPack", day[:-1], "wpap", "intact")]:
        put(name, data, kind)
        expect(button("artStatus")).to_contain_text(hint)
    assert read("getClip") == jump and read("getSheet") == tinted

    samples = [n for n, in iter_unpack("<h", jump[44:])]
    page.evaluate("window.played = null")
    button("hearClip").click()
    page.wait_for_function("window.played !== null", polling=20)
    assert page.evaluate("played") == samples
    button("applyArt").click()
    expect(button("tick")).to_have_text("55")
    expect(button("original")).to_have_attribute("aria-pressed", "true")
    assert save(page, "Image") != first and save(page, "Route") == original
    mixed = save(page, "Assets")
    assert mixed != day
    page.evaluate("window.played = null")
    button("play").click()
    advance(page, 5)
    assert page.evaluate("played") == samples
    button("trial").click()
    assert save(page, "Route") == fixed
    button("undo").click()
    assert save(page, "Route") == original and save(page, "Assets") == mixed
    button("redo").click()
    assert save(page, "Route") == fixed
    editor()
    button("day").click()
    button("applyArt").click()
    assert save(page, "Assets") == day

    # A read that finishes after Cancel cannot reach a reopened preview.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function() {
            File.prototype.arrayBuffer = read
            return new Promise(resolve => {
                window.finishRead = async () => {
                    resolve(await read.call(this))
                    // Yield to the awaiting import handler before the next assertion.
                    await Promise.resolve()
                }
            })
        }
    }""")
    editor()
    put("loadPack", mixed, "wpap")
    page.wait_for_function("!!window.finishRead", polling=20)
    button("cancelArt").click()
    editor()
    page.evaluate("finishRead()")
    expect(button("applyArt")).to_be_disabled()
    assert read("getSheet") == sheet
    put("loadPack", mixed, "wpap")
    expect(button("applyArt")).to_be_enabled()
    button("applyArt").click()
    assert save(page, "Assets") == mixed
    page.context.close()


def art_touch(page):
    for width, height in [(320, 568), (390, 844), (844, 390)]:
        page.set_viewport_size({"width": width, "height": height})
        page.locator("#open").tap()
        page.locator("#openAssets").tap()
        art = page.locator("#art")
        expect(art).to_be_visible()
        page.locator("#dusk").tap()
        assert art.evaluate("el => el.scrollWidth <= el.clientWidth")
        page.locator("#hearClip").tap()
        page.locator("#cancelArt").tap()
        expect(art).to_be_hidden()
    page.context.close()


def custom_workshop(page):
    # A flat violet sheet and five maximum-sized effects. Exercise the real
    # browser download and reopen path without requiring a native build.
    header = pack("<4sIII5I", b"WPAP", 1, 240, 24, *(24960,) * 5)
    payload = header + bytes([152, 33, 211, 255]) * (240 * 24) + pack("<5h", 1, 2, 3, 4, 5) * 24960
    encoded = b64encode(payload + pack("<I", crc32(payload))).decode()
    sheet = json.dumps(encoded)
    day = save(page, "Image")
    route = save(page, "Route")
    page.locator("#open").click()
    page.locator("#openAssets").click()
    with page.expect_file_chooser() as event:
        page.locator("#loadPack").click()
    event.value.set_files({"name": "max.wpap", "mimeType": "application/octet-stream",
                           "buffer": payload + pack("<I", crc32(payload))})
    page.locator("#applyArt").click()
    with TemporaryDirectory() as tmp:
        expect(page.locator("#tick")).to_have_text("46")
        frame = save(page, "Image")
        assert frame != day
        saved = Path(tmp) / "saved.html"
        saved.write_bytes(save(page, "Page"))
        page.goto(saved.as_uri())
        expect(page.locator("#tick")).to_have_text("46")
        assert page.locator("#assets").text_content() == sheet
        assert save(page, "Image") == frame and save(page, "Route") == route
    page.context.close()


def actual_time(page):
    page.locator("#play").click()
    expect(page.locator("#tick")).to_have_text("60")
    expect(page.locator("#outcome")).to_contain_text("Fell")
    page.context.close()


def main():
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="chrome", chromium_sandbox=True)
        page = load(browser, errors)
        original, fixed, tape = terrain(page)
        recordings(page, original, fixed, tape)
        jump_events(load(browser, errors), tape)
        reduce_jump(load(browser, errors), tape)
        movement(load(browser, errors), original, fixed, tape)
        playback(load(browser, errors), tape)
        touch_and_layout(load(browser, errors, touch=True), tape)
        art_editor(load(browser, errors))
        art_touch(load(browser, errors, touch=True))
        custom_workshop(load(browser, errors))
        actual_time(load(browser, errors, manual=False))
        browser.close()
    assert not errors, errors
    print("Windpost offline editing, replay, recovery, keyboard and touch checks passed.")


if __name__ == "__main__":
    main()
