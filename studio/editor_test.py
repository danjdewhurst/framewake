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


def test_files_and_keys(page, tmp):
    def shortcut_save():
        with page.expect_download() as download:
            page.keyboard.press("Control+s")
        path = tmp / "shortcut.fw.json"
        download.value.save_as(path)
        return json.loads(path.read_bytes())

    def upload(name, data):
        with page.expect_file_chooser() as chooser:
            page.locator("#open").click()
        chooser.value.set_files({"name": name, "mimeType": "application/json", "buffer": data})

    page.locator("#rule-grace").fill("0")
    failed = shortcut_save()
    assert failed["trial"]["rules"]["grace"] == 0
    page.locator("#undo").click()
    page.locator("#tick").fill("110")
    saved = shortcut_save()
    assert saved["boundary"] == 110 and saved["trial"]["rules"]["grace"] == 3

    # Duplicate input lists must be rejected before JavaScript merges the keys.
    text = json.dumps(saved)
    duplicate = text.replace('"inputs":', '"inputs":[1,1],"inputs":', 1)
    assert text != duplicate
    upload("ambiguous.fw.json", duplicate.encode())
    expect(page.locator("#notice")).to_have_class("error")
    assert shortcut_save() == saved
    name = "a" * 59 + "🌸"
    upload(name + ".json", json.dumps(saved["trial"]).encode())
    expect(page.locator("#name")).to_have_text(name)
    imported = shortcut_save()
    assert imported["name"] == name
    assert imported["original"] == imported["trial"] == saved["trial"]

    # Home moves focus away from the rule button. Space now plays the run.
    page.get_by_role("button", name="Increase jump grace").click()
    page.keyboard.press("Home")
    expect(page.locator("#scrub")).to_be_focused()
    page.keyboard.press("Space")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Pause")
    expect(page.locator("#tick")).not_to_have_value("0")
    page.keyboard.press("Space")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Play")
    expect(page.locator("#rule-grace")).to_have_value("4")


def test_comparison(page, tmp):
    saved = json.loads(fetch(page, "save", tmp / "branches.fw.json"))
    events, summary = page.locator("#events"), page.locator("#interval")
    grace = page.get_by_role("button", name="Grace differs Boundary 28")
    expect(grace.locator("small")).to_have_text("0 → 3")
    expect(grace).to_have_attribute("aria-description", "First courier difference. Original 0. Trial 3.")
    expect(events.locator("button")).to_have_count(4)
    for index, name in enumerate(["Left platform Tick 27", "Grace differs Boundary 28",
                                  "Jump pressed Tick 29", "Position Y differs Boundary 30"]):
        expect(events.locator("button").nth(index)).to_have_accessible_name(name)
    expect(events.locator("button").last.locator("small")).to_have_text("190 → 177")
    grace.press("Enter")
    expect(page.locator("#tick")).to_have_value("28")
    expect(page.locator("#explanation")).to_contain_text("3 ticks of grace")
    page.locator("#original").click()
    expect(page.locator("#explanation")).to_contain_text("Airborne · Falling")
    assert page.locator("#pose").get_attribute("title").startswith("Grace left 0 ·")
    summary.get_by_role("button", name="Last at 39").press("Space")
    expect(page.locator("#tick")).to_have_value("39")
    expect(page.locator("#pose")).to_have_text("Fell")

    def compare(a, b, **edits):
        data = dict(saved, boundary=0, original=dict(saved["original"], inputs=a),
                    trial=dict(saved["trial"], inputs=b, **edits))
        with page.expect_file_chooser() as chooser:
            page.locator("#open").click()
        chooser.value.set_files({"name": "pair.fw.json", "mimeType": "application/json",
                                 "buffer": json.dumps(data).encode()})

    # A controller difference can be the last shared state while both worlds match.
    inputs = saved["trial"]["inputs"]
    compare(inputs[:29], inputs[:28])
    expect(summary).to_have_text("1 boundary differs · 1 extra in Original")
    expect(page.locator("#coverage")).to_have_text("Boundaries 0–28")
    expect(events).to_contain_text("Worlds match")
    expect(grace).to_be_visible()
    expect(summary.locator("button")).to_have_count(0)

    # Neither run has grace. A press in midair only changes the jump buffer.
    compare(inputs[:29] + [2], inputs[:29] + [6], rules=saved["original"]["rules"])
    pending = events.get_by_role("button", name="Jump buffer differs Boundary 30")
    expect(pending.locator("small")).to_have_text("0 → 3")
    expect(events).to_contain_text("Worlds match")
    pending.click()
    expect(page.locator("#tick")).to_have_value("30")

    # Two temporary excursions. The first difference belongs to both reports.
    compare([0] * 6, [2, 1, 0, 2, 1, 0])
    expect(summary).to_have_text("4 boundaries differ · Last at 5")
    expect(page.locator("#coverage")).to_have_text("Boundaries 0–6")
    expect(events.locator("button")).to_have_count(1)
    events.get_by_role("button", name="Position X differs Boundary 1").click()
    expect(page.locator("#tick")).to_have_value("1")
    summary.locator("button").click()
    expect(page.locator("#tick")).to_have_value("5")

    compare([], [], spawn=dict(saved["trial"]["spawn"], x=52))
    expect(page.locator("#coverage")).to_have_text("Boundaries 0–0")
    expect(summary).to_have_text("1 boundary differs")
    expect(events.get_by_role("button", name="Position X differs Boundary 0")).to_be_visible()
    compare([0], [0], beacon={"x": 51, "y": 200})
    outcome = events.get_by_role("button", name="Outcome differs Boundary 1")
    expect(outcome.locator("small")).to_have_text("Playing → Arrived")
    expect(events).to_contain_text("Worlds match")
    outcome.click()
    expect(page.locator("#pose")).to_have_text("Arrived")
    compare([0] * 4, [3] * 4)
    expect(summary).to_have_text("Courier states match")
    expect(events.locator("button span")).to_have_text(["Worlds match"])
    expect(page.locator("#coverage")).to_have_text("Boundaries 0–4")


def test_explanation(page):
    report = page.locator("#explanation")
    page.get_by_role("button", name="Jump pressed Tick 29").click()
    expect(report).to_contain_text("Tick 29 · Right + Jump")
    expect(report).to_contain_text("2 ticks of grace · Jumped on press")
    expect(report).to_contain_text("Boundary 30 · X 138 · Y 177")
    page.locator("#original").click()
    expect(report).to_contain_text("Tick 29 · Right + Jump")
    expect(report).to_contain_text("No ground or grace · No jump")
    expect(report).to_contain_text("Boundary 30 · X 138 · Y 190 · Buffered for 3 ticks")
    expect(page.locator("#coverage")).to_have_text("Boundaries 0–39")
    expect(page.locator("#interval")).to_have_text("12 boundaries differ · Last at 39 · 302 extra in Trial")
    page.keyboard.press("End")
    expect(report).to_contain_text("Final boundary 39")
    expect(report).to_contain_text("Remaining inputs were not played")
    expect(report).not_to_contain_text("Tick 29")
    page.locator("#trial").click()
    page.keyboard.press("End")
    expect(report).to_contain_text("Final boundary 341")
    expect(report).to_contain_text("No next tick")
    page.get_by_role("button", name="Left platform Tick 27").click()
    expect(report).to_contain_text("Tick 28 · Right")
    expect(report).to_contain_text("3 ticks of grace · Falling")
    page.keyboard.press("ArrowLeft")
    expect(report).to_contain_text("Walked off the platform · 3 ticks of grace")
    expect(report).to_contain_text("Boundary 28")
    number(page, "#tick", 49)
    expect(report).to_contain_text("Landed · Y clipped from 10 to 7 px")
    page.keyboard.press("ArrowRight")
    expect(report).to_contain_text("On ground")
    expect(report).not_to_contain_text("clipped")
    number(page, "#tick", 29)
    number(page, "#rule-grace", 0)
    expect(report).to_contain_text("No ground or grace · No jump")
    expect(page.locator("#interval")).to_have_text("Courier states match")
    expect(page.locator("#events .focus")).to_have_count(0)
    page.locator("#undo").click()
    expect(page.locator("#events .focus")).to_have_count(2)
    expect(report).to_contain_text("Jumped on press")
    page.locator("#take").click()
    expect(report).to_have_text("Keep or discard the take to inspect a tick.")
    page.keyboard.press("Escape")
    expect(report).to_contain_text("Jumped on press")
    # Stay on the first platform while checking focus loss and resume.
    number(page, "#tick", 0)
    page.locator("#take").click()
    page.keyboard.down("ArrowLeft")
    expect(page.locator("#liveTag")).to_have_text("Recording")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    expect(page.locator("#liveTag")).to_have_text("Paused")
    page.keyboard.up("ArrowLeft")
    page.locator("#livePause").click()
    expect(page.locator("#liveTag")).to_have_text("Recording")
    page.keyboard.press("Escape")
    expect(page.locator("#tick")).to_have_value("0")
    number(page, "#tick", 29)
    page.keyboard.press("p")
    expect(report).to_have_text("Pause to inspect a tick.")
    page.keyboard.press("p")
    expect(report).to_contain_text("Tick " + page.locator("#tick").input_value() + " ·")

    # A fresh press on the landing tick launches the courier one tick later.
    number(page, "#rule-jump_speed", 1)
    page.locator("#inputTab").click()
    number(page, "#logTick", 0)
    for tick in [0, 2]:
        page.get_by_role("button", name=f"Jump at tick {tick}", exact=True).click()
    page.locator("#inspectTab").click()
    expect(report).to_contain_text("Buffered for 3 ticks")
    page.keyboard.press("ArrowRight")
    expect(report).to_contain_text("Tick 3 · Right")
    expect(report).to_contain_text("On ground · Jumped from buffer")


def test_lower_landing(page):
    # Both endpoints are grounded. The second pier stops a five-pixel drop.
    number(page, "#tick", 1)
    page.locator("#sceneTab").click()
    page.locator("#objects button").nth(3).click()
    page.locator('#coords [name="y"]').fill("205")
    page.locator("#applyShape").click()
    page.locator("#inspectTab").click()
    number(page, "#rule-speed", 64)
    number(page, "#rule-gravity", 10)
    expect(page.locator("#explanation")).to_contain_text("Landed · Y clipped from 10 to 5 px")
    expect(page.locator("#explanation")).to_contain_text("Boundary 2 · X 176 · Y 189")


def test_late_arrival(page, tmp):
    saved = json.loads(fetch(page, "save", tmp / "arrival.fw.json"))
    # The courier reaches only the trial beacon, after a five-digit boundary.
    for side in ("original", "trial"):
        saved[side]["inputs"] = [0] * 9999 + [2]
    saved["trial"]["beacon"] = {"x": 60, "y": 200}
    saved["boundary"] = 9999
    with page.expect_file_chooser() as chooser:
        page.locator("#open").tap()
    chooser.value.set_files({"name": "arrival.fw.json", "mimeType": "application/json",
                             "buffer": json.dumps(saved).encode()})
    row = page.get_by_role("button", name="Outcome differs Boundary 10000")
    expect(row.locator("small")).to_have_text("Playing → Arrived")
    assert row.evaluate("""e => e.offsetHeight <= 56 && e.scrollWidth <= e.clientWidth
        && e.querySelector("span").scrollWidth <= e.querySelector("span").clientWidth""")
    row.tap()
    expect(page.locator("#tick")).to_have_value("10000")
    expect(page.locator("#pose")).to_have_text("Arrived")


def test_audio(page):
    page.locator("#audioTab").click()
    page.locator("#firstCueDiff").click()
    expect(page.locator("#tick")).to_have_value("29")
    original, trial = page.locator("#cuePair article").all()
    expect(original).to_contain_text("No new sound")
    expect(trial).to_contain_text("Jump")
    expect(trial).to_contain_text("6144 samples")
    expect(page.locator("#cueHint")).to_contain_text("23200")
    assert trial.locator("canvas").evaluate("""e => {
        const r = e.getBoundingClientRect(), box = e.parentElement.getBoundingClientRect()
        return r.top >= box.top && r.bottom <= box.bottom && r.left >= box.left && r.right <= box.right
    }""")
    expect(page.locator("#prevCue")).to_be_disabled()
    page.locator("#nextCue").click()
    expect(page.locator("#tick")).to_have_value("49")
    expect(original).to_contain_text("No tick")
    expect(trial).to_contain_text("Wood")
    page.locator("#prevCue").click()
    page.locator("#original").click()
    page.locator("#nextCue").click()
    expect(page.locator("#tick")).to_have_value("38")
    expect(original).to_contain_text("Splash")
    page.locator("#end").click()
    expect(original).to_contain_text("No tick")
    expect(page.locator("#nextCue")).to_be_disabled()
    page.locator("#trial").click()
    page.locator("#inspectTab").click()
    number(page, "#rule-grace", 0)
    page.locator("#audioTab").click()
    expect(page.locator("#firstCueDiff")).to_be_disabled()
    page.locator("#undo").click()
    expect(page.locator("#firstCueDiff")).to_be_enabled()
    page.locator("#take").click()
    expect(page.locator("#audioTab")).to_be_disabled()
    page.locator("#discard").click()
    expect(page.locator("#audioPanel")).to_be_visible()


def test_touch(page, width, height):
    page.locator("#audioTab").tap()
    page.locator("#firstCueDiff").tap()
    expect(page.locator("#tick")).to_have_value("29")
    assert page.locator(".tabs, #audioPanel").evaluate_all("""nodes =>
        nodes.every(e => e.scrollWidth <= e.clientWidth && [...e.querySelectorAll('button')].every(
            b => b.scrollWidth <= b.clientWidth))"""), (width, height)
    page.locator("#inspectTab").tap()
    if width <= 500:
        page.locator("#projectMenu").tap()
        page.locator("#mobileHelp").tap()
        expect(page.locator("#instructions")).to_be_visible()
        page.locator("#instructions button").tap()
    if width <= 820 and width < height:
        page.get_by_role("button", name="Grace differs Boundary 28").tap()
        expect(page.locator("#tick")).to_have_value("28")
        page.locator("#interval button").tap()
        expect(page.locator("#tick")).to_have_value("39")
        assert page.locator("#comparison").evaluate("""e =>
            [e, ...e.querySelectorAll('button, span, small')].every(x => x.scrollWidth <= x.clientWidth)
        """), (width, height)
        page.get_by_role("button", name="Jump pressed Tick 29").tap()
        report = page.locator("#explanation")
        report.scroll_into_view_if_needed()
        expect(report).to_contain_text("2 ticks of grace · Jumped on press")
        assert report.evaluate("""e => {
            const r = e.getBoundingClientRect()
            return r.top >= document.querySelector("#view").getBoundingClientRect().bottom &&
                r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth && e.scrollWidth <= e.clientWidth
        }"""), (width, height)
        page.locator("#events button").first.tap()
        expect(page.locator("#tick")).to_have_value("28")
        screen = page.locator("#view").bounding_box()
        assert 0 <= screen["y"] <= height - screen["height"], screen
    # Begin a take at spawn. The Start button is hidden on narrow phones.
    number(page, "#tick", 0)
    page.locator("#take").tap()
    jump = page.locator("#pad [data-mask='4']")
    before = jump.bounding_box()
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    assert page.evaluate("""() => [...document.querySelectorAll("#liveTools button")].every(button => {
        const r = button.getBoundingClientRect()
        return r.left >= 0 && r.right <= innerWidth + 1 && r.top >= 0 && r.bottom <= innerHeight &&
            button.contains(document.elementFromPoint(r.left + r.width/2, r.top + r.height/2))
    })"""), (width, height)
    page.keyboard.down("ArrowRight")
    expect(page.locator("#liveTag")).to_have_text("Overboard")
    page.keyboard.up("ArrowRight")
    assert jump.bounding_box() == before
    # A late tap must never hit Keep trial after the fall.
    page.touchscreen.tap(before["x"] + before["width"]/2, before["y"] + before["height"]/2)
    expect(page.locator("#liveTools")).to_be_visible()
    page.locator("#discard").tap()
    expect(page.locator("#bEnd")).to_have_text("Arrived · 341")
    expect(page.locator("#aEnd")).to_have_text("Fell · 39")
    expect(page.locator("#tick")).to_have_value("0")


def test_second_pointer(page, tmp):
    before = fetch(page, "recording", tmp / "before.json")
    page.locator("#sceneTab").tap()
    box = page.locator("#overlay").bounding_box()
    scale = box["width"] / 480
    x, y = box["x"] + 60 * scale, box["y"] + 210 * scale

    def drag():
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 8 * scale, y + 4 * scale, steps=4)
        expect(page.locator("#overlay .pending")).to_have_count(1)

    drag()
    page.locator("#objects button").nth(3).tap()
    expect(page.locator("#selected")).to_have_text("Pier 02")
    expect(page.locator("#overlay .pending")).to_have_count(0)
    page.mouse.up()
    assert fetch(page, "recording", tmp / "after.json") == before
    drag()
    page.locator("#inspectTab").tap()
    page.mouse.up()
    assert fetch(page, "recording", tmp / "left.json") == before


def test_pad(page, tmp):
    for mask, key in [(4, "Space"), (4, "Enter"), (4, "tap"), (2, "click")]:
        number(page, "#tick", 29)
        page.locator("#take").tap()
        button = page.locator(f"#pad [data-mask='{mask}']")
        if key == "tap":
            button.tap()
        elif key == "click":
            button.evaluate("b => b.click()")
        elif key == "Enter":
            button.focus()
            page.keyboard.down(key)
            expect(page.locator("#keep")).to_be_enabled()
            tick = page.locator("#tick")
            at = tick.input_value()
            page.keyboard.down(key)
            expect(tick).not_to_have_value(at)
            page.keyboard.up(key)
        else:
            button.press(key)
        expect(page.locator("#keep")).to_be_enabled()
        page.locator("#keep").tap()
        inputs = json.loads(fetch(page, "recording", tmp / "pad.json"))["inputs"]
        assert inputs[29] == mask and not any(inputs[30:]), (key, inputs[29:])
        page.locator("#undo").tap()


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
    number(page, "#logTick", 339.5)
    expect(page.locator("#logTick")).to_have_value("339")
    number(page, "#logTick", 340)
    expect(page.locator("#logHint")).to_contain_text("after the run ended")
    click("take")
    click("discard")
    tick(39)
    expect(page.locator("#logTick")).to_have_value("340")
    click("inspectTab")
    expect(page.locator("#explanation")).to_contain_text("Final boundary 39")
    expect(page.locator("#explanation")).to_contain_text("Remaining inputs were not played")
    click("inputTab")
    number(page, "#logTick", 340)
    click("trim")
    expect(page.locator("#inputCount")).to_have_text("340 ticks")
    click("undo")
    number(page, "#logTick", 340)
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
    expect(page.locator("#liveTitle")).to_have_text("Ready · 29")
    expect(page.locator("#keep")).to_be_disabled()
    page.keyboard.press("Space")
    page.keyboard.down("ArrowRight")
    # With no second jump the courier falls in the next gap.
    expect(page.locator("#liveTag")).to_have_text("Overboard")
    page.keyboard.up("ArrowRight")
    click("keep")
    number(page, "#tick", 30)
    expect(page.locator("#py")).to_have_text("177")
    number(page, "#tick", 56)
    expect(page.locator("#pose")).to_have_text("Grounded")
    click("undo")
    number(page, "#tick", 29)
    click("take")
    click("livePause")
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
        def open_studio(width, height, touch=False):
            context = browser.new_context(offline=True, viewport={"width": width, "height": height},
                                          has_touch=touch, is_mobile=touch)
            page = context.new_page()
            page.set_default_timeout(5000)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda req: errors.append(req.url) if req.url.startswith("http") else None)
            page.goto(url)
            expect(page.locator("#tick")).to_have_value("38")
            return page

        page = open_studio(1440, 900)
        test_audio(page)
        page.reload()
        test_comparison(page, Path(tmp))
        page.reload()
        test_explanation(page)
        page.reload()
        test_lower_landing(page)
        page.reload()
        test_files_and_keys(page, Path(tmp))
        page.reload()
        test_workflow(page, Path(tmp))
        page.context.close()
        page = open_studio(1280, 800, True)
        test_second_pointer(page, Path(tmp))
        test_pad(page, Path(tmp))
        page.context.close()
        for w, h in [(320, 568), (390, 844), (768, 1024), (568, 320), (844, 390), (1280, 720)]:
            page = open_studio(w, h, True)
            if w == 320:
                test_late_arrival(page, Path(tmp))
                page.reload()
            test_touch(page, w, h)
            page.context.close()
        assert not errors, errors
        print("Offline editing, replay, branching, undo, load, export and touch passed in Chrome", browser.version)
        browser.close()


if __name__ == "__main__":
    main()
