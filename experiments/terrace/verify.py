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

WIDE, DEEP, END = 18, 12, 1800
HEAD, NOTES = 48 + 13 * 5, 20
LOOK = (.25, .82, .16)
TICKS = (0, 360, 700, 1100, 300, 900)


def library(root):
    lib = c.CDLL(str(root / "ter.so"))
    lib.ter_open.restype = c.c_uint64
    for name, args in {"seek": [c.c_int, c.c_int], "drop": [], "read": [c.c_void_p, c.c_size_t], "log": [c.c_void_p, c.c_size_t],
                       "mesh": [c.c_void_p, c.c_size_t], "load": [c.c_char_p, c.c_size_t, c.c_void_p, c.c_size_t],
                       "pick": [c.c_double] * 6 + [c.c_void_p, c.c_size_t]}.items():
        getattr(lib, "ter_" + name).argtypes = [c.c_uint64, *args]
    for name in ("seek", "read", "mesh", "pick"):
        getattr(lib, "ter_" + name).restype = c.c_bool
    return lib


def numbers(root, trace):
    """The Linux library plays the plans that trace.mjs saved."""
    blob, lib = trace.read_bytes(), library(root)
    takes, size = struct.unpack_from("<ii", blob)
    assert takes > 3 and size == 4 * (HEAD + NOTES)
    run, why = lib.ter_open(), c.create_string_buffer(400)
    at = 8
    for take in range(takes):
        n = struct.unpack_from("<i", blob, at)[0]
        plan = blob[at + 4:at + 4 + n]
        at += 4 + n
        said = lib.ter_load(run, plan, n, why, len(why))
        assert said == 0, why.raw[:said]
        for tick in range(END + 1):
            ints, notes = (c.c_int32 * HEAD)(), (c.c_int32 * NOTES)()
            assert lib.ter_seek(run, 1, tick) and lib.ter_read(run, ints, HEAD) and lib.ter_log(run, notes, NOTES) >= 0
            # These say what the session did and nothing about the run.
            for i in (3, 4, 5, 23):
                ints[i] = 0
            assert bytes(ints) + bytes(notes) == blob[at:at + size], (take, tick)
            at += size
            if tick % 600 == 0:
                mesh = (c.c_uint32 * 8)()
                assert lib.ter_mesh(run, mesh, 8) and mesh[:4] == mesh[4:]
    assert at == len(blob)
    # Numbers at the ends of their range are refused here as in Wasm.
    for value in (-2**31, 2**31 - 1):
        for change in (lambda p: p["acts"][0].update(x=value), lambda p: p["acts"][0].update(z=value), lambda p: p["tiles"][3].update(deck=value),
                       lambda p: p["tiles"][3].update(height=value), lambda p: p["limits"].update(width=value)):
            bad = json.loads(plan)
            change(bad)
            bad = json.dumps(bad).encode()
            assert lib.ter_load(run, bad, len(bad), why, len(why)) > 0
    ints = (c.c_int32 * HEAD)()
    assert lib.ter_seek(run, 1, END) and lib.ter_read(run, ints, HEAD) and bytes(ints)[4 * 48:] == blob[len(blob) - size + 4 * 48:len(blob) - 4 * NOTES]
    lib.ter_drop(run)
    print(f"Linux and Wasm have the same {takes * (END + 1)} ticks of {takes} plans: gardeners, ways, notes, squares and checks.")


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


def seek(page, tick):
    page.locator("#time").evaluate("(x,t) => { x.value=t; x.dispatchEvent(new Event('input')) }", tick)
    expect(page.locator("#tick")).to_have_text(str(tick))


def text(page, name):
    return page.locator(name).inner_text()


def people(page):
    return page.locator("#people span").all_inner_texts()


def shown(page):
    return pixels(page), people(page), page.locator("#log li").all_text_contents()


def later(page, tick):
    page.wait_for_function("t => Number(document.querySelector('#tick').textContent)>t", arg=tick)


def quiet(page):
    expect(page.locator("#message")).to_be_hidden()


def keys(page, tool, a, b):
    """Mark the tiles from `a` to `b` in one row or column with the arrow keys, and use the tool."""
    page.locator("canvas").focus()
    page.keyboard.press("Escape")
    page.keyboard.press(str(tool))
    page.keyboard.press("ArrowUp")
    x, z = 8, 9
    for shift, (tx, tz) in (("", a), ("Shift+", b)):
        while (x, z) != (tx, tz):
            name = "ArrowRight" if x < tx else "ArrowLeft" if x > tx else "ArrowDown" if z < tz else "ArrowUp"
            x, z = (x + (x < tx) - (x > tx), z) if x != tx else (x, z + (z < tz) - (z > tz))
            page.keyboard.press(shift + name)
    page.keyboard.press("Enter")


def cells(data):
    """The mean colours of squares of 4 by 4 pixels. Only Chrome smooths the edges, and a line of the
    mesh is hardly as wide as a pixel. So single pixels differ where the picture is the same."""
    lines = [[data[y * 2560 + k:(y + 1) * 2560:4] for k in range(3)] for y in range(360)]
    return [sum(sum(lines[y + j][k][x:x + 4]) for j in range(4)) / 16 for y in range(0, 360, 4) for k in range(3) for x in range(0, 640, 4)]


def pictures(page, root):
    native = subprocess.check_output([root / "terrace", "--check"], timeout=60,
                                     env={**os.environ, "SDL_VIDEODRIVER": "offscreen", "LP_NUM_THREADS": "2"})
    size = 640 * 360 * 4
    assert len(native) == size * len(TICKS)
    page.locator("canvas").evaluate("x => { x.style.width='640px'; x.style.height='360px' }")
    worst = 0
    for i, tick in enumerate(TICKS):
        if i == 4:
            seek(page, 0)
            keys(page, 1, (1, 5), (2, 5))
            quiet(page)
        if (i % 2 == 0) != pressed(page, "#mesh"):
            page.click("#mesh")
        seek(page, tick)
        mine, theirs = pixels(page), native[i * size:(i + 1) * size]
        assert len(mine) == size and len(set(mine)) > 40
        gaps = [abs(x - y) for x, y in zip(cells(mine), cells(theirs))]
        mean, far = sum(gaps) / len(gaps), sum(g > 24 for g in gaps) / len(gaps)
        worst = max(worst, mean)
        assert mean < 1.5 and far < .005, (tick, mean, far)
    print(f"Linux and Chrome show the same garden in {len(TICKS)} views, mean difference of squares of 4 by 4 pixels at most {worst:.2f} of 255.")
    page.locator("canvas").evaluate("x => x.removeAttribute('style')")
    page.click("#mesh")
    page.click("#undo")
    expect(page.locator("#undo")).to_be_disabled()


def watch(page):
    """The recording, tick by tick and by the clock."""
    page.click("#take0")
    expect(page.locator("#title")).to_have_text("Recording")
    for name in ("#gate", '[data-tool="1"]', '[data-tool="9"]'):
        assert page.locator(name).is_disabled()
    seek(page, 700)
    there = shown(page)
    page.locator("canvas").focus()
    page.keyboard.press("Comma")
    expect(page.locator("#tick")).to_have_text("699")
    page.keyboard.press("Period")
    assert shown(page) == there
    page.click("#play")
    later(page, 710)
    page.click("#play")
    at = int(text(page, "#tick"))
    page.wait_for_timeout(150)
    assert int(text(page, "#tick")) == at
    seek(page, END)
    assert page.locator("#next").is_disabled()
    seek(page, 700)
    assert shown(page) == there
    page.click("#take1")
    expect(page.locator("#title")).to_have_text("Your run")
    assert shown(page) == there and text(page, "#differs") == "Your run is the same as the recording."


def slope(page):
    """Make a slope too steep, see who goes another way, and undo it."""
    seek(page, 700)
    before = shown(page)
    seek(page, 300)
    walks = people(page)
    seek(page, 0)
    keys(page, 1, (1, 5), (2, 5))
    quiet(page)
    assert text(page, "#differs") == "The runs are not the same from the start."
    assert "agrees in all" in text(page, "#checked")
    page.click("#limits")
    assert int(page.locator("#key li").nth(1).locator("span").inner_text()) == 8
    assert "baked" in text(page, "#baked") and "of 864" in text(page, "#baked")
    page.click("#close")
    seek(page, 300)
    assert people(page) != walks
    seek(page, 700)
    after = shown(page)
    assert after != before
    page.keyboard.press("Control+z")
    assert shown(page) == before
    page.keyboard.press("Control+Shift+z")
    assert shown(page) == after
    page.click("#take0")
    assert shown(page) == before
    page.click("#take1")
    page.click("#undo")
    assert shown(page) == before
    # From a later tick everything before it stays.
    seek(page, 300)
    page.click("#gate")
    quiet(page)
    assert text(page, "#differs") == "Both runs are the same up to tick 299."
    assert text(page, "#gate") in ("Open gate", "Shut gate")
    page.click("#undo")
    assert text(page, "#differs") == "Your run is the same as the recording."


def spots(page, lib, run):
    """Where a tile is on the page, as the Linux library sees it."""
    box = page.locator("canvas").bounding_box()
    found, out = {}, (c.c_int32 * 5)()
    for j in range(8, int(box["height"]) - 8, 8):
        for i in range(8, int(box["width"]) - 8, 8):
            x, y = 2 * i / box["width"] - 1, 1 - 2 * j / box["height"]
            if lib.ter_pick(run, box["width"] / box["height"], *LOOK, x, y, out, 5) and not out[0]:
                place = (box["x"] + i, box["y"] + j)
                # Nothing of the page may lie on top.
                if page.evaluate("([x,y]) => document.elementFromPoint(x,y)?.tagName === 'CANVAS'", place):
                    found.setdefault(divmod(out[1], WIDE)[::-1], []).append(place)
    return {at: places[len(places) // 2] for at, places in found.items()}


def plan(page, where):
    if page.locator("#panel").is_hidden():
        page.click("#limits")
    with page.expect_download() as saved:
        page.click("#save")
    saved.value.save_as(where / "terrace.json")
    page.click("#close")
    return json.loads((where / "terrace.json").read_bytes())


def drag(page, a, b):
    page.mouse.move(*a)
    page.mouse.down()
    page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    page.mouse.move(*b)
    page.mouse.up()


def pointer(page, root, where):
    """Tools with a mouse and a finger."""
    lib = library(root)
    run = lib.ter_open()
    assert lib.ter_seek(run, 1, 0)
    seek(page, 0)
    at = spots(page, lib, run)
    lib.ter_drop(run)
    assert len(at) > 120, len(at)
    old = plan(page, where)
    free = [(x, z) for x, z in sorted(at) if old["tiles"][z * WIDE + x] == old["tiles"][10 * WIDE + 8]]
    row = next(((x, z) for x, z in free if z in (8, 9) and x > 7 and all((x + k, z) in free for k in range(4))), None)
    assert row, sorted(free)
    page.click('[data-tool="7"]')
    drag(page, at[row], at[(row[0] + 2, row[1])])
    quiet(page)
    new = plan(page, where)
    assert len(new["acts"]) == len(old["acts"]) + 1
    act = next(a for a in new["acts"] if a not in old["acts"])
    assert act["tick"] == 0 and [(t["at"], t["tile"]["thing"]) for t in act["tiles"]] == [(row[1] * WIDE + row[0] + k, 2) for k in range(3)]
    # The same tool takes them away, and a finger does what a mouse does.
    page.click('[data-tool="6"]')
    page.touchscreen.tap(*at[(row[0] + 3, row[1])])
    quiet(page)
    tiles = [t for a in plan(page, where)["acts"] if a["tick"] == 0 for t in a["tiles"]]
    assert (row[1] * WIDE + row[0] + 3, 1) in [(t["at"], t["tile"]["thing"]) for t in tiles]
    # A finger that the system takes away changes nothing.
    page.locator("canvas").evaluate("""(x,[a,b]) => {
        const send = (type,p) => x.dispatchEvent(new PointerEvent(type,{pointerId:77,isPrimary:true,button:0,buttons:1,clientX:p[0],clientY:p[1],bubbles:true}))
        x.setPointerCapture = () => {}
        send("pointerdown",a); send("pointermove",b); send("pointercancel",b)
        delete x.setPointerCapture
    }""", [at[row], at[(row[0] + 2, row[1])]])
    page.click("#undo")
    page.click("#undo")
    assert plan(page, where) == old
    expect(page.locator("#undo")).to_be_disabled()
    # The lift has its tiles, and nobody is built in.
    shown_before = shown(page)
    page.click('[data-tool="1"]')
    said = set()
    for place in list(at.values())[::6]:
        page.mouse.click(*place)
        if page.locator("#message").is_visible():
            said.add(text(page, "#message"))
            page.keyboard.press("Escape")
        else:
            page.click("#undo")
        assert shown(page)[1:] == shown_before[1:]
    assert said, "nothing was refused"
    page.click('[data-tool="0"]')
    # A drag turns the camera and nothing else.
    before = pixels(page)
    drag(page, at[row], (at[row][0] + 90, at[row][1] + 30))
    assert pixels(page) != before and page.locator("#trial").is_hidden() and text(page, "#differs").endswith("recording.")
    drag(page, at[row], (at[row][0] - 90, at[row][1] - 30))
    return at


def tries(page, at):
    """Try ways with figures, and send one."""
    seek(page, 1700)
    page.locator("#people button").nth(1).click()
    for place in at.values():
        page.mouse.click(*place)
        if page.locator("#trial").is_visible() and page.locator("#people button").nth(1).get_attribute("aria-pressed") == "true":
            break
        page.locator("#people button").nth(1).click()
    figures = text(page, "#figures")
    assert "Birch to this place" in figures and "Steepest slope" in figures and "of 60 %" in figures, figures
    seconds = float(page.locator("#figures span").nth(3).inner_text().split()[0])
    page.click("#send")
    quiet(page)
    assert text(page, "#differs") == "Both runs are the same up to tick 1699."
    assert page.locator("#trial").is_hidden()
    seek(page, 1701)
    assert people(page)[1].startswith("walks") or seconds < .1
    page.click("#undo")
    # Keys do the same.
    seek(page, 1700)
    page.locator("canvas").focus()
    page.keyboard.press("0")
    for _ in range(5):
        page.keyboard.press("q")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("Enter")
    assert page.locator("#trial").is_visible() or page.locator("#message").is_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#trial")).to_be_hidden()


def limits(page):
    seek(page, 700)
    before = shown(page)
    page.click("#limits")
    settled(page)
    fields = {"slope": ("20", 1), "height": ("2.4", 2), "width": ("0.9", 3)}
    done = set()
    for name, (value, row) in fields.items():
        count = lambda: int(page.locator("#key li").nth(row).locator("span").inner_text())
        field = page.locator("#" + name)
        was, old = count(), field.input_value()
        field.fill(value)
        field.press("Tab")
        if page.locator("#message").is_visible():
            # Somebody has no room at the start then, and the old limit is there again.
            assert field.input_value() == old and count() == was
            continue
        assert count() > was, name
        done.add(name)
        page.click("#undo")
        assert field.input_value() == old and count() == was
    assert {"slope", "height"} <= done, done
    page.fill("#width", "7")
    page.locator("#width").press("Tab")
    expect(page.locator("#message")).to_contain_text("not possible")
    assert page.input_value("#width") == "0.5"
    page.click("#close")
    settled(page)
    assert shown(page) == before


def files(page, where):
    seek(page, 0)
    keys(page, 1, (1, 5), (2, 5))
    quiet(page)
    saved = plan(page, where)
    page.click("#limits")
    page.click("#again")
    quiet(page)
    page.click("#close")
    settled(page)
    assert text(page, "#differs") == "Your run is the same as the recording."
    good = json.dumps(saved).encode()
    for data, say in ((b"{}", "no plan"), (b"\xff\xfe", "no plan"), (good[:-3], "no plan"), (good.replace(b'"height": 80', b'"height": 999', 1), "damaged"),
                      (b"", "no plan"), (b" " * 4_000_001, "too large"), (good, None)):
        before = shown(page)
        page.set_input_files("#file", {"name": "terrace.json", "mimeType": "application/json", "buffer": data})
        if say:
            expect(page.locator("#message")).to_contain_text(say)
            assert shown(page) == before
            page.click("#prev") if page.locator("#prev").is_enabled() else page.keyboard.press("Escape")
        else:
            expect(page.locator("#differs")).to_have_text("The runs are not the same from the start.")
    quiet(page)
    assert plan(page, where) == saved
    page.click("#undo")
    assert text(page, "#differs") == "Your run is the same as the recording."


def settled(page):
    """The picture has the size of its place again."""
    page.wait_for_function("() => { const x = document.querySelector('canvas'); return Math.abs(x.width/x.height-x.clientWidth/x.clientHeight)<.01 }")


def device(page):
    """The graphics device goes and comes back."""
    settled(page)
    before = shown(page)
    page.evaluate("""() => {
        window.loss = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        loss.loseContext()
    }""")
    expect(page.locator("#message")).to_contain_text("Waiting for graphics")
    page.evaluate("loss.restoreContext()")
    quiet(page)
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
        settled(page)
        assert page.evaluate("document.body.scrollWidth <= innerWidth && document.body.scrollHeight <= innerHeight"), size
        reachable(page, ("#undo", "#redo", "#mesh", "#ways", "#limits", "#play", "#prev", "#next", "#take0", "#take1", "#time", "#gate",
                         *(f'[data-tool="{n}"]' for n in range(10)), *(f"#people button:nth-child({n})" for n in range(1, 6))), size)
        page.tap("#ways")
        assert not pressed(page, "#ways")
        page.tap("#ways")
        page.tap("#limits")
        for name in ("#close", "#slope", "#height", "#width", "#step", "#save", "#open", "#again"):
            page.locator(name).scroll_into_view_if_needed()
            reachable(page, (name,), size)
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
        page.goto((root / "terrace.html").as_uri())
        page.wait_for_selector("body[data-ready]", state="attached")
        where = Path(temporary)
        pictures(page, root)
        watch(page)
        slope(page)
        at = pointer(page, root, where)
        tries(page, at)
        limits(page)
        files(page, where)
        device(page)
        sizes(page)
        assert not errors, errors
        print(f"Chrome {chrome.version}: keys, pointer, touch, takes, tools, ways, limits, undo, files, lost graphics and five window sizes passed.")
        chrome.close()


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) not in (2, 4):
        raise SystemExit("Usage: python verify.py BUILD | BUILD TRACE --numbers (assertions required)")
    main()
