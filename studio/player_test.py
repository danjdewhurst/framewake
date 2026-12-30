"""Exercise the packaged game in offline Chrome. Requires Playwright for Python."""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def load_game(browser, width, height, touch, errors):
    context = browser.new_context(
        viewport={"width": width, "height": height},
        offline=True, has_touch=touch, is_mobile=touch,
    )
    page = context.new_page()
    page.set_default_timeout(5000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: errors.append(req.url) if req.url.startswith("http") else None)
    page.goto(Path("target/crossing.html").resolve().as_uri())
    expect(page.locator("#primary")).to_have_text("Start run")
    return page


def check_layout(page):
    assert page.evaluate("""() => {
        const body = document.documentElement
        const visible = [...document.querySelectorAll("button")].filter(el => el.offsetWidth)
        return body.scrollWidth <= innerWidth && body.scrollHeight <= innerHeight + 1 &&
            visible.every(el => {
                const r = el.getBoundingClientRect()
                return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight &&
                    el.contains(document.elementFromPoint(r.left+r.width/2, r.top+r.height/2))
            })
    }""")


def restart_replay(page):
    expect(page.locator("#clock")).not_to_have_text("0:00.00")
    page.keyboard.press("p")
    expect(page.locator("#result")).to_have_text("Paused")
    expect(page.locator("#watch")).to_have_text("Restart")
    # Read the result in the same task, before the browser advances a frame.
    clock = page.locator("#watch").evaluate("""button => {
        button.click()
        return document.getElementById("clock").textContent
    }""")
    assert clock == "0:00.00"
    expect(page.locator("#mode")).to_have_text("Replay")
    expect(page.locator("#primary")).to_have_text("Pause")


def simultaneous_touch(page, path):
    # Exercise the browser's pointer capture, including cancellation while
    # both fingers are still down. Retain the jump and release the direction.
    session = page.context.new_cdp_session(page)

    def point(mask):
        box = page.locator(f"[data-mask='{mask}']").bounding_box()
        return {"x": box["x"] + box["width"]/2, "y": box["y"] + box["height"]/2, "id": mask}

    session.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [point(2), point(4)]})
    page.wait_for_function("document.querySelectorAll('#pad .pressed').length === 2")
    clock = page.locator("#clock").text_content()
    expect(page.locator("#clock")).not_to_have_text(clock)
    session.send("Input.dispatchTouchEvent", {"type": "touchCancel", "touchPoints": []})
    expect(page.locator("#pad .pressed")).to_have_count(0)
    clock = page.locator("#clock").text_content()
    expect(page.locator("#clock")).not_to_have_text(clock)
    page.keyboard.press("p")
    with page.expect_download() as download:
        page.locator("#saveRun").tap()
    download.value.save_as(path)
    masks = json.loads(path.read_bytes())["inputs"]
    assert masks.count(6) == 1 and masks[-1] == 0, masks
    session.detach()


def main():
    errors = []
    with sync_playwright() as p, TemporaryDirectory() as tmp:
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        page = load_game(browser, 1280, 800, False, errors)
        check_layout(page)
        page.locator("#audio").click()
        expect(page.locator("#audio")).to_have_attribute("aria-pressed", "true")
        page.locator("#watch").click()
        expect(page.locator("#mode")).to_have_text("Replay")
        restart_replay(page)
        expect(page.locator("#result")).to_have_text("Beacon reached", timeout=15000)
        expect(page.locator("#detail")).to_contain_text("341 ticks")
        with page.expect_download() as download:
            page.locator("#saveRun").click()
        demo = Path(tmp) / "demo.json"
        download.value.save_as(demo)
        assert len(json.loads(demo.read_bytes())["inputs"]) == 341
        page.keyboard.down("ArrowRight")
        expect(page.locator("#result")).to_have_text("Overboard!")
        page.keyboard.up("ArrowRight")
        expect(page.locator("#detail")).to_contain_text("39 ticks")
        with page.expect_download() as download:
            page.locator("#saveRun").click()
        path = Path(tmp) / "attempt.json"
        download.value.save_as(path)
        doc = json.loads(path.read_bytes())
        assert doc["inputs"] == [2] * 39
        page.locator("#watch").click()
        restart_replay(page)
        expect(page.locator("#detail")).to_contain_text("Replay · 39 ticks")
        page.keyboard.press("r")
        expect(page.locator("#mode")).to_have_text("Live")
        page.keyboard.down("Space")
        expect(page.locator("#clock")).to_have_text(re.compile(r"^0:0\d\.[1-9]"))
        page.keyboard.up("Space")
        page.keyboard.press("p")
        expect(page.locator("#primary")).to_have_text("Resume")
        with page.expect_download() as download:
            page.locator("#saveRun").click()
        download.value.save_as(path)
        masks = json.loads(path.read_bytes())["inputs"]
        assert sum(bool(mask & 4) for mask in masks) == 1
        page.locator("#primary").click()
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        expect(page.locator("#result")).to_have_text("Paused")
        expect(page.locator("#message")).to_be_empty()
        page.locator("#primary").click()
        expect(page.locator("#primary")).to_have_text("Pause")
        page.reload()
        expect(page.locator("#primary")).to_have_text("Start run")
        assert json.loads(path.read_bytes())["inputs"] == masks
        page.context.close()
        for width, height in [(280, 210), (320, 568), (390, 844), (844, 390), (640, 360), (768, 1024)]:
            page = load_game(browser, width, height, True, errors)
            check_layout(page)
            page.locator("#primary").tap()
            check_layout(page)
            page.locator("[data-mask='4']").tap()
            expect(page.locator("#clock")).to_have_text(re.compile(r"^0:0\d\.[1-9]"))
            box = page.locator("#primary").bounding_box()
            center = (box["x"] + box["width"]/2, box["y"] + box["height"]/2)
            page.touchscreen.tap(*center)
            expect(page.locator("#result")).to_have_text("Paused")
            check_layout(page)
            # A second tap in the same place must resume, never discard inputs.
            page.touchscreen.tap(*center)
            expect(page.locator("#primary")).to_have_text("Pause")
            page.keyboard.press("p")
            expect(page.locator("#result")).to_have_text("Paused")
            with page.expect_download() as download:
                page.locator("#saveRun").tap()
            download.value.save_as(path)
            assert 4 in json.loads(path.read_bytes())["inputs"]
            if width in (390, 844):
                page.locator("#watch").tap()
                simultaneous_touch(page, path)
            page.context.close()
        print("Offline player passed keyboard, recording, replay, pause, audio and touch checks in Chrome", browser.version)
        browser.close()
    assert not errors, errors


if __name__ == "__main__":
    main()
