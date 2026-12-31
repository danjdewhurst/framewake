"""Compare native and browser query words and exercise the packaged inspector."""
import base64
import ctypes as c
from pathlib import Path
import sys
from playwright.sync_api import expect, sync_playwright

BIN = Path(sys.argv[1]).resolve()
CONFIGS = [[2, 27000], [2, 50400], [4, 27000], [4, 50400]]
QUERIES = [[0, 3, 10, 7], [1, 7, 0, 2], [2, 3, 10, 7], [1, 0, 10, 0], [0, 3, 10, 1], [2, 7, 0, 7]]
SIZE = 112
FRAME = 32 + 8192*10


def native():
    api = c.CDLL(str(BIN / "yard.so"))
    api.yard_open.argtypes = [c.c_uint32, c.c_int32]
    api.yard_open.restype = c.c_uint64
    api.yard_close.argtypes = [c.c_uint64]
    api.yard_close.restype = None
    prefix = [c.c_uint64] + [c.c_uint32]*5
    api.yard_read.argtypes = prefix + [c.c_void_p, c.c_size_t]
    api.yard_read.restype = c.c_bool
    api.yard_draw.argtypes = prefix + [c.c_double, c.c_double, c.c_bool, c.c_void_p, c.c_size_t]
    api.yard_draw.restype = c.c_int32
    row = (c.c_uint32 * SIZE)()
    frame = (c.c_float * FRAME)()
    expected = bytearray()
    for layer, radius in CONFIGS:
        handle = api.yard_open(layer, radius)
        assert handle
        for t in range(121):
            captured = None
            for q in QUERIES:
                args = (handle, t, *q)
                assert api.yard_read(*args, row, SIZE)
                assert row[0] == t and row[2:4] == [layer, radius]
                if captured is None:
                    captured = row[:48]
                assert row[:48] == captured
                assert row[50] == sum(max(0, total-q[-1]) for total in row[48:50])
                expected.extend(bytes(row))
            q = QUERIES[4 if t == 38 else t % len(QUERIES)]
            args = (handle, t, *q)
            vertices = 0
            for overlay in (False, True):
                count = api.yard_draw(*args, 1.6, 1.05, overlay, frame, FRAME)
                assert vertices < count <= 8192
                vertices = count
                assert api.yard_read(*args, row, SIZE) and row[:48] == captured
                if t == 38 and layer == 2 and radius == 50400:
                    assert row[22:27] == [2, 21, 3, 32, 1] and row[50] > 0
        api.yard_close(handle)
    assert not api.blood_last_trap_code()
    return base64.b64encode(expected).decode()


def compare(page, expected):
    page.evaluate("""async ({bytes, expected, queries, configs, size, frame}) => {
        const decode = s => Uint8Array.from(atob(s),x=>x.charCodeAt(0))
        const {instance:{exports:a}} = await WebAssembly.instantiate(decode(bytes))
        a.__wasm_call_ctors()
        const ptr = a.blood_alloc((size+frame)*4,16)
        const reference = new Uint32Array(decode(expected).buffer)
        if (!ptr) throw Error("scratch")
        for (const [i,settings] of configs.entries()) {
            const id = a.yard_open(...settings)
            if (!id) throw Error("open")
            for (let n=0; n<=120; n++) {
                // 37 and 121 are coprime. Visit each boundary out of order.
                const tick = (n*37)%121
                for (const [j,q] of queries.entries()) {
                    const base = ((121*i+tick)*queries.length+j)*size
                    function check() {
                        if (!a.yard_read(id,tick,...q,ptr,size)) throw Error("read")
                        const result = new Uint32Array(a.memory.buffer,ptr,size)
                        for (let k=0; k<size; ++k) {
                            if (result[k] !== reference[base+k])
                                throw Error("Different setup, tick, query, word "+[i,tick,j,k])
                        }
                    }
                    check()
                    if (j === (tick === 38 ? 4 : tick%queries.length)) {
                        for (const show of [false,true]) {
                            const count = a.yard_draw(id,tick,...q,1.6,1.05,show,ptr+size*4,frame)
                            if (count <= 0 || count > 8192) throw Error("frame")
                            check()
                        }
                    }
                }
            }
            a.yard_close(id)
        }
    }""", dict(bytes=base64.b64encode((BIN / "yard.wasm").read_bytes()).decode(),
               expected=expected, queries=QUERIES, configs=CONFIGS, size=SIZE, frame=FRAME))
    print("Linux and browser matched 2,904 queries over four 121-boundary recordings and both overlay modes.")


def exercise(page):
    def snap(name):
        if len(sys.argv) == 3:
            page.screenshot(path=str(Path(sys.argv[2]) / (name+"-after.png")), full_page=True)

    page.goto((BIN / "clearance.html").as_uri())
    expect(page.locator("#event")).to_contain_text("Enter · Loading bay")
    expect(page.locator("#totals")).to_have_text("3 accepted · 2 rejected · Mask 3")
    expect(page.locator("#hits li")).to_have_count(5)
    expect(page.locator("#hits .rejected")).to_have_count(2)
    snap("transfer")
    canvas = page.locator("canvas")
    for display in ("none", ""):
        canvas.evaluate("""(c,display) => new Promise(resolve => {
            c.style.display = display
            requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)))
        })""", display)
        expect(page.locator("#error")).to_be_hidden()
    expect(canvas).to_be_visible()
    canvas.focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#event")).to_contain_text("Stay · Loading bay")
    page.get_by_label("Exit Loading bay at 64").click()
    expect(page.locator("#event")).to_contain_text("Exit · Loading bay · ID 32 removed")
    expect(page.locator("#hits")).not_to_contain_text("Loading bay")
    page.get_by_label("Enter Loading bay at 47").click()
    page.get_by_role("button", name="Sweep").click()
    page.select_option("#capacity", "1")
    expect(page.locator("#overflow")).to_contain_text("4 omitted")
    expect(page.locator("#hits li")).to_have_count(2)
    snap("sweep")
    page.select_option("#capacity", "0")
    expect(page.locator("#overflow")).to_contain_text("6 omitted")
    expect(page.locator("#hits li")).to_have_count(0)
    page.select_option("#capacity", "7")
    page.get_by_role("button", name="Overlap").click()
    page.uncheck("#exclude")
    expect(page.locator("#totals")).to_have_text("2 accepted · 0 rejected · Mask 3")
    page.get_by_label("Zones", exact=True).uncheck()
    expect(page.locator("#totals")).to_have_text("1 accepted · 1 rejected · Mask 1")
    expect(page.locator("#event")).to_contain_text("Enter · Loading bay")
    # Read each draw before compositing can discard the WebGL buffer.
    # Page controls and a moving error banner do not belong to the scene.
    page.evaluate("""() => {
        const canvas = document.querySelector("canvas")
        const gl = canvas.getContext("webgl2"), draw = gl.drawArrays.bind(gl)
        window.views = []
        gl.drawArrays = (...args) => {
            draw(...args)
            views.push(canvas.toDataURL())
            if (window.failOnce) {
                window.failOnce = false
                draw(gl.TRIANGLES,0,-1)
            }
        }
    }""")
    page.click("#home")
    page.evaluate("window.shown = views.at(-1)")
    page.locator("#overlay").uncheck()
    assert page.evaluate("views.at(-1) !== shown")
    expect(page.locator(".legend")).to_be_hidden()
    page.locator("#overlay").check()
    assert page.evaluate("views.at(-1) === shown")
    canvas.focus()
    page.keyboard.press("a")
    assert page.evaluate("views.at(-1) !== shown")
    page.click("#home")
    assert page.evaluate("views.at(-1) === shown")
    # A failed draw must leave the controls, next step and pixels in sync.
    def reject_draw(action):
        previous = page.evaluate("""() => {
            window.shown = views.at(-1)
            views.length = 0
            window.failOnce = true
            window.panel = () => ["#tick","#event","#totals","#hits",".tabs [aria-pressed=true]"]
                .map(s=>document.querySelector(s).innerText)
            return panel()
        }""")
        action()
        expect(page.locator("#error")).to_contain_text("Failed to present")
        assert page.evaluate("panel()") == previous
        assert page.evaluate("views.length >= 2 && views[0] !== shown && views[1] === shown")

    reject_draw(lambda: page.get_by_role("button", name="Sweep").click())
    page.click("#next")
    expect(page.locator(".tabs [aria-pressed=true]")).to_have_text("Overlap")
    page.get_by_label("Exit Loading bay at 64").click()
    page.click("#prev")
    expect(page.locator("#tick")).to_have_text("63")
    expect(page.locator("#event")).to_contain_text("Stay · Loading bay")
    reject_draw(lambda: page.click("#next"))
    expect(page.locator("#cursor")).to_have_value("63")
    page.click("#next")
    expect(page.locator("#event")).to_contain_text("ID 32 removed")
    page.get_by_label("Enter Loading bay at 47").click()
    page.select_option("#radius", "50400")
    # Fail a presentation after the trial has drawn. Check both frames
    # before any later resize or repaint can hide a missing rollback.
    reject_draw(lambda: page.click("#record"))
    expect(page.locator("#mode")).to_have_text("Original")
    canvas.evaluate('c => { delete c.getContext("webgl2").drawArrays }')
    page.click("#record")
    expect(page.locator("#mode")).to_have_text("Trial")
    expect(page.locator("#event")).to_contain_text("Stay · Loading bay")
    page.get_by_label("Exit Entry gate at 38").click()
    assert page.inner_text("#event").splitlines() == [
        "Exit · Entry gate · ID 21", "Enter · Loading bay · ID 32 · Riding platform 11"]
    page.get_by_label("Enter Loading bay at 38").click()
    expect(page.locator(".stops [aria-current=true]")).to_have_count(2)
    page.locator("#cursor").fill("47")
    page.select_option("#layer", "4")
    page.click("#record")
    expect(page.locator("#event")).to_contain_text("No trigger event")
    expect(page.locator(".stops button")).to_have_count(4)
    page.evaluate("document.querySelector('#radius').value = '0'")
    page.click("#record")
    expect(page.locator("#error")).to_be_visible()
    expect(page.locator(".stops button")).to_have_count(4)
    page.click("#undo")
    expect(page.locator("#mode")).to_have_text("Original")
    expect(page.locator("#event")).to_contain_text("Enter · Loading bay")
    page.evaluate("""() => {
        window.loss = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        loss.loseContext()
    }""")
    expect(page.locator("#error")).to_contain_text("Graphics paused")
    page.evaluate("loss.restoreContext()")
    expect(page.locator("#error")).to_be_hidden()
    expect(page.locator("#tick")).to_have_text("47")
    expect(page.locator("#event")).to_contain_text("Enter · Loading bay")
    page.reload()
    expect(page.locator("#tick")).to_have_text("47")
    page.locator("canvas").focus()
    page.keyboard.press("Space")
    expect(page.locator("#tick")).to_have_text("120")
    page.get_by_label("Exit Loading bay at 64").tap()
    for w in [320, 360, 510, 820, 821, 1023, 1280, 1440, 390]:
        page.set_viewport_size({"width": w, "height": 844})
        assert page.evaluate("""() => document.documentElement.scrollWidth===innerWidth &&
            [...document.querySelectorAll("section, li")].every(x=>x.scrollWidth <= x.clientWidth)"""), w
    snap("exit")
    page.get_by_role("button", name="Ray").tap()
    assert page.evaluate("scrollY > 0")
    expect(page.locator("#error")).to_be_hidden()
    print("Masks, first hit, overflow, playback, trial rollback, WebGL restoration, touch and keyboard passed.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Keep assertions enabled")
    assert base64.b64encode((BIN / "yard.wasm").read_bytes()) in (BIN / "clearance.html").read_bytes()
    expected = native()
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        page = browser.new_page(offline=True, has_touch=True, viewport={"width": 1400, "height": 940})
        failures = []
        page.on("pageerror", lambda error: failures.append(str(error)))
        page.on("request", lambda req: failures.append(req.url) if req.url.startswith(("https:", "http:")) else None)
        page.set_default_timeout(7000)
        print("Chrome", browser.version)
        compare(page, expected)
        exercise(page)
        browser.close()
    assert not failures, failures
