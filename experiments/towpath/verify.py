"""Compare the Linux build with the page: every number, then pixels. Then use the page."""

import base64
import ctypes as c
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

if sys.argv[-1] != "--numbers":
    from playwright.sync_api import expect, sync_playwright

NUMBERS = 12 * (18 + 20) + 8
WORDS = 80
FILES = ("lamplighter.fwc", "ferryman.fwc", "ferryman.json")
TICKS = (0, 200, 380, 700, 1100, 1101)


def numbers(root, trace):
    """The Linux library plays the inputs of trace.mjs."""
    blob = trace.read_bytes()
    fork, count = struct.unpack_from("<ii", blob)
    inputs, rows = blob[8:8 + count], blob[8 + count:]
    lib = c.CDLL(str(root / "tow.so"))
    lib.tow_open.restype = c.c_uint64
    lib.tow_open.argtypes = [c.c_char_p, c.c_size_t] * 3
    for name, args in {"drive": [c.c_uint32], "seek": [c.c_int, c.c_int], "end": [c.c_int], "drop": [], "correct": [c.c_bool],
                       "read": [c.c_void_p, c.c_size_t], "pose": [c.c_void_p, c.c_size_t]}.items():
        getattr(lib, "tow_" + name).argtypes = [c.c_uint64, *args]
    for name in ("drive", "seek", "read", "correct"):
        getattr(lib, "tow_" + name).restype = c.c_bool
    files = [(root / f).read_bytes() for f in FILES]
    run = lib.tow_open(*(x for f in files for x in (f, len(f))))
    assert run and lib.tow_seek(run, 0, fork)
    assert all(lib.tow_drive(run, i) for i in inputs)
    ints, pose = (c.c_int32 * WORDS)(), (c.c_double * NUMBERS)()
    at = ticks = 0
    for take in range(2):
        for on in (True, False):
            assert lib.tow_correct(run, on)
            for tick in range(lib.tow_end(run, take) + 1):
                assert lib.tow_seek(run, take, tick) and lib.tow_read(run, ints, WORDS)
                assert lib.tow_pose(run, pose, NUMBERS) == NUMBERS
                row = bytes(ints) + bytes(pose)
                assert rows[at:at + len(row)] == row, (take, on, tick)
                at += len(row)
                ticks += 1
    assert at == len(rows)
    lib.tow_drop(run)
    print(f"Linux and Wasm have the same {ticks} pictures bit by bit: rules, weights, distances, 38 joints and a checksum of all points and normals.")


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


def pressed(page, name):
    return page.locator(name).get_attribute("aria-pressed") == "true"


def pictures(page, root):
    native = subprocess.check_output([root / "towpath", "--check"], timeout=60,
                                     env={**os.environ, "SDL_VIDEODRIVER": "offscreen", "LP_NUM_THREADS": "2"})
    size = 640 * 360 * 4
    assert len(native) == size * len(TICKS)
    page.locator("canvas").evaluate("x => { x.style.width='640px'; x.style.height='360px' }")
    worst = 0
    for i, tick in enumerate(TICKS):
        if i % 2 != pressed(page, "#joints"):
            page.click("#joints")
        page.select_option("#who", str(i % 3))
        if i == 5:
            page.click("#correct")
        seek(page, tick)
        mine, theirs = pixels(page), native[i * size:(i + 1) * size]
        assert len(mine) == size and len(set(mine)) > 40
        gaps = [abs(x - y) for n, (x, y) in enumerate(zip(mine, theirs)) if n % 4 != 3]
        mean, far = sum(gaps) / len(gaps), sum(g > 24 for g in gaps) / len(gaps)
        worst = max(worst, mean)
        assert mean < 2.5 and far < .03, (tick, mean, far)
    print(f"Linux and Chrome show the same path in {len(TICKS)} views, mean difference at most {worst:.2f} of 255.")
    page.locator("canvas").evaluate("x => x.removeAttribute('style')")
    page.click("#joints")
    page.click("#correct")
    page.select_option("#who", "0")


def seek(page, tick):
    page.locator("#time").evaluate("(x,t) => { x.value=t; x.dispatchEvent(new Event('input')) }", tick)
    expect(page.locator("#tick")).to_have_text(str(tick))


def number(page, name):
    return int(page.locator(name).inner_text())


def later(page, tick):
    page.wait_for_function("t => Number(document.querySelector('#tick').textContent)>t", arg=tick)


def table(page):
    return page.locator("tbody td").all_inner_texts()


def shown(page):
    return pixels(page), table(page)


def watch(page):
    """The recording with the correction on and off, and one clip at a time."""
    expect(page.locator("#title")).to_have_text("Recording")
    seek(page, 700)
    there = shown(page)
    assert table(page)[2] == "0.0" and not page.locator("td.off").count()
    page.click("#correct")
    assert shown(page) != there and float(table(page)[2]) > 50
    expect(page.locator("td.off").first).to_be_visible()
    page.keyboard.press("c")
    assert shown(page) == there
    page.keyboard.press("Comma")
    expect(page.locator("#tick")).to_have_text("699")
    page.keyboard.press("Period")
    assert shown(page) == there
    page.click("#play")
    later(page, 705)
    page.click("#play")
    seek(page, number(page, "#end"))
    assert page.locator("#next").is_disabled()
    for name in ("idle", "walk", "run", "greet", "hop"):
        page.select_option("#show", label="Clip: " + name)
        later(page, 1)
        assert set(table(page)) == {"–"}
    page.select_option("#show", "1")
    expect(page.locator("#title")).to_have_text("Rest poses")
    assert page.locator("#play").is_disabled()
    page.select_option("#show", "0")


def take_over(page):
    """Play on from a tick, let go of a handle, and find the recording as it was."""
    end = number(page, "#end")
    seek(page, 700)
    there = shown(page)
    page.locator("canvas").focus()
    page.keyboard.down("h")
    later(page, 720)
    assert table(page)[2] == "0.0"
    page.keyboard.up("h")
    later(page, 745)
    expect(page.locator("#title")).to_have_text("You play")
    page.keyboard.press("p")
    expect(page.locator("#title")).to_have_text("Your run")
    assert table(page)[2] == "–"
    mine = number(page, "#end")
    page.click("#take0")
    expect(page.locator("#end")).to_have_text(str(end))
    seek(page, 700)
    assert shown(page) == there
    page.click("#take1")
    expect(page.locator("#end")).to_have_text(str(mine))
    # A finger on a button, and a page that loses it.
    walk = page.locator("[data-hold]")
    box = walk.bounding_box()
    at = number(page, "#tick")
    page.mouse.move(box["x"] + 20, box["y"] + 20)
    page.mouse.down()
    later(page, at + 12)
    expect(walk).to_have_class("held")
    page.evaluate("dispatchEvent(new Event('blur'))")
    expect(walk).not_to_have_class("held")
    page.mouse.up()
    at = number(page, "#tick")
    page.wait_for_timeout(200)
    assert number(page, "#tick") == at
    page.tap("#run")
    assert pressed(page, "#run")
    page.tap("#run")
    page.tap('[data-once="8"]')
    later(page, at + 4)
    page.click("#play")


def pair(page, name):
    return page.get_by_label("Pair of " + name, exact=True)


def refused(page, why, before):
    expect(page.locator("#message")).to_contain_text(why)
    expect(page.locator("#message")).to_contain_text("stays")
    assert shown(page) == before


def mapping(page, root, where):
    """Change the map. One that does not fit leaves the last good one."""
    page.click("#take0")
    page.click("#mapping")
    expect(page.locator(".pair")).to_have_count(18)
    settled(page)
    expect(page.locator("#fitted")).to_contain_text("1.463 times")
    seek(page, 300)
    before = shown(page)
    pair(page, "shin.L").select_option("")
    refused(page, "needs a pair", before)
    assert pair(page, "shin.L").input_value() == "calf_l"
    # The bag is a joint too, but no head hangs there.
    pair(page, "head").select_option("satchel")
    refused(page, "satchel hangs on", before)
    assert pair(page, "head").input_value() == "skull"
    page.fill("#scale", "9")
    page.press("#scale", "Tab")
    refused(page, "speed", before)
    assert page.locator("#scale").input_value() == "1.463"
    # A head without a pair is a map that fits, and so is the head back again.
    pair(page, "head").select_option("")
    expect(page.locator("#message")).to_be_hidden()
    expect(page.locator("#fitted")).to_contain_text("skull")
    pair(page, "head").select_option("skull")
    expect(page.locator("#fitted")).not_to_contain_text("skull")
    assert shown(page) == before
    # The hips also move from their place. The pair still knows it when it returns.
    pair(page, "hips").select_option("")
    expect(page.locator("#message")).to_be_hidden()
    assert shown(page) != before
    pair(page, "hips").select_option("pelvis")
    expect(page.locator("#message")).to_be_hidden()
    assert shown(page) == before
    arm = page.locator(".pair", has_text="arm.L").first.locator("input")
    arm.uncheck()
    assert shown(page) != before
    page.locator(".pair", has_text="arm.L").first.locator("input").check()
    assert shown(page) == before
    with page.expect_download() as saved:
        page.click("#savemap")
    mine = where / "map.json"
    saved.value.save_as(mine)
    assert {k: v for k, v in json.loads(mine.read_text()).items() if k != "joints"}["scale"] == 1.463
    page.set_input_files("#mapfile", mine)
    expect(page.locator("#message")).to_be_hidden()
    assert shown(page) == before
    bad = where / "bad"
    for data in (b"", b"{}", mine.read_bytes().replace(b"calf_l", b"knee_l"), b" " * 70000):
        bad.write_bytes(data)
        page.set_input_files("#mapfile", {"name": "bad.json", "mimeType": "application/json", "buffer": data})
        refused(page, "The map stays.", before)
        page.locator("canvas").click(position={"x": 400, "y": 200})
        expect(page.locator("#message")).to_be_hidden()
    pack = (root / "ferryman.fwc").read_bytes()
    lamp = (root / "lamplighter.fwc").read_bytes()
    for data in (b"", pack[:-4], pack[:5000] + b"!" + pack[5001:], lamp):
        page.set_input_files("#characterfile", {"name": "bad.fwc", "mimeType": "application/octet-stream", "buffer": data})
        refused(page, "The ferryman stays.", before)
        page.locator("canvas").click(position={"x": 400, "y": 200})
    page.set_input_files("#characterfile", root / "ferryman.fwc")
    page.wait_for_timeout(300)
    expect(page.locator("#message")).to_be_hidden()
    assert shown(page) == before
    page.click("#close")
    expect(page.locator("#map")).to_be_hidden()
    settled(page)


def settled(page):
    """The picture has the size of its place again."""
    page.wait_for_function("() => { const x = document.querySelector('canvas'); return Math.abs(x.width/x.height-x.clientWidth/x.clientHeight)<.01 }")


def device(page):
    """The graphics device goes and comes back."""
    before = shown(page)
    page.evaluate("""() => {
        window.loss = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        loss.loseContext()
    }""")
    expect(page.locator("#message")).to_contain_text("Waiting for graphics")
    page.evaluate("loss.restoreContext()")
    expect(page.locator("#message")).to_be_hidden()
    assert shown(page) == before


def reachable(page, names, size):
    for name in names:
        hit = page.locator(name).first.evaluate("""x => {
            const r = x.getBoundingClientRect(), at = document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)
            return r.left>=0 && r.right<=innerWidth && r.top>=0 && r.bottom<=innerHeight && (x===at || x.contains(at))
        }""")
        assert hit, (size, name)


def sizes(page):
    for size in [(1120, 680), (390, 844), (320, 568), (740, 375), (568, 320)]:
        page.set_viewport_size({"width": size[0], "height": size[1]})
        assert page.evaluate("document.body.scrollWidth <= innerWidth && document.body.scrollHeight <= innerHeight"), size
        reachable(page, ("#show", "#who", "#joints", "#correct", "#mapping", "#play", "#prev", "#next", "#take0", "#take1", "#time",
                         "[data-hold]", "#run", "#hold", "[data-once]"), size)
        page.tap("#joints")
        assert pressed(page, "#joints")
        page.tap("#joints")
        page.tap("#mapping")
        page.locator(".pair select").first.scroll_into_view_if_needed()
        reachable(page, ("#close", "#scale", ".pair select", "#savemap", "#openmap", "#opencharacter"), size)
        last = page.locator(".pair select").last
        last.scroll_into_view_if_needed()
        assert last.evaluate("x => { const r=x.getBoundingClientRect(); return x===document.elementFromPoint(r.x+r.width/2,r.y+r.height/2) }"), size
        page.tap("#close")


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
        page.goto((root / "towpath.html").as_uri())
        page.wait_for_selector("body[data-ready]", state="attached")
        pictures(page, root)
        watch(page)
        take_over(page)
        mapping(page, root, Path(temporary))
        device(page)
        sizes(page)
        assert not errors, errors
        print(f"Chrome {chrome.version}: keys, pointer, touch, takes, the map, files, lost graphics and five window sizes passed.")
        chrome.close()


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) not in (2, 4):
        raise SystemExit("Usage: python verify.py BUILD | BUILD TRACE --numbers (assertions required)")
    main()
