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
    expect(games.locator("option")).to_have_text([re.compile("Mote"), re.compile("Crossing")])
    games.select_option("1")
    find("#deskScrub").fill("71")
    press("#deskButtons button:first-child")
    count, selected = 2, "1"

    # Every refusal keeps the open project, its boundary and staged input.
    module = (out / "sled.wasm").read_bytes()
    builtin = (ROOT / "target/studio.wasm").read_bytes()
    refuse(out / "demo.fwrn", "Game 1000 is not open")
    refuse(out / "report/report.json", "Game 1000 is not open")
    refuse(data("cut.wasm", module[:5000]), "not a complete WebAssembly module")
    refuse(data("other.wasm", builtin), "This is not a Framewake game module")
    refuse(data("empty.wasm", b""), "not a game module")
    refuse(data("large.wasm", b"\0asm" + bytes(16 << 20)), "up to 16 MiB")
    capture("refused")

    choose("#deskOpen", out / "sled.wasm")
    expect(notice).to_contain_text("Sled opened from your module")
    expect(games).to_have_value("1000")
    expect(games.locator("option")).to_have_count(3)
    expect(find("#deskButtons button")).to_have_text([re.compile("Push"), re.compile("Brake")])
    games.select_option("1")
    expect(at).to_have_value("71")
    expect(find("#deskPending")).to_contain_text("Staged")
    count = 3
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
                player(page, out, press, capture, small)
                assert not errors, errors
                print(f"{name}: passed")
        browser.close()


if __name__ == "__main__":
    main()
