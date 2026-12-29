"""Measure a fixed deck pose inside the packed, offline page."""
from pathlib import Path

from playwright.sync_api import sync_playwright

from play_test import drawn, read, url


def measure(page, key):
    frame = drawn(page,lambda: page.keyboard.press(key))
    pixels = read(page)
    # Do not include the DevTools round trip, animation frame wait or full
    # frame comparison in the three timings. Force completion with one pixel.
    result = page.evaluate("""async () => {
        const gl = document.getElementById("scene").getContext("webgl2")
        if (gl.drawingBufferWidth !== 960 || gl.drawingBufferHeight !== 720)
            throw Error("Unexpected drawing size")
        for (let i=-8; i<64; i++) {
            if (i === -8 || i === 0) probe.start()
            const before = probe.frames
            window.dispatchEvent(new KeyboardEvent("keydown",{key:"r"}))
            await probe.after(before)
            if (gl.getError() !== gl.NO_ERROR) throw Error("WebGL failed")
        }
        return probe.stop()
    }""")
    assert result["frames"] == 64
    assert drawn(page,lambda: page.keyboard.press("r")) == frame and read(page) == pixels
    print(page.locator("#title").inner_text(),result["vertices"],"vertices, mean us",
          *(f"{k} {result[k]*1000/64:.2f}" for k in ("prepare","submit","read")))


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome",headless=True,chromium_sandbox=True,
                                 args=["--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width":960,"height":858},offline=True)
    page.add_init_script(path=Path(__file__).with_name("probe.js"))
    page.goto(url)
    page.wait_for_selector("#stage[data-ready=true]")
    page.evaluate("document.fonts.ready")
    gpu = page.locator("#scene").evaluate("""c => {
        const gl = c.getContext("webgl2")
        const info = gl.getExtension("WEBGL_debug_renderer_info")
        return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)
    }""")
    print("Chrome",browser.version,gpu,"960x720, 8 warmups, 64 frames")
    for key in ("2","1"):
        measure(page,key)
    browser.close()
