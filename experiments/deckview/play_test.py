"""Compare actual Linux and offline Chrome submissions and exercise the viewer."""
import base64
import os
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

import landmarks
from verify import library, c, WORDS

root = Path(sys.argv[1]).resolve(strict=True)
url = (root/"deckview.html").as_uri()
captures = Path(sys.argv[2]) if len(sys.argv) == 3 else None


def native():
    (root/"chart.pack").write_bytes(landmarks.fixture())
    lib = library(root)
    output = {}
    for name in ("beacon","original","visual","trial","chart"):
        src, dest = root/f"{name}.pack", root/f"{name}.ppm"
        cmd = [root/"deckview","--test",src,dest]
        subprocess.run(cmd,check=True,timeout=20)
        header = b"P6\n960 720\n255\n"
        ppm = dest.read_bytes()
        assert ppm.startswith(header) and len(ppm) == len(header)+960*720*3
        rgb = ppm[len(header):]
        data = src.read_bytes()
        pack = (c.c_int32*(len(data)//4)).from_buffer_copy(data)
        frame = (c.c_float*WORDS)()
        camera = (c.c_float*4)(2.1,0.56,1,4/3)
        n = lib.deck_frame(pack,len(pack),camera,4,frame,WORDS)
        assert n > 0 and lib.blood_last_trap_code() == 0
        if name == "chart":
            landmarks.check(frame,rgb,960,720)
        output[name] = (frame[:32+10*n],rgb)
    assert output["visual"] == output["trial"] and output["visual"] != output["original"]
    # The test surface must refuse an existing file even when its bytes
    # happen to match the new capture.
    protected = root/"occupied.ppm"
    protected.write_bytes(b"keep")
    run = subprocess.run([*cmd[:-1],protected],stderr=subprocess.PIPE,timeout=20)
    assert run.returncode == 1 and protected.read_bytes() == b"keep"
    raw = (root/"beacon.pack").read_bytes()
    fifo = root/"empty-pipe"
    os.mkfifo(fifo)
    target = root/"invalid.ppm"
    bad = root/"invalid.pack"
    for source in (fifo, root, root/"missing", b"", raw[1:], raw[:-4],
                   b"FWA2"+raw[4:], bytes(47038*4), raw[:4144]+b"\xff"*4+raw[4148:]):
        if isinstance(source,bytes):
            bad.write_bytes(source)
            source = bad
        run = subprocess.run([*cmd[:2],source,target],stderr=subprocess.PIPE,timeout=10)
        assert run.returncode == 1 and b"Cannot open or validate" in run.stderr and not target.exists()
    return output


def read(page, what="rgb"):
    return base64.b64decode(page.evaluate(f"probe.{what}()"))


def compared(page, expected):
    page.evaluate("probe.after(0)")
    assert page.locator("#scene").evaluate("c => [c.width,c.height]") == [960,720]
    previous = None
    for name,(frame,ref) in expected.items():
        if name != "beacon":
            count = page.evaluate("probe.frames")
            page.locator("#file").set_input_files(root/f"{name}.pack")
            page.evaluate("n => probe.after(n)",count)
        stream = read(page,"stream")
        assert stream == bytes((c.c_float*len(frame))(*frame)), name
        rgb = read(page)
        assert len(rgb) == len(ref)
        if name == "chart":
            landmarks.check(frame,rgb,960,720)
        if name == "visual":
            assert rgb != previous
        if name == "trial":
            assert rgb == previous
        previous = rgb
        # Chrome may antialias triangle edges. Compare the whole buffer
        # in addition to the independent checks inside the chart.
        changed = sum(abs(a-b)>2 for a,b in zip(ref,rgb))
        print(name,"channels differing by more than two",changed,"of",len(rgb),flush=True)
        assert changed < len(rgb)*0.02
    assert page.evaluate("probe.uploads") == 5


def drawn(page,action):
    before = page.evaluate("probe.frames")
    action()
    page.evaluate("n => probe.after(n)",before)
    return read(page,"stream")


def short_depth(page):
    # Reuse the live renderer with a 16-bit depth attachment. The grid must
    # pass the depth test against a cleared buffer after depth quantisation.
    bits = page.locator("#scene").evaluate("""canvas => {
        const gl = canvas.getContext("webgl2")
        gl.bindFramebuffer(gl.FRAMEBUFFER,gl.createFramebuffer())
        for (const [type,format] of [[gl.COLOR_ATTACHMENT0,gl.RGBA8],
                                    [gl.DEPTH_ATTACHMENT,gl.DEPTH_COMPONENT16]]) {
            const rb = gl.createRenderbuffer()
            gl.bindRenderbuffer(gl.RENDERBUFFER,rb)
            gl.renderbufferStorage(gl.RENDERBUFFER,format,canvas.width,canvas.height)
            gl.framebufferRenderbuffer(gl.FRAMEBUFFER,type,gl.RENDERBUFFER,rb)
        }
        if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE)
            throw Error("Incomplete depth test target")
        return gl.getParameter(gl.DEPTH_BITS)
    }""")
    drawn(page,lambda: page.keyboard.press("1"))
    pixels = read(page)
    assert min(pixels[:3]) > 50 and min(pixels[-3:]) > 50, (bits,pixels[:3],pixels[-3:])
    print("Grid visible on requested 16-bit surface, reported depth bits",bits)


def exercise(page):
    key = page.keyboard.press
    click = lambda id: page.locator("#"+id).click()
    beacon = drawn(page,lambda: key("1"))
    default = drawn(page,lambda: click("parcel"))
    reference = read(page)
    assert default != beacon and page.locator("#parcel").get_attribute("aria-pressed") == "true"
    uploads = page.evaluate("probe.uploads")
    assert drawn(page,lambda: key("ArrowRight")) != default
    assert drawn(page,lambda: key("r")) == default
    page.mouse.move(280,390)
    page.mouse.down()
    assert drawn(page,lambda: page.mouse.move(430,460)) != default
    page.mouse.up()
    drawn(page,lambda: page.mouse.wheel(0,-100))
    assert page.locator("#zoom").text_content() == "113%"
    assert drawn(page,lambda: click("reset")) == default
    for keyname,button,wanted in [("+","in","400%"),("-","out","25%")]:
        page.evaluate("""key => {
            for (let i=0; i<30; ++i) window.dispatchEvent(new KeyboardEvent('keydown',{key}))
        }""",keyname)
        expect(page.locator("#"+button)).to_be_disabled()
        assert page.locator("#zoom").text_content() == wanted
    drawn(page,lambda: click("reset"))
    alternate = drawn(page,lambda: click("in"))
    assert alternate != default and drawn(page,lambda: click("out")) == default
    assert page.evaluate("probe.uploads") == uploads

    # A rejected pack must keep the non-default orbit, texture and model.
    active = drawn(page,lambda: key("ArrowLeft"))
    tilted = read(page)
    page.set_viewport_size({"width":760,"height":900})
    expect(page.locator("#scene")).to_have_attribute("width","760")
    narrower = read(page,"stream")
    assert narrower != active
    assert c.c_float.from_buffer_copy(narrower,31*4).value == c.c_float(760/762).value
    page.set_viewport_size({"width":960,"height":858})
    expect(page.locator("#scene")).to_have_attribute("width","960")
    assert read(page,"stream") == active and read(page) == tilted
    page.evaluate("""data => {
        const transfer = new DataTransfer()
        for (const bytes of data) transfer.items.add(new File([new Uint8Array(bytes)],'deck.pack'))
        window.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer}))
    }""",[list((root/"beacon.pack").read_bytes()),[]])
    expect(page.locator("#notice")).to_contain_text("Choose one")
    assert read(page,"stream") == active
    for source, message in [
        (root/"invalid.pack","Invalid FWA1"),
        ({"name":"huge.pack","mimeType":"application/octet-stream","buffer":bytes(188152)},"188,148"),
        (root/"beacon.glb","Invalid FWA1")
    ]:
        page.locator("#file").set_input_files(source)
        expect(page.locator("#notice")).to_contain_text(message)
        assert read(page,"stream") == active and page.locator("#title").inner_text() == "Parcel deck"
    page.evaluate("probe.reject = true")
    click("beacon")
    assert "texture" in page.locator("#notice").inner_text()
    assert read(page,"stream") == active and page.locator("#title").inner_text() == "Parcel deck"
    page.evaluate("""() => {
        const gl = document.getElementById('scene').getContext('webgl2')
        window.loss = gl.getExtension('WEBGL_lose_context')
        loss.loseContext()
    }""")
    page.locator("#problem").wait_for()
    assert page.locator("#open").is_disabled()
    assert drawn(page,lambda: page.evaluate("loss.restoreContext()")) == active
    assert not page.locator("#problem").is_visible()
    assert drawn(page,lambda: key("r")) == default
    assert read(page) == reference

    # Finish an earlier drop only after the user chose a different sample.
    page.evaluate("""bytes => {
        const file = new File([new Uint8Array(bytes)],'late.pack')
        const transfer = new DataTransfer()
        transfer.items.add(file)
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function() {
            File.prototype.arrayBuffer = read
            return new Promise(resolve => window.resumeRead = async () => resolve(await read.call(this)))
        }
        window.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer}))
    }""",list((root/"original.pack").read_bytes()))
    assert drawn(page,lambda: key("1")) == beacon
    page.evaluate("resumeRead()")
    assert page.locator("#title").inner_text() == "Breakwater light" and read(page,"stream") == beacon
    def drop():
        page.evaluate("""bytes => {
            const transfer = new DataTransfer()
            transfer.items.add(new File([new Uint8Array(bytes)],'dropped.pack'))
            window.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer}))
        }""",list((root/"original.pack").read_bytes()))
    assert drawn(page,drop) == default
    assert page.locator("#title").inner_text() == "dropped.pack"
    assert drawn(page,lambda: key("1")) == beacon
    with page.expect_file_chooser() as pending:
        click("open")
    assert drawn(page,lambda: pending.value.set_files(root/"original.pack")) == default
    assert page.locator("#title").inner_text() == "original.pack"
    print("Orbit, zoom limits, reset, failed uploads, context recovery and file selection passed")


def layouts(browser,errors):
    for w,h in ((1280,800),(390,844),(320,568),(500,320),(568,320),(621,540),(844,390)):
        touch = w < 950
        page = browser.new_page(viewport={"width":w,"height":h},offline=True,has_touch=touch,is_mobile=touch)
        page.on("pageerror",lambda error: errors.append(str(error)))
        page.set_default_timeout(6000)
        page.goto(url)
        page.wait_for_selector("#stage[data-ready=true]")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("""() => {
            const d = document.documentElement
            return d.scrollWidth <= innerWidth && d.scrollHeight <= innerHeight &&
              [...document.querySelectorAll("header button,footer button")].every(b => {
                const r = b.getBoundingClientRect()
                return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight &&
                       r.height >= 40 && b.scrollWidth <= b.clientWidth
              })
        }"""), (w,h)
        if captures and w in (1280,390,568):
            page.screenshot(path=captures/f"light-{w}.png")
        page.locator("#help").click()
        page.locator("summary").click()
        assert page.locator("pre").is_visible()
        assert page.locator("pre").text_content() == (root/"NOTICES.txt").read_text()
        page.locator("#guide").evaluate("d => d.scrollTop=d.scrollHeight")
        assert page.locator("#guide").evaluate("d => d.scrollTop>0 && d.scrollWidth<=d.clientWidth")
        page.keyboard.press("Escape")
        assert not page.locator("#guide").is_visible()
        select = page.locator("#parcel")
        if touch:
            select.tap()
        else:
            select.click()
            page.mouse.move(6,6)
        expect(page.locator("#details")).to_contain_text("84 triangles")
        if captures and w in (1280,390,568):
            if touch:
                # Keep Chrome's transient tap highlight out of the evidence.
                page.wait_for_timeout(350)
            page.screenshot(path=captures/f"parcel-{w}.png")
        if w == 390:
            session = page.context.new_cdp_session(page)
            def touch_event(kind,points):
                session.send("Input.dispatchTouchEvent",{"type":kind,
                             "touchPoints":[{"x":x,"y":y,"id":i} for i,(x,y) in enumerate(points)]})
            axis = page.locator("#axisX line")
            start = axis.get_attribute("x2")
            touch_event("touchStart",[(150,300)])
            touch_event("touchMove",[(210,370)])
            touch_event("touchEnd",[])
            expect(axis).not_to_have_attribute("x2",start)
            touch_event("touchStart",[(145,350),(245,350)])
            touch_event("touchMove",[(95,350),(295,350)])
            touch_event("touchEnd",[])
            expect(page.locator("#zoom")).not_to_have_text("100%")
            page.locator("#reset").tap()
            expect(page.locator("#zoom")).to_have_text("100%")
        page.close()
        print(w,h,"layout, controls and scrolling passed",flush=True)


def main():
    expected = native()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome",headless=True,chromium_sandbox=True,
                                     args=["--enable-unsafe-swiftshader"])
        print("Chrome",browser.version,flush=True)
        page = browser.new_page(viewport={"width":960,"height":858},offline=True)
        errors = []
        page.set_default_timeout(7000)
        page.on("pageerror",lambda error: errors.append(str(error)))
        page.add_init_script(path=Path(__file__).with_name("probe.js"))
        page.goto(url)
        page.wait_for_selector("#stage[data-ready=true]")
        compared(page,expected)
        exercise(page)
        short_depth(page)
        page.close()
        page = browser.new_page(offline=True)
        page.add_init_script("HTMLCanvasElement.prototype.getContext = () => null")
        page.goto(url)
        expect(page.locator("#problem")).to_contain_text("WebGL 2")
        expect(page.locator("#open")).to_be_disabled()
        page.locator("#help").click()
        expect(page.locator("#guide")).to_be_visible()
        page.close()
        layouts(browser,errors)
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
