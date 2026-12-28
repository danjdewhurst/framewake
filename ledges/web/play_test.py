"""Offline Ledge lab checks. Build target/ledges and target/ledges.html first."""

from pathlib import Path
from struct import unpack_from
from subprocess import check_output
import sys

from playwright.sync_api import expect, sync_playwright


def next_download(page):
    # Chrome can drop the 11th download in a one-second burst even when
    # every anchor was clicked. Pace only the synthetic input in this test.
    page.wait_for_timeout(120)
    return page.expect_download()


def exported(page, width, press, native):
    with next_download(page) as event:
        page.locator("#save").click()
    download = event.value
    assert download.suggested_filename == f"ledges-{width}-{press}.json"
    expected = check_output([native, "--json", str(width), str(press)], timeout=5)
    assert download.path().read_bytes() == expected

    with next_download(page) as event:
        page.get_by_role("button", name="Save map for trial B").click()
    download = event.value
    assert download.suggested_filename == f"ledges-{width}.fwtm"
    expected = check_output([native, "--map", str(width)], timeout=5)
    assert download.path().read_bytes() == expected


def recording(page, side, name, *, grace=0, buffer=0, touch=False):
    button = page.get_by_role("button", name=f"Save {side} as a movement recording")
    with next_download(page) as event:
        if touch:
            button.tap()
        else:
            button.press("Enter")
    download = event.value
    assert download.suggested_filename == f"ledges-{name}-{side}.fwmr"
    data = download.path().read_bytes()
    magic, version, terrain, ticks = unpack_from("<4sIII", data)
    assert (magic, version, ticks) == (b"FWMR", 1, 22)
    assert unpack_from("<II", data, 44) == (grace, buffer)
    assert len(data) == 52 + terrain + ticks + 25 * (ticks + 1)
    expect(page.locator("#recordingError")).to_be_hidden()
    return data


def layout(page):
    assert page.evaluate("""() => {
        const root = document.documentElement
        const [a, b] = Array.from(document.querySelectorAll("canvas"), c => c.getBoundingClientRect())
        if (root.scrollWidth > root.clientWidth || Math.abs(a.top - b.top) > 1) return false
        return Array.from(document.querySelectorAll("button, dt, dd, input, #inspect")).every(el => {
            const r = el.getBoundingClientRect()
            return r.left >= 0 && r.right <= root.clientWidth + 1 &&
                (el.matches("input") || el.scrollWidth <= el.clientWidth + 1)
        })
    }"""), page.viewport_size


def inspect(page, native):
    find = page.locator
    expect(find("#original .state")).to_have_text("Airborne")
    expect(find("#trial .state")).to_have_text("Grounded")
    expect(find("#trial .overlap")).to_have_text("1 px")
    expect(find("#marks .jump")).to_have_count(2)
    expect(find("#result")).to_have_text("Only B can jump")
    exported(page, 13, 12, native)
    find("#inspect").focus()
    page.keyboard.press("Enter")
    gap = recording(page, "A", "13-12")
    ledge = recording(page, "B", "13-12")
    assert gap != ledge
    expect(find("#outgoing caption")).to_contain_text("12 → 13")
    expect(find("#arrival caption")).to_contain_text("11 → 12")
    expect(find("#arrival tr.changed").filter(has_text="Resolved").locator("td")).to_have_text(["(2, 2)", "(2, 1)"])
    expect(find("#outgoing tr").filter(has_text="Next position").locator("td")).to_have_text(["(34, 10)", "(34, 3)"])
    find("#width").press("ArrowLeft")
    expect(find("#first")).to_be_disabled()
    expect(find("#trial .overlap")).to_have_text("0 px")
    expect(find("#result")).to_have_text("Both runs match")
    exported(page, 12, 12, native)
    assert recording(page, "A", "12-12") == gap
    assert recording(page, "B", "12-12") != ledge

    # At boundary 5 B overlaps the ledge horizontally but stands on the same
    # floor as A. The back boots must be identical before the first jump.
    find("#boundary").press("Home")
    for _ in range(5):
        find("#boundary").press("ArrowRight")
    expect(find("#when")).to_have_text("5")
    boots = find("canvas").evaluate_all("""cs => cs.map(c =>
        Array.from(c.getContext("2d").getImageData(109, 152, 10, 4).data))""")
    assert boots[0] == boots[1]
    find("#reset").click()
    find("#inspect").click()
    find("#width").press("ArrowLeft")
    find("#width").press("ArrowRight")
    find("#press").press("ArrowLeft")
    expect(find("#boundary")).to_have_value("12")
    find("#pressAt").click()
    expect(find("#result")).to_contain_text("too early")
    expect(find("#when")).to_have_text("11")
    expect(find("#outgoing tr").filter(has_text="Resolved").locator("td")).to_have_text(["(2, 2)", "(2, 1)"])
    find('[data-press="13"]').click()
    find("#pressAt").click()
    expect(find("#result")).to_contain_text("too late")
    find('[data-width="28"]').click()
    expect(find("#when")).to_have_text("13")
    expect(find("#result")).to_have_text("Only B can jump")
    exported(page, 28, 13, native)

    # A failed download must preserve the current comparison.
    page.evaluate("""() => {
        window.originalDownload = URL.createObjectURL
        URL.createObjectURL = () => { throw new Error("Download unavailable") }
    }""")
    for button in ["#map", "#save"]:
        find('[data-press="13"]').click()
        expect(find("#error")).to_be_hidden()
        find(button).click()
        expect(find("#error")).to_be_visible()
        expect(find("#error")).to_contain_text("Could not start the download")
        expect(find("#when")).to_have_text("13")
        expect(find("#result")).to_have_text("Only B can jump")
    find("#saveA").click()
    expect(find("#recordingError")).to_be_visible()
    expect(find("#recordingError")).to_contain_text("Could not start the download")
    expect(find("#when")).to_have_text("13")
    page.evaluate("""() => {
        URL.createObjectURL = window.originalDownload
        delete window.originalDownload
    }""")
    recording(page, "A", "28-13")
    exported(page, 28, 13, native)
    expect(find("#error")).to_be_hidden()

    # Simulate a malformed edit at the UI boundary. Restore the control and both lanes.
    find("#width").evaluate("""el => {
        Object.defineProperty(el, "valueAsNumber", {value: 99, configurable: true})
        el.dispatchEvent(new Event("input"))
        delete el.valueAsNumber
    }""")
    expect(find("#error")).to_be_visible()
    expect(find("#width")).to_have_value("28")
    exported(page, 28, 13, native)
    find("#width").press("Home")
    expect(find("#error")).to_be_hidden()
    find("#reset").click()
    find("#inspect").click()
    find("#boundary").press("End")
    expect(find("#next")).to_be_disabled()
    expect(find("#trial .decision")).to_have_text("End")
    expect(find("#outgoing caption")).to_contain_text("no next tick")
    expect(find("#outgoing tr").filter(has_text="Next position")).to_have_count(0)
    expect(find("#trial .state")).to_have_text("Grounded")
    find("#boundary").press("Home")
    expect(find("#prev")).to_be_disabled()
    expect(find("#arrival")).to_be_hidden()
    find("#first").click()
    expect(find("#when")).to_have_text("12")
    find("#next").click()
    expect(find("#result")).to_contain_text("jumped on tick 12")
    find("#prev").click()
    expect(find("#when")).to_have_text("12")

    find("#play").click()
    expect(find("#play")).to_have_attribute("aria-label", "Pause")
    expect(find("#when")).to_have_text("22")
    expect(find("#play")).to_have_attribute("aria-label", "Play")
    find("#play").click()
    page.wait_for_function("Number(document.querySelector('#when').textContent) < 10")
    find("#play").click()
    expect(find("#play")).to_have_attribute("aria-label", "Play")
    current = find("#when").inner_text()
    page.wait_for_timeout(320)
    expect(find("#when")).to_have_text(current)
    find("#reset").click()
    expect(find("#movement")).to_be_hidden()
    expect(find("#when")).to_have_text("12")
    expect(find("#width")).to_have_value("13")


def retry(page, native):
    find = page.locator

    def load(name, data):
        with page.expect_file_chooser() as picker:
            find("#open").click()
        picker.value.set_files({"name": name, "mimeType": "application/json", "buffer": data})

    def saved(name):
        with next_download(page) as event:
            find("#save").click()
        assert event.value.suggested_filename == name
        return event.value.path()

    late = check_output([native, "--json", "13", "13"], timeout=5)
    load("late.json", late)
    expect(find("#opened")).to_be_visible()
    expect(find("#restore")).to_be_disabled()
    original = saved("ledges-13-13.json")
    assert original.read_bytes() == late
    find("#rules").press("Enter")
    expect(find("#grace")).to_have_attribute("aria-pressed", "true")
    expect(find("#when")).to_have_text("13")
    expect(find("#result")).to_have_text("B jumps after leaving the ledge")
    expect(find("#original .decision")).to_have_text("Miss")
    expect(find("#trial .decision")).to_have_text("Jump")
    find("#inspect").click()
    expect(find("#outgoing tr").filter(has_text="Grace left").locator("td")).to_have_text(["0", "1"])
    expect(find("#outgoing tr").filter(has_text="Support").locator("td")).to_have_text(["unsupported", "grace"])
    baseline = recording(page, "A", "13-13-grace-1")
    trial = recording(page, "B", "13-13-grace-1", grace=1)
    assert trial != baseline
    grace = saved("ledges-13-13-grace-1.json")
    assert grace.read_bytes() == check_output([native, "--retry", original, "grace", "1"], timeout=5)
    find("#restore").click()
    expect(find("#terrain")).to_have_attribute("aria-pressed", "true")
    assert saved("ledges-13-13.json").read_bytes() == late
    assert recording(page, "B", "13-13") == baseline
    load("retry.json", grace.read_bytes())
    expect(find("#grace")).to_be_visible()
    find("#buffer").click()
    find("#ticks").press("End")
    expect(find("#ticksValue")).to_have_text("6")
    changed = saved("ledges-13-13-buffer-6.json").read_bytes()
    assert changed == check_output([native, "--retry", original, "buffer", "6"], timeout=5)
    # A failed file read must preserve the edit and the last good file.
    find("#boundary").press("Home")
    damaged = late.replace(b'"feet_y":', b'"feet_y":1', 1)
    assert damaged != late
    for bad in [damaged, b" " * 16385]:
        load("bad.json", bad)
        expect(find("#error")).to_contain_text("Could not verify")
        expect(find("#when")).to_have_text("0")
        assert saved("ledges-13-13-buffer-6.json").read_bytes() == changed
        expect(find("#error")).to_be_hidden()
    find("#restore").click()
    assert saved("ledges-13-13-grace-1.json").read_bytes() == grace.read_bytes()
    assert recording(page, "B", "13-13-grace-1", grace=1) == trial
    find("#ticks").press("Home")
    expect(find("#first")).to_be_disabled()
    expect(find("#result")).to_have_text("All 23 poses match")

    def delayed_open():
        page.evaluate("""() => {
            delete document.body.dataset.pendingRead
            const read = File.prototype.arrayBuffer
            File.prototype.arrayBuffer = async function () {
                File.prototype.arrayBuffer = read
                const bytes = await read.call(this)
                return new Promise(resolve => {
                    window.completeRead = () => resolve(bytes)
                    document.body.dataset.pendingRead = "yes"
                })
            }
        }""")
        load("slow.json", late)
        expect(find("body")).to_have_attribute("data-pending-read", "yes")

    # A hidden tab, a view toggle and a download only pause playback.
    delayed_open()
    page.evaluate("""() => {
        Object.defineProperty(document, "hidden", {value: true, configurable: true})
        document.dispatchEvent(new Event("visibilitychange"))
        delete document.hidden
        document.dispatchEvent(new Event("visibilitychange"))
    }""")
    find("#boxes").click()
    assert recording(page, "B", "13-13-grace-0") == baseline
    find("#inspect").click()
    saved("ledges-13-13-grace-0.json")
    page.evaluate("window.completeRead()")
    expect(find("#terrain")).to_have_attribute("aria-pressed", "true")
    expect(find("#press")).to_have_value("13")
    expect(find("#restore")).to_be_disabled()

    # A deliberate reset supersedes the read. Neither run nor file may come back.
    delayed_open()
    find("#reset").click()
    page.evaluate("window.completeRead()")
    expect(find("#opened")).to_be_hidden()
    expect(find("#press")).to_have_value("12")
    expect(find("#result")).to_have_text("Only B can jump")


def drag(page, selector, target):
    # Use real touch input on the native range control, including thumb travel.
    el = page.locator(selector)
    el.scroll_into_view_if_needed()
    box = el.bounding_box()
    lo, value, hi = el.evaluate("el => [+el.min, el.valueAsNumber, +el.max]")
    y = box["y"] + box["height"] / 2
    session = page.context.new_cdp_session(page)
    for step in range(9):
        fraction = (value + (target - value) * step / 8 - lo) / (hi - lo)
        x = box["x"] + 8 + (box["width"] - 16) * fraction
        session.send("Input.dispatchTouchEvent", {
            "type": "touchStart" if step == 0 else "touchMove",
            "touchPoints": [{"x": x, "y": y}],
        })
    session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    session.detach()
    expect(el).to_have_value(str(target))


def touch(page, native):
    find = page.locator
    find('[data-width="12"]').tap()
    expect(find("#trial .decision")).to_have_text("Miss")
    find('[data-width="13"]').tap()
    find("#boxes").tap()
    expect(find("#boxes")).to_have_attribute("aria-pressed", "true")
    # The first pixel under B's rear boot is lit at 2.5x magnification.
    def pixel():
        return find("#trial canvas").evaluate("c => Array.from(c.getContext('2d').getImageData(215, 135, 1, 1).data)")

    assert pixel() == [255, 255, 173, 255]
    find('[data-width="12"]').tap()
    assert pixel() != [255, 255, 173, 255]
    find('[data-press="11"]').tap()
    find("#pressAt").tap()
    expect(find("#when")).to_have_text("11")
    find("#inspect").tap()
    recording(page, "A", "12-11", touch=True)
    find("footer").scroll_into_view_if_needed()
    expect(find("footer")).to_be_in_viewport()
    layout(page)
    find("#rules").tap()
    expect(find("#buffer")).to_have_attribute("aria-pressed", "true")
    # With only 12 pixels, a stored press changes one counter but cannot launch.
    expect(find("#result")).to_have_text("B keeps the press")
    expect(find("#trial .decision")).to_have_text("Right")
    find("#next").tap()
    expect(find("#result")).to_have_text("The runs match again")
    find("#terrain").tap()
    find('[data-width="13"]').tap()
    find("#rules").tap()
    expect(find("#result")).to_have_text("B uses the buffered press")
    expect(find("#original .overlap")).to_have_text("1 px")
    expect(find("#trial .decision")).to_have_text("Jump")
    expect(find("#outgoing tr").filter(has_text="Buffered").locator("td")).to_have_text(["0", "1"])
    find("#prev").tap()
    expect(find("#trial .decision")).to_have_text("Queued")
    expect(find("#result")).to_have_text("B queues the press")
    expect(find("#reason")).to_contain_text("poses still match")
    drag(page, "#ticks", 3)
    find("#first").tap()
    expect(find("#when")).to_have_text("12")
    recording(page, "B", "13-11-buffer-3", buffer=3, touch=True)
    layout(page)
    find("#terrain").tap()
    expect(find("#press")).to_have_value("11")
    find("#reset").tap()
    drag(page, "#width", 21)
    drag(page, "#press", 15)
    drag(page, "#boundary", 17)
    expect(find("#when")).to_have_text("17")
    exported(page, 21, 15, native)
    find("#reset").tap()
    expect(find("#boxes")).to_have_attribute("aria-pressed", "false")
    expect(find("#result")).to_have_text("Only B can jump")


def main():
    source = Path(sys.argv[1] if len(sys.argv) > 1 else "target/ledges.html").resolve().as_uri()
    native = Path(sys.argv[2] if len(sys.argv) > 2 else "target/ledges").resolve()
    with sync_playwright() as session:
        browser = session.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        errors = []
        for w, h in [(1280, 850), (390, 844), (320, 568), (568, 320), (844, 390)]:
            mobile = w < 1000
            page = browser.new_page(offline=True, viewport={"width": w, "height": h},
                                    is_mobile=mobile, has_touch=mobile)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.on("request", lambda req: errors.append(req.url) if req.url != source else None)
            page.on("websocket", lambda socket: errors.append(socket.url))
            page.goto(source)
            expect(page.locator("main")).to_be_visible()
            layout(page)
            if mobile:
                touch(page, native)
            else:
                inspect(page, native)
                retry(page, native)
            page.context.close()
        assert not errors, errors
        page = browser.new_page(offline=True)
        page.add_init_script("window.WebAssembly = undefined")
        page.goto(source)
        expect(page.locator("#boot")).to_contain_text("Could not open")
        expect(page.locator("main")).to_be_hidden()
        print("Offline ledge controls, contact, JSON, terrain, jump rules, recovery, keyboard and touch passed in Chrome", browser.version)
        browser.close()


if __name__ == "__main__":
    main()
