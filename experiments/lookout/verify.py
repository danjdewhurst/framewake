"""Check a staged offline build against replay traces and twelve Linux views."""
import base64
import ctypes as c
import os
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright


def native(root):
    engine = c.CDLL(str(root / "look.so"))
    engine.look_open.restype = c.c_uint64
    engine.look_seek.argtypes = [c.c_uint64, c.c_int]
    engine.look_seek.restype = c.c_bool
    engine.look_state.argtypes = [c.c_uint64, c.POINTER(c.c_int32), c.c_size_t]
    engine.look_state.restype = c.c_bool
    engine.look_drop.argtypes = [c.c_uint64]
    engine.look_drop.restype = None
    for game, size in enumerate((256, 256, 120)):
        history = (root / f"{game}.trace").read_bytes()
        session = engine.look_open(game)
        assert session
        out = (c.c_int32 * 64)()
        for tick in range(engine.look_end(game) + 1):
            assert engine.look_seek(session, tick)
            assert engine.look_state(session, out, 64)
            assert bytes(out)[:size] == history[tick*size:(tick+1)*size], (game, tick)
        engine.look_drop(session)
    return subprocess.check_output(
        [root / "lookout", "--check"], timeout=40,
        env={**os.environ, "SDL_VIDEODRIVER": "offscreen", "LP_NUM_THREADS": "2"})


def pixels(page):
    return base64.b64decode(page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight
        const bytes = new Uint8Array(w*h*4)
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,bytes)
        if (gl.getError()) throw Error("readback failed")
        let s=""
        for (let i=0;i<bytes.length;i+=16384) s+=String.fromCharCode(...bytes.subarray(i,i+16384))
        return btoa(s)
    }"""))


def compare(page, reference):
    # Resolve the browser's multisampling before comparing RGB with the
    # single-sample Linux framebuffer. Edge pixels can differ between hosts.
    page.set_viewport_size({"width":1120,"height":1200})
    pos = 0
    for game in range(3):
        page.select_option("#game", str(game))
        page.evaluate("""() => {
            const range = document.getElementById("time")
            range.value=Math.floor(Number(range.max)/2)
            range.dispatchEvent(new Event("input"))
        }""")
        for w,h,projection in [(480,270,0),(270,480,1),(100,1000,0),(100,1000,1)]:
            size = w*h*4
            page.locator("canvas").evaluate("(canvas,[w,h]) => { canvas.style.width=w+'px'; canvas.style.height=h+'px' }", [w,h])
            page.click("#parallel" if projection else "#perspective")
            got = pixels(page)
            assert len(got) == size
            expected = reference[pos:pos+size]
            pos += size
            for stream in (expected,got):
                assert len(set(stream)) > 10 if game else len(set(stream)) <= 4
            errors = [abs(a-b) for i,(a,b) in enumerate(zip(expected,got)) if i%4 != 3]
            mean = sum(errors) / len(errors)
            outliers = sum(d > 24 for d in errors) / len(errors)
            print(game, w, h, "mean RGB error", round(mean,3), "over 24", round(outliers,4))
            assert mean < 3 and outliers < .04
            if w==100 and game:
                page.locator("canvas").click(position={"x":50,"y":500})
                expect(page.locator("#selection")).to_contain_text("Selected object")
                page.click("#reset")
    assert len(reference) == pos
    page.set_viewport_size({"width":1120,"height":680})
    page.locator("canvas").evaluate("canvas => canvas.removeAttribute('style')")


def interact(page):
    page.select_option("#game", "1")
    page.click("#perspective")
    page.locator("canvas").focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#tick")).to_have_text("1")
    page.click("#prev")
    expect(page.locator("#tick")).to_have_text("0")
    box = page.locator("canvas").bounding_box()
    x,y = box["x"]+box["width"]*.41, box["y"]+box["height"]*.57
    page.mouse.click(x,y)
    expect(page.locator("#selection")).to_contain_text("Selected object")
    picked = page.locator("#selection").inner_text()
    before = pixels(page)
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x+100,y)
    page.mouse.up()
    assert pixels(page) != before
    page.click("#next")
    turned = pixels(page)
    page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        window.loss = gl.getExtension("WEBGL_lose_context")
        window.old = document.querySelector("canvas").framewakeMemory
        const play = document.querySelector("#play")
        play.click()
        if (play.getAttribute("aria-label")!=="Pause") throw Error("expected playback")
        loss.loseContext()
    }""")
    expect(page.locator("#message")).to_be_visible()
    expect(page.locator("#play")).to_have_attribute("aria-label","Play")
    expect(page.locator("#tick")).to_have_text("1")
    assert page.evaluate("old().disposed")
    page.evaluate("loss.restoreContext()")
    expect(page.locator("#message")).to_be_hidden()
    expect(page.locator("#selection")).to_have_text(picked)
    assert pixels(page) == turned
    page.click("#reset")
    page.click("#play")
    page.wait_for_function("Number(document.querySelector('#tick').textContent)>1")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    expect(page.locator("#play")).to_have_attribute("aria-label","Play")
    for w,h in [(390,844),(320,568),(740,375),(568,320)]:
        page.set_viewport_size({"width":w,"height":h})
        page.tap("#parallel")
        page.tap("#next")
        page.tap("#prev")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert page.evaluate("document.body.scrollHeight <= innerHeight")
        expect(page.locator("#parallel")).to_have_attribute("aria-pressed","true")
        page.tap("summary")
        expect(page.locator("pre")).to_be_visible()
        page.tap("summary")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide'))")
    assert page.evaluate("!document.querySelector('canvas').framewakeMemory")


def verify(root):
    reference = native(root)
    with sync_playwright() as pw:
        chrome = pw.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        page = chrome.new_page(viewport={"width":1120,"height":680}, has_touch=True)
        page.context.set_offline(True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        # Read exactly what the offline player submits, after Chrome presents it.
        page.add_init_script("""const get=HTMLCanvasElement.prototype.getContext
            HTMLCanvasElement.prototype.getContext=function(type,options) {
                return get.call(this,type,type==='webgl2'?{...options,preserveDrawingBuffer:true}:options)
            }""")
        page.goto((root / "lookout.html").as_uri())
        page.wait_for_selector("body[data-ready]",state="attached")
        compare(page, reference)
        interact(page)
        assert not errors, errors
        chrome.close()


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Usage: python verify.py BUILD (assertions required)")
    verify(Path(sys.argv[1]).resolve())
