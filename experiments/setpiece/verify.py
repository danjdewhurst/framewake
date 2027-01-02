"""Edit both games in the studio, and compare what it saves on Linux and in Chrome."""

import base64
import json
import os
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

PIXELS = 640 * 400
GAMES = ("causeway", "swift")


def still(page):
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    page.wait_for_function("() => document.body.dataset.still === 'true'")


def shown(page):
    still(page)
    return page.evaluate("document.getElementById('view').toDataURL()")


def value(page, name):
    return page.locator(name).input_value()


def numbers(page, name):
    return [float(value(page, f"#{name}{i}")) for i in range(3)]


def put(page, name, text):
    page.fill(name, text)
    page.press(name, "Enter")


def revision(page):
    return int(page.evaluate("document.body.dataset.revision"))


def says(page, text):
    expect(page.locator("#notice")).to_contain_text(text)
    page.click("#dismiss")
    expect(page.locator("#notice")).to_be_hidden()


def rows(page):
    return page.locator("#tree button").evaluate_all("a => a.map(b => b.textContent)")


def thing(page, name, n=0):
    page.locator("#tree button", has=page.get_by_text(name, exact=True)).nth(n).click()


def handle(page, code):
    """Look for a handle with the pointer, as a person would."""
    box = page.locator("#view").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    for far in range(0, 260, 6):
        for dx, dy in {(far, 0), (-far, 0), (0, far), (0, -far), *((s * far, t * k) for k in range(6, far + 1, 6) for s in (1, -1) for t in (1, -1)), *((t * k, s * far) for k in range(6, far, 6) for s in (1, -1) for t in (1, -1))}:
            page.mouse.move(x + dx, y + dy)
            if page.evaluate("document.getElementById('view').dataset.over") == str(code):
                return x + dx, y + dy
    raise AssertionError(f"no handle {code}")


def drag(page, code, dx, dy, free="", leave=False):
    x, y = handle(page, code)
    if free == "before":
        page.keyboard.down("Shift")
    page.mouse.down()
    if free == "after":
        page.keyboard.down("Shift")
    page.mouse.move(x + dx / 2, y + dy / 2)
    page.mouse.move(x + dx, y + dy)
    if leave:
        page.keyboard.press("Escape")
    page.mouse.up()
    if free:
        page.keyboard.up("Shift")


def save(page, path):
    with page.expect_download() as got:
        page.click("#save")
    got.value.save_as(path)
    # The browser does not tell whether the file arrived. So the page asks.
    expect(page.locator("#notice")).to_contain_text("in your downloads")
    page.click("#again")
    expect(page.locator("#saved")).to_have_text("Saved")
    expect(page.locator("#notice")).to_be_hidden()


def pick(page):
    """What is in the middle of the picture can be picked, one scene deeper each time."""
    thing(page, "Crate")
    number = page.inner_text("#number")
    page.click("#frame")
    page.locator("#view").focus()
    page.keyboard.press("Escape")
    expect(page.locator("#chosen")).to_be_hidden()
    page.locator("#view").click()
    assert page.inner_text("#number") == number
    thing(page, "Lamp light", 1)
    path = page.inner_text("#number")
    page.click("#frame")
    page.locator("#view").focus()
    page.keyboard.press("Escape")
    for depth in (1, 2, 3, 3):
        page.locator("#view").click()
        assert page.inner_text("#number") == " / ".join(path.split(" / ")[:depth])


def written(page):
    """The text that a save gives to the browser."""
    page.evaluate("""() => { window.showSaveFilePicker = async () => ({createWritable: async () => ({write: async t => { window.text = t }, close: async () => {}})}) }""")
    page.click("#save")
    expect(page.locator("#saved")).to_have_text("Saved")
    page.evaluate("window.showSaveFilePicker = undefined")
    return page.evaluate("window.text")


def shape(page):
    """Move, turn and size with the handles, on both kinds of axes, with and without steps."""
    thing(page, "Crate")
    page.click("#frame")
    was = {k: numbers(page, k) for k in ("at", "turn", "size")}
    start = revision(page)
    drag(page, 1, 90, 0)
    now = numbers(page, "at")
    assert now[0] != was["at"][0] and now[0] % .5 == 0 and now[1:] == was["at"][1:], (was, now)
    assert revision(page) == start + 1
    page.click("#undo")
    assert numbers(page, "at") == was["at"] and page.locator("#redo").is_enabled()
    page.click("#redo")
    assert numbers(page, "at") == now
    page.click("#undo")
    drag(page, 2, 0, -47, free="before")
    lifted = numbers(page, "at")
    assert lifted[1] > was["at"][1] and lifted[1] % .5 != 0 and lifted[::2] == was["at"][::2]
    # A field shows four digits. To change one leaves all digits of the others.
    exact = written(page)
    put(page, "#at0", "2")
    after = written(page)
    assert exact != after and [line for line in exact.splitlines() if '"y"' in line] == [line for line in after.splitlines() if '"y"' in line]
    page.click("#undo")
    page.click("#undo")
    # Escape in the middle of a drag leaves no trace, also in the history.
    here = revision(page)
    drag(page, 3, 60, 40, leave=True)
    assert numbers(page, "at") == was["at"] and revision(page) == here
    # The window loses its focus in a drag, and the button comes up elsewhere.
    for gone in ("dispatchEvent(new Event('blur'))", "document.getElementById('view').dispatchEvent(new PointerEvent('lostpointercapture',{pointerId:window.finger}))"):
        x, y = handle(page, 1)
        page.evaluate("document.getElementById('view').addEventListener('pointerdown',e => window.finger = e.pointerId,{once:true})")
        page.mouse.down()
        page.mouse.move(x + 60, y)
        assert numbers(page, "at") != was["at"]
        page.evaluate(gone)
        assert numbers(page, "at") == was["at"]
        page.mouse.move(x + 90, y)
        assert numbers(page, "at") == was["at"] and revision(page) == here
        page.mouse.up()
        page.mouse.move(x, y)
    # The button comes up at another place than the last move. That place counts.
    for there in (False, True):
        x, y = handle(page, 1)
        page.evaluate("document.getElementById('view').addEventListener('pointerdown',e => window.finger = e.pointerId,{once:true})")
        page.mouse.down()
        page.mouse.move(x + 150, y)
        far = numbers(page, "at")
        if there:
            page.mouse.move(x + 60, y)
            near = numbers(page, "at")
        else:
            page.evaluate("([x,y]) => document.getElementById('view').dispatchEvent(new PointerEvent('pointerup',{pointerId:window.finger,clientX:x,clientY:y}))", [x + 60, y])
            let_go = numbers(page, "at")
            assert revision(page) == here + 1
        page.mouse.up()
        page.click("#undo")
        here = revision(page)
    assert far != near and let_go == near != was["at"], (far, near, let_go)
    # Shift without a move shows the place without steps, and what shows counts.
    x, y = handle(page, 1)
    page.mouse.down()
    page.mouse.move(x + 67, y)
    steps = numbers(page, "at")
    page.keyboard.down("Shift")
    loose = numbers(page, "at")
    page.keyboard.up("Shift")
    assert numbers(page, "at") == steps != loose
    page.mouse.up()
    assert numbers(page, "at") == steps
    page.click("#undo")
    # From between two steps it ends on a step, also by key.
    put(page, "#turn1", "7")
    page.keyboard.press("e")
    page.locator("#view").focus()
    page.keyboard.press("ArrowLeft")
    assert numbers(page, "turn") == [0, 15, 0], numbers(page, "turn")
    page.click("#undo")
    page.click("#undo")
    drag(page, 2, 70, 10)
    turned = numbers(page, "turn")
    assert turned[1] != was["turn"][1] and turned[1] % 15 == 0 and turned[0] == turned[2] == 0, turned
    page.keyboard.press("r")
    page.keyboard.press("q")
    drag(page, 1, 50, 20, free="after")
    grown = numbers(page, "size")
    assert grown[0] != was["size"][0] and grown[1:] == was["size"][1:]
    page.keyboard.press("w")
    page.keyboard.press("q")
    page.locator("#view").focus()
    at = numbers(page, "at")
    page.keyboard.press("ArrowUp")
    went = [b for a, b in zip(at, numbers(page, "at")) if a != b]
    assert len(went) == 1 and went[0] % .5 == 0


def arrange(page):
    """Another parent, a copy, a deletion and the way back."""
    thing(page, "Near bank")
    put(page, "#at2", "-1")
    thing(page, "Crate")
    before, at = shown(page), numbers(page, "at")
    page.select_option("#parent", label="The scene")
    assert numbers(page, "at") != at and shown(page) == before
    page.click("#undo")
    page.uncheck("#stay")
    page.select_option("#parent", label="The scene")
    assert numbers(page, "at") == at and shown(page) != before
    page.click("#undo")
    page.check("#stay")
    assert numbers(page, "at") == at and shown(page) == before
    # A group cannot go into itself. The page does not offer it.
    thing(page, "Near bank")
    assert "Crate" not in page.locator("#parent").inner_text()
    all_rows = rows(page)
    number = page.inner_text("#number")
    page.click("#duplicate")
    copy = page.inner_text("#number")
    assert copy != number and len(rows(page)) == len(all_rows) + 4
    page.click("#delete")
    assert rows(page) == all_rows
    page.click("#undo")
    assert len(rows(page)) == len(all_rows) + 4 and page.inner_text("#number") == copy
    page.click("#undo")
    assert rows(page) == all_rows
    page.click("#duplicate")
    assert int(page.inner_text("#number")) > int(number)
    page.click("#undo")
    page.click("#undo")


def reuse(page):
    """One copy differs, and follows its source in all else."""
    thing(page, "Islet reeds")
    first, marks = page.inner_text("#number"), page.locator("#tree i").count()
    put(page, "#name", "Tall reeds")
    put(page, "#size1", "2.5")
    assert page.locator("#tree i").count() == marks + 1 and page.locator("[data-revert=Size]").is_visible()
    thing(page, "Islet reeds")
    assert page.inner_text("#number") != first and numbers(page, "size")[1] != 2.5
    page.locator("#scenes button", has_text="Islet").click()
    thing(page, "Islet reeds")
    put(page, "#size0", "1.7")
    put(page, "#at0", "0.9")
    page.locator("#scenes button", has_text="Crossing").click()
    thing(page, "Tall reeds")
    assert numbers(page, "size")[1] == 2.5 and numbers(page, "size")[0] != 1.7 and numbers(page, "at")[0] == .9
    page.click("[data-revert=Size]")
    assert numbers(page, "size")[0] == 1.7
    page.click("#undo")
    # The lamp cannot hold the islet that holds it.
    page.locator("#scenes button", has_text="Lamp").click()
    here = revision(page)
    page.locator("#copies").get_by_role("button", name="Islet", exact=True).click()
    says(page, "cannot be inside itself")
    assert revision(page) == here
    page.locator("#scenes button", has_text="Crossing").click()
    # A branch becomes a scene, and looks the same.
    thing(page, "Near bank")
    before = shown(page)
    page.click("#share")
    assert shown(page) == before and page.locator("#scenes li").count() == 4
    page.click("#enter")
    assert value(page, "#sceneName") == "Near bank"
    page.locator("#scenes button", has_text="Crossing").click()


def refuse(page):
    """What is wrong changes nothing and says why."""
    thing(page, "Islet 2")
    here, at, all_rows = revision(page), numbers(page, "at"), rows(page)
    for name, text, why in (("#at0", "abc", "Use a number"), ("#at0", "99999", "outside its limits"), ("#size1", "0", "outside its limits"), ("#name", " ", "1 to 40")):
        put(page, name, text)
        says(page, why)
    assert revision(page) == here and numbers(page, "at") == at and rows(page) == all_rows
    # Escape leaves a field as it was.
    page.locator("#at0").focus()
    page.keyboard.type("77")
    page.keyboard.press("Escape")
    assert revision(page) == here and numbers(page, "at") == at
    thing(page, "Start")
    page.check("#hidden")
    page.click("#play")
    says(page, "Add a start")
    page.click("#undo")
    # The game cannot stand on a crate that is turned a little. It shows which one.
    page.click("#play")
    says(page, "Crate must stand level")
    assert value(page, "#name") == "Crate"
    put(page, "#turn1", "90")


def play(page):
    """A game starts from what a save would hold, and leaves the project alone."""
    before, here = shown(page), revision(page)
    page.click("#play")
    page.wait_for_function("() => Number(document.body.dataset.tick) > 30")
    page.keyboard.down("ArrowUp")
    page.wait_for_function("() => Number(document.body.dataset.tick) > 60")
    # The key comes up while Ctrl is down. The walker has to stop, also if it
    # fell off the bank by then and began again.
    page.keyboard.down("Control")
    page.keyboard.up("ArrowUp")
    page.keyboard.up("Control")
    page.wait_for_function("() => Number(document.body.dataset.tick) > 240")
    page.click("#pause")
    stands = page.evaluate("document.body.dataset.at")
    page.click("#pause")
    page.wait_for_function("() => Number(document.body.dataset.tick) > 280")
    page.click("#pause")
    assert page.evaluate("document.body.dataset.at") == stands
    still(page)
    tick = page.evaluate("document.body.dataset.tick")
    page.wait_for_timeout(200)
    assert page.evaluate("document.body.dataset.tick") == tick and page.locator("#left").is_hidden()
    assert all(page.locator(n).is_disabled() for n in ("#game", "#open", "#save", "#export", "#project"))
    page.click("#stop")
    assert revision(page) == here and shown(page) == before


def keep(page):
    """A project is saved once its file is safe, and not before."""
    asked = []
    page.on("dialog", lambda d: asked.append(d.message))
    other = page.locator("#game option:not(:checked)").first.get_attribute("value")
    game = value(page, "#game")
    title = value(page, "#project")
    put(page, "#project", "Mine")
    with page.expect_download() as got:
        page.click("#save")
    got.value.cancel()
    says(page, "in your downloads")
    expect(page.locator("#saved")).to_have_text("Not saved")
    fake = """how => { window.showSaveFilePicker = async o => {
        if (how === "abort") throw new DOMException("","AbortError")
        return {createWritable: async () => ({write: async t => { if (how === "full") throw Error("The disk is full."); window.written = [o.suggestedName,t] }, close: async () => {}})}
    } }"""
    for how, why in (("abort", "not saved"), ("full", "The disk is full.")):
        page.evaluate(fake, how)
        page.click("#save")
        says(page, why)
        expect(page.locator("#saved")).to_have_text("Not saved")
    page.evaluate(fake, "good")
    page.click("#save")
    expect(page.locator("#saved")).to_have_text("Saved")
    # Somebody undoes a change while the file is written. The file has the change.
    put(page, "#project", "Later")
    page.evaluate("""() => { window.showSaveFilePicker = async () => ({createWritable: async () => ({write: async t => {}, close: () => new Promise(r => window.finish = r)})}) }""")
    page.click("#save")
    page.wait_for_function("() => window.finish")
    page.click("#undo")
    expect(page.locator("#saved")).to_have_text("Saved")
    page.evaluate("window.finish()")
    expect(page.locator("#saved")).to_have_text("Not saved")
    page.click("#redo")
    expect(page.locator("#saved")).to_have_text("Saved")
    page.click("#undo")
    page.evaluate(fake, "good")
    page.click("#save")
    expect(page.locator("#saved")).to_have_text("Saved")
    name, text = page.evaluate("window.written")
    assert name == "Mine.scene3d.json" and json.loads(text)["name"] == "Mine" and not asked
    page.evaluate("window.showSaveFilePicker = undefined")
    # A copy that came and went used up its number.
    page.locator("#tree button").first.click()
    page.click("#duplicate")
    page.click("#undo")
    expect(page.locator("#saved")).to_have_text("Not saved")
    page.select_option("#game", other)
    assert len(asked) == 1
    page.select_option("#game", game)
    page.set_input_files("#file", {"name": "x.json", "mimeType": "application/json", "buffer": text.encode()})
    expect(page.locator("#project")).to_have_value("Mine")
    put(page, "#project", title)


def files(page, root, name):
    """A saved project comes back the same. A file that is not right leaves the open one."""
    path = root / f"check/{name}.scene3d.json"
    page.set_input_files("#file", path)
    still(page)
    again = root / f"check/{name}-again.json"
    save(page, again)
    assert again.read_bytes() == path.read_bytes()
    title = value(page, "#project")
    for text, why in (("{", "damaged"), ('{"game":"chess"}', "not here"), (path.read_text().replace('"framewake_layout": 1', '"framewake_layout": 9'), "newer version"), (path.read_text().replace('"hidden"', '"hiden"', 1), "damaged")):
        page.set_input_files("#file", {"name": "x.json", "mimeType": "application/json", "buffer": text.encode()})
        says(page, why)
        assert value(page, "#project") == title
    # A byte that is no text is not read as another name, here and on Linux.
    bad = root / f"check/{name}-bad.json"
    bad.write_bytes(path.read_bytes().replace(b'"name": "', b'"name": "\xff', 1))
    page.set_input_files("#file", bad)
    says(page, "damaged")
    assert value(page, "#project") == title
    told = subprocess.run([root / "bin/setpiece", "--play", bad], capture_output=True, text=True)
    assert told.returncode and "not a scene project" in told.stderr.lower() or "damaged" in told.stderr, told


def device(page):
    """The browser takes the graphics device and gives it back, also in a game."""
    before = shown(page)
    lose = """() => new Promise(done => {
        const c = document.getElementById("view"), loss = c.getContext("webgl2").getExtension("WEBGL_lose_context")
        c.addEventListener("webglcontextrestored",() => setTimeout(done,50),{once:true})
        loss.loseContext()
        setTimeout(() => loss.restoreContext(),100)
    })"""
    page.evaluate(lose)
    assert shown(page) == before and page.locator("#notice").is_hidden()
    page.click("#play")
    page.wait_for_function("() => Number(document.body.dataset.tick) > 5")
    page.evaluate(lose)
    still(page)
    assert page.inner_text("#pause") == "Go on"
    page.click("#stop")
    assert shown(page) == before


def sizes(page):
    for width, height in ((390, 844), (820, 1180), (1440, 900)):
        page.set_viewport_size({"width": width, "height": height})
        still(page)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert page.evaluate("(() => { const c = document.getElementById('view'); return c.width === c.clientWidth && c.height === c.clientHeight })()")


def touch(browser, root):
    """The other game on a phone, with fingers."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
    page = context.new_page()
    page.add_init_script("window.showSaveFilePicker = undefined")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((root / "bin/setpiece.html").as_uri())
    page.wait_for_selector("body[data-ready]")
    page.select_option("#game", label="Swift")
    still(page)
    fingers = context.new_cdp_session(page)

    def send(kind, *points):
        fingers.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(points)]})

    page.locator("#tree button", has_text="First gate").tap()
    page.tap("#frame")
    page.evaluate("scrollTo(0,0)")
    still(page)
    at = numbers(page, "at")
    box = page.locator("#view").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    # The white handle sits at the foot of the gate, below the middle.
    moved = False
    for down in range(0, 120, 12):
        send("touchStart", (x, y + down))
        send("touchMove", (x + 20, y + down))
        send("touchMove", (x + 45, y + down))
        send("touchEnd")
        if numbers(page, "at") != at:
            moved = True
            break
    assert moved and numbers(page, "at") != at
    # Two fingers zoom and do not edit.
    # A tap selects in the list, and the page stays where it is.
    page.keyboard.press("Escape")
    for _ in range(3):
        page.locator("#view").tap()
        assert page.locator("#tree [aria-pressed=true]").count() == 1 and page.evaluate("scrollY") == 0
    page.locator("#tree button", has_text="First gate").tap()
    page.evaluate("scrollTo(0,0)")
    still(page)
    here, before = revision(page), shown(page)
    send("touchStart", (x - 40, y))
    send("touchStart", (x - 40, y), (x + 40, y))
    send("touchMove", (x - 90, y), (x + 90, y))
    send("touchEnd")
    assert shown(page) != before and revision(page) == here
    page.locator("#tree button", has_text="High gate").tap()
    put(page, "#turn1", "-40")
    page.select_option("#step", "1")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    save(page, root / "check/swift.scene3d.json")
    page.tap("#play")
    page.wait_for_function("() => Number(document.body.dataset.tick) > 20")
    assert page.locator(".pad").is_visible()
    box = page.locator("[data-hold=up]").bounding_box()
    send("touchStart", (box["x"] + 20, box["y"] + 20))
    page.wait_for_timeout(300)
    send("touchEnd")
    page.tap("#stop")
    files(page, root, "swift")
    assert not errors, errors
    context.close()


def export(page, root):
    """The exported page plays alone, without the studio and without a network."""
    page.set_input_files("#file", root / "check/causeway.scene3d.json")
    still(page)
    with page.expect_download() as got:
        page.click("#export")
    got.value.save_as(root / "check/game.html")
    context = page.context.browser.new_context(offline=True)
    alone = context.new_page()
    errors, calls = [], []
    alone.on("pageerror", lambda e: errors.append(str(e)))
    alone.on("request", lambda r: calls.append(r.url) if not r.url.startswith(("file:", "blob:", "data:")) else None)
    alone.goto((root / "check/game.html").as_uri())
    alone.wait_for_selector("body[data-ready]")
    alone.keyboard.down("ArrowUp")
    alone.wait_for_function("() => Number(document.body.dataset.tick) > 40")
    alone.keyboard.up("ArrowUp")
    assert "of 3 beacons" in alone.inner_text("#score") and not errors and not calls, (errors, calls)
    # A long stop, and then a new try. It has only its own time.
    tick, most = alone.evaluate('''async () => {
        for (const from = performance.now(); performance.now()-from < 3000;);
        document.getElementById("again").click()
        const from = performance.now()
        for (let n = 0; n < 8; n++) await new Promise(requestAnimationFrame)
        return [Number(document.body.dataset.tick),(performance.now()-from)*.06+1]
    }''')
    assert 0 < tick <= most, (tick, most)
    held = alone.evaluate("JSON.parse(document.getElementById('data').textContent).text")
    assert held == (root / "check/causeway.scene3d.json").read_text()
    context.close()


def compare(page, root):
    """The same pictures of the saved scene and the game, on Linux and in Chrome."""
    worst = 0
    env = {**os.environ, "SDL_VIDEODRIVER": "offscreen", "LIBGL_ALWAYS_SOFTWARE": "1", "LP_NUM_THREADS": "2"}
    for n, game in enumerate(GAMES):
        seen = []
        for name, path in ((game, root / f"bin/{game}.scene3d.json"), (game + "-edited", root / f"check/{game}.scene3d.json")):
            subprocess.run([root / "bin/setpiece", "--check", root / "check", name, path], check=True, env=env, stdout=subprocess.DEVNULL)
            web = page.evaluate("([g,t]) => pictures(g,t)", [n, path.read_text()])
            assert len(web) == 8
            for k, data in enumerate(web):
                mine, theirs = base64.b64decode(data), (root / f"check/{name}-{k}.rgba").read_bytes()
                found = [abs(a - b) for i, (a, b) in enumerate(zip(mine, theirs)) if i % 4 != 3]
                assert len(found) == 3 * PIXELS
                mean = sum(found) / len(found)
                worst = max(worst, mean)
                assert mean < 1 and sum(f > 24 for f in found) < .01 * len(found), (name, k, mean)
            seen.append(web)
        assert all(a != b for a, b in zip(*seen))
    print(f"Both games show the same 32 pictures in the studio, in play, on Linux and in Chrome. Mean difference between the hosts at most {worst:.2f} of 255.")


def main():
    root = Path(sys.argv[1])
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(20000)
        # A test cannot press buttons in a window of the system. So save as a
        # browser without that window does, and keep() puts another one there.
        page.add_init_script("window.showSaveFilePicker = undefined")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto((root / "bin/setpiece.html").as_uri())
        page.wait_for_selector("body[data-ready]")
        still(page)
        assert json.loads((root / "bin/causeway.scene3d.json").read_text())["name"] == value(page, "#project")
        for step in (pick, shape, arrange, reuse, refuse, play):
            step(page)
        save(page, root / "check/causeway.scene3d.json")
        keep(page)
        files(page, root, "causeway")
        device(page)
        sizes(page)
        export(page, root)
        assert not errors, errors
        touch(browser, root)
        print("The studio edits both games with pointer, keys and touch, and saved files come back the same.")
        page.goto((root / "check.html").as_uri())
        page.wait_for_function("() => window.pictures")
        compare(page, root)
        browser.close()


main()
