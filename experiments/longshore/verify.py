"""Compare the Linux build with the page: pictures, savings and cost. Then use the page."""

import base64
import json
from pathlib import Path
import statistics
import sys

from playwright.sync_api import expect, sync_playwright

ROUTES = ("Follow", "High", "Ahead", "Drone")
WAYS = {7: "all three", 6: "no batches", 5: "no culling", 3: "no levels", 0: "none"}
PIXELS = 640 * 360


def mid(values):
    return statistics.median(values)


def p95(values):
    return sorted(values)[int(.95 * (len(values) - 1))]


def savings(name, views):
    assert len(views) == 64
    for v in views:
        # Culling must not change one pixel. Two faces in one plane can swap
        # when the order of the draws changes, and that is a few pixels.
        assert v["cull"][2] == 0, v
        assert v["batch"][2] <= 8, v
        assert v["levels"][3] < .02 * PIXELS and v["none"][3] < .02 * PIXELS, v
        assert v["draws"] < v["batch"][0] and v["triangles"] < v["cull"][1] and v["triangles"] < v["levels"][1]
    print(f"{name}: 64 views, of four cameras along the whole run")
    for route in range(4):
        some = [v for v in views if v["route"] == route]
        say = lambda k, i: f"{mid([v[k][i] for v in some]):,.0f}"
        print(f"  {ROUTES[route]}: {mid([v['draws'] for v in some]):,.0f} draws and {mid([v['triangles'] for v in some]):,.0f} triangles. "
              f"Without batches {say('batch', 0)} draws, without culling {say('cull', 1)}, without levels {say('levels', 1)}, without all {say('none', 0)} and {say('none', 1)}")
    changed = [v["levels"][2] / PIXELS for v in views]
    clear = [v["levels"][3] / PIXELS for v in views]
    mean = [v["levels"][4] / 3 / PIXELS for v in views]
    print(f"  Levels change {100 * mid(changed):.1f} % of the pixels ({100 * max(changed):.1f} % at most), {100 * max(clear):.2f} % by more than 24 of 255, and the mean by {max(mean):.2f} at most")
    print(f"  Batches change {sum(v['batch'][2] for v in views)} pixels in all 64, at most {max(v['batch'][2] for v in views)} in one. Culling changes none")


def cost(name, rows, cold, loads, memory):
    print(name)
    assert len(rows) == 2 * 60 * 5 and len(cold) == 12
    # After the warm-up no frame takes anything from the heap.
    assert all(r[7] == 0 and r[8] == 0 for r in rows)
    for route in range(2):
        for options, label in WAYS.items():
            some = [r for r in rows if r[0] == route and r[1] == options]
            assert len(some) == 60
            print(f"  {ROUTES[route]}, {label}: list {mid([r[9] for r in some]):.2f} ({p95([r[9] for r in some]):.2f}) ms, list and send {mid([r[2] for r in some]):.2f} ({p95([r[2] for r in some]):.2f}) ms, with readback {mid([r[3] for r in some]):.1f} ({p95([r[3] for r in some]):.1f}) ms, "
                  f"{mid([r[4] for r in some]):,.0f} draws, {mid([r[5] for r in some]):,.0f} triangles, {mid([r[6] for r in some]) / 1024:,.0f} KB sent")
    parts = [[c["cold"][i] for c in cold] for i in range(3)]
    print(f"  Cold: map, shaders and shapes {mid(parts[0]):.1f} ms, {cold[0]['regions']} regions {mid(parts[1]):.1f} ms, first picture {mid(parts[2]):.1f} ms. The first time {sum(cold[0]['cold']):.1f} ms, later {mid([sum(c['cold']) for c in cold[1:]]):.1f} ms")
    print(f"  One region to the device: {mid([x['load'] for x in loads]):.2f} ms, {max(x['load'] for x in loads):.2f} at most")
    print(f"  Memory: {memory}")


def compare(page, root):
    web = page.evaluate("check()")
    lines = [json.loads(x) for x in (root / "check/rows.jsonl").read_text().splitlines()]
    dicts = [x for x in lines if isinstance(x, dict)]
    views = [x for x in dicts if "route" in x]
    assert len(views) == len(web["views"])
    for a, b in zip(views, web["views"]):
        # The lists are the same. Only the devices differ.
        assert [a[k] for k in ("route", "tick", "draws", "triangles")] == [b[k] for k in ("route", "tick", "draws", "triangles")]
        assert all(a[k][:2] == b[k][:2] for k in ("batch", "cull", "levels", "none"))
    savings("Linux", views)
    savings(f"Chrome, {web['renderer']}", web["views"])
    worst = 0
    assert len(web["pictures"]) == 16
    for name, data in web["pictures"].items():
        mine, theirs = base64.b64decode(data), (root / f"check/{name}.rgba").read_bytes()
        assert len(mine) == len(theirs) == 4 * PIXELS
        found = [abs(x - y) for n, (x, y) in enumerate(zip(mine, theirs)) if n % 4 != 3]
        mean = sum(found) / len(found)
        worst = max(worst, mean)
        assert mean < 2 and sum(g > 24 for g in found) / len(found) < .02, (name, mean)
        assert len(set(mine)) > 60
    print(f"Linux and Chrome show the same 16 pictures, mean difference at most {worst:.2f} of 255.")
    cost("Linux", [x for x in lines if isinstance(x, list)], [x for x in dicts if "cold" in x], [x for x in dicts if "load" in x], dicts[-1])
    cost("Chrome", web["frames"], web["cold"], web["loads"], web["memory"])


def still(page):
    """Wait until nothing changes and nothing is on its way."""
    page.wait_for_function("() => document.body.dataset.still === 'true'")


def text(page, name):
    return page.locator(name).inner_text()


def seek(page, tick):
    page.locator("#tape").evaluate("(x,t) => { x.value=t; x.dispatchEvent(new Event('input')) }", tick)
    expect(page.locator("#tick")).to_have_text(str(tick), timeout=20000)


def state(page):
    """What the page says about the game."""
    return text(page, "#tick"), text(page, "#record"), text(page, "#awake")


def use(page, root):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((root / "bin/longshore.html").as_uri())
    page.wait_for_selector("body[data-ready]")
    still(page)
    assert text(page, "#holes") == "0" and "As recorded" in text(page, "#record")
    # Cameras, and ways to draw, leave the game alone.
    seek(page, 5200)
    still(page)
    here = state(page)
    draws = int(text(page, "#draws").replace(",", ""))
    for name in ("High", "Ahead", "Drone", "Follow"):
        page.get_by_role("button", name=name, exact=True).click()
        still(page)
        assert state(page) == here, name
    for name, more in (("#batch", "#draws"), ("#cull", "#triangles"), ("#levels", "#triangles")):
        before = int(text(page, more).replace(",", ""))
        page.click(name)
        page.wait_for_function("([id,n]) => Number(document.querySelector(id).textContent.replaceAll(',','')) > n", arg=[more, before])
        page.click(name)
        page.wait_for_function("([id,n]) => Number(document.querySelector(id).textContent.replaceAll(',','')) === n", arg=[more, before])
        assert state(page) == here
    assert int(text(page, "#draws").replace(",", "")) == draws
    # A tap chooses a thing. It keeps its number while its region is away.
    box = page.locator("#view").bounding_box()
    for x, y in ((.3, .3), (.2, .35), (.4, .3), (.15, .3), (.5, .3), (.1, .4)):
        page.mouse.click(box["x"] + x * box["width"], box["y"] + y * box["height"])
        page.wait_for_timeout(120)
        if "Click" not in text(page, "#chosen"):
            break
    name = text(page, "#chosen")
    assert "·" in name and "away" not in name, name
    number = name.split(" ")[1]
    seek(page, 15000)
    still(page)
    assert number in text(page, "#chosen") and "away" in text(page, "#chosen")
    seek(page, 5200)
    still(page)
    assert text(page, "#chosen") == name and state(page) == here
    # A slow disk holds the game, and then it goes on as it would have.
    page.select_option("#disk", "1500")
    seek_to = 9700
    page.locator("#tape").evaluate("(x,t) => { x.value=t; x.dispatchEvent(new Event('input')) }", seek_to)
    expect(page.locator("#wait")).to_be_visible(timeout=5000)
    assert int(text(page, "#tick")) < seek_to
    expect(page.locator("#tick")).to_have_text(str(seek_to), timeout=30000)
    page.select_option("#disk", "0")
    still(page)
    slow = state(page)
    seek(page, 100)
    still(page)
    seek(page, seek_to)
    still(page)
    assert state(page) == slow
    # Play, with the keys.
    page.keyboard.press("Space") if page.evaluate("document.activeElement === document.body") else page.click("#play")
    page.wait_for_function("t => Number(document.getElementById('tick').textContent) > t+60", arg=seek_to)
    page.click("#play")
    still(page)
    at = int(text(page, "#tick"))
    page.click("#next")
    expect(page.locator("#tick")).to_have_text(str(at + 1))
    page.click("#prev")
    expect(page.locator("#tick")).to_have_text(str(at))
    assert "As recorded" in text(page, "#record") and text(page, "#holes") == "0"
    # A jump of the paused game moves the far camera too, here in one frame. It comes
    # to rest with all that this camera wants, so a look again brings no more.
    page.get_by_role("button", name="Drone", exact=True).click()
    seek(page, 6010)
    still(page)
    seek(page, 6290)
    still(page)
    rest = text(page, "#memory")
    page.evaluate("() => { const b = document.getElementById('batch'); b.dispatchEvent(new Event('change')) }")
    still(page)
    assert text(page, "#memory") == rest, (rest, text(page, "#memory"))
    # The device has no room for two meshes. Their regions are asked for again.
    page.evaluate("""() => {
        const own = WebGL2RenderingContext.prototype.createBuffer
        let left = 3
        window.refused = 0
        WebGL2RenderingContext.prototype.createBuffer = function() { if (left > 0) { left--; window.refused++; return null } return own.call(this) }
    }""")
    seek(page, 1200)
    still(page)
    assert page.evaluate("window.refused") == 3 and text(page, "#holes") == "0" and "As recorded" in text(page, "#record")
    # A narrow window has no sideways scrolling.
    for width, height in ((390, 844), (820, 1180), (1440, 900)):
        page.set_viewport_size({"width": width, "height": height})
        still(page)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    # The browser takes the device away and gives it back.
    shown = state(page)
    page.evaluate("""() => new Promise(done => {
        const c = document.getElementById("view"), loss = c.getContext("webgl2").getExtension("WEBGL_lose_context")
        c.addEventListener("webglcontextrestored",() => setTimeout(done,50),{once:true})
        loss.loseContext()
        setTimeout(() => loss.restoreContext(),100)
    })""")
    still(page)
    assert state(page) == shown and page.locator("#notice").is_hidden()
    # It comes back, but fails halfway through the meshes. Try again goes on.
    page.evaluate("""() => new Promise(done => {
        const c = document.getElementById("view"), loss = c.getContext("webgl2").getExtension("WEBGL_lose_context")
        const own = WebGL2RenderingContext.prototype.createBuffer
        let calls = 0, meshes = 0
        c.addEventListener("webglcontextlost",() => {
            const make = WebGL2RenderingContext.prototype.createVertexArray
            WebGL2RenderingContext.prototype.createVertexArray = function() { calls = 0; return make.call(this) }
            WebGL2RenderingContext.prototype.createBuffer = function() { return ++calls > 14 && !meshes++ ? null : own.call(this) }
            setTimeout(() => loss.restoreContext(),100)
        },{once:true})
        c.addEventListener("webglcontextrestored",() => setTimeout(done,50),{once:true})
        loss.loseContext()
    })""")
    expect(page.locator("#notice")).to_contain_text("no room")
    page.click("#retry")
    still(page)
    assert state(page) == shown and page.locator("#notice").is_hidden() and text(page, "#holes") == "0"
    assert not errors, errors
    print("The page keeps the game while cameras, savings, a slow disk, seeks and a lost device come and go.")


def main():
    root = Path(sys.argv[1])
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(60000)
        page.goto((root / "check.html").as_uri())
        page.wait_for_function("() => window.check")
        compare(page, root)
        use(page, root)
        browser.close()


main()
