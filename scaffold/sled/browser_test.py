"""Use a generated project in offline Chrome, in Studio and as an exported page.

First run scaffold/sled/check.sh with a new directory. Pass that directory here.
"""

import argparse
import json
from pathlib import Path
import re

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]


def overflow(page, selector):
    return page.locator(selector).evaluate("""root => [root, ...root.querySelectorAll(
        "div, section, nav, header, main, p, button, table, fieldset")]
        .filter(n => n.clientWidth && n.scrollWidth > n.clientWidth + 2).map(n => [n.id, n.className])""")


def studio(page, out, press, capture, small):
    find = page.locator
    notice, games, at = find("#deskNotice"), find("#deskGames"), find("#deskAt")

    def choose(control, file):
        with page.expect_file_chooser() as chooser:
            press(control)
        chooser.value.set_files(file)

    def refuse(file, reason):
        choose("#deskOpen", file)
        expect(notice).to_contain_text(reason)
        expect(games.locator("option")).to_have_count(count)
        expect(games).to_have_value(selected)
        expect(at).to_have_value("71")
        expect(find("#deskPending")).to_contain_text("Staged")

    def data(name, content):
        return {"name": name, "mimeType": "application/octet-stream", "buffer": content}

    page.goto((ROOT / "target/framewake.html").as_uri())
    expect(find("#tick")).to_have_value("38")
    if small:
        press("#projectMenu")
        press("#menuProjects")
    else:
        press("#browseProjects")
    expect(games.locator("option")).to_have_text([re.compile("Mote"), re.compile("Crossing"), re.compile("Fernway")])
    games.select_option("1")
    find("#deskScrub").fill("71")
    press("#deskButtons button:first-child")
    count, selected = 3, "1"

    # Every refusal keeps the open project, its boundary and staged input.
    module = (out / "sled.wasm").read_bytes()
    builtin = (ROOT / "target/studio.wasm").read_bytes()
    refuse(out / "demo.fwrn", "Game 1000 is not open")
    refuse(out / "report/report.json", "Game 1000 is not open")
    refuse(data("cut.wasm", module[:5000]), "not a complete WebAssembly module")
    refuse(data("other.wasm", builtin), "This is not a Framewake game module")
    refuse(data("empty.wasm", b""), "up to 16 MiB")
    refuse(data("large.wasm", b"\0asm" + bytes(16 << 20)), "up to 16 MiB")
    capture("refused")

    # Only a .wasm name can start a program. Other names are always data.
    page.evaluate("""() => {
        window.compiled = 0
        for (const name of ["compile", "instantiate"]) {
            const native = WebAssembly[name]
            WebAssembly[name] = (...args) => { ++window.compiled; return native.apply(WebAssembly, args) }
        }
    }""")
    for name, reason in [("sled.fwrn", "Incompatible or damaged project"), ("sled.fwcase", "Missing evidence"),
                         ("sled.json", "suite report"), ("sled", "Incompatible or damaged project")]:
        refuse(data(name, module), reason)
    assert page.evaluate("window.compiled") == 0

    # A game that passes every check can still fail to draw. Studio then
    # removes it and returns to the open project.
    title = page.title()
    radius = find("#deskField11")
    radius.fill("13")
    page.evaluate("""() => {
        const draw = CanvasRenderingContext2D.prototype.putImageData
        CanvasRenderingContext2D.prototype.putImageData = function () {
            CanvasRenderingContext2D.prototype.putImageData = draw
            throw new Error("No canvas")
        }
    }""")
    refuse(out / "sled.wasm", "Studio cannot show Sled")
    assert page.title() == title and "Mote" in title
    expect(radius).to_have_value("13")
    expect(find("#deskApply")).to_be_enabled()
    press("#deskReset")
    expect(radius).to_have_value("8")
    expect(find("#deskName")).not_to_have_text("Night run")

    choose("#deskOpen", out / "sled.wasm")
    expect(notice).to_contain_text("Sled opened from your module")
    expect(games).to_have_value("1000")
    expect(games.locator("option")).to_have_count(4)
    expect(find("#deskButtons button")).to_have_text([re.compile("Push"), re.compile("Brake")])
    games.select_option("1")
    expect(at).to_have_value("71")
    expect(find("#deskPending")).to_contain_text("Staged")
    count = 4
    refuse(out / "sled.wasm", "Game 1000 is already open as Sled")

    choose("#deskOpen", out / "slick.fwtrial")
    expect(at).to_have_value("16")
    if small and find("#deskJump").is_visible():
        press('#deskJump [aria-controls="deskCompare"]')
    press("#deskExplain")
    expect(find("#deskExplanation")).to_be_visible()
    expect(find("#deskExplanation")).to_contain_text("SlowedYesNo")
    assert not overflow(page, "#projectDesk"), overflow(page, "#projectDesk")
    capture("explain")
    with page.expect_download() as download:
        press("#deskExport")
    native = json.loads((out / "evidence.json").read_bytes())["data"]
    shown = json.loads(download.value.path().read_bytes())["data"]
    for side in ("original", "trial"):
        assert shown[side]["explanation"] == native[side]["explanation"]
        assert shown[side]["state"]["rows"] == native[side]["state"]["rows"]
    with page.expect_download() as download:
        press("#deskSave")
    assert download.value.path().read_bytes() == (out / "slick.fwtrial").read_bytes()

    choose("#deskOpen", out / "report/report.json")
    first = json.loads((out / "report/report.json").read_bytes())["cases"][0]["first"]
    expect(at).to_have_value(str(first["tick"]))
    expect(find("#deskCounts")).to_have_text("0 passed · 1 failed · 0 missing")
    expect(find("#deskMismatch")).to_contain_text("Coast left")
    assert not overflow(page, "#projectDesk"), overflow(page, "#projectDesk")
    capture("failure")
    press("#deskBack")

    press("#exportMenu")
    press("#profileOpen")
    choose("#profileImport", out / "game.fwkit")
    expect(find("#profileTitle")).to_have_text("Night run")
    expect(find("#profileGames input")).to_have_count(1)
    expect(page.get_by_role("checkbox", name="sled", exact=True)).to_be_checked()
    find("#profileSelect").select_option(label="page")
    expect(find("#profileStart")).to_have_value("sled")
    assert not overflow(page, "#profileDialog"), overflow(page, "#profileDialog")
    capture("presets")
    with page.expect_download() as download:
        press("#profileExport")
    assert download.value.path().read_bytes() == (out / "sled.html").read_bytes()


def toolbar(page, out):
    # The editor's own Open button takes the same module.
    page.goto((ROOT / "target/framewake.html").as_uri())
    expect(page.locator("#tick")).to_have_value("38")
    page.evaluate("""() => {
        const {compile} = WebAssembly
        window.compiled = 0
        WebAssembly.compile = data => { ++window.compiled; return compile.call(WebAssembly, data) }
    }""")
    with page.expect_file_chooser() as chooser:
        page.click("#open")
    chooser.value.set_files({"name": "sled.fwrn", "mimeType": "application/octet-stream",
                             "buffer": (out / "sled.wasm").read_bytes()})
    expect(page.locator("#notice")).to_contain_text("Incompatible or damaged project")
    expect(page.locator("#projectDesk")).to_be_hidden()
    assert page.evaluate("window.compiled") == 0
    for name in ("sled.wasm", "slick.fwtrial"):
        with page.expect_file_chooser() as chooser:
            page.click("#open")
        chooser.value.set_files(out / name)
        expect(page.locator("#projectDesk")).to_be_visible()
        if name == "sled.wasm":
            expect(page.locator("#deskGames")).to_have_value("1000")
            page.click("#deskBack")
        else:
            expect(page.locator("#deskAt")).to_have_value("16")


def delayed(page, out):
    # A module check changes nothing if a take or a dialog starts before it
    # ends, even when that take or dialog is over again.
    for begin, end in (("#take", None), ("#help", None), ("#take", "#discard"), ("#help", "#instructions button")):
        page.goto((ROOT / "target/framewake.html").as_uri())
        expect(page.locator("#tick")).to_have_value("38")
        title = page.title()
        page.evaluate("""() => {
            const {compile, instantiate} = WebAssembly
            window.loaded = 0
            WebAssembly.instantiate = async (...args) => {
                const result = await instantiate.apply(WebAssembly, args)
                ++window.loaded
                return result
            }
            WebAssembly.compile = async data => {
                window.waiting = true
                await new Promise(done => { window.release = done })
                return compile.call(WebAssembly, data)
            }
        }""")
        with page.expect_file_chooser() as chooser:
            page.click("#open")
        chooser.value.set_files(out / "sled.wasm")
        page.wait_for_function("() => window.waiting")
        page.click(begin)
        if end:
            page.locator(end).first.click()
        before = page.evaluate("window.loaded")
        page.evaluate("window.release()")
        # The check loads the module twice. No timer or I/O follows that, so
        # a later task runs after the import has finished or stopped.
        page.wait_for_function("n => window.loaded === n + 2", arg=before)
        page.evaluate("() => new Promise(done => setTimeout(done, 0))")
        expect(page.locator("#projectDesk")).to_be_hidden()
        expect(page.locator("#deskGames option")).to_have_count(3)
        assert page.title() == title


def capacity(page, out):
    # A file that fails to draw must not use up one of the eight places.
    page.goto((ROOT / "target/framewake.html").as_uri())
    expect(page.locator("#tick")).to_have_value("38")
    page.click("#browseProjects")
    games = page.locator("#deskGames")

    def choose(name):
        with page.expect_file_chooser() as chooser:
            page.click("#deskOpen")
        chooser.value.set_files(out / name)

    choose("sled.wasm")
    expect(games).to_have_value("1000")
    places = games.locator("option").count()
    for _ in range(9):
        page.evaluate("""() => {
            const draw = CanvasRenderingContext2D.prototype.putImageData
            CanvasRenderingContext2D.prototype.putImageData = function () {
                CanvasRenderingContext2D.prototype.putImageData = draw
                throw new Error("No canvas")
            }
        }""")
        choose("slick.fwtrial")
        expect(page.locator("#deskNotice")).to_have_text("No canvas")
        expect(games.locator("option")).to_have_count(places)
        expect(games).to_have_value("1000")
        page.evaluate("document.querySelector('#deskNotice').textContent = ''")
    for count in range(1, 9):
        choose("slick.fwtrial")
        expect(games).to_have_value(f"file{count}")
    choose("slick.fwtrial")
    expect(page.locator("#deskNotice")).to_contain_text("Eight files are open")


def explanations(page):
    # Names that the built-in games use have no special meaning in another game.
    source = (ROOT / "studio/project_inspector.mjs").read_text()
    page.goto("about:blank")
    texts = page.evaluate("""source => {
        const make = (tag, text) => Object.assign(document.createElement(tag), text === undefined ? {} : {textContent: text})
        const explain = new Function("make", source + "; return projectExplanation")(make)
        const scene = {version: {game: 1000}, buttons: ["Go"], events: []}
        return [{lamps: 3, support: "ground"}, {support: null, "": {"": 1}}, {lamps: null}, {}, null, 7].map(decision => {
            const state = {summary: null, rows: []}
            const step = {boundary: 1, input: 0, events: [], status: "Ready", changes: [], decision}
            const box = document.createElement("div")
            box.append(explain({scene, boundary: 0, selection: {trial: false, pending: null},
                original: {state, explanation: step}, trial: null, changed_pixels: null}, new Map()))
            return [...box.querySelectorAll("tbody tr")].map(line => [...line.cells].map(c => c.textContent).join(": "))
        })
    }""", source)
    shown = [[line for line in lines if not line.startswith(("Played input", "Events", "Result"))] for lines in texts]
    assert shown == [["Lamps: 3", "Support: ground"], ["Support: None", "(no name) · (no name): 1"],
                     ["Lamps: None"], [], [], []], shown


def frames(browser, out):
    # Drive the exported page with a fake display at several refresh rates.
    counts = []
    for rate in (60, 90, 144):
        page = browser.new_page()
        page.add_init_script("""
            window.queue = new Map()
            let next = 1
            window.requestAnimationFrame = f => { queue.set(next, f); return next++ }
            window.cancelAnimationFrame = id => queue.delete(id)
            window.present = ms => { const due = [...queue.values()]; queue.clear(); for (const f of due) f(ms) }
        """)
        page.goto((out / "sled.html").as_uri())
        expect(page.locator("#take")).to_be_enabled()
        assert page.evaluate("""() => {
            for (let i = 0; i < 5; ++i) document.getElementById("take").click()
            document.getElementById("play").click()
            document.getElementById("play").click()
            return queue.size
        }""") == 1
        counts.append(page.evaluate("""rate => {
            for (let i = 0; i <= rate/2; ++i) present(1000.1 + i*1000/rate)
            return [queue.size, document.getElementById("at").textContent]
        }""", rate))
        page.close()
    # Half a second is exactly 30 ticks.
    assert all(item[0] == 1 and item[1].startswith("Live · 30 /") for item in counts), counts


def player(page, out, press, capture, small):
    find = page.locator
    page.goto((out / "sled.html").as_uri())
    at, note, push = find("#at"), find("#note"), find("#pad button").first
    expect(find("#title")).to_have_text("Night run")
    press("#check")
    expect(note).to_have_text("Verified boundaries 0–65 of sled")
    with page.expect_download() as download:
        press("#trace")
    assert download.value.path().read_bytes() == (out / "trace.jsonl").read_bytes()
    expect(find("#pad")).to_be_hidden()
    press("#reset")
    press("#step")
    expect(at).to_have_text("Recording · 1 / 65")

    def boundary():
        return int(re.search(r"\d+", at.text_content()).group())

    def frame():
        return find("canvas").evaluate("c => c.toDataURL()")

    # Control starts a new run. The recording stays as it was.
    press("#take")
    expect(at).to_contain_text("Live")
    expect(push).to_be_visible()
    before = frame()
    if small:
        box = push.bounding_box()
        touch = page.context.new_cdp_session(page)
        point = {"x": box["x"] + box["width"]/2, "y": box["y"] + box["height"]/2}
        touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [point]})
        expect(push).to_have_attribute("aria-pressed", "true")
        page.wait_for_function("before => document.querySelector('canvas').toDataURL() !== before", arg=before)
        touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    else:
        page.keyboard.down("ArrowRight")
        expect(push).to_have_attribute("aria-pressed", "true")
        page.wait_for_function("before => document.querySelector('canvas').toDataURL() !== before", arg=before)
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        held = boundary()
        expect(find("#play")).to_have_text("Play")
        expect(push).to_have_attribute("aria-pressed", "false")
        page.wait_for_timeout(200)
        assert boundary() == held
        page.keyboard.up("ArrowRight")
        press("#play")
        # Releasing a key counts even with a modifier down.
        page.keyboard.down("ArrowRight")
        page.keyboard.down("Control")
        page.keyboard.up("ArrowRight")
        expect(push).to_have_attribute("aria-pressed", "false")
        page.keyboard.down("ArrowRight")
        expect(push).to_have_attribute("aria-pressed", "false")
        page.keyboard.up("ArrowRight")
        page.keyboard.up("Control")
        # A pointer and a key can hold one button. The last one releases it.
        push.hover()
        page.mouse.down()
        page.keyboard.down("ArrowRight")
        page.keyboard.up("ArrowRight")
        expect(push).to_have_attribute("aria-pressed", "true")
        page.mouse.up()
        expect(push).to_have_attribute("aria-pressed", "false")
        # Losing focus also clears a button that was held while paused.
        press("#play")
        page.keyboard.down("ArrowRight")
        expect(push).to_have_attribute("aria-pressed", "true")
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        expect(push).to_have_attribute("aria-pressed", "false")
        page.keyboard.up("ArrowRight")
        press("#play")
    expect(push).to_have_attribute("aria-pressed", "false")
    capture("player")
    assert not overflow(page, "body"), overflow(page, "body")
    press("#check")
    expect(note).to_have_text("Verified boundaries 0–65 of sled")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    out = args.results.resolve(strict=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        for name, width, height, small in [("desktop", 1366, 830, False), ("phone", 390, 844, True),
                                           ("landscape", 844, 390, True)]:
            with browser.new_context(viewport={"width": width, "height": height}, has_touch=small,
                                     is_mobile=small, offline=True) as context:
                page = context.new_page()
                page.set_default_timeout(15000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

                def press(selector):
                    page.locator(selector).tap() if small else page.locator(selector).click()

                def capture(view):
                    if args.captures:
                        args.captures.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=args.captures / f"{view}-{name}.png")

                if name != "landscape":
                    studio(page, out, press, capture, small)
                if name == "desktop":
                    toolbar(page, out)
                    delayed(page, out)
                    capacity(page, out)
                    explanations(page)
                    frames(browser, out)
                player(page, out, press, capture, small)
                assert not errors, errors
                print(f"{name}: passed")
        browser.close()


if __name__ == "__main__":
    main()
