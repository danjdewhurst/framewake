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

NUMBERS = 2 * 14 + 12 * (18 + 20) + 96
WORDS, NOTES = 112, 60
FILES = ("lamplighter.fwc", "ferryman.fwc", "lamplighter.sockets.json", "ferryman.sockets.json", "wares.json")
TICKS = (0, 115, 240, 300, 470, 560)


def numbers(root, trace):
    """The Linux library plays the inputs of trace.mjs."""
    blob = trace.read_bytes()
    fork, count, size = struct.unpack_from("<iii", blob)
    inputs, rows = blob[12:12 + count], blob[12 + count:]
    lib = c.CDLL(str(root / "por.so"))
    lib.por_open.restype = c.c_uint64
    lib.por_open.argtypes = [c.c_char_p, c.c_size_t] * 5
    for name, args in {"drive": [c.c_uint32], "seek": [c.c_int, c.c_int], "end": [c.c_int], "drop": [], "read": [c.c_void_p, c.c_size_t],
                       "pose": [c.c_void_p, c.c_size_t], "log": [c.c_void_p, c.c_size_t], "save": [c.c_void_p, c.c_size_t]}.items():
        getattr(lib, "por_" + name).argtypes = [c.c_uint64, *args]
    for name in ("drive", "seek", "read"):
        getattr(lib, "por_" + name).restype = c.c_bool
    files = [(root / f).read_bytes() for f in FILES]
    run = lib.por_open(*(x for f in files for x in (f, len(f))))
    assert run and lib.por_seek(run, 0, fork)
    assert all(lib.por_drive(run, i) for i in inputs)
    ints, pose, save = (c.c_int32 * WORDS)(), (c.c_double * NUMBERS)(), (c.c_uint8 * 65536)()
    at = ticks = 0
    for take in range(2):
        for tick in range(lib.por_end(run, take) + 1):
            notes = (c.c_int32 * NOTES)()
            assert lib.por_seek(run, take, tick) and lib.por_read(run, ints, WORDS)
            assert lib.por_log(run, notes, NOTES) >= 0
            assert lib.por_pose(run, pose, NUMBERS) == NUMBERS
            row = bytes(ints) + bytes(notes) + bytes(save[:lib.por_save(run, save, len(save))]) + bytes(pose)
            assert len(row) == size and rows[at:at + size] == row, (take, tick)
            at += size
            ticks += 1
    assert at == len(rows)
    lib.por_drop(run)
    print(f"Linux and Wasm have the same {ticks} ticks bit by bit: rules, log, save, 38 joints, every item and a checksum of all points and normals.")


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
    native = subprocess.check_output([root / "porters", "--check"], timeout=60,
                                     env={**os.environ, "SDL_VIDEODRIVER": "offscreen", "LP_NUM_THREADS": "2"})
    size = 640 * 360 * 4
    assert len(native) == size * len(TICKS)
    page.locator("canvas").evaluate("x => { x.style.width='640px'; x.style.height='360px' }")
    worst = 0
    for i, tick in enumerate(TICKS):
        if i % 2 != pressed(page, "#lines"):
            page.click("#lines")
        page.select_option("#who", str(i % 3))
        seek(page, tick)
        mine, theirs = pixels(page), native[i * size:(i + 1) * size]
        assert len(mine) == size and len(set(mine)) > 40
        gaps = [abs(x - y) for n, (x, y) in enumerate(zip(mine, theirs)) if n % 4 != 3]
        mean, far = sum(gaps) / len(gaps), sum(g > 24 for g in gaps) / len(gaps)
        worst = max(worst, mean)
        assert mean < 2.5 and far < .03, (tick, mean, far)
    print(f"Linux and Chrome show the same quay in {len(TICKS)} views, mean difference at most {worst:.2f} of 255.")
    page.locator("canvas").evaluate("x => x.removeAttribute('style')")
    page.click("#lines")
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


def log(page):
    return page.locator("#log li").all_inner_texts()


def shown(page):
    return pixels(page), table(page), log(page)


HAVE = ["Storm lamp", "–", "Basket", "Boathook", "–", "Crate"]


def watch(page):
    """The recording, and one clip at a time with something in every socket."""
    expect(page.locator("#title")).to_have_text("Recording")
    seek(page, 560)
    there = shown(page)
    assert table(page) == HAVE and "Basket, hook → Lamplighter, left hand" in log(page)[0]
    page.keyboard.press("Comma")
    expect(page.locator("#tick")).to_have_text("559")
    page.keyboard.press("Period")
    assert shown(page) == there
    # Back over a change, and forwards again.
    seek(page, 423)
    assert table(page)[5] == "–"
    seek(page, 424)
    assert table(page)[5] == "Crate"
    page.click("#play")
    later(page, 430)
    page.click("#play")
    seek(page, number(page, "#end"))
    assert page.locator("#next").is_disabled()
    for name in ("idle", "walk", "run"):
        page.select_option("#show", label="Clip: " + name)
        later(page, 1)
        assert set(table(page)) == {"–"} and not log(page)
    page.select_option("#show", "1")
    expect(page.locator("#title")).to_have_text("Rest poses")
    assert page.locator("#play").is_disabled()
    page.select_option("#show", "0")
    seek(page, 560)
    assert shown(page) == there


def still(page):
    """No button and no key plays on from a pose that is shown alone."""
    page.click("#take0")
    seek(page, 560)
    end = page.evaluate("document.querySelector('#take1').disabled")
    page.select_option("#show", "1")
    before = pixels(page)
    for name in ('[data-act="3"]', '[data-act="5"]', '[data-hold="1"]'):
        assert page.locator(name).get_attribute("aria-disabled") == "true"
        page.tap(name, force=True)
    page.locator("canvas").focus()
    for key in "ghad":
        page.keyboard.press(key)
    page.wait_for_timeout(200)
    expect(page.locator("#title")).to_have_text("Rest poses")
    assert pixels(page) == before
    page.select_option("#show", "0")
    expect(page.locator("#tick")).to_have_text("560")
    assert page.evaluate("document.querySelector('#take1').disabled") == end


def end_of_mine(page):
    page.click("#take1")
    expect(page.locator("#title")).to_have_text("Your run")
    seek(page, 560)
    return number(page, "#end"), shown(page)


def act(page, name):
    return page.locator(f'[data-act="{name}"]')


def take_over(page):
    """Swap what is in two hands, go back before it, and find the recording as it was."""
    end = number(page, "#end")
    seek(page, 560)
    there = shown(page)
    page.locator("canvas").focus()
    page.keyboard.press("g")
    later(page, 600)
    expect(page.locator("#title")).to_have_text("You play")
    page.keyboard.press("p")
    expect(page.locator("#title")).to_have_text("Your run")
    swapped = ["Boathook", "–", "Basket", "Storm lamp", "–", "Crate"]
    assert table(page) == swapped
    both = [line.split()[0] for line in log(page)[:2]]
    assert both[0] == both[1]
    tick = int(both[0])
    # One tick before the swap nobody has anything else, and a tick has both.
    seek(page, tick - 1)
    assert table(page) == HAVE
    seek(page, tick)
    assert table(page) == swapped
    # Do something else from there. The swap and its notes are gone.
    seek(page, 561)
    assert act(page, 5).get_attribute("aria-disabled") == "true"
    seek(page, 560)
    page.keyboard.press("h")
    later(page, 600)
    page.click("#play")
    assert table(page)[0] == "–" and table(page)[2] == "Basket + Storm lamp" and "Basket, hook" in log(page)[0]
    assert not any("Ferryman, left hand" in line and int(line.split()[0]) > 560 for line in log(page))
    mine = number(page, "#end")
    page.click("#take0")
    expect(page.locator("#end")).to_have_text(str(end))
    seek(page, 560)
    assert shown(page) == there
    page.click("#take1")
    expect(page.locator("#end")).to_have_text(str(mine))
    # A finger on a button, and a page that loses it. Then the other porter.
    walk = page.locator('[data-hold="1"]')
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
    page.tap("#me1")
    assert pressed(page, "#me1") and not pressed(page, "#me0")
    page.tap("#run")
    assert pressed(page, "#run")
    page.tap("#run")
    assert act(page, 2).get_attribute("aria-disabled") == "false"
    act(page, 2).tap()
    later(page, at + 40)
    page.click("#play")
    assert table(page)[3:5] == ["–", "Boathook"]
    # With nothing in reach a button does nothing.
    page.tap("#me0")
    for name in range(1, 6):
        if act(page, name).get_attribute("aria-disabled") == "true":
            here = number(page, "#tick")
            act(page, name).tap(force=True)
            page.wait_for_timeout(100)
            assert number(page, "#tick") == here and page.locator("#title").inner_text() == "Your run"


def refused(page, why, before):
    expect(page.locator("#message")).to_contain_text(why)
    expect(page.locator("#message")).to_contain_text("Nothing changed.")
    assert shown(page) == before
    page.locator("canvas").click(position={"x": 400, "y": 200})
    expect(page.locator("#message")).to_be_hidden()


def upload(page, what, name, data):
    with page.expect_file_chooser() as chooser:
        page.click(f'[data-open="{what}"]')
    chooser.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})


def download(page, what, where):
    with page.expect_download() as saved:
        page.click(f'[data-save="{what}"]')
    saved.value.save_as(where / what)
    return (where / what).read_bytes()


def sockets(page, root, where):
    """Move a socket and a grip, and bring files again. What does not fit changes nothing."""
    page.click("#take0")
    page.click("#fitting")
    settled(page)
    page.select_option("#porter", "1")
    page.select_option("#socket", label="left hand")
    page.select_option("#kind", label="Boathook")
    seek(page, 560)
    before = shown(page)
    for box, name, value in (("#place", "y", "0.12"), ("#place", "roll", "35"), ("#grip", "y", "0.3"), ("#grip", "pitch", "10")):
        field = page.locator(f"{box} [name={name}]")
        was = field.input_value()
        field.fill(value)
        field.press("Tab")
        expect(page.locator("#message")).to_be_hidden()
        now = shown(page)
        assert now[0] != before[0] and now[1:] == before[1:]
        field.fill(was)
        field.press("Tab")
        assert shown(page) == before
    # Another joint moves it too, and the socket of the back takes no tool.
    page.select_option("#joint", "head" if page.locator("#joint option", has_text="head").count() else "skull")
    assert shown(page)[1:] == before[1:] and shown(page)[0] != before[0]
    page.select_option("#joint", "palm_l")
    assert shown(page) == before
    page.select_option("#socket", label="back")
    assert page.locator("#kind option").all_inner_texts() == ["Basket", "Crate"]
    page.select_option("#socket", label="left hand")
    page.select_option("#kind", label="Boathook")
    page.locator("#place [name=x]").fill("50")
    page.locator("#place [name=x]").press("Tab")
    refused(page, "10 metres", before)
    assert page.locator("#place [name=x]").input_value() == "0"
    # The same sockets on both at rest, with an item to try.
    page.select_option("#show", "1")
    first = pixels(page)
    page.select_option("#kind", label="Storm lamp")
    assert pixels(page) != first
    page.select_option("#kind", label="Boathook")
    assert pixels(page) == first
    page.select_option("#show", "0")
    mine = download(page, "sockets", where)
    assert [s["name"] for s in json.loads(mine)["sockets"]] == ["left hand", "belt", "back"]
    upload(page, "sockets", "mine.json", mine)
    wares = download(page, "items", where)
    upload(page, "items", "wares.json", wares)
    for name in ("lamplighter", "ferryman"):
        page.select_option("#porter", label=name.capitalize())
        upload(page, "character", name + ".fwc", (root / f"{name}.fwc").read_bytes())
    page.wait_for_timeout(300)
    page.select_option("#socket", label="left hand")
    page.select_option("#kind", label="Boathook")
    expect(page.locator("#message")).to_be_hidden()
    assert shown(page) == before
    for what, data, why in (("sockets", mine.replace(b'"palm_l"', b'"thumb"'), "needs a joint thumb"), ("sockets", b"{}", "not JSON"),
                            ("sockets", (root / FILES[2]).read_bytes(), "another character"), ("sockets", b" " * 70000, "too large"),
                            ("items", wares.replace(b'"Boathook",\n      "class": "tool"', b'"Boathook",\n      "class": "load"'), "would"),
                            ("character", (root / FILES[0]).read_bytes(), "another character"), ("character", b"", ""),
                            ("game", b"no save", "no save for these")):
        upload(page, what, "bad", data)
        refused(page, why, before)
    # A save begins your run with all that they have.
    data = download(page, "game", where)
    seek(page, 100)
    upload(page, "game", "porters.save", data)
    expect(page.locator("#title")).to_have_text("Your run")
    expect(page.locator("#end")).to_have_text("0")
    assert table(page) == HAVE and not log(page)
    # It is there to come back to, also before its first tick.
    page.click("#take0")
    expect(page.locator("#title")).to_have_text("Recording")
    page.click("#take1")
    expect(page.locator("#title")).to_have_text("Your run")
    assert table(page) == HAVE
    page.click("#close")
    expect(page.locator("#fit")).to_be_hidden()
    settled(page)
    page.locator("canvas").focus()
    page.keyboard.press("g")
    later(page, 30)
    page.click("#play")
    assert table(page)[0] == "Boathook"
    page.click("#take0")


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
        reachable(page, ("#show", "#who", "#lines", "#fitting", "#play", "#prev", "#next", "#take0", "#take1", "#time", "#me0", "#me1",
                         '[data-hold="1"]', '[data-hold="2"]', "#run", *(f'[data-act="{n}"]' for n in range(1, 6))), size)
        page.tap("#lines")
        assert pressed(page, "#lines")
        page.tap("#lines")
        page.tap("#fitting")
        for name in ("#close", "#porter", "#socket", "#joint", "#place [name=roll]", "#kind", "#grip [name=roll]", '[data-open="character"]'):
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
        page.goto((root / "porters.html").as_uri())
        page.wait_for_selector("body[data-ready]", state="attached")
        pictures(page, root)
        watch(page)
        assert page.locator("#take1").is_disabled()
        still(page)
        take_over(page)
        mine = end_of_mine(page)
        still(page)
        assert end_of_mine(page) == mine
        sockets(page, root, Path(temporary))
        device(page)
        sizes(page)
        assert not errors, errors
        print(f"Chrome {chrome.version}: keys, pointer, touch, takes, sockets, files, saves, lost graphics and five window sizes passed.")
        chrome.close()


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) not in (2, 4):
        raise SystemExit("Usage: python verify.py BUILD | BUILD TRACE --numbers (assertions required)")
    main()
