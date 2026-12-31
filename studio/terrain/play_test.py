"""Open the packaged terrain page offline. Optional argument saves synthetic guide images."""

import json
import re
from pathlib import Path
import struct
import subprocess
import sys
import time
import zlib

from playwright.sync_api import expect, sync_playwright

PAGE = Path("target/terrain.html").resolve().as_uri()


def native(cmd, level=b""):
    args = [cmd] if isinstance(cmd, str) else cmd
    return subprocess.run(["target/terrainctl", *args], input=level, check=True,
                          capture_output=True, timeout=10).stdout


def capture(page, name):
    if len(sys.argv) > 1:
        page.mouse.move(0, 0)
        page.screenshot(path=Path(sys.argv[1]) / f"studio-terrain-{name}-after.png")


def save(page, selector="#save"):
    with page.expect_download() as event:
        page.click(selector)
    return event.value.path().read_bytes()


def layout(page, touch=False):
    issues = page.evaluate("""touch => {
        const width = document.documentElement.clientWidth
        const root = document.querySelector("dialog[open]") || document.body
        const issues = []
        if (document.documentElement.scrollWidth > width) issues.push("body")
        for (const n of root.querySelectorAll("main, header, section, div, button, form, label, h2, aside")) {
            if (!n.clientWidth || n.id === "anchor" || n.id === "viewport") continue
            const rect = n.getBoundingClientRect()
            if (n.scrollWidth > n.clientWidth+2 && n.id !== "title") issues.push([n.id,n.className,"overflow"])
            if (touch && n.tagName === "BUTTON" && (rect.width < 43.9 || rect.height < 43.9))
                issues.push([n.id,n.title,rect.width,rect.height])
        }
        return issues
    }""", touch)
    assert not issues, issues


def point(page, x, y):
    box = page.locator("#scene").bounding_box()
    return box["x"] + (x+.5)*box["width"]/24, box["y"] + (y+.5)*box["height"]/12


def stroke(page, start, end):
    page.mouse.move(*point(page, *start))
    page.mouse.down()
    page.mouse.move(*point(page, *end), steps=2)
    page.mouse.up()


def canvas(page):
    return page.locator("#scene").evaluate("node => node.toDataURL()")


def count(page, layer=1):
    return int(page.locator(f"#layer{layer} span").text_content())


def open_page(browser, width, height, errors, touch=False):
    context = browser.new_context(offline=True, viewport={"width": width, "height": height},
                                  has_touch=touch, is_mobile=touch, accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(6000)
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
    page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
    page.goto(PAGE)
    expect(page.locator("#tiles button")).to_have_count(20)
    layout(page, touch)
    return page


def brushes(page):
    loc = page.locator
    key = page.keyboard.press
    initial = canvas(page)
    n = count(page)
    stroke(page, (0, 0), (23, 0))
    assert count(page) == n + 24 and canvas(page) != initial
    key("Control+z")
    assert count(page) == n and canvas(page) == initial
    expect(loc("#dirty")).to_be_hidden()
    # Pointer cancellation, blur and a release outside the map must keep redo.
    for cancel in ["escape", "blur", "outside"]:
        page.mouse.move(*point(page, 0, 1))
        page.mouse.down()
        page.mouse.move(*point(page, 17, 1))
        assert canvas(page) != initial
        if cancel == "escape":
            key("Escape")
        elif cancel == "blur":
            page.evaluate("window.dispatchEvent(new Event('blur'))")
        else:
            page.mouse.move(0, 0)
        page.mouse.up()
        assert canvas(page) == initial
        expect(loc("#redo")).to_be_enabled()
    key("Control+Shift+z")
    key("e")
    stroke(page, (23, 0), (0, 0))
    assert canvas(page) == initial
    page.click("#layer0 .pickLayer")
    front = count(page, 0)
    page.click("#tiles [data-id='21']")
    key("f")
    page.mouse.click(*point(page, 0, 0))
    assert count(page, 0) > 150 and count(page) == n
    key("Control+z")
    assert count(page, 0) == front
    page.click("#layer0 .icon")
    page.mouse.click(*point(page, 0, 0))
    expect(loc("#message")).to_contain_text("hidden layer")
    assert count(page, 0) == front
    page.click("#layer0 .pickLayer")
    page.click("#layer1 .pickLayer")
    key("i")
    page.mouse.click(*point(page, 6, 7))
    expect(loc("#spriteName")).to_have_text("Footbridge")
    page.mouse.move(*point(page, 2, 1))
    key("b")
    key("ArrowRight")
    key("Enter")
    assert count(page) == n+1
    key("Delete")
    assert count(page) == n
    key("s")
    page.mouse.click(*point(page, 2, 9))
    expect(loc("#pose")).to_contain_text("Blocked")
    key("p")
    expect(loc("#message")).to_contain_text("Move the start")
    expect(loc("#play")).to_have_text("Play")
    key("Control+z")
    assert canvas(page) == initial
    key("g")
    expect(loc("#lines")).to_be_visible()
    key("g")
    # A zoomed canvas extends behind other controls. Never draw on a
    # hidden part when releasing a pointer beyond the viewport.
    key("b")
    page.mouse.move(*point(page, 4, 3))
    page.click("#zoom")
    view = loc("#viewport").bounding_box()
    scene = loc("#scene").bounding_box()
    end = view["x"] + view["width"] + 20
    assert end < scene["x"] + scene["width"]
    y = view["y"] + 0.15 * view["height"]
    page.mouse.move(view["x"] + 18, y)
    page.mouse.down()
    page.mouse.move(end, y, steps=3)
    page.mouse.up()
    assert canvas(page) == initial
    page.click("#zoom")


def replay(page):
    key = page.keyboard.press
    loc = page.locator
    key("c")
    expect(loc("#legend")).to_be_visible()
    page.click("#next")
    loc("#timeline").focus()
    for _ in range(5):
        key("ArrowRight")
    expect(loc("#tick")).to_have_text("6 / 161")
    expect(loc("#pose")).to_have_text("31, 130 · Grounded")
    page.click("#next")
    expect(loc("#pose")).to_have_text("33, 130 · Grounded")
    page.click("#previous")
    expect(loc("#tick")).to_have_text("6 / 161")
    loc("#timeline").evaluate("n => {n.value = 48; n.dispatchEvent(new Event('input'))}")
    expect(loc("#pose")).to_have_text("115, 98 · Grounded")
    capture(page, "contacts")
    key("Escape")
    key("c")
    key("r")
    expect(loc("#tick")).to_have_text("161 / 161", timeout=12000)
    expect(loc("#pose")).to_have_text("341, 114 · Grounded")
    expect(loc("#play")).to_be_disabled()
    page.click("#stop")
    original = save(page)
    assert original == native("example")
    # Follow the guide. Applying an untouched one-way shape is a no-op.
    page.click("#tiles [data-id='17']")
    page.click("#editSprite")
    page.click("#apply")
    expect(loc("#undo")).to_be_disabled()
    assert save(page) == original
    page.click("#editSprite")
    loc("#kind").select_option("Solid")
    page.click("#apply")
    changed = save(page)
    source = native("trace", original).splitlines()
    rows = native("trace", changed).splitlines()
    assert next(i for i, pair in enumerate(zip(source, rows)) if pair[0] != pair[1]) == 37
    assert json.loads(rows[37])["ceiling"]
    loc("#timeline").evaluate("n => {n.value = 48; n.dispatchEvent(new Event('input'))}")
    expect(loc("#pose")).to_have_text("115, 130 · Grounded")
    page.click("#stop")
    page.click("#undo")
    assert save(page) == original
    upload(page, original)
    expect(loc("#title")).to_have_text("pass")
    loc("#timeline").evaluate("n => {n.value = 48; n.dispatchEvent(new Event('input'))}")
    expect(loc("#pose")).to_have_text("115, 98 · Grounded")
    page.click("#stop")
    page.click("#new")
    page.click("#example")
    page.click("#play")
    page.keyboard.down("ArrowRight")
    expect(loc("#tick")).to_have_text(re.compile(r"^([5-9]|[1-9][0-9]+) / 600$"))
    key("Space")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    page.keyboard.up("ArrowRight")
    expect(loc("#play")).to_have_text("Resume")
    before = loc("#pose").text_content().split(",")[0]
    page.click("#next")
    assert loc("#pose").text_content().split(",")[0] == before
    expect(loc("#undo")).to_be_disabled()
    expect(loc("#layer2 .pickLayer")).to_be_disabled()
    page.click("#keep")
    recording = save(page)
    played = [json.loads(line) for line in native("trace", recording).splitlines()]
    assert played[-1]["tick"] < 161 and any(s["input"] == 2 for s in played)
    assert played[-1]["input"] == 0
    key("Control+z")
    assert save(page) == original


def sheet_png():
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = bytearray()
    for y in range(32):
        rows.append(0)
        for x in range(32):
            rows += bytes((55+x*6, 76+y*4, 192, 255))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", 32, 32, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def upload(page, data):
    page.locator("#file").set_input_files({"name": "pass.fwterrain", "mimeType": "application/octet-stream",
                                           "buffer": data})


def atlas(page):
    loc = page.locator
    original = canvas(page)
    page.click("#tiles [data-id='1']")
    page.click("#openAtlas")
    expect(loc("#sheetPng")).to_have_text("Set PNG")
    meadow = save(page, "#sheetPng")
    assert meadow == native(["sheet", "1"], native("example"))
    page.click("#addSheet")
    loc("#sheetFile").set_input_files({"name": "set-1-16x16.png", "mimeType": "image/png", "buffer": meadow})
    loc("#auto").check()
    expect(loc("#cuts canvas")).to_have_count(16)
    assert loc("#cuts span").all_text_contents() == [str(i) for i in range(16)]
    layout(page)
    capture(page, "slice")
    loc("#auto").uncheck()
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    assert canvas(page) == original
    page.click("#tiles [data-id='19']")
    page.click("#openAtlas")
    layout(page)
    capture(page, "atlas")
    expect(loc("#sheetPng")).to_have_text("Sprite PNG")
    assert save(page, "#sheetPng") == native(["sheet", "19"], native("example"))
    loc("#width").fill("53")
    page.click("#pack")
    expect(loc("#atlasSize")).to_contain_text("53 ×")
    assert canvas(page) == original
    meta = save(page, "#json")
    png = save(page, "#png")
    page.keyboard.press("Escape")
    data = save(page)
    assert meta == native("manifest", data) and png == native("atlas", data)
    assert json.loads(meta)["width"] == 53
    page.click("#editSprite")
    box = loc("#sprite").bounding_box()

    def at(x, y):
        return box["x"]+x*box["width"]/16, box["y"]+y*box["height"]/16

    page.mouse.click(*at(4, 12))
    loc("#width").fill("64")
    page.click("#pack")
    expect(loc("[name=pivot_x]")).to_have_value("4")
    expect(loc("[name=pivot_y]")).to_have_value("12")
    box = loc("#sprite").bounding_box()
    page.click("#shape")
    page.mouse.move(*at(2.25, 4.25))
    page.mouse.down()
    page.mouse.move(*at(11.75, 13.75))
    page.mouse.up()
    expect(loc("[name=pivot_x]")).to_have_value("4")
    expect(loc("[name=pivot_y]")).to_have_value("12")
    expect(loc("[name=width]")).to_have_value("10")
    loc("[name=width]").fill("16")
    page.click("#apply")
    expect(loc("#atlas .notice")).to_contain_text("Invalid")
    loc("[name=width]").fill("10")
    page.click("#apply")
    shaped = save(page)
    props = json.loads(native("manifest", shaped))["frames"][18]["settings"]
    assert props == dict(pivot_x=4, pivot_y=12, x=2, y=4, width=10, height=10, kind="Solid")
    page.click("#editSprite")
    loc("#kind").select_option("OneWay")
    expect(loc("[name=height]")).to_be_hidden()
    page.click("#apply")
    expect(loc("#spriteInfo")).to_contain_text("One-way")
    page.click("#undo")
    assert save(page) == shaped
    page.click("#openAtlas")
    page.click("#addSheet")
    loc("#sheetFile").set_input_files({"name": "tiles.png", "mimeType": "image/png", "buffer": sheet_png()})
    expect(loc("#cuts canvas")).to_have_count(4)
    loc("#sw").fill("7")
    expect(loc("#slice")).to_be_disabled()
    loc("#auto").check()
    loc("#sw").fill("8")
    loc("#sh").fill("8")
    expect(loc("#cuts canvas")).to_have_count(16)
    page.click("#slice")
    expect(loc("#frame")).to_have_value("36")
    page.keyboard.press("Escape")
    expect(loc("#spriteInfo")).to_contain_text("Auto-tile")
    expect(loc("#tiles [data-id='36']")).to_be_in_viewport()
    stroke(page, (0, 1), (1, 1))
    imported = save(page)
    report = json.loads(native("inspect", imported))
    assert report["resolved"][312:314] == [38, 37]
    upload(page, imported[:-1])
    expect(loc("#message")).to_contain_text("Cannot read")
    assert save(page) == imported
    page.click("#new")
    page.click("#clear")
    assert all(count(page, layer) == 0 for layer in range(3))
    expect(loc("#tiles button")).to_have_count(21)
    page.click("#undo")
    assert save(page) == imported
    page.click("#new")
    page.click("#blank")
    assert count(page) == 0
    upload(page, imported)
    expect(loc("#title")).to_have_text("pass")
    assert save(page) == imported
    expect(loc("#undo")).to_be_disabled()
    page.click("#next")
    loc("#timeline").evaluate("n => {n.value = 48; n.dispatchEvent(new Event('input'))}")
    expect(loc("#pose")).to_have_text("115, 98 · Grounded")
    page.click("#stop")


def full_history(page):
    page.click("#new")
    page.click("#blank")
    page.keyboard.press("b")
    for _ in range(64):
        page.keyboard.press("Enter")
        page.keyboard.press("Delete")
    expect(page.locator("#capacity")).to_contain_text("0 steps")
    expect(page.locator("#play")).to_be_disabled()
    page.click("#replay")
    expect(page.locator("#stop")).to_be_visible()
    page.click("#stop")
    page.locator("#scene").focus()
    assert count(page) == 0
    page.keyboard.press("Enter")
    expect(page.locator("#message")).to_contain_text("History is full")
    assert count(page) == 0
    page.click("#undo")
    assert count(page) == 1
    page.click("#redo")
    assert count(page) == 0
    data = save(page)
    page.once("dialog", lambda dialog: dialog.accept())
    upload(page, data)
    expect(page.locator("#capacity")).to_contain_text("128 steps")
    expect(page.locator("#undo")).to_be_disabled()
    assert save(page) == data


def touch(page, width):
    loc = page.locator
    if width == 390:
        capture(page, "touch")
    initial = count(page)
    page.touchscreen.tap(*point(page, 0, 0))
    assert count(page) == initial + 1
    loc("#undo").tap()
    assert count(page) == initial
    loc("#zoom").tap()
    expect(loc("#pan")).to_be_visible()
    layout(page, True)
    loc("#pan").tap()
    cdp = page.context.new_cdp_session(page)
    box = loc("#viewport").bounding_box()
    start = box["x"] + box["width"]*.8
    y = box["y"] + box["height"]*.7
    # Give the synthetic drag a defined speed and a stationary release.
    # Sending every event at once can suppress Chrome's next click.
    at = time.time() - .6
    for kind, x, dt in [("touchStart", start, 0), ("touchMove", start-60, .2),
                        ("touchMove", start-120, .4), ("touchEnd", 0, .6)]:
        cdp.send("Input.dispatchTouchEvent", dict(type=kind, timestamp=at+dt,
                 touchPoints=[dict(x=x, y=y)] if x else []))
    assert loc("#viewport").evaluate("node => node.scrollLeft") > 50
    loc("#zoom").tap()
    expect(loc("#pan")).to_be_hidden()
    loc("#layer2 .pickLayer").tap()
    expect(loc("#active")).to_have_text("Front")
    if width < 760:
        assert page.evaluate("window.scrollY") > 0, width
    if width == 390:
        page.set_viewport_size({"width": 390, "height": 1024})
        page.evaluate("window.scrollTo(0,document.body.scrollHeight)")
        expect(loc("#scene")).to_be_in_viewport()
        capture(page, "layers")
        page.set_viewport_size({"width": 390, "height": 844})
    loc("#tiles [data-id='35']").tap()
    expect(loc("#spriteName")).to_have_text("Boulder")
    loc("#openAtlas").tap()
    layout(page, True)
    if width == 320:
        loc("#addSheet").tap()
        meadow = native(["sheet", "1"], native("example"))
        loc("#sheetFile").set_input_files({"name": "set-1-16x16.png", "mimeType": "image/png", "buffer": meadow})
        loc("#auto").check()
        expect(loc("#cuts canvas")).to_have_count(16)
        layout(page, True)
        loc("#slice").tap()
        expect(loc("#frame")).to_have_value("36")
    loc("#shape").tap()
    loc("#apply").tap()
    expect(loc("#atlas")).to_be_hidden()
    loc("#play").tap()
    expect(loc("#pad")).to_be_visible()
    layout(page, True)
    loc("#pad [data-mask='4']").tap()
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    expect(loc("#play")).to_have_text("Resume")
    loc("#stop").tap()
    loc("#help").tap()
    expect(loc("#guide")).to_be_visible()
    loc("#guide button").tap()
    layout(page, True)


def live_timing(browser, errors):
    page = open_page(browser, 1440, 900, errors)
    # Check the actual tape through the independent native reader. On a
    # 60 Hz clock a press from 25 to 45 ms should span only boundary 2.
    for frames, up, end, delay, wanted in [
        ([17, 34, 50], 45, 50, 0, [0, 2, 0]),
        ([50], 45, 50, 0, [0, 2, 0]),
        ([], 45, 100, 0, [0, 2, 0, 0, 0, 0]),
        ([], 325, 350, 0, [0] + [2]*18 + [0, 0]),
        ([], 45, 100, 75, [0, 2, 0, 0, 0, 0]),
    ]:
        page.evaluate("""([frames, up, end, delay]) => {
            const now = performance.now.bind(performance), raf = window.requestAnimationFrame
            let frame, time = 0
            try {
                performance.now = () => time
                window.requestAnimationFrame = fn => {frame = fn; return 1}
                const play = document.getElementById("play")
                play.click()
                const events = frames.map(t => [t, "frame"]).concat([[25,"keydown"],[up,"keyup"]])
                for (const [at, kind] of events.sort((a,b) => a[0]-b[0])) {
                    time = at + delay
                    if (kind === "frame") frame(at)
                    else {
                        const e = new KeyboardEvent(kind,{code:"KeyD",bubbles:true})
                        Object.defineProperty(e, "timeStamp", {value:at})
                        document.body.dispatchEvent(e)
                    }
                }
                time = end + delay
                const pause = new MouseEvent("click")
                Object.defineProperty(pause, "timeStamp", {value:end})
                play.dispatchEvent(pause)
                document.getElementById("keep").click()
            } finally {
                performance.now = now
                window.requestAnimationFrame = raf
            }
        }""", [frames, up, end, delay])
        tape = [json.loads(row)["input"] for row in native("trace", save(page)).splitlines()[1:]]
        assert tape == wanted, (frames, tape, wanted)
        page.click("#new")
        page.click("#example")
    # A focused pad button should emit one tick per assistive activation.
    page.evaluate("""() => {
        window.originalFrame = window.requestAnimationFrame
        window.time = 0
        performance.now = () => window.time
        window.requestAnimationFrame = fn => { window.sendFrame = fn; return 1 }
        document.getElementById("play").click()
    }""")
    left = page.locator("#pad [data-mask='1']")
    left.focus()
    page.keyboard.press("Enter")
    page.evaluate("window.sendFrame(window.time = 50)")
    page.keyboard.press("Space")
    page.evaluate("window.sendFrame(window.time = 100)")
    page.locator("#pad [data-mask='2']").evaluate("b => b.click()")
    page.evaluate("window.sendFrame(window.time = 150)")
    page.evaluate("document.getElementById('play').click(); document.getElementById('keep').click()")
    page.evaluate("() => { delete performance.now; window.requestAnimationFrame = window.originalFrame }")
    tape = [json.loads(row)["input"] for row in native("trace", save(page)).splitlines()[1:]]
    assert tape == [1, 0, 0, 1, 0, 0, 2, 0, 0], tape
    page.context.close()


def pan_keys(browser, errors):
    page = open_page(browser, 1440, 900, errors)
    page.click("#new")
    page.click("#blank")
    for key, filled in [("Enter", False), ("Delete", True)]:
        page.keyboard.press("f")
        if filled:
            page.keyboard.press("Enter")
        n = count(page)
        assert n == (288 if filled else 0)
        before = page.locator("#capacity").text_content()
        page.click("#zoom")
        page.click("#pan")
        box = page.locator("#viewport").bounding_box()
        x, y = box["x"] + 180, box["y"] + 135
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x - 120, y - 80, steps=3)
        page.mouse.up()
        expect(page.locator("#scene")).to_be_focused()
        expect(page.locator("#cursor")).to_be_hidden()
        page.keyboard.press(key)
        assert count(page) == n, key
        assert page.locator("#capacity").text_content() == before
        page.keyboard.press("Escape")
        assert page.locator("#cursor").is_visible()
        expect(page.locator("#cursor")).to_be_in_viewport()
        assert count(page) == n
        page.click("#zoom")
    page.context.close()


def queued_shortcuts(browser, errors):
    page = open_page(browser, 1440, 900, errors)
    page.evaluate("""() => {
        const raf = window.requestAnimationFrame
        let clock = 0
        try {
            performance.now = () => clock
            window.requestAnimationFrame = () => 1
            function send(at, code, type="keydown", key="") {
                clock = at + 75
                const event = new KeyboardEvent(type,{code,key,bubbles:true})
                Object.defineProperty(event, "timeStamp", {value:at})
                document.body.dispatchEvent(event)
            }
            send(100,"KeyP")
            send(125,"KeyD")
            send(145,"KeyD","keyup")
            send(200,"KeyP")
            send(350,"KeyP")
            send(450,"Slash","keydown","?")
        } finally {
            delete performance.now
            window.requestAnimationFrame = raf
        }
    }""")
    expect(page.locator("#guide")).to_be_visible()
    page.keyboard.press("Escape")
    page.click("#keep")
    tape = [json.loads(row)["input"] for row in native("trace", save(page)).splitlines()[1:]]
    assert tape == [0, 2] + [0]*10, tape
    page.context.close()


def paused_buttons(browser, errors):
    page = open_page(browser, 1440, 900, errors)
    for button in ["keep", "stop"]:
        page.click("#play")
        expect(page.locator("#tick")).to_have_text(re.compile(r"^[1-9][0-9]* / 600$"))
        page.keyboard.press("p")
        page.locator("#play").focus()
        page.keyboard.press("Space")
        expect(page.locator("#play")).to_have_text("Pause")
        page.keyboard.press("p")
        page.locator("#" + button).focus()
        page.keyboard.press("Space")
        expect(page.locator("#play")).to_have_text("Play")
    page.context.close()


def interrupted_save(browser, errors):
    page = open_page(browser, 1440, 900, errors)
    stroke(page, (1, 0), (3, 0))
    changed = canvas(page)
    page.evaluate("""() => {
        HTMLAnchorElement.prototype.click = () => {}
        window.confirm = () => { window.warned = true; return false }
    }""")
    page.click("#save")
    assert page.locator("#dirty").is_visible()
    assert page.evaluate("!dispatchEvent(new Event('beforeunload', {cancelable: true}))")
    upload(page, native("blank"))
    page.wait_for_function("window.warned")
    assert canvas(page) == changed
    page.context.close()


def collision_switch(browser, errors):
    page = open_page(browser, 1440, 900, errors)
    page.click("#tiles [data-id='19']")
    page.click("#openAtlas")
    page.click("#shape")
    page.locator("#frame").select_option("20")
    assert page.locator("#pivot").get_attribute("aria-pressed") == "true"
    page.click("#shape")
    box = page.locator("#sprite").bounding_box()
    page.mouse.move(box["x"] + 2, box["y"] + 2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"]/2, box["y"] + box["height"]/2)
    page.mouse.up()
    page.click("#apply")
    props = json.loads(native("manifest", save(page)))["frames"][19]["settings"]
    assert props["kind"] == "Solid" and 0 < props["width"] < 16
    page.click("#undo")
    assert save(page) == native("example")
    page.context.close()


def delayed_events(browser, errors):
    page = open_page(browser, 1440, 900, errors)
    # A frame timestamp can precede the event which started playback.
    timeline = page.evaluate("""() => {
        const now = performance.now.bind(performance), raf = window.requestAnimationFrame
        let frame
        try {
            performance.now = () => 100
            window.requestAnimationFrame = fn => {frame = fn; return 1}
            const replay = new MouseEvent("click")
            Object.defineProperty(replay, "timeStamp", {value:100})
            document.getElementById("replay").dispatchEvent(replay)
            return [65,100,116,117].map(time => {
                frame(time)
                return Number(document.getElementById("timeline").value)
            })
        } finally {
            document.getElementById("stop").click()
            performance.now = now
            window.requestAnimationFrame = raf
        }
    }""")
    assert timeline == [0, 0, 0, 1], timeline
    # A slow level read belongs to the editor that requested it. It
    # must not replace a new map or a more recent file selection.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function () {
            if (this.name !== "pass.fwterrain") return read.call(this)
            return new Promise(resolve => {window.finishRead = async () => resolve(await read.call(this))})
        }
    }""")
    for action in ["blank", "open"]:
        upload(page, native("example"))
        page.wait_for_function("typeof window.finishRead === 'function'")
        if action == "blank":
            page.click("#new")
            page.click("#blank")
            expected = "Untitled"
        else:
            page.locator("#file").set_input_files({"name": "untouched.fwterrain",
                "mimeType": "application/octet-stream", "buffer": native("blank")})
            expected = "untouched"
        page.evaluate("async () => {await window.finishRead(); delete window.finishRead}")
        expect(page.locator("#title")).to_have_text(expected)
        assert count(page) == 0
    page.context.close()


def main():
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        live_timing(browser, errors)
        pan_keys(browser, errors)
        queued_shortcuts(browser, errors)
        paused_buttons(browser, errors)
        interrupted_save(browser, errors)
        collision_switch(browser, errors)
        delayed_events(browser, errors)
        page = open_page(browser, 1440, 900, errors)
        capture(page, "map")
        brushes(page)
        page.reload()
        expect(page.locator("#tiles button")).to_have_count(20)
        replay(page)
        atlas(page)
        full_history(page)
        page.context.close()
        for width, height in [(390, 844), (320, 568), (768, 1024)]:
            page = open_page(browser, width, height, errors, True)
            touch(page, width)
            page.context.close()
        page = open_page(browser, 1280, 768, errors)
        for width in [1440, 1130, 980, 970, 761, 760, 560, 390, 360, 320]:
            page.set_viewport_size({"width": width, "height": 768})
            layout(page)
        print(f"Chrome {browser.version} offline. Brush groups, history, atlas, reload, playback, keyboard, touch and layout passed.")
        browser.close()
    assert not errors, errors


if __name__ == "__main__":
    main()
