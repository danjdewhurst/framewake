"""Offline product test. Run from the repository root after building Studio."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def fetch(page, action, dest):
    if action != "save":
        page.locator("#exportMenu").click()
    with page.expect_download() as download:
        page.locator("#" + action).click()
    download.value.save_as(dest)
    return dest.read_bytes()


def number(page, selector, value):
    field = page.locator(selector)
    field.fill(str(value))
    field.press("Enter")


def test_workflow(page, tmp):
    def click(selector):
        page.locator("#" + selector).click()

    def tick(n):
        expect(page.locator("#tick")).to_have_value(str(n))

    def load(path):
        with page.expect_file_chooser() as chooser:
            click("open")
        chooser.value.set_files(path)

    tick(38)
    expect(page.locator("#px")).to_have_text("162")
    expect(page.locator("#py")).to_have_text("133")
    expect(page.locator("#aEnd")).to_contain_text("Fell · 39")
    expect(page.locator("#bEnd")).to_contain_text("Arrived · 341")
    click("ghost")
    expect(page.locator("#other")).to_be_visible()
    frame = fetch(page, "picture", tmp / "jump.png")
    assert frame == Path("docs/crossing.png").read_bytes()
    click("end")
    tick(341)
    expect(page.locator("#other")).to_be_hidden()
    click("original")
    tick(39)
    expect(page.locator("#rule-grace")).to_be_disabled()
    page.locator("#events button").first.click()
    tick(28)
    expect(page.locator("#pose")).to_have_text("Airborne")
    page.locator("#events button").last.click()
    tick(30)
    expect(page.locator("#py")).to_have_text("190")
    click("trial")
    tick(30)
    expect(page.locator("#py")).to_have_text("177")
    click("prev")
    tick(29)
    expect(page.locator("#jump")).to_have_class("active")
    click("next")
    tick(30)

    # Change a rule in the trial, keeping the complete raw button stream.
    number(page, "#rule-grace", 0)
    expect(page.locator("#bEnd")).to_have_text("Fell · 39")
    expect(page.locator("#events")).to_contain_text("Worlds match")
    trial = json.loads(fetch(page, "recording", tmp / "fall.json"))
    assert trial["rules"]["grace"] == 0 and len(trial["inputs"]) == 341
    click("undo")
    expect(page.locator("#rule-grace")).to_have_value("3")
    click("redo")
    expect(page.locator("#rule-grace")).to_have_value("0")
    click("undo")
    click("inputTab")
    click("prevJump")
    tick(29)
    page.get_by_role("button", name="Jump at tick 29", exact=True).click()
    expect(page.locator("#bEnd")).to_have_text("Fell · 39")
    number(page, "#logTick", 340)
    expect(page.locator("#logHint")).to_contain_text("after the run ended")
    page.get_by_role("button", name="Jump at tick 340", exact=True).click()
    project = json.loads(fetch(page, "save", tmp / "both.fw.json"))
    assert project["trial"]["inputs"][340] == 6
    assert project["trial"]["inputs"][29] == 2
    assert project["original"]["inputs"][29] == 6
    assert project["original"]["inputs"][340] == 2
    click("undo")
    click("undo")
    expect(page.locator("#bEnd")).to_have_text("Arrived · 341")

    # All-or-nothing loading and an independent live branch from tick 29.
    invalid = tmp / "bad.json"
    invalid.write_text(json.dumps({**project, "original": {}}))
    load(invalid)
    expect(page.locator("#notice")).to_have_class("error")
    expect(page.locator("#bEnd")).to_have_text("Arrived · 341")
    load(tmp / "both.fw.json")
    expect(page.locator("#bEnd")).to_have_text("Fell · 39")
    click("undo")
    number(page, "#tick", 29)
    click("take")
    expect(page.locator("#liveTools")).to_be_visible()
    expect(page.locator("#undo")).to_be_disabled()
    page.keyboard.press("Escape")
    tick(29)
    expect(page.locator("#liveTools")).to_be_hidden()
    click("take")
    expect(page.locator("#keep")).to_be_enabled()
    click("keep")
    latest = json.loads(fetch(page, "save", tmp / "take.fw.json"))
    assert latest["trial"]["inputs"][:29] == [2] * 29
    assert latest["trial"]["inputs"][29] == 0
    assert latest["original"] == project["original"]
    click("undo")
    expect(page.locator("#bEnd")).to_have_text("Arrived · 341")

    # Move a supported pier and reject a removal that leaves spawn in air.
    click("sceneTab")
    expect(page.locator("#overlay")).to_be_visible()
    click("remove")
    expect(page.locator("#notice")).to_have_class("error")
    expect(page.locator("#objects button")).to_have_count(11)
    box = page.locator("#overlay").bounding_box()
    scale = box["width"] / 480
    x, y = box["x"] + 60 * scale, box["y"] + 210 * scale
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + scale * 8, y + scale * 4, steps=4)
    page.mouse.up()
    scene = json.loads(fetch(page, "recording", tmp / "moved.json"))
    assert scene["spawn"] == {"x": 56, "y": 188}
    assert scene["solids"][0] == {"x": 8, "y": 204, "width": 132, "height": 22}
    click("undo")
    click("add")
    expect(page.locator("#objects button")).to_have_count(12)
    click("remove")
    expect(page.locator("#objects button")).to_have_count(11)
    click("inspectTab")

    exported = fetch(page, "timelineFile", tmp / "run.fwtl")
    assert exported[:4] == b"FWTL"
    number(page, "#rule-grace", 0)
    fetch(page, "game", tmp / "game.html")
    page.goto((tmp / "game.html").as_uri())
    click("watch")
    expect(page.locator("#result")).to_have_text("Overboard!")
    expect(page.locator("#detail")).to_contain_text("39 ticks")


def main():
    url = Path("target/framewake.html").resolve().as_uri()
    errors = []
    with sync_playwright() as p, TemporaryDirectory() as tmp:
        browser = p.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        context = browser.new_context(offline=True, viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.set_default_timeout(4000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: errors.append(req.url) if req.url.startswith("http") else None)
        page.goto(url)
        test_workflow(page, Path(tmp))
        assert not errors, errors
        print("Offline editing, replay, branching, undo, load and export passed in Chrome", browser.version)
        browser.close()


if __name__ == "__main__":
    main()
