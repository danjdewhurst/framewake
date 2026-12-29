"""Exercise the offline jump inspector with actual Blood recordings."""
from pathlib import Path
import sys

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

    def record(pane, name):
        with page.expect_download() as file:
            pane.locator(".download").click()
        assert file.value.suggested_filename == pane.get_attribute("id") + ".gscn"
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
    expect(find("#finding")).to_contain_text("Revision fell")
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

    def delay_trial():
        page.evaluate("""() => {
            delete document.body.dataset.reading
            const read = File.prototype.arrayBuffer
            File.prototype.arrayBuffer = function() {
                File.prototype.arrayBuffer = read
                document.body.dataset.reading = "yes"
                return new Promise(resolve => window.finish = () => resolve(read.call(this)))
            }
        }""")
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
    page.evaluate("""() => {
        const proto = WebGL2RenderingContext.prototype
        const make = proto.createTexture
        let count = 0
        proto.createTexture = function() {
            if (++count !== 2) return make.call(this)
            proto.createTexture = make
            return null
        }
    }""")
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
    right.evaluate("""canvas => {
        window.loss = canvas.getContext('webgl2').getExtension('WEBGL_lose_context')
        window.loss.loseContext()
    }""")
    expect(find("#notice")).to_contain_text("Graphics paused")
    page.evaluate("window.loss.restoreContext()")
    expect(find("#notice")).to_be_hidden()
    assert left.screenshot() == base and right.screenshot() == raised
    record(b,"trial")

    # Drop a single real pack. A second invalid drop cannot clear it.
    def drop(data):
        b.evaluate("""(pane, bytes) => {
            const transfer = new DataTransfer()
            transfer.items.add(new File([new Uint8Array(bytes)], 'parcel.pack'))
            pane.dispatchEvent(new DragEvent('drop',{bubbles:true,dataTransfer:transfer}))
        }""",list(data))
    drop((root/"original.pack").read_bytes())
    expect(b.locator(".filename")).to_have_text("parcel.pack")
    expect(find("#first")).to_be_hidden()
    drop(b"invalid")
    expect(find("#notice")).to_contain_text("unchanged")
    record(b,"original")
    key("3")
    at(59)
    expect(find("#notice")).to_be_hidden()

    for width,height in [(1024,740),(811,700),(768,900),(568,320),(320,568),(390,844)]:
        page.set_viewport_size(dict(width=width,height=height))
        page.evaluate("window.scrollTo(0,0)")
        assert page.evaluate("""() => {
            const d = document.documentElement
            const items = document.querySelectorAll("button,.metrics span")
            return d.scrollWidth <= innerWidth && [...items].every(el => {
                if (!el.getClientRects().length) return true
                const r = el.getBoundingClientRect()
                return r.left >= 0 && r.right <= innerWidth && el.scrollWidth <= el.clientWidth+1
            })
        }"""), (width,height)
        if width == 390:
            capture("phone")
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
