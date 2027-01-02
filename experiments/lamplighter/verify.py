"""Compare the Linux build with the page: every number, then pixels. Then use the page."""

import base64
import ctypes as c
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

if sys.argv[-1] != "--numbers":
    from playwright.sync_api import expect, sync_playwright

NUMBERS = 18 * 12 + 8
TICKS = (0, 128, 452, 668, 760, 940)


def numbers(root, trace):
    """The Linux library plays the inputs of trace.mjs."""
    blob = trace.read_bytes()
    fork, count = struct.unpack_from("<ii", blob)
    inputs, rows = blob[8:8 + count], blob[8 + count:]
    lib = c.CDLL(str(root / "lamp.so"))
    lib.lamp_open.restype = c.c_uint64
    lib.lamp_open.argtypes = [c.c_char_p, c.c_size_t]
    for name, args in {"drive": [c.c_uint32], "seek": [c.c_int, c.c_int], "end": [c.c_int], "drop": [],
                       "read": [c.c_void_p, c.c_size_t], "pose": [c.c_void_p, c.c_size_t]}.items():
        getattr(lib, "lamp_" + name).argtypes = [c.c_uint64, *args]
    lib.lamp_drive.restype = lib.lamp_seek.restype = lib.lamp_read.restype = c.c_bool
    pack = (root / "lamplighter.fwc").read_bytes()
    run = lib.lamp_open(pack, len(pack))
    assert run and lib.lamp_seek(run, 0, fork)
    assert all(lib.lamp_drive(run, i) for i in inputs)
    ints, pose = (c.c_int32 * 64)(), (c.c_double * NUMBERS)()
    at = 0
    for take in range(2):
        for tick in range(lib.lamp_end(run, take) + 1):
            assert lib.lamp_seek(run, take, tick) and lib.lamp_read(run, ints, 64)
            assert lib.lamp_pose(run, pose, NUMBERS) == NUMBERS
            row = bytes(ints) + bytes(pose)
            assert rows[at:at + len(row)] == row, (take, tick)
            at += len(row)
    assert at == len(rows)
    lib.lamp_drop(run)
    print(f"Linux and Wasm have the same {at // len(row)} ticks bit by bit: rules, marks, weights, 18 joints, bounds and a checksum of 1,834 points and normals.")


def pixels(page):
    return base64.b64decode(page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, bytes = new Uint8Array(w*h*4)
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,bytes)
        if (gl.getError()) throw Error("readback failed")
        let s = ""
        for (let i=0;i<bytes.length;i+=16384) s += String.fromCharCode(...bytes.subarray(i,i+16384))
        return btoa(s)
    }"""))


def pictures(page, root):
    native = subprocess.check_output([root / "lamplighter", "--check"], timeout=60,
                                     env={**os.environ, "SDL_VIDEODRIVER": "offscreen", "LP_NUM_THREADS": "2"})
    size = 640 * 360 * 4
    assert len(native) == size * len(TICKS)
    page.locator("canvas").evaluate("x => { x.style.width='640px'; x.style.height='360px' }")
    worst = 0
    for i, tick in enumerate(TICKS):
        if i % 2 != (page.locator("#joints").get_attribute("aria-pressed") == "true"):
            page.click("#joints")
        seek(page, tick)
        box = page.locator("canvas").bounding_box()
        # The fourth view looks from the side, like a drag of .5 / .006 pixels.
        for way in ([250 / 3] if i == 3 else [-250 / 3] if i == 4 else []):
            page.mouse.move(box["x"] + 300, box["y"] + 60)
            page.mouse.down()
            page.mouse.move(box["x"] + 300 + way, box["y"] + 60)
            page.mouse.up()
        mine, theirs = pixels(page), native[i * size:(i + 1) * size]
        assert len(mine) == size and len(set(mine)) > 40
        gaps = [abs(x - y) for n, (x, y) in enumerate(zip(mine, theirs)) if n % 4 != 3]
        mean, far = sum(gaps) / len(gaps), sum(g > 24 for g in gaps) / len(gaps)
        worst = max(worst, mean)
        assert mean < 2.5 and far < .03, (tick, mean, far)
    print(f"Linux and Chrome show the same street in {len(TICKS)} views, mean difference at most {worst:.2f} of 255.")
    page.locator("canvas").evaluate("x => x.removeAttribute('style')")
    if page.locator("#joints").get_attribute("aria-pressed") == "true":
        page.click("#joints")


def seek(page, tick):
    page.locator("#time").evaluate("(x,t) => { x.value=t; x.dispatchEvent(new Event('input')) }", tick)
    expect(page.locator("#tick")).to_have_text(str(tick))


def number(page, name):
    return int(page.locator(name).inner_text())


def later(page, tick):
    page.wait_for_function("t => Number(document.querySelector('#tick').textContent)>t", arg=tick)


def marks(page):
    return page.locator("#marks li").all_inner_texts()


def watch(page):
    """The recording, its marks and its weights, forwards and backwards."""
    expect(page.locator("#title")).to_have_text("Recording")
    end = number(page, "#end")
    seek(page, 452)
    there, shown = marks(page), pixels(page)
    page.keyboard.press("Comma")
    expect(page.locator("#tick")).to_have_text("451")
    seek(page, 126)
    assert marks(page)[0].startswith("Hand up, lamp 1")
    expect(page.locator("#marks li.now")).to_have_count(1)
    expect(page.locator("#situation")).to_contain_text("1 of 4 lamps")
    expect(page.locator("#weights")).to_contain_text("greet, upper body")
    seek(page, 125)
    assert not any("Hand up" in m for m in marks(page))
    expect(page.locator("#situation")).to_contain_text("0 of 4 lamps")
    seek(page, 452)
    assert marks(page) == there and pixels(page) == shown
    page.click("#play")
    later(page, 460)
    expect(page.locator("#play")).to_have_attribute("aria-label", "Pause")
    page.click("#play")
    seek(page, end)
    assert page.locator("#next").is_disabled()
    expect(page.locator("#situation")).to_contain_text("4 of 4 lamps")


def try_again(page):
    """The leap that fell short, again from the edge."""
    end = number(page, "#end")
    seek(page, 540)
    page.locator("canvas").focus()
    page.keyboard.down("d")
    later(page, 575)
    page.keyboard.up("d")
    expect(page.locator("#title")).to_have_text("You play")
    page.keyboard.press("Space")
    page.wait_for_function("document.querySelector('#marks li')?.textContent.startsWith('Lands')")
    page.keyboard.press("p")
    expect(page.locator("#title")).to_have_text("Your run")
    mine = number(page, "#end")
    assert 575 < mine < end
    page.click("#take0")
    expect(page.locator("#end")).to_have_text(str(end))
    page.click("#take1")
    expect(page.locator("#end")).to_have_text(str(mine))


def hands(page):
    """Buttons, two at once, a lost focus and a hidden page."""
    page.click("#take1")
    seek(page, 20)
    right = page.locator('[aria-label="Walk right"]')
    box = right.bounding_box()
    page.mouse.move(box["x"] + 20, box["y"] + 20)
    page.mouse.down()
    later(page, 40)
    expect(right).to_have_class("held")
    page.evaluate("dispatchEvent(new Event('blur'))")
    expect(page.locator("#title")).to_have_text("Your run")
    expect(right).not_to_have_class("held")
    page.mouse.up()
    at = number(page, "#tick")
    page.wait_for_timeout(200)
    assert number(page, "#tick") == at == number(page, "#end")
    page.tap("#run")
    expect(page.locator("#run")).to_have_attribute("aria-pressed", "true")
    page.tap("#run")
    page.tap('[data-once="8"]')
    page.wait_for_function("document.querySelector('#marks li')?.textContent.startsWith('Hand up')")
    page.locator("#play").click()
    # Keys in a list belong to the list.
    page.locator("#clip").focus()
    page.keyboard.press("e")
    assert number(page, "#tick") == number(page, "#end")
    for name in ("idle", "walk", "run", "greet", "hop"):
        page.select_option("#clip", label="Clip: " + name)
        expect(page.locator("#title")).to_have_text(name)
        later(page, 2)
    expect(page.locator("#situation")).to_contain_text("51 ticks, 1.20 m")
    assert [m.split() for m in marks(page)] == [["Takes", "off", "12"], ["Lands", "36"]]
    page.select_option("#clip", "-1")
    expect(page.locator("#title")).to_have_text("Your run")
    # An action that had no tick yet is gone with the run that it was for.
    for leave in ("#time", "#take1"):
        page.click("#take1")
        seek(page, 20)
        page.evaluate("""where => {
            dispatchEvent(new KeyboardEvent("keydown",{code:"KeyE"}))
            const to = document.querySelector(where)
            if (where === "#time") { to.value = 20; to.dispatchEvent(new Event("input")) } else to.click()
        }""", leave)
        at = number(page, "#tick")
        page.keyboard.down("d")
        later(page, at + 12)
        page.keyboard.up("d")
        page.keyboard.press("p")
        expect(page.locator("#weights")).not_to_contain_text("greet")
    # The page turns all clocks into ticks, so a slow frame loses none.
    page.click("#take0")
    seek(page, 0)
    page.evaluate("""() => {
        const wait = ms => { const t = performance.now(); while (performance.now()-t < ms); }
        window.began = performance.now()
        document.querySelector("#play").click()
        wait(400)
    }""")
    page.wait_for_timeout(600)
    shown, spent = page.evaluate("() => [Number(document.querySelector('#tick').textContent),(performance.now()-began)*.06]")
    page.click("#play")
    assert spent - 16 < shown <= spent + 1, (shown, spent)


def files(page, root, where):
    """A character that is no good leaves the one on the screen."""
    seek(page, 300)
    before = pixels(page), marks(page)
    pack = (root / "lamplighter.fwc").read_bytes()
    bad = where / "bad.fwc"
    for data, why in [(b"", "stays"), (b"not a character", "stays"), (pack[:-4], "stays"), (pack[:5000] + b"!" + pack[5001:], "stays")]:
        bad.write_bytes(data)
        page.set_input_files("#file", bad)
        expect(page.locator("#message")).to_contain_text(why)
        assert (pixels(page), marks(page)) == before and number(page, "#tick") == 300
        page.locator("canvas").click(position={"x": 300, "y": 90})
        expect(page.locator("#message")).to_be_hidden()
    page.set_input_files("#file", root / "lamplighter.fwc")
    page.wait_for_timeout(300)
    expect(page.locator("#message")).to_be_hidden()
    assert (pixels(page), marks(page)) == before


def device(page):
    """The graphics device goes and comes back."""
    before = pixels(page)
    page.evaluate("""() => {
        window.loss = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        loss.loseContext()
    }""")
    expect(page.locator("#message")).to_contain_text("Waiting for graphics")
    page.evaluate("loss.restoreContext()")
    expect(page.locator("#message")).to_be_hidden()
    assert pixels(page) == before


def sizes(page):
    for w, h in [(1120, 680), (390, 844), (320, 568), (740, 375), (568, 320)]:
        page.set_viewport_size({"width": w, "height": h})
        assert page.evaluate("document.body.scrollWidth <= innerWidth && document.body.scrollHeight <= innerHeight")
        for name in ("#joints", "#choose", "#clip", "#play", "#prev", "#next", "#take0", "#take1", "#time", "#run",
                     '[data-hold="1"]', '[data-hold="2"]', '[data-once="8"]', '[data-once="16"]'):
            hit = page.locator(name).evaluate("""x => {
                const r = x.getBoundingClientRect(), at = document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)
                return r.left>=0 && r.right<=innerWidth && r.top>=0 && r.bottom<=innerHeight && (x===at || x.contains(at))
            }""")
            assert hit, (w, h, name)
        page.tap("#joints")
        expect(page.locator("#joints")).to_have_attribute("aria-pressed", "true")
        page.tap("#joints")
        page.tap("#next")
        page.tap("#prev")


def main():
    root = Path(sys.argv[1]).resolve()
    if sys.argv[-1] == "--numbers":
        return numbers(root, Path(sys.argv[2]))
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as temporary:
        chrome = pw.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        page = chrome.new_page(viewport={"width": 1120, "height": 680}, has_touch=True)
        page.context.set_offline(True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        # Keep the picture after Chrome shows it, so that the test can read it.
        page.add_init_script("""const get=HTMLCanvasElement.prototype.getContext
            HTMLCanvasElement.prototype.getContext=function(type,options) {
                return get.call(this,type,type==='webgl2'?{...options,preserveDrawingBuffer:true}:options)
            }""")
        page.goto((root / "lamplighter.html").as_uri())
        page.wait_for_selector("body[data-ready]", state="attached")
        pictures(page, root)
        watch(page)
        try_again(page)
        hands(page)
        files(page, root, Path(temporary))
        device(page)
        sizes(page)
        assert not errors, errors
        print(f"Chrome {chrome.version}: keys, pointer, touch, takes, clips, files, lost graphics and five window sizes passed.")
        chrome.close()


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) not in (2, 4):
        raise SystemExit("Usage: python verify.py BUILD | BUILD TRACE --numbers (assertions required)")
    main()
