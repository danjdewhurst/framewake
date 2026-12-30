"""Run after building firefly.html and its Wasm. Requires Node, Playwright and Chrome."""

import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


# Drive the browser host through animation timestamps, without exposing any
# internal game operations. One timestamp may be due several ticks.
FRAMES = """
let ns = 0, serial = 0
const callbacks = new Map()
window.requestAnimationFrame = fn => { callbacks.set(++serial, fn); return serial }
window.cancelAnimationFrame = id => callbacks.delete(id)
window.elapse = amount => {
    ns += amount
    const frame = [...callbacks.values()]
    callbacks.clear()
    for (const fn of frame) fn(ns / 1e6)
}
"""


def load(browser, errors, width=1280, height=720, touch=False, controlled=True):
    context = browser.new_context(viewport={"width": width, "height": height},
                                  offline=True, has_touch=touch, is_mobile=touch,
                                  reduced_motion="reduce", accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(5000)
    if controlled:
        page.add_init_script(FRAMES)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: errors.append(req.url) if req.url.startswith("http") else None)
    page.goto(Path("target/firefly.html").resolve().as_uri())
    expect(page.locator("#primary")).to_have_text("Play")
    return page


def fit(page):
    bad = page.evaluate("""() => {
        const root = document.documentElement
        const issues = []
        if (root.scrollWidth > innerWidth || root.scrollHeight > innerHeight + 1) issues.push("scroll")
        for (const el of document.querySelectorAll("button,canvas,input,select")) {
            if (!el.offsetWidth) continue
            const r = el.getBoundingClientRect()
            if (r.x < 0 || r.y < 0 || r.right > innerWidth || r.bottom > innerHeight + 1 ||
                !el.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2)) ||
                el.scrollWidth > el.clientWidth + 1) issues.push(el.id)
        }
        return issues
    }""")
    assert not bad, (page.viewport_size, bad)


def resize(page):
    for width, height in [(320, 568), (390, 844), (568, 320), (740, 360), (844, 390),
                          (540, 720), (1024, 768), (1440, 900), (1280, 720)]:
        page.set_viewport_size({"width": width, "height": height})
        fit(page)


def upload(page, data):
    page.locator("#file").set_input_files(
        {"name": "local.json", "mimeType": "application/json", "buffer": data})


def save(page):
    with page.expect_download() as event:
        page.locator("#save").click()
    path = Path(event.value.path())
    return json.loads(path.read_bytes())["inputs"]


def ticks(page, count):
    page.evaluate("""n => {
        elapse(0)
        while (n > 0) {
            const step = Math.min(6, n)
            elapse(Math.ceil(step * 1e9 / 60))
            n -= step
        }
    }""", count)


def retry(page):
    resize(page)
    upload(page, b"\xff")
    expect(page.locator("#message")).to_contain_text("Invalid")
    page.locator("#audio").click()
    expect(page.locator("#audio")).to_have_attribute("aria-pressed", "true")
    page.locator("#primary").click()
    resize(page)
    ticks(page, 144)
    expect(page.locator("#time")).to_have_text("Tick 144 / 144")
    expect(page.locator("#status")).to_contain_text("lost")
    resize(page)
    assert save(page) == "." * 144

    page.keyboard.press("h")
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#boxes")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#time")).to_have_text("Tick 143 / 144")
    page.keyboard.press("ArrowRight")
    expect(page.locator("#status")).to_contain_text("lost")
    page.keyboard.press("h")
    page.keyboard.press("z")
    for _ in range(6):
        page.keyboard.press("ArrowRight")
    expect(page.locator("#time")).to_have_text("Tick 90 / 144")
    page.keyboard.press("p")
    page.keyboard.down("w")
    ticks(page, 20)
    page.keyboard.up("w")
    ticks(page, 10)
    page.keyboard.press("p")
    resize(page)
    trial = "." * 90 + "U" * 20 + "." * 10
    assert save(page) == trial
    page.locator("#swap").click()
    expect(page.locator("#time")).to_have_text("Tick 90 / 144")
    assert save(page) == "." * 144
    page.keyboard.press("p")
    expect(page.locator("#warning")).to_contain_text("replace the rest of this flight")
    page.locator("#cancel").click()
    assert save(page) == "." * 144
    page.keyboard.press("x")
    expect(page.locator("#time")).to_have_text("Tick 120 / 120")

    # Keep both recordings across a cancelled replacement and a failed one.
    page.keyboard.press("r")
    page.keyboard.press("Escape")
    upload(page, b'{"firefly":1,"inputs":"U?"}')
    page.locator("#replace").click()
    expect(page.locator("#message")).to_contain_text("Invalid")
    for data in (b" " * 65537, b'{"firefly":1,"inputs":""}'.ljust(65537)):
        upload(page, data)
        expect(page.locator("#message")).to_contain_text("65,536")
        expect(page.locator("#message")).not_to_contain_text("Invalid Firefly comparison")
    assert save(page) == trial
    page.locator("#swap").click()
    assert save(page) == "." * 144
    resize(page)
    page.locator("#cursor").focus()
    page.keyboard.press("Home")
    page.keyboard.press("ArrowRight")
    expect(page.locator("#time")).to_have_text("Tick 1 / 144")
    page.locator("#watch").click()
    page.keyboard.down("ArrowUp")
    ticks(page, 143)
    page.keyboard.up("ArrowUp")
    expect(page.locator("#time")).to_have_text("Tick 144 / 144")
    assert save(page) == "." * 144
    page.locator("#primary").click()
    page.locator("#primary").click()
    page.locator("#replace").click()
    page.keyboard.press("s")
    ticks(page, 1)
    assert save(page) == "." * 84 + "D"
    page.locator("#swap").click()
    assert save(page) == trial
    upload(page, b'{"firefly":1,"inputs":".UDB"}')
    page.locator("#replace").click()
    expect(page.locator("#swap")).to_be_hidden()
    assert save(page) == ".UDB"
    page.locator("#again").click()
    page.locator("#replace").click()
    page.keyboard.press("ArrowUp")
    ticks(page, 2)
    page.keyboard.down("ArrowDown")
    ticks(page, 1)
    page.evaluate("dispatchEvent(new Event('blur'))")
    page.keyboard.up("ArrowDown")
    page.evaluate("elapse(60000000000)")
    expect(page.locator("#time")).to_have_text("Tick 3 / 3")
    page.keyboard.press("p")
    ticks(page, 2)
    assert save(page) == "U.D.."
    page.context.close()


def short_replay(page):
    upload(page, b'{"firefly":1,"inputs":"U"}')
    expect(page.locator("#time")).to_have_text("Tick 1 / 1")
    page.locator("#watch").click()
    page.evaluate("elapse(0); elapse(1000000000)")
    expect(page.locator("#time")).to_have_text("Tick 1 / 1")
    page.locator("#primary").click()
    page.evaluate("elapse(0)")
    assert save(page) == "U"

    # The same debt is still owed when pausing and continuing a live run.
    page.locator("#primary").click()
    page.evaluate("elapse(0); elapse(1000000000)")
    page.keyboard.press("p")
    expect(page.locator("#time")).to_have_text("Tick 9 / 9")
    page.keyboard.press("p")
    page.evaluate("elapse(0)")
    assert save(page) == "U" + "." * 16

    # Switching who supplies the controls must not spend time accrued by
    # the other mode. Pausing and resuming the same replay keeps its debt.
    upload(page, b'{"firefly":1,"inputs":"UUUUUUUUUUUUUUUUU"}')
    page.locator("#replace").click()
    page.locator("#watch").click()
    page.evaluate("elapse(0); elapse(1000000000)")
    page.keyboard.press("p")
    expect(page.locator("#time")).to_have_text("Tick 8 / 17")
    page.locator("#watch").click()
    page.evaluate("elapse(0)")
    page.keyboard.press("p")
    expect(page.locator("#time")).to_have_text("Tick 16 / 17")
    page.locator("#primary").click()
    page.evaluate("elapse(0)")
    assert save(page) == "U" * 17
    expect(page.locator("#time")).to_have_text("Tick 16 / 17")
    page.context.close()


def demo(page):
    page.locator("#watch").click()
    ticks(page, 1200)
    expect(page.locator("#status")).to_contain_text("won")
    expect(page.locator("#status")).to_contain_text("12 lights")
    inputs = save(page)
    assert len(inputs) == 1200 and inputs[90:110] == "U" * 20
    page.context.close()


def touch(page):
    page.locator("#help").tap()
    page.keyboard.press("p")
    expect(page.locator("#guide")).to_be_visible()
    page.locator("#closeGuide").tap()
    page.locator("#primary").tap()
    fit(page)
    session = page.context.new_cdp_session(page)

    def point(name, index):
        rect = page.locator("#" + name).bounding_box()
        return {"x": rect["x"] + rect["width"]/2, "y": rect["y"] + rect["height"]/2, "id": index}

    session.send("Input.dispatchTouchEvent", {"type": "touchStart",
                                             "touchPoints": [point("climb", 1), point("dive", 2)]})
    expect(page.locator(".held")).to_have_count(2)
    ticks(page, 2)
    session.send("Input.dispatchTouchEvent", {"type": "touchCancel", "touchPoints": []})
    expect(page.locator(".held")).to_have_count(0)
    ticks(page, 2)
    page.locator("#climb").tap()
    ticks(page, 2)
    page.locator("#primary").tap()
    assert save(page) == "BB..U."
    fit(page)
    page.context.close()


def inspect_flight(page):
    press = page.keyboard.press
    box = page.locator
    press("e")
    expect(box("#eventHelp")).to_contain_text("Auto-pause")
    expect(box("#prevEvent")).to_be_disabled()
    expect(box("#nextEvent")).to_be_disabled()
    box("#stopOnHit").click()
    box("#primary").click()
    expect(box("#events")).to_have_attribute("aria-expanded", "false")
    ticks(page, 54)
    page.evaluate("elapse(75000000)")
    expect(box("#time")).to_have_text("Tick 55 / 55")
    expect(box("#stepNumber")).to_have_text("Tick 54 → 55")
    expect(box("#sequence li")).to_have_text(["Contact · light 1", "Pickup"])
    expect(box("#facts")).to_contain_text("Removed at (75, 102)")
    expect(box("#projection")).to_have_text("Projected (73, 102)")
    expect(box("#sweep")).to_be_visible()
    # Right at the live end must not lose the remaining 3.5 ticks.
    press("ArrowRight")
    press("p")
    page.evaluate("elapse(0); elapse(8333333)")
    press("p")
    expect(box("#time")).to_have_text("Tick 58 / 58")
    press("p")
    page.evaluate("elapse(0); elapse(1)")
    press("p")
    expect(box("#time")).to_have_text("Tick 59 / 59")
    press("p")
    ticks(page, 90)
    expect(box("#time")).to_have_text("Tick 144 / 144")
    expect(box("#sequence li")).to_have_text(["Contact · thorn 4", "Loss"])
    expect(box("#facts")).to_contain_text("(74, 100) → (72, 100)")
    expect(box("#projection")).to_have_text("Projected end")
    expect(box("#outcome")).to_have_text("Thorn hit")
    # A different filter cannot change the selected step or recording.
    box("#filter").select_option("thorn")
    box("#prevEvent").click()
    expect(box("#eventNotice")).to_contain_text("No earlier match")
    expect(box("#time")).to_have_text("Tick 144 / 144")
    box("#filter").select_option("any")
    box("#filter").focus()
    press("End")
    expect(box("#filter")).to_have_value("win")
    press("Home")
    expect(box("#filter")).to_have_value("any")
    press("[")
    expect(box("#filter")).to_be_focused()
    expect(box("#outcome")).to_have_text("Light caught")
    expect(box("#time")).to_have_text("Tick 55 / 144")
    press("]")
    expect(box("#time")).to_have_text("Tick 144 / 144")
    press("[")
    press("e")
    expect(box("#events")).to_be_focused()
    expect(box("#inspector")).to_be_hidden()
    press("e")
    press("ArrowLeft")
    expect(box("#stepNumber")).to_have_text("Tick 53 → 54")
    expect(box("#sweep")).to_be_hidden()
    expect(box("#sequence")).to_be_hidden()
    press("ArrowRight")
    expect(box("#outcome")).to_have_text("Light caught")
    press("Escape")
    expect(box("#events")).to_be_focused()
    assert save(page) == "." * 144

    # Follow recorded inputs and pause again at a terminal match.
    box("#watch").click()
    ticks(page, 100)
    expect(box("#outcome")).to_have_text("Thorn hit")
    box("#watch").click()
    ticks(page, 54)
    page.evaluate("elapse(75000000)")
    box("#watch").click()
    page.evaluate("elapse(0)")
    press("e")
    expect(box("#time")).to_have_text("Tick 58 / 144")
    box("#prevEvent").click()
    press("p")
    press("w")
    ticks(page, 2)
    press("e")
    expect(box("#time")).to_have_text("Tick 57 / 57")
    assert save(page) == "." * 55 + "U."
    press("x")
    expect(box("#time")).to_have_text("Tick 55 / 144")
    expect(box("#outcome")).to_have_text("Light caught")
    box("#nextEvent").click()
    expect(box("#outcome")).to_have_text("Thorn hit")
    press("x")
    expect(box("#time")).to_have_text("Tick 57 / 57")
    expect(box("#outcome")).to_have_text("Free flight")
    expect(box("#sweep")).to_be_hidden()
    assert save(page) == "." * 55 + "U."
    press("x")
    assert save(page) == "." * 144
    box("#help").click()
    press("[")
    expect(box("#time")).to_have_text("Tick 144 / 144")
    box("#closeGuide").click()
    upload(page, b'{"firefly":1,"inputs":"?"}')
    box("#replace").click()
    expect(box("#message")).to_contain_text("Invalid")
    expect(box("#outcome")).to_have_text("Thorn hit")
    press("x")
    assert save(page) == "." * 55 + "U."
    # A browser missing roundRect must still show a valid replacement.
    page.evaluate("delete CanvasRenderingContext2D.prototype.roundRect")
    upload(page, json.dumps({"firefly": 1, "inputs": "." * 144}).encode())
    box("#replace").click()
    expect(box("#message")).to_be_hidden()
    expect(box("#outcome")).to_have_text("Thorn hit")
    expect(box("#facts")).to_contain_text("(74, 100) → (72, 100)")
    expect(box("#sweep")).to_be_visible()
    assert save(page) == "." * 144
    upload(page, b'{"firefly":1,"inputs":"B"}')
    box("#replace").click()
    expect(box("#facts")).to_contain_text("Up + Down")
    expect(box("#stepNumber")).to_have_text("Tick 0 → 1")
    press("ArrowLeft")
    expect(box("#eventHelp")).to_contain_text("At the start")
    box("#nextEvent").click()
    expect(box("#eventNotice")).to_contain_text("No later match")
    expect(box("#time")).to_have_text("Tick 0 / 1")
    page.context.close()


def event_layout(page):
    page.locator("#events").tap()
    page.locator("#stopOnHit").tap()
    page.locator("#primary").tap()
    ticks(page, 54)
    page.keyboard.down("w")
    ticks(page, 6)
    expect(page.locator("#outcome")).to_have_text("Light caught")
    page.locator("#primary").tap()
    ticks(page, 100)
    page.keyboard.up("w")
    assert save(page) == "." * 54 + "U" + "." * 89
    page.keyboard.press("Escape")
    page.set_viewport_size({"width": 320, "height": 568})
    page.evaluate("scrollTo(0, 0)")
    page.keyboard.press("[")
    expect(page.locator("#outcome")).to_have_text("Light caught")
    expect(page.locator("#eventDetails")).to_be_in_viewport(ratio=1)
    page.keyboard.press("]")
    expect(page.locator("#outcome")).to_have_text("Thorn hit")
    expect(page.locator("#eventDetails")).to_be_in_viewport(ratio=1)
    for width, height in [(320, 568), (390, 844), (540, 720), (480, 320), (568, 320), (740, 360),
                          (844, 390), (768, 1024), (1024, 768), (1280, 720), (1440, 900)]:
        page.set_viewport_size({"width": width, "height": height})
        page.locator("#prevEvent").tap()
        expect(page.locator("#outcome")).to_have_text("Light caught")
        assert page.locator(".event-readout").evaluate("el => el.scrollHeight <= el.clientHeight + 1")
        page.locator("#nextEvent").tap()
        expect(page.locator("#outcome")).to_have_text("Thorn hit")
        # A narrow portrait can scroll from the game to the report.
        if (width, height) in [(320, 568), (540, 720)]:
            page.locator("#facts").scroll_into_view_if_needed()
            expect(page.locator("#facts")).to_be_in_viewport(ratio=1)
            page.locator("#events").scroll_into_view_if_needed()
            expect(page.locator("#events")).to_be_in_viewport(ratio=1)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        else:
            fit(page)
    page.locator("#stopOnHit").tap()
    page.locator("#watch").tap()
    ticks(page, 144)
    expect(page.locator("#time")).to_have_text("Tick 144 / 144")
    expect(page.locator("#events")).to_have_attribute("aria-expanded", "false")
    page.context.close()


def event_rates(page):
    page.locator("#events").click()
    page.locator("#filter").select_option("win")
    page.locator("#stopOnHit").click()
    reference = None
    for hz in (15, 30, 60, 144):
        page.locator("#watch").click()
        page.evaluate("""hz => {
            elapse(0)
            for (let i = 1; i <= 20*hz; ++i)
                elapse(Math.round(i*1e9/hz) - Math.round((i-1)*1e9/hz))
        }""", hz)
        expect(page.locator("#time")).to_have_text("Tick 1200 / 1200")
        expect(page.locator("#outcome")).to_have_text("Daybreak")
        expect(page.locator("#stepNumber")).to_have_text("Tick 1199 → 1200")
        expect(page.locator("#sequence li")).to_have_text(["Win"])
        expect(page.locator("#sweep")).to_be_hidden()
        expect(page.locator("#facts")).to_contain_text("12 / 12")
        inputs = save(page)
        if reference is None:
            assert len(inputs) == 1200
            reference = inputs
        assert inputs == reference
    page.context.close()


def compare_rules(page, native=None):
    # Reuse checked example reports, including the real launcher output
    # when provided. No mock viewer or test interface in the game.
    examples = json.loads(subprocess.check_output(
        ["node", Path(__file__).with_name("evidence_test.mjs"), "--examples"], timeout=60))
    data = Path(native).read_bytes() if native else json.dumps(examples["assist"]).encode()
    assert json.loads(data) == examples["assist"]
    box, press = page.locator, page.keyboard.press
    dialog = box("#comparison")

    # Keep a future, a branch, event settings and the exact paused frame.
    upload(page, b'{"firefly":1,"inputs":".UDB"}')
    expect(box("#time")).to_have_text("Tick 4 / 4")
    press("ArrowLeft")
    press("p")
    ticks(page, 2)
    press("p")
    press("x")
    press("e")
    box("#filter").select_option("loss")
    box("#stopOnHit").click()
    before = box("#sky").evaluate("c => c.toDataURL()")
    expect(box("#time")).to_have_text("Tick 3 / 4")
    # A slow file read must not let game shortcuts or a second selection
    # race the comparison. Release the actual file bytes when ready.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function () {
            File.prototype.arrayBuffer = read
            return new Promise(resolve => window.finishRead = () => resolve(read.call(this)))
        }
    }""")
    upload(page, data)
    expect(box("main")).to_have_js_property("inert", True)
    press("x")
    press("r")
    upload(page, b'{"firefly":1,"inputs":"UU"}')
    expect(box("#confirm")).to_be_hidden()
    page.evaluate("finishRead()")
    expect(dialog).to_be_visible()
    expect(box("#confirm")).to_be_hidden()
    expect(box("#pairCursor")).to_have_value("138")
    expect(box("#firstChange")).to_contain_text("after.position.y")
    expect(box("#pairStep")).to_have_text("Tick 137 → 138")
    expect(box("#pairInput")).to_have_text("Input · None")
    expect(box("#baseline b")).to_have_text("Y 104 → 104")
    expect(box("#candidate b")).to_have_text("Y 104 → 102")
    expect(box("#prevChange")).to_be_disabled()
    frames = box(".pair canvas").evaluate_all("cs => cs.map(c => c.toDataURL())")
    assert frames[0] != frames[1]
    for key in ("p", "r", "x", "e", "h", "z", "ArrowUp"):
        press(key)
    ticks(page, 12)
    expect(dialog).to_be_visible()
    expect(box("#pairCursor")).to_have_value("138")
    press("ArrowLeft")
    expect(box("#pairMatch")).to_have_text("Match")
    assert len(set(box(".pair canvas").evaluate_all("cs => cs.map(c => c.toDataURL())"))) == 1
    press("]")
    press("]")
    expect(box("#pairMatch")).to_have_text("Change 2 of 7")
    box("#prevChange").focus()
    press("Enter")
    expect(box("#pairCursor")).to_be_focused()
    assert box(".pair canvas").evaluate_all("cs => cs.map(c => c.toDataURL())") == frames
    press("]")
    expect(box("#pairCursor")).to_have_value("139")
    box("#boundaries button").last.tap()
    press("ArrowLeft")
    box("#nextChange").focus()
    press("Enter")
    expect(box("#pairCursor")).to_be_focused()
    press("[")
    expect(box("#pairCursor")).to_have_value("143")
    press("ArrowRight")
    expect(box("#baseline p")).to_have_text("Contact · thorn 4 → Loss")
    expect(box("#candidate p")).to_have_text("Free flight")
    expect(box("#pairNext")).to_be_disabled()
    expect(box("#nextChange")).to_be_disabled()
    for w, h in [(320, 568), (390, 844), (568, 320), (740, 360), (820, 1180), (1280, 720)]:
        page.set_viewport_size({"width": w, "height": h})
        assert dialog.evaluate("""d => d.scrollWidth === d.clientWidth && d.scrollHeight <= d.clientHeight + 1 &&
            [...d.querySelectorAll("button,canvas,input")].every(b => {
                const r = b.getBoundingClientRect()
                return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight &&
                    b.scrollWidth <= b.clientWidth + 1
            })"""), (w, h)
    box("#zoomPair").tap()
    assert box("#candidate canvas").evaluate("c => [c.width, c.height]") == [384, 216]
    box("#pairCursor").focus()
    press("Home")
    expect(box("#pairStep")).to_have_text("Boundary 0")
    press("ArrowRight")
    expect(box("#pairStep")).to_have_text("Tick 0 → 1")
    press("End")
    expect(box("#pairCursor")).to_have_value("144")
    press("Escape")
    expect(dialog).to_be_hidden()
    expect(box("#inspector")).to_be_visible()
    expect(box("#filter")).to_have_value("loss")
    expect(box("#stopOnHit")).to_have_attribute("aria-pressed", "true")
    assert box("#sky").evaluate("c => c.toDataURL()") == before

    # Neither a damaged file nor a second comparison may touch either slot.
    examples["assist"]["baseline"][-1]["events"][0]["target"]["index"] += 1
    damaged = json.dumps(examples["assist"]).encode()
    assert 65536 < len(damaged) <= 8 * 1024 * 1024
    upload(page, damaged)
    expect(box("#message")).to_contain_text("Invalid Firefly comparison")
    expect(box("#message")).not_to_contain_text("65,536")
    expect(dialog).to_be_hidden()
    upload(page, b" " * (8 * 1024 * 1024 + 1))
    expect(box("#message")).to_contain_text("8 MiB")
    upload(page, json.dumps(examples["unchanged"]).encode())
    expect(box("#firstChange")).to_contain_text("No change")
    expect(box("#pairCursor")).to_have_value("3")
    expect(box("#nextChange")).to_be_disabled()
    box("#closePair").tap()
    upload(page, json.dumps(examples["shorter"]).encode())
    expect(box("#pairCursor")).to_have_value("91")
    page.set_viewport_size({"width": 568, "height": 320})
    assert box("#boundaries button").evaluate_all("""buttons =>
        buttons.length === 4 && buttons.every(b => b.scrollWidth <= b.clientWidth + 1)""")
    box("#boundaries button").last.tap()
    expect(box("#noTrial")).to_have_text("Trial ended at 144")
    expect(box("#candidate canvas")).to_be_hidden()
    expect(box("#pairMatch")).to_have_text("Unmatched")
    expect(box("#pairExtent")).to_contain_text("1056 unmatched")
    expect(box("#baseline p")).to_have_text("Win")
    press("[")
    expect(box("#pairCursor")).to_have_value("144")
    expect(box("#candidate canvas")).to_be_visible()
    expect(box("#noTrial")).to_be_hidden()
    box("#closePair").tap()
    expect(box("#time")).to_have_text("Tick 3 / 4")
    assert save(page) == ".UDB"
    press("x")
    assert save(page) == ".UD.."
    page.context.close()


def realtime(page):
    page.locator("#primary").click()
    expect(page.locator("#primary")).to_have_text("Rewind", timeout=9000)
    assert save(page) == "." * 144
    page.context.close()


if __name__ == "__main__":
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        compare_rules(load(browser, errors, 390, 844, touch=True), sys.argv[1] if len(sys.argv) > 1 else None)
        inspect_flight(load(browser, errors))
        event_layout(load(browser, errors, 390, 844, touch=True))
        event_rates(load(browser, errors))
        short_replay(load(browser, errors))
        retry(load(browser, errors))
        demo(load(browser, errors))
        touch(load(browser, errors, 390, 844, touch=True))
        realtime(load(browser, errors, controlled=False))
        assert not errors, errors
        print("Offline flights, rule comparisons, events, branching, file recovery, controls, touch and layout passed in Chrome", browser.version)
        browser.close()
