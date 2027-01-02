"""Compare the Linux build with the page: every tick, pixels and cost. Then use the page."""

import base64
import json
from pathlib import Path
import statistics
import struct
import sys

from playwright.sync_api import expect, sync_playwright

GAMES = ("Gantry", "Skyhook")
TUNINGS = ("as made", "at the limit")


def gaps(mine, theirs):
    assert len(mine) == len(theirs) == 640 * 360 * 4
    found = [abs(x - y) for n, (x, y) in enumerate(zip(mine, theirs)) if n % 4 != 3]
    return sum(found) / len(found), sum(g > 24 for g in found) / len(found)


def compare(page, root):
    """The steps of check.mjs here, and those of host.c from its files."""
    web = page.evaluate("check()")
    files = root / "check"
    lines = [json.loads(x) for x in (files / "rows.jsonl").read_text().splitlines()]
    linux, counts, kept = [x for x in lines if isinstance(x, list)], [x for x in lines if "layers" in x], lines[-1]
    raw = (files / "sums.bin").read_bytes()
    alone = (root / "linux.sums").read_text().split()
    assert [f"{x:016x}" for x in struct.unpack(f"<{len(raw) // 8}Q", raw)] == alone and web["sums"] == alone
    print(f"{len(alone)} ticks are the same bit by bit without a device, and on Linux and in Chrome after each was drawn.")
    walls = [x for x in lines if "ahead" in x]
    assert len(walls) == len(web["walls"]) == 10
    for w in walls + web["walls"]:
        # A particle fades over the last 120 mm before a wall.
        want = 255 * min(1, max(0, w["ahead"] / 120))
        assert abs(w["red"] - want) < 5 and abs(w["blue"] - (255 - want)) < 5, w
    print("A wall hides what is behind it and softens what is near, for a perspective and for a parallel camera.")
    worst = 0
    for name, data in web["pictures"].items():
        mine, theirs = base64.b64decode(data), (files / f"{name}.rgba").read_bytes()
        mean, far = gaps(mine, theirs)
        if name.endswith("-2"):
            # Counts, and the exact ones come from slices below.
            continue
        worst = max(worst, mean)
        assert mean < 2.5 and far < .03, (name, mean, far)
        assert len(set(mine)) > 40
    for game in range(2):
        for limit in range(2):
            plain, whole = (web["pictures"][f"picture-{game}-{limit}-{k}"] for k in (1, 0))
            assert plain != whole
    print(f"Linux and Chrome show the same pictures, mean difference at most {worst:.2f} of 255.")
    for host, rows, name in (("Linux", linux, None), ("Chrome", web["rows"], web["renderer"])):
        print(host if name is None else f"{host}: {name}")
        assert len(rows) == 4 * 48
        for game in range(2):
            for limit in range(2):
                some = [r for r in rows if r[:2] == [game, limit]]
                on, off = ([r for r in some if r[2] == k] for k in (0, 1))
                assert len(on) == len(off) == 24
                # Nothing on the heap after the warm-up, with particles or without.
                assert all(r[9:12] == [0, 0, 0] for r in some), some[0]
                mid = lambda rs, i: statistics.median(r[i] for r in rs) / 1e6
                p95 = lambda rs, i: sorted(r[i] for r in rs)[22] / 1e6
                print(f"  {GAMES[game]} {TUNINGS[limit]}, tick {on[0][3]}, {on[0][4]:,} alive, {on[0][5] - off[0][5]:,} bytes more: "
                      f"fill {mid(on, 6):.2f} ({p95(on, 6):.2f}), write and submit {mid(on, 7):.2f} ({p95(on, 7):.2f}) against {mid(off, 7):.2f}, "
                      f"with readback {mid(on, 8):.2f} ({p95(on, 8):.2f}) against {mid(off, 8):.2f} ms")
    assert len(counts) == len(web["layers"]) == 4
    for a, b in zip(counts, web["layers"]):
        # The devices can disagree about a few pixels at an edge.
        assert abs(a["layers"] - b["layers"]) < .01 * a["layers"] and abs(a["most"] - b["most"]) < .05 * a["most"] + 2, (a, b)
        print(f"  {GAMES[a['game']]} {TUNINGS[a['limit']]}: {a['layers'] / a['pixels']:.1f} layers in the mean where there are any ({100 * a['pixels'] / 230400:.1f} % of the picture), {a['most']} at most")
    assert all(r[4] == 16384 for r in linux + web["rows"] if r[1] == 1)
    print(f"Memory: Linux {kept}, Chrome {web['end']}")


def pixels(page):
    return page.evaluate("""() => {
        const gl = document.querySelector("canvas").getContext("webgl2")
        const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, bytes = new Uint8Array(w*h*4)
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,bytes)
        if (gl.getError()) throw Error("readback failed")
        let sum = 2166136261
        for (const x of bytes) sum = Math.imul(sum^x,16777619)
        return sum>>>0
    }""")


def seek(page, tick):
    page.locator("#tape").evaluate("(x,t) => { x.value=t; x.dispatchEvent(new Event('input')) }", tick)
    expect(page.locator("#tick")).to_have_text(str(tick))


def text(page, name):
    return page.locator(name).inner_text()


def press(page, name):
    button = page.get_by_role("button", name=name, exact=True)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")


def burst(page):
    """Before, at and after a landing, back again, and in the other take."""
    for game in GAMES:
        press(page, game)
        press(page, "It lands")
        end = int(text(page, "#end"))
        seek(page, end)
        total = int(text(page, "#landings"))
        # The last landing: the first tick that counts it.
        low, high = 0, end
        while low < high:
            mid = (low + high) // 2
            seek(page, mid)
            low, high = (low, mid) if int(text(page, "#landings")) == total else (mid + 1, high)
        seek(page, low - 1)
        before = pixels(page), text(page, "#live")
        page.click("#next")
        alive = int(text(page, "#live").split(" / ")[0].replace(",", ""))
        assert int(text(page, "#landings")) == total and alive >= 120
        at = pixels(page), text(page, "#live")
        for _ in range(5):
            page.click("#prev")
            assert (pixels(page), text(page, "#live")) == before
            page.click("#next")
            assert (pixels(page), text(page, "#live")) == at
        seek(page, end)
        seek(page, low)
        assert (pixels(page), text(page, "#live")) == at
        # The late jump falls in the other take, so its landing never was.
        press(page, "It falls")
        seek(page, int(text(page, "#end")))
        assert int(text(page, "#landings")) < total
        press(page, "It lands")
        seek(page, low)
        assert (pixels(page), text(page, "#live"), int(text(page, "#landings"))) == (*at, total)


def back(page):
    """The steps of the README, and a take that ends before this tick."""
    press(page, "Skyhook")
    press(page, "It lands")
    seek(page, 321)
    assert text(page, "#landings") == "0"
    page.click("#next")
    assert text(page, "#landings") == "1"
    at = pixels(page), text(page, "#live")
    press(page, "It falls")
    last = text(page, "#tick")
    assert int(last) < 322 and last == text(page, "#end") and text(page, "#landings") == "0"
    press(page, "It lands")
    assert (text(page, "#tick"), text(page, "#landings")) == ("322", "1")
    assert (pixels(page), text(page, "#live")) == at


def panel(page):
    press(page, "Skyhook")
    press(page, "It lands")
    seek(page, 330)
    own = pixels(page)
    press(page, "Without")
    bare = pixels(page)
    assert bare != own
    press(page, "Particles")
    assert pixels(page) == own

    def put(name, value):
        page.fill(name, value)
        page.locator(name).press("Enter")

    # A wrong value says why, and the effect stays as it was.
    for name, value, why in [("#life", "0", ""), ("#life", "601", ""), ("#capacity", "16384", "A pool has 16,384"), ("#births", "4096", "has no room"), ("#seed", "", "")]:
        kept = page.input_value(name)
        put(name, value)
        expect(page.locator("#said")).to_have_class("wrong")
        expect(page.locator("#said")).to_contain_text(why)
        assert text(page, "#said") and pixels(page) == own
        put(name, kept)
        expect(page.locator("#said")).to_be_empty()
    put("#seed", "42")
    assert pixels(page) != own
    put("#seed", "41")
    assert pixels(page) == own
    page.select_option("#space", "1")
    assert pixels(page) != own
    page.select_option("#space", "0")
    put("#capacity", "40")
    assert int(text(page, "#crowded")) == 90
    new = pixels(page)
    page.select_option("#overflow", "1")
    assert int(text(page, "#crowded")) == 90 and pixels(page) != new
    page.click("#own")
    assert pixels(page) == own and text(page, "#crowded") == "0"
    page.uncheck("#pictures")
    expect(page.locator("#said")).to_contain_text("2 pictures are missing")
    assert pixels(page) != own
    page.check("#pictures")
    expect(page.locator("#said")).to_be_empty()
    assert pixels(page) == own
    page.click("#limit")
    seek(page, 351)
    assert text(page, "#live") == "16,384 / 16,384"
    press(page, "Layers")
    press(page, "Particles")
    # The values go along to the other game.
    press(page, "Gantry")
    assert text(page, "#live").endswith(" / 16,384")
    page.click("#own")


def hands(page):
    press(page, "Gantry")
    seek(page, 100)
    page.keyboard.press("Escape")
    page.locator("canvas").click()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#tick")).to_have_text("101")
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#tick")).to_have_text("100")
    page.keyboard.press("Space")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Pause")
    page.wait_for_function("() => Number(document.querySelector('#tick').textContent)>110")
    page.evaluate("dispatchEvent(new Event('blur'))")
    expect(page.locator("#play")).to_have_attribute("aria-label", "Play")
    page.keyboard.press("t")
    expect(page.get_by_role("button", name="It falls", exact=True)).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("t")
    # Keys in a field belong to the field.
    page.locator("#seed").focus()
    at = text(page, "#tick")
    page.keyboard.press("ArrowRight")
    assert text(page, "#tick") == at
    before = pixels(page)
    box = page.locator("canvas").bounding_box()
    page.mouse.move(box["x"] + 200, box["y"] + 90)
    page.mouse.down()
    page.mouse.move(box["x"] + 260, box["y"] + 90)
    assert pixels(page) != before
    page.mouse.move(box["x"] + 200, box["y"] + 90)
    page.mouse.up()
    assert pixels(page) == before


def device(page):
    press(page, "Skyhook")
    seek(page, 330)
    before = pixels(page)
    page.evaluate("""() => {
        window.loss = document.querySelector("canvas").getContext("webgl2").getExtension("WEBGL_lose_context")
        loss.loseContext()
    }""")
    expect(page.locator("#notice")).to_contain_text("lost the graphics device")
    page.evaluate("loss.restoreContext()")
    expect(page.locator("#notice")).to_be_hidden()
    assert pixels(page) == before


def sizes(page):
    for w, h in [(1280, 800), (900, 700), (740, 375), (390, 844), (320, 568)]:
        page.set_viewport_size({"width": w, "height": h})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (w, h)
        for name in page.locator("button:visible, input:visible, select:visible").all():
            name.scroll_into_view_if_needed()
            hit = name.evaluate("""x => {
                const r = x.getBoundingClientRect(), at = document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)
                return r.left>=0 && r.right<=innerWidth && (x.disabled || x===at || x.contains(at))
            }""")
            assert hit, (w, h, name.evaluate("x => x.outerHTML"))
        for name in ("#next", "#prev", '[data-what="2"]', '[data-what="0"]', '[data-part="2"]', '[data-part="0"]'):
            page.locator(name).tap()
        tall = page.locator("canvas").evaluate("x => Math.abs(x.clientWidth*9/16-x.clientHeight)")
        assert tall < 2, (w, h, tall)


def main():
    root = Path(sys.argv[1]).resolve()
    with sync_playwright() as pw:
        chrome = pw.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        page = chrome.new_page(viewport={"width": 1280, "height": 800}, has_touch=True)
        page.context.set_offline(True)
        page.set_default_timeout(15_000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto((root / "check.html").as_uri())
        page.wait_for_function("() => window.check")
        compare(page, root)
        page.goto((root / "bin/cinders.html").as_uri())
        page.wait_for_selector("body[data-ready]", state="attached")
        burst(page)
        back(page)
        panel(page)
        hands(page)
        device(page)
        sizes(page)
        assert not errors, errors
        print(f"Chrome {chrome.version}: bursts, takes, values, pictures, keys, pointer, touch, a lost device and five window sizes passed.")
        chrome.close()


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Usage: python verify.py WORK (assertions required)")
    main()
