"""Go through the browser check with a script, in the browsers of Playwright, and save one report for each.

python3 -IB browsers/run.py NEW_DIRECTORY [chrome firefox webkit]

Build target/check.html, target/crossing.html and target/pocket.html before, and native `play` from the
same project for its trace. A script has no ears, and it cannot lock a device. So the report says what
was simulated, and no report from here is about a phone.
"""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Thread
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "target"


class Site:
    """A web server with one game in it, as the guide says to make it."""

    def __init__(self, folder):
        site = self

        class Quiet(SimpleHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                if site.instead is None or not site.always and self.path != "/game.html":
                    return super().do_GET()
                status, body = site.instead
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "/crossing.html")
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        self.folder, self.age, self.instead, self.always = folder, time.time(), None, False
        shutil.copytree(ROOT / "browsers/app", folder)
        shutil.copy(TARGET / "check.html", folder / "game.html")
        for name in ("crossing.html", "pocket.html"):
            shutil.copy(TARGET / name, folder)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=folder))
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        Thread(target=self.server.serve_forever, daemon=True).start()

    def put(self, page):
        """A new version. The server tells versions apart by the second, so each has its own."""
        path = self.folder / "game.html"
        self.age += 10
        path.write_text(page)
        os.utime(path, (self.age, self.age))

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


class Browser:
    """One browser with its own profile, so it can close and open again."""

    def __init__(self, playwright, name, profile):
        self.kind, self.name, self.profile = getattr(playwright, "chromium" if name == "chrome" else name), name, profile
        self.errors, self.saves = [], {}
        self.open()

    def open(self):
        more = {"channel": "chrome", "chromium_sandbox": True} if self.name == "chrome" else {}
        self.context = self.kind.launch_persistent_context(self.profile, headless=True, accept_downloads=True, has_touch=self.name == "chrome",
                                                           viewport={"width": 1000, "height": 700}, **more)
        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        self.page.set_default_timeout(15000)
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))

    def again(self):
        self.context.close()
        self.open()

    def go(self, url):
        self.page.goto(url)
        self.page.wait_for_selector("html[data-ready]")

    def until(self, what, *arg):
        for _ in range(600):
            if self.page.evaluate(what, *arg):
                return
            self.page.wait_for_timeout(25)
        raise AssertionError((self.name, what, arg, self.page.inner_text("body")[:600], self.errors))

    def step(self, name):
        self.page.click(f"[data-step={name}]")

    def answer(self, text):
        self.page.get_by_role("button", name=text, exact=True).click()

    def result(self, name):
        self.until("n => document.querySelector(`[data-step=${n}]`).dataset.result", name)
        return json.loads(self.page.locator("#report").inner_text())["steps"][name]


def newer(browser, site):
    """The app shows what it kept, and the version of the server at the start after that."""
    page, old = browser.page, (site.folder / "game.html").read_text()
    marked = "() => document.querySelector('header b').textContent === 'Newer'"
    site.put(old.replace("<b>Framewake</b>", "<b>Newer</b>", 1))
    browser.go(site.url + "/game.html")
    assert not page.evaluate(marked), (browser.name, "a new version is there too early")
    # It comes in the background.
    for _ in range(40):
        browser.go(site.url + "/game.html")
        if page.evaluate(marked):
            break
    assert page.evaluate(marked), (browser.name, "no new version")
    # A server that has something else there takes nothing away.
    page_now = (site.folder / "game.html").read_bytes()
    for other in ((404, b"Not found"), (302, b""), (200, b""), (200, b"<!doctype html><html><body>Sign in</body></html>"), (200, page_now[:-900])):
        site.instead = other
        for _ in range(3):
            browser.go(site.url + "/game.html")
            assert page.evaluate(marked), (browser.name, "another page replaced the game", other[0], len(other[1]))
    site.instead = None
    report = json.loads(page.locator("#report").inner_text())
    assert report["delivery"] == "kept" and report["network"] is True, report
    # A server that says no to everything is a network too.
    site.instead = 503, b"Later"
    site.always = True
    browser.go(site.url + "/game.html")
    site.instead, site.always = None, False
    report = json.loads(page.locator("#report").inner_text())
    assert report["delivery"] == "kept" and report["network"] is True, report
    site.put(old)
    for _ in range(40):
        browser.go(site.url + "/game.html")
        if not page.evaluate(marked):
            return
    raise AssertionError((browser.name, "the first version did not come back"))


def wrong(browser, url):
    """What a player does not do gives no result, and a game that does not start gives a report."""
    page = browser.page
    browser.go(url)
    none = "n => !document.querySelector(`[data-step=${n}]`).dataset.result"
    browser.step("keys")
    page.keyboard.down("ArrowRight")
    browser.until("() => document.querySelector('#news').textContent.startsWith('It runs')")
    page.keyboard.up("ArrowRight")
    page.wait_for_timeout(600)
    assert page.evaluate(none, "keys"), (browser.name, "no jump, and still a result")
    # On into the water, and then a jump at the start of the next try, before it runs.
    page.keyboard.down("ArrowRight")
    browser.until("() => document.querySelector('#news').textContent.startsWith('Try again')")
    page.keyboard.up("ArrowRight")
    page.wait_for_timeout(300)
    page.keyboard.down("ArrowRight")
    page.keyboard.down("Space")
    page.wait_for_timeout(60)
    page.keyboard.up("Space")
    page.keyboard.up("ArrowRight")
    page.wait_for_timeout(900)
    assert page.evaluate(none, "keys"), (browser.name, "two tries made one result")
    browser.step("focus")
    page.wait_for_timeout(400)
    page.evaluate("dispatchEvent(new Event('blur'))")
    page.wait_for_timeout(1200)
    page.evaluate("dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(900)
    assert page.evaluate(none, "focus"), (browser.name, "nothing was held, and still a result")
    page.keyboard.down("ArrowRight")
    page.wait_for_timeout(500)
    page.keyboard.up("ArrowRight")
    page.evaluate("dispatchEvent(new Event('blur'))")
    page.wait_for_timeout(1200)
    page.evaluate("dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(900)
    assert page.evaluate(none, "focus"), (browser.name, "the key was up, and still a result")
    # One button with a key and the other one with the mouse.
    browser.step("keys")
    page.keyboard.down("ArrowRight")
    browser.until("() => document.querySelector('#news').textContent.startsWith('It runs')")
    page.locator("[data-mask='4']").click(delay=60)
    page.keyboard.up("ArrowRight")
    page.wait_for_timeout(900)
    assert page.evaluate(none, "keys"), (browser.name, "the mouse helped the keys")
    browser.step("file")
    page.set_input_files("#file", {"name": "old.json", "mimeType": "application/json", "buffer": page.evaluate("atob(document.querySelector('#recording').textContent)").encode()})
    page.wait_for_timeout(300)
    assert page.evaluate(none, "file"), (browser.name, "an old file, and still a result")
    # Another game at this address has a save with the name that the check had.
    page.evaluate("localStorage.setItem('framewake.progress.check.0','00')")
    browser.saves = {"framewake.progress.check.0": "00"}
    page.click("#again")


def broken(browser, work, url):
    """A browser that cannot start the game still makes a report, also if it could before."""
    page = browser.page
    source = (TARGET / "check.html").read_text()
    at = source.index('id="engine"')
    (work / "site/broken.html").write_text(source[:at] + source[at:].replace("AGFzbQ", "AGFzbR", 1))
    browser.go(url)
    changed = page.evaluate("""() => { let n = 0; for (const k of Object.keys(localStorage)) if (k.startsWith("framewake.check.")) {
        const s = JSON.parse(localStorage[k]); s.steps = {start:{result:"pass"},same:{result:"pass"},touch:{result:"pass"}}; localStorage[k] = JSON.stringify(s); n++ } return n }""")
    assert changed, (browser.name, "no results to change")
    browser.go(url)
    with page.expect_download() as got:
        page.click("#save")
    report = json.loads(Path(got.value.path()).read_bytes())
    assert report["steps"]["start"]["result"] == "fail" and list(report["steps"]) == ["start"], report
    browser.errors.clear()


def drive(browser, work, url):
    """Every step that a script can do here. The others stay without a result."""
    page = browser.page
    browser.go(url)
    page.fill("#device", "Ubuntu 26.04 on x86-64, without a screen")
    browser.step("sound")
    browser.answer("Turn the sound on")
    browser.until("() => /Did you|answer|off/.test(document.querySelector('#news').textContent)")
    if "Did you" in page.locator("#news").inner_text():
        browser.answer("I cannot listen")
    if browser.name == "chrome":
        browser.step("touch")
        touch, points = browser.context.new_cdp_session(page), {}

        def finger(kind, mask, down):
            box = page.locator(f"[data-mask='{mask}']").bounding_box()
            if down:
                points[mask] = {"x": box["x"] + 20, "y": box["y"] + 20, "id": mask}
            else:
                del points[mask]
            touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": list(points.values())})
        finger("touchStart", 2, True)
        browser.until("() => document.querySelector('#news').textContent.startsWith('It runs')")
        finger("touchStart", 4, True)
        page.wait_for_timeout(50)
        finger("touchEnd", 4, False)
        finger("touchEnd", 2, False)
        browser.result("touch")
    browser.step("keys")
    page.keyboard.down("ArrowRight")
    browser.until("() => document.querySelector('#news').textContent.startsWith('It runs')")
    page.keyboard.down("Space")
    page.wait_for_timeout(50)
    page.keyboard.up("Space")
    page.keyboard.up("ArrowRight")
    browser.result("keys")
    browser.step("turn")
    page.set_viewport_size({"width": 430, "height": 860})
    browser.result("turn")
    page.set_viewport_size({"width": 1000, "height": 700})
    browser.step("focus")
    page.keyboard.down("ArrowRight")
    page.wait_for_timeout(500)
    page.evaluate("dispatchEvent(new Event('blur'))")
    page.wait_for_timeout(1200)
    page.evaluate("dispatchEvent(new Event('focus'))")
    browser.result("focus")
    page.keyboard.up("ArrowRight")
    browser.step("suspend")
    page.wait_for_timeout(200)
    page.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,get:() => globalThis.away})
        globalThis.away = true; document.dispatchEvent(new Event('visibilitychange')) }""")
    page.wait_for_timeout(3600)
    page.evaluate("() => { globalThis.away = false; document.dispatchEvent(new Event('visibilitychange')); delete document.hidden }")
    browser.result("suspend")
    browser.step("file")
    with page.expect_download() as got:
        browser.answer("Save the recording")
    got.value.save_as(work / "run.json")
    page.set_input_files("#file", work / "run.json")
    browser.result("file")
    browser.step("saves")
    browser.until("() => document.querySelector('#answers button')")
    browser.again()
    browser.go(url)
    browser.result("saves")
    left = browser.page.evaluate("Object.fromEntries(Object.entries(localStorage).filter(([k]) => k.startsWith('framewake.progress.')))")
    assert left == browser.saves, (browser.name, left)
    return json.loads(browser.page.locator("#report").inner_text())


def games(browser, base, trace):
    """Two games as they ship: one that plays from here, and one that compares all its ticks itself."""
    page = browser.page
    page.goto(base + "/pocket.html")
    page.wait_for_selector("#check:enabled")
    got = b""
    for game, level in (("Mote", "Twilight Pond"), ("Crossing", "Old Harbour")):
        page.get_by_role("button", name=game, exact=True).click()
        browser.until("n => document.querySelector('#level').textContent === n && !document.querySelector('#check').disabled", level)
        page.click("#check")
        browser.until("() => document.querySelector('#notice').textContent.startsWith('Verified boundaries')")
        with page.expect_download() as file:
            page.click("#trace")
        got += Path(file.value.path()).read_bytes()
    assert got.splitlines() == trace.splitlines(), (browser.name, len(got), len(trace))
    page.goto(base + "/crossing.html")
    page.click("#primary")
    page.keyboard.down("ArrowRight")
    page.wait_for_timeout(300)
    page.keyboard.up("ArrowRight")
    page.keyboard.press("p")
    with page.expect_download() as file:
        page.click("#saveRun")
    assert 2 in json.loads(Path(file.value.path()).read_bytes())["inputs"]
    return len(got.splitlines())


def main():
    out, names = Path(sys.argv[1]).resolve(), sys.argv[2:] or ["chrome", "firefox", "webkit"]
    out.mkdir()
    trace, failed = (TARGET / "trace.jsonl").read_bytes(), []
    with sync_playwright() as playwright:
        for name in names:
            for delivery in ("file", "hosted", "kept"):
                with tempfile.TemporaryDirectory(prefix="framewake-browsers-") as d:
                    work = Path(d)
                    site = Site(work / "site")
                    browser = Browser(playwright, name, work / "profile")
                    try:
                        base = (work / "site").as_uri() if delivery == "file" else site.url
                        if delivery == "kept":
                            # It says that the game is there only when it is.
                            site.instead = 200, b"<!doctype html><html><body>Sign in</body></html>"
                            browser.page.goto(base + "/")
                            browser.until("() => document.querySelector('#state').textContent.startsWith('The game was not saved')")
                            site.instead = None
                            browser.page.goto(base + "/")
                            browser.until("() => document.querySelector('#state').textContent.startsWith('The game is on')")
                            newer(browser, site)
                            browser.again()
                            site.stop()
                        if delivery == "file":
                            broken(browser, work, base + "/broken.html")
                            wrong(browser, base + "/game.html")
                        report = drive(browser, work, base + "/game.html")
                        assert report["delivery"] == delivery and not browser.errors, (report, browser.errors)
                        # WebKit does not tell the page that a script drives it.
                        report["script"] = True
                        if delivery != "kept":
                            assert games(browser, base, trace)
                        (out / f"{name}-linux-{delivery}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
                        failed += [f"{name} {delivery}: {k}, {v.get('note')}" for k, v in report["steps"].items() if v["result"] == "fail"]
                        words = ", ".join(f"{k} {v['result']}" for k, v in report["steps"].items())
                        print(f"{name} {browser.context.browser.version if browser.context.browser else ''} {delivery}: {words}", flush=True)
                    finally:
                        browser.context.close()
                        if delivery != "kept":
                            site.stop()
    # The reports stay. They say what does not work.
    if failed:
        sys.exit("\n".join(["Failed:", *failed]))


if __name__ == "__main__":
    main()
