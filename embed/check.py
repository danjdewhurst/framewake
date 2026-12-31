"""Exercise a packed site using disk files and a fully intercepted module origin."""
from pathlib import Path
import base64
import json
import re
from statistics import median
import sys
from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent
SITE = Path(sys.argv[1]).resolve()
ORIGIN = "https://host.invalid/"
HOST = """<!doctype html><meta charset=utf-8><title>Host</title>
<input id=search aria-label=Search>
<div id=first style="width:480px"><strong>Keep me</strong></div>
<div id=second style="width:480px"></div>"""


def intercept(route):
    url = route.request.url
    if url.startswith(SITE.as_uri()+"/"):
        route.continue_()
    elif url == ORIGIN:
        route.fulfill(body=HOST, content_type="text/html")
    elif url == ORIGIN + "minimal.html":
        route.fulfill(path=SITE / "minimal.html", content_type="text/html")
    elif url == ORIGIN + "framewake.mjs":
        route.fulfill(path=SITE / "framewake.mjs", content_type="text/javascript")
    else:
        route.abort()
        raise AssertionError(url)


def fixture():
    text = (SITE / "index.html").read_text()
    trial = re.search(r'^const jump = "([A-Za-z0-9+/=]+)"$', text, re.M)[1]
    return base64.b64decode(trial, validate=True)


def isolated(page):
    page.goto(ORIGIN)
    page.evaluate("""async () => {
        const {mount} = await import("./framewake.mjs")
        const host = document.querySelector("#first")
        window.changes = []
        host.addEventListener("framewakechange",e => changes.push(e.detail.tick))
        window.a = await mount(host,{source:"gantry",tick:120})
        window.b = await mount(document.querySelector("#second"),{source:"blood-rush",tick:150})
        window.surface = host.querySelector("framewake-player").shadowRoot.querySelector("canvas")
        window.gpu = surface.getContext("webgl2").getExtension("WEBGL_lose_context")
        window.photo = () => { a.resize(); return surface.toDataURL() }
        window.initial = photo()
        a.focus()
    }""")
    page.keyboard.press("ArrowRight")
    assert page.evaluate("[a.state.tick,b.state.tick,changes]") == [121, 150, [120, 121]]
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("d")
    assert page.evaluate("photo() !== initial && a.state.tick === 120")
    page.locator("#search").fill("typed")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Space")
    assert page.evaluate("!a.state.playing && a.state.tick === 120")
    # A delegated host shortcut sees a retargeted shadow host. Keep native
    # slider and button defaults, including Tab into the second player.
    page.evaluate("""() => {
        window.stolen = []
        const shortcuts = e => {
            if (["ArrowRight","Enter"," "].includes(e.key)) {
                stolen.push(e.key)
                e.preventDefault()
            }
        }
        document.addEventListener("keydown",shortcuts)
        document.addEventListener("keyup",shortcuts)
    }""")
    page.locator("#first input").focus()
    page.keyboard.press("ArrowRight")
    page.locator("#first .next").focus()
    page.keyboard.press("Enter")
    page.keyboard.press("Space")
    assert page.evaluate("[stolen,a.state.tick,b.state.tick]") == [[], 123, 150]
    page.keyboard.press("Tab")
    expect(page.locator("#first input")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.locator("#second canvas")).to_be_focused()
    page.evaluate("a.seek(120)")
    page.evaluate("() => { window.beforeLoss = photo(); gpu.loseContext() }")
    page.wait_for_function("a.state.lost && !a.state.playing")
    page.evaluate("() => { b.seek(151); gpu.restoreContext() }")
    page.wait_for_function("!a.state.lost && !a.state.error")
    assert page.evaluate("a.state.tick === 120 && b.state.tick === 151 && beforeLoss === photo()")
    page.evaluate("() => gpu.loseContext()")
    page.wait_for_function("a.state.lost")
    page.evaluate("() => { a.dispose(); gpu.restoreContext(); b.focus() }")
    page.keyboard.press("ArrowRight")
    assert page.evaluate("b.state.tick === 152 && document.querySelectorAll('framewake-player').length === 1")
    page.evaluate("b.dispose()")
    page.evaluate("""async encoded => {
        const {mount} = await import("./framewake.mjs")
        const bytes = Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))
        const args = {source:bytes, tick:29}
        const p = mount(first,args)
        const q = mount(second,{...args,trial:true})
        bytes.fill(0)
        window.a = await p
        window.b = await q
    }""", base64.b64encode(fixture()).decode())
    change = page.evaluate("a.compare(b)")
    assert change["differences"] == [{"name": "Next input mask", "id": "input", "left": 6, "right": 2}]
    assert page.evaluate("() => { a.seek(30); return a.compare(b).equal }") is None
    change = page.evaluate("() => { b.seek(30); return a.compare(b) }")
    assert change["equal"] is False
    field = change["differences"][0]
    assert (field["name"], field["left"], field["right"]) == ("Courier · Position Y", 177, 190)
    page.evaluate("() => { a.compare(b).differences.find(d=>d.id==='events').left.pop() }")
    assert page.evaluate("a.compare(b)") == change
    page.evaluate("() => { a.seek(15); b.seek(15) }")
    assert page.evaluate("a.compare(b).equal")
    page.evaluate("() => { a.dispose(); b.dispose() }")
    print("WebGL loss, recovery, peer focus and disposal, caller-owned files and trial comparison passed.")


def snap(page, name):
    if len(sys.argv) > 2:
        page.screenshot(path=str(Path(sys.argv[2]) / (name+"-after.png")), full_page=True)


def catalogue(page):
    page.goto((SITE / "index.html").as_uri())
    expect(page.locator("article img")).to_have_count(4)
    expect(page.locator("#b output b")).to_have_text("455")
    for src in page.locator("article a").evaluate_all("list => list.map(node=>node.getAttribute('href'))"):
        assert src.startswith("source/") and (SITE / src).read_text().startswith("namespace ")
    page.evaluate("Promise.all(Array.from(document.images,i=>i.decode()))")
    snap(page, "catalogue")
    for width in (320, 375, 510, 701, 820, 960, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 800})
        assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
            [...document.querySelectorAll("article, .screen, .bar")].every(node=>node.scrollWidth <= node.clientWidth) &&
            [...document.querySelectorAll("framewake-player")].every(node=>{
                const bar = node.shadowRoot.querySelector("nav")
                return bar.scrollWidth <= bar.clientWidth
            })"""), width
    page.locator("#a canvas").focus()
    page.keyboard.press("Tab")
    expect(page.locator('#a button[aria-label="Play"]')).to_be_focused()
    page.keyboard.press("Space")
    page.wait_for_function("document.querySelector('#a framewake-player').shadowRoot.querySelector('input').value > 30")
    page.locator('#a button[aria-label="Pause"]').click()
    expect(page.locator("#b output b")).to_have_text("455")
    page.locator("#jump").click()
    expect(page.locator("#difference")).to_contain_text("A 177  /  B 190")
    page.locator("summary").click()
    expect(page.locator("tbody tr")).to_have_count(5)
    expect(page.locator("tbody")).to_contain_text("Events")
    snap(page, "jump")
    page.locator("summary").click()
    page.set_viewport_size({"width": 375, "height": 812})
    snap(page, "phone")
    page.locator("#b .prev").tap()
    page.locator("#match").tap()
    expect(page.locator("#difference")).to_contain_text("Next input mask")
    search = page.get_by_role("searchbox")
    search.fill("3D")
    expect(page.locator("article:visible")).to_have_count(2)
    search.fill("pond lanterns")
    expect(page.locator("article:visible")).to_have_count(1)
    page.get_by_label("Load Mote in A").tap()
    expect(page.locator("#a h2")).to_have_text("Mote")
    expect(page.locator("#a canvas")).to_be_focused()
    search.fill("unknown")
    expect(page.locator("#empty")).to_be_visible()
    search.clear()
    assert page.evaluate("scrollY > 0")
    page.get_by_label("Load Blood Rush in B").click()
    expect(page.locator("#b output b")).to_have_text("144")
    expect(page.locator("#b canvas")).to_be_focused()
    file = page.locator('#a input[type="file"]')
    file.set_input_files({"name": "bad.fwrn", "mimeType": "application/octet-stream", "buffer": b"bad"})
    expect(page.locator("#failure")).to_be_visible()
    expect(page.locator("#a output b")).to_have_text("72")
    file.set_input_files({"name": "new.fwtrial", "mimeType": "application/octet-stream", "buffer": fixture()})
    expect(page.locator("#a h2")).to_have_text("Crossing · Trial")
    expect(page.locator("#failure")).to_be_hidden()
    page.evaluate("""() => {
        document.querySelector("#jump").click()
        document.querySelector('[aria-label="Load Gantry in A"]').click()
    }""")
    expect(page.locator("#a h2")).to_have_text("Gantry")
    expect(page.locator("#b h2")).to_have_text("Blood Rush")
    expect(page.locator(".pending")).to_have_count(0)
    expect(page.locator("framewake-player")).to_have_count(2)
    print("Catalogue, replacement, search, source links, keyboard, touch and 320–1440 px layout passed.")


def hold(page, nth):
    page.evaluate("""n => {
        const instantiate = WebAssembly.instantiate
        const gate = Promise.withResolvers()
        window.finishLoad = gate.resolve
        WebAssembly.instantiate = async (...args) => {
            if (--n === 0) {
                WebAssembly.instantiate = instantiate
                await gate.promise
            }
            return instantiate(...args)
        }
    }""", nth)


def delayed(page):
    page.goto((SITE / "index.html").as_uri())
    expect(page.locator("article img")).to_have_count(4)
    page.get_by_label("Load Mote in A").click()
    expect(page.locator("#a h2")).to_have_text("Mote")
    hold(page, 2)
    page.click("#jump")
    expect(page.locator("#a .pending framewake-player")).to_have_count(1)
    snap(page, "pending")
    pending = page.locator("#a .pending").evaluate("""node => {
        const child = node.querySelector("framewake-player")
        return [node.inert,getComputedStyle(child).visibility,getComputedStyle(child).pointerEvents]
    }""")
    assert pending == [True, "hidden", "none"]
    page.locator("#a .screen > div:not(.pending) .prev").click()
    expect(page.locator("#a .screen > div:not(.pending) output b")).to_have_text("71")
    page.evaluate("finishLoad()")
    expect(page.locator("#difference")).to_contain_text("A 177  /  B 190")
    hold(page, 1)
    page.get_by_label("Load Mote in A").click()
    expect(page.locator("#a .pending")).to_have_count(1)
    search = page.get_by_role("searchbox")
    search.fill("pond")
    page.evaluate("finishLoad()")
    expect(page.locator("#a h2")).to_have_text("Mote")
    expect(search).to_be_focused()
    search.clear()
    hold(page, 1)
    page.get_by_label("Load Gantry in A").click()
    expect(page.locator("#a .pending")).to_have_count(1)
    page.get_by_label("Load Mote in B").click()
    expect(page.locator("#b canvas")).to_be_focused()
    page.evaluate("finishLoad()")
    expect(page.locator("#a h2")).to_have_text("Gantry")
    expect(page.locator("#b canvas")).to_be_focused()
    print("Paired replacements stayed hidden and later navigation kept focus.")


def unavailable(page):
    page.add_init_script("""{
        const get = HTMLCanvasElement.prototype.getContext
        HTMLCanvasElement.prototype.getContext = function(type,...args) {
            return type === "webgl2" ? null : get.call(this,type,...args)
        }
    }""")
    page.goto((SITE / "index.html").as_uri())
    expect(page.locator("article img")).to_have_count(2)
    expect(page.locator("#b")).not_to_have_attribute("aria-busy","true")
    page.get_by_label("Load Mote in A").click()
    expect(page.locator("#a h2")).to_have_text("Mote")
    snap(page, "unavailable")
    expect(page.locator("#b h2")).to_have_text("Unavailable")
    expect(page.locator("#b .unavailable")).to_contain_text("requires WebGL 2")
    page.set_viewport_size({"width": 320, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Load Mote in 2D").tap()
    expect(page.locator("#b h2")).to_have_text("Mote")
    expect(page.locator("#b .unavailable")).to_have_count(0)
    expect(page.locator("#difference")).to_contain_text("match at tick 72")
    print("A failed 3D mount retained its 2D alternative through a peer edit.")


def projects(page):
    page.goto(ORIGIN)
    adapter = (HERE.parent / "studio/project_engine.mjs").read_text()
    library = (SITE / "framewake.mjs").read_text()
    data = re.search(r'^const resources = (.+)$', library, re.M)[1]
    encoded = json.loads(data)["projects"]
    result = page.evaluate("""async ([adapter,encoded]) => {
        const url = URL.createObjectURL(new Blob([adapter], {type:"text/javascript"}))
        const {createProjects} = await import(url)
        URL.revokeObjectURL(url)
        const {mount} = await import("./framewake.mjs")
        const reference = await createProjects(Uint8Array.from(atob(encoded),c=>c.charCodeAt(0)))
        let count = 0
        for (const [id,source] of [[1,"mote"],[2,"crossing"]]) {
            const recorded = reference.open(id)
            const player = await mount(first,{source})
            const canvas = first.querySelector("framewake-player").shadowRoot.querySelector("canvas")
            const context = canvas.getContext("2d")
            const {width,height} = canvas
            const pixels = new Uint8Array(width*height*4)
            const words = new Uint32Array(pixels.buffer)
            if (player.state.end !== recorded.state.end) throw Error("End mismatch")
            for (let i = 0; i <= recorded.state.end; ++i) {
                const expected = recorded.send({Seek:{boundary:i}})
                recorded.paint(pixels)
                player.seek(i)
                if (player.state.tick !== i || player.state.status !== expected.status)
                    throw Error("Wrong state at "+source+" "+i)
                const frame = new Uint32Array(context.getImageData(0,0,width,height).data.buffer)
                for (let n = 0; n < frame.length; n++)
                    if (frame[n] !== words[n]) throw Error("Wrong pixel at "+source+" "+i+" "+n)
                ++count
            }
            player.dispose()
            recorded.close()
        }
        return count
    }""", [adapter, encoded])
    assert result == 467
    print("All", result, "Mote and Crossing boundaries matched Studio status and RGBA.")


def scenes(page):
    # Render and read back in one browser task before compositing discards
    # the WebGL drawing buffer. Use the same seek sequence on both pages.
    sample = """([ticks, embedded, capture]) => {
        const canvas = embedded ? first.querySelector("framewake-player").shadowRoot.querySelector("canvas")
                                : document.querySelector("canvas")
        const gl = canvas.getContext("webgl2")
        const timer = document.getElementById("time")
        canvas.style.width = "480px"
        canvas.style.height = "270px"
        const select = embedded ? tick => viewer.seek(tick) : tick => {
            timer.value = tick
            timer.dispatchEvent(new Event("input"))
        }
        const point = new Uint8Array(4)
        if (capture) return ticks.map(tick => {
            select(tick)
            if (gl.drawingBufferWidth !== 480 || gl.drawingBufferHeight !== 270)
                throw Error("Unexpected buffer size")
            return canvas.toDataURL()
        })
        const begin = performance.now()
        for (const tick of ticks) {
            select(tick)
            gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,point)
        }
        const elapsed = performance.now()-begin
        if (gl.getError()) throw Error("GL error")
        return elapsed/ticks.length
    }"""
    reference = page.context.new_page()
    reference.goto((SITE / "lookout.html").as_uri())
    page.goto(ORIGIN)
    sequences, references = [], []
    for game, source, ticks in [(1, "gantry", [0, 455, 1286, 1, 632, 1078]),
                                (2, "blood-rush", [0, 144, 409, 1, 208, 298])]:
        reference.select_option("#game", str(game))
        page.evaluate("""async source => {
            const {mount} = await import("./framewake.mjs")
            window.viewer = await mount(first,{source})
        }""", source)
        original = reference.evaluate(sample, [ticks, False, True])
        actual = page.evaluate(sample, [ticks, True, True])
        assert len(set(original)) > 2 and actual == original, source
        sequences.append(ticks)
        references.append(original)
        if game == 1:
            print(reference.evaluate("""() => {
                const gl = document.querySelector("canvas").getContext("webgl2")
                const debug = gl.getExtension("WEBGL_debug_renderer_info")
                return debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : "GPU unavailable"
            }"""))
        costs = [[], []]
        for i in range(12):
            for index in (i % 2, 1-i % 2):
                tab = (reference, page)[index]
                ms = tab.evaluate(sample, [ticks, bool(index), False])
                if i >= 2:
                    costs[index].append(ms)
        print(source, "6 identical pictures, median ms/seek + draw + readback, standalone / embedded",
              *(round(median(series), 3) for series in costs))
        page.evaluate("viewer.dispose()")
    reference.close()
    # Run both clients in one document with two independent WebGL contexts.
    pair = page.evaluate("""async sequences => {
        const {mount} = await import("./framewake.mjs")
        const a = await mount(first,{source:"gantry"})
        const b = await mount(second,{source:"blood-rush"})
        const clients = [a,b].map((player,i) => {
            const root = [first,second][i].querySelector("framewake-player").shadowRoot
            const canvas = root.querySelector("canvas"), gl = canvas.getContext("webgl2")
            const point = new Uint8Array(4)
            return (j,capture) => {
                player.seek(sequences[i][j])
                if (capture) return canvas.toDataURL()
                gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,point)
            }
        })
        const images = clients.map(draw => sequences[0].map((_,j) => draw(j,true)))
        const times = []
        for (let i=0; i<12; i++) {
            const start = performance.now()
            for (let j=0; j<sequences[0].length; j++) {
                clients[i%2](j,false)
                clients[1-i%2](j,false)
            }
            if (i >= 2) times.push((performance.now()-start)/sequences[0].length)
        }
        a.dispose()
        b.dispose()
        return {images,times}
    }""", sequences)
    assert pair["images"] == references
    print("Both 3D clients matched Lookout, median ms per pair", round(median(pair["times"]), 3))


def minimal(page):
    for url in (ORIGIN+"minimal.html", (SITE / "offline.html").as_uri()):
        page.goto(url)
        expect(page.locator("output b")).to_have_text("36")
        page.locator("#skip").click()
        expect(page.locator("output b")).to_have_text("72")
        expect(page.locator("canvas")).to_be_focused()
    snap(page, "minimal")


with sync_playwright() as driver:
    browser = driver.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
    context = browser.new_context(offline=True, service_workers="block", has_touch=True,
                                  viewport={"width": 1360, "height": 900})
    context.route("**/*", intercept)
    failures = []
    context.on("page", lambda page: page.on("pageerror", lambda error: failures.append(str(error))))
    page = context.new_page()
    page.set_default_timeout(6000)
    page.goto(ORIGIN)
    print(page.evaluate((HERE / "lifetime.js").read_text()))
    minimal(page)
    projects(page)
    scenes(page)
    isolated(page)
    catalogue(page)
    page.set_viewport_size({"width": 1360, "height": 900})
    delayed(page)
    unavailable(page)
    assert not failures, failures
    print("Verified offline in Chrome", browser.version)
    browser.close()
