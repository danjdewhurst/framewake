"""Use tools in the shipped Studio page: good ones, and ones that crash, hang or lie.

Run extensions/tools_verify.py first, after Studio is built. It makes the tools.
Usage: tools_test.py DIRECTORY_OF_TOOLS [--captures DIRECTORY]
"""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
STOCK = ROOT / "target/framewake.html"
STAY = "The rest of Studio goes on without it."


def start(browser, page=STOCK, size=(1440, 900), touch=False, end=""):
    context = browser.new_context(viewport=dict(width=size[0], height=size[1]), offline=True, has_touch=touch, is_mobile=touch, accept_downloads=True)
    view = context.new_page()
    view.problems = []
    view.on("pageerror", lambda error: view.problems.append(str(error)))
    view.on("console", lambda message: view.problems.append(message.text) if message.type == "error" else None)
    view.on("request", lambda request: view.problems.append(request.url) if not request.url.startswith(("file:", "blob:", "data:")) else None)
    view.goto(page.as_uri() + end)
    expect(view.locator("#tick")).to_have_value("38")
    button = view.locator("#browseProjects")
    if not button.is_visible():
        view.locator("#projectMenu").click()
        button = view.locator("#menuProjects")
    button.click()
    expect(view.locator("#projectDesk")).to_be_visible()
    return view


def done(page):
    assert not page.problems, page.problems
    page.context.close()


def choose(page, action, path):
    with page.expect_file_chooser() as picker:
        action()
    picker.value.set_files(str(path))


def add(page, path, says=None):
    choose(page, page.locator("#deskAddTool").click, path)
    expect(page.locator("#deskNotice")).to_contain_text(says or f"{path.stem} 1.0.0 is here until you close this page", timeout=20000)


def row(page, name):
    return page.locator("#deskToolList li").filter(has=page.locator("strong", has_text=name))


def state(page, name, is_now, why=""):
    expect(row(page, name).locator(".pill")).to_have_text(is_now, timeout=20000)
    if why:
        expect(row(page, name).locator(".toolWhy")).to_have_text(f"{why} {STAY}")


def select(page, game, thing):
    page.locator("#deskGames").select_option(label=next(t for t in page.locator("#deskGames option").all_inner_texts() if t.startswith(game)))
    button = page.locator("#deskNodes").get_by_role("button", name=thing, exact=True)
    if not button.is_visible():
        group = page.locator("#deskNodes details").filter(has=page.get_by_role("button", name=thing, exact=True, include_hidden=True))
        group.locator("summary").click()
    button.click()
    expect(page.locator("#deskEntity")).to_have_text(thing)


def field(page, name):
    return page.locator("#deskFields").get_by_label(name, exact=True)


def saved(page, button):
    with page.expect_download() as download:
        button.click()
    return Path(download.value.path()).read_bytes(), download.value.suggested_filename


def trial(page):
    return saved(page, page.locator("#deskDownloadTrial"))[0]


def place(page):
    """Where the map is now, and its point as a part of it. Each answer of a tool brings a new
    map, so take all of it in one step."""
    return page.evaluate("""() => {
        const map = document.querySelector(".toolMap").getBoundingClientRect(), grip = document.querySelector(".toolMap button").getBoundingClientRect()
        return {x: map.x, y: map.y, width: map.width, height: map.height,
                at: [(grip.x + grip.width/2 - map.x) / map.width, (grip.y + grip.height/2 - map.y) / map.height]}
    }""")


def drag(page, x, y, to_x, to_y):
    box = place(page)
    at = lambda u, v: (box["x"] + box["width"] * u, box["y"] + box["height"] * v)
    page.mouse.move(*at(x, y))
    page.mouse.down()
    page.mouse.move(*at(to_x, to_y), steps=6)
    page.mouse.up()


def editor(browser, tools, shot):
    """The map fills in the form that is there. What it applies is what somebody types."""
    page = start(browser)
    expect(page.locator("#deskNoTools")).to_be_visible()
    shot(page, "no tools")
    add(page, tools / "places.fwtool")
    state(page, "places", "On")
    original = saved(page, page.locator("#deskDownloadOriginal"))[0]
    for game, thing, x, y in (("Mote", "Lantern 2", "Centre X", "Centre Y"), ("Crossing", "Pier 3", "Position X", "Position Y")):
        select(page, game, thing)
        expect(page.locator("#deskTool").get_by_role("heading")).to_have_text(f"Place {thing}")
        before = [field(page, n).input_value() for n in (x, y)]
        grip = page.get_by_role("button", name=f"Place of {thing}")
        u, v = place(page)["at"]
        # Taking the point and letting it go again does not move the thing.
        drag(page, u, v, u, v)
        assert [field(page, n).input_value() for n in (x, y)] == before
        expect(page.locator("#deskApply")).to_be_disabled()
        drag(page, u, v, u + .1, v - .05)
        moved = [int(field(page, n).input_value()) for n in (x, y)]
        assert moved[0] > int(before[0]) and moved[1] < int(before[1]), (game, before, moved)
        grip.press("ArrowLeft")
        grip.press("Shift+ArrowDown")
        assert [int(field(page, n).input_value()) for n in (x, y)] == [moved[0] - 1, moved[1] + 8]
        expect(grip).to_be_focused()
        # The snap button comes and goes with the value that it is for.
        field(page, x).fill(str(moved[0] // 8 * 8 + 3))
        snap = page.get_by_role("button", name="Snap X to 8")
        snap.click()
        assert int(field(page, x).input_value()) == moved[0] // 8 * 8
        expect(snap).to_have_count(0)
        page.locator("#deskReset").click()
        expect(page.locator("#deskApply")).to_be_disabled()
        assert [field(page, n).input_value() for n in (x, y)] == before
        expect(grip).to_have_accessible_name(f"Place of {thing}: X {before[0]}, Y {before[1]}. Move it with the arrow keys.")

    # The same numbers from the map and from the keyboard make the same recording.
    select(page, "Mote", "Lantern 2")
    grip = page.get_by_role("button", name="Place of Lantern 2")
    for _ in range(3):
        grip.press("Shift+ArrowRight")
    shot(page, "a lantern on the map")
    values = [field(page, n).input_value() for n in ("Centre X", "Centre Y")]
    page.locator("#deskApply").click()
    expect(page.locator("#deskTrial")).to_have_attribute("aria-pressed", "true")
    by_map = trial(page)
    page.locator("#deskUndo").click()
    expect(page.locator("#deskDownloadTrial")).to_be_disabled()
    for name, value in zip(("Centre X", "Centre Y"), values):
        field(page, name).fill(value)
    page.locator("#deskApply").click()
    assert trial(page) == by_map and by_map != original
    page.locator("#deskDiscard").click()
    # The game still says no. A tool cannot put in what the game refuses.
    select(page, "Crossing", "Departure pier")
    grip = page.get_by_role("button", name="Place of Departure pier")
    for _ in range(12):
        grip.press("Shift+ArrowDown")
    page.locator("#deskApply").click()
    expect(page.locator("#deskNotice")).to_have_class("error")
    expect(page.locator("#deskTrial")).to_be_disabled()

    # The tool has nothing for a game that came as a module.
    choose(page, page.locator("#deskOpen").click, tools / "sled.wasm")
    expect(page.locator("#deskGames option")).to_have_count(4)
    # Its shelter has a left edge and no height, so there is no map, and the form is as it was.
    page.locator("#deskNodes").get_by_role("button", name="Shelter").click()
    field(page, "Left edge").press("ArrowUp")
    page.wait_for_timeout(300)
    expect(page.locator("#deskTool section")).to_have_count(0)
    page.locator("#deskApply").click()
    expect(page.locator("#deskTrial")).to_have_attribute("aria-pressed", "true")
    done(page)


def importer(browser, tools, shot):
    page = start(browser)
    add(page, tools / "fit.fwtool")
    use = page.get_by_role("button", name="Choose a file · fit")
    for source in ("Dock Bell.wav", "old-radio.wav", "field.wav", "studio take.wav", "surround.wav"):
        choose(page, use.click, tools / source)
        name = source[:-4].lower().replace(" ", "-") + "-48k.wav"
        save = page.get_by_role("button", name=f"Save {name}")
        expect(save).to_be_visible(timeout=45000)
        data, called = saved(page, save)
        assert called == name and data == (tools / name).read_bytes()
    page.locator(".toolResult").scroll_into_view_if_needed()
    shot(page, "a sound that fits")
    page.get_by_role("button", name="Play", exact=True).last.click()
    # A file that it cannot read is not a broken tool.
    choose(page, use.click, tools / "sled.wasm")
    expect(row(page, "fit").get_by_role("status")).to_contain_text("This tool reads .wav.")
    state(page, "fit", "On")
    # One that makes a file which no game can read is.
    add(page, tools / "fit-1.1.0.fwtool", "fit 1.1.0 took the place of the one before.")
    choose(page, page.get_by_role("button", name="Choose a file · fit").click, tools / "sled.wasm")
    expect(row(page, "fit").get_by_role("status")).to_contain_text("This tool reads .wav.")
    choose(page, page.get_by_role("button", name="Choose a file · fit").click, tools / "field.wav")
    state(page, "fit", "Stopped", "It made a file that no game can read.")
    expect(row(page, "fit").get_by_role("button", name="Save")).to_have_count(0)
    done(page)


def slow(page, **times):
    """Hold back the next requests to the workers. Each operation has a list of times in milliseconds."""
    page.evaluate("""times => {
        if (!window.slowed) {
            const post = Worker.prototype.postMessage
            window.asked = []
            Worker.prototype.postMessage = function (data, ...rest) {
                window.asked.push(data)
                setTimeout(() => post.call(this, data, ...rest), window.slowed[data.op]?.shift() ?? 0)
            }
        }
        window.slowed = times
    }""", times)


def reading(page, *times):
    """Hold back what comes out of the next files that somebody chooses."""
    page.evaluate("""times => {
        const read = Blob.prototype.arrayBuffer
        window.reads = times
        Blob.prototype.arrayBuffer = async function () { await new Promise(done => setTimeout(done, window.reads.shift() ?? 0)); return read.call(this) }
    }""", list(times))


def starting(page, times):
    """Wait until so many tools have been told to start. The page allows no script from text."""
    for _ in range(100):
        if page.evaluate("asked.filter(item => item.op === 'start').length") >= times:
            return
        page.wait_for_timeout(20)
    raise AssertionError("no tool starts")


def late(browser, tools):
    """Answers that come late, and hands that are faster than a tool."""
    page = start(browser)
    add(page, tools / "places.fwtool")
    select(page, "Mote", "Lantern 2")
    x, map_of = field(page, "Centre X"), page.get_by_role("button", name="Place of Lantern 2")
    # A number that the form refuses gets no map. The next good one does.
    for bad in ("1.5", "99999", ""):
        x.fill("99")
        expect(page.get_by_role("button", name="Snap X to 8")).to_be_visible()
        x.fill(bad)
        expect(page.locator("#deskTool section")).to_have_count(0)
    x.fill("99")
    snap = page.get_by_role("button", name="Snap X to 8")
    expect(snap).to_be_visible()
    # The button is for 99, and the form has 43 by now.
    slow(page, panel=[900])
    x.fill("43")
    snap.click()
    expect(page.locator("#deskNotice")).to_contain_text("places still has to look at the new values")
    assert x.input_value() == "43"
    # The map goes on from the values of now.
    map_of.press("ArrowRight")
    assert x.input_value() == "44"
    expect(map_of).to_have_accessible_name("Place of Lantern 2: X 44, Y " + field(page, "Centre Y").input_value() + ". Move it with the arrow keys.")
    page.wait_for_timeout(1100)
    snap.click()
    assert x.input_value() == "48"
    page.locator("#deskReset").click()

    # After a step in time, a tool knows where everything is now.
    page.wait_for_timeout(200)
    rows = lambda: page.evaluate("JSON.stringify(JSON.parse(asked.filter(item => item.op === 'panel').at(-1).data.question).rows)")
    before, count = rows(), page.evaluate("asked.length")
    page.locator("#deskEnd").click()
    page.wait_for_timeout(300)
    assert rows() != before and page.evaluate("asked.length") == count + 1
    expect(map_of).to_be_visible()

    # A tool that stops while somebody holds its map lets go of it.
    add(page, tools / "drop.fwtool")
    part = page.locator("#deskTool section").filter(has_text="Drop it")
    expect(part).to_be_visible()
    box = part.locator(".toolMap").bounding_box()
    page.mouse.move(box["x"] + 30, box["y"] + 30)
    page.mouse.down()
    page.mouse.move(box["x"] + 60, box["y"] + 40, steps=3)
    state(page, "drop", "Stopped", "It crashed.")
    page.mouse.up()
    x.fill("75")
    expect(map_of).to_have_accessible_name("Place of Lantern 2: X 75, Y " + field(page, "Centre Y").input_value() + ". Move it with the arrow keys.")
    row(page, "drop").get_by_role("button", name="Remove").click()

    # Two newer versions: the one that was chosen last counts, also if the other one is slower.
    slow(page, start=[1200])
    choose(page, page.locator("#deskAddTool").click, tools / "places-1.1.0.fwtool")
    starting(page, 2)
    add(page, tools / "places.fwtool", "places 1.0.0 took the place of the one before.")
    page.wait_for_timeout(1500)
    expect(page.locator("#deskToolList li")).to_have_count(1)
    expect(row(page, "places")).to_contain_text("1.0.0")
    # A tool on its way in does not get in after it was removed, or after all were turned off.
    slow(page, start=[700, 700])
    choose(page, page.locator("#deskAddTool").click, tools / "places-1.1.0.fwtool")
    starting(page, 4)
    row(page, "places").get_by_role("button", name="Remove").click()
    expect(page.locator("#deskNotice")).to_contain_text("places 1.1.0 did not come in, because the tools changed before it was ready.")
    choose(page, page.locator("#deskAddTool").click, tools / "plain.fwtool")
    starting(page, 5)
    page.evaluate("location.hash = '#safe'")
    expect(page.locator("#deskNotice")).to_contain_text("plain 1.0.0 did not come in")
    page.wait_for_timeout(900)
    expect(page.locator("#deskNoTools")).to_be_visible()
    page.evaluate("history.replaceState(null, '', location.pathname)")

    # The same if the file itself is slow: all off, one removed, and a newer choice.
    starts = lambda: page.evaluate("asked.filter(item => item.op === 'start').length")
    count = starts()
    reading(page, 500)
    choose(page, page.locator("#deskAddTool").click, tools / "plain.fwtool")
    page.evaluate("location.hash = '#safe'")
    expect(page.locator("#deskNotice")).to_contain_text("plain 1.0.0 did not come in", timeout=3000)
    page.evaluate("history.replaceState(null, '', location.pathname)")
    add(page, tools / "places.fwtool")
    page.evaluate("window.reads = [500]")
    choose(page, page.locator("#deskAddTool").click, tools / "places-1.1.0.fwtool")
    row(page, "places").get_by_role("button", name="Remove").click()
    expect(page.locator("#deskNotice")).to_contain_text("places 1.1.0 did not come in", timeout=3000)
    page.evaluate("window.reads = [700, 0]")
    choose(page, page.locator("#deskAddTool").click, tools / "places-1.1.0.fwtool")
    add(page, tools / "places.fwtool")
    expect(page.locator("#deskNotice")).to_contain_text("places 1.1.0 did not come in, because the tools changed before it was ready. 1.0.0 stays.", timeout=3000)
    assert starts() == count + 2
    expect(row(page, "places")).to_contain_text("1.0.0")

    # What waits behind a slow answer is not asked when the form is no good, or a run plays.
    asks = lambda: page.evaluate("asked.filter(item => item.op === 'panel').length")
    for stop in (lambda: x.fill(""), lambda: page.locator("#deskPlay").click()):
        x.fill("99")
        expect(page.get_by_role("button", name="Snap X to 8")).to_be_visible()
        slow(page, panel=[500])
        x.fill("43")
        x.fill("51")
        count = asks()
        stop()
        page.wait_for_timeout(700)
        assert asks() == count, (asks(), count)
        if page.locator("#deskPlay").get_attribute("aria-label") == "Pause":
            page.locator("#deskPlay").click()
        x.fill("99")
        expect(page.get_by_role("button", name="Snap X to 8")).to_be_visible()
    page.locator("#deskReset").click()

    # The part of the old version goes with it, also before the new one has answered. So neither
    # its buttons nor its map can fill in the form.
    x.fill("99")
    grip = page.locator("#deskTool .toolMap button")
    expect(grip).to_be_visible()
    grip.focus()
    slow(page, panel=[900])
    add(page, tools / "places-1.1.0.fwtool", "places 1.1.0 took the place of the one before.")
    expect(page.locator("#deskTool section")).to_have_count(0, timeout=300)
    page.keyboard.press("ArrowRight")
    assert x.input_value() == "99"
    page.get_by_role("button", name="Snap X to 16").click()
    assert x.input_value() == "96"

    # The same while a run plays, for a tool that is turned off, removed or not wanted at all.
    def off():
        row(page, "places").get_by_role("button", name="Turn off").click()

    def gone():
        row(page, "places").get_by_role("button", name="Remove").click()

    for stop in (off, gone, lambda: page.evaluate("location.hash = '#safe'")):
        if not page.locator("#deskToolList li").count():
            add(page, tools / "places.fwtool")
        if row(page, "places").get_by_role("button", name="Turn on").count():
            row(page, "places").get_by_role("button", name="Turn on").click()
        x.fill("99")
        expect(grip).to_be_visible()
        page.locator("#deskPlay").click()
        expect(page.locator("#deskPlay")).to_have_attribute("aria-label", "Pause")
        # A tool that is on keeps its part, and to take it stops the run.
        expect(grip).to_be_visible()
        stop()
        expect(page.locator("#deskTool > *")).to_have_count(0, timeout=300)
        assert page.locator("#deskPlay").get_attribute("aria-label") == "Pause" and x.input_value() == "99"
        page.locator("#deskPlay").click()
    page.evaluate("history.replaceState(null, '', location.pathname)")
    page.locator("#deskReset").click()
    row(page, "places").get_by_role("button", name="Remove").click()

    # Two files for one importer: it makes one at a time, and the last one stays.
    add(page, tools / "fit.fwtool")
    slow(page, convert=[900])
    use = page.get_by_role("button", name="Choose a file · fit")
    for name in ("Dock Bell.wav", "old-radio.wav", "field.wav"):
        choose(page, use.click, tools / name)
    save = page.get_by_role("button", name="Save field-48k.wav")
    expect(save).to_be_visible(timeout=45000)
    page.wait_for_timeout(300)
    assert saved(page, save)[0] == (tools / "field-48k.wav").read_bytes()
    assert page.evaluate("asked.filter(item => item.op === 'convert').map(item => item.data.name)") == ["Dock Bell.wav", "field.wav"]
    done(page)


def upgrade(browser, tools):
    page = start(browser)
    add(page, tools / "places.fwtool")
    select(page, "Mote", "Lantern 2")
    field(page, "Centre X").fill("99")
    expect(page.get_by_role("button", name="Snap X to 8")).to_be_visible()
    add(page, tools / "places-1.1.0.fwtool", "places 1.1.0 took the place of the one before.")
    expect(page.get_by_role("button", name="Snap X to 16")).to_be_visible()
    expect(page.get_by_role("button", name="Snap X to 8")).to_have_count(0)
    assert field(page, "Centre X").input_value() == "99"
    # To go on working while a file is read does not lose it.
    page.evaluate("""() => {
        const read = Blob.prototype.arrayBuffer
        Blob.prototype.arrayBuffer = async function () { await new Promise(done => setTimeout(done, 400)); return read.call(this) }
    }""")
    choose(page, page.locator("#deskAddTool").click, tools / "fit.fwtool")
    page.locator("#deskNext").click()
    state(page, "fit", "On")
    assert field(page, "Centre X").input_value() == "99"
    add(page, tools / "upgrade.fwtool", "places 1.2.0 does not work. It is for contract 2, and this Studio has 1. 1.1.0 stays.")
    state(page, "places", "On")
    # The same file once more gives buttons that look the same, and they belong to the new copy.
    add(page, tools / "places-1.1.0.fwtool", "places 1.1.0 took the place of the one before.")
    expect(page.locator("#deskTool [data-tool=places]:not([data-waiting])")).to_have_count(1)
    page.get_by_role("button", name="Snap X to 16").click()
    assert field(page, "Centre X").input_value() == "96"
    row(page, "fit").get_by_role("button", name="Remove").click()
    # And back, with the file of the older one.
    add(page, tools / "places.fwtool", "places 1.0.0 took the place of the one before.")
    expect(page.locator("#deskToolList li")).to_have_count(1)
    row(page, "places").get_by_role("button", name="Turn off").click()
    expect(page.locator("#deskTool section")).to_have_count(0)
    row(page, "places").get_by_role("button", name="Turn on").click()
    expect(page.locator("#deskTool section")).to_have_count(1)
    row(page, "places").get_by_role("button", name="Remove").click()
    expect(page.locator("#deskTool section")).to_have_count(0)
    expect(page.locator("#deskNoTools")).to_be_visible()
    expect(page.locator("#deskAddTool")).to_be_focused()
    done(page)


def trouble(browser, tools, shot):
    """One bad tool at a time, next to two good ones and a trial that is not saved."""
    page = start(browser)
    add(page, tools / "places.fwtool")
    add(page, tools / "plain.fwtool")
    select(page, "Mote", "Spirit")
    page.locator("#deskFields input").first.fill("1")
    page.locator("#deskApply").click()
    kept = trial(page)
    for name, why in (("crash", "It crashed."), ("long", "Its answer is too large."), ("lie", "It offered something that the form does not have."),
                      ("hang", "It gave no answer in 4 seconds.")):
        add(page, tools / f"{name}.fwtool")
        if name == "hang":
            # While it hangs, the others answer for another thing.
            select(page, "Mote", "Lantern 2")
            expect(page.locator("#deskTool").get_by_role("heading", name="Place Lantern 2")).to_be_visible(timeout=2000)
            page.get_by_role("button", name="Place of Lantern 2").press("ArrowRight")
            expect(row(page, "hang").locator(".pill")).to_have_text("On")
        state(page, name, "Stopped", why)
        if name == "lie":
            shot(page, "a tool that stopped")
        row(page, name).get_by_role("button", name="Start again").click()
        state(page, name, "Stopped", why)
    for name, why in (("other", "other 1.0.0 does not work. Its module is another one than its file says."), ("needs", "needs 1.0.0 does not work. It needs env.fetch from outside."),
                      ("half", "This is not a whole .fwtool file.")):
        add(page, tools / f"{name}.fwtool", why)
        expect(page.locator("#deskNotice")).to_have_class("error")
    expect(page.locator("#deskToolList li")).to_have_count(6)
    state(page, "places", "On")
    state(page, "plain", "On")
    expect(page.locator("#deskTool")).to_contain_text("I do no harm.")
    assert trial(page) == kept
    done(page)


def embedded(browser, tools, shot):
    page = start(browser, tools / "studio.html")
    for name in ("places", "fit"):
        state(page, name, "On")
    done(page)
    page = start(browser, tools / "trouble.html")
    state(page, "places", "On")
    select(page, "Mote", "Lantern 2")
    state(page, "hang", "Stopped", "It gave no answer in 4 seconds.")
    # The address of the page is the way back in, for a page that is open and for a new one.
    page.evaluate("location.hash = '#safe'")
    for name in ("places", "fit", "hang"):
        state(page, name, "Off")
    done(page)
    page = start(browser, tools / "trouble.html", end="#safe")
    expect(page.locator("#deskSafe")).to_be_visible()
    for name in ("places", "fit", "hang"):
        state(page, name, "Off")
    select(page, "Mote", "Lantern 2")
    page.wait_for_timeout(300)
    expect(page.locator("#deskTool section")).to_have_count(0)
    shot(page, "all tools off")
    row(page, "places").get_by_role("button", name="Turn on").click()
    expect(page.locator("#deskTool").get_by_role("heading", name="Place Lantern 2")).to_be_visible()
    done(page)
    # A page with a tool that somebody damaged opens all the same.
    broken = tools / "damaged.html"
    text = (tools / "studio.html").read_text()
    assert text.count('"name":"places"') == 1
    broken.write_text(text.replace('"name":"places"', '"name":"plaice"').replace('"kind":"editor"', '"kind":"editors"'))
    page = start(browser, broken)
    expect(page.locator("#deskNotice")).to_contain_text("plaice 1.0.0 is not an editor and not an importer. Everything else works.")
    state(page, "fit", "On")
    done(page)


def small(browser, tools, shot):
    for size in ((390, 844), (320, 640), (844, 390)):
        page = start(browser, tools / "studio.html", size, touch=True)
        state(page, "places", "On")
        page.locator("#deskNodes").scroll_into_view_if_needed()
        select(page, "Mote", "Lantern 2")
        grip = page.get_by_role("button", name="Place of Lantern 2")
        page.locator(".toolMap").scroll_into_view_if_needed()
        box = place(page)
        page.touchscreen.tap(box["x"] + box["width"] * .25, box["y"] + box["height"] * .5)
        name = grip.get_attribute("aria-label")
        assert f"X {field(page, 'Centre X').input_value()}, Y {field(page, 'Centre Y').input_value()}" in name
        expect(page.locator("#deskApply")).to_be_enabled()
        shot(page, "the map on a phone")
        page.locator("#deskToolbox").scroll_into_view_if_needed()
        for part in ("#deskTool", "#deskToolbox"):
            for box in page.locator(f"{part} button:visible").evaluate_all("all => all.map(b => b.getBoundingClientRect().toJSON())"):
                assert box["left"] >= 0 and box["right"] <= size[0], (size, part, box)
        assert page.evaluate("document.querySelector('#projectDesk').scrollWidth <= innerWidth")
        shot(page, "the tools on a phone")
        done(page)


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tools", type=Path)
    options.add_argument("--captures", type=Path)
    chosen = options.parse_args()
    if chosen.captures:
        chosen.captures.mkdir(parents=True, exist_ok=True)

    def shot(page, name):
        if chosen.captures:
            size = page.viewport_size
            page.screenshot(path=chosen.captures / f"{name.replace(' ', '-')}-{size['width']}.png")
    tools = chosen.tools.resolve()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", chromium_sandbox=True)
        editor(browser, tools, shot)
        importer(browser, tools, shot)
        upgrade(browser, tools)
        late(browser, tools)
        trouble(browser, tools, shot)
        embedded(browser, tools, shot)
        small(browser, tools, shot)
        browser.close()
    print("The tools of Studio work, and the bad ones stop alone.")


if __name__ == "__main__":
    main()
