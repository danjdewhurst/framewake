"""Compare Wasm images to native framebuffers. No requests except the HTML."""
import base64
import hashlib
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

from host import PIXELS, WORDS, c, load, pack, render, replace
from test_preview import FITTED_BEACON
from verify import check_reimport, identity_edits


def fitted_buffers(lib, data):
    lib.asset_view_fit.argtypes = lib.asset_view.argtypes
    lib.asset_view_fit.restype = c.c_bool
    pixels, depth = (c.c_uint32*PIXELS)(), (c.c_double*PIXELS)()
    assert lib.asset_view_fit(data, len(data), pixels, PIXELS, depth, PIXELS)
    assert not lib.blood_last_trap_code()
    return bytes(pixels), bytes(depth)


def read_rgba(page, *, canvas):
    encoded = page.evaluate("""canvas => {
        const rgba = canvas ? context.getImageData(0,0,640,448).data
                            : new Uint8Array(api.memory.buffer,image,count*4)
        let raw = ''
        for (let i=0;i<rgba.length;i+=8192) raw+=String.fromCharCode(...rgba.subarray(i,i+8192))
        return btoa(raw)
    }""", canvas)
    return base64.b64decode(encoded)


out = Path(sys.argv[1]).resolve()
# Use the original page format as an independent check of the Blood packer.
page_source = Path(__file__).with_name("page.html").read_text(encoding="utf-8")
for key, name in [("WASM", "view.wasm"), ("ORIGINAL", "original.pack"), ("VISUAL", "visual.pack")]:
    page_source = page_source.replace("@" + key + "@", base64.b64encode((out/name).read_bytes()).decode("ascii"))
assert (out/"deck.html").read_bytes() == page_source.encode("utf-8")

lib = load(out)
live = (c.c_int32*WORDS)()
expected = []
original, visual, trial = [pack(out/(name+".pack")) for name in ("original", "visual", "trial")]
edits = identity_edits(out)
beacon = pack(out/"beacon.pack")
native, beacon_image = check_reimport(lib, original, visual, trial, edits, beacon)
for candidate in (original, visual):
    replace(lib, live, candidate)
    expected.append(render(lib, live))
assert expected[0] != expected[1]
url = (out / "deck.html").as_uri()
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
    print("Chrome", browser.version)
    page = browser.new_page(offline=True, viewport={"width": 840, "height": 660}, has_touch=True)
    page.set_default_timeout(5000)
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: requests.append(request.url))
    page.goto(url)
    button = page.get_by_role("button")
    for index, action in enumerate(("load", "click", "keyboard", "touch")):
        if action == "click":
            button.click()
        elif action == "keyboard":
            button.press("Enter")
        elif action == "touch":
            page.set_viewport_size({"width": 360, "height": 480})
            button.tap()
        assert page.locator("output").inner_text() == ("Revised" if index%2 else "Original")+" pointer"
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
        assert read_rgba(page, canvas=True) == expected[index%2], action
        if action == "touch":
            # Capture the resting button after Chrome's native tap highlight fades.
            page.wait_for_function("t => performance.now()-t >= 500", arg=page.evaluate("performance.now()"))
        if index in (0, 3):
            page.screenshot(path=out / ("chrome.png" if index == 0 else "mobile.png"))
    fixtures = dict(original=original, visual=visual, trial=trial, beacon=beacon, **edits)
    encoded = {name: base64.b64encode(data).decode() for name, data in fixtures.items()}
    actual = page.evaluate("""({encoded, size}) => {
        const words = (p,n) => new Int32Array(api.memory.buffer,p,n)
        const equal = (a,b) => a.length === b.length && a.every((x,i) => x === b[i])
        const check = (ok,label) => { if (!ok) throw Error(label) }
        const inputs = {}
        for (const [name,text] of Object.entries(encoded)) {
            const data = bytes(text)
            const ptr = allocate(data.length)
            new Uint8Array(api.memory.buffer,ptr,data.length).set(data)
            inputs[name] = [ptr,data.length/4]
        }
        const {original,visual,trial,beacon} = inputs
        check(equal(words(...packs[0]),words(...original)), "embedded original")
        check(equal(words(...packs[1]),words(...visual)), "embedded visual")
        const current = allocate(4*size), fresh = allocate(4*size)
        const scratch = allocate(4*original[1])
        const saved = words(...original).slice()
        const accept = (dest,source) => {
            check(api.asset_replace(dest,size,...source) === 0, "replacement")
            check(equal(words(dest,source[1]),words(...source)), "loaded bytes")
        }
        const reject = (source,code,label) => {
            const before = words(current,size).slice()
            check(api.asset_replace(current,size,...source) === code, label)
            check(equal(words(current,size),before), label+" changed live storage")
        }
        words(current,size).fill(0)
        words(current,size)[size-1] = 123
        reject(original,13,"dirty tail with zero header")
        words(current,size).fill(0)
        accept(current,original)
        reject(beacon,5,"unrelated beacon scene")
        words(current,size).fill(123,original[1])
        words(current,size)[original[1]-1] = -1
        reject(visual,13,"invalid live index")
        words(current,size)[original[1]-1] = saved.at(-1)
        for (const name of ["changed","added","removed"]) {
            check(api.asset_validate(...inputs[name]) === 0, "invalid fixture "+name)
            reject(inputs[name],5,name)
        }
        words(scratch,original[1]).set(saved)
        words(scratch,original[1])[original[1]-1] = -1
        reject([scratch,original[1]],10,"invalid candidate index")

        function run(scene,swap=false) {
            const state = allocate(16), history = []
            words(state,4).set([0,36000,0,0])
            for (let tick=1;tick<=600;tick++) {
                if (swap && tick===13) accept(scene,visual)
                check(api.asset_step(scene,words(scene,2)[1],state,4), "step "+tick)
                history.push(Array.from(words(state,4)))
            }
            return history
        }
        const baseline = run(original[0])
        const revised = run(current,true)
        const ids = ptr => {
            const data = words(ptr,words(ptr,2)[1])
            return [data[2], ...Array.from({length:data[9]},(_,i) => data[1035+14*i])]
        }
        check(equal(ids(current),ids(trial[0])) && equal(ids(current),ids(original[0])), "trial IDs")
        reject(trial,14,"collision only")
        const before = words(current,size).slice()
        words(fresh,size).fill(0)
        accept(fresh,trial)
        const approved = run(fresh)
        check(equal(words(current,size),before) && equal(words(...original),saved), "trial isolation")
        const beaconLive = allocate(4*size)
        words(beaconLive,size).fill(0)
        accept(beaconLive,beacon)
        check(api.asset_view(beaconLive,beacon[1],image,count,depth,count), "beacon view")
        const pixels = new Uint8ClampedArray(api.memory.buffer,image,count*4)
        context.putImageData(new ImageData(pixels,640,448),0,0)
        return [baseline,revised,approved,run(beaconLive)]
    }""", {"encoded": encoded, "size": WORDS})
    assert read_rgba(page, canvas=False) == beacon_image, "beacon"
    assert read_rgba(page, canvas=True) == beacon_image, "beacon canvas"
    # Compare both buffers. A failed call must keep the last good view.
    fitted, z = fitted_buffers(lib, beacon)
    assert hashlib.sha256(fitted).hexdigest() == FITTED_BEACON
    assert page.evaluate("""({text, z}) => {
        const data = bytes(text)
        const ptr = allocate(data.length)
        new Uint8Array(api.memory.buffer,ptr,data.length).set(data)
        const draw = n => api.asset_view_fit(ptr,data.length/4,image,count,depth,n)
        const expected = bytes(z)
        function sameDepth() {
            const actual = new Uint8Array(api.memory.buffer,depth,count*8)
            return actual.every((byte,i) => byte === expected[i])
        }
        if (!draw(count) || !sameDepth()) return false
        const rgba = new Uint8Array(api.memory.buffer,image,count*4).slice()
        function rejected(n) {
            if (draw(n) || !sameDepth()) return false
            const current = new Uint8Array(api.memory.buffer,image,count*4)
            return current.every((byte,i) => byte === rgba[i])
        }
        if (!rejected(count-1)) return false
        new Int32Array(api.memory.buffer,ptr,data.length/4)[data.length/4-1] = -1
        return rejected(count)
    }""", {"text": encoded["beacon"], "z": base64.b64encode(z).decode()})
    assert read_rgba(page, canvas=False) == fitted, "fitted beacon after rejected edits"
    for name, wasm, reference in zip(("original","visual","trial","beacon"), actual, native, strict=True):
        for tick, (got, want) in enumerate(zip(wasm, reference, strict=True), 1):
            assert got == want, (name, tick, got, want)
    assert not errors and requests == [url], (errors, requests)
    browser.close()
print("Five offline canvas readbacks, the beacon framebuffer and all 600 ticks of each run match native")
