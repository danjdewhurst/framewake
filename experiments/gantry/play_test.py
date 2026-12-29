"""Exercise the built HTML over file:// with native GTRY and GSCN recordings."""
from pathlib import Path
from struct import pack
import subprocess
import sys
from tempfile import TemporaryDirectory
from zlib import crc32

from playwright.sync_api import expect, sync_playwright

root = Path(sys.argv[1]).resolve()
fall, win = ((root / name).read_bytes() for name in ("fall.gtry", "win.gtry"))
url = (root / "gantry.html").as_uri()


def save(page, button="#save"):
    with page.expect_download() as pending:
        page.locator(button).click()
    data = pending.value.path().read_bytes()
    assert pending.value.suggested_filename.endswith(".gscn" if data.startswith(b"GSCN") else ".gtry")
    return data


def choose_file(page, button, data, touch=False):
    name = "run.gscn" if data.startswith(b"GSCN") else "run.gtry"
    with page.expect_file_chooser() as chooser:
        if touch:
            page.locator(button).tap()
        else:
            page.locator(button).click()
    chooser.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})


def upload(page, data, wait=True):
    choose_file(page, "#load", data)
    if wait:
        expect(page.locator("#load")).to_be_enabled()


def capture(page, label):
    # Wait until the resized canvas and CSS have both been presented.
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r())))")
    if len(sys.argv) > 2:
        page.screenshot(path=Path(sys.argv[2]) / (label + ".png"))
    if label in ("start", "below", "orbit", "trial", "delivered", "phone", "scene-trial", "restored"):
        page.evaluate("compareOrigins()")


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


def earlier_trial(page, original, touch=False):
    q = page.locator
    key = page.keyboard.press
    tick = expect(q("#tick"))
    tick.to_have_text("37")
    expect(q("#earlier")).to_be_enabled()
    expect(q("#later")).to_be_enabled()
    fits(page)
    if touch:
        q("#earlier").tap()
    else:
        key("q")
    tick.to_have_text("36")
    expect(q("#movedPress")).to_have_text("Press 36 → 35")
    expect(q("#incoming")).to_have_text("Input 35 → Boundary 36")
    expect(q("#verdict")).to_have_text("Jump accepted")
    expect(q("#rule")).to_have_text("3")
    expect(q("#trialResult")).to_have_text("Delivered · 1286")
    expect(q("#timing")).to_be_hidden()
    expect(q("#more")).to_be_disabled()
    expect(q("#less")).to_be_disabled()
    fits(page)
    if not touch:
        for shortcut in ("e", "]", "c", "h"):
            key(shortcut)
            expect(q("#notice")).to_contain_text("Keep or discard")
            tick.to_have_text("36")
        key("j")
        tick.to_have_text("37")
        expect(q("#jumpKey")).to_have_text("No")
        key("f")
        tick.to_have_text("36")
    # Only the two jump bits and checksum may change, including in a scene.
    offset = 28 if original.startswith(b"GSCN") else 24
    payload = bytearray(original[:-4])
    payload[offset+35] ^= 16
    payload[offset+36] ^= 16
    saved = save(page)
    assert saved == checked(payload)
    if touch:
        q("#discard").tap()
    else:
        key("Backspace")
    tick.to_have_text("37")
    expect(q("#movedJump")).to_be_hidden()
    expect(q("#earlier")).to_be_enabled()
    assert save(page) == original
    return saved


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
    page.evaluate("compareOrigins()")
    q("#action").click()
    tick.to_have_text("37")
    expect(q("#verdict")).to_have_text("Jump rejected")
    expect(q("#buffer")).to_have_text("0 → 3")
    capture(page, "rejected")
    # Seeking back to the same press still invalidates a pending click or Space.
    q("#earlier").hover()
    page.mouse.down()
    key("j")
    page.mouse.up()
    expect(q("#notice")).to_contain_text("Selection changed")
    q("#later").focus()
    page.keyboard.down("Space")
    key("j")
    page.keyboard.up("Space")
    expect(q("#keep")).to_be_hidden()
    key("i")
    page.keyboard.down("q")
    key("i")
    page.keyboard.down("q")  # Auto-repeat after opening the inspector.
    page.keyboard.up("q")
    expect(q("#keep")).to_be_hidden()
    earlier_trial(page, fall)
    key("]")
    key("e")
    expect(q("#movedPress")).to_have_text("Press 36 → 37")
    expect(q("#rule")).to_have_text("4")
    key("Backspace")
    assert save(page) == fall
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


def scene_playback(page):
    q = page.locator
    key = page.keyboard.press
    tick = expect(q("#tick"))
    held, delivered, cut, missing, cell = ((root / (name + ".gscn")).read_bytes()
                                         for name in ("held", "linux", "cut", "missing", "empty-cell"))

    def seek(boundary):
        q("#seek").evaluate("(el,t) => { el.value = t; el.dispatchEvent(new Event('input')) }", boundary)
        tick.to_have_text(str(boundary))

    key("g")
    seek(12)
    key("i")
    expect(q("#hold")).to_have_text("Hold deck 1")
    q("#hold").hover()
    page.mouse.down()
    key("ArrowRight")
    tick.to_have_text("13")
    page.mouse.up()
    expect(q("#notice")).to_contain_text("Selection changed")
    assert save(page) == fall
    seek(12)
    q("#hold").focus()
    page.keyboard.down("Space")
    key("ArrowRight")
    page.keyboard.up("Space")
    tick.to_have_text("13")
    expect(q("#keep")).to_be_hidden()
    assert save(page) == fall
    seek(12)
    q("#help").click()
    key("h")
    key("Escape")
    assert save(page) == fall
    key("h")
    expect(q("#heldAt")).to_have_text("Hold at 12")
    expect(q("#heldName")).to_have_text("Deck 1")
    expect(q("#first")).to_contain_text("13")
    expect(q("#branch")).to_be_hidden()
    assert save(page) == held
    key("f")
    tick.to_have_text("13")
    expect(q("#ghost")).to_contain_text("Cyan ghost")
    page.evaluate("compareOrigins()")
    key("h")
    expect(q("#notice")).to_contain_text("Keep or discard")
    key("j")
    tick.to_have_text("37")
    key("]")
    expect(q("#trialResult")).to_have_text("Delivered · 1286")
    expect(q("#heldAt")).to_have_text("Hold at 12")
    expect(q("#first")).to_contain_text("13")
    assert save(page) == delivered
    q("#earlier").click()
    expect(q("#movedPress")).to_have_text("Press 36 → 35")
    expect(q("#heldAt")).to_have_text("Hold at 12")
    expect(q("#first")).to_contain_text("13")
    key("Backspace")
    tick.to_have_text("12")
    expect(q("#heldDeck")).to_be_hidden()
    expect(q("#branch")).to_be_visible()
    assert save(page) == fall
    q("#hold").press("Space")
    expect(q("#keep")).to_be_visible()
    key("k")
    expect(q("#heldDeck")).to_be_hidden()
    assert save(page) == held
    upload(page, held)
    expect(q("#mode")).to_have_text("Scene")
    expect(q("#inspect")).to_be_visible()
    expect(q("#bodies")).to_have_text("23 bodies")
    expect(q("#branch")).to_be_visible()
    expect(q("#branch")).to_be_enabled()
    expect(q("#baseResult")).to_have_text("Fell · 92")
    seek(92)
    expect(q("#branch")).to_be_visible()
    expect(q("#branch")).to_be_disabled()
    key("c")
    expect(q("#keep")).to_be_hidden()
    assert save(page) == held
    seek(12)
    expect(q("#hold")).to_be_hidden()  # An edit already targets this input.
    key("ArrowRight")
    tick.to_have_text("13")
    key("h")
    expect(q("#notice")).to_contain_text("No moving deck")
    expect(q("#support")).to_have_text("Deck 1 → Deck 1")
    q("#jump").click()
    tick.to_have_text("37")
    expect(q("#verdict")).to_have_text("Jump rejected")
    early = earlier_trial(page, held)
    upload(page, early)
    expect(q("#movedJump")).to_be_hidden()
    expect(q("#baseResult")).to_have_text("Delivered · 1286")
    seek(36)
    expect(q("#verdict")).to_have_text("Jump accepted")
    key("e")
    expect(q("#movedPress")).to_have_text("Press 35 → 36")
    assert save(page) == held
    key("k")
    tick.to_have_text("37")
    q("#more").click()
    expect(q("#trialResult")).to_have_text("Delivered · 1286")
    expect(q("#heldDeck")).to_be_hidden()
    expect(q("#verdict")).to_have_text("Jump accepted")
    tick.to_have_text("37")
    page.mouse.move(12, 10)
    capture(page, "scene-trial")
    q("#first").click()
    tick.to_have_text("33")
    seek(92)
    expect(q("#ghost")).to_contain_text("Cyan ghost")
    key("ArrowRight")
    tick.to_have_text("93")
    expect(q("#ghost")).to_contain_text("No ghost")
    key("End")
    tick.to_have_text("1286")
    expect(q("#total")).to_have_text("5 / 5")
    assert save(page) == delivered
    key("Backspace")
    tick.to_have_text("37")
    assert save(page) == held
    key("]")
    expect(q("#keep")).to_be_visible()
    key("k")
    tick.to_have_text("37")
    expect(q("#load")).to_be_enabled()
    saved = save(page)
    assert saved == delivered
    with (root / "browser.gscn").open("xb") as file:
        file.write(saved)
    upload(page, delivered)
    tick.to_have_text("0")
    assert save(page) == delivered

    for data in (missing, cell):
        upload(page, data)
        expect(q("#bodies")).to_have_text("23 bodies")
        key("ArrowRight")
        expect(q("#bodies")).to_have_text("22 bodies")
        page.evaluate("compareOrigins()")
        assert save(page) == data
    upload(page, cut)
    seek(120)
    expect(q("#total")).to_have_text("1 / 5")
    expect(q("#bodies")).to_have_text("23 bodies")
    key("ArrowRight")
    expect(q("#bodies")).to_have_text("22 bodies")
    expect(q("#total")).to_have_text("1 / 5")
    key("[")  # The earlier fall would strand the removal at input 120.
    expect(q("#notice")).to_contain_text("unchanged")
    assert save(page) == cut
    # A valid static spawn with another ID is outside the players' drawing contract.
    offset = 28 + 1286 + 12 + 8
    other = checked(held[:offset] + pack("<I", 100) + held[offset+4:-4])
    for data in (other, held[:-1], held[:-4] + bytes(4), bytes(68801)):
        upload(page, data)
        expect(q("#notice")).to_contain_text("unchanged")
        tick.to_have_text("121")
        assert save(page) == cut
    upload(page, win)
    expect(q("#branch")).to_be_visible()
    expect(q("#bodies")).to_be_hidden()
    assert save(page) == win
    key("g")
    key("j")
    q("#later").press("Space")
    expect(q("#movedPress")).to_have_text("Press 36 → 37")
    moved = save(page)
    key("k")
    expect(q("#movedJump")).to_be_hidden()
    expect(q("#earlier")).to_be_enabled()
    assert save(page) == moved
    key("q")
    expect(q("#movedPress")).to_have_text("Press 37 → 36")
    assert save(page) == fall
    key("Backspace")
    landing = (root / "catch.gscn").read_bytes()
    assert landing[28:28+1286] == fall[24:-4]
    upload(page, landing)
    expect(q("#baseResult")).to_have_text("Delivered · 1286")
    seek(50)
    expect(q("#support")).to_have_text("Air → Deck 2")
    expect(q("#hits")).to_contain_text("+Y · 2")
    page.evaluate("compareOrigins()")
    key("c")
    expect(q("#discard")).to_be_visible()
    key("Backspace")
    tick.to_have_text("50")
    # Same ID and a valid checksum, but widening the spawn is not a translation.
    lower_x = 28 + 1286 + 12 + 28
    assert landing[lower_x:lower_x+4] == pack("<i", 140400)
    upload(page, checked(landing[:lower_x] + pack("<i", 140399) + landing[lower_x+4:-4]))
    expect(q("#notice")).to_contain_text("unchanged")
    tick.to_have_text("50")
    saved = save(page)
    assert saved == landing
    with (root / "browser-catch.gscn").open("xb") as file:
        file.write(saved)
    print("GSCN retry, jump timing, both hosts' saves, landing, ghost, removal and import rollback passed")


def move_deck(page, touch):
    q = page.locator
    key = page.keyboard.press
    tick = expect(q("#tick"))
    editor = expect(q("#deckEditor"))
    landing = (root / "catch.gscn").read_bytes()

    def choose(button):
        target = q("#" + button)
        if touch:
            target.tap()
        else:
            target.click()

    upload(page, fall)
    choose("last")
    tick.to_have_text("32")
    expect(q("#moveDeck")).to_be_in_viewport(ratio=1)
    choose("moveDeck")
    editor.to_be_visible()
    expect(q("#deckAt")).to_have_text("Before input 32")
    assert q("#deckEditor").evaluate("""e => e.scrollWidth <= e.clientWidth &&
        [...e.querySelectorAll('input,select,button')].every(b => {
            const r = b.getBoundingClientRect()
            return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight
        })""")
    assert q("#deckId option").evaluate_all("opts => opts.map(o => +o.value)") == [
        2, 3, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15]
    q("#deckId").select_option("10")
    q("#deckX").fill("4.5")
    choose("tryDeck")
    expect(q("#deckError")).to_contain_text("whole centimetres")
    # Editing a number must not seek the recording, start a branch or load the demo.
    for shortcut in ("ArrowLeft", "Backspace", "c", "g", "r", "h", "j", "p"):
        key(shortcut)
    editor.to_be_visible()
    tick.to_have_text("32")
    if touch:
        choose("cancelDeck")
    else:
        key("Escape")
    editor.to_be_hidden()
    assert save(page) == fall
    if touch:
        choose("moveDeck")
    else:
        key("m")
    expect(q("#deckId")).to_have_value("2")
    q("#deckX").fill("150")
    choose_sign = q('[aria-label="Change X sign"]')
    if touch:
        choose_sign.tap()
    else:
        choose_sign.click()
    expect(q("#deckX")).to_have_value("-150")
    choose("tryDeck")
    expect(q("#shiftedName")).to_have_text("Deck 2 moved at 32")
    expect(q("#moveDeck")).to_be_hidden()
    expect(q("#offsets")).to_have_text("X -150 Y -50 Z 0 cm")
    assert save(page) == landing
    choose("first")
    tick.to_have_text("50")
    expect(q("#support")).to_have_text("Air → Deck 2")
    expect(q("#trialResult")).to_have_text("Delivered · 1286")
    fits(page)
    choose("discard")
    tick.to_have_text("32")
    expect(q("#deckChange")).to_be_hidden()
    assert save(page) == fall
    if touch:
        return
    key("m")
    q("#deckZ").fill("0")
    key("Enter")
    expect(q("#keep")).to_be_visible()
    key("k")
    expect(q("#deckChange")).to_be_hidden()
    assert save(page) == landing
    key("Home")
    key("m")
    q("#deckX").fill("-600")
    q("#deckY").fill("60")
    choose("tryDeck")
    expect(q("#notice")).to_contain_text("Cannot move this deck")
    tick.to_have_text("0")
    assert save(page) == landing


def checked(payload):
    return payload + pack("<I", crc32(payload))


def drive_recording(original, at, controls):
    with TemporaryDirectory() as tmp:
        scene = Path(tmp) / "original"
        scene.write_bytes(original)
        raw = Path(tmp) / "inputs.bin"
        raw.write_bytes(controls)
        return subprocess.check_output([root / "yardcli", "--drive", scene, str(at), raw], timeout=10)


def drive_scene(page, touch):
    q = page.locator
    key = page.keyboard.press
    tick = expect(q("#tick"))
    source = (root / "held.gscn").read_bytes()

    def action(button, shortcut):
        if touch:
            q("#" + button).tap()
        else:
            key(shortcut)

    # Clamp real event timestamps to the same instant in both frame harnesses.
    # Each seek starts a fresh clock, so 50 ms always advances three ticks.
    page.evaluate("() => { performance.now = () => 0 }")
    frame = "step(50)" if touch else "stepTo(50)"
    q("#seek").evaluate("el => { el.value = 11; el.dispatchEvent(new Event('input')) }")
    tick.to_have_text("11")
    action("branch", "c")
    if touch:
        expect(q("#touch")).to_be_visible()
        fits(page)
        q("#sprint").tap()
        q("#leap").tap()
    else:
        page.keyboard.down("w")
        key("Space")
    page.evaluate(frame)
    tick.to_have_text("14")
    if not touch:
        page.keyboard.up("w")
    action("play", "p")
    expect(q("#play")).to_have_attribute("aria-label", "Resume live run")
    action("scan", "i")
    expect(q("#more")).to_be_disabled()
    expect(q("#less")).to_be_disabled()
    expect(q("#branch")).to_be_hidden()
    fits(page)
    key("]")
    expect(q("#notice")).to_contain_text("Keep or discard")
    bits = 32 if touch else 1
    controls = bytes([bits | 16, bits, bits])
    assert save(page) == drive_recording(source, 11, controls)
    action("prev", "ArrowLeft")
    tick.to_have_text("13")
    action("next", "End")
    action("play", "p")
    page.evaluate(frame)
    action("play", "p")
    tick.to_have_text("17")
    assert save(page) == drive_recording(source, 11, controls + bytes(3))
    action("discard", "Backspace")
    tick.to_have_text("11")
    assert save(page) == source

    # Keep just before the scheduled hold. Driving through 12 again must
    # neither apply the abandoned edit nor repeat the queued jump.
    action("branch", "c")
    page.evaluate("step(17)" if touch else "stepTo(17)")
    tick.to_have_text("12")
    action("leap", "Space")
    action("keep", "k")
    expect(q("#mode")).to_have_text("Scene")
    expect(q("#play")).to_have_attribute("aria-label", "Replay")
    expect(q("#branch")).to_be_enabled()
    prefix = drive_recording(source, 11, bytes(1))
    assert save(page) == prefix
    action("branch", "c")
    page.evaluate(frame)
    tick.to_have_text("15")
    assert save(page) == drive_recording(prefix, 12, bytes(3))
    action("discard", "Backspace")


def refused_step(page):
    # Schedule the second hold first. At 100 it raises the held lift
    # into a stationary courier. The original jumps clear at 95.
    source = drive_recording(win, 0, bytes(95) + bytes([16]) + bytes(10))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "course"
        for at in ("100", "90"):
            path.write_bytes(source)
            source = subprocess.check_output([root / "yardcli", "--edit", path, at, "hold", "1"], timeout=10)
    upload(page, source, wait=False)
    page.wait_for_function("() => { stepTo(0); return !document.querySelector('#load').disabled }", polling=25)
    page.locator("#seek").evaluate("e => { e.value = 89; e.dispatchEvent(new Event('input')) }")
    page.keyboard.press("c")
    # Inspect the actual GL output before the compositor clears the
    # buffer. Compare the failed catch-up frame with a fresh redraw.
    assert page.evaluate("""() => {
        const gl = document.querySelector("#sky").getContext("webgl2")
        function pixels() {
            const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight
            const result = new Uint32Array(w*h)
            gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(result.buffer))
            if (gl.getError() || !result.some(x => x !== result[0])) throw Error("Missing frame")
            return result
        }
        stepTo(0)
        const before = pixels()
        stepTo(200)
        const paused = pixels()
        document.querySelector("#boxes").dispatchEvent(new Event("change"))
        stepTo(200)
        const fresh = pixels()
        return fresh.some((x,i) => x !== before[i]) && fresh.every((x,i) => x === paused[i])
    }""")
    expect(page.locator("#tick")).to_have_text("100")
    expect(page.locator("#notice")).to_contain_text("Cannot continue")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Resume live run")
    assert save(page) == drive_recording(source, 89, bytes(11))
    page.keyboard.press("Backspace")
    expect(page.locator("#tick")).to_have_text("89")
    assert save(page) == source


def compare_runs(page, touch):
    q = page.locator
    key = page.keyboard.press
    tick = expect(q("#tick"))
    pair = expect(q("#pair"))
    landing = (root / "catch.gscn").read_bytes()

    def back(original, at):
        if touch:
            q("#discard").tap()
        else:
            key("Backspace")
        pair.to_be_hidden()
        tick.to_have_text(str(at))
        expect(q("#compare")).to_be_enabled()
        assert save(page) == original

    upload(page, fall)
    q("#jump").click()
    tick.to_have_text("37")
    if not touch:
        choose_file(page, "#compare", landing[:-1] + bytes([landing[-1] ^ 1]))
        expect(q("#notice")).to_contain_text("unchanged")
        pair.to_be_hidden()
        tick.to_have_text("37")
        assert save(page) == fall

    choose_file(page, "#compare", landing, touch)
    pair.to_be_visible()
    expect(q("#discard")).to_have_text("Back to A")
    expect(q("#keep")).to_be_hidden()
    expect(q("#shared")).to_have_text("Boundaries 0–91")
    expect(q("#extra")).to_have_text("B only · 92–1286")
    expect(q("#unused")).to_have_text("Unused inputs · A 1195 / B 0")
    expect(q("#pairGhost")).to_contain_text("Cyan ghost")
    for button in ("#less", "#more", "#branch"):
        assert not q(button).is_visible() or q(button).is_disabled()
    expect(q("#diffInput")).to_contain_text("Matched")
    for group, details in [
        ("Collider", ("Collider 2", "33", "bounds.lo.x", "194400 → 140400")),
        ("Courier", ("50", "bounds.lo.y", "-29340 → -28800")),
        ("Trace", ("50", "motion.bounds.lo.y", "-29340 → -28800")),
    ]:
        for detail in details:
            expect(q("#pair button#diff" + group)).to_contain_text(detail)
    fits(page)
    for group, at in (("Collider", "33"), ("Courier", "50"), ("Trace", "50")):
        if touch:
            q("#diff" + group).tap()
        else:
            q("#diff" + group).click()
        tick.to_have_text(at)
        key("Home")
        tick.to_have_text("0")
    if not touch:
        for shortcut, at in (("4", "33"), ("3", "50"), ("4", "33"), ("2", "50"),
                             ("4", "33"), ("f", "50")):
            key(shortcut)
            tick.to_have_text(at)
        for shortcut in ("k", "]", "[", "c", "r", "g", "m", "h", "q", "e"):
            key(shortcut)
            pair.to_be_visible()
            tick.to_have_text("50")
    key("End")
    tick.to_have_text("1286")
    expect(q("#pairGhost")).to_contain_text("No ghost")
    fits(page)
    assert save(page, "#saveSource") == fall
    assert save(page) == landing
    back(fall, 37)
    # A drag started on the longer timeline must not seek the restored source.
    choose_file(page, "#compare", landing, touch)
    pair.to_be_visible()
    bar = q("#seek").bounding_box()
    y = bar["y"] + bar["height"] / 2
    x = bar["x"] + bar["width"] * .25
    moved = bar["x"] + bar["width"] * .75
    if touch:
        session = page.context.new_cdp_session(page)
        def drag(kind, point):
            session.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": point})
        drag("touchStart", [{"x": x, "y": y}])
        drag("touchMove", [{"x": x+20, "y": y}])
    else:
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x+20, y)
    assert int(q("#tick").text_content()) > 91
    key("Backspace")
    tick.to_have_text("37")
    if touch:
        drag("touchMove", [{"x": moved, "y": y}])
        drag("touchEnd", [])
        session.detach()
    else:
        page.mouse.move(moved, y)
        page.mouse.up()
    tick.to_have_text("37")
    expect(q("#seek")).to_be_enabled()
    assert save(page) == fall
    # A new gesture still operates on the restored recording.
    bar = q("#seek").bounding_box()
    if touch:
        page.touchscreen.tap(bar["x"] + bar["width"] * .8, bar["y"] + bar["height"] / 2)
    else:
        page.mouse.click(bar["x"] + bar["width"] * .8, bar["y"] + bar["height"] / 2)
    assert 65 <= int(q("#tick").text_content()) <= 85
    key("j")
    tick.to_have_text("37")
    if touch:
        return

    upload(page, landing)
    key("End")
    tick.to_have_text("1286")
    early = (root / "early.gtry").read_bytes()
    choose_file(page, "#compare", early)
    pair.to_be_visible()
    # The visible run has no rejected jump. Its partner's markers stay in A.
    expect(q("#jump")).to_be_hidden()
    expect(q("#last")).to_be_hidden()
    key("j")
    tick.to_have_text("1286")
    expect(q("#diffInput")).to_contain_text("35")
    expect(q("#diffInput")).to_contain_text("1 → 17")
    q("#diffInput").click()
    tick.to_have_text("36")
    key("Home")
    tick.to_have_text("0")
    key("1")
    tick.to_have_text("36")
    assert save(page, "#saveSource") == landing
    assert save(page) == early
    back(landing, 1286)
    upload(page, early)
    choose_file(page, "#compare", fall)
    pair.to_be_visible()
    key("l")
    tick.to_have_text("32")
    key("j")
    tick.to_have_text("37")
    expect(q("#verdict")).to_have_text("Jump rejected")
    back(early, 0)
    upload(page, landing)
    key("End")
    choose_file(page, "#compare", landing)
    pair.to_be_visible()
    for group in ("Input", "Courier", "Trace", "Collider"):
        expect(q("#diff" + group)).to_contain_text("Matched")
    back(landing, 1286)

    empty = checked(fall[:16] + pack("<I", 0) + fall[20:24])
    choose_file(page, "#compare", empty)
    pair.to_be_visible()
    tick.to_have_text("0")
    expect(q("#shared")).to_have_text("Boundary 0 only")
    expect(q("#extra")).to_have_text("A only · 1–1286")
    expect(q("#diffInput")).to_contain_text("No steps")
    expect(q("#diffTrace")).to_contain_text("No steps")
    expect(q("#first")).to_be_hidden()
    assert save(page) == empty
    back(landing, 1286)

    # Left and right together cancel. The input differs but the motion does not.
    one = fall[:16] + pack("<I", 1) + fall[20:24]
    idle = checked(one + bytes([0]))
    upload(page, idle)
    choose_file(page, "#compare", checked(one + bytes([12])))
    pair.to_be_visible()
    expect(q("#diffInput")).to_contain_text("0 → 12")
    expect(q("#extra")).to_be_hidden()
    expect(q("#unused")).to_be_hidden()
    for group in ("Courier", "Trace", "Collider"):
        expect(q("#diff" + group)).to_contain_text("Matched")
    key("1")
    tick.to_have_text("1")
    back(idle, 0)


def scene_progress(browser):
    # Drive the actual frame callback by hand so slow machines can still
    # cancel on a particular update. A stationary courier outlives 36,000 ticks.
    held = (root / "held.gscn").read_bytes()
    long_run = checked(held[:16] + pack("<I", 36000) + held[20:28] + bytes(36000) + held[28+1286:-4])
    page = browser.new_page(offline=True, has_touch=True, viewport={"width":390, "height":844})
    page.add_init_script("""
        let next
        window.requestAnimationFrame = callback => { next = callback; return 1 }
        window.step = (delay=0) => {
            const frame = next
            next = null
            frame(performance.now()+delay)
        }
        const instantiate = WebAssembly.instantiate
        WebAssembly.instantiate = async (...args) => {
            const built = await instantiate(...args)
            const api = built.instance.exports
            if (!api.yard_prepare) return built
            const exports = {...api}
            for (const name of ["yard_prepare","yard_hold","yard_shift_deck","yard_retry","yard_pump","yard_cancel"]) {
                exports[name] = (...args) => {
                    const result = api[name](...args)
                    if (window.faults?.[0] === name) throw Error(faults.shift())
                    return result
                }
            }
            return {instance:{exports}}
        }
    """)
    page.goto(url)
    page.wait_for_selector("#app[data-ready=true]")
    q = page.locator
    q("#jump").tap()
    choose_file(page, "#compare", long_run, touch=True)
    page.wait_for_function("() => { step(); return document.querySelector('#progress').open }", polling=25)
    expect(q("#job")).to_have_text("Comparing recordings")
    page.evaluate("() => { for (let i=3;i<74;i++) step() }")
    expect(q("#replayed")).to_have_text("35520 controls replayed")
    q("#cancelLoad").tap()
    expect(q("#progress")).to_be_hidden()
    expect(q("#pair")).to_be_hidden()
    expect(q("#compare")).to_be_enabled()
    expect(q("#tick")).to_have_text("37")
    assert save(page) == fall
    for cancel in ("Escape", "button", None):
        upload(page, long_run, wait=False)
        page.wait_for_function("() => { step(); return document.querySelector('#progress').open }", polling=25)
        expect(q("#replayed")).to_have_text("1440 controls replayed")
        if cancel == "Escape" and len(sys.argv) > 2:
            page.screenshot(path=Path(sys.argv[2]) / "progress.png")
        page.keyboard.press("r")
        page.keyboard.press("ArrowRight")
        expect(q("#tick")).to_have_text("37")
        if cancel == "button":
            q("#cancelLoad").tap()
        elif cancel:
            page.keyboard.press(cancel)
        else:
            page.evaluate("() => { for (let i=3;i<75;i++) step() }")
        expect(q("#progress")).to_be_hidden()
        expect(q("#load")).to_be_enabled()
        expect(q("#tick")).to_have_text("37" if cancel else "0")
        assert save(page) == (fall if cancel else long_run)
    page.keyboard.press("End")
    expect(q("#tick")).to_have_text("36000")
    expect(q("#branch")).to_be_visible()
    expect(q("#branch")).to_be_disabled()
    page.keyboard.press("Home")
    q("#play").tap()
    page.keyboard.press("h")
    expect(q("#notice")).to_contain_text("Pause to hold")
    q("#play").tap()
    q("#hold").tap()
    page.evaluate("() => { step(); step(); step() }")
    expect(q("#job")).to_have_text("Holding deck")
    expect(q("#replayed")).to_have_text("1440 controls replayed")
    page.keyboard.press("h")
    q("#cancelLoad").tap()
    expect(q("#heldDeck")).to_be_hidden()
    expect(q("#hold")).to_be_visible()
    assert save(page) == long_run
    q("#moveDeck").tap()
    q("#tryDeck").tap()
    page.evaluate("() => { step(); step(); step() }")
    expect(q("#job")).to_have_text("Moving deck")
    page.keyboard.press("Escape")
    expect(q("#deckChange")).to_be_hidden()
    assert save(page) == long_run
    # A touch on the new selection must not rearm an old mouse click.
    session = page.context.new_cdp_session(page)
    q("#hold").hover()
    page.mouse.down()
    page.keyboard.press("ArrowRight")
    box = q("#hold").bounding_box()
    finger = {"id":1, "x":box["x"]+box["width"]/2, "y":box["y"]+box["height"]/2}
    session.send("Input.dispatchTouchEvent", {"type":"touchStart", "touchPoints":[finger]})
    page.mouse.up()
    session.send("Input.dispatchTouchEvent", {"type":"touchCancel", "touchPoints":[]})
    session.detach()
    expect(q("#notice")).to_contain_text("Selection changed")
    expect(q("#tick")).to_have_text("1")
    assert save(page) == long_run
    page.keyboard.press("Home")
    q("#more").tap()
    page.evaluate("() => { step(); step(); step() }")
    expect(q("#job")).to_have_text("Trying a new rule")
    q("#cancelLoad").tap()
    assert save(page) == long_run
    # Cancelling a file read invalidates its ticket. Let that read finish
    # while a new candidate is pending and check that it cannot publish.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = async function() {
            File.prototype.arrayBuffer = read
            const result = await read.call(this)
            await new Promise(resolve => window.release = resolve)
            return result
        }
    }""")
    upload(page, win, wait=False)
    expect(q("#replayed")).to_have_text("Reading file…")
    page.wait_for_function("typeof window.release === 'function'", polling=25)
    q("#cancelLoad").tap()
    q("#more").tap()
    page.evaluate("() => release()")
    page.evaluate("() => { step(); step(); step() }")
    expect(q("#replayed")).to_have_text("1440 controls replayed")
    q("#cancelLoad").tap()
    assert save(page) == long_run
    # Interrupt a real candidate after setup, then after one update.
    # Cancelling the last attempt also throws after it drops the candidate.
    for fault in ("yard_prepare", "yard_hold", "yard_shift_deck", "yard_retry", "yard_pump"):
        page.evaluate("method => window.faults = method === 'yard_pump' ? [method,'yard_cancel'] : [method]", fault)
        if fault == "yard_prepare":
            upload(page, held)
        elif fault == "yard_hold":
            q("#hold").tap()
        elif fault == "yard_shift_deck":
            q("#moveDeck").tap()
            q("#tryDeck").tap()
        else:
            q("#more").tap()
        if fault == "yard_pump":
            page.evaluate("step()")
        assert page.evaluate("faults.length") == 0
        expect(q("#tick")).to_have_text("0")
        assert not q("#app").evaluate("el => el.inert")
        assert save(page) == long_run
    q("#play").tap()
    page.evaluate("step(100)")
    assert int(q("#tick").inner_text()) > 0
    assert save(page) == long_run
    upload(page, held, wait=False)
    page.wait_for_function("() => { step(); return !document.querySelector('#load').disabled }", polling=25)
    q("#jump").tap()
    q("#earlier").tap()
    assert q("#app").evaluate("el => el.inert")
    page.evaluate("step()")
    page.keyboard.press("Escape")
    expect(q("#tick")).to_have_text("37")
    expect(q("#earlier")).to_be_enabled()
    assert save(page) == held
    drive_scene(page, touch=True)
    page.context.close()
    print("Scene progress, cancel by keyboard and touch, full import and retry rollback passed")


def scene_touch(page):
    q = page.locator
    q("#demo").tap()
    upload(page, b"GSCN")
    expect(q("#notice")).to_contain_text("unchanged")
    assert q("#action").evaluate("""button => {
        const r = button.getBoundingClientRect()
        return document.elementFromPoint(r.x + r.width/2, r.y + r.height/2) === button
    }""")
    held = (root / "held.gscn").read_bytes()
    q("#seek").evaluate("el => { el.value = 12; el.dispatchEvent(new Event('input')) }")
    q("#scan").tap()
    fits(page)
    expect(q("#hold")).to_be_in_viewport(ratio=1)
    q("#hold").tap()
    expect(q("#heldAt")).to_have_text("Hold at 12")
    fits(page)
    q("#first").tap()
    expect(q("#tick")).to_have_text("13")
    assert save(page) == held
    q("#discard").tap()
    expect(q("#tick")).to_have_text("12")
    assert save(page) == fall
    upload(page, held)
    fits(page)
    assert q("#bodies").bounding_box()["x"] + q("#bodies").bounding_box()["width"] < q("#reset").bounding_box()["x"]
    q("#jump").tap()
    earlier_trial(page, held, touch=True)
    q("#more").tap()
    expect(q("#keep")).to_be_visible()
    fits(page)
    q("#below").tap()
    expect(q("#tick")).to_have_text("32")
    q("#discard").tap()
    expect(q("#tick")).to_have_text("37")
    assert save(page) == held


def drive_landing(page):
    source = (root / "catch.gscn").read_bytes()
    q = page.locator
    upload(page, source, wait=False)
    page.wait_for_function("() => { stepTo(9800); return !document.querySelector('#load').disabled }", polling=25)
    q("#seek").evaluate("e => { e.value = 32; e.dispatchEvent(new Event('input')) }")
    # Hold W across the edit and press Space at input 36. The last
    # two frames split the catch-up work without losing any steps.
    page.evaluate("""() => {
        keyAt("KeyC",9800)
        keyAt("KeyW",9800)
        stepTo(9867)
        keyAt("Space",9867)
        keyAt("Space",9872,false)
        stepTo(9970)
        stepTo(10100)
        stepTo(10100)
        keyAt("KeyW",10100,false)
        keyAt("KeyP",10100)
        keyAt("KeyI",10100)
    }""")
    expect(q("#tick")).to_have_text("50")
    expect(q("#support")).to_have_text("Air → Deck 2")
    assert save(page) == drive_recording(source, 32, source[28+32:28+50])
    page.keyboard.press("Backspace")
    expect(q("#tick")).to_have_text("32")
    assert save(page) == source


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
        stepTo(7400)
    }""")
    expect(page.locator("#tick")).to_have_text("12")
    # The second run can play and seek without consuming the first run's
    # unpaid ticks or queued jump. Resume at the original live tail.
    choose_file(page, "#compare", win)
    page.wait_for_function("() => { stepTo(7400); return !document.querySelector('#pair').hidden }", polling=25)
    page.evaluate("""() => {
        keyAt("KeyP",7400)
        stepTo(7500)
        keyAt("End",7500)
        keyAt("Backspace",7500)
    }""")
    expect(page.locator("#tick")).to_have_text("12")
    # A second rule change must retain the first source clock, even
    # after seeking the trial. A manual branch gets its own jump queue.
    page.evaluate("""() => {
        keyAt("BracketRight",7500)
        keyAt("Home",7500)
        keyAt("BracketRight",7500)
    }""")
    expect(page.locator("#tick")).to_have_text("0")
    expect(page.locator("#rule")).to_have_text("5")
    expect(page.locator("#discard")).to_be_visible()
    page.evaluate("""() => {
        keyAt("Backspace",7500)
        keyAt("KeyC",7400)
        keyAt("Space",7401)
        stepTo(7500)
        keyAt("KeyP",7500)
    }""")
    assert list(save(page)[24:-4]) == [0]*12+[16]+[0]*5
    page.evaluate("keyAt('Backspace',7500)")
    expect(page.locator("#tick")).to_have_text("12")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Resume live run")
    page.evaluate("""() => {
        keyAt("KeyP",7500)
        stepTo(7500)
        stepTo(7500)
        keyAt("KeyP",7500)
    }""")
    expect(page.locator("#tick")).to_have_text("30")
    assert list(save(page)[24:-4]) == [0]*15+[17]+[1]*5+[0]*9
    # Pause and the edit keys arrive at 7500, but only 15 ticks had
    # elapsed at the event time. Keep must preserve the branch's press,
    # never the jump queued at the empty source's first boundary.
    for action in ("KeyP", "KeyK", "KeyC", "BracketRight"):
        page.evaluate("""action => {
            keyAt("KeyR",7000)
            if (action==="KeyK") {
                keyAt("Space",7000)
                keyAt("KeyP",7000)
                keyAt("KeyC",7000)
            }
            stepTo(7500)
            keyAt("KeyW",7200)
            keyAt("Space",7210)
            keyAt(action,7250)
        }""", action)
        if action in ("KeyC", "BracketRight"):
            expect(page.locator("#discard")).to_be_visible()
            page.evaluate("keyAt('Backspace',7500)")
        expect(page.locator("#tick")).to_have_text("12")
        expect(page.locator("#mode")).to_have_text("Live")
        page.evaluate("""() => {
            keyAt("KeyP",7500)
            stepTo(7500)
            stepTo(7500)
            keyAt("KeyP",7500)
        }""")
        result = save(page)
        if action == "KeyP":
            assert list(result[24:-4]) == [0]*12+[17, 1, 1]
            paused = result
        else:
            assert result == paused, (action, list(result[24:-4]))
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
    page.keyboard.press("Backspace")
    # Record the miss ourselves. Inspect both a completed fall and the
    # earlier history of a run that can still resume at its live tail.
    for start, duration, end in [(7500, 1600, 91), (9100, 700, 42)]:
        page.evaluate("""([start, duration, paused]) => {
            keyAt("KeyR",start)
            keyAt("KeyW",start)
            stepTo(start+600)
            keyAt("Space",start+600)
            for (let n=0;n<8;n++) stepTo(start+duration)
            if (paused) keyAt("KeyP",start+duration)
        }""", [start, duration, end == 42])
        expect(page.locator("#tick")).to_have_text(str(end))
        expect(page.locator("#mode")).to_have_text("Original" if end == 91 else "Live")
        entered = save(page)
        assert entered[24:-4] == fall[24:24+end]
        page.keyboard.press("j")
        expect(page.locator("#tick")).to_have_text("37")
        expect(page.locator("#earlier")).to_be_visible()
        page.keyboard.press("q")
        expect(page.locator("#tick")).to_have_text("36")
        expect(page.locator("#movedPress")).to_have_text("Press 36 → 35")
        page.keyboard.press("Backspace")
        expect(page.locator("#tick")).to_have_text("37")
        assert save(page) == entered
        page.keyboard.press("End")
        action = "Replay" if end == 91 else "Resume live run"
        expect(page.locator("#play")).to_have_attribute("aria-label", action)
    drive_landing(page)
    upload(page, (root / "held.gscn").read_bytes(), wait=False)
    page.wait_for_function("() => { stepTo(10100); return !document.querySelector('#load').disabled }", polling=25)
    drive_scene(page, touch=False)
    refused_step(page)
    page.context.close()
    print("Delayed input, catch-up, unpaired branches and timing edits on new recordings passed")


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
    earlier_trial(page, fall, touch=True)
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
        page.add_init_script(path=Path(__file__).with_name("origin.js"))
        page.set_default_timeout(12000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: errors.append(request.url[:120])
                if request.url.startswith(("http:", "https:")) else None)
        page.goto(url)
        page.wait_for_selector("#app[data-ready=true]")
        if touch:
            mobile(page, w, h)
            scene_touch(page)
        else:
            desktop(page)
            context_recovery(page)
            scene_playback(page)
        move_deck(page, touch)
        if w in (1366, 390, 320):
            compare_runs(page, touch)
        context.close()
        assert not errors, errors
    delayed_input(browser)
    scene_progress(browser)
    print(f"Offline Gantry passed on Chrome {browser.version}")
    browser.close()
