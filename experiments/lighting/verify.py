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
    const c = document.getElementById('view'), gl = c.getContext("webgl2")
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
    # The notice of the file before this one says the same.
    page.evaluate("() => { document.getElementById('notice').textContent = '' }")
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
    counts = list(map(int,page.locator("#view").get_attribute("data-frame").split()))
    assert counts[7] == 40*(counts[5]+3)
    assert frame(first,0) == start
    print("variants",game,"visible shadow samples per tick",list(map(len,masks)),flush=True)


def open_page(browser, game=0, **kwargs):
    p = browser.new_page(offline=True, **kwargs)
    p.set_default_timeout(10000)
    p.on("pageerror",lambda err: errors.append(str(err)))
    p.on("request",lambda req: errors.append(req.url[:80]) if req.url.startswith(("http:", "https:")) else None)
    p.goto(PAGE)
    expect(p.locator("#view")).to_have_attribute("data-frame", re.compile(r"0 [123] .*"))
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
        window.loss = document.getElementById("view").getContext("webgl2").getExtension("WEBGL_lose_context")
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
        const gl = document.getElementById("view").getContext("webgl2")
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
        const gl = document.getElementById("view").getContext("webgl2")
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
            window.gl = document.getElementById("view").getContext("webgl2")
            window.loss = window.gl.getExtension("WEBGL_lose_context")
            window.loss.loseContext()
            return await install(...args)
        }
    })()""")
    page.goto(PAGE)
    expect(page.locator("#notice")).to_contain_text("Waiting for WebGL")
    page.evaluate("() => window.loss.restoreContext()")
    expect(page.locator("#view")).to_have_attribute("data-frame",re.compile("0 3 .*"))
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


PIXELS = {0: [(0, 400, 225), (9, 262, 251), (9, 480, 260), (40, 130, 60), (120, 330, 380), (240, 700, 90)],
          1: [(0, 281, 372), (9, 227, 320), (60, 400, 330), (100, 470, 250), (120, 60, 400), (240, 640, 60)]}
PIXEL_TIMES = {}


def explained(game, data, tick, x, y, original=None):
    """Ask the Linux host about a pixel. Return the answer and its times."""
    with tempfile.TemporaryDirectory() as folder:
        files = []
        for name, content in (("trial", data), ("original", original or data)):
            files.append(Path(folder) / name)
            files[-1].write_bytes(content)
        run = subprocess.run([ROUTE, str(game), files[0], "--pixel", str(tick), str(x), str(y), files[1]],
                             env=ENV, capture_output=True, timeout=90)
    assert run.returncode == 0, run.stderr.decode()
    times = next(line for line in run.stderr.decode().splitlines() if line.startswith("inspect "))
    return json.loads(run.stdout), list(map(float, times.split()[1:]))


def asked(page, tick, x, y):
    """Ask the page. Use its own controls and its own saved answer."""
    page.get_by_role("button", name="Pixel", exact=True).click()
    page.locator("#tick").fill(str(tick))
    page.locator("#pixel-x").fill(str(x))
    page.locator("#pixel-y").fill(str(y))
    page.locator("#pixel-y").press("Tab")
    page.locator("#inspect").click()
    with page.expect_download() as event:
        page.get_by_role("button", name="Save this answer").click()
    found = json.loads(event.value.path().read_bytes())
    assert [found["evidence"][k] for k in ("boundary", "x", "y")] == [tick, x, y]
    return found["evidence"], found["cost"]


def colours(answer):
    """Take out the device colours and what is counted from them. All else must be the same on both hosts."""
    found = [answer[side].pop("colour") for side in ("original", "trial")]
    for side in ("original", "trial"):
        found += [item.pop("colour") for item in answer[side]["without"]]
    return found, answer.pop("change")


def near(a, b, most=6):
    return all(abs((a >> n & 255) - (b >> n & 255)) <= most for n in (0, 8, 16))


def pixels(page, game):
    """The same pixels on both hosts, and a check of the owners that does not use the triangle numbers."""
    first = recipe(game)
    load(page, first)
    trial = json.loads(first)
    trial["rig"]["key"]["power"] //= 2
    trial["right"]["x"] += 30
    trial = encode(trial)
    times, gap = [], 0
    for tick, x, y in PIXELS[game]:
        load(page, trial)
        before = web(page, tick)
        a, cost = explained(game, trial, tick, x, y, first)
        b, seen = asked(page, tick, x, y)
        # Chrome times each of these draws with its readback, so add both on Linux.
        times.append((cost[:3]+[cost[3]+cost[4]], [seen[k] for k in ("draw", "read", "steps", "step")]))
        (left, changed), (right, moved) = colours(a), colours(b)
        assert a == b, (game, tick, x, y, a, b)
        assert len(left) == len(right) and all(near(m, n) for m, n in zip(left, right)), (tick, x, y, left, right)
        # Two hosts can round a colour that is hardly different, so a count can differ a little.
        gap = max(gap, abs(changed["pixels"]-moved["pixels"]))
        assert abs(changed["pixels"]-moved["pixels"]) < 1000 and abs(changed["most"]-moved["most"]) <= 6, (changed, moved)
        for group in ("owner", "others"):
            assert changed[group]["pixels"] == moved[group]["pixels"] and abs(changed[group]["changed"]-moved[group]["changed"]) <= 30, (changed, moved)
        ours, theirs = ({(o["kind"], o["id"]): o for o in c["owners"]} for c in (changed, moved))
        for key in ours.keys() | theirs.keys():
            m, n = ours.get(key), theirs.get(key)
            # An owner that only one host lists has hardly a changed pixel.
            assert abs((m or dict(changed=0))["changed"]-(n or dict(changed=0))["changed"]) < 1000 and (m and n or (m or n)["changed"] < 40), (key, m, n)
            assert not (m and n) or abs(m["pixels"]-n["pixels"]) < 200, (key, m, n)
        states = [layer["state"] for layer in a["trial"]["layers"]]
        assert states[0] == "Front" and "Front" not in states[1:] and states
        assert a["maker"] == (None if tick == 0 else dict(a["maker"], tick=tick-1))
        # The question leaves the ordinary frame as it was.
        assert web(page, tick) [::2] == before[::2]
    PIXEL_TIMES[game] = times
    # Draw each crate over a frame without it. Only its own pixels may change, and
    # nearly all of them must. Without filters no pixel takes anything from others.
    flat = json.loads(first)
    flat["rig"].update(smooth=False, bloom=0)
    for name, label in (("left", "Cargo A"), ("right", "Cargo B")):
        with_it, without = (json.loads(encode(flat)) for _ in range(2))
        with_it[name]["cast"] = False
        without[name]["show"] = False
        for tick in (0, 120):
            e, _ = explained(game, encode(with_it), tick, 400, 225, encode(without))
            (owner,) = e["change"]["owners"]
            assert owner["owner"] == label and owner["pixels"]*.97 < owner["changed"] == e["change"]["pixels"], (game, tick, owner)
    print("pixels", game, "same evidence on both hosts at", len(PIXELS[game]), "pixels. Counts of changed pixels differ by at most", gap, flush=True)


def missing(game, good, bad, tick):
    """Find a pixel that the fault changed a lot. Return its place from the top left."""
    a, b = (next(native(game, data, [tick]))[2] for data in (good, bad))
    at = max(range(22600), key=lambda i: sum(abs(a[4*i+k]-b[4*i+k]) for k in range(3)))
    row, col = divmod(at, 200)
    return 4*col+row % 4, 449-4*row


def repairs(page):
    """Two faults. Follow each pixel to what made it, repair that and look again."""
    for game, tick in ((0, 9), (1, 60)):
        page.select_option("#game", index=game)
        good = json.loads(recipe(game))
        good["rig"].update(smooth=False, bloom=0)
        bad = json.loads(encode(good))
        if game == 0:
            bad["rig"]["paint"]["colour"] = 0xff00ff
        else:
            bad["left"]["cast"] = False
        good, bad = encode(good), encode(bad)
        x, y = missing(game, good, bad, tick)
        load(page, good)
        page.get_by_role("button", name="Pixel", exact=True).click()
        page.get_by_role("button", name="Compare later edits with these settings").click()
        load(page, bad)
        e, _ = asked(page, tick, x, y)
        assert e["original"]["colour"] != e["trial"]["colour"] and e["change"]["owner"]["changed"] > 0
        expect(page.locator(".verdict")).to_contain_text("Different by up to")
        if game == 0:
            assert e["trial"]["coat"]["colour"] == 0xff00ff and e["trial"]["layers"][0]["material"] == "Cargo paint"
            page.get_by_role("button", name="Edit cargo paint").click()
            expect(page.locator("#rig-paint-colour")).to_be_focused()
            page.locator("#rig-paint-colour").fill("#f29e46")
        else:
            # The pixel is on the lift, and the fault is in the crate beside it.
            assert e["trial"]["layers"][0]["owner"].startswith("Lift")
            assert dict(owner="Cargo A", kind=100, id=1, casts=False) in e["trial"]["key"]["between"]
            assert dict(owner="Cargo A", kind=100, id=1, casts=True) in e["original"]["key"]["between"]
            page.get_by_role("button", name="Cargo A, which casts no shadow").click()
            expect(page.locator("#left-cast")).to_be_focused()
            page.locator("#left-cast").press("Space")
        assert download(page) == good
        after, _ = asked(page, tick, x, y)
        expect(page.locator(".verdict")).to_have_text("The same colour in both.")
        assert after["change"]["pixels"] == 0 and after["trial"] == after["original"] == e["original"]
        # Now against the fault: the repair changes that surface and no other one.
        load(page, bad)
        page.get_by_role("button", name="Pixel", exact=True).click()
        page.get_by_role("button", name="Compare later edits with these settings").click()
        load(page, good)
        fixed, _ = asked(page, tick, x, y)
        owners = {item["owner"]: item["changed"] for item in fixed["change"]["owners"]}
        # A crate also casts a shadow on its own bands.
        allowed = ("Cargo A", "Cargo B") if game == 0 else ("Cargo A", "Lift")
        assert owners and all(name.startswith(allowed) for name in owners), owners
        assert fixed["change"]["pixels"] == e["change"]["pixels"], "The repair changed other pixels than the fault"
        assert fixed["trial"]["colour"] == e["original"]["colour"] != fixed["original"]["colour"]
        # A pixel of another surface close to it stays the same.
        other = (x, max(y-120, 0))
        calm, _ = asked(page, tick, *other)
        assert calm["trial"]["colour"] == calm["original"]["colour"]
        page.get_by_role("button", name="Compare with the first settings").click()
        print("repair", game, "pixel", (x, y), "changed", owners, flush=True)


def grazing(game):
    """A low lamp and a strong normal map. What the answer says about the lamp has to agree with a draw without it."""
    data = json.loads(recipe(game))
    data["rig"].update(smooth=False, bloom=0, shadows=False)
    data["rig"]["key"].update(elevation=8, power=max(data["rig"]["key"]["power"], 400))
    files = {}
    for strength in (200, 0):
        for surface in ("deck", "paint"):
            data["rig"][surface].update(normal=2, strength=strength)
        files[strength] = encode(data)

    compared = set()

    def facing(strength, x, y):
        side = explained(game, files[strength], 9, x, y)[0]["trial"]
        if side["coat"]["section"] not in ("rig.deck", "rig.paint") or side["key"]["beam"] < 200:
            return None
        assert (side["texel"] is None) == (strength == 0)
        cosine = side["key"]["facing"]
        # Close to edge on, the lamp can change less than one step of a colour.
        if cosine <= 0 or cosine > 60:
            lit = next(w["colour"] for w in side["without"] if w["input"] == "Key light") != side["colour"]
            assert lit == (cosine > 0), (game, x, y, strength, cosine)
            compared.add((x, y, strength))
        # The ribs are where the texel leans. All other texels look straight up.
        return cosine, side["texel"] and side["texel"]["value"] >> 8 != 0x8080

    flat = leans = turned = 0
    for x, y in ((x, y) for x in range(150, 700, 37) for y in range(200, 440, 31)):
        bent = facing(200, x, y)
        if bent is None:
            continue
        if not bent[1]:
            flat += 1
            continue
        leans += 1
        turned += (bent[0] > 0) != (facing(0, x, y)[0] > 0)
        if leans > 5 and turned > 1:
            break
    assert flat > 5 and leans > 1 and turned > 0 and len(compared) > 15, (flat, leans, turned, compared)
    print("grazing", game, len(compared), "answers agree with a draw without the lamp. The normal map turns", turned, "of", leans, "pixels on a rib to or from it", flush=True)


def sides(page):
    """Each side has its own quality, glow, triangles and place in the recording."""
    for game in (0, 1):
        page.select_option("#game", index=game)
        high = recipe(game)
        low = json.loads(high)
        low["rig"]["quality"] = "Direct"
        low = encode(low)
        # What ordinary frames of both qualities say, without the inspector.
        tick = 9
        frames = [next(native(game, data, [tick]))[2] for data in (high, low)]
        for original, trial in ((high, low), (low, high)):
            a, _ = explained(game, trial, tick, 400, 225, original)
            load(page, original)
            page.get_by_role("button", name="Pixel", exact=True).click()
            page.get_by_role("button", name="Compare later edits with these settings").click() if original == low else None
            load(page, trial)
            before = web(page, tick)
            b, _ = asked(page, tick, 400, 225)
            for e in (a, b):
                names = {high: "High", low: "Direct"}
                assert [e[s]["tier"] for s in ("original", "trial")] == [names[original], names[trial]] and e["change"]["pixels"] > 20000
                assert len(e["original"]["passes"]) != len(e["trial"]["passes"])
            expect(page.locator(".tiers")).to_contain_text(f"Original in {names[original]}, trial in {names[trial]}")
            # The same number of different pixels as in the small ordinary frames, which have every fourth one.
            differs = sum(frames[0][4*i:4*i+3] != frames[1][4*i:4*i+3] for i in range(22500))
            assert abs(a["change"]["pixels"]/360000-differs/22500) < .03, (a["change"]["pixels"], differs)
            assert web(page, tick)[::2] == before[::2]
            if original == low:
                page.get_by_role("button", name="Compare with the first settings").click()
        # The bands of a crate glow, and no setting of the rig can turn that off.
        load(page, high)
        found = next((e for e in (explained(game, high, tick, x, y)[0] for x, y in glowing(game, high, tick)) if e["trial"]["coat"]["emission"] == 380), None)
        assert found and found["trial"]["layers"][0]["material"] == "Glowing paint"
        dark = next(w["colour"] for w in found["trial"]["without"] if w["input"] == "Emission")
        bright = found["trial"]["colour"]
        assert sum(bright >> n & 255 for n in (0, 8, 16)) > sum(dark >> n & 255 for n in (0, 8, 16))+20, (hex(bright), hex(dark))
        outline(page, game, high)
        entity(page, game, high)
    print("Both qualities, glow, outlines and recorded objects passed", flush=True)


def glowing(game, data, tick):
    """Places that change when the crates go, the brightest first."""
    bare = json.loads(data)
    bare["left"]["show"] = bare["right"]["show"] = False
    a, b = (next(native(game, d, [tick]))[2] for d in (data, encode(bare)))
    spots = [i for i in range(22500) if sum(abs(a[4*i+k]-b[4*i+k]) for k in range(3)) > 60]
    for i in sorted(spots, key=lambda i: -sum(a[4*i:4*i+3]))[:40]:
        row, col = divmod(i, 200)
        yield 4*col+row % 4, 449-4*row


def marked(page, colour):
    """The box around all pixels of one colour in the marks."""
    return page.evaluate("""([r,g,b]) => {
        const c = document.getElementById("marks"), d = c.getContext("2d").getImageData(0,0,800,450).data, at = [800,450,-1,-1]
        for (let i=0;i<d.length;i+=4) if (d[i] === r && d[i+1] === g && d[i+2] === b && d[i+3] === 255) {
            const x = i/4%800, y = Math.floor(i/3200)
            at[0] = Math.min(at[0],x); at[1] = Math.min(at[1],y); at[2] = Math.max(at[2],x); at[3] = Math.max(at[3],y)
        }
        return at[2]<0 ? null : at
    }""", colour)


def outline(page, game, first):
    """Cargo A goes, so Cargo B has other triangles in the trial. Its outline stays on it."""
    trial = json.loads(first)
    trial["left"]["show"] = False
    trial = encode(trial)
    load(page, trial)
    spot = next(((x, y) for x, y in glowing(game, trial, 9) if explained(game, trial, 9, x, y)[0]["trial"]["layers"][0]["owner"] == "Cargo B"), None)
    assert spot
    e, _ = asked(page, 9, *spot)
    a, b = e["spans"]
    assert e["trial"]["layers"][0]["owner"] == "Cargo B" and a["triangles"] == b["triangles"] > 0 and a["first"] == b["first"]+a["triangles"]
    page.get_by_role("button", name="Outline Cargo B").click()
    places = []
    for view in ("trial", "original"):
        page.locator(f"[data-view={view}]").click()
        places.append(marked(page, [105, 255, 210]))
    assert places[0] and places[1] and all(abs(m-n) < 12 for m, n in zip(*places)), places
    # An object that is only in the trial has no outline in the original.
    load(page, first)
    page.get_by_role("button", name="Pixel", exact=True).click()
    bare = json.loads(first)
    bare["right"]["show"] = False
    load(page, encode(bare))
    page.get_by_role("button", name="Compare later edits with these settings").click()
    load(page, first)
    e, _ = asked(page, 9, *spot)
    if e["trial"]["layers"][0]["owner"] == "Cargo B":
        assert e["spans"][0] == dict(first=0, triangles=0)
        page.locator("[data-view=trial]").click()
        page.get_by_role("button", name="Outline Cargo B").click()
        assert marked(page, [105, 255, 210])
        page.locator("[data-view=original]").click()
        assert not marked(page, [105, 255, 210])
    page.get_by_role("button", name="Compare with the first settings").click()


# A pixel of the courier at tick 130, and one of the pilot at tick 60.
ENTITY = {0: (680, 55), 1: (183, 290)}


def entity(page, game, first):
    """From a pixel to the recorded object, and along its recording."""
    load(page, first)
    name, tick = (("Courier", 130), ("Pilot", 60))[game]
    spot = ENTITY[game]
    e, _ = asked(page, tick, *spot)
    assert e["entity"]["owner"] == e["trial"]["layers"][0]["owner"] == name
    # A turbine and the sky behind it are not in the recording.
    if game == 1:
        for x, y, what in ((330, 250, "Harbour scenery"), (500, 30, "Sky")):
            scenery, _ = explained(game, first, tick, x, y)
            assert scenery["trial"]["layers"][0]["owner"] == what and scenery["entity"] is None
    page.get_by_role("button", name="Select "+name, exact=True).click()
    panel = page.locator("#selected")
    expect(panel).to_contain_text("Selected: "+name)
    expect(panel).to_contain_text(f"{tick}, made by tick {tick-1}")
    metres = lambda v: ", ".join(f"{v[k]/36000:.3f}" for k in "xyz")
    expect(panel).to_contain_text(metres(e["entity"]["lo"])+" to "+metres(e["entity"]["hi"]))
    box = marked(page, [255, 210, 74])
    assert box and box[0] <= spot[0] <= box[2] and box[1] <= spot[1] <= box[3], (box, spot)
    # It stays selected at other ticks, and its motion begins and ends somewhere.
    for link in panel.get_by_role("button", name="Boundary").all_inner_texts():
        page.locator("#selected").get_by_role("button", name=link).click()
        at = int(link.split()[1].rstrip(","))
        assert page.locator("#tick").input_value() == str(at)
        expect(panel).to_contain_text(f"{at}, made by tick {at-1}")
        facts = page.locator("#view").get_attribute("data-frame").split()[2:5]
        if game == 0 or at:
            assert marked(page, [255, 210, 74]), facts
        page.locator("#tick").fill(str(tick))
    assert page.evaluate("() => { const t = performance.now(); for (let i=0;i<5;i++) document.querySelector('#tick').dispatchEvent(new Event('input')); return (performance.now()-t)/5 }") < 400
    page.get_by_role("button", name="Clear selection").click()
    expect(panel).to_have_count(0)
    assert not marked(page, [255, 210, 74])


def optional(page):
    """Nothing extra runs before the first question or after the tab closes."""
    page.select_option("#game", index=0)
    page.locator("#reset").click() if page.locator("#reset").is_enabled() else None
    page.evaluate("""() => {
        const gl = document.getElementById("view").getContext("webgl2")
        window.calls = {}
        for (const name of ["drawArrays", "readPixels", "createProgram", "deleteProgram", "createTexture"]) {
            const original = gl[name].bind(gl)
            window.calls[name] = 0
            gl[name] = (...args) => { window.calls[name]++; return original(...args) }
        }
    }""")

    def count(action):
        page.evaluate("() => { for (const k in window.calls) window.calls[k] = 0 }")
        action()
        return page.evaluate("() => window.calls")

    def seek(tick):
        page.locator("#tick").fill(str(tick))

    plain = dict(drawArrays=4, readPixels=0, createProgram=0, deleteProgram=0, createTexture=0)
    page.get_by_role("button", name="Surfaces", exact=True).click()
    assert count(lambda: seek(20)) == plain
    assert count(lambda: page.get_by_role("button", name="Pixel", exact=True).click()) == dict(plain, drawArrays=0)
    assert count(lambda: seek(21)) == plain
    # This deck faces the key, so its answer also says what draws shadows.
    for axis, value in (("x", 400), ("y", 225)):
        page.locator("#pixel-" + axis).fill(str(value))
    calls = count(lambda: page.locator("#inspect").click())
    assert calls["createProgram"] == 1 and calls["createTexture"] == 0 and calls["readPixels"] > 8
    # A second question needs no second program.
    assert count(lambda: page.locator("#inspect").click())["createProgram"] == 0
    # A new tick and an edit take the old answer away.
    expect(page.locator(".pair")).to_have_count(1)
    assert count(lambda: seek(22)) == plain
    expect(page.locator(".pair")).to_have_count(0)
    expect(page.locator("#inspect")).to_have_text("Inspect again")
    page.locator("#inspect").click()
    page.select_option("#quality", "Direct")
    expect(page.locator(".pair")).to_have_count(0)
    # The original is still in High, and that has four programs of its own.
    assert count(lambda: page.locator("#inspect").click())["createProgram"] == 4
    assert count(lambda: page.locator("#inspect").click())["createProgram"] == 0
    expect(page.locator("#controls")).to_contain_text("This quality or these settings draw none")
    page.locator("#undo").click()
    calls = count(lambda: page.locator("#inspect").click())
    assert (calls["createProgram"], calls["deleteProgram"]) == (0, 4)
    page.select_option("#quality", "Direct")
    page.locator("#inspect").click()
    page.locator("#undo").click()
    assert count(lambda: page.get_by_role("button", name="Finish", exact=True).click())["deleteProgram"] == 5
    page.get_by_role("button", name="Pixel", exact=True).click()
    expect(page.locator(".pair")).to_have_count(0)
    expect(page.locator("#inspect")).to_have_text("Inspect again")
    page.get_by_role("button", name="Finish", exact=True).click()
    assert count(lambda: seek(23)) == plain
    # The cursor leaves the pixel of the answer. Its pictures stay around that pixel.
    page.get_by_role("button", name="Pixel", exact=True).click()
    page.locator("#inspect").click()
    squares = lambda: page.evaluate("() => [...document.querySelectorAll('.pair canvas')].map(c => c.toDataURL()+c.getAttribute('aria-label'))")
    first = squares()
    page.locator("#view").focus()
    for _ in range(3):
        page.keyboard.press("Shift+ArrowUp")
    page.locator("[data-view=original]").click()
    assert page.locator("#pixel-y").input_value() == "195" and squares() == first and "around 400, 225" in first[0]
    expect(page.locator("#controls")).to_contain_text("Pixel 400, 225")
    page.locator("#inspect").click()
    assert squares() != first and "around 400, 195" in squares()[0]
    # The original asks for High and the device refuses it once. All draws of this
    # question then use Standard, and nothing is installed again for them.
    page.locator("#undo").click() if page.locator("#undo").is_enabled() else None
    page.select_option("#quality", "Direct")
    page.evaluate("""() => {
        const gl = document.getElementById("view").getContext("webgl2"), create = gl.createFramebuffer.bind(gl)
        window.refuse = 1
        window.targets = 0
        gl.createFramebuffer = () => { window.targets++; return window.refuse-- > 0 ? null : create() }
    }""")
    programs = count(lambda: page.locator("#inspect").click())["createProgram"]
    expect(page.locator(".tiers")).to_contain_text("Original in Standard, trial in Direct")
    expect(page.locator(".tiers")).to_contain_text("The original asks for High")
    assert programs <= 7 and page.evaluate("window.targets") <= 4, (programs, page.evaluate("window.targets"))
    # The next question tries High again.
    page.locator("#inspect").click()
    expect(page.locator(".tiers")).to_contain_text("Original in High, trial in Direct")
    page.locator("#undo").click()
    # The settings of an answer come back, and the device refuses their quality now.
    page.locator("#inspect").click()
    expect(page.locator(".pair")).to_have_count(1)
    page.select_option("#quality", "Direct")
    page.evaluate("() => { window.refuse = 1 }")
    page.locator("#undo").click()
    assert web(page, int(page.locator("#tick").input_value()))[0].split()[1] == "2"
    expect(page.locator(".pair")).to_have_count(0)
    expect(page.locator("#controls")).to_contain_text("An edit cleared the last answer.")
    page.locator("#inspect").click()
    expect(page.locator(".tiers")).to_contain_text("The trial asks for High")
    page.select_option("#quality", "Direct")
    page.locator("#undo").click()
    expect(page.locator(".pair")).to_have_count(0)
    page.get_by_role("button", name="Finish", exact=True).click()
    # A file that is no good changes nothing, so the answer stays and can be saved.
    page.get_by_role("button", name="Pixel", exact=True).click()
    page.locator("#inspect").click()

    def saved():
        with page.expect_download() as found:
            page.get_by_role("button", name="Save this answer").click()
        return Path(found.value.path()).read_bytes()
    answer = saved()
    for invalid in (b"{}", recipe(1 - int(page.locator("#game").evaluate("x => x.selectedIndex")))):
        page.locator("#file").set_input_files(dict(name="bad.json", mimeType="application/json", buffer=invalid))
        expect(page.locator("#notice")).to_have_class("warn")
        assert page.locator(".pair").count() == 1 and saved() == answer
        page.evaluate("() => { document.getElementById('notice').className = '' }")
    # A good edit without a frame after it leaves no answer that is gone.
    page.evaluate("""() => {
        const gl = document.getElementById("view").getContext("webgl2"), draw = gl.drawArrays, error = gl.getError
        gl.drawArrays = (...args) => { draw(...args); gl.getError = () => gl.OUT_OF_MEMORY }
        window.mend = () => { gl.drawArrays = draw; gl.getError = error }
    }""")
    page.select_option("#quality", "Standard")
    expect(page.locator("#notice")).to_have_class("warn")
    expect(page.get_by_role("button", name="Save this answer")).to_have_count(0)
    expect(page.get_by_role("button", name="Compare later edits with these settings")).to_have_count(1)
    expect(page.locator("#controls")).to_contain_text("An edit cleared the last answer.")
    page.evaluate("() => window.mend()")
    page.locator("#undo").click()
    page.get_by_role("button", name="Finish", exact=True).click()
    # A device that refuses the second program loses only the answer.
    before = web(page, 24)
    page.get_by_role("button", name="Pixel", exact=True).click()
    page.evaluate("() => { window.gl2 = document.getElementById('view').getContext('webgl2'); window.make = gl2.createProgram; gl2.createProgram = () => null }")
    page.locator("#inspect").click()
    expect(page.locator("#notice")).to_have_class("warn")
    expect(page.locator(".pair")).to_have_count(0)
    assert web(page, 24)[::2] == before[::2]
    page.evaluate("() => { gl2.createProgram = window.make }")
    page.locator("#inspect").click()
    expect(page.locator(".pair")).to_have_count(1)
    expect(page.locator("#notice")).to_have_text("")
    # Lose the device with an answer on the screen.
    page.evaluate("() => { window.loss = gl2.getExtension('WEBGL_lose_context'); window.loss.loseContext() }")
    expect(page.locator("#notice")).to_contain_text("Graphics paused")
    page.evaluate("() => window.loss.restoreContext()")
    expect(page.locator("#notice")).to_contain_text("Graphics restored")
    expect(page.locator(".pair")).to_have_count(0)
    page.locator("#inspect").click()
    expect(page.locator(".pair")).to_have_count(1)
    print("An inspection costs nothing before or after it. Refusal and loss passed", flush=True)


def costs():
    """Draws and readbacks apart. Each row has medians in milliseconds."""
    for game, rows in PIXEL_TIMES.items():
        for host, values in zip(("Linux", "Chrome"), zip(*rows)):
            a = [median(column) for column in zip(*values)]
            print(f"cost {game} {host}: 4 pictures drawn {a[0]:.1f}, read {a[1]:.1f}, then {a[2]:.0f} draws with a pixel read after each {a[3]:.1f}", flush=True)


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
    activate("#tabs button:text-is('Pixel')")
    fits()
    view = page.locator("#view")
    view.scroll_into_view_if_needed()
    box = view.bounding_box()
    scale = min(box["width"]/800, box["height"]/450)
    corner = (box["width"]-800*scale)/2, (box["height"]-450*scale)/2
    if touch:
        view.tap(position=dict(x=corner[0]+300.5*scale, y=corner[1]+200.5*scale))
        where = (300, 200)
    else:
        view.focus()
        for key in ("ArrowLeft", "ArrowUp", "Shift+ArrowRight", "Shift+ArrowDown", "Enter"):
            view.press(key)
        where = (409, 234)
    expect(page.locator(".pair")).to_have_count(1)
    # A finger covers less than one picture pixel only on a large screen.
    found = [int(page.locator("#pixel-"+k).input_value()) for k in "xy"]
    assert all(abs(a-b) <= (2 if touch else 0) for a, b in zip(found, where)), (found, where)
    assert page.locator("#now").inner_text() == "0", "The arrow keys moved the recording"
    for name in ("Original", "Difference", "Trial"):
        activate(f".views button:text-is('{name}')")
        expect(page.locator(f".views button:text-is('{name}')")).to_have_attribute("aria-pressed", "true")
    activate("button:text-matches('^Outline')")
    expect(page.locator("button:text-is('Hide outline')")).to_have_count(1)
    fits()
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
    page = open_page(browser)
    repairs(page)
    sides(page)
    optional(page)
    page.close()
    costs()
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
                    const gl=document.getElementById('view').getContext('webgl2')
                    const ext=gl.getExtension('WEBGL_debug_renderer_info')
                    return ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'WebGL 2'
                }"""),flush=True)
            path(page,game)
            variations(page,game)
            pixels(page,game)
            grazing(game)
            page.close()
        interactions(browser)
        browser.close()
    assert not errors, errors
