"""Exercise the packaged editor offline. Optional argument is a synthetic capture directory."""

import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

STUDIO = Path("target/framewake.html").resolve().as_uri()


def capture(page, name):
    if len(sys.argv) > 1:
        page.mouse.move(0, 0)
        page.screenshot(path=Path(sys.argv[1]) / f"{name}.png")


def open_studio(page, errors):
    page.set_default_timeout(6000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
    page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
    page.goto(STUDIO)
    expect(page.locator("#tick")).to_have_value("38")
    page.evaluate("window.dispatchEvent(new Event('blur'))")


def entry_points(page, touch):
    loc = page.locator
    if not touch:
        expect(loc("#browseLevels")).to_be_visible()
        capture(page, "After-editor")
    loc("#projectMenu").tap() if touch else loc("#projectMenu").click()
    expect(loc("#causeOpen")).to_have_text("Field causes")
    expect(loc("#causeOpen")).to_be_in_viewport()
    if touch:
        expect(loc("#menuLevels")).to_be_visible()
        expect(loc("#menuProjects")).to_be_visible()
        capture(page, "After-menu")
        loc("#causeOpen").tap()
    else:
        loc("#causeOpen").click()
    expect(loc("#causeTitle")).to_have_text("Trace back from #6")
    page.keyboard.press("Escape")
    expect(loc("#causeDialog")).to_be_hidden()
    expect(loc("#tick")).to_have_value("38")


def enter(page, touch=False):
    loc = page.locator
    button = loc("#browseLevels")
    if not button.is_visible():
        loc("#projectMenu").tap() if touch else loc("#projectMenu").click()
        button = loc("#menuLevels")
    button.tap() if touch else button.click()
    expect(page.get_by_role("dialog", name="Scene builder")).to_be_visible()
    expect(loc("#lvFrame")).to_be_focused()
    expect(loc("#lvScene")).to_have_text("Moonlit ruins")
    layout(page)


def layout(page):
    overflow = page.locator("#levelDesk").evaluate("""d => {
        const boxes = [d, ...d.querySelectorAll("div,section,header,form,label,button,nav")];
        return boxes.filter(n => n.id!=="lvOutline" && n.clientWidth && n.scrollWidth > n.clientWidth+2)
            .map(n => [n.id || n.className, n.clientWidth, n.scrollWidth]);
    }""")
    assert not overflow, (page.viewport_size, overflow)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def point(page, x, y):
    b = page.locator("#lvFrame").bounding_box()
    return b["x"] + (x + .25)*b["width"]/384, b["y"] + (y + .25)*b["height"]/216


def drag(page, start, end, touch=False, cancel=False):
    a, b = point(page, *start), point(page, *end)
    if touch:
        client = page.context.new_cdp_session(page)
        for name, pos in [("touchStart", a), ("touchMove", b), ("touchCancel" if cancel else "touchEnd", None)]:
            points = [{"x": pos[0], "y": pos[1], "id": 1}] if pos else []
            client.send("Input.dispatchTouchEvent", {"type": name, "touchPoints": points})
        client.detach()
    else:
        page.mouse.move(*a)
        page.mouse.down()
        page.mouse.move(*b, steps=5)
        page.mouse.up()


def place(page, kind, x, y, touch=False):
    tool = page.locator(f'#lvPalette [data-kind="{kind}"]')
    tool.tap() if touch else tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    (page.touchscreen.tap if touch else page.mouse.click)(*point(page, x, y))
    expect(page.locator("#lvKind")).to_have_text(kind)
    expect(tool).to_have_attribute("aria-pressed", "false")


def prompt(page, name):
    page.fill("#lvPromptText", name)
    page.press("#lvPromptText", "Enter")
    expect(page.locator("#lvPrompt")).to_be_hidden()


def download(page, selector="#lvDownload"):
    with page.expect_download() as saved:
        page.click(selector)
    return Path(saved.value.path()).read_bytes()


def upload(page, data, selector="#lvBrowse", name="garden.fwproject.json"):
    if selector == "#lvBrowse":
        page.click("#lvOpen")
    with page.expect_file_chooser() as picker:
        page.click(selector)
    picker.value.set_files({"name": name, "mimeType": "application/json", "buffer": data})


def delay_upload(page, data):
    page.evaluate("""() => {
        delete document.body.dataset.reading
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = async function() {
            File.prototype.arrayBuffer = read
            const bytes = await read.call(this)
            document.body.dataset.reading = "yes"
            return await new Promise(resolve => window.finishFile = () => resolve(bytes))
        }
    }""")
    upload(page, data)
    expect(page.locator("body")).to_have_attribute("data-reading", "yes")


def local(page, name):
    page.click("#lvOpen")
    page.locator("#lvLocal").get_by_role("button", name=name, exact=True).click()
    expect(page.locator("#lvName")).to_have_text(name)
    expect(page.locator("#lvSaved")).to_have_text("Saved here")


def change(page, key, value):
    field = page.locator("#lv" + key)
    field.fill(str(value))
    field.press("Enter")


def live_inspector(page, touch):
    # The wall stops the player exactly under the collected crystal, even
    # when Chrome delivers several ticks before the next assertion.
    def item(i, kind, x, width=16, parent=0):
        return {"id":i, "parent":parent, "name":kind, "kind":kind,
                "rect":{"x":x, "y":104 if width else 0, "width":width, "height":16 if width else 0}}

    objects = [item(2,"Group",0,0), item(3,"Player",40,parent=2),
               item(4,"Crystal",96), item(5,"Wall",112,64)]
    project = {"framewake_project":2, "name":"Glow trail", "next_id":6, "start":1,
               "scenes":[{"id":1, "name":"Orchard", "entities":objects}]}
    upload(page,json.dumps(project).encode(),"#open")
    loc = page.locator
    expect(loc("#lvName")).to_have_text("Glow trail")
    for selected in ("Crystal", "Group"):
        page.click("#lvPlay")
        page.click("#lvPlay")
        loc("#lvNodes").get_by_role("button",name=selected,exact=True).click()
        expect(loc("#lvLive")).to_have_text("Live")
        page.click("#lvPlay")
        page.keyboard.down("ArrowRight")
        expect(loc("#lvScore")).to_have_text("1 / 1 crystal")
        expect(loc("#lvNodes small")).to_have_text("Taken")
        if selected == "Crystal":
            expect(loc("#lvLive")).to_have_text("Collected")
        else:
            expect(loc("#lvX")).to_have_value("96")
        page.keyboard.up("ArrowRight")
        expect(loc("#lvMode")).to_have_text("Playing")
        if selected == "Crystal":
            page.click("#lvStop")
    page.click("#lvPlay")
    loc("#lvNodes [data-focus=node4]").click()
    expect(loc("#lvLive")).to_have_text("Collected")
    expect(loc("#lvOutline")).to_be_hidden()
    loc("#levelDesk").evaluate("d => d.scrollTop = 0")
    drag(page,(104,112),(72,112),touch)
    expect(loc("#lvKind")).to_have_text("Player")
    expect(loc("#lvX")).to_have_value("64")
    expect(loc("#lvChoices label")).to_have_count(1)
    expect(loc("#lvChoices")).to_contain_text("Player · X")
    page.keyboard.press("Escape")
    assert json.loads(download(page)) == project
    page.reload()
    expect(loc("#tick")).to_have_value("38")


def boundary_keys(page):
    enter(page)
    original = download(page)
    frame = page.locator("#lvFrame")
    page.click("#lvPlay")
    page.keyboard.down("ArrowRight")
    page.keyboard.press("p")
    expect(page.locator("#lvMode")).to_have_text("Paused")
    tick = page.locator("#lvTick").text_content()
    frame.focus()
    page.keyboard.down("ArrowRight")
    assert page.locator("#lvTick").text_content() == tick, "repeat stepped the paused scene"
    page.click("#lvStop")
    page.keyboard.down("ArrowRight")
    page.keyboard.up("ArrowRight")
    assert download(page) == original, "repeat changed the original"
    expect(page.locator("#lvUndo")).to_be_disabled()
    page.click("#lvPlay")
    page.keyboard.press("p")
    expect(page.locator("#lvMode")).to_have_text("Paused")
    frame.focus()
    tick = page.locator("#lvTick").text_content()
    page.keyboard.down("ArrowRight")
    assert page.locator("#lvTick").text_content() != tick, "fresh key did not step"
    page.click("#lvStop")
    page.keyboard.down("ArrowRight")
    page.keyboard.up("ArrowRight")
    assert download(page) == original, "repeat from pause changed the original"
    expect(page.locator("#lvUndo")).to_be_disabled()
    frame.press("ArrowRight")
    expect(page.locator("#lvX")).to_have_value("48")
    page.click("#lvUndo")
    assert download(page) == original
    page.reload()
    expect(page.locator("#tick")).to_have_value("38")


def draft_keys(page):
    enter(page)
    frame = page.locator("#lvFrame")
    label = page.locator("#lvLabel")
    label.fill("Sparrow")
    frame.press("ArrowRight")
    assert label.input_value() == "Sparrow", "lost a valid draft on nudge"
    expect(page.locator("#lvX")).to_have_value("48")
    label.fill("")
    frame.press("ArrowRight")
    assert label.input_value() == "", "lost an invalid draft on nudge"
    expect(page.locator("#lvX")).to_have_value("48")
    label.fill("Sparrow")
    page.click('#lvPalette [data-kind="Tree"]')
    label.fill("")
    page.click("#lvPlace")
    assert label.input_value() == "" and page.locator("#lvPlace").is_visible()
    label.fill("Heron")
    page.click("#lvPlace")
    expect(page.locator("#lvKind")).to_have_text("Tree")
    page.click("#lvUndo")
    assert b'Heron' in download(page), "lost the name when placing the tree"
    page.reload()
    expect(page.locator("#tick")).to_have_value("38")


def renamed_projects(page):
    enter(page)
    page.fill("#lvLabel", "Kestrel")
    page.click("#lvUpdate")
    original = download(page)
    assert b'Kestrel' in original
    for filename, payload in (("garden.json", original), ("garden.fwproject (1).json", b' ' * 530000 + original)):
        page.reload()
        expect(page.locator("#tick")).to_have_value("38")
        upload(page, payload, "#open", filename)
        expect(page.locator("#levelDesk")).to_be_visible(timeout=2500)
        assert download(page) == original
    page.reload()
    expect(page.locator("#tick")).to_have_value("38")


def snapped_draft(page, touch):
    enter(page,touch)
    loc = page.locator
    original = download(page)
    change(page,"X",48)
    page.click("#lvUndo")
    expect(loc("#lvX")).to_have_value("40")
    # A snapped position must not hide a bad name or consume redo.
    page.fill("#lvLabel","   ")
    change(page,"X",41)
    expect(loc("#lvNotice")).to_contain_text("No change made")
    expect(loc("#lvUpdate")).to_be_enabled()
    page.fill("#lvLabel","Scout")
    page.click("#lvUpdate")
    expect(loc("#lvNotice")).to_be_hidden()
    expect(loc("#lvX")).to_have_value("40")
    expect(loc("#lvUpdate")).to_be_disabled()
    expect(loc("#lvUndo")).to_be_disabled()
    expect(loc("#lvRedo")).to_be_enabled()
    expect(loc("#lvSaved")).to_have_text("In memory")

    page.fill("#lvX","41")
    page.click("#lvSave")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    page.fill("#lvX","41")
    page.click("#lvPlay")
    expect(loc("#lvMode")).to_have_text("Playing")
    page.click("#lvPlay")
    # A real collision still blocks Resume. Correcting it to a snapped
    # no-op must let the paused run continue without changing the player.
    page.fill("#lvX","136")
    page.click("#lvPlay")
    expect(loc("#lvMode")).to_have_text("Paused")
    expect(loc("#lvNotice")).to_contain_text("No change made")
    page.fill("#lvX","41")
    page.click("#lvPlay")
    expect(loc("#lvMode")).to_have_text("Playing")
    expect(loc("#lvX")).to_have_value("40")
    page.click("#lvStop")
    page.fill("#lvX","41")
    loc("#lvGrid").select_option("1")
    expect(loc("#lvGrid")).to_have_value("1")
    expect(loc("#lvX")).to_have_value("40")
    loc("#lvGrid").select_option("8")
    page.fill("#lvX","41")
    page.click("#lvBack")
    expect(loc("#levelDesk")).to_be_hidden()
    enter(page,touch)
    page.fill("#lvX","41")
    loc("#lvScenes button").last.click()
    expect(loc("#lvScene")).to_have_text("Sunken steps")
    assert download(page) == original
    page.reload()
    expect(loc("#tick")).to_have_value("38")


def project_toolbar(page):
    page.click("#projectMenu")
    page.click("#rename")
    page.fill("#nameInput","Moonlit ruins and the sunken orchard")
    page.press("#nameInput","Enter")
    expect(page.locator("#unsaved")).to_be_visible()
    for width in [320,691,800,930,1101,1181,1271,1440]:
        page.set_viewport_size({"width":width,"height":600})
        for button in page.locator('body > header .file, #browseLevels:visible, #browseProjects:visible').all():
            assert button.evaluate("""n=>{
                const r = n.getBoundingClientRect()
                return r.width >= 30 && n.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))
            }"""), (width,button.get_attribute("id"))
        if width == 691:
            assert page.locator("#unsaved").bounding_box()["width"] == 6
            capture(page,"After-compact")
            with page.expect_file_chooser() as picker:
                page.click("#open")
            picker.value.set_files([])
            assert json.loads(download(page,"#save"))
    page.set_viewport_size({"width":1440,"height":900})
    page.reload()
    expect(page.locator("#tick")).to_have_value("38")
    expect(page.locator("#unsaved")).to_be_hidden()


def lazy_load(page):
    # Two rapid requests share one module. Only the last request may open
    # its dialog, even if the first request started compiling the module.
    page.evaluate("""() => {
        const instantiate = WebAssembly.instantiate
        window.loads = 0
        WebAssembly.instantiate = async function(...args) {
            window.loads++
            await new Promise(resolve => {
                window.resumeLoad = resolve
                document.body.dataset.loading = "yes"
            })
            return instantiate.apply(this, args)
        }
    }""")
    page.click("#browseProjects")
    expect(page.locator("body")).to_have_attribute("data-loading","yes")
    page.click("#browseLevels")
    assert page.evaluate("window.loads") == 1
    page.evaluate("window.resumeLoad()")
    expect(page.locator("#levelDesk")).to_be_visible()
    expect(page.locator("#projectDesk")).to_be_hidden()
    page.click("#lvBack")
    page.click("#browseProjects")
    expect(page.locator("#deskAt")).to_have_value("18")
    assert page.evaluate("window.loads") == 1
    page.click("#deskBack")


def author(page):
    loc = page.locator
    key = page.keyboard.press
    change_rule = loc("#rule-grace")
    change_rule.fill("4")
    change_rule.press("Enter")
    enter(page)
    capture(page, "After-builder")
    example = download(page)
    page.click("#lvSource")
    expect(loc("#lvPaths option")).to_have_count(3)
    assert loc("#lvText").text_content() == example.decode()
    loc("#lvPaths").select_option("34")
    scene = download(page, "#lvSourceDownload")
    assert json.loads(scene)["scene"]["name"] == "Sunken steps"
    assert loc("#lvText").text_content() == scene.decode()
    key("Escape")
    page.click("#lvNew")
    prompt(page, "Orchard")
    expect(loc("#lvCount")).to_have_text("0")
    page.click("#lvPlay")
    expect(loc("#lvNotice")).to_contain_text("one player")
    page.click("#lvGroup")
    change(page, "Label", "Route")
    expect(loc("#lvNodes")).to_contain_text("Route")
    loc('[data-kind="Player"]').press("Enter")
    expect(loc("#lvFrame")).to_be_focused()
    key("ArrowLeft")
    key("Enter")
    expect(loc("#lvParent")).to_have_value("2")
    page.fill("#lvX", "17")
    change(page, "Y", 93)
    expect(loc("#lvX")).to_have_value("16")
    expect(loc("#lvY")).to_have_value("96")
    place(page,"Wall",152,48)
    expect(loc("#lvWidth")).to_have_value("64")
    drag(page, (183,55), (199,71))
    expect(loc("#lvWidth")).to_have_value("80")
    expect(loc("#lvHeight")).to_have_value("32")
    key("Control+z")
    expect(loc("#lvWidth")).to_have_value("64")
    key("Control+Shift+z")
    expect(loc("#lvWidth")).to_have_value("80")
    place(page,"Crystal",88,104)
    loc("#lvParent").select_option("2")
    page.click("#lvUpdate")
    page.click("#lvUp")
    expect(loc("#lvNodes .lvEntry span")).to_have_text(["Route","Crystal","Player","Wall"])
    key("Control+d")
    expect(loc("#lvCount")).to_have_text("5")
    key("Delete")
    expect(loc("#lvCount")).to_have_text("4")
    key("Control+z")
    expect(loc("#lvCount")).to_have_text("5")
    key("Control+Shift+z")
    loc("#lvNodes .lvEntry").first.click()
    page.click("#lvDelete")
    expect(loc("#lvCount")).to_have_text("1")
    page.click("#lvUndo")
    expect(loc("#lvCount")).to_have_text("4")
    # Explicitly leave the group before adding a root object.
    page.mouse.click(*point(page, 360, 190))
    place(page, "Gate", 304, 104)
    page.click("#lvAddScene")
    prompt(page, "Clifftop")
    expect(loc("#lvCount")).to_have_text("0")
    place(page,"Player",160,136)
    page.click("#lvFileActions summary")
    page.click("#lvSetStart")
    loc("#lvScenes button").first.click()
    expect(loc("#lvScene")).to_have_text("Scene 1")
    key("Control+s")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    original = download(page)
    parsed = json.loads(original)
    assert parsed["start"] == parsed["scenes"][1]["id"]
    assert len(parsed["scenes"][0]["entities"]) == 5
    page.click("#lvPlay")
    expect(loc("#lvX")).to_have_value("16")
    page.keyboard.down("ArrowRight")
    expect(loc("#lvX")).not_to_have_value("16")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    page.keyboard.up("ArrowRight")
    expect(loc("#lvMode")).to_have_text("Paused")
    last = int(loc("#lvTick").text_content().split()[1])
    page.click("#lvStep")
    expect(loc("#lvTick")).to_have_text(f"Tick {last+1}")
    key("p")
    expect(loc("#lvMode")).to_have_text("Playing")
    expect(loc("#lvTick")).not_to_have_text(f"Tick {last+1}")
    key("Escape")
    assert download(page) == original
    page.click("#lvPlay")
    key("p")
    page.fill("#lvX", "64")
    change(page, "Y", 120)
    checks = loc("#lvChoices input")
    expect(checks).to_have_count(2)
    expect(page.locator("#lvApply")).to_be_disabled()
    checks.first.check()
    page.click("#lvApply")
    edited = json.loads(download(page))
    actor = next(n for n in edited["scenes"][0]["entities"] if n["kind"]=="Player")
    assert actor["rect"] == {"x":64, "y":96, "width":16, "height":16}
    page.click("#lvUndo")
    assert download(page) == original
    page.click("#lvRedo")
    assert json.loads(download(page)) == edited
    page.click("#lvUndo")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    # Complete the game just built in the empty project. The selected
    # scene differs from the project's saved start scene.
    page.click("#lvPlay")
    page.keyboard.down("ArrowRight")
    expect(loc("#lvMode")).to_have_text("Won", timeout=12000)
    page.keyboard.up("ArrowRight")
    expect(loc("#lvScore")).to_have_text("1 / 1 crystal")
    expect(loc("#lvGate")).to_have_text("Gate open")
    expect(loc("#lvWin")).to_contain_text("Gate reached!")
    expect(loc("#lvPlay")).to_have_text("Replay")
    capture(page, "After-win")
    page.click("#lvPlay")
    expect(loc("#lvX")).to_have_value("16")
    expect(loc("#lvScore")).to_have_text("0 / 1 crystal")
    page.click("#lvStop")
    assert download(page) == original
    layout(page)
    return original


def saves(page, errors):
    loc = page.locator
    second = page.context.new_page()
    open_studio(second, errors)
    enter(second)
    local(second, "Orchard")
    expect(second.locator("#lvScene")).to_have_text("Clifftop")
    second.locator("#lvNodes .lvEntry").first.click()
    change(second,"X",200)
    second.click("#lvSave")
    expect(second.locator("#lvSaved")).to_have_text("Saved here")
    latest = download(second)
    page.click("#lvAddScene")
    prompt(page, "Moonrise")
    mine = download(page)
    page.click("#lvSave")
    expect(loc("#lvNotice")).to_contain_text("Another save")
    assert download(page) == mine
    expect(loc("#lvSaved")).to_have_text("Unsaved")
    page.click("#lvCopy")
    prompt(page, "Moonrise copy")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    assert download(second) == latest
    previous = download(page)
    place(page,"Tree",184,112)
    # Abort a real IndexedDB transaction after issuing the write.
    page.evaluate("""() => {
        const put = IDBObjectStore.prototype.put
        IDBObjectStore.prototype.put = function(...args) {
            IDBObjectStore.prototype.put = put
            const result = put.apply(this, args)
            this.transaction.abort()
            return result
        }
    }""")
    page.click("#lvSave")
    expect(loc("#lvNotice")).to_contain_text("Save interrupted")
    expect(loc("#lvSaved")).to_have_text("Unsaved")
    local(second,"Moonrise copy")
    assert download(second) == previous
    page.click("#lvSave")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    next_file = download(page)
    assert previous != next_file
    second.reload()
    enter(second)
    local(second,"Moonrise copy")
    assert download(second) == next_file
    local(second,"Orchard")
    assert download(second) == latest
    second.close()


def cleared_storage(page):
    # Clearing site data force-closes the open database. The next save must
    # reconnect, but it must not recreate a project that has disappeared.
    enter(page)
    loc = page.locator
    page.click("#lvNew")
    prompt(page, "Tidepool")
    page.click("#lvSave")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    place(page, "Player", 40, 96)
    mine = download(page)
    page.evaluate("""() => new Promise((resolve, reject) => {
        const request = indexedDB.open("Framewake Studio")
        request.onerror = () => reject(request.error)
        request.onsuccess = () => {
            request.result.onclose = () => { document.body.dataset.storage = "closed" }
            resolve()
        }
    })""")
    client = page.context.new_cdp_session(page)
    client.send("Storage.clearDataForOrigin", {"origin": "file://", "storageTypes": "indexeddb"})
    client.detach()
    expect(page.locator("body")).to_have_attribute("data-storage", "closed")
    page.click("#lvSave")
    expect(loc("#lvNotice")).to_contain_text("The earlier save is gone")
    expect(loc("#lvSaved")).to_have_text("Unsaved")
    assert download(page) == mine
    page.click("#lvOpen")
    expect(loc("#lvLocal")).to_contain_text("No local projects yet")
    page.click("#lvPickerClose")
    page.click("#lvCopy")
    prompt(page, "Recovered")
    expect(loc("#lvSaved")).to_have_text("Saved here")
    copy = download(page)
    page.reload()
    expect(loc("#tick")).to_have_value("38")
    enter(page)
    local(page, "Recovered")
    assert download(page) == copy
    page.reload()
    expect(loc("#tick")).to_have_value("38")


def files(page, original):
    loc = page.locator
    prior = download(page)
    for data in [original[:-3], original.replace(b'"parent": 2',b'"parent": 999'),
                 original.replace(b'"framewake_project": 2',b'"framewake_project": 3')]:
        assert data != original
        upload(page,data)
        expect(loc("#lvNotice")).to_contain_text("Cannot open")
        assert download(page) == prior
        # Clear the old failure before starting another asynchronous read.
        page.click("#lvScenes button >> nth=0")
    upload(page,original)
    expect(loc("#lvName")).to_have_text("Orchard")
    assert download(page) == original
    page.click("#lvFileActions summary")
    scene = download(page, "#lvGetScene")
    upload(page,scene,"#lvImport","level.fwscene.json")
    expect(loc("#lvScenes button")).to_have_count(3)
    assert json.loads(download(page))["scenes"][2]["id"] != json.loads(scene)["scene"]["id"]
    page.click("#lvUndo")
    page.click("#lvSave")
    expect(loc("#lvNotice")).to_contain_text("Another save")
    # A read completed after another edit must not replace that edit.
    delay_upload(page, original)
    page.click("#lvGroup")
    edited = download(page)
    page.evaluate("async () => {finishFile(); await new Promise(requestAnimationFrame)}")
    assert download(page) == edited and not loc("#lvPrompt").is_visible()
    page.click("#lvSave")
    expect(loc("#lvNotice")).to_contain_text("Another save")
    page.click("#lvBack")
    expect(loc("#rule-grace")).to_have_value("4")
    expect(loc("#unsaved")).to_be_visible()
    expect(loc("#tick")).to_have_value("38")
    # A main Studio open must preserve unsaved work until explicit replacement.
    upload(page,original,"#open")
    expect(loc("#lvPrompt")).to_be_visible()
    page.click("#lvPromptCancel")
    assert download(page) == edited
    legacy = {"framewake_project":1,"name":"Older orchard","entities":[
        {"id":11,"name":"Sprout","kind":"Tree","rect":{"x":32,"y":32,"width":24,"height":32}}]}
    upload(page,json.dumps(legacy).encode())
    page.click("#lvConfirm")
    expect(loc("#lvName")).to_have_text("Older orchard")
    migrated = json.loads(download(page))
    assert migrated["framewake_project"] == 2 and migrated["scenes"][0]["entities"][0]["id"] == 11


def panel(page, name):
    target = page.locator("#lv"+name)
    button = page.locator(f'#lvJump [aria-controls="lv{name}"]')
    if button.is_visible():
        button.tap()
        expect(target).to_be_focused()
    else:
        target.evaluate("n=>n.scrollIntoView({block:'nearest'})")
    assert target.evaluate("""n=>{
        const r = n.querySelector('h2').getBoundingClientRect()
        return n.contains(document.elementFromPoint(r.x+5,r.y+5))
    }"""), (page.viewport_size, name)


def touch(page, width, height):
    enter(page, True)
    loc = page.locator
    if width == 390:
        capture(page, "After-touch")
    page.touchscreen.tap(*point(page,104,112))
    expect(loc("#lvKind")).to_have_text("Crystal")
    panel(page,"Tree")
    loc("#lvNodes").get_by_role("button",name="Scout",exact=True).tap()
    panel(page,"Stream")
    expect(loc("#lvX")).to_have_value("40")
    loc("#lvGrid").select_option("4")
    loc("#lvX").fill("47")
    loc("#lvUpdate").tap()
    expect(loc("#lvX")).to_have_value("48")
    loc("#lvUndo").tap()
    expect(loc("#lvX")).to_have_value("40")
    loc("#lvRedo").tap()
    expect(loc("#lvX")).to_have_value("48")
    loc("#lvUndo").tap()
    panel(page,"Files")
    loc("#lvScenes button").last.tap()
    expect(loc("#lvScene")).to_have_text("Sunken steps")
    loc("#lvScenes button").first.tap()
    panel(page,"Tray")
    place(page, "Wall", 184, 80, True)
    layout(page)
    loc("#lvUndo").tap()
    loc("#lvPlay").tap()
    expect(loc("#lvMode")).to_have_text("Playing")
    loc("#lvPad [data-key=ArrowRight]").tap()
    expect(loc("#lvX")).not_to_have_value("40")
    loc("#lvPlay").tap()
    expect(loc("#lvMode")).to_have_text("Paused")
    panel(page,"Stream")
    loc("#lvX").fill("72")
    loc("#lvY").fill("120")
    loc("#lvUpdate").tap()
    panel(page,"Keep")
    expect(loc("#lvChoices input")).to_have_count(2)
    loc("#lvChoices input").last.tap()
    if width == 390:
        capture(page,"After-touch-apply")
    loc("#lvApply").tap()
    panel(page,"Stream")
    expect(loc("#lvLabel")).to_have_value("Scout")
    expect(loc("#lvX")).to_have_value("40")
    expect(loc("#lvY")).to_have_value("120")
    page.set_viewport_size({"width":height,"height":width})
    layout(page)
    loc("#lvUndo").tap()
    loc("#lvPlay").tap()
    expect(loc("#lvPad button").first).to_be_in_viewport()
    loc("#lvStop").tap()
    expect(loc("#lvMode")).to_have_text("Editing")
    loc("#lvBack").tap()
    expect(loc("#tick")).to_have_value("38")
    if width == 390:
        # Use one touch injection interface for a complete gesture sequence.
        # Playwright exposes taps, Chrome's protocol also supports drags.
        page.set_viewport_size({"width":width,"height":height})
        enter(page, True)
        loc("#levelDesk").evaluate("d => d.scrollTop = 0")
        drag(page,(104,112),(128,128),True,True)
        expect(loc("#lvX")).to_have_value("96")
        drag(page,(104,112),(128,128),True)
        expect(loc("#lvX")).to_have_value("120")
        page.keyboard.press("Control+z")
        expect(loc("#lvX")).to_have_value("96")


def portable_only(page):
    # A file origin can deny persistent storage. It should still be possible
    # to author, play and move a complete project to another machine.
    loc = page.locator
    page.evaluate("""Object.defineProperty(window, "indexedDB", {
        get() { throw new DOMException("Unavailable", "SecurityError") }
    })""")
    name = "W"*40
    scenes = [{"id":i, "name":name, "entities":[]} for i in range(1,17)]
    for i in range(128):
        kind = ["Player", "Gate", "Crystal"][i] if i < 3 else "Tree"
        scenes[0]["entities"].append({
            "id":17+i, "parent":0, "name":name, "kind":kind,
            "rect":{"x":0 if i == 0 else 16 if i <= 2 else 192, "y":0,
                    "width":16 if i in (0,2) else 24, "height":16 if i in (0,2) else 32},
        })
    project = {"framewake_project":2,"name":name,"next_id":145,"start":1,"scenes":scenes}
    upload(page,json.dumps(project).encode(),"#open")
    expect(loc("#lvCount")).to_have_text("128")
    layout(page)
    loc("#lvOpen").tap()
    expect(loc("#lvLocal")).to_contain_text("storage is unavailable")
    loc("#lvPickerClose").tap()
    panel(page,"Files")
    loc("#lvScenes button").last.tap()
    expect(loc("#lvScene")).to_have_text("#16 · "+name)
    expect(loc("#lvScenes button").last).to_be_in_viewport()
    loc("#lvScenes button").first.tap()
    expect(loc("#lvScene")).to_have_text("#1 · "+name)
    panel(page,"Tree")
    loc("#lvNodes .lvEntry").last.tap()
    expect(loc("#lvId")).to_have_text("#144")
    expect(loc("#lvNodes .lvEntry").last).to_be_in_viewport()
    panel(page,"Stream")
    change(page,"Label","Aspen")
    loc("#lvSave").tap()
    expect(loc("#lvNotice")).to_contain_text("storage is unavailable")
    expect(loc("#lvSaved")).to_have_text("Unsaved")
    scenes[0]["entities"][-1]["name"] = "Aspen"
    assert json.loads(download(page)) == project
    loc("#lvPlay").tap()
    loc("#lvPad [data-key=ArrowRight]").tap()
    expect(loc("#lvMode")).to_have_text("Won")
    expect(loc("#lvScore")).to_have_text("1 / 1 crystal")
    for w,h in [(568,320),(320,568),(520,290),(761,768),(800,768),(1151,768),(1181,820),(1440,900)]:
        page.set_viewport_size({"width":w,"height":h})
        layout(page)
        assert loc("#lvWin").evaluate("""n => {
            const game = n.parentElement.getBoundingClientRect(), win = n.getBoundingClientRect()
            return win.left >= game.left && win.top >= game.top && win.bottom <= game.bottom && win.right <= game.right
        }"""), (w,h)
    page.click("#lvStop")
    assert json.loads(download(page)) == project


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        print("Offline Chrome",browser.version,flush=True)
        for width,height,t in [(1440,900,False),(390,844,True),(320,568,True),(568,320,True),
                               (768,1024,True),(800,768,True),(1024,420,True),(1024,768,True),(1440,900,True)]:
            context = browser.new_context(viewport={"width":width,"height":height},has_touch=t,is_mobile=t,offline=True)
            errors = []
            page = context.new_page()
            try:
                open_studio(page,errors)
                if not t or width == 390:
                    entry_points(page,t)
                    live_inspector(page,t)
                    snapped_draft(page,t)
                if t:
                    touch(page,width,height)
                else:
                    boundary_keys(page)
                    draft_keys(page)
                    renamed_projects(page)
                    project_toolbar(page)
                    lazy_load(page)
                    cleared_storage(page)
                    original = author(page)
                    saves(page,errors)
                    files(page,original)
                assert not errors,errors
                print(width,height,"touch" if t else "keyboard","passed",flush=True)
            except Exception:
                capture(page,"Failed")
                if errors:
                    print(errors,flush=True)
                raise
            finally:
                context.close()
        page = browser.new_page(viewport={"width":568,"height":320},has_touch=True,is_mobile=True,offline=True)
        errors = []
        try:
            open_studio(page,errors)
            portable_only(page)
            assert not errors,errors
            print("Portable files, long lists and small play areas passed",flush=True)
        except Exception:
            capture(page,"Failed")
            raise
        finally:
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
