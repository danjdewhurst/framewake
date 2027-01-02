"""Draw the same ticks with WebGL 2 and WebGPU. Then take devices away from a live game."""

import json
import os
from pathlib import Path
import signal
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(sys.argv[1]).resolve()
PAGE = (ROOT / "webgpu.html").as_uri()
GAMES, TIERS = ("Gantry", "Skyhook"), ("", "Direct", "Standard", "High")
# Both run in software on the same library, so their times can be compared.
BOTH = ["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader", "--use-angle=swiftshader", "--use-webgpu-adapter=swiftshader"]
END = 240


class Chrome:
    def __init__(self, pw, *flags):
        self.browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True, args=list(flags))
        self.errors, self.asked = [], []

    def open(self, mark="", script="", **options):
        page = self.browser.new_page(offline=True, **{"viewport": {"width": 1120, "height": 800}, **options})
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("request", lambda r: self.asked.append(r.url))
        if script:
            page.add_init_script(script)
        page.goto(PAGE + mark)
        page.wait_for_selector("#stage[data-backend]", timeout=60000)
        return page

    def processes(self):
        cdp = self.browser.new_browser_cdp_session()
        try:
            return {p["type"]: p["id"] for p in cdp.send("SystemInfo.getProcessInfo")["processInfo"]}
        finally:
            cdp.detach()

    def close(self):
        self.browser.close()
        assert not self.errors, self.errors
        # A page from disk, and nothing from a network.
        assert all(url.startswith(("file:", "blob:", "data:")) for url in self.asked), self.asked


def backend(page):
    return page.get_attribute("#stage", "data-backend")


def state(page):
    return tuple(map(int, page.get_attribute("#stage", "data-state").split()))


def settled(page, name):
    page.wait_for_function("n => document.querySelector('#stage').dataset.backend === n && document.querySelector('#name').textContent === (n === 'none' ? 'None' : n)", arg=name, timeout=60000)


def finish(page):
    """All ticks that are left, one at a time."""
    if page.locator("#play").inner_text() == "Pause":
        page.click("#play")
    page.evaluate("() => { const b = document.querySelector('#step'); while (!b.disabled) b.click() }")
    return state(page)


def megabytes(pid):
    for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
        if line.startswith("Pss:"):
            return int(line.split()[1]) / 1024
    raise AssertionError(pid)


def parity(chrome):
    """The same triangles and lights on both. The pictures may differ where an edge is rounded."""
    page = chrome.open()
    rows = []
    for game in range(2):
        pictures = {}
        for tier in (3, 2, 1):
            report = page.evaluate("""async ([game,tier]) => {
                const r = await backends.measure(game,tier,1,3), hex = d => btoa(Array.from(d,n => String.fromCharCode(n)).join(""))
                return {...r,images:r.images.map(hex)}
            }""", [game, tier])
            gl, gpu = report["backends"]
            assert (gl["name"], gpu["name"]) == ("WebGL 2", "WebGPU") and gl["triangles"] == gpu["triangles"] > 2000
            assert gl["uploadBytes"] == gpu["uploadBytes"] and gl["textureBytes"] == gpu["textureBytes"]
            worst = max(c["mean"] for c in report["changes"])
            over = max(c["channelsOver24"] for c in report["changes"])
            assert len(report["changes"]) == 13 and worst < .05 and over < 200, (game, tier, worst, over)
            pictures[tier] = report["images"]
            # Another quality is another picture, so this comparison can fail.
            if tier < 3:
                assert pictures[tier][0] != pictures[3][0] and pictures[tier][1] != pictures[3][1]
            rows.append((report, worst, over))
    first = rows[0][0]["backends"]
    print("Adapters:", first[0]["adapter"], "|", first[1]["adapter"])
    print("Features:", len(first[0]["features"]), "|", len(first[1]["features"]), first[1]["features"])
    print("game / quality: largest mean difference, channels over 24; then WebGL 2 | WebGPU in ms: device, shaders and first frame, median frame, slowest, page work")
    for report, worst, over in rows:
        times = " | ".join(" ".join(f"{b[k]:.2f}" for k in ("openMs", "firstFrameMs", "frameMs", "slowestMs", "issueMs")) for b in report["backends"])
        print(f"{report['game']} {report['tier']}: {worst:.4f} {over}; {times}", flush=True)
    page.close()


def memory(pw):
    """One backend for each browser, after a whole run."""
    for name in ("WebGL 2", "WebGPU"):
        chrome = Chrome(pw, *BOTH)
        page = chrome.open("#webgpu" if name == "WebGPU" else "")
        assert backend(page) == name
        finish(page)
        ids = chrome.processes()
        print(f"{name}: graphics process {megabytes(ids['GPU']):.0f} MB, page process {megabytes(ids['renderer']):.0f} MB. {page.locator('#startup').inner_text()}. {page.locator('#bytes').inner_text()}.", flush=True)
        chrome.close()


def control(chrome):
    """The state after each game with one device and no loss."""
    ends = []
    for game in range(2):
        page = chrome.open()
        page.select_option("#game", str(game))
        settled(page, "WebGL 2")
        ends.append(finish(page))
        assert ends[-1][0] == END and ends[-1][6] == 1
        page.close()
    assert ends[0] != ends[1]
    return ends


def losses(pw, ends):
    """A device goes while the game runs. The next one draws the same game."""
    for game, end in enumerate(ends):
        for how in ("button", "process", "webgl"):
            chrome = Chrome(pw, *BOTH)
            page = chrome.open("" if how == "webgl" else "#webgpu")
            page.select_option("#game", str(game))
            settled(page, "WebGL 2" if how == "webgl" else "WebGPU")
            page.evaluate("""() => { window.seen = []; new MutationObserver(() => seen.push(Number(document.querySelector("#stage").dataset.state.split(" ")[0])))
                .observe(document.querySelector("#stage"),{attributes:true,attributeFilter:["data-state"]}) }""")
            page.click("#play")
            page.wait_for_function("() => Number(document.querySelector('#now').textContent) > 15")
            if how == "process":
                # The whole graphics process of the browser ends, as after a driver fault.
                os.kill(chrome.processes()["GPU"], signal.SIGKILL)
            else:
                page.click("#lose")
            expect(page.locator("#notice")).to_contain_text("lost", timeout=30000)
            settled(page, "WebGL 2")
            expect(page.locator("#notice")).to_contain_text("WebGL 2 continues at tick")
            assert finish(page) == end, (game, how)
            seen = page.evaluate("seen")
            assert seen == sorted(seen) and seen[-1] == END, seen
            # And the picture is the one of a page that never lost anything.
            picture = "() => { const c = document.querySelector('#view canvas'), d = document.createElement('canvas'); d.width = c.width; d.height = c.height; const x = d.getContext('2d'); x.drawImage(c,0,0); return x.getImageData(0,0,d.width,d.height).data.reduce((h,v) => Math.imul(h^v,16777619),0) }"
            mine = page.evaluate(picture)
            other = chrome.open()
            other.select_option("#game", str(game))
            settled(other, "WebGL 2")
            finish(other)
            assert other.evaluate(picture) == mine, (game, how)
            chrome.close()
    print("A lost WebGPU device, a killed graphics process and a lost WebGL 2 context left both games as they were.")


def refusals(pw, ends):
    """A browser that cannot do it. The game gets WebGL 2, or goes on without a picture."""
    shader = "const make = GPUDevice.prototype.createShaderModule; GPUDevice.prototype.createShaderModule = function(d) { return make.call(this,{code:d.code.replace('return clip','return nothing')}) }"
    cases = [
        ([], "", "no adapter"),
        ([], "delete Navigator.prototype.gpu", "no WebGPU"),
        (BOTH, "GPUAdapter.prototype.requestDevice = () => Promise.reject(Error('no device today'))", "no device today"),
        (BOTH, "const get = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function(t,o) { return t === 'webgpu' ? null : get.call(this,t,o) }", "no WebGPU context"),
        (BOTH, shader, "shader"),
        (BOTH, "GPUDevice.prototype.createBuffer = function() { throw new RangeError('no room') }", "no room"),
    ]
    for flags, script, reason in cases:
        chrome = Chrome(pw, *flags)
        page = chrome.open("#webgpu", script)
        assert backend(page) == "WebGL 2"
        expect(page.locator("#notice")).to_contain_text(reason)
        assert page.locator("#backend").input_value() == "WebGL 2"
        # To ask again in a running game does not move it.
        page.click("#step")
        was = state(page)
        page.select_option("#backend", "WebGPU")
        expect(page.locator("#notice")).to_contain_text(reason)
        settled(page, "WebGL 2")
        assert state(page) == was and was[0] == 1
        assert finish(page) == ends[0], reason
        page.click("#measure")
        expect(page.locator("#measure")).to_be_enabled(timeout=60000)
        assert reason in page.locator("#progress").inner_text() and page.locator("#result").is_hidden(), page.locator("#progress").inner_text()
        chrome.close()
    chrome = Chrome(pw)
    page = chrome.open("", "HTMLCanvasElement.prototype.getContext = () => null")
    assert backend(page) == "none"
    expect(page.locator("#notice")).to_contain_text("goes on without a picture")
    assert finish(page) == ends[0]
    chrome.close()
    print(f"{len(cases)} ways to have no WebGPU gave WebGL 2 and the same game. Without both the game still ends the same.")


def use(pw):
    """The page itself, on a desk and on a phone."""
    chrome, sizes = Chrome(pw, *BOTH), ((1366, 900), (768, 1024), (390, 844), (320, 568), (844, 390))

    def fits(page, width):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        for control in page.locator("button:visible, select:visible").all():
            box = control.bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= width and box["height"] >= (40 if width > 900 else 44), (width, box)

    for width, height in sizes:
        touch = width < 1000
        page = chrome.open("#webgpu", viewport={"width": width, "height": height}, has_touch=touch)
        press = (lambda s: page.locator(s).tap()) if touch else (lambda s: page.locator(s).press("Enter"))
        press("#step")
        assert state(page)[0] == 1 and backend(page) == "WebGPU"
        press("#play")
        page.wait_for_function("() => Number(document.querySelector('#now').textContent) > 5")
        press("#play")
        press("#restart")
        settled(page, "WebGPU")
        assert state(page)[0] == 0
        page.select_option("#tier", "1")
        settled(page, "WebGPU")
        fits(page, width)
        page.close()
    page = chrome.open("#webgpu")
    page.select_option("#tier", "1")
    settled(page, "WebGPU")
    page.locator("#measure").press("Enter")
    expect(page.locator("#result")).to_be_visible(timeout=90000)
    for width, height in sizes:
        page.set_viewport_size({"width": width, "height": height})
        fits(page, width)
    with page.expect_download() as saved:
        page.locator("#save").press("Enter")
    report = json.loads(Path(saved.value.path()).read_bytes())
    assert report["format"] == 1 and "Chrome" in report["browser"] and report["tier"] == "Direct" and len(report["backends"]) == 2 and "images" not in report
    chrome.close()
    print("Keys, touch, five window sizes and the saved results passed.")


if __name__ == "__main__":
    with sync_playwright() as pw:
        chrome = Chrome(pw, *BOTH)
        print("Chrome", chrome.browser.version, "offline")
        ends = control(chrome)
        parity(chrome)
        chrome.close()
        memory(pw)
        losses(pw, ends)
        refusals(pw, ends)
        use(pw)
