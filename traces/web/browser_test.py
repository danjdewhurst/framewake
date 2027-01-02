"""Operate the offline trace page and exchange traces with the native tool.

Usage: browser_test.py NATIVE_TRACE [SCREENSHOTS]
"""

from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile
import zlib

from playwright.sync_api import expect, sync_playwright

PAGE = Path(__file__).resolve().parents[2] / "target/trace.html"

# A device clock whose answers come two frames late. One break makes every
# open answer worthless. Headless Chrome has no such clock of its own.
TIMER = """(() => {
    const context = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function (kind, options) {
        const gl = context.call(this, kind, options)
        if (kind !== "webgl2" || !gl || gl.faked) return gl
        gl.faked = true
        let made = 0, done = false
        const real = {extension: gl.getExtension.bind(gl), parameter: gl.getParameter.bind(gl)}
        gl.getExtension = name => name === "EXT_disjoint_timer_query_webgl2" ? {TIME_ELAPSED_EXT: 1, GPU_DISJOINT_EXT: 2} : real.extension(name)
        gl.getParameter = name => name === 2 ? made === 300 && !!++made : real.parameter(name)
        setInterval(() => { done = document.querySelector('#notice').textContent === 'Capturing tick 600 of 600' }, 5)
        gl.createQuery = () => ({number: made++})
        gl.beginQuery = gl.endQuery = gl.deleteQuery = () => {}
        gl.getQueryParameter = (query, what) => what === gl.QUERY_RESULT ? 250000 + query.number : query.number < made - 2 || done
        return gl
    }
})()"""


class Lens:
    def __init__(self, browser, width, height, script=None, **options):
        self.context = browser.new_context(offline=True, viewport=dict(width=width, height=height), **options)
        self.page = self.context.new_page()
        if script:
            self.page.add_init_script(script)
        self.errors, self.requests = [], []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("request", lambda r: self.requests.append(r.url) if r.url.startswith("http") else None)
        self.page.goto(PAGE.as_uri())
        expect(self.page.locator("#boot")).to_be_hidden()

    def button(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    def run(self, name):
        self.page.get_by_role("radio", name=name, exact=True).check()

    def said(self, text):
        expect(self.page.locator("#notice")).to_have_text(text)

    def fact(self, name):
        return self.page.locator(f"#about dt:text-is('{name}') + dd").inner_text()

    def open(self, path, good=True):
        self.page.locator("#file").set_input_files(path)
        self.said(f"Opened {path.name}." if good else "This file is not a complete trace. Nothing changed.")

    def capture(self, fault="None"):
        self.page.get_by_label("Injected fault").select_option(label=fault)
        self.button("Capture").click()
        expect(self.button("Stop")).to_be_visible()
        expect(self.button("Capture")).to_be_visible(timeout=120000)
        expect(self.page.locator("#notice")).to_contain_text("samples of 600 ticks.")

    def download(self, button, path):
        with self.page.expect_download() as file:
            self.button(button).click()
        file.value.save_as(path)
        return path.read_bytes()

    def spikes(self):
        return self.page.locator("#spikes button").all_inner_texts()

    def work(self, name):
        return self.page.locator("#work tr").filter(has=self.button(name)).locator("td").all_inner_texts()

    def close(self):
        width = self.page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
        assert width[0] <= width[1], width
        assert not self.errors and not self.requests, (self.errors, self.requests)
        self.context.close()


def native(tool, *args):
    return subprocess.run([tool, *map(str, args)], check=True, capture_output=True, text=True, timeout=120).stdout


def shot(lens, shots, name):
    if shots:
        lens.page.evaluate("scrollTo(0, 0)")
        lens.page.mouse.move(2, 2)
        lens.page.screenshot(path=shots / name, full_page=True)


def crowded():
    """Thousands of samples in tick 4, each inside the one before, and a slow one in tick 5."""
    text = lambda t: len(t).to_bytes(4, "little") + t.encode()
    number = lambda n, size=4: n.to_bytes(size, "little")
    body = b"FWTC" + number(1) + text("crowd") + text("") * 3 + number(0, 8)
    body += number(1) + text("Game") + text("") + bytes([0, 15]) + number(1) + text("work")
    body += number(65536) + number(0, 8) + number(65536)
    rows = [(4, i, 190000 - 2 * i) for i in range(65535)] + [(5, 200000, 900000)]
    body += b"".join(number(0) * 2 + number(tick) + number(tick) + number(start, 8) + number(max(length, 0), 8) + b"\1" + number(0) * 3 + number(0, 8) for tick, start, length in rows)
    return body + zlib.crc32(body).to_bytes(4, "little")


def gaps(name, cover):
    """Ticks 0 to 9 on a GPU lane. Every third time never came, or none did."""
    text = lambda t: len(t).to_bytes(4, "little") + t.encode()
    number = lambda n, size=4: n.to_bytes(size, "little")
    body = b"FWTC" + number(1) + text(name) + text("") * 3 + number(0, 8)
    body += number(1) + text("GPU") + text("") + bytes([1, cover]) + number(1) + text("draw") + number(10) + number(0, 8) + number(10)
    for tick in range(10):
        known = not cover or (name == "gaps" and tick % 3 != 1)
        body += number(0) * 2 + number(tick) * 2 + number(tick, 8) + number(5000 if known and cover else 0, 8) + bytes([known]) + number(0) * 3 + number(0, 8)
    return body + zlib.crc32(body).to_bytes(4, "little")


def files(browser, tool, work, shots):
    for name, fault in {"plain": "none", "cpu": "cpu", "draw": "draw", "waste": "allocation"}.items():
        native(tool, "capture", work / f"{name}.fwtc", fault)
    native(tool, "capture", work / "short.fwtc", "none", 2000)
    native(tool, "capture", work / "tiny.fwtc", "none", 2)
    lens = Lens(browser, 1280, 900)
    page = lens.page
    expect(lens.page.get_by_role("radio", name="Compare")).to_be_disabled()
    expect(lens.button("Save trace")).to_be_disabled()
    # Each fault is on the list, at its tick and in its own kind of work.
    for name, work_name, what in [("cpu", "Game / tick", "Took"), ("draw", "Drawing / paint", "Took"), ("waste", "Game / tick", "Allocated 40,000 times")]:
        lens.open(work / f"{name}.fwtc")
        found = [text for text in lens.spikes() if text.startswith(f"{work_name} at tick 300") and what in text]
        assert found, (name, lens.spikes())
    # A spike opens at its tick with the ticks around it.
    lens.open(work / "cpu.fwtc")
    lens.page.locator("#spikes button", has_text="Game / tick at tick 300").filter(has_text="Took").click()
    expect(page.locator("#around")).to_have_text("Around tick 300")
    expect(page.locator("#position")).to_contain_text("Tick 300: ")
    page.locator("details").first.locator("summary").click()
    ticks = set(page.locator("#samples tbody tr td:nth-child(2)").all_inner_texts())
    assert {"299", "300", "301"} <= ticks <= {"298", "299", "300", "301", "302"}, ticks
    assert any("Worker" in row for row in page.locator("#samples tbody th").all_inner_texts())
    expect(page.locator("#caption")).to_contain_text("just after tick 300")
    shot(lens, shots, "trace.png")
    page.locator("details").first.locator("summary").click()
    lens.button("Next tick").click()
    expect(page.locator("#around")).to_have_text("Around tick 301")
    page.get_by_role("slider", name="Tick").focus()
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#around")).to_have_text("Around tick 299")
    page.locator("#plot").scroll_into_view_if_needed()
    box = page.locator("#plot").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + 60)
    expect(page.locator("#tip")).to_contain_text("Tick 2")
    # What a lane does not measure never reads as zero.
    expect(page.locator("#coverage")).to_contain_text("GPU (device): Not measured.")
    # Damage and foreign files change nothing.
    good = (work / "cpu.fwtc").read_bytes()
    for name, data in {"cut.fwtc": good[:-1], "bad.fwtc": good[:9000] + bytes([good[9000] ^ 4]) + good[9001:], "empty.fwtc": b""}.items():
        (work / name).write_bytes(data)
        lens.open(work / name, good=False)
        assert lens.fact("Samples").startswith("12,")
    # A full ring names what it lost.
    lens.open(work / "short.fwtc")
    assert lens.fact("Samples").startswith("2,000 kept, 10,"), lens.fact("Samples")
    assert int(page.get_by_role("slider", name="Tick").get_attribute("min")) > 300
    # The browser writes the same file, and JSON with every sample.
    assert lens.download("Save trace", work / "again.fwtc") == (work / "short.fwtc").read_bytes()
    events = json.loads(lens.download("Export JSON", work / "web.json"))
    native(tool, "export", work / "short.fwtc", work / "native.json")
    assert events == json.loads((work / "native.json").read_text()) and events["otherData"]["dropped"] > 10000
    assert sum(e["ph"] != "M" for e in events["traceEvents"]) == 2000
    # Two runs of the same work compare tick by tick.
    lens.open(work / "plain.fwtc")
    lens.run("Run B")
    expect(page.locator("#results")).to_be_hidden()
    lens.open(work / "cpu.fwtc")
    lens.run("Compare")
    assert lens.fact("Output") == "The same in both runs"
    assert lens.work("Game / tick")[-1].startswith("Tick 300: "), lens.work("Game / tick")
    page.locator("#work tr", has=lens.button("Game / tick")).locator("td button").click()
    expect(page.locator("#position")).to_contain_text("Tick 300: A ")
    assert lens.fact("Dropped") == "Nothing" and page.locator("#about dt").count() == 6
    shot(lens, shots, "trace-compare.png")
    lens.run("Run A")
    lens.open(work / "short.fwtc")
    lens.run("Compare")
    assert lens.fact("Dropped").startswith("Run A lost 10,")
    # Another workload has other ticks.
    body = good[:-4].replace(b"murmuration, 4096", b"murmuration, 4095")
    (work / "other.fwtc").write_bytes(body + zlib.crc32(body).to_bytes(4, "little"))
    lens.run("Run B")
    lens.open(work / "other.fwtc")
    expect(page.locator("#caption")).to_contain_text("another program")
    expect(page.locator("#flock")).to_be_hidden()
    lens.run("Run A")
    expect(page.locator("#flock")).to_be_visible()
    lens.run("Compare")
    expect(page.locator("#about")).to_contain_text("Their ticks do not match")
    expect(page.locator("#results")).to_be_hidden()
    # A missing time is no number anywhere, and no line crosses it.
    lens.run("Run A")
    plot = page.locator("#plot")
    for name, cover, label, here in [("gaps", 1, "The longest is 5.0 µs. 3 ticks", "unknown"), ("lost", 1, "No tick has a measured value. 10 ticks", "unknown"), ("none", 0, "No tick has a measured value. 10 ticks", "not measured")]:
        (work / f"{name}.fwtc").write_bytes(gaps(name, cover))
        lens.open(work / f"{name}.fwtc")
        page.get_by_role("slider", name="Tick").fill("4")
        expect(page.locator("#position")).to_have_text(f"Tick 4: {here}")
        assert label in plot.get_attribute("aria-label"), plot.get_attribute("aria-label")
    # Two runs that lack the same ticks lack each tick once.
    lens.open(work / "lost.fwtc")
    lens.run("Run B")
    lens.open(work / "lost.fwtc")
    lens.run("Compare")
    expect(plot).to_have_attribute("aria-label", re.compile("No tick has a measured value. 10 ticks"))
    lens.run("Run A")
    lens.open(work / "gaps.fwtc")
    page.get_by_role("slider", name="Tick").fill("9")
    expect(page.locator("#position")).to_have_text("Tick 9: 5.0 µs")
    blue = page.evaluate("""() => {
        const node = document.querySelector("#plot"), width = node.width, ratio = width / node.clientWidth
        const from = 76 * ratio, step = (node.clientWidth - 88) / 9 * ratio
        const seen = at => {
            const data = node.getContext("2d").getImageData(Math.round(from + at * step), 0, 1, node.height).data
            for (let i = 0; i < data.length; i += 4) if (data[i] < 90 && data[i + 2] > 190 && i / 4 < node.height * .8) return true
            return false
        }
        return [0, .5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5].map(seen)
    }""")
    assert blue == [True, False, False, False, True, True, True, False, False, True], blue
    # A valid file with a very dense tick stays readable.
    (work / "crowd.fwtc").write_bytes(crowded())
    lens.run("Run A")
    lens.open(work / "crowd.fwtc")
    page.locator("details").first.locator("summary").click()
    expect(page.locator("#samples caption")).to_have_text("400 of 65,536. Export the trace to see the rest.")
    assert lens.spikes()[0].startswith("Game / work at tick 5")
    assert page.locator("#samples tbody tr", has_text="900.0 µs").locator("td").first.inner_text() == "5"
    assert page.locator("#samples tbody tr").count() == 400 and page.locator("#lanes").bounding_box()["height"] < 300
    # The newest choice wins over a file that is still on its way.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = async function () {
            if (this.name === "gone.fwtc") throw Error("gone")
            if (this.name === "cpu.fwtc") await new Promise(go => setTimeout(go, 400))
            return read.call(this)
        }
    }""")
    page.locator("#file").set_input_files(work / "cpu.fwtc")
    lens.open(work / "plain.fwtc")
    page.wait_for_timeout(600)
    lens.said("Opened plain.fwtc.")
    page.locator("#file").set_input_files(work / "cpu.fwtc")
    lens.run("Run B")
    page.wait_for_timeout(600)
    expect(page.get_by_role("radio", name="Run B")).to_be_checked()
    (work / "gone.fwtc").write_bytes(good)
    page.locator("#file").set_input_files(work / "gone.fwtc")
    lens.said("Cannot read this file. Nothing changed.")
    page.evaluate("() => { File.prototype.arrayBuffer = Blob.prototype.arrayBuffer }")
    lens.open(work / "gone.fwtc")
    # A redraw that is still to come finds an empty run after the switch.
    page.reload()
    expect(page.locator("#boot")).to_be_hidden()
    lens.open(work / "cpu.fwtc")
    page.evaluate("""() => {
        document.querySelector("#on").click()
        document.querySelector("[name=run][value='1']").click()
    }""")
    page.wait_for_timeout(100)
    expect(page.locator("#boot")).to_be_hidden()
    # Only sizes are left near the end of a tiny trace.
    lens.open(work / "tiny.fwtc")
    assert page.locator("#samples tbody th").all_text_contents() == ["Process memory / in use", "Process memory / peak"]
    lens.close()
    # The tool never writes over a file.
    for args in (["capture", work / "cpu.fwtc"], ["export", work / "cpu.fwtc", work / "cpu.fwtc"]):
        assert subprocess.run([tool, *map(str, args)], capture_output=True, timeout=120).returncode == 1
    assert (work / "cpu.fwtc").read_bytes() == good


def live(browser, tool, work, shots):
    lens = Lens(browser, 1280, 900)
    page = lens.page
    lens.capture("CPU work at tick 300")
    assert any(text.startswith("Game / tick at tick 300") and "Took" in text for text in lens.spikes()), lens.spikes()
    expect(page.locator("#coverage")).to_contain_text("GPU (device): Not measured. This browser offers no timer query.")
    assert lens.work("Display / interval")[-1] == "not measured"
    assert lens.work("Game / frame")[4] == lens.work("Game / tick")[4] == "1"
    lens.download("Save trace", work / "web.fwtc")
    # Memory is on the timeline too.
    lens.button("Page memory / in use").click()
    expect(page.locator("#plot")).to_have_attribute("aria-label", re.compile("The largest is [0-9.]+ MiB"))
    # Every tick and the last picture are those of the native run.
    lens.run("Run B")
    lens.open(work / "plain.fwtc")
    lens.run("Compare")
    assert lens.fact("Output") == "The same in both runs" and lens.fact("Host").startswith("Different: Chrome")
    assert "Display / interval" in lens.fact("Only in run A") and "Worker 1 / one patch" in lens.fact("Only in run B")
    said = native(tool, "compare", work / "plain.fwtc", work / "web.fwtc")
    assert "Both runs made the same output.\nThe builds differ.\nThe hosts differ." in said, said
    assert "GPU (the device) measures nothing. Not measured." in native(tool, "report", work / "web.fwtc")
    # Stop, a hidden page and a lost device end a capture and keep the run.
    lens.run("Run A")
    kept = lens.fact("Samples")
    lens.button("Capture").click()
    expect(page.locator("#notice")).to_contain_text("Capturing tick", timeout=20000)
    lens.button("Stop").click()
    lens.said("The capture stopped. Nothing changed.")
    # A frame that was asked for before the stop does not drive the next one.
    asked = page.evaluate("""async () => {
        const ask = window.requestAnimationFrame
        let count = 0, frames = 0
        window.requestAnimationFrame = f => { count++; return ask(f) }
        const button = document.querySelector("#capture")
        for (let n = 0; n < 9; n++) button.click()
        count = 0
        await new Promise(done => { const wait = () => ++frames === 30 ? done() : ask(wait); ask(wait) })
        button.click()
        window.requestAnimationFrame = ask
        return count
    }""")
    assert 28 <= asked <= 32, asked
    lens.button("Capture").click()
    page.evaluate("""() => {
        Object.defineProperty(document, "hidden", {value: true, configurable: true})
        document.dispatchEvent(new Event("visibilitychange"))
        delete document.hidden
    }""")
    lens.said("The capture stopped because the page went out of sight.")
    lens.button("Capture").click()
    page.evaluate("""() => { window.device = document.querySelector("#flock").getContext("webgl2").getExtension("WEBGL_lose_context"); device.loseContext() }""")
    lens.said("The graphics device went away. The capture stopped.")
    page.evaluate("() => device.restoreContext()")
    assert lens.fact("Samples") == kept
    lens.close()


def device(browser):
    """A clock on the device gives late times, and a break leaves gaps."""
    lens = Lens(browser, 1000, 800, TIMER)
    lens.capture("Drawing at tick 300")
    # A frame has at most eight ticks and carries the last of them.
    assert any(re.match("Drawing / paint at tick 30[0-7]", text) for text in lens.spikes()), lens.spikes()
    samples, median = lens.work("GPU / present")[:2]
    missing = int(samples.split(", ")[1].split()[0])
    assert 1 <= missing <= 4 and median.startswith("250."), (samples, median)
    assert lens.work("GPU / present")[4] == "not measured"
    lens.close()


def phone(browser, work, shots):
    for width, height in [(390, 844), (320, 568)]:
        lens = Lens(browser, width, height, has_touch=True, is_mobile=True, device_scale_factor=2)
        lens.open(work / "cpu.fwtc")
        for control in lens.page.locator("button:visible, select:visible").all():
            box = control.bounding_box()
            assert box["height"] >= 44 and box["width"] >= 44, control.inner_text()
        lens.page.locator("#spikes button").first.tap()
        expect(lens.page.locator("#around")).to_contain_text("Around tick 30")
        if width == 390:
            shot(lens, shots, "trace-phone.png")
        lens.close()


def main():
    tool = Path(sys.argv[1]).resolve()
    shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as play:
        browser = play.chromium.launch(channel="chrome", chromium_sandbox=True)
        files(browser, tool, Path(temp), shots)
        live(browser, tool, Path(temp), shots)
        device(browser)
        phone(browser, Path(temp), shots)
        browser.close()
    print("The trace page passed.")


main()
