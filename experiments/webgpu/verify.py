"""Draw the same ticks with WebGL 2 and WebGPU. Then take devices away from a live game."""

import functools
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
# Software draws a small window much faster.
WINDOW, SMALL = (1120, 800), (480, 560)


class Chrome:
    def __init__(self, pw, *flags):
        self.browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True, args=list(flags))
        self.errors, self.asked = [], []

    def open(self, mark="", script="", size=WINDOW, **options):
        page = self.browser.new_page(offline=True, viewport={"width": size[0], "height": size[1]}, **options)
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
    # The game made each tick once, in order, whatever its devices did.
    assert page.evaluate("backends.made") == list(range(1, END + 1))
    return state(page)


# One number for all pixels of the live picture. The game draws first, as a browser can
# drop a picture that it has shown.
PICTURE = """() => { const c = document.querySelector('#view canvas'), d = document.createElement('canvas'); d.width = c.width; d.height = c.height
    const x = d.getContext('2d'); x.drawImage(c,0,0); return x.getImageData(0,0,d.width,d.height).data.reduce((h,v) => Math.imul(h^v,16777619),0) }"""


@functools.cache
def fresh(chrome, game, size):
    """The last picture of a page with one device and no trouble."""
    page = chrome.open(size=size)
    page.select_option("#game", str(game))
    settled(page, "WebGL 2")
    finish(page)
    try:
        return page.evaluate(PICTURE)
    finally:
        page.close()


def mebibytes(pid):
    for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
        if line.startswith("Pss:"):
            return int(line.split()[1]) / 1024
    raise AssertionError(pid)


def alike(change):
    """One pixel at an edge may differ a lot, and a picture as a whole may not."""
    return change["mean"] < .05 and change["channelsOver24"] < 200


def parity(pw):
    """The same triangles and lights on both. The pictures may differ where an edge is rounded."""
    print("game / quality: largest mean difference, channels over 24; then WebGL 2 | WebGPU in ms: device, shaders and first frame, median frame, slowest, page work")
    for game in range(2):
        for tier in (3, 2, 1):
            # A new browser for each row, so no shader of an earlier row is ready.
            # And nothing has been drawn with either backend.
            chrome = Chrome(pw, *BOTH)
            page = chrome.open("#compare", "const get = HTMLCanvasElement.prototype.getContext; window.opened = 0; HTMLCanvasElement.prototype.getContext = function(t,o) { if (t !== '2d') opened++; return get.call(this,t,o) }")
            # As a person would do it. To choose does not draw.
            page.select_option("#game", str(1 - game))
            page.select_option("#game", str(game))
            page.select_option("#tier", str(tier % 3 + 1))
            page.select_option("#tier", str(tier))
            assert backend(page) == "none" and page.evaluate("opened") == 0 and state(page)[0] == 0
            report = page.evaluate("async ([game,tier]) => { const {images,...r} = await backends.measure(game,tier,1,3); return r }", [game, tier])
            gl, gpu = report["backends"]
            assert (gl["name"], gpu["name"]) == ("WebGL 2", "WebGPU") and gl["triangles"] == gpu["triangles"] > 2000
            assert gl["uploadBytes"] == gpu["uploadBytes"] and gl["textureBytes"] == gpu["textureBytes"]
            assert gl["frames"] == gpu["frames"] == 39 and len(report["changes"]) == len(report["apart"]) == 13
            assert all(map(alike, report["changes"])), (game, tier, report["changes"])
            # The picture of the next tick in the list, mostly 20 ticks later, fails the same comparison, each time.
            assert not any(map(alike, report["apart"])), (game, tier, report["apart"])
            if (game, tier) == (0, 3):
                print("Adapters:", gl["adapter"], "|", gpu["adapter"])
                print("Features:", len(gl["features"]), "|", len(gpu["features"]), gpu["features"])
            worst, over = max(c["mean"] for c in report["changes"]), max(c["channelsOver24"] for c in report["changes"])
            highest, wrong = max(c["highest"] for c in report["changes"]), min(c["mean"] for c in report["apart"])
            times = " | ".join(" ".join(f"{b[k]:.2f}" for k in ("openMs", "firstFrameMs", "frameMs", "slowestMs", "issueMs")) for b in report["backends"])
            print(f"{report['game']} {report['tier']}: {worst:.4f} {over} (one channel {highest}, a wrong tick at least {wrong:.2f}); {times}", flush=True)
            chrome.close()


def memory(pw):
    """One backend for each browser, after a whole run and after the device has done all of it."""
    for name in ("WebGL 2", "WebGPU"):
        chrome = Chrome(pw, *BOTH)
        page = chrome.open("#webgpu" if name == "WebGPU" else "")
        assert backend(page) == name
        finish(page)
        ids, samples = chrome.processes(), []
        # The device has drawn all 240 frames here. Then give Chrome time to clean up.
        assert page.evaluate("backends.idle()") == [name, END] and backend(page) == name
        for _ in range(4):
            samples.append((mebibytes(ids["GPU"]), mebibytes(ids["renderer"])))
            page.wait_for_timeout(2000)
        assert chrome.processes() == ids and backend(page) == name
        gpu, own = zip(*samples)
        print(f"{name}: graphics process {' '.join(f'{n:.0f}' for n in gpu)} MiB at 0, 2, 4 and 6 s, page process {' '.join(f'{n:.0f}' for n in own)} MiB. {page.locator('#startup').inner_text()}. {page.locator('#bytes').inner_text()}.", flush=True)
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
            # And the picture is the one of a page that never lost anything.
            assert page.evaluate(PICTURE) == fresh(chrome, game, WINDOW), (game, how)
            chrome.close()
    print("A lost WebGPU device, a killed graphics process and a lost WebGL 2 context left both games as they were.")


# Each of these waits until the test lets it go on, and the last device is in reach.
HOLD = """window.gates = {}; window.hold = name => { let open; const gate = new Promise(done => open = done); gates[name] = {gate,open:() => { delete gates[name]; open() }} }
for (const [name,type,method] of [["adapter",GPU,"requestAdapter"],["device",GPUAdapter,"requestDevice"],["done",GPUBuffer,"mapAsync"]]) {
    const own = type.prototype[method]
    type.prototype[method] = async function(...a) { const got = await own.apply(this,a); if (name === "device") window.last = got; window.asked = name; await gates[name]?.gate; return got }
}"""


def races(pw, ends):
    """Somebody wants something else while a device opens, or a fault comes late."""
    chrome = Chrome(pw, *BOTH)

    def waiting(gate):
        """A page whose WebGPU device is held at one moment of its start."""
        page = chrome.open("", HOLD, size=SMALL)
        page.evaluate("name => { asked = ''; hold(name) }", gate)
        page.select_option("#backend", "WebGPU")
        page.wait_for_function("name => asked === name", arg=gate)
        return page

    def whole(page, game, name):
        settled(page, name)
        assert finish(page) == ends[game]
        page.evaluate("backends.idle()")
        if name == "WebGL 2":
            assert page.evaluate(PICTURE) == fresh(chrome, game, SMALL)
        page.close()

    for gate in ("adapter", "device", "done"):
        # WebGL 2 is there again before WebGPU is. The late one changes nothing.
        page = waiting(gate)
        page.select_option("#backend", "WebGL 2")
        settled(page, "WebGL 2")
        page.click("#step")
        page.evaluate("name => gates[name].open()", gate)
        page.wait_for_timeout(500)
        assert backend(page) == "WebGL 2" and page.locator("#notice").inner_text() == "" and state(page)[0] == 1
        whole(page, 0, "WebGL 2")
        # Another quality, and another game.
        page = waiting(gate)
        page.select_option("#tier", "1")
        page.select_option("#game", "1")
        page.evaluate("name => gates[name].open()", gate)
        settled(page, "WebGPU")
        assert state(page)[0] == 0
        whole(page, 1, "WebGPU")
    # The game goes on while the first frame is drawn. The picture is the one of now.
    page = waiting("done")
    for _ in range(40):
        page.evaluate("document.querySelector('#step').click()")
    page.evaluate("gates.done.open()")
    settled(page, "WebGPU")
    assert state(page)[0] == 40
    late = page.evaluate("async () => { await backends.idle(); return (" + PICTURE + ")() }")
    page.evaluate("document.querySelector('#restart').click()")
    settled(page, "WebGPU")
    for _ in range(40):
        page.evaluate("document.querySelector('#step').click()")
    assert late == page.evaluate("async () => { await backends.idle(); return (" + PICTURE + ")() }")
    page.close()
    # The device goes while it opens.
    page = waiting("done")
    page.evaluate("last.destroy()")
    settled(page, "WebGL 2")
    expect(page.locator("#notice")).to_contain_text("lost")
    page.evaluate("gates.done.open()")
    whole(page, 0, "WebGL 2")
    # A fault long after the start, from a device that is still there. And then again.
    page = chrome.open("#webgpu", HOLD, size=SMALL)
    for tick in (20, 40):
        settled(page, "WebGPU")
        while state(page)[0] < tick:
            page.evaluate("document.querySelector('#step').click()")
        # Chrome keeps a fault until the next work for the device, and a frame always has some.
        page.evaluate("() => { for (let i=0;i<3;i++) last.createBuffer({size:16,usage:0}); last.queue.submit([]) }")
        settled(page, "WebGL 2")
        expect(page.locator("#notice")).to_contain_text(f"WebGL 2 continues at tick {tick}")
        page.click("#step")
        page.select_option("#backend", "WebGPU")
    settled(page, "WebGPU")
    page.click("#lose")
    whole(page, 0, "WebGL 2")
    # A call that throws in the middle of a frame, in both games. Blood has the game then.
    for game in range(2):
        page = chrome.open("#webgpu", HOLD, size=SMALL)
        page.select_option("#game", str(game))
        settled(page, "WebGPU")
        for _ in range(30):
            page.evaluate("document.querySelector('#step').click()")
        page.evaluate("() => { GPUQueue.prototype.writeBuffer = () => { throw new TypeError('the queue is gone') } }")
        page.click("#step")
        settled(page, "WebGL 2")
        expect(page.locator("#notice")).to_contain_text("the queue is gone. WebGL 2 continues at tick 31")
        whole(page, game, "WebGL 2")
    chrome.close()
    print("Late adapters, late devices, late first frames, late faults and calls that throw each left the game and its picture right.")


def refusals(pw, ends):
    """A browser that cannot do it. The game gets WebGL 2, or goes on without a picture."""
    shader = "const make = GPUDevice.prototype.createShaderModule; GPUDevice.prototype.createShaderModule = function(d) { return make.call(this,{code:d.code.replace('return clip','return nothing')}) }"
    cases = [
        (BOTH, "GPU.prototype.requestAdapter = () => Promise.resolve(null)", "no adapter"),
        ([], "delete Navigator.prototype.gpu", "no WebGPU"),
        (BOTH, "GPUAdapter.prototype.requestDevice = () => Promise.reject(Error('no device today'))", "no device today"),
        (BOTH, "const get = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function(t,o) { return t === 'webgpu' ? null : get.call(this,t,o) }", "no WebGPU context"),
        (BOTH, shader, "shader"),
        (BOTH, "GPUDevice.prototype.createBuffer = function() { throw new RangeError('no room') }", "no room"),
        # This one comes while Blood draws and has the game in its hands.
        (BOTH, "const make = GPUDevice.prototype.createBuffer; GPUDevice.prototype.createBuffer = function(o) { if (o.usage & GPUBufferUsage.VERTEX) throw new RangeError('no room for corners'); return make.call(this,o) }", "no room for corners"),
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
    # The last step fails on WebGPU, and there is nothing else. The page still shows that step.
    chrome = Chrome(pw, *BOTH)
    page = chrome.open("#webgpu", "const get = HTMLCanvasElement.prototype.getContext, write = GPUQueue.prototype.writeBuffer; window.broken = false; HTMLCanvasElement.prototype.getContext = function(t,o) { return t === 'webgl2' ? null : get.call(this,t,o) }; GPUQueue.prototype.writeBuffer = function(...a) { if (broken) throw new RangeError('no room now'); return write.apply(this,a) }")
    assert backend(page) == "WebGPU"
    # A software device can take half a minute for so many pictures, and a click of the mouse would wait for it.
    page.evaluate("end => { const b = document.querySelector('#step'); for (let i = 1; i <= end; i++) { broken = i === end; b.click() } }", END)
    settled(page, "none")
    assert state(page) == ends[0] and page.locator("#now").inner_text() == str(END) and page.locator("#step").is_disabled() and page.locator("#play").is_disabled()
    expect(page.locator("#notice")).to_contain_text("no room now")
    chrome.close()
    # A page that waits for a comparison wakes up when somebody plays.
    chrome = Chrome(pw)
    for button, tick in (("#step", 1), ("#restart", 0)):
        page = chrome.open("#compare")
        page.click(button)
        settled(page, "WebGL 2")
        assert state(page)[0] == tick
        page.close()
    chrome.close()
    chrome = Chrome(pw)
    page = chrome.open()
    print("Without special switches Chrome has", page.evaluate("async () => !navigator.gpu ? 'no WebGPU' : await navigator.gpu.requestAdapter() ? 'a WebGPU adapter' : 'WebGPU and no adapter'"), "here.")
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
        page = chrome.open("#webgpu", size=(width, height), has_touch=touch)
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
        chrome.close()
        parity(pw)
        memory(pw)
        losses(pw, ends)
        races(pw, ends)
        refusals(pw, ends)
        use(pw)
