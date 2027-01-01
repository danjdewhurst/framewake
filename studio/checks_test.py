"""Check edits against kept playtests in the offline Studio page."""

import json
from pathlib import Path
import re
import sys

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from levels_test import capture, download, enter, layout, local as open_saved, open_studio, upload


def project():
    def entity(number, name, kind, x, y, width, height, parent=0):
        return dict(id=number, parent=parent, name=name, kind=kind, rect=dict(x=x, y=y, width=width, height=height))

    # A deck above the path of each walker. Lowering it blocks the way.
    return dict(framewake_project=2, name="Salt market", next_id=12, start=1, scenes=[
        dict(id=1, name="Quay", entities=[
            entity(2, "Mara", "Player", 16, 40, 16, 16), entity(3, "Net loft", "Wall", 96, 64, 72, 16),
            entity(4, "Salt bush", "Tree", 120, 32, 24, 32), entity(5, "Customs gate", "Gate", 200, 32, 24, 32)]),
        dict(id=6, name="Wharf", entities=[
            entity(7, "Olu", "Player", 16, 40, 16, 16), entity(8, "Crane deck", "Wall", 96, 64, 72, 16)])
    ])


def exercise(page, touch):
    loc = page.locator
    width = page.viewport_size["width"]

    def click(selector):
        loc(selector).tap() if touch else loc(selector).click()

    def button(name):
        node = loc("#lvCheckList").get_by_role("button", name=name, exact=True)
        node.tap() if touch else node.click()

    def unfold():
        if loc("#lvChecks").get_attribute("open") is None:
            click("#lvChecks > summary")

    def place(number, key, value):
        click(f"#lvNodes [data-focus=node{number}]")
        loc(key).fill(str(value))
        click("#lvUpdate")

    def check(verdict):
        unfold()
        click("#lvReview")
        expect(loc("#lvCheckList [data-verdict]")).to_have_text(verdict)

    def replay(name, title, score):
        button(name)
        expect(loc("#lvOriginal")).to_contain_text(title)
        at = loc("#lvReplayTick").inner_text()
        loc("#lvSeek").press("End")
        expect(loc("#lvReplayScore")).to_contain_text(score)
        last = loc("#lvReplayTick").inner_text()
        pixels = loc("#lvReplayFrame").evaluate("c => c.toDataURL()")
        page.keyboard.press("Escape")
        expect(loc("#lvReplay")).to_be_hidden()
        return at, last, pixels

    upload(page, json.dumps(project()).encode(), "#open")
    expect(loc("#lvName")).to_have_text("Salt market")
    click("#lvSave")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    unfold()
    expect(loc("#lvReview")).to_be_disabled()
    click("#lvPlay")
    page.keyboard.down("ArrowRight")
    expect(loc("#lvMode")).to_have_text("Won")
    page.keyboard.up("ArrowRight")
    take = download(page, "#lvSaveTake")
    click("#lvKeepTake")
    expect(loc("#lvSaved")).to_have_text("Unsaved")
    click("#lvStop")
    expect(loc("#lvCheckCount")).to_have_text("1")
    check("Not affected")
    click("#lvSave")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    saved = download(page)

    # Accept asks first when an edited scene has no playtest.
    click("#lvScenes button:nth-child(2)")
    place(8, "#lvY", 72)
    check("Not affected")
    expect(loc("#lvImpactReport")).to_contain_text("No playtest covers Wharf.")
    expect(loc("#lvAccept")).to_have_text("Accept anyway & save")
    click("#lvAccept")
    expect(loc("#lvPrompt")).to_contain_text("No playtest covers Wharf.")
    click("#lvPromptCancel")
    expect(loc("#lvSaved")).to_have_text("Unsaved")
    click("#lvDiscardEdits")
    click("#lvScenes button:nth-child(1)")

    # A project edit outside the scenes can be reverted too.
    click("#lvScenes button:nth-child(2)")
    loc("#lvFileActions").evaluate("d => { d.open = true }")
    click("#lvSetStart")
    expect(loc("#lvDiscardEdits")).to_be_visible()
    click("#lvDiscardEdits")
    expect(loc("#lvDiscardEdits")).to_be_hidden()
    assert download(page) == saved
    click("#lvScenes button:nth-child(1)")

    # Scenery keeps every boundary.
    place(4, "#lvX", 136)
    check("Pass")
    expect(loc("#lvCheckList")).to_contain_text("No collision edits. All ")
    click("#lvUndo")
    expect(loc("#lvCheckList [data-verdict]")).to_have_count(0)

    place(3, "#lvY", 48)
    edited = download(page)
    check("Fails")
    expect(loc("#lvImpactReport h3")).to_have_text("1 playtest fails")
    expect(loc("#lvCheckList")).to_contain_text("X stop · none → Net loft #3.")
    # Play can run a tick or more before the key goes down.
    hit = re.search(r"Contact changes at boundary (\d+)\.", loc("#lvCheckList").inner_text())[1]
    layout(page)
    loc("#lvChecks").evaluate("d => d.scrollIntoView({block: 'start'})")
    capture(page, f"checks-{width}-after")
    before = replay("Before: replay the recording of Quay", "Recorded revision", "Won")
    after = replay("After: replay the edited scene with Quay", "Edited revision", "X 80 Y 40")
    assert before[0].startswith(f"Tick {hit} /") and after[0].startswith(f"Tick {hit} /")
    assert before[2] != after[2]

    # Revert and undo each move the whole project.
    click("#lvDiscardEdits")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    assert download(page) == saved
    click("#lvUndo")
    assert download(page) == edited
    check("Fails")
    click("#lvAccept")
    expect(loc("#lvPrompt")).to_contain_text("Accept with failing playtests?")
    click("#lvPromptCancel")
    expect(loc("#lvSaved")).to_have_text("Unsaved")
    click("#lvDiscardEdits")

    # A lower gate still wins. Accept keeps the earlier recording too.
    place(5, "#lvY", 40)
    check("Pass")
    accepted = download(page)
    click("#lvAccept")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    page.reload()
    expect(loc("#tick")).to_have_value("38")
    enter(page, touch)
    # One transaction reads the project and its playtests. With two, another
    # tab could save in between.
    page.evaluate("""() => {
        const open = IDBDatabase.prototype.transaction
        window.reads = []
        IDBDatabase.prototype.transaction = function (...args) {
            const tx = open.apply(this, args), store = tx.objectStore.bind(tx), keys = []
            window.reads.push(keys)
            tx.objectStore = name => {
                const s = store(name), get = s.get.bind(s)
                s.get = key => { keys.push(key); return get(key) }
                return s
            }
            return tx
        }
    }""")
    open_saved(page, "Salt market")
    assert page.evaluate("reads.filter(keys => keys.length)") == [["Salt market", ["playtests", "Salt market"]]]
    assert download(page) == accepted
    unfold()
    expect(loc("#lvCheckCount")).to_have_text("1")
    check("Not affected")
    earlier = replay("Earlier: replay the previous recording of Quay", "Earlier revision", "Won")
    assert earlier[1:] == before[1:]
    with page.expect_file_chooser() as chooser:
        click("#lvAddCheck")
    chooser.value.set_files([dict(name="first.fwrn", mimeType="application/octet-stream", buffer=take),
                             dict(name="bad.fwrn", mimeType="application/octet-stream", buffer=take[:-1])])
    expect(loc("#lvNotice")).to_contain_text("bad is not a complete scene playtest")
    expect(loc("#lvCheckCount")).to_have_text("1")
    with page.expect_file_chooser() as chooser:
        click("#lvAddCheck")
    chooser.value.set_files(dict(name="first.fwrn", mimeType="application/octet-stream", buffer=take))
    expect(loc("#lvCheckCount")).to_have_text("2")
    layout(page)
    with page.expect_file_chooser() as chooser:
        click("#lvAddCheck")
    chooser.value.set_files([dict(name=f"{i}.fwrn", mimeType="application/octet-stream", buffer=b"?") for i in range(31)])
    expect(loc("#lvNotice")).to_contain_text("A project can keep 32 playtests")
    expect(loc("#lvCheckCount")).to_have_text("2")

    # A change to the recordings keeps a position that is still being typed,
    # valid or not.
    click("#lvNodes [data-focus=node4]")
    for value, count in (("133", 3), ("", 2)):
        loc("#lvX").fill(value)
        if count == 3:
            with page.expect_file_chooser() as chooser:
                click("#lvAddCheck")
            chooser.value.set_files(dict(name="extra.fwrn", mimeType="application/octet-stream", buffer=take))
        else:
            button("Remove extra")
        expect(loc("#lvCheckCount")).to_have_text(str(count))
        expect(loc("#lvX")).to_have_value(value)
        expect(loc("#lvUpdate")).to_be_enabled()
    click("#lvReset")

    # Another tab saved this project's playtests first.
    other = page.context.new_page()
    errors = []
    try:
        open_studio(other, errors)
        enter(other, touch)
        open_saved(other, "Salt market")
        other.locator("#lvChecks > summary").click()
        other.get_by_role("button", name="Remove Quay", exact=True).click()
        other.click("#lvSave")
        expect(other.locator("#lvSaved")).to_have_text("Saved here")
        assert not errors, errors
    finally:
        other.close()
    click("#lvSave")
    expect(loc("#lvNotice")).to_contain_text("Another tab changed the kept playtests")
    expect(loc("#lvSaved")).to_have_text("Unsaved")
    expect(loc("#lvCheckCount")).to_have_text("2")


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
            print(w, h, "kept playtests, edits, revert, accept and reload passed")
            context.close()
        browser.close()
