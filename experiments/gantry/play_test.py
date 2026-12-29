"""Exercise the built HTML over file:// with native GTRY recordings."""
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

root = Path(sys.argv[1]).resolve()
fall, win = ((root / name).read_bytes() for name in ("fall.gtry", "win.gtry"))
url = (root / "gantry.html").as_uri()


def save(page):
    with page.expect_download() as pending:
        page.locator("#save").click()
    return pending.value.path().read_bytes()


def upload(page, data):
    with page.expect_file_chooser() as chooser:
        page.locator("#load").click()
    chooser.value.set_files({"name": "run.gtry", "mimeType": "application/octet-stream", "buffer": data})
    expect(page.locator("#load")).to_be_enabled()


def capture(page, label):
    # Wait until the resized canvas and CSS have both been presented.
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r())))")
    if len(sys.argv) > 2:
        page.screenshot(path=Path(sys.argv[2]) / (label + ".png"))


def fits(page):
    assert page.evaluate("""() => {
        const doc = document.documentElement
        const panel = document.querySelector('#inspect')
        const visible = [...document.querySelectorAll('button, input[type=range]')]
            .filter(b => b.offsetWidth && !b.closest('dialog'))
        return doc.scrollWidth <= doc.clientWidth &&
            panel.scrollWidth <= panel.clientWidth + 1 &&
            visible.every(b => b.getBoundingClientRect().left >= 0 &&
                b.getBoundingClientRect().right <= doc.clientWidth + 1)
    }""")


def desktop(page):
    q = page.locator
    key = page.keyboard.press
    tick = expect(q("#tick"))
    fits(page)
    tick.to_have_text("0")
    capture(page, "start")
    assert save(page) == fall
    q("#action").click()
    tick.to_have_text("91", timeout=15000)
    expect(q("#headline")).to_have_text("Off the edge")
    q("#action").click()
    tick.to_have_text("37")
    expect(q("#verdict")).to_have_text("Jump rejected")
    expect(q("#buffer")).to_have_text("0 → 3")
    capture(page, "rejected")
    q("#last").click()
    tick.to_have_text("32")
    key("ArrowRight")
    tick.to_have_text("33")
    expect(q("#verdict")).to_have_text("Walked off")
    q("#prev").click()
    tick.to_have_text("32")
    q("#below").click()
    page.mouse.move(20, 26)
    capture(page, "below")
    tick.to_have_text("32")
    frame = q("#sky").screenshot()
    page.mouse.move(450, 297)
    page.mouse.down()
    page.mouse.move(560, 345, steps=4)
    page.mouse.up()
    page.mouse.wheel(0, -105)
    capture(page, "orbit")
    tick.to_have_text("32")
    assert frame != q("#sky").screenshot()
    q("#reset").click()
    q("#boxes").uncheck()
    q("#boxes").check()
    key("j")
    assert save(page) == fall
    key("]")
    tick.to_have_text("37")
    expect(q("#verdict")).to_have_text("Jump accepted")
    expect(q("#trialResult")).to_have_text("Delivered · 1286")
    expect(q("#load")).to_be_disabled()
    expect(q("#fresh")).to_be_disabled()
    capture(page, "accepted")
    q("#first").click()
    tick.to_have_text("33")
    expect(q("#grace")).to_have_text("0 → 4")
    q("#jump").click()
    page.mouse.move(20, 26)
    for _ in range(14):
        key("ArrowRight")
    tick.to_have_text("51")
    expect(q("#ghost")).to_contain_text("Cyan ghost")
    capture(page, "trial")
    q("#seek").evaluate("el => { el.value = 120; el.dispatchEvent(new Event('input')) }")
    tick.to_have_text("120")
    expect(q("#total")).to_have_text("1 / 5")
    capture(page, "collected")
    key("End")
    tick.to_have_text("1286")
    expect(q("#ghost")).to_contain_text("No ghost")
    expect(q("#total")).to_have_text("5 / 5")
    saved = save(page)
    assert saved == win
    with (root / "browser.gtry").open("xb") as file:
        file.write(saved)
    # Keep/replace commands cannot silently remove an outstanding trial.
    for shortcut in ("r", "g", "c"):
        key(shortcut)
        tick.to_have_text("1286")
        assert save(page) == win
    q("#discard").click()
    tick.to_have_text("37")
    assert save(page) == fall
    for invalid in (fall[:-1], win[:24] + b"\xff" + win[25:], bytes(36029), b""):
        upload(page, invalid)
        expect(q("#notice")).to_contain_text("unchanged")
        tick.to_have_text("37")
        assert save(page) == fall
    upload(page, win)
    expect(q("#notice")).to_contain_text("Opened 1286 inputs")
    tick.to_have_text("0")
    key("End")
    tick.to_have_text("1286")
    q("#dismiss").click()
    expect(q("#headline")).to_have_text("Delivery complete")
    capture(page, "delivered")
    assert save(page) == win
    page.set_viewport_size({"width": 930, "height": 595})
    fits(page)
    bar = q("#seek").bounding_box()
    page.mouse.click(bar["x"] + bar["width"]/2, bar["y"] + bar["height"]/2)
    assert 640 <= int(q("#tick").inner_text()) <= 646
    q("#help").click()
    expect(q("#manual")).to_be_visible()
    key("Escape")
    expect(q("#manual")).to_be_hidden()
    assert save(page) == win
    q("#demo").click()
    key("l")
    key("c")
    page.keyboard.down("w")
    page.keyboard.down("Shift")
    key("Space")
    page.wait_for_function("Number(document.querySelector('#tick').textContent) >= 39")
    key("p")
    page.keyboard.up("w")
    page.keyboard.up("Shift")
    controls = save(page)[24:-4]
    assert controls[:32] == fall[24:56]
    assert any(b & 33 == 33 for b in controls[32:]) and sum(bool(b & 16) for b in controls[32:]) == 1
    key("Backspace")
    tick.to_have_text("32")
    assert save(page) == fall
    key("]")
    q("#keep").click()
    assert save(page) == win
    expect(q("#discard")).to_be_hidden()
    print("Desktop replay, trace, orbit, input, branch, recovery and native interchange passed")


def delayed_input(browser):
    page = browser.new_page(offline=True, viewport={"width": 920, "height": 620})
    page.add_init_script("""
        let stamp = 1000, next
        performance.now = () => stamp
        window.requestAnimationFrame = callback => { next = callback; return 1 }
        window.stepTo = time => { stamp = time; next(stamp) }
        window.keyAt = (code, time, down=true) => {
            const event = new KeyboardEvent(down ? "keydown" : "keyup", {code})
            Object.defineProperty(event, "timeStamp", {value:time})
            document.dispatchEvent(event)
        }
    """)
    page.goto(url)
    page.wait_for_selector("#app[data-ready=true]")
    page.evaluate("""() => {
        keyAt("KeyR",1000)
        stepTo(1500)
        // These DOM events were created at 250 ms and 350 ms. They reach
        // the handlers at 500 ms, with 18 ticks still awaiting simulation.
        keyAt("KeyW",1250)
        keyAt("Space",1251)
        keyAt("KeyW",1350,false)
        keyAt("KeyP",1500)
        stepTo(7500)
    }""")
    expect(page.locator("#tick")).to_have_text("12")
    page.evaluate("""() => {
        keyAt("KeyP",7500)
        stepTo(7500)
        stepTo(7500)
        keyAt("KeyP",7500)
    }""")
    expect(page.locator("#tick")).to_have_text("30")
    assert list(save(page)[24:-4]) == [0]*15+[17]+[1]*5+[0]*9
    # The restart or branch can arrive in the same delayed event batch
    # as a whole key press. The dispatch clock is already at 7500 ms.
    for begin in ("KeyR", "KeyC"):
        page.evaluate("""begin => {
            keyAt("KeyG",6900)
            keyAt(begin,7000)
            keyAt("KeyW",7250)
            keyAt("Space",7251)
            keyAt("KeyW",7350,false)
            for (let i=0;i<3;i++) stepTo(7500)
            keyAt("KeyP",7500)
        }""", begin)
        expect(page.locator("#tick")).to_have_text("30", timeout=1000)
        assert list(save(page)[24:-4]) == [0]*15+[17]+[1]*5+[0]*9
    page.evaluate("""() => {
        keyAt("Backspace",7500)
        keyAt("KeyL",7500)
        keyAt("KeyC",7500)
        keyAt("KeyF",7500)
    }""")
    expect(page.locator("#tick")).to_have_text("32")
    expect(page.locator("#ghost")).to_contain_text("First change at 33")
    expect(page.locator("#notice")).to_contain_text("ends at 32")
    expect(page.locator("#first")).to_be_hidden()
    assert save(page)[24:-4] == fall[24:56]
    page.context.close()
    print("Delayed starts, controls, pause during catch-up and unpaired branch ends passed")


def context_recovery(page):
    extension = page.evaluate("""() => {
        window.loss = document.getElementById("sky").getContext("webgl2").getExtension("WEBGL_lose_context")
        return !!window.loss
    }""")
    if not extension:
        print("WEBGL_lose_context unavailable. Recovery unverified.")
        return
    page.keyboard.press("Home")
    page.keyboard.press("p")
    page.evaluate("loss.loseContext()")
    expect(page.locator("#play")).to_be_disabled()
    expect(page.locator("#notice")).to_contain_text("interrupted")
    prior = page.locator("#tick").inner_text()
    page.evaluate("loss.restoreContext()")
    expect(page.locator("#play")).to_be_enabled()
    capture(page, "restored")
    expect(page.locator("#tick")).to_have_text(prior)
    assert save(page) == win
    page.keyboard.press("End")
    expect(page.locator("#tick")).to_have_text("1286")
    print("WebGL loss paused playback. Restoration kept the selected boundary and saved bytes.")


def mobile(page, width, height):
    q = page.locator
    tap = lambda button: q("#" + button).tap()
    fits(page)
    tap("help")
    expect(q("#manual")).to_be_visible()
    q("#manual").evaluate("el => el.scrollTo(0,el.scrollHeight)")
    tap("done")
    tap("jump")
    fits(page)
    expect(q("#tick")).to_have_text("37")
    expect(q("#verdict")).to_have_text("Jump rejected")
    tap("more")
    fits(page)
    tap("first")
    expect(q("#tick")).to_have_text("33")
    tap("jump")
    expect(q("#verdict")).to_have_text("Jump accepted")
    if width == 390:
        capture(page, "phone")
    tap("below")
    expect(q("#tick")).to_have_text("32")
    assert q("#inspect").evaluate("el => el.scrollHeight<=el.clientHeight || el.scrollTop>0")
    tap("discard")
    expect(q("#tick")).to_have_text("37")
    assert save(page) == fall
    tap("fresh")
    expect(q("#touch")).to_be_visible()
    fits(page)
    tap("sprint")
    expect(q("#sprint")).to_have_attribute("aria-pressed", "true")
    stick = q("#pad").bounding_box()
    leap = q("#leap").bounding_box()
    finger = {"id":1, "x":stick["x"]+stick["width"]*.5, "y":stick["y"]+stick["height"]*.18}
    jump = {"id":2, "x":leap["x"]+leap["width"]*.5, "y":leap["y"]+leap["height"]*.5}
    session = page.context.new_cdp_session(page)
    def touch(event, *points):
        session.send("Input.dispatchTouchEvent", {"type":event, "touchPoints":list(points)})
    touch("touchStart", finger)
    touch("touchStart", finger, jump)
    page.wait_for_timeout(165)
    touch("touchEnd")
    tap("play")
    session.detach()
    controls = save(page)[24:-4]
    assert any(b & 33 == 33 for b in controls), controls
    assert sum(bool(b & 16) for b in controls) == 1, controls
    print(f"{width}x{height} touch, layout, scrolling, trial and discard passed")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True,
                                 args=["--enable-unsafe-swiftshader"])
    errors = []
    for w, h in [(1366, 768), (390, 844), (320, 568), (568, 320), (844, 390)]:
        touch = w < 1000
        context = browser.new_context(viewport={"width":w, "height":h}, offline=True,
                                      has_touch=touch, is_mobile=touch)
        page = context.new_page()
        page.set_default_timeout(12000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: errors.append(request.url[:120])
                if request.url.startswith(("http:", "https:")) else None)
        page.goto(url)
        page.wait_for_selector("#app[data-ready=true]")
        if touch:
            mobile(page, w, h)
        else:
            desktop(page)
            context_recovery(page)
        context.close()
        assert not errors, errors
    delayed_input(browser)
    print(f"Offline Gantry passed on Chrome {browser.version}")
    browser.close()
