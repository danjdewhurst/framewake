"""Compare both Wasm images to native framebuffers. No requests except the HTML."""
import base64
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

from host import WORDS, c, load, pack, render, replace

out = Path(sys.argv[1]).resolve()
lib = load(out)
live = (c.c_int32*WORDS)()
expected = []
for name in ("original", "visual"):
    replace(lib, live, pack(out / (name+".pack")))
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
        actual = page.evaluate("""() => {
          const rgba = context.getImageData(0,0,640,448).data
          let raw = ''
          for (let i=0;i<rgba.length;i+=8192) raw+=String.fromCharCode(...rgba.subarray(i,i+8192))
          return btoa(raw)
        }""")
        assert base64.b64decode(actual) == expected[index%2], action
        if index in (0, 3):
            page.screenshot(path=out / ("chrome.png" if index == 0 else "mobile.png"))
    # Exercise the same trust boundary in Wasm. Mutate a disposable copy.
    assert page.evaluate("""() => {
        const scratch = allocate(4*capacity), state = allocate(16)
        const words = (p,n) => new Int32Array(api.memory.buffer,p,n)
        const bad = words(scratch,capacity), saved = words(live,capacity).slice()
        bad.set(words(...packs[0]))
        for (const [offset,value,code] of [[packs[0][1]-1,-1,10],[7,9000,14]]) {
            const old = bad[offset]
            bad[offset] = value
            if (api.asset_replace(live,capacity,scratch,packs[0][1]) !== code ||
                words(live,capacity).some((x,i) => x !== saved[i])) return false
            bad[offset] = old
        }
        words(state,4).set([0,36000,0,0])
        show(0)
        for (let i=1;i<=600;i++) {
            if (i===13) show(1)
            const expected = i<27 ? [i,36000-50*i*(i+1),-100*i,0] : [i,0,0,90]
            if (!api.asset_step(live,words(live,2)[1],state,4) ||
                words(state,4).some((x,j) => x !== expected[j])) return false
        }
        return true
    }""")
    assert not errors and requests == [url], (errors, requests)
    browser.close()
print("Four offline canvas readbacks match native RGBA at every pixel")
