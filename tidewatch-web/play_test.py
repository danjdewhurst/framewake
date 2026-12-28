"""Product checks for the single-file build using offline Chrome and Logbook."""

import base64
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def native(*args):
    return subprocess.check_output(["target/logbook", *map(str, args)], timeout=10)


def export(page, action, dest):
    page.locator("#log").click()
    with page.expect_download() as download:
        page.locator("#" + action).click()
    download.value.save_as(dest)
    return dest.read_bytes()


def upload(page, data):
    page.locator("#log").click()
    with page.expect_file_chooser() as chooser:
        page.locator("#open").click()
    chooser.value.set_files({"name": "voyage.json", "mimeType": "application/json", "buffer": data})
    expect(page.locator("#logbook")).to_be_hidden()
    expect(page.locator("main")).not_to_have_attribute("inert", "")


def select(page, index):
    page.locator("#district").click()
    page.locator("#list button").nth(index).click()
    expect(page.locator("#count")).to_have_text("00")


def check_layout(page, size):
    stats = page.evaluate("""() => {
        const d = document.documentElement
        const b = document.querySelector("canvas").getBoundingClientRect()
        const offscreen = [...document.querySelectorAll("main button, main input")].filter(el => {
            const r = el.getBoundingClientRect()
            if (!r.width || !r.height) return false
            return r.left < -1 || r.top < -1 || r.right > innerWidth+1 || r.bottom > innerHeight+1 ||
                !el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))
        }).map(el => el.id || el.dataset.order)
        return [innerWidth, innerHeight, d.scrollWidth, d.scrollHeight, offscreen, b.width/b.height]
    }""")
    w, h = size
    assert stats[:4] == [w, h, w, h] and not stats[4] and abs(stats[5] - 19/11) < 0.01, (size, stats)


def check_routes(page, tmp):
    for district in range(5):
        select(page, district)
        voyage = native("demo", district)
        path = tmp / f"district-{district}.json"
        path.write_bytes(voyage)
        orders = json.loads(voyage)["orders"]
        keys = {"N": "ArrowUp", "E": "d", "S": "ArrowDown", "W": "a", ".": "Space"}
        page.locator("#view").focus()
        for i, order in enumerate(orders):
            page.keyboard.press(keys[order])
            expect(page.locator("#count")).to_have_text(f"{i+1:02d}")
        expect(page.locator("#outcome")).to_have_text("Safe in port")
        expect(page.locator("#score")).to_have_text("3 / 3")
        page.locator("#result .close").click()
        assert json.loads(export(page, "save", tmp / "copy.json")) == json.loads(voyage)
        assert export(page, "image", tmp / "frame.png") == native("frame", path)
        page.locator("#undo").click()
        expect(page.locator("#redo")).to_be_enabled()
        page.locator("#redo").click()
        expect(page.locator("#guard")).to_have_text("Arrived")


def check_mixed_input(page, tmp):
    def orders():
        return json.loads(export(page, "save", tmp / "mixed.json"))["orders"]

    select(page, 0)
    page.locator("[data-order=N]").click()
    page.keyboard.press("Space")
    assert orders() == "N."
    page.locator("#undo").click()
    page.keyboard.press("Space")
    expect(page.locator("#count")).to_have_text("02")
    assert orders() == "N."
    page.locator("#undo").click()
    page.locator("#redo").click()
    page.keyboard.press("Space")
    assert orders() == "N.."
    north = page.locator("[data-order=N]")
    north.focus()
    page.keyboard.press("Space")
    expect(north).to_be_focused()
    assert orders() == "N..N"


def check_recordings(page, tmp):
    def click(name):
        page.locator("#" + name).click()

    def save():
        return json.loads(export(page, "save", tmp / "copy.json"))

    page.locator("#sound").click()
    expect(page.locator("#sound")).to_have_attribute("aria-pressed", "true")
    original = native("demo", 0)
    upload(page, original)
    expect(page.locator("#count")).to_have_text("22")
    assert save() == json.loads(original)
    page.keyboard.press("z")
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#count")).to_have_text("22")
    branch = save()
    assert branch["orders"] == json.loads(original)["orders"][:-1] + "W"
    click("log")
    click("swap")
    expect(page.locator("#count")).to_have_text("21")
    assert save() == json.loads(original)
    click("redo")
    for invalid in [original.replace(b'"orders":', b'"orders":"", "orders":'),
                    b'{"tidewatch":1,"district":0,"orders":"NSS"}', b"x" * 4097]:
        upload(page, invalid)
        expect(page.locator("#flash")).to_be_visible()
        assert save() == json.loads(original)
    click("log")
    click("swap")
    assert save() == branch
    click("log")
    click("solution")
    expect(page.locator("#count")).not_to_have_text("00")
    click("pauseReplay")
    page.locator("#seek").press("End")
    expect(page.locator("#guard")).to_have_text("Arrived")
    page.keyboard.press("Escape")
    expect(page.locator("#replay")).to_be_hidden()
    assert save() == branch
    click("log")
    click("restart")
    page.locator("#view").focus()
    page.keyboard.press("ArrowDown")
    expect(page.locator("#count")).to_have_text("00")
    expect(page.locator("#flash")).to_have_text("Route blocked")
    for _ in range(18):
        page.keyboard.press("Space")
    expect(page.locator("#outcome")).to_have_text("Patrol caught you")
    click("retry")
    expect(page.locator("#count")).to_have_text("17")
    click("redo")
    expect(page.locator("#guard")).to_have_text("Captured")
    click("sound")
    expect(page.locator("#sound")).to_have_attribute("aria-pressed", "false")


def check_turn_map(page, path, turn, cells, *pack):
    # All pixels except the corner marks must come from the selected
    # native frame. Require a mark at each expected position too.
    reference = base64.b64encode(native("frame", path, turn, *pack)).decode()
    page.locator("#turnMap").evaluate("""async (map, [png, cells]) => {
        const img = new Image()
        img.src = "data:image/png;base64," + png
        await img.decode()
        const frame = document.createElement("canvas")
        frame.width = img.width
        frame.height = img.height
        const ctx = frame.getContext("2d")
        ctx.drawImage(img, 0, 0)
        const pixels = c => new Uint32Array(c.getImageData(0, 0, img.width, img.height).data.buffer)
        const expected = pixels(ctx), actual = pixels(map.getContext("2d"))
        const marks = new Set()
        for (let i = 0; i < expected.length; ++i) {
            if (actual[i] === expected[i]) continue
            const x = i % img.width, y = Math.floor(i / img.width)
            // Pixel centres can differ only along the four six-pixel
            // brackets. The skiff (first) is inset two pixels farther.
            const index = cells.findIndex(([a, b], j) => {
                const dx = Math.abs(x + 0.5 - a*24 - 12)
                const dy = Math.abs(y + 0.5 - b*24 - 12)
                const radius = j === 0 ? 9 : 11
                return Math.abs(Math.max(dx, dy) - radius) <= 1.5 && Math.min(dx, dy) >= radius - 6
            })
            if (index < 0) throw Error("Unexpected map difference at " + x + ", " + y)
            const [a, b] = cells[index]
            marks.add([index, x < a*24 + 12, y < b*24 + 12].join())
        }
        if (marks.size !== cells.length * 4) throw Error("Missing corner mark")
    }""", [reference, cells])


def check_turns(page, tmp):
    box = page.locator
    press = page.keyboard.press
    box("#log").click()
    expect(box("#inspectRun")).to_be_disabled()
    press("Escape")
    path = tmp / "salt.json"
    path.write_bytes(native("demo", 1))
    upload(page, path.read_bytes())
    box("#log").click()
    box("#inspectRun").click()
    expect(box("#turnOutcome")).to_have_text("Safe in port")
    expect(box("#nextOrder")).to_be_disabled()
    box("#selectOrder").fill("11")
    expect(box("#orderIndex")).to_have_text("Order 11")
    expect(box("#orderProgress")).to_have_text("12 / 40")
    expect(box("#turnLog strong")).to_have_text(["Lantern 1", "Gate opened", "Gate opened", "Patrol 0"])
    expect(box("#turnLog span")).to_have_text(["(5, 1)", "(10, 3)", "(7, 7)", "(17, 7) → (16, 7)"])
    check_turn_map(page, path, 12, [(5, 1), (10, 3), (7, 7), (16, 7)])
    box("#turnBefore").click()
    expect(box("#orderProgress")).to_have_text("11 / 40")
    check_turn_map(page, path, 11, [(5, 2), (10, 3), (7, 7), (17, 7)])
    press("ArrowLeft")
    expect(box("#turnBefore")).to_have_text("Before · 10")
    press("Escape")
    expect(box("#inspectRun")).to_be_focused()
    press("Escape")
    expect(box("#count")).to_have_text("40")
    assert export(page, "image", tmp / "arrival.png") == native("frame", path, 40)

    # Retry positions the cursor. Only a different legal move branches.
    box("#log").click()
    box("#inspectRun").click()
    box("#selectOrder").fill("11")
    box("#retryOrder").click()
    expect(box("#view")).to_be_focused()
    expect(box("#count")).to_have_text("11")
    expect(box("#redo")).to_be_enabled()
    original = json.loads(path.read_bytes())
    assert json.loads(export(page, "save", tmp / "restored.json")) == original
    box("#wait").click()
    branch = json.loads(export(page, "save", tmp / "branch.json"))
    assert branch["orders"] == original["orders"][:11] + "."
    box("#log").click()
    box("#swap").click()
    expect(box("#count")).to_have_text("11")
    box("#log").click()
    box("#inspectRun").click()
    expect(box("#orderIndex")).to_have_text("Order 10")
    box("#nextOrder").click()
    expect(box("#turnOutcome")).to_have_text("Gates opened")
    # Break the preview with both a redo tail and a spare voyage.
    box("#turnMap").evaluate("map => map.getContext = () => null")
    box("#turnBefore").click()
    expect(box("#turnError")).to_be_visible()
    expect(box("#turnMap")).to_be_hidden()
    expect(box("#retryOrder")).to_be_disabled()
    expect(box("#selectOrder")).to_be_focused()
    box("#turnMap").evaluate("map => delete map.getContext")
    press("ArrowRight")
    expect(box("#orderIndex")).to_have_text("Order 12")
    expect(box("#turnMap")).to_be_visible()
    expect(box("#turnError")).to_be_hidden()
    press("Home")
    expect(box("#prevOrder")).to_be_disabled()
    press("End")
    expect(box("#turnOutcome")).to_have_text("Safe in port")
    box("#turns .close").click()
    expect(box("#count")).to_have_text("11")
    expect(box("#redo")).to_be_enabled()
    press("Escape")
    assert json.loads(export(page, "save", tmp / "after-preview.json")) == original
    box("#log").click()
    box("#swap").click()
    assert json.loads(export(page, "save", tmp / "returned.json")) == branch
    select(page, 0)
    for _ in range(18):
        press("Space")
    box("#inspectLast").click()
    expect(box("#turnLog p")).to_contain_text("moved onto")
    box("#prevOrder").click()
    box("#retryOrder").click()
    expect(box("#count")).to_have_text("16")
    press("ArrowUp")
    box("#inspectLast").click()
    expect(box("#turnLog p")).to_contain_text("started on")
    press("Escape")
    expect(box("#inspectLast")).to_be_focused()
    press("Escape")
    upload(page, json.dumps({"tidewatch": 1, "district": 1, "orders": "." * 512}).encode())
    box("#log").click()
    box("#inspectRun").click()
    expect(box("#orderIndex")).to_have_text("Order 511")
    expect(box("#turnOutcome")).to_have_text("Out of time")
    expect(box("#turnLog li").last).to_contain_text("512 turns")
    # Reaching the first order must not strand keyboard focus on the page.
    box("#selectOrder").fill("1")
    box("#prevOrder").click()
    expect(box("#selectOrder")).to_be_focused()
    press("ArrowRight")
    expect(box("#orderIndex")).to_have_text("Order 1")
    press("Escape")
    press("Escape")
    expect(box("#count")).to_have_text("512")
    page.context.close()


def check_turn_touch(page):
    box = page.locator
    box("[data-order=N]").tap()
    box("[data-order=N]").tap()
    box("#undo").tap()
    box("#undo").tap()
    box("#log").tap()
    box("#inspectRun").tap()
    expect(box("#orderIndex")).to_have_text("Order 0")
    expect(box("#turnBefore")).to_have_attribute("aria-pressed", "true")
    for w, h in [(280, 500), (320, 568), (390, 844), (568, 320), (844, 390), (1024, 768)]:
        page.set_viewport_size({"width": w, "height": h})
        box("#nextOrder").tap()
        expect(box("#turnOutcome")).to_have_text("Lantern aboard")
        box("#turnAfter").tap()
        expect(box("#turnAfter")).to_have_attribute("aria-pressed", "true")
        box("#turnMap").scroll_into_view_if_needed()
        expect(box("#turnMap")).to_be_in_viewport(ratio=1)
        assert box("#turns").evaluate("d => d.scrollWidth <= d.clientWidth + 1")
        box("#prevOrder").tap()
        box("#turnBefore").tap()
    box("#nextOrder").tap()
    box("#retryOrder").tap()
    expect(box("#count")).to_have_text("01")
    box("#redo").tap()
    expect(box("#score")).to_have_text("1 / 3")
    upload(page, native("demo", 4))
    box("#log").tap()
    box("#inspectRun").tap()
    for w, h in [(320, 568), (844, 390)]:
        page.set_viewport_size({"width": w, "height": h})
        box("#turnLog li").last.scroll_into_view_if_needed()
        expect(box("#turnLog li").last).to_be_in_viewport(ratio=1)
        box("#prevOrder").tap()
        box("#nextOrder").tap()
        expect(box("#turnOutcome")).to_have_text("Safe in port")
        assert box("#turns").evaluate("d => d.scrollWidth <= d.clientWidth + 1")
    page.context.close()


def check_touch(page, size):
    check_layout(page, size)
    page.locator("[data-order=N]").tap()
    expect(page.locator("#count")).to_have_text("01")
    # A real touch gesture goes north, picking up the first lantern.
    box = page.locator("#view").bounding_box()
    x, y = box["x"] + box["width"]/2, box["y"] + box["height"] * 0.8
    client = page.context.new_cdp_session(page)
    for kind, offset in [("touchStart", 0), ("touchMove", -25), ("touchEnd", None)]:
        points = [] if offset is None else [{"x": x, "y": y+offset, "id": 1}]
        client.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})
    client.detach()
    expect(page.locator("#score")).to_have_text("1 / 3")
    page.locator("#undo").tap()
    expect(page.locator("#score")).to_have_text("0 / 3")
    select(page, 4)
    check_layout(page, size)
    page.locator("#log").tap()
    page.locator("#solution").tap()
    check_layout(page, size)
    expect(page.locator("#mode")).to_be_visible()
    expect(page.locator("#mode")).to_have_text("Replay")
    badge = page.locator("#mode").bounding_box()
    chart = page.locator("#view").bounding_box()
    assert badge["x"] >= chart["x"] + chart["width"] or badge["y"] >= chart["y"] + chart["height"]
    page.locator("#pauseReplay").tap()
    page.locator("#seek").press("End")
    expect(page.locator("#count")).to_have_text("56")
    check_layout(page, size)
    page.locator("#leave").tap()
    expect(page.locator("#count")).to_have_text("00")
    expect(page.locator("#mode")).to_have_text("Turn")
    page.locator("#help").tap()
    page.locator("#directions .primary").tap()
    expect(page.locator("#directions")).to_be_hidden()


def main():
    errors = []
    with sync_playwright() as p, TemporaryDirectory() as folder:
        browser = p.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        def open_game(size, touch):
            w, h = size
            context = browser.new_context(viewport={"width": w, "height": h}, has_touch=touch,
                                          is_mobile=touch, offline=True,
                                          reduced_motion="reduce" if w < 400 else "no-preference")
            page = context.new_page()
            page.set_default_timeout(4500)
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on("request", lambda req: errors.append(req.url) if req.url.startswith("http") else None)
            page.goto(Path("target/tidewatch.html").resolve().as_uri())
            expect(page.locator("#undo")).to_be_disabled()
            return page

        page = open_game((1280, 720), False)
        check_layout(page, (1280, 720))
        check_mixed_input(page, Path(folder))
        check_routes(page, Path(folder))
        check_recordings(page, Path(folder))
        page.context.close()
        check_turns(open_game((1280, 720), False), Path(folder))
        check_turn_touch(open_game((390, 844), True))
        for size in [(280, 210), (320, 240), (280, 500), (320, 568), (390, 844), (768, 1024),
                     (360, 414), (540, 568), (480, 320), (568, 320), (640, 280), (640, 360),
                     (844, 390), (1024, 768)]:
            page = open_game(size, True)
            check_touch(page, size)
            page.context.close()
        for size in [(640, 280), (1280, 720)]:
            page = open_game(size, False)
            page.add_init_script("window.WebAssembly = undefined")
            page.reload()
            expect(page.locator("#startup")).to_be_in_viewport(ratio=1)
            expect(page.locator("main")).to_be_hidden()
            page.context.close()
        assert not errors, errors
        print("Offline voyages, PNGs, turn inspection, keyboard, touch, resizing and replay passed in Chrome", browser.version)
        browser.close()


if __name__ == "__main__":
    main()
