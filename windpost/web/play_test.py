"""Run from the workspace root with target/windpost.html, Chrome and Playwright."""

from pathlib import Path
from tempfile import TemporaryDirectory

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
    return Path(event.value.path()).read_bytes()


def upload(page, data, kind="Keys", valid=True):
    page.locator("#open").click()
    with page.expect_file_chooser() as event:
        page.locator("#open" + kind).click()
    event.value.set_files({"name": "trial.fwtm" if kind == "Map" else "trial.keys",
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
    expect(page.locator("#interval")).to_have_text("Compared 0–60 · 14 differ · Last at 60")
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
    for w, h in [(320, 568), (360, 740), (390, 844), (540, 740), (768, 1024),
                 (971, 720), (1024, 768), (1280, 720), (1440, 900)]:
        page.set_viewport_size({"width": w, "height": h})
        fit(page)
    page.set_viewport_size({"width": 390, "height": 844})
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
    for opener, dialog in [("license", "notices"), ("help", "guide"), ("save", "exporter")]:
        page.locator("#" + opener).tap()
        box = page.locator("#" + dialog)
        expect(box).to_be_visible()
        assert box.evaluate("el => el.scrollWidth <= el.clientWidth")
        box.evaluate("el => el.scrollTop = el.scrollHeight")
        page.keyboard.press("Escape")
        expect(box).to_be_hidden()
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
        playback(load(browser, errors), tape)
        touch_and_layout(load(browser, errors, touch=True), tape)
        actual_time(load(browser, errors, manual=False))
        browser.close()
    assert not errors, errors
    print("Windpost offline editing, replay, recovery, keyboard and touch checks passed.")


if __name__ == "__main__":
    main()
