"""Exercise the shipped SDL and offline browser hosts with synthetic inputs."""

import argparse
import base64
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib

from playwright.sync_api import expect, sync_playwright


def reference():
    """An independent 153-tick route, including the full FWRN v1 envelope."""
    data = bytearray(struct.pack("<4s5IQI5I", b"FWRN", 1, 398, 1, 1, 1, 1, 1, 0, 153, 2611, 0, 0))
    x, y, lit, pulse = 58 * 500, 175 * 500, 0, 0

    def boundary(sample):
        data.extend(struct.pack("<QIB4I", 1, 1, 0, len(sample), 10, 0, 0))
        data.extend(sample)
        data.extend(struct.pack("<iiBB", x, y, lit, pulse))

    boundary(b"")
    for t in range(153):
        # The keyboard releases Right before the first finger presses Right
        # on tick 107. The frame must carry both edges as well as held.
        held = (2 if 30 <= t < 137 else 0) | (4 if 54 <= t < 80 else 0) | (8 if t >= 107 else 0)
        down = {30: 2, 54: 4, 107: 10}.get(t, 0)
        up = {80: 4, 107: 2, 137: 2}.get(t, 0)
        dx = 500 if t < 30 else 1000 if held & 2 else 0
        dy = -1000 if held & 4 else 1000 if held & 8 else 0
        x, y = x + dx, y + dy
        pulse = max(0, pulse - 1)
        if t in (53, 106, 152):
            down |= 16
            up |= 16
            pulse = 18
            for i, (bx, by) in enumerate([(136, 175), (242, 123), (303, 215)]):
                if (x - bx * 500)**2 + (y - by * 500)**2 <= (18 * 500)**2:
                    lit |= 1 << i
        boundary(struct.pack("<BBBhh", held, down, up, dx, dy))
    assert lit == 7
    data.extend(struct.pack("<I", zlib.crc32(data)))
    return bytes(data)


def compare(name, actual, expected):
    if actual == expected:
        return
    if len(actual) != len(expected):
        raise AssertionError(f"{name}: expected {len(expected)} bytes, got {len(actual)}")
    offset = next(i for i, (a, b) in enumerate(zip(actual, expected)) if a != b)
    if offset < 95 or offset >= len(actual)-4:
        raise AssertionError(f"{name}: first envelope or initial state difference at byte {offset}")
    tick = (offset - 95) // 46
    start = 95 + tick * 46 + 29
    row = lambda data: struct.unpack_from("<BBBhhiiBB", data, start)
    raise AssertionError(f"{name}: tick {tick}, byte {offset}, got {row(actual)}, expected {row(expected)}")


def recorded_samples(data):
    ticks, = struct.unpack_from("<I", data, 40)
    assert len(data) == 99 + ticks * 46
    return [struct.unpack_from("<BBBhh", data, 124 + t * 46) for t in range(ticks)]


# Only control the host clock and browser Gamepad API. The program receives
# real keyboard, mouse and touch events, and uses its ordinary input loop.
DRIVER = """
let callbacks = [], now = 0
window.requestAnimationFrame = cb => callbacks.push(cb)
window.frame = (ms = 0) => {
    now += ms
    const pending = callbacks
    callbacks = []
    if (!pending.length) throw Error("No frame requested")
    for (const cb of pending) cb(now)
}
window.pad = {
    index: 2, id: 'Test pad', mapping: 'standard', connected: false, axes: [0, 0, 0, 0],
    buttons: Array.from({length: 16}, () => ({pressed: false}))
}
window.other = {...structuredClone(pad), index: 0, id: 'Second pad'}
Object.defineProperty(navigator, 'getGamepads', {
    value: () => [other.connected ? other : null, null, pad.connected ? pad : null]
})
window.push = code => {
    pad.buttons[code].pressed = true
    frame()
    pad.buttons[code].pressed = false
    frame()
}
"""


class Browser:
    def __init__(self, app, html, work, shots, manual=True):
        self.work, self.shots = work, shots
        self.url = html.as_uri()
        self.context = app.new_context(offline=True, has_touch=True, viewport={"width": 1280, "height": 840})
        self.manual = manual
        if manual:
            self.context.add_init_script(DRIVER)
        self.page = p = self.context.new_page()
        self.touch = self.context.new_cdp_session(p)
        self.errors = []
        p.set_default_timeout(5000)
        p.on("request", lambda req: self.errors.append(req.url) if req.url != self.url else None)
        p.on("pageerror", lambda err: self.errors.append(str(err)))
        p.on("console", lambda msg: self.errors.append(msg.text) if msg.type in ("error", "warning") else None)

    def open(self):
        p = self.page
        p.goto(self.url)
        assert p.title() == "Beacon Bay · Framewake" and p.url == self.url
        expect(p.locator("#boot")).to_be_hidden()
        assert p.locator("canvas").is_visible() and self.text("help")
        if self.manual:
            p.evaluate("frame()")
        assert self.text("position") == "0 ticks"

    def text(self, name):
        return self.page.locator("#" + name).text_content()

    def shot(self, name):
        if self.shots:
            self.page.screenshot(path=self.shots / (name + ".png"), full_page=True)

    def points(self, *positions):
        area = self.page.locator("canvas").bounding_box()
        return [{"x": area["x"] + x*area["width"]/360, "y": area["y"] + y*area["height"]/392, "id": i+1}
                for i, (x, y) in enumerate(positions)]

    def fingers(self, event, *positions):
        self.touch.send("Input.dispatchTouchEvent", {"type": event, "touchPoints": self.points(*positions)})

    def click(self, x, y, touch=False):
        pt, = self.points((x, y))
        if touch:
            self.page.touchscreen.tap(pt["x"], pt["y"])
        else:
            self.page.mouse.click(pt["x"], pt["y"])

    def download(self, button, filename):
        with self.page.expect_download() as event:
            self.page.locator("#" + button).click()
        path = self.work / filename
        event.value.save_as(path)
        return path

    def upload(self, button, path, message):
        with self.page.expect_file_chooser() as event:
            self.page.locator("#" + button).click()
        event.value.set_files(path)
        expect(self.page.locator("#notice")).to_contain_text(message)
        self.page.evaluate("frame()")

    def pixels(self, png):
        # Compare logical RGBA, independent of CSS scaling and the PNG encoder.
        assert self.page.evaluate("""async src => {
            const image = new Image()
            image.src = src
            await image.decode()
            const buf = document.createElement("canvas")
            const canvas = document.querySelector("canvas")
            buf.width = canvas.width
            buf.height = canvas.height
            buf.getContext("2d").drawImage(image, 0, 0)
            const rgba = c => c.getContext("2d").getImageData(0, 0, c.width, c.height).data
            const native = rgba(buf)
            return rgba(canvas).every((value, i) => value === native[i])
        }""", "data:image/png;base64," + base64.b64encode(png).decode("ascii"))

    def play(self):
        self.open()
        p = self.page
        self.shot("web")
        p.evaluate("pad.connected = true; pad.axes[0] = .575; frame()")
        assert self.text("pad") == "Gamepad connected" and "left stick" in self.text("help")
        for t in range(153):
            if t == 30:
                p.keyboard.down("ArrowRight")
            if t == 53:
                self.click(305, 300)
            if t == 54:
                self.fingers("touchStart", (160, 300))
            if t == 80:
                self.fingers("touchEnd")
            if t == 106:
                p.evaluate("push(0)")
            if t == 107:
                p.evaluate("pad.connected = false; frame()")
                p.keyboard.up("ArrowRight")
                self.fingers("touchStart", (100, 300), (230, 300))
            if t == 137:
                self.fingers("touchMove", (100, 260), (230, 300))
            if t == 152:
                p.keyboard.press("Space")
            p.evaluate("ms => frame(ms)", 16 if t % 3 == 2 else 17)
        self.fingers("touchEnd")
        assert self.text("pad") == "No gamepad"
        assert self.text("position") == "153 ticks", self.text("position")
        return self.download("save", "browser.fwrn")

    def replay(self, native, png):
        self.open()
        self.upload("open", native, "Verified every boundary from 0 to 153")
        self.page.evaluate("for (let i = 0; i < 51; i++) frame(50)")
        assert self.text("position") == "153 / 153 ticks"
        self.shot("replay")
        screen = "document.querySelector('canvas').toDataURL()"
        before = self.page.evaluate(screen)
        self.page.evaluate("""dispatchEvent(new Event('blur'))
            frame()
            dispatchEvent(new Event('focus'))
            frame()""")
        assert self.page.evaluate(screen) == before
        self.pixels(png)
        compare("Chrome replay", self.download("save", "again.fwrn").read_bytes(), native.read_bytes())
        self.click(300, 365)
        self.page.evaluate("frame()")
        assert self.text("position") == "0 / 153 ticks"
        self.click(180, 365)
        self.page.evaluate("frame()")
        assert self.text("position") == "0 ticks" and self.page.locator("#save").is_disabled()

    def keys(self, *codes):
        for code in codes:
            self.page.keyboard.press(code)
        self.page.evaluate("frame()")

    def handoff(self):
        self.open()
        # One continuous Signal. Hand it off in both index orders, then
        # remove the previous owner in the same snapshot as a new press.
        self.page.evaluate("""
            other.connected = pad.connected = true
            other.buttons[0].pressed = true
            other.axes[0] = .575
            frame(17)
            other.buttons[0].pressed = false
            pad.buttons[0].pressed = true
            pad.axes[0] = -.575
            frame(17)
            other.buttons[0].pressed = true
            pad.buttons[0].pressed = false
            other.axes[0] = 0
            frame(16)
            other.connected = false
            pad.buttons[0].pressed = true
            frame(17)
            other.connected = true
            pad.buttons[0].pressed = false
            frame(17)
            other.connected = false
            dispatchEvent(Object.assign(new Event("gamepaddisconnected"), {gamepad: other}))
            pad.buttons[0].pressed = true
            frame(16)
            pad.connected = false
            frame(17)
        """)
        actual = self.download("save", "handoff.fwrn").read_bytes()
        samples = recorded_samples(actual)
        assert samples == [(16, 16, 0, 500, 0), (16, 0, 0, 0, 0), (16, 0, 0, -500, 0),
                           (16, 0, 0, -500, 0), (16, 0, 0, -500, 0), (16, 0, 0, -500, 0),
                           (0, 0, 16, 0, 0)], samples

    def mouse_buttons(self):
        self.open()
        p = self.page
        left, signal = self.points((35, 300), (305, 300))
        p.mouse.move(left["x"], left["y"])
        p.mouse.down()
        p.mouse.down(button="right")
        p.evaluate("frame(17)")
        # While another button stays down, the primary release is a move.
        p.mouse.up()
        p.evaluate("frame(17)")
        p.mouse.move(signal["x"], signal["y"])
        p.evaluate("frame(16)")
        # Re-press primary without releasing secondary, then start a new
        # chord with secondary first and release it while primary stays down.
        p.mouse.down()
        p.evaluate("frame(17)")
        p.mouse.up()
        p.evaluate("frame(17)")
        p.mouse.up(button="right")
        p.evaluate("frame(16)")
        p.mouse.down(button="right")
        p.mouse.down()
        p.evaluate("frame(17)")
        p.mouse.up(button="right")
        p.evaluate("frame(17)")
        p.mouse.up()
        p.evaluate("frame(16)")
        actual = self.download("save", "mouse.fwrn").read_bytes()
        samples = recorded_samples(actual)
        assert samples == [(1, 1, 0, -1000, 0), (0, 0, 1, 0, 0), (0, 0, 0, 0, 0),
                           (16, 16, 0, 0, 0), (0, 0, 16, 0, 0), (0, 0, 0, 0, 0),
                           (16, 16, 0, 0, 0), (16, 0, 0, 0, 0), (0, 0, 16, 0, 0)], samples

    def overlapping_reads(self, older, newer):
        # Finish an older read after a newer choice has loaded. Neither its
        # contents nor its error may replace the newer run.
        p = self.page
        loaded = "Verified every boundary from 0 to 9."
        for fail in (False, True):
            self.open()
            p.evaluate("""() => {
                const read = File.prototype.arrayBuffer
                File.prototype.arrayBuffer = function() {
                    File.prototype.arrayBuffer = read
                    return new Promise((resolve, reject) => {
                        window.finish = async fail => fail ? reject(Error("Unreadable")) : resolve(await read.call(this))
                        document.body.dataset.reading = "yes"
                    })
                }
            }""")
            with p.expect_file_chooser() as event:
                p.locator("#open").click()
            event.value.set_files(older)
            expect(p.locator("body")).to_have_attribute("data-reading", "yes")
            self.upload("open", newer, loaded)
            p.evaluate("async fail => { await finish(fail); await new Promise(resolve => setTimeout(resolve)) }", fail)
            p.evaluate("frame()")
            assert self.text("notice") == loaded, (fail, self.text("notice"))
            compare("newer run", self.download("save", "newer.fwrn").read_bytes(), newer.read_bytes())
        print("A late read and a late read error left the newer run in place")

    def profile(self):
        encoded = self.page.evaluate("localStorage.getItem('framewake.beacon-bay.controls.1')")
        assert encoded
        data = base64.b64decode(encoded, validate=True)
        assert len(data) == 96 and data[:4] == b"FWAM"
        return data

    def confirmations(self):
        self.open()
        p = self.page

        def both():
            # One poll sees both presses. Holding through another frame
            # and releasing must not count as a fresh confirmation.
            p.evaluate("""
                pad.buttons[0].pressed = other.buttons[0].pressed = true
                frame()
                frame()
                pad.buttons[0].pressed = other.buttons[0].pressed = false
                frame()
            """)

        p.keyboard.press("ArrowRight")
        p.evaluate("pad.connected = other.connected = true; frame(17)")
        self.keys("Escape", "ArrowUp")
        both()
        assert "Start a new run?" in self.text("help") and self.text("position") == "1 tick"
        # Cancel and reopen the same prompt. A touch queued behind the
        # keyboard events must not reuse the previous dialog's frame.
        p.keyboard.press("Escape")
        p.keyboard.press("Enter")
        self.click(248, 235, True)
        p.evaluate("frame()")
        assert "Start a new run?" in self.text("help") and self.text("position") == "1 tick"
        p.evaluate("push(0)")
        assert self.text("position") == "0 ticks" and "Sail" in self.text("help")

        p.evaluate("for (const b of [9,13,0,13,0]) push(b)")
        both()
        assert "A already controls Signal" in self.text("help")
        assert not p.evaluate("localStorage.getItem('framewake.beacon-bay.controls.1')")
        p.evaluate("push(0)")
        assert "Left on A" in self.text("help")
        swapped = self.profile()
        p.evaluate("for (const b of [12,12,12]) push(b)")
        both()
        assert "Reset all controls?" in self.text("help") and self.profile() == swapped
        p.evaluate("push(0)")
        assert struct.unpack_from("<5I", self.profile(), 36) == (14, 15, 12, 13, 0)
        p.evaluate("localStorage.removeItem('framewake.beacon-bay.controls.1')")
        print("New run, swap and reset required a fresh press after the dialog appeared")

    def remaps(self):
        self.open()
        p = self.page
        self.keys("Escape", "ArrowDown", "Enter", "ArrowDown", "Enter", "ArrowRight")
        assert "already controls Right" in self.text("help")
        self.shot("conflict")
        self.keys("Escape")
        assert "Left on Left" in self.text("help")
        self.keys("Enter", "ArrowRight", "Enter")
        assert "already controls Right" in self.text("help")
        self.keys("Enter")
        assert "Left on Right" in self.text("help")
        self.keys(*["ArrowDown"]*4, "Enter", "j", "Escape")
        assert "Press J" in self.text("help")
        self.open()
        assert "Right / Left" in self.text("help") and "Press J" in self.text("help")
        # A deflection with jitter advances exactly one menu item.
        p.evaluate("""pad.connected = true; push(9)
            for (const y of [.8,.67,.79,0]) { pad.axes[1] = y; frame() }
            push(0)""")
        assert "Gamepad. Device" in self.text("help")
        p.evaluate("for(const b of [13,13,13,13,13,0,2,13,15,13,15,13,15]) push(b)")
        assert "Sensitivity 125%" in self.text("help")
        self.shot("controls")
        p.evaluate("push(1)")
        saved = self.profile()
        assert saved[12:16] == bytes([20, 125, 1, 20])
        assert struct.unpack_from("<10I", saved, 16) == (79, 80, 82, 81, 13, 14, 15, 12, 13, 2)
        p.locator("#settings summary").click()
        profile = self.download("export", "controls.fwam")
        assert profile.read_bytes() == saved
        invalid = self.work / "invalid.fwam"
        invalid.write_bytes(saved[:16]+saved[20:24]+saved[20:])
        self.upload("import", invalid, "Invalid controls")
        assert self.profile() == saved
        self.open()
        p.keyboard.down("j")
        p.evaluate("""pad.connected = true; pad.buttons[2].pressed = true
            pad.axes = [1,0,.52,0]; frame(17)""")
        assert "right stick" in self.text("help") and "Press X" in self.text("help")
        p.keyboard.up("j")
        p.evaluate("frame(17); pad.connected = false; frame(16)")
        assert self.text("pad") == "No gamepad"
        p.keyboard.down("ArrowRight")
        p.evaluate("frame(17)")
        p.keyboard.press("j")
        p.evaluate("""dispatchEvent(new Event('blur'))
            pad.connected = true
            frame(5000)
            dispatchEvent(new Event('focus'))
            frame(5000)
            pad.axes[2] = .54
            frame(17)""")
        p.keyboard.up("ArrowRight")
        p.evaluate("""pad.axes[2] = 0; pad.buttons[2].pressed = false; frame()
            pad.axes[2] = .52; frame(17)""")
        assert self.text("position") == "6 ticks"
        actual = self.download("save", "mixed.fwrn").read_bytes()
        samples = recorded_samples(actual)
        assert samples == [(16, 16, 0, 500, 0), (16, 0, 0, 500, 0), (0, 0, 16, 0, 0),
                           (1, 1, 0, -1000, 0), (0, 0, 0, 0, 0), (0, 0, 0, 500, 0)], samples
        self.upload("open", invalid, "Invalid run")
        compare("failed load", self.download("save", "kept.fwrn").read_bytes(), actual)
        p.evaluate("localStorage.removeItem('framewake.beacon-bay.controls.1')")
        self.open()
        p.locator("#settings summary").click()
        self.upload("import", profile, "Controls loaded")
        assert self.profile() == saved and "Press J" in self.text("help")
        print("Keyboard conflict, controller navigation, remap reload, file refusal, hotplug and focus passed")

    def capacity(self):
        self.open()
        self.fingers("touchStart", (305, 300))
        # Four ticks per frame, then an extra frame past the limit.
        self.page.evaluate("for (let i = 0; i < 1801; i++) frame(67)")
        assert self.text("position") == "7200 ticks" and "Recording full" in self.text("help")
        # Reuse the finger slot before a download or a focus change can clear it.
        self.fingers("touchEnd")
        self.click(180, 365, True)
        self.page.evaluate("frame()")
        assert self.text("position") == "0 / 7200 ticks"
        self.click(180, 365, True)
        self.page.evaluate("frame()")
        assert self.text("position") == "7200 ticks"
        full = self.download("save", "full.fwrn")
        data = full.read_bytes()
        assert len(data) == 331299
        self.open()
        self.upload("open", full, "Verified every boundary from 0 to 7200")
        self.page.evaluate("for (let i = 0; i < 1801; i++) frame(67)")
        assert self.text("position") == "7200 / 7200 ticks"
        compare("full replay", self.download("save", "full-copy.fwrn").read_bytes(), data)
        over = self.work / "over-limit.fwrn"
        over.write_bytes(data + b"!")
        self.upload("open", over, "Invalid run")
        compare("oversized import", self.download("save", "full-kept.fwrn").read_bytes(), data)
        return full

    def small_screen(self):
        p = self.page
        p.evaluate("localStorage.removeItem('framewake.beacon-bay.controls.1')")
        p.set_viewport_size({"width": 375, "height": 760})
        self.open()
        self.click(60, 360, True)
        p.evaluate("frame()")
        assert "Touch. Device" in self.text("help")
        self.click(220, 201, True)
        self.click(35, 300, True)
        p.evaluate("frame()")
        assert "already controls Left" in self.text("help")
        self.click(248, 235, True)
        self.click(218, 350, True)
        p.evaluate("frame()")
        self.click(35, 300, True)
        p.evaluate("frame(17)")
        self.shot("touch")
        pt, = self.points((35, 300))
        p.mouse.move(pt["x"], pt["y"])
        p.mouse.down()
        p.evaluate("frame(17)")
        p.mouse.move(4, 10)
        p.mouse.up()
        p.evaluate("frame(16)")
        self.fingers("touchStart", (95, 300))
        p.evaluate("frame(17)")
        self.fingers("touchCancel")
        p.evaluate("frame(17)")
        actual = self.download("save", "touch.fwrn").read_bytes()
        samples = recorded_samples(actual)
        assert samples == [(0, 16, 16, 0, 0), (1, 1, 0, -1000, 0), (0, 0, 1, 0, 0),
                           (2, 2, 0, 1000, 0), (0, 0, 2, 0, 0)], samples
        for width, height in [(320, 568), (390, 844), (640, 360), (812, 375), (1024, 768)]:
            p.set_viewport_size({"width": width, "height": height})
            p.evaluate("scrollTo(0,0)")
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, height)
            assert p.locator("canvas").bounding_box()["height"] <= height, (width, height)
            p.locator("footer summary").scroll_into_view_if_needed()
            assert p.locator("footer summary").bounding_box()["y"] < height
            assert p.evaluate("scrollY > 0 || document.documentElement.scrollHeight <= innerHeight")
        print("Touch remap, cancellation, outside release and scroll passed at five viewport sizes")

    def real_time(self):
        # Leave requestAnimationFrame and navigator.getGamepads alone. Check
        # actual focus/Tab behaviour and the fallback without site storage.
        p = self.page
        p.add_init_script("""Object.defineProperty(window, 'localStorage', {
            get() { throw new DOMException('Storage disabled', 'SecurityError') }
        })""")
        self.open()
        assert "Using defaults" in self.text("notice")
        p.keyboard.press("ArrowRight")
        expect(p.locator("#save")).to_be_enabled()
        p.keyboard.press("Tab")
        expect(p.locator("#help")).to_contain_text("Paused")
        assert p.evaluate("document.activeElement.id") == "save"
        p.keyboard.press("Shift+Tab")
        for code in ["Escape", "ArrowDown", "Enter"] + 5*["ArrowDown"] + ["Enter", "j", "Escape"]:
            p.keyboard.press(code)
        expect(p.locator("#help")).to_contain_text("Press J")
        p.locator("#settings summary").click()
        assert "Save them to a file" in self.text("persistence")
        saved = self.download("export", "temporary.fwam").read_bytes()
        assert saved[:4] == b"FWAM" and struct.unpack_from("<I", saved, 32) == (13,)
        print("Real animation clock, Tab pause and storage-disabled file export passed")

    def close(self):
        self.context.close()
        assert not self.errors, self.errors


def verify(app, exe, html, work, shots):
    def native(*args):
        return subprocess.run([exe, *args], check=True, stdout=subprocess.PIPE, cwd=work, timeout=30,
                              env=dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")).stdout

    expected = reference()
    path = work / "desktop.fwrn"
    live = native("--smoke", "--save", path, "--png")
    compare("SDL", path.read_bytes(), expected)
    # An unavailable driver proves invalid destinations fail before SDL starts.
    alias = work / "alias"
    alias.symlink_to(work, target_is_directory=True)
    for args in [("--profile", "x", "--save", "x"), ("--profile", "x", "--save", alias / "x"),
                 ("--save", "./beacon-bay.fwam"), ("--save", path), ("--save", "missing/run")]:
        result = subprocess.run([exe, *args], cwd=work, capture_output=True, timeout=5,
                                env=dict(os.environ, SDL_VIDEODRIVER="unavailable"))
        assert result.returncode == 1 and b"Cannot use --save" in result.stderr, (args, result.stderr)
    assert set(work.iterdir()) == {path, alias} and path.read_bytes() == expected
    print("Linux refused conflicting, existing and unavailable save paths before opening SDL")
    if shots:
        (shots / "desktop.png").write_bytes(live)
    browser = Browser(app, html, work, shots)
    try:
        web = browser.play()
        compare("Chrome", web.read_bytes(), expected)
        browser.pixels(live)
        assert native("--verify", web) == b"Verified all boundaries 0..153\n"
        again = work / "returned.fwrn"
        replay = native("--smoke", "--open", web, "--save", again, "--png")
        compare("SDL replay", again.read_bytes(), expected)
        browser.replay(path, replay)
        print(f"Chrome {app.version} offline and SDL matched all 153 samples, 154 states, "
              f"{len(expected)} bytes and both final RGBA frames")
        browser.handoff()
        browser.mouse_buttons()
        print("Two-pad handoffs, opposing axes and mouse chords in both button orders passed")
        browser.overlapping_reads(path, work / "mouse.fwrn")
        browser.confirmations()
        browser.remaps()
        # Load the browser's swapped directions, X action and right-stick
        # profile in SDL. Playback never consults it to resolve an input.
        remapped = work / "remapped.fwrn"
        profile = work / "controls.fwam"
        saved = profile.read_bytes()
        native("--smoke", "--profile", profile, "--open", web, "--save", remapped)
        compare("SDL with browser profile", remapped.read_bytes(), expected)
        assert profile.read_bytes() == saved
        full = browser.capacity()
        assert native("--verify", full) == b"Verified all boundaries 0..7200\n"
        print("Chrome replayed all 7200 ticks, rejected an oversized import and Linux verified all states")
        browser.small_screen()
    finally:
        browser.close()
    normal = Browser(app, html, work, None, manual=False)
    try:
        normal.real_time()
    finally:
        normal.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("player", type=Path)
    parser.add_argument("html", type=Path)
    parser.add_argument("--shots", type=Path, help="new directory for synthetic screenshots")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir()
    with tempfile.TemporaryDirectory(prefix="beacon-bay-") as directory, sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        try:
            verify(chrome, args.player.resolve(strict=True), args.html.resolve(strict=True), Path(directory), args.shots)
        finally:
            chrome.close()
