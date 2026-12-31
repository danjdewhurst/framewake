"""Exercise nested gates and a revision-pinned playtest in the offline Studio page."""

import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from levels_test import capture, delay_upload, download, enter, layout, local as open_saved, open_studio, upload


def scene_data():
    def entity(number, parent, name, kind, x=0, y=0):
        width, height = {"Group": (0, 0), "Gate": (24, 32), "Tree": (24, 32),
                         "Player": (16, 16), "Wall": (72, 16)}[kind]
        return dict(id=number, parent=parent, name=name, kind=kind,
                    rect=dict(x=x, y=y, width=width, height=height))

    def scene(number, title, *objects):
        return dict(id=number, name=title, entities=objects)

    return dict(framewake_project=2, name="The tide gates", next_id=13, start=1, scenes=[
        scene(1, "Workshop", entity(2, 0, "Lantern gate", "Group"), entity(3, 2, "Sun door", "Gate", 200, 88),
              entity(4, 2, "Maple", "Tree", 168, 88), entity(5, 0, "Gatehouse", "Group"),
              entity(10, 5, "Balcony", "Wall", 160, 64), entity(11, 5, "Laurel", "Tree", 232, 88),
              entity(12, 0, "Scout", "Player", 72, 96)),
        scene(6, "Estuary", entity(7, 0, "Piper", "Player", 72, 96)),
        scene(8, "Old quay", entity(9, 0, "Swan", "Player", 72, 96))
    ])


def exercise(page, touch):
    loc = page.locator
    width = page.viewport_size["width"]

    def click(selector):
        loc(selector).tap() if touch else loc(selector).click()

    def select_node(number):
        click(f'#lvNodes [data-focus=node{number}]')

    def scene(name):
        button = loc("#lvScenes").get_by_text(name, exact=True)
        button.tap() if touch else button.click()
        expect(loc("#lvScene")).to_have_text(name)

    def field(key):
        return loc(f'#lvFields input[value="{key}"]')

    def playtest(data):
        with page.expect_file_chooser() as chooser:
            click("#lvOpenTake")
        chooser.value.set_files(dict(name="gate.fwrn", mimeType="application/octet-stream", buffer=data))

    upload(page, json.dumps(scene_data()).encode(), "#open")
    expect(loc("#lvName")).to_have_text("The tide gates")
    click("#lvNodes [data-focus=fold2]")
    select_node(3)
    expect(loc("#lvLabel")).to_have_value("Sun door")
    if touch and width < 600:
        click("[aria-controls=lvStream]")
        expect(loc("#lvLabel")).to_be_in_viewport()
    layout(page)
    capture(page, f"doors-{width}-after")
    select_node(2)
    click("#lvTemplates summary")
    click("#lvPublish")
    loc("#lvInto").select_option("2")
    source = download(page)
    click("#lvMakeCopy")
    expect(loc("#lvNotice")).to_contain_text("No change made")
    assert download(page) == source
    loc("#lvInto").select_option("5")
    click("#lvMakeCopy")
    expect(loc("#lvLinkState")).to_have_text("Inherited")
    select_node(5)
    click("#lvPublish")
    expect(loc("#lvFrom")).to_have_value("5")
    for name in ("Estuary", "Old quay"):
        scene(name)
        click("#lvMakeCopy")
        expect(loc("#lvLinkState")).to_have_text("Inherited")
    # Old quay uses gate #26, placed from #14, which inherits from #3.
    select_node(26)
    expect(loc("#lvGoTo")).to_contain_text("Sun door #14")
    click("#lvPlay")
    page.keyboard.down("ArrowRight")
    expect(loc("#lvMode")).to_have_text("Won")
    page.keyboard.up("ArrowRight")
    tick = int(loc("#lvTick").inner_text().split()[1])
    pixels = loc("#lvFrame").evaluate("c => c.toDataURL()")
    take = download(page, "#lvSaveTake")
    assert take[:4] == b"FWRN"
    click("#lvStop")
    click("#lvLock")
    expect(loc("#lvLinkState")).to_have_text("1 local")
    loc("#lvLabel").fill("High tide")
    click("#lvUpdate")
    field("Locked").check()
    field("Name").check()
    expect(loc("#lvImpact")).to_contain_text("Locked · Apply affects 2 objects. Revert affects 1 object.")
    expect(loc("#lvImpact")).to_contain_text("Name · Apply affects 2 objects.")
    layout(page)
    loc("#lvLinked").evaluate("d => d.scrollIntoView({block:'center'})")
    capture(page, f"overrides-{width}-after")
    local = download(page)
    if not touch:
        for button, action in (("#lvPush", "Apply"), ("#lvDetach", "Detach")):
            delay_upload(page, source)
            click(button)
            expect(loc("#lvConfirm")).to_have_text(action)
            page.evaluate("async () => {finishFile(); await new Promise(requestAnimationFrame)}")
            expect(loc("#lvConfirm")).to_have_text(action)
            click("#lvPromptCancel")
            assert download(page) == local
    click("#lvPush")
    expect(loc("#lvPromptNote")).to_contain_text("New local fields on this source · Name, Locked")
    click("#lvPromptCancel")
    assert download(page) == local
    click("#lvPush")
    click("#lvConfirm")
    expect(loc("#lvLinkState")).to_have_text("Inherited")
    pushed = download(page)
    assert json.loads(pushed)["scenes"][1]["entities"][-2]["kind"] == "SealedGate"
    click("#lvUndo")
    assert download(page) == local
    click("#lvRedo")
    assert download(page) == pushed
    click("#lvUndo")
    field("Name").check()
    click("#lvRevert")
    expect(loc("#lvLabel")).to_have_value("Sun door")
    field("X").check()
    click("#lvPin")
    expect(loc("#lvLinkState")).to_have_text("2 local")
    click("#lvGoTo")
    expect(loc("#lvId")).to_have_text("#14")
    click("#lvGoTo")
    expect(loc("#lvId")).to_have_text("#3")
    loc("#lvLabel").fill("North gate")
    loc("#lvX").fill("208")
    click("#lvUpdate")
    updated = download(page)
    levels = json.loads(updated)
    assert levels["framewake_project"] == 3
    for name, key, x, kind in (("Old quay", 26, 200, "SealedGate"), ("Estuary", 20, 208, "Gate")):
        gate = next(s for s in levels["scenes"] if s["name"] == name)["entities"][-2]
        assert (gate["id"], gate["rect"]["x"], gate["name"], gate["kind"]) == (key, x, "North gate", kind)
    # The live source affects the intermediate gate here and Estuary.
    # Old quay's local X is not part of this change.
    click("#lvPlay")
    click("#lvPlay")
    select_node(3)
    loc("#lvX").fill("216")
    click("#lvUpdate")
    loc("#lvChoices input").check()
    expect(loc("#lvKeepHint")).to_contain_text("Workshop × 1, Estuary × 1")
    expect(loc("#lvKeepHint")).not_to_contain_text("Old quay")
    layout(page)
    loc("#lvKeep").evaluate("d => d.scrollIntoView({block:'center'})")
    capture(page, f"linked-effects-{width}-after")
    expect(loc("#lvKeepHint")).not_to_contain_text("New local")
    # Selecting both identical X edits pins the copy, even though
    # the source alone produces that same value in all three scenes.
    for group in (5, 13):
        selector = f"#lvNodes [data-focus=fold{group}]"
        if loc(selector).get_attribute("aria-expanded") == "false":
            click(selector)
    select_node(14)
    loc("#lvX").fill("216")
    click("#lvUpdate")
    checks = loc("#lvChoices input")
    expect(checks).to_have_count(2)
    checks.first.check()
    expect(loc("#lvKeepHint")).not_to_contain_text("New local")
    checks.last.check()
    expect(loc("#lvKeepHint")).to_contain_text("New local fields · #14 X")
    expect(loc("#lvKeepHint")).to_contain_text("Estuary × 1")
    expect(loc("#lvKeepHint")).not_to_contain_text("Workshop")
    checks.last.uncheck()
    expect(loc("#lvKeepHint")).to_contain_text("Workshop × 1, Estuary × 1")
    expect(loc("#lvKeepHint")).not_to_contain_text("New local")
    click("#lvApply")
    assert json.loads(download(page))["scenes"][1]["entities"][-2]["rect"]["x"] == 216
    click("#lvUndo")
    assert download(page) == updated
    click("#lvSave")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    page.reload()
    expect(loc("#tick")).to_have_value("38")
    enter(page, touch)
    open_saved(page, "The tide gates")
    assert download(page) == updated
    click("#lvBack")
    upload(page, updated, "#open")
    expect(loc("#lvName")).to_have_text("The tide gates")
    scene("Old quay")
    for group in (22, 25):
        selector = f"#lvNodes [data-focus=fold{group}]"
        if loc(selector).get_attribute("aria-expanded") == "false":
            click(selector)
    select_node(26)
    expect(loc("#lvKind")).to_have_text("Locked gate")
    expect(loc("#lvLinkState")).to_have_text("2 local")
    click("#lvPlay")
    expect(loc("#lvGate")).to_have_text("Gate sealed")
    click("#lvStop")
    loc("#lvLabel").fill("Unsaved draft")
    playtest(take[:-1])
    expect(loc("#lvNotice")).to_contain_text("compatible scene playtest")
    expect(loc("#lvReplay")).to_be_hidden()
    playtest(take)
    expect(loc("#lvOriginal")).to_contain_text("Old quay · Original revision")
    expect(loc("#lvReplayTick")).to_have_text(f"Tick 0 / {tick}")
    click("#lvReplayNext")
    expect(loc("#lvReplayTick")).to_have_text(f"Tick 1 / {tick}")
    click("#lvReplayPlay")
    expect(loc("#lvReplayScore")).to_contain_text("Won")
    assert loc("#lvReplayFrame").evaluate("c => c.toDataURL()") == pixels
    click("#lvReplayBack")
    expect(loc("#lvReplayTick")).to_have_text(f"Tick {tick-1} / {tick}")
    loc("#lvSeek").press("Home")
    expect(loc("#lvReplayTick")).to_have_text(f"Tick 0 / {tick}")
    loc("#lvSeek").press("End")
    assert loc("#lvReplayFrame").evaluate("c => c.toDataURL()") == pixels
    assert loc("#lvReplay").evaluate("d => d.scrollWidth <= d.clientWidth")
    capture(page, f"playtest-{width}-after")
    page.keyboard.press("Escape")
    expect(loc("#lvReplay")).to_be_hidden()
    expect(loc("#lvLabel")).to_have_value("Unsaved draft")
    click("#lvReset")
    assert download(page) == updated
    layout(page)
    click("#lvBack")
    expect(loc("#levelDesk")).to_be_hidden()
    # A new tab has no level editor and no cached catalogue yet.
    other = page.context.new_page()
    errors = []
    try:
        open_studio(other, errors)
        # Resume the underlying recording while the second tab loads the
        # project module. It must pause again before the modal opens.
        if not touch:
            other.evaluate("""() => {
                const load = WebAssembly.instantiate
                WebAssembly.instantiate = async function(...args) {
                    WebAssembly.instantiate = load
                    document.documentElement.dataset.pending = "module"
                    await new Promise(resolve => window.loadProjects = resolve)
                    return load.apply(this, args)
                }
            }""")
        for screen in (page, other):
            upload(screen, take, "#open", "gate.fwrn")
            if screen is other and not touch:
                expect(screen.locator("html")).to_have_attribute("data-pending", "module")
                screen.click("#play")
                expect(screen.locator("#play")).to_have_attribute("aria-label", "Pause")
                screen.evaluate("loadProjects()")
            expect(screen.locator("#lvReplay")).to_be_visible()
            expect(screen.locator("#play")).to_have_attribute("aria-label", "Play")
            screen.locator("#lvSeek").press("End")
            assert screen.locator("#lvReplayFrame").evaluate("c => c.toDataURL()") == pixels
            screen.locator("#lvReplayClose").click()
            expect(screen.locator("#levelDesk")).to_be_hidden()
        assert not errors, errors
    finally:
        other.close()


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        for w, h in ((1440, 960), (390, 844), (320, 568), (568, 320)):
            context = browser.new_context(offline=True, viewport=dict(width=w, height=h),
                                          has_touch=w < 900, is_mobile=w < 900)
            page = context.new_page()
            errors = []
            open_studio(page, errors)
            exercise(page, w < 900)
            assert not errors, errors
            print(w, h, "nested placement, local fields, undo, reload and original playtest passed")
            context.close()
        browser.close()
