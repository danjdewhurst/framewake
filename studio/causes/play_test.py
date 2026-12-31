"""Exercise the packaged Studio offline with synthetic runs only."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

CLI = Path(sys.argv[1] if len(sys.argv) > 1 else "target/watchtrace").resolve()
CAPTURES = Path(sys.argv[2]) if len(sys.argv) > 2 else None
if CAPTURES:
    CAPTURES.mkdir()


def save(page, name):
    if CAPTURES:
        page.mouse.move(1, 1)
        page.screenshot(path=CAPTURES / (name + ".png"), animations="disabled")


def check_width(page):
    for key in ("body", "#causeDialog", "#causeRecords", "#causeSteps", "#causeInference"):
        assert page.locator(key).evaluate("e => e.scrollWidth <= e.clientWidth"), key


def path(page, expected):
    expect(page.locator("#causeTitle")).to_have_text("Trace back from #" + str(expected[0]))
    items = page.locator("#causeSteps [data-sequence]")
    actual = items.evaluate_all("nodes => nodes.map(e => Number(e.dataset.sequence))")
    assert actual == expected, actual
    check_width(page)


def load(page, name, data):
    with page.expect_file_chooser() as chooser:
        page.locator("#causeLoad").click()
    chooser.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})


def download(page):
    with page.expect_download() as saved:
        page.locator("#causeSave").click()
    assert saved.value.suggested_filename == "causes.json"
    return saved.value.path().read_bytes()


def desktop(page):
    menu = page.locator("#projectMenu")
    menu.click()
    save(page, "menu-desktop-after")
    menu.click()
    menu.press("Enter")
    for _ in range(20):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.id === 'causeOpen'"):
            break
    expect(page.locator("#causeOpen")).to_be_focused()
    page.keyboard.press("Enter")
    path(page, [6, 5, 2, 1])
    notes = page.locator("#causeInference")
    expect(notes).to_contain_text("Inferred")
    expect(page.locator("#causeSteps em")).to_have_text(["Observed"] * 4)
    expect(page.locator("#causeChanges")).to_have_text("Changes · 3")
    expect(page.locator("#causeAll")).to_have_text("All · 11")
    expect(page.locator("#causeInfo")).to_contain_text("Replayed here")
    expect(page.locator("#causeRecords button")).to_have_count(3)
    save(page, "chain-after")
    original = download(page)
    query = page.locator("#causeFilter")
    query.fill("health")
    expect(page.locator("#causeRecords button")).to_have_count(3)
    query.fill("DAMAGE")
    expect(page.locator("#causeRecords button")).to_have_count(2)
    query.fill("#9")
    expect(page.locator("#causeRecords button")).to_have_count(1)
    page.locator('#causeRecords [data-sequence="9"]').press("Space")
    path(page, [9, 8, 4, 3])
    expect(page.locator("#causeSteps")).to_contain_text("East sentry")
    expect(page.locator("#causeSteps")).not_to_contain_text("West sentry")
    expect(page.locator("#causeSteps")).to_contain_text("80 → 50 HP")
    for chain in ([8, 4, 3], [4, 3], [3]):
        page.locator("#causeSteps button").first.press("Enter")
        path(page, chain)
    for chain in ([4, 3], [8, 4, 3], [9, 8, 4, 3]):
        page.locator("#causeBack").press("Enter")
        path(page, chain)
    expect(query).to_have_value("#9")
    query.fill("East sentry")
    expect(page.locator("#causeSteps")).to_contain_text("No matching decisions")
    page.locator("#causeAll").click()
    expect(page.locator("#causeRecords button")).to_have_count(4)
    query.fill("1/3")
    expect(page.locator("#causeRecords button")).to_have_count(4)
    query.fill("")
    page.locator("#causeChanges").click()
    page.locator('#causeRecords [data-sequence="9"]').press("Enter")
    notes.locator("button").press("Enter")
    path(page, [10, 9, 8, 4, 3])
    expect(page.locator("#causeSteps em").first).to_have_text("Inferred")
    page.locator("#causeSteps button").first.click()
    path(page, [9, 8, 4, 3])
    expect(page.locator("#causeBack")).to_be_hidden()
    assert original == download(page)

    choose = page.locator("#causeExample")
    choose.select_option("duck")
    path(page, [6, 4, 3])
    expect(page.locator("#causeChanges")).to_be_disabled()
    expect(page.locator("#causeSteps li").first).to_contain_text("false")
    choose.select_option("short")
    path(page, [6, 5])
    expect(page.locator("#causeInfo")).to_contain_text("4 evicted")
    expect(page.locator(".causeEnd")).to_have_text("Cause #2 was evicted.")
    save(page, "evicted-after")
    query.fill("#2")
    expect(page.locator("#causeSteps")).to_have_text("Cause #2 was evicted.")
    choose.select_option("late")
    path(page, [2, 1])
    expect(page.locator("#causeInfo")).to_contain_text("Ticks 6–7")
    expect(page.locator(".causeEnd")).to_contain_text("Cause missing")
    expect(query).to_have_value("")

    # Any producer can supply the same schema. Preserve markup as text.
    other = original.replace(b"Watchpost", b"Snowfall").replace(b"Health", b"<Warmth>")
    load(page, "other.json", other)
    expect(page.locator("#causeInfo")).to_contain_text("Snowfall · Imported replay trace · unverified")
    path(page, [6, 5, 2, 1])
    expect(page.locator("#causeSteps")).to_contain_text("<Warmth>")
    assert page.locator("warmth").count() == 0
    assert other == download(page)
    load(page, "bad.json", other.replace(b'"sequence":1', b'"sequence":0'))
    expect(page.locator("#causeStatus")).to_contain_text("valid field trace")
    path(page, [6, 5, 2, 1])
    assert other == download(page)
    load(page, "huge.json", b" " * 262145)
    expect(page.locator("#causeStatus")).to_contain_text("262,144")
    assert other == download(page)

    # Producer IDs distinguish systems that share a display name.
    twins = json.loads(original)
    twins["systems"][2]["name"] = twins["systems"][3]["name"]
    load(page, "same-label.json", json.dumps(twins).encode())
    expect(page.locator("#causeSteps")).to_contain_text("Damage (4)")
    expect(page.locator("#causeSteps")).to_contain_text("Damage (3)")
    expect(page.locator("#causeRecords")).to_contain_text("Damage (4)")
    assert json.loads(download(page)) == twins

    # A separate live game uses asset revisions, unsigned parameters and
    # an unknown cause. No Watchpost labels or inferred values are needed.
    custom = json.loads(original)
    custom.update(name="Orchard", capture="Live", end=1)
    custom["origin"]["version"]["game"] = 90
    subject = custom["subjects"][0]
    subject["name"] = "Apple"
    field = subject["fields"][0]
    field.update(component="Sprite", name="Icon", unit="", kind={"Asset": {"project": 5}})
    subject["fields"] = [field]
    custom["subjects"] = [subject]
    system = custom["systems"][0]
    system.update(name="Harvest", inputs=[{"name": "Season", "kind": {"U32": {"min": 1, "max": 4}}}], rule="")
    custom["systems"] = [system]
    first = custom["entries"][0]
    first.update(tick=0, parent="Missing", inputs=[{"U32": {"0": 3}}],
                 before={"Asset": {"0": {"project": 5, "id": 4, "revision": 1}}})
    first["output"].update(entity=subject["id"], value={"Asset": {"0": {"project": 5, "id": 4, "revision": 2}}})
    custom["entries"] = [first]
    load(page, "orchard.json", json.dumps(custom, indent=2).encode())
    expect(page.locator("#causeInfo")).to_contain_text("Orchard · Imported live trace · unverified")
    path(page, [1])
    expect(page.locator("#causeSteps")).to_contain_text("5/4 rev 1 → 5/4 rev 2")
    expect(page.locator(".causeEnd")).to_contain_text("Cause missing")
    assert json.loads(download(page)) == custom

    # Long, unbroken names must not make the panel wider. Navigate the
    # scrolling list and the independent cause chain with the keyboard.
    system["name"] = "H" * 96
    field["name"] = "A" * 96
    for i in range(1, 48):
        item = deepcopy(first)
        item.update(sequence=i + 1, tick=i, parent={"Recorded": {"0": i}})
        item["before"]["Asset"]["0"]["revision"] += i
        item["output"]["value"]["Asset"]["0"]["revision"] += i
        custom["entries"].append(item)
    custom["end"] = 48
    load(page, "series.json", json.dumps(custom).encode())
    expect(page.locator("#causeRecords button")).to_have_count(48)
    page.locator("#causeRecords button").last.press("Enter")
    path(page, list(range(48, 0, -1)))
    expect(page.locator("#causeRecords button").last).to_be_in_viewport()
    chain = page.locator("#causeSteps")
    chain.press("End")
    expect(page.locator(".causeEnd")).to_be_in_viewport()
    chain.press("Home")
    expect(chain.locator("li").first).to_be_in_viewport()

    empty = subprocess.check_output([CLI, "record", "18", ""], timeout=10)
    load(page, "empty.fwrn", empty)
    expect(page.locator("#causeInfo")).to_contain_text("Empty interval")
    expect(chain).to_contain_text("No decisions were recorded")
    expect(page.locator("#causeChanges")).to_be_disabled()
    expect(page.locator("#causeRecords button")).to_have_count(0)

    run = subprocess.check_output([CLI, "record", "19", "...RRR.H"], timeout=10)
    load(page, "watchpost.fwrn", run)
    expect(page.locator("#causeInfo")).to_contain_text("Replayed here · Run 19")
    assert download(page) == subprocess.check_output([CLI, "trace"], input=run, timeout=10).strip()
    load(page, "broken.fwrn", run[:-1])
    expect(page.locator("#causeStatus")).to_contain_text("valid field trace")
    expect(page.locator("#causeInfo")).to_contain_text("Replayed here · Run 19")
    path(page, [6, 5, 2, 1])

    # Finish one file read after a new choice has already been published.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function () {
            File.prototype.arrayBuffer = read
            return new Promise(resolve => {
                document.documentElement.dataset.pending = "trace"
                window.finishRead = async () => {
                    resolve(await read.call(this))
                    await new Promise(requestAnimationFrame)
                }
            })
        }
    }""")
    load(page, "slow.json", other)
    expect(page.locator("html")).to_have_attribute("data-pending", "trace")
    choose.select_option("duck")
    path(page, [6, 4, 3])
    page.evaluate("window.finishRead()")
    assert json.loads(download(page))["origin"]["run"] == 2
    page.keyboard.press("Escape")
    expect(menu).to_be_focused()
    expect(page.locator("#tick")).to_have_value("38")
    expect(page.locator("#unsaved")).to_be_hidden()
    expect(page.locator("#play")).to_have_attribute("aria-label", "Play")
    page.locator("#next").click()
    expect(page.locator("#tick")).to_have_value("39")
    page.locator("#take").click()
    expect(menu).to_be_disabled()
    page.locator("#discard").click()
    expect(menu).to_be_enabled()


def touch(page, width):
    page.locator("#projectMenu").tap()
    if width == 390:
        save(page, "menu-touch-after")
    page.locator("#causeOpen").tap()
    path(page, [6, 5, 2, 1])
    page.locator('#causeRecords [data-sequence="9"]').tap()
    path(page, [9, 8, 4, 3])
    if width <= 720:
        expect(page.locator("#causeTitle")).to_be_in_viewport()
        expect(page.locator("#causeDialog form button")).to_be_in_viewport()
    if width == 390:
        save(page, "touch-after")
    page.locator("#causeSteps button").last.tap()
    path(page, [3])
    page.locator("#causeBack").tap()
    path(page, [9, 8, 4, 3])
    page.locator("#causeAll").tap()
    page.locator('#causeRecords [data-sequence="11"]').tap()
    path(page, [11])
    expect(page.locator("#causeSteps")).to_contain_text("50 → 100 HP")
    page.get_by_role("button", name="Close field causes").tap()
    expect(page.locator("#causeDialog")).to_be_hidden()
    expect(page.locator("#tick")).to_have_value("38")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
    for w, h in [(1280, 820), (390, 844), (320, 568), (844, 390), (568, 320), (768, 1024)]:
        errors = []
        page = browser.new_page(offline=True, viewport={"width": w, "height": h}, has_touch=w != 1280, is_mobile=w in (320, 568, 768, 844))
        page.set_default_timeout(5000)
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("request", lambda req: errors.append(req.url) if req.url.startswith(("http:", "https:")) else None)
        page.goto(Path("target/framewake.html").resolve().as_uri())
        expect(page.locator("#tick")).to_have_value("38")
        try:
            if w == 1280:
                desktop(page)
            else:
                touch(page, w)
            assert not errors, errors
            print(f"Offline field causes passed at {w} × {h}")
        finally:
            page.close()
    browser.close()
