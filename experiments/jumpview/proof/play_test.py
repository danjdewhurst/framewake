"""Exercise the offline jump inspector with actual Blood recordings."""
from pathlib import Path
import struct
import sys
from zlib import crc32

from playwright.sync_api import expect, sync_playwright

root = Path(sys.argv[1]).resolve(strict=True)
captures = Path(sys.argv[2]) if len(sys.argv) == 3 else None


def exercise(page):
    find = page.locator
    key = page.keyboard.press
    seek = find("#seek")
    a, b = find("#original"), find("#revision")
    left, right = a.locator("canvas"), b.locator("canvas")
    main = find("main")
    label = b.locator("select")

    def at(boundary):
        expect(main).to_have_attribute("data-boundary", str(boundary))
        expect(seek).to_have_value(str(boundary))

    def record(pane, name, filename=None):
        with page.expect_download() as file:
            pane.locator(".download").click()
        assert file.value.suggested_filename == (filename or pane.get_attribute("id")) + ".gscn"
        assert file.value.path().read_bytes() == (root/f"{name}.gscn").read_bytes()

    def open_file(name, original=False):
        with page.expect_file_chooser() as picker:
            find("#open" if original else "#replace").click()
        picker.value.set_files(root/name)

    def capture(name):
        if captures:
            page.mouse.move(1, 1)
            page.evaluate("document.fonts.ready")
            page.screenshot(path=captures/f"{name}.png", full_page=True)

    at(59)
    expect(find("#coverage")).to_have_text("Compared 0–98 · 82 unpaired")
    expect(find("#finding")).to_contain_text("1,200 of 2,700")
    assert a.locator(".metrics strong").all_text_contents() == ["2,700","2,700","Air","None"]
    assert b.locator(".metrics strong").all_text_contents() == ["2,700","1,200","Air","+X · 90"]
    assert label.input_value() == "trial"
    capture("scene")
    base = left.screenshot()
    raised = right.screenshot()
    assert base != raised
    find("#trace").click()
    expect(find("#title")).to_have_text("Boundary 59")
    expect(find("#changes")).to_contain_text("box 1, courier 59, trace 59, contact 59, limit 59")
    expect(find("#details tbody")).to_contain_text("1200 / -3420 / 0")
    key("ArrowLeft")
    key("Escape")
    at(59)
    record(a,"original")
    record(b,"trial")
    find("#box").click()
    at(1)
    key("Home")
    at(0)
    expect(a.locator(".metrics strong").first).to_have_text("—")
    spawn = left.screenshot()
    key("c")
    assert left.screenshot() != spawn
    find("[data-mode='0']").click()
    key("f")
    at(59)
    key("ArrowRight")
    at(60)
    expect(a.locator(".metrics strong").nth(2)).to_have_text("90")
    expect(b.locator(".metrics strong").nth(2)).to_have_text("Air")
    find("#fell").click()
    at(98)
    expect(find("#finding")).to_contain_text("B fell")
    expect(right).to_be_visible()
    find("#next").click()
    at(99)
    expect(right).to_be_hidden()
    expect(left).to_be_visible()
    expect(b.locator(".absent")).to_contain_text("No observation")
    assert b.locator(".metrics strong").all_text_contents() == ["—"]*4
    find("#trace").click()
    assert all(v == "—" for v in find("#details tbody td:last-child").all_text_contents())
    key("Escape")
    key("End")
    at(180)
    find("#play").click()
    expect(main).not_to_have_attribute("data-boundary","180")
    find("#play").click()
    expect(find("#play")).to_have_attribute("aria-label","Play")
    find("#first").click()
    at(59)

    # A mesh-only replacement changes the image, but no simulated data.
    key("2")
    expect(label).to_have_value("visual")
    expect(find("#coverage")).to_have_text("Compared 0–180 · 0 unpaired")
    expect(find("#first")).to_be_hidden()
    expect(find("#fell")).to_be_hidden()
    record(b,"original")
    key("Home")
    key("ArrowRight")
    at(1)
    key("w")
    arrow = right.screenshot()
    assert left.screenshot() != arrow
    key("3")
    expect(find("#first")).to_be_visible()
    # With matching poses and art the raised box must be invisible in Scene.
    assert right.screenshot() == arrow
    key("r")
    key("f")
    at(59)
    key("c")
    assert left.screenshot() != base
    key("c")
    assert right.screenshot() != raised
    key("c")
    expect(find("[data-mode='5']")).to_have_attribute("aria-pressed","true")
    capture("side")
    assert left.screenshot() != right.screenshot()
    key("c")
    assert left.screenshot() == base and right.screenshot() == raised

    # Both cameras must move, and reset must reproduce the initial pixels.
    box = right.bounding_box()
    x, y = box["x"]+80, box["y"]+80
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x+62,y+28,steps=5)
    page.mouse.up()
    assert left.screenshot() != base and right.screenshot() != raised
    page.mouse.wheel(0,-100)
    expect(find("#reset")).not_to_have_text("112%")
    old = right.screenshot()
    open_file("beacon.pack")
    expect(find("#notice")).to_contain_text("unchanged")
    assert right.screenshot() == old
    at(59)
    record(a,"original")
    record(b,"trial")
    key("r")
    key("Escape")
    expect(right).to_be_hidden()
    expect(find("#coverage")).to_have_text("Original 0–180")
    record(a,"original")

    def delay_trial(study=False):
        page.evaluate("""() => {
            delete document.body.dataset.reading
            const read = File.prototype.arrayBuffer
            File.prototype.arrayBuffer = function() {
                File.prototype.arrayBuffer = read
                document.body.dataset.reading = "yes"
                return new Promise(resolve => window.finish = () => resolve(read.call(this)))
            }
        }""")
        if study:
            with page.expect_file_chooser() as picker:
                find("#open-study").click()
            picker.value.set_files(root/"cli-3.fjmp")
        else:
            open_file("trial.pack")
        expect(find("body")).to_have_attribute("data-reading","yes")

    # A late file read must not supersede an explicit selection.
    delay_trial()
    key("2")
    page.evaluate("window.finish()")
    record(b,"visual")
    expect(label).to_have_value("visual")
    # A trace opened mid-import cannot describe the new comparison.
    delay_trial()
    find("#trace").click()
    expect(find("#details")).to_be_visible()
    page.evaluate("window.finish()")
    expect(b.locator(".filename")).to_have_text("trial.pack")
    expect(find("#details")).to_be_hidden()
    expect(find("#coverage")).to_have_text("Compared 0–98 · 82 unpaired")
    open_file("trial.pack", original=True)
    expect(a.locator(".filename")).to_have_text("trial.pack")
    expect(right).to_be_hidden()
    expect(seek).to_have_attribute("max","98")
    record(a,"trial")
    label.select_option(label="Base sample")
    expect(b.locator(".filename")).to_have_text("original.pack")
    expect(find("#coverage")).to_have_text("Compared 0–98 · 82 unpaired")
    record(b,"original")
    key("End")
    at(180)
    expect(left).to_be_hidden()
    expect(right).to_be_visible()
    key("f")
    at(59)
    # Fail the second upload of a two-pack restore. Both previous runs
    # and both textures must survive. The dialog must still work afterwards.
    def fail_upload(index=2):
        page.evaluate("""index => {
            const proto = WebGL2RenderingContext.prototype
            const make = proto.createTexture
            let count = 0
            proto.createTexture = function() {
                if (++count !== index) return make.call(this)
                proto.createTexture = make
                return null
            }
        }""",index)
    fail_upload()
    old_left, old_right = left.screenshot(), right.screenshot()
    find("#help").click()
    find("#samples").click()
    expect(find("#notice")).to_contain_text("unchanged")
    assert left.screenshot() == old_left and right.screenshot() == old_right
    record(a,"trial")
    record(b,"original")
    find("#help").click()
    find("summary").click()
    assert find("pre").text_content() == (root/"NOTICES.txt").read_text()
    find("#samples").click()
    at(59)
    expect(find("#notice")).to_be_hidden()
    assert left.screenshot() == base and right.screenshot() == raised

    # Recover a WebGL context without replacing either recorded jump.
    def recover(canvas):
        canvas.evaluate("""canvas => {
            window.loss = canvas.getContext('webgl2').getExtension('WEBGL_lose_context')
            window.loss.loseContext()
        }""")
        expect(find("#notice")).to_contain_text("Graphics paused")
        page.evaluate("window.loss.restoreContext()")
        expect(find("#notice")).to_be_hidden()
    recover(right)
    assert left.screenshot() == base and right.screenshot() == raised
    record(b,"trial")

    # Drop a single real pack. A second invalid drop cannot clear it.
    def drop(data, name="parcel.pack"):
        b.evaluate("""(pane, [bytes,name]) => {
            const transfer = new DataTransfer()
            transfer.items.add(new File([new Uint8Array(bytes)], name))
            pane.dispatchEvent(new DragEvent('drop',{bubbles:true,dataTransfer:transfer}))
        }""",[list(data),name])
    drop((root/"original.pack").read_bytes())
    expect(b.locator(".filename")).to_have_text("parcel.pack")
    expect(find("#first")).to_be_hidden()
    drop(b"invalid")
    expect(find("#notice")).to_contain_text("unchanged")
    record(b,"original")
    key("3")
    at(59)
    expect(find("#notice")).to_be_hidden()

    # Changing the press must preserve both decks, including after an
    # upload failure, an old file read and a reset of either context.
    later = find("#later")
    fail_upload()
    key("j")
    expect(find("#notice")).to_contain_text("unchanged")
    expect(later).to_have_attribute("aria-pressed","false")
    assert left.screenshot() == base and right.screenshot() == raised
    delay_trial()
    later.click()
    page.evaluate("window.finish()")
    expect(find("#finding")).to_contain_text("landed on top")
    expect(find("#coverage")).to_have_text("Compared 0–98 · 82 unpaired")
    at(59)
    expect(find("#open")).to_be_disabled()
    expect(find("#replace")).to_be_disabled()
    expect(label).to_be_hidden()
    expect(a.locator(".outcome")).to_have_text("Fell at 98")
    expect(b.locator(".outcome")).to_have_text("End 180")
    expect(find("#box")).to_be_hidden()
    expect(find("#first")).to_have_text("First block 1")
    assert a.locator(".metrics strong").all_text_contents() == ["2,700","1,200","Air","+X · 90"]
    assert b.locator(".metrics strong").all_text_contents() == ["2,700","2,700","90","−Y · 90"]
    capture("later")
    old_left, old_right = left.screenshot(), right.screenshot()
    fail_upload()
    key("Escape")
    expect(find("#notice")).to_contain_text("unchanged")
    expect(later).to_have_attribute("aria-pressed","true")
    recover(left)
    recover(right)
    assert left.screenshot() == old_left and right.screenshot() == old_right
    drop((root/"original.pack").read_bytes())
    expect(find("#notice")).to_contain_text("Undo the delay")
    key("2")
    record(a,"trial","before")
    record(b,"later","later")
    key("f")
    at(1)
    expect(find("#finding")).to_contain_text("A pressed jump")
    find("#trace").click()
    expect(find("#changes")).to_contain_text("box —, courier 1, trace 1, contact 1, limit 1")
    assert find("#details thead th").all_text_contents() == ["Field","Press on input 0","Press on input 1"]
    assert find("#details tbody tr").first.locator("td").all_text_contents() == ["0 · mask 17","0 · mask 1"]
    key("Escape")
    key("ArrowRight")
    at(2)
    expect(find("#finding")).to_contain_text("B pressed jump")
    find("#return").click()
    at(59)
    find("#fell").click()
    at(98)
    expect(find("#finding")).to_contain_text("A fell")
    key("ArrowRight")
    at(99)
    expect(left).to_be_hidden()
    expect(right).to_be_visible()
    expect(find("#finding")).to_contain_text("Only one run")
    key("End")
    at(180)
    assert a.locator(".metrics strong").all_text_contents() == ["—"]*4
    expect(b.locator(".metrics strong").nth(2)).to_have_text("90")
    find("#trace").click()
    assert all(v == "—" for v in find("#details tbody td:first-of-type").all_text_contents())
    key("Escape")
    key("Escape")
    at(59)
    expect(label).to_have_value("trial")
    assert left.screenshot() == base and right.screenshot() == raised
    record(a,"original")
    record(b,"trial")

    # Move the box another 75 cm up. Both jumps fail, one tick apart.
    # The old selection lies past both falls and must survive undo.
    taller = bytearray((root/"trial.pack").read_bytes())
    for word in (4,7):
        y, = struct.unpack_from("<i",taller,word*4)
        struct.pack_into("<i",taller,word*4,y+27000)
    drop(taller)
    expect(b.locator(".filename")).to_have_text("parcel.pack")
    key("End")
    at(180)
    key("j")
    at(99)
    expect(find("#coverage")).to_have_text("Compared 0–98 · 1 unpaired")
    expect(find("#finding")).to_contain_text("B fell here")
    expect(find("#return")).to_be_hidden()
    expect(a.locator(".outcome")).to_have_text("Fell at 98")
    expect(b.locator(".outcome")).to_have_text("Fell at 99")

    def save_study(shortcut=False):
        with page.expect_download() as file:
            if shortcut:
                key("s")
            else:
                find("#save-study").click()
        assert file.value.suggested_filename == "jump.fjmp"
        return file.value.path().read_bytes()

    custom = save_study()
    assert struct.unpack_from("<3I", custom, 8) == (3,99,180)
    key("j")
    at(180)
    expect(b.locator(".filename")).to_have_text("parcel.pack")
    key("3")
    key("f")
    at(59)

    assert save_study() == (root/"cli-2.fjmp").read_bytes()
    # Keep both poses and the collision box identical. Only the uploaded
    # deck texels differ, so either pane exposing a partial swap is visible.
    vivid = bytearray((root/"trial.pack").read_bytes())
    vivid[11*4:1035*4] = struct.pack("<I",0xff00ff)*1024
    drop(vivid)
    expect(b.locator(".filename")).to_have_text("parcel.pack")
    key("j")
    tinted = save_study()
    coloured = left.screenshot(), right.screenshot()
    key("j")
    key("3")
    key("j")
    at(59)
    live = left.screenshot(), right.screenshot()
    assert all(x != y for x,y in zip(coloured,live))
    fail_upload(3)
    drop(tinted,"texture.fjmp")
    expect(find("#notice")).to_contain_text("Cannot allocate")
    assert (left.screenshot(),right.screenshot()) == live
    assert save_study() == (root/"cli-3.fjmp").read_bytes()
    key("j")
    at(59)
    assert left.screenshot() == base and right.screenshot() == raised
    # Reopen a custom deck after losing every live handle. The previous
    # comparison's cursor can lie beyond both currently visible runs.
    # Arm file chooser interception across reload. On a fast local page Chrome
    # can receive the shortcut before a new subscription has reached the tab.
    with page.expect_file_chooser() as picker:
        page.reload()
        expect(find("#open-study")).to_be_enabled()
        key("o")
    picker.value.set_files(dict(name="low.fjmp",mimeType="application/octet-stream",buffer=custom))
    at(99)
    expect(find("#return")).to_be_hidden()
    assert save_study(True) == custom
    key("j")
    at(180)
    expect(b.locator(".filename")).to_have_text("Saved deck B")
    record(a,"original")

    # Import a native save with a different camera and an unpaired tail.
    native = (root/"native.fjmp").read_bytes()
    drop(native,"view.fjmp")
    expect(later).to_have_attribute("aria-pressed","true")
    at(180)
    expect(find("#reset")).to_have_text("200%")
    expect(find("[data-mode='5']")).to_have_attribute("aria-pressed","true")
    assert save_study() == native
    active = right.screenshot()
    # The last upload fails after validating the parked original and
    # staging its replacement on the left. Preserve the live texture and undo.
    fail_upload(3)
    drop(custom,"custom.fjmp")
    expect(find("#notice")).to_contain_text("Cannot allocate")
    assert save_study() == native and right.screenshot() == active
    bad = bytearray(custom)
    bad[-10] ^= 1
    struct.pack_into("<I",bad,len(bad)-4,crc32(bad[:-4]))
    drop(bad,"bad.fjmp")
    expect(find("#notice")).to_contain_text("Cannot verify")
    recover(right)
    assert save_study() == native and right.screenshot() == active
    delay_trial(study=True)
    key("j")
    page.evaluate("window.finish()")
    at(58)
    expect(later).to_have_attribute("aria-pressed","false")
    record(a,"original")
    record(b,"trial")
    for count in (3,1,2):
        saved = (root/f"cli-{count}.fjmp").read_bytes()
        drop(saved,"deck.fjmp")
        expect(later).to_have_attribute("aria-pressed","true" if count == 3 else "false")
        at(59)
        assert save_study() == saved
    find("#help").click()
    find("#samples").click()
    at(59)

    def fits():
        assert page.evaluate("""() => {
            const d = document.documentElement
            const items = document.querySelectorAll("button,.metrics span,.caption strong,.playbar")
            return d.scrollWidth <= innerWidth && [...items].every(el => {
                if (!el.getClientRects().length) return true
                const r = el.getBoundingClientRect()
                return r.left >= 0 && r.right <= innerWidth && el.scrollWidth <= el.clientWidth+1
            })
        }"""), (width,height)

    for width,height in [(1051,720),(1024,740),(811,700),(768,900),(568,320),(320,568),(390,844)]:
        page.set_viewport_size(dict(width=width,height=height))
        page.evaluate("window.scrollTo(0,0)")
        fits()
        if width == 390:
            capture("phone")
        later.click()
        expect(find("#finding")).to_contain_text("landed on top")
        fits()
        if width == 390:
            capture("phone-later")
        key("Home")
        at(0)
        later.click()
        at(59)
        find("#back").click()
        at(58)
        find("#next").click()
        at(59)
        find("#trace").click()
        expect(find("#details")).to_be_visible()
        find("#details").evaluate("d => d.scrollTop = d.scrollHeight")
        assert find("#details").evaluate("d => d.scrollWidth <= d.clientWidth")
        key("Escape")
        expect(find("#details")).to_be_hidden()


if __name__ == "__main__":
    errors, network = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome",headless=True,chromium_sandbox=True,
                                     args=["--enable-unsafe-swiftshader"])
        page = browser.new_page(offline=True,viewport=dict(width=1360,height=866))
        page.set_default_timeout(10000)
        page.on("pageerror",lambda error: errors.append(str(error)))
        page.on("request",lambda req: network.append(req.url) if req.url.startswith("http") else None)
        page.goto((root/"jumpview.html").as_uri())
        exercise(page)
        browser.close()
    assert not errors and not network, (errors,network)
    print("Offline jump inspector, recordings, rollback, WebGL recovery and small layouts passed.")
