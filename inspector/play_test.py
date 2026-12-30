"""Exercise the standalone offline page in Chrome. Optionally save synthetic captures."""
import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright


URL = Path("target/inspector.html").resolve().as_uri()


def check(browser, width, height, touch, captures):
    context = browser.new_context(offline=True, has_touch=touch, viewport=dict(width=width, height=height))
    page = context.new_page()
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type in ("error", "warning") else None)
    page.goto(URL)
    assert page.url == URL and page.title() == "State inspector · Framewake"
    expect(page.locator("main")).to_be_visible()
    canvas = page.locator("canvas")

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def choose(name):
        control = button(name)
        control.tap() if touch else control.click()

    def pick(x, y):
        frame = canvas.bounding_box()
        scale = frame["width"] / int(canvas.get_attribute("width"))
        pos = dict(x=x*scale, y=y*scale)
        canvas.tap(position=pos) if touch else canvas.click(position=pos)

    def capture(name):
        page.evaluate("window.scrollTo(0, 0)")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if captures:
            page.screenshot(path=captures / f"After-{name}-{width}.png", full_page=True)

    def frame():
        return canvas.evaluate("c => c.toDataURL()")

    def report():
        with page.expect_download() as download:
            choose("Save JSON")
        return json.loads(download.value.path().read_text())

    expect(page.locator("#branch")).to_have_text("Mote · Original")
    original = frame()
    x, y = page.get_by_label("Position X", exact=True), page.get_by_label("Position Y", exact=True)
    expect(x).to_have_value("60")
    expect(y).to_have_value("96")
    capture("Mote")
    x.fill("80")
    background = context.new_page()
    background.bring_to_front()
    page.bring_to_front()
    background.close()
    expect(x).to_have_value("80")
    expect(page.locator("#at")).to_have_text("18")
    y.fill("173")
    choose("Lantern 1")
    expect(button("Save JSON")).to_be_disabled()
    choose("Apply 2 edits")
    expect(page.locator("#name")).to_have_text("Spirit")
    expect(page.locator("#notice")).to_contain_text("8 to 172")
    expect(y).to_be_focused()
    expect(button("Step")).to_be_disabled()
    assert frame() == original
    choose("Clear edits")
    expect(x).to_have_value("60")
    expect(y).to_have_value("96")
    x.fill("80")
    y.fill("76")
    pick(176, 136)
    expect(page.locator("#name")).to_have_text("Lantern 2")
    page.get_by_role("checkbox", name="Lit").check()
    choose("Crossing")
    choose("Mote")
    choose("Apply 3 edits")
    expect(page.locator("#branch")).to_have_text("Mote · Trial")
    expect(page.locator("#seek")).to_be_disabled()
    assert frame() != original
    choose("Step")
    choose("Lantern 1")
    expect(page.get_by_role("checkbox", name="Lit")).to_be_checked()
    result = report()
    assert result["trial"] and result["at"]["boundary"] == 19 and len(result["original"]) == 4
    choose("Spirit")
    expect(x).to_have_value("82")
    expect(y).to_have_value("74")
    capture("Mote-trial")

    choose("Crossing")
    pick(200, 210)
    expect(page.locator("#name")).to_have_text("Landing pier")
    expect(page.get_by_label("Width", exact=True)).to_have_text("96")
    expect(button("Apply edits")).to_be_hidden()
    button("Courier").press("Enter")
    grace = page.get_by_label("Jump grace")
    expect(grace).to_have_value("3")
    grace.fill("0")
    grace.press("Enter")
    expect(page.locator("#branch")).to_have_text("Crossing · Trial")
    for _ in range(3):
        choose("Step")
    expect(page.locator("#at")).to_have_text("30")
    expect(y).to_have_text("190")
    expect(page.get_by_label("Jumped", exact=True)).to_have_text("false")
    expect(page.get_by_label("Original 177", exact=True)).to_be_visible()
    capture("Crossing-trial")
    choose("+10 ticks")
    expect(page.locator("#at")).to_have_text("39")
    expect(button("Step")).to_be_disabled()
    expect(page.locator("#outcome")).to_have_text("Fell")
    choose("Discard trial")
    expect(page.locator("#at")).to_have_text("27")
    expect(grace).to_have_value("3")
    slider = page.locator("#seek")
    for _ in range(3):
        slider.press("ArrowRight")
    expect(y).to_have_text("177")
    expect(page.get_by_label("Jumped", exact=True)).to_have_text("true")
    slider.press("End")
    expect(page.locator("#outcome")).to_have_text("Arrived")
    expect(page.locator("#at")).to_have_text("341")
    choose("Mote")
    choose("Discard trial")
    assert frame() == original
    expect(page.locator("#at")).to_have_text("18")
    expect(button("Step")).to_be_enabled()
    assert not errors, errors
    context.close()
    print(f"Chrome {width}×{height}, touch={touch}, selection, edits, comparison, download and discard passed")


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) == 2 else None
    if dest:
        dest.mkdir()
    with sync_playwright() as driver:
        chrome = driver.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        for size in [(1366, 850, False), (390, 844, True), (320, 660, True)]:
            check(chrome, *size, dest)
        chrome.close()
