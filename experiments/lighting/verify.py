"""Compare two real recordings at the same ticks, including the final RGBA readback."""
import base64
import json
import math
import os
import re
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(sys.argv[1]).resolve()
ROUTE = ROOT / "route"
PAGE = (ROOT / "lighting.html").as_uri()
N = 800 * 450 * 4
ENV = dict(os.environ, SDL_VIDEODRIVER="offscreen", LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS="2")
TIERS = ["", "Direct", "Standard", "High"]
PATH = [*range(0, 241, 20), 120, 0]
WARMUP = [0, 20, 140]
CAPTURE = """tick => {
    const c = document.querySelector('canvas'), gl = c.getContext("webgl2")
    const pixels = new Uint8Array(c.width*c.height*4)
    const slider = document.getElementById("tick")
    slider.value = tick
    const start = performance.now()
    slider.dispatchEvent(new Event("input"))
    gl.readPixels(0,0,c.width,c.height,gl.RGBA,gl.UNSIGNED_BYTE,pixels)
    const ms = performance.now()-start
    if (gl.getError()) throw Error("readback failed")
    // Sample one pixel per 4 × 4 block. Start each row at a different column.
    const sample = new Uint8Array(200*113*4)
    let offset = 0
    for (let y=0;y<450;y+=4) for (let x=(y/4)%4;x<800;x+=4) {
        const i = (y*800+x)*4
        sample.set(pixels.subarray(i,i+4),offset)
        offset+=4
    }
    let str = ""
    for (let i=0; i<sample.length; i+=8192) str+=String.fromCharCode(...sample.subarray(i,i+8192))
    return [c.dataset.frame, ms, btoa(str)]
}"""


def recipe(game):
    return subprocess.check_output([ROUTE, str(game), "-"], env=ENV)


def native(game, data, ticks):
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "test.json"
        source.write_bytes(data)
        run = subprocess.run([ROUTE, str(game), source, *map(str, ticks)], env=ENV, capture_output=True, timeout=90)
    log = run.stderr.decode()
    assert run.returncode == 0 and len(run.stdout) == N*len(ticks), log
    rows = [line.rsplit(" ", 1) for line in log.splitlines() if re.match(r"^\d+ ", line)]
    assert len(rows) == len(ticks), log
    for i, (facts, cost) in enumerate(rows):
        image = memoryview(run.stdout)[i*N:(i+1)*N]
        sample = bytearray()
        for y in range(0, 450, 4):
            start = 4 * (y*800 + y//4 % 4)
            for channel in range(4):
                samples = image[start+channel:(y+1)*3200:16]
                if channel == 0:
                    row = bytearray(800)
                row[channel::4] = samples
            sample.extend(row)
        yield facts, float(cost), bytes(sample)


def load(page, data):
    page.locator("#file").set_input_files(dict(name="test.json", mimeType="application/json", buffer=data))
    expect(page.locator("#notice")).to_contain_text("Opened lighting")


def web(page, tick):
    facts, ms, encoded = page.evaluate(CAPTURE, tick)
    assert int(facts.split()[0]) == tick
    return facts, ms, base64.b64decode(encoded, validate=True)


def compare(left, right):
    assert left[0] == right[0], (left[0], right[0])
    a, b = left[2], right[2]
    assert len(a) == len(b) == 22600*4
    assert a[3::4] == b[3::4] == b"\xff"*22600
    differences = [abs(x-y) for x, y in zip(a,b)]
    mean = sum(differences)/(22600*3)
    # Allow small differences at raster edges on different graphics drivers.
    assert mean < 2 and sum(d > 24 for d in differences) < 900, (left[0], mean)
    return mean


def elapsed(samples):
    values = sorted(samples)
    return [round(n, 2) for n in (median(values), values[math.ceil(len(values)*.95)-1], max(values))]


def encode(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def path(page, game):
    original = recipe(game)
    assert download(page) == original
    baseline = {}
    for tier in (1, 2, 3):
        data = json.loads(original)
        data["rig"]["quality"] = TIERS[tier]
        file = encode(data)
        load(page, file)
        times = [[], []]
        errors = []
        seen = {}
        for i, (tick, frame) in enumerate(zip(WARMUP+PATH, native(game, file, WARMUP+PATH), strict=True)):
            screen = web(page, tick)
            words = list(map(int, frame[0].split()))
            assert words[:2] == [tick, tier]
            assert baseline.setdefault(tick, words[2:6]) == words[2:6]
            assert seen.setdefault(tick, (frame[2], screen[2])) == (frame[2], screen[2])
            errors.append(compare(frame,screen))
            if i >= len(WARMUP):
                times[0].append(frame[1])
                times[1].append(screen[1])
        print("path", game, TIERS[tier], "texture bytes", words[6], "max mean RGB difference",
              round(max(errors),4), "Linux / Chrome ms median p95 max", *map(elapsed,times), flush=True)


def download(page):
    with page.expect_download() as event:
        page.locator("#save").click()
    return event.value.path().read_bytes()


def variations(page, game):
    first = recipe(game)

    def frame(data, tick):
        load(page, data)
        linux = next(native(game,data,[tick]))
        screen = web(page,tick)
        compare(linux,screen)
        return linux[2], screen[2]

    def changed(data, field, value):
        project = json.loads(data)
        parts = field.split(".")
        node = project
        for key in parts[:-1]:
            node = node[key]
        node[parts[-1]] = value
        return encode(project)

    start = frame(first, 0)
    for field, value in [
        ("rig.deck.colour",0xff1033), ("rig.deck.normal",0), ("rig.deck.metal",1),
        ("rig.deck.rough",10), ("rig.paint.emission",350), ("rig.paint.normal",0),
        ("rig.fill.power",0), ("rig.key.yaw",15), ("rig.sky",0xff9c37),
        ("rig.film",False), ("rig.smooth",False), ("rig.bloom",0), ("left.show",False),
        ("right.x",0), ("rig.key.elevation",90)
    ]:
        result = frame(changed(first,field,value),0)
        for before, after in zip(start,result):
            diffs = sum(a != b for a,b in zip(before,after))
            assert diffs >= 9, (game,field,diffs)
            if field.startswith(("rig.deck", "rig.paint", "left", "right")):
                assert before[-1600:] == after[-1600:], (game,field,"upper rows changed")
    # Keep the pose and view fixed. Change one receiver without changing
    # any of the other surfaces. Coordinates use a top-left origin.
    flat = changed(changed(first,"rig.smooth",False),"rig.bloom",0)
    original = frame(flat,0)
    deck,paint = ((358,349),(262,251)) if game == 0 else ((281,372),(227,320))

    def region(point, width=25, height=25):
        x,y = point
        for row in range(113):
            if 0 <= 449-4*row-y+height//2 < height:
                for col in range(200):
                    if 0 <= 4*col+row%4-x+width//2 < width:
                        yield 4*(200*row+col)

    for key,affected,other in (("deck",deck,paint),("paint",paint,deck)):
        result = frame(changed(flat,"rig."+key+".colour",0xf01830),0)
        for a,b in zip(original,result):
            assert sum(a[i:i+3]!=b[i:i+3] for i in region(affected)) > 15
            assert all(a[i:i+3]==b[i:i+3] for i in region(other))

    if game == 0:
        # This unoccluded patch used to self-shadow as the light swept
        # past. Check that it is still deck and that every tap stays lit.
        patch = list(region((558,256),20,10))
        assert len(patch) == 10
        for tier in ("Standard","High"):
            enabled = changed(flat,"rig.quality",tier)
            off = changed(enabled,"rig.shadows",False)
            red = changed(off,"rig.deck.colour",0xff1033)
            for tick in (5,9,13):
                for a,b,c in zip(frame(enabled,tick),frame(off,tick),frame(red,tick)):
                    assert all(a[i:i+3]==b[i:i+3]!=c[i:i+3] for i in patch), (tier,tick)

    def isolated(distance,yaw):
        obj = json.loads(flat)
        obj["rig"]["swing"] = 0
        obj["rig"]["key"].update(yaw=yaw,elevation=60,distance=distance,power=109 if distance<100 else 2000)
        file = encode(obj)
        both = frame(file,0)
        results = []
        for name in ("left","right"):
            off = frame(changed(file,name+".cast",False),0)
            for a,b in zip(both,off):
                mask = {i//4 for i,(x,y) in enumerate(zip(a,b)) if y>x+2}
                assert len(mask) >= 3, (game,name,distance,yaw,len(mask))
                results.append(mask)
        return results

    near = isolated(42,-92)
    far = isolated(300,-92)
    moved = isolated(300,-55)
    assert all(len(a^b)>3 for a,b in zip(far,moved)), "no movement at fixed camera"
    print("caster samples",game,"near / far / moved",*[list(map(len,v)) for v in (near,far,moved)],flush=True)
    # Isolate one caster by switching only that object's shadow contribution.
    # With shadows off the tag must have no effect on the visible geometry.
    masks = []
    for tick in (0,60,120):
        enabled = frame(first,tick)
        disabled = frame(changed(first,"left.cast",False),tick)
        for a,b in zip(enabled,disabled):
            mask = {i//4 for i,(x,y) in enumerate(zip(a,b)) if y > x+3}
            assert len(mask) >= 3 and a[-1600:] == b[-1600:], (game,tick,len(mask))
            masks.append(mask)
    assert all(a != b for a,b in zip(masks,masks[2:]))
    dark = changed(first,"rig.shadows",False)
    assert frame(dark,0) == frame(changed(dark,"left.cast",False),0)
    # Empty passes still clear their targets. Only the scene and one
    # full-screen triangle should reach the vertex buffer.
    frame(changed(dark,"rig.bloom",0),0)
    counts = list(map(int,page.locator("canvas").get_attribute("data-frame").split()))
    assert counts[7] == 40*(counts[5]+3)
    assert frame(first,0) == start
    print("variants",game,"visible shadow samples per tick",list(map(len,masks)),flush=True)


def open_page(browser, game=0, **kwargs):
    p = browser.new_page(offline=True, **kwargs)
    p.set_default_timeout(10000)
    p.on("pageerror",lambda err: errors.append(str(err)))
    p.on("request",lambda req: errors.append(req.url[:80]) if req.url.startswith(("http:", "https:")) else None)
    p.goto(PAGE)
    expect(p.locator("canvas")).to_have_attribute("data-frame", re.compile(r"0 [123] .*"))
    if game:
        p.select_option("#game", index=game)
    return p


def editor(page):
    initial = download(page)
    start = web(page,8)
    page.locator("#rig-deck-metal").press("ArrowRight")
    changed = download(page)
    assert json.loads(changed)["rig"]["deck"]["metal"] == 49 and web(page,8)[2] != start[2]
    page.locator("#undo").click()
    assert download(page) == initial and web(page,8)[2] == start[2]
    load(page, changed)
    page.select_option("#game",index=1)
    assert download(page) == recipe(1)
    # Failed imports must keep the old selection, pixels and original file.
    for invalid in (changed, b"{}", b"x"*4097, b"\xff", recipe(1).replace(b'"rough":45',b'"rough":0')):
        page.locator("#file").set_input_files(dict(name="bad.json",mimeType="application/json",buffer=invalid))
        expect(page.locator("#notice")).to_have_class("warn")
        assert download(page) == recipe(1)
    page.select_option("#game",index=0)
    assert download(page) == changed and page.locator("#tick").input_value() == "8"
    # Deliver a valid but obsolete read after a new edit.
    page.evaluate("""() => {
        const original = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function () {
            const bytes = original.call(this)
            return new Promise(resolve => {
                window.finishRead = async () => resolve(await bytes)
                document.documentElement.dataset.pending = "file"
            })
        }
    }""")
    page.locator("#file").set_input_files(dict(name="old.json",mimeType="application/json",buffer=initial))
    expect(page.locator("html")).to_have_attribute("data-pending","file")
    page.locator("#rig-deck-rough").press("ArrowRight")
    latest = download(page)
    page.evaluate("() => window.finishRead()")
    assert download(page) == latest and latest not in (initial,changed)
    before = web(page,42)
    page.evaluate("""() => {
        window.loss = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        window.loss.loseContext()
    }""")
    expect(page.locator("#notice")).to_contain_text("Graphics paused")
    assert download(page) == latest
    page.evaluate("() => window.loss.restoreContext()")
    expect(page.locator("#notice")).to_contain_text("Graphics restored")
    assert download(page) == latest
    after = web(page,42)
    assert before[0] == after[0] and before[2] == after[2]
    page.locator("#reset").click()
    assert download(page) == initial
    page.locator("#play").click()
    expect(page.locator("#now")).not_to_have_text("42")
    page.locator("#play").click()
    expect(page.locator("#play")).to_have_attribute("aria-label","Play")
    print("Undo, save, import, stale read, recovery and playback passed",flush=True)


def failures(page):
    page.select_option("#quality","Direct")
    page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        const create = gl.createFramebuffer.bind(gl)
        window.refuse = 1
        gl.createFramebuffer = () => window.refuse-- > 0 ? null : create()
    }""")
    page.select_option("#quality","High")
    expect(page.locator("#notice")).to_contain_text("Using Standard")
    assert web(page,40)[0].split()[1] == "2"
    assert json.loads(download(page))["rig"]["quality"] == "High"
    page.evaluate("() => window.refuse = 9")
    page.select_option("#quality","Standard")
    assert web(page,40)[0].split()[1]=="2" and page.evaluate("window.refuse")==9
    page.select_option("#quality","Direct")
    page.select_option("#quality","Standard")
    expect(page.locator("#notice")).to_contain_text("Using Direct")
    page.get_by_role("button",name="Finish",exact=True).click()
    expect(page.locator("#rig-bloom")).to_be_disabled()
    expect(page.locator("#rig-smooth")).to_be_disabled()
    assert web(page,40)[0].split()[1] == "1"
    page.evaluate("() => window.refuse = 0")
    page.select_option("#quality","High")
    old = download(page)
    before = web(page,40)
    assert before[0].split()[1] == "3"
    # Refuse every lower tier. The working High renderer must survive.
    page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        gl.createProgram = () => null
    }""")
    page.select_option("#quality","Standard")
    expect(page.locator("#notice")).to_have_class("warn")
    assert download(page) == old and web(page,40)[2] == before[2]
    print("High to Standard, reuse, Direct fallback and total failure passed",flush=True)


def recovery(browser):
    page = browser.new_page(offline=True)
    page.on("pageerror",lambda e: errors.append(str(e)))
    # Lose the display while WebAssembly is loading, before opening a session.
    page.add_init_script("""(() => {
        const install = WebAssembly.instantiate
        WebAssembly.instantiate = async (...args) => {
            window.gl = document.querySelector("canvas").getContext("webgl2")
            window.loss = window.gl.getExtension("WEBGL_lose_context")
            window.loss.loseContext()
            return await install(...args)
        }
    })()""")
    page.goto(PAGE)
    expect(page.locator("#notice")).to_contain_text("Waiting for WebGL")
    page.evaluate("() => window.loss.restoreContext()")
    expect(page.locator("canvas")).to_have_attribute("data-frame",re.compile("0 3 .*"))
    page.locator("#rig-deck-metal").press("ArrowRight")
    before = web(page,77)
    saved = download(page)
    page.evaluate("""() => {
        const read = gl.getParameter.bind(gl)
        gl.getParameter = key => key === gl.DEPTH_BITS ? 16 : read(key)
        window.loss = gl.getExtension("WEBGL_lose_context")
        window.loss.loseContext()
    }""")
    expect(page.locator("#notice")).to_contain_text("Graphics paused")
    page.evaluate("() => window.loss.restoreContext()")
    expect(page.locator("#notice")).to_contain_text("24-bit depth")
    assert download(page) == saved
    page.evaluate("() => {delete gl.getParameter; gl.createProgram = () => null}")
    page.locator("#retry").click()
    expect(page.locator("#notice")).to_contain_text("allocate program")
    # The device can install and then fail on the first draw.
    page.evaluate("""() => {
        delete gl.createProgram
        const draw = gl.drawArrays.bind(gl)
        gl.drawArrays = (...args) => {
            delete gl.drawArrays
            draw(...args)
            gl.getError = () => {delete gl.getError; return gl.INVALID_OPERATION}
        }
    }""")
    page.locator("#retry").click()
    expect(page.locator("#notice")).to_contain_text("draw failed")
    assert download(page) == saved
    page.locator("#retry").click()
    expect(page.locator("#notice")).to_contain_text("Graphics restored")
    assert page.locator("#tick").input_value() == "77"
    assert download(page) == saved and web(page,77)[2] == before[2]
    page.locator("#undo").click()
    assert download(page) == recipe(0)
    page.close()
    print("Loss during startup, low depth, failed restoration and retry passed",flush=True)


def layout(browser,width,height,touch):
    page = open_page(browser, viewport=dict(width=width,height=height),has_touch=touch)
    def activate(selector):
        button = page.locator(selector)
        if touch:
            button.tap()
        else:
            button.press("Enter")
    def fits():
        assert page.evaluate("""() => {
            const box = e=>e.getBoundingClientRect()
            return document.documentElement.scrollWidth <= innerWidth &&
                [...document.querySelectorAll("input:not([hidden]),button,select")].every(e =>
                    box(e).x >= 0 && box(e).right <= innerWidth+0.1)
        }"""), (width,height)
    fits()
    activate("#next")
    assert page.locator("#now").inner_text() == "1"
    activate("#back")
    for tab, control in (("Lights","#rig-shadows"), ("Objects","#right-cast"), ("Finish","#rig-film")):
        activate("#tabs button:text-is('"+tab+"')")
        fits()
        if touch:
            page.locator(control).tap()
        else:
            page.locator(control).press("Space")
        expect(page.locator(control)).not_to_be_checked()
        activate("#undo")
        expect(page.locator(control)).to_be_checked()
    page.select_option("#quality","Direct")
    page.select_option("#game",index=1)
    assert page.locator("#quality").input_value()=="High"
    page.locator("summary").click()
    expect(page.locator("pre")).to_contain_text("Blood 0.0.25")
    fits()
    assert page.evaluate("() => document.documentElement.scrollHeight <= innerHeight || scrollY > 0")
    print("layout",width,height,"touch" if touch else "keyboard",flush=True)
    page.close()


def interactions(browser):
    recovery(browser)
    page = open_page(browser)
    editor(page)
    failures(page)
    page.close()
    for w,h,touch in ((1366,900,False), (901,645,False), (390,844,True), (320,568,True),
                      (568,320,True), (768,1024,True), (844,390,True)):
        layout(browser,w,h,touch)


if __name__ == "__main__":
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome",headless=True,chromium_sandbox=True)
        print("Chrome",browser.version,flush=True)
        for game in (0,1):
            page = open_page(browser,game)
            if game == 0:
                print(page.evaluate("""() => {
                    const gl=document.querySelector('canvas').getContext('webgl2')
                    const ext=gl.getExtension('WEBGL_debug_renderer_info')
                    return ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'WebGL 2'
                }"""),flush=True)
            path(page,game)
            variations(page,game)
            page.close()
        interactions(browser)
        browser.close()
    assert not errors, errors
