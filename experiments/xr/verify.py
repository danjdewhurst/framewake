"""Play Moorings on a screen and in a headset that is emulated, and compare the recordings with native Blood.

python3 -IB experiments/xr/verify.py DIRECTORY_OF_BUILD_SH [NEW_DIRECTORY_FOR_PICTURES]

The headset is IWER 2.10.0, the emulator of Meta (MIT). Set IWER to its build/iwer.min.js. Without
it, the part with the headset does not run, and the last line says so.
"""

import hashlib
import io
import json
from math import atan2, cos, hypot, pi, sin
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(sys.argv[1]).resolve()
SHOTS = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
PAGE = (ROOT / "xr.html").as_uri()
IWER = os.environ.get("IWER")
DIGEST = "fa686037e908e1434cb24db9d9a1facf56018f0f2e3acab8438dd0779786c1f7"
HOOKS = [(-.45 + .3 * i, 1.45, -.7) for i in range(4)]
EMULATE = """globalThis.device = new IWER.XRDevice(IWER.metaQuest3); device.stereoEnabled = true; device.installRuntime({forceInstall:true}); device.position.set(0,1.6,.1)
device.controllers.left.connected = false
// What the emulator does not do itself. A headset that is hidden gives no pictures. A device can lose the place of a
// controller and go on with a guess, while the emulator calls each place a guess. And a browser can keep the pictures of the screen back while the headset is on.
const asks = XRSession.prototype.requestAnimationFrame, poses = XRFrame.prototype.getPose, screen = requestAnimationFrame, cancel = cancelAnimationFrame
let waits = [], kept = new Map()
globalThis.still = false; globalThis.blind = false; globalThis.loops = []
XRSession.prototype.requestAnimationFrame = function (f) { if (!still) return asks.call(this,f); waits.push([this,f]); return 0 }
globalThis.go = () => { still = false; for (const [s,f] of waits.splice(0)) asks.call(s,f) }
XRFrame.prototype.getPose = function (...a) { const p = poses.apply(this,a); return p && {transform:p.transform,emulatedPosition:blind} }
globalThis.requestAnimationFrame = f => {
    if (f.name !== "onScreen") return screen(f)
    const id = screen(t => { if (device.activeSession) kept.set(id,f); else { loops.push(t); f(t) } })
    return id
}
globalThis.cancelAnimationFrame = id => { kept.delete(id); cancel(id) }
globalThis.release = () => { for (const f of kept.values()) requestAnimationFrame(f); kept.clear() }"""
METER = """() => {
    const m = moorings.watch(), out = []
    let t = 0
    // 90 pictures in a second for more than ten minutes. Only ten at the start are late.
    for (let i = 0; i < 60000; i++) m.add(t += i && i <= 10 ? 30 : 1000/90,i < 100 ? 4 : 1,90)
    out.push(m.report())
    // Then the device goes down to 72, and after a pause nothing is late.
    for (let i = 0; i < 1000; i++) m.add(t += 1000/72,1,72)
    m.rest()
    m.add(t += 5000,1,72)
    out.push(m.report())
    // A screen does not say its rate.
    const s = moorings.watch()
    for (let i = 0; i < 1000; i++) s.add(t += i%100 === 50 ? 40 : 16.7,1)
    out.push(s.report())
    return out
}"""


def drift(i, tick):
    """Where lamp i is while it drifts, in metres, as in game.blood."""
    way, wave = (tick + 240 * i) % 960, (tick + 45 * i) % 180
    x, y = min(way, 960 - way), min(wave, 180 - wave)
    return (x * 10 / 3 - 800) / 1000, (880 + 50 * i + y / 2) / 1000, (-760 + 30 * i) / 1000


def tape(data):
    """The hands of each tick: (here, grip, place, aim) for left and right, and if the tick is fresh."""
    magic, version, count = struct.unpack_from("<4sII", data)
    assert magic == b"FWXR" and version == 1 and len(data) == 16 + 29 * count
    rows = []
    for i in range(count):
        flags, *n = struct.unpack_from("<B12hI", data, 12 + 29 * i)
        rows.append([(bool(flags >> 2 * h & 1), bool(flags >> 2 * h & 2), n[6 * h:6 * h + 3], n[6 * h + 3:6 * h + 6]) for h in (0, 1)] + [bool(flags & 16)])
    return rows


def tip(hand):
    return [hand[2][k] / 1000 + .35 * hand[3][k] / 1024 for k in range(3)]


def native(path):
    got = subprocess.run([ROOT / "xrreplay", "play", path], capture_output=True, text=True, timeout=60)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


class Room:
    """One page. It has no network, and an error on it is an error here."""

    def __init__(self, browser, script=None, **options):
        self.page = browser.new_page(offline=True, accept_downloads=True, **{"viewport": {"width": 1280, "height": 860}, **options})
        self.errors, self.asked = [], []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        # The emulator writes an error of a frame here and goes on.
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("request", lambda r: self.asked.append(r.url))
        if script:
            self.page.add_init_script(path=IWER)
            self.page.add_init_script(script)
        self.page.goto(PAGE)
        self.page.wait_for_selector("#stage[data-state]")

    def facts(self):
        return self.page.evaluate("moorings.facts()")

    def until(self, what, arg=None):
        # The policy of the page allows no eval, so ask from here.
        for _ in range(400):
            if self.page.evaluate(what, arg):
                return
            self.page.wait_for_timeout(25)
        raise AssertionError((what, arg, self.facts(), self.page.locator("#notice").inner_text()))

    def ticks(self, n):
        self.until("t => moorings.facts().tick >= t", self.facts()["tick"] + n)

    def click(self, selector):
        self.page.evaluate("s => document.querySelector(s).click()", selector)

    def save(self, path):
        with self.page.expect_download() as got:
            self.click("#save")
        got.value.save_as(path)
        return path.read_bytes()

    def close(self):
        self.page.close()
        assert not self.errors, self.errors
        assert all(u.startswith(("file:", "blob:", "data:")) for u in self.asked), self.asked


def spot(room, p):
    """Where a place in the room is on the page."""
    box = room.page.locator("#view").bounding_box()
    zoom, deep = min(1.75, box["width"] / box["height"] * 1.55), .75 - p[2]
    return box["x"] + box["width"] / 2 + p[0] * zoom / deep * box["height"] / 2, box["y"] + box["height"] / 2 - (p[1] - 1.3) * zoom / deep * box["height"] / 2


def on_screen(browser, work):
    room = Room(browser)
    page = room.page
    assert "There is no headset" in page.locator("#headset").inner_text() and page.locator("#enter").is_hidden()
    assert room.facts()["mode"] == "play" and page.locator("#save").is_disabled() and not page.locator("#record").is_checked()

    # Nothing is kept before a yes, and after a no it is gone.
    page.check("#record")
    room.ticks(20)
    assert room.facts()["mode"] == "record" and room.facts()["length"] >= 20
    page.uncheck("#record")
    assert room.facts()["mode"] == "play" and room.facts()["length"] == 0 and page.locator("#save").is_disabled()

    # A mouse takes a lamp from the water and hangs it up.
    page.check("#record")
    # A press in the first tick after a start is an old one.
    room.ticks(3)
    page.mouse.move(*spot(room, drift(1, room.facts()["tick"] + 6)))
    page.mouse.down()
    room.until("() => moorings.facts().hands[1] === 1")
    page.mouse.move(*spot(room, HOOKS[2]), steps=12)
    room.ticks(8)
    if SHOTS:
        page.screenshot(path=SHOTS / "screen.png")
    page.mouse.up()
    room.until("() => moorings.facts().hung === 1")
    # The same with the keys: the rod is at a hook, and the lamp goes back into the hand.
    page.mouse.move(2, 2)
    page.focus("#view")
    page.keyboard.down(" ")
    room.until("() => moorings.facts().hands[1] === 1")
    page.keyboard.down("ArrowDown")
    room.ticks(30)
    page.keyboard.up("ArrowDown")
    page.keyboard.up(" ")
    room.until("() => moorings.facts().hung === 0")
    page.click("#run")
    still = room.facts()
    page.wait_for_timeout(200)
    assert room.facts() == still
    page.click("#run")
    room.ticks(5)
    page.click("#run")
    end, data = room.facts(), room.save(work / "screen.fwxr")
    got = native(work / "screen.fwxr")
    assert got["ticks"] == end["tick"] == end["length"] and got["digest"] == int(end["digest"], 16), (got, end)
    rows = tape(data)
    # The first tick and the first one after the pause are fresh, and no others.
    assert [i for i, r in enumerate(rows) if r[2]] == [0, still["tick"]] and not any(r[0][0] for r in rows)

    # The recording of native Blood comes out the same here, forward and back.
    subprocess.run([ROOT / "xrreplay", "sample", work / "sample.fwxr"], check=True, timeout=60)
    sample = native(work / "sample.fwxr")
    page.set_input_files("#open", work / "sample.fwxr")
    room.until("() => { const f = moorings.facts(); return f.mode === 'show' && f.tick === f.length }")
    at = room.facts()
    assert at["digest"] == f"{sample['digest']:08x}" and at["hung"] == 4 and at["differs"] == 0
    room.until("() => document.querySelector('#tape').textContent === 'All 322 ticks came out the same as in the recording.'")
    page.evaluate("() => { const s = document.querySelector('#seek'); s.value = 150; s.dispatchEvent(new Event('input')) }")
    assert room.facts()["tick"] == 150 and room.facts()["hung"] == 1
    if SHOTS:
        page.screenshot(path=SHOTS / "replay.png")
    before = room.facts()
    for name, bad in (("cut.fwxr", (work / "sample.fwxr").read_bytes()[:-9]), ("other.fwxr", b"nothing at all, and long enough"), ("empty.fwxr", b"")):
        (work / name).write_bytes(bad)
        page.set_input_files("#open", work / name)
        room.until("n => document.querySelector('#notice').textContent.startsWith(n)", name)
        assert room.facts() == before, name
    page.click("#leave")
    assert room.facts()["mode"] == "play"

    # A page that stood still does not run after the time that it missed.
    room.ticks(5)
    was = room.facts()
    page.evaluate("() => { const end = performance.now()+900; while (performance.now() < end); }")
    room.ticks(1)
    now = room.facts()
    assert now["skipped"] >= 50 and now["tick"] - was["tick"] < 40, (was, now)

    # The times count each picture, however long it goes on.
    long, slower, plain = page.evaluate(METER)
    assert long["pictures"] == 60000 and long["late"] == 10 and [r["rate"] for r in long["rates"]] == [90], long
    first = long["rates"][0]
    assert first["gap"]["all"] > 29 and abs(first["gap"]["most"] - 11.1) < .11 and first["work"] == {"half": 1.1, "most": 1.1, "all": 4}, first
    assert slower["pictures"] == 61001 and slower["late"] == 10 and [(r["rate"], r["pictures"], r["late"]) for r in slower["rates"]] == [(72, 1001, 0), (90, 60000, 10)], slower
    assert plain["late"] == 10 and plain["rates"][0]["rate"] is None and abs(plain["rates"][0]["usual"] - 16.7) < .11, plain

    # The browser takes the picture away and gives it back. The game goes on.
    page.evaluate("() => { globalThis.lose = document.querySelector('#view').getContext('webgl2').getExtension('WEBGL_lose_context'); lose.loseContext() }")
    room.ticks(20)
    page.evaluate("lose.restoreContext()")
    page.wait_for_timeout(300)
    assert len(Image.open(io.BytesIO(page.locator("#view").screenshot())).convert("RGB").getcolors(1 << 24)) > 50
    room.close()

    phone = Room(browser, viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True)
    assert phone.page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # A finger takes a lamp, brings it to a hook and lets go.
    touch = phone.page.context.new_cdp_session(phone.page)

    def finger(kind, *at):
        touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": at[0], "y": at[1]}] if at else []})
    phone.ticks(5)
    begin = spot(phone, drift(2, phone.facts()["tick"] + 5))
    finger("touchStart", *begin)
    phone.until("() => moorings.facts().hands[1] === 2")
    end = spot(phone, HOOKS[1])
    for i in range(1, 13):
        finger("touchMove", *(a + (b - a) * i / 12 for a, b in zip(begin, end)))
        phone.page.wait_for_timeout(16)
    phone.ticks(8)
    assert phone.facts()["hands"][1] == 2 and phone.facts()["hung"] == 0
    finger("touchEnd")
    phone.until("() => moorings.facts().hung === 1")
    assert phone.facts()["hands"][1] == -1 and phone.page.evaluate("scrollY") == 0
    if SHOTS:
        phone.page.screenshot(path=SHOTS / "phone.png", full_page=True)
    phone.close()
    print("Screen: a mouse, the keys and a finger play. Consent, recordings, pauses and a lost picture do as the guide says.")


def in_parts(browser):
    """The same five seconds in pictures at these times, in milliseconds. The ticks and the state are the same."""
    ends = []
    for times in ([1000 + 50 * i for i in range(101)], [round(1000 + i * 50 / 3, 1) for i in range(301)], [1000 + i * 1000 / 90 for i in range(451)], [1000 + i * 1000 / 144 for i in range(721)]):
        page = browser.new_page(offline=True)
        page.add_init_script("""const times = %s, screen = requestAnimationFrame
globalThis.requestAnimationFrame = f => f.name === "onScreen" ? times.length ? setTimeout(() => f(times.shift())) : globalThis.over = true : screen(f)""" % json.dumps(times))
        page.goto(PAGE)
        while not page.evaluate("!!globalThis.over"):
            page.wait_for_timeout(50)
        ends.append((times[-1], page.evaluate("[moorings.facts().tick,moorings.facts().digest,moorings.facts().skipped]")))
        page.close()
    assert all(abs(t - 6000) < .001 and e == [300, ends[0][1][1], 0] for t, e in ends), ends


def fronts(image):
    """The middle of everything with the colour of the front of a hook, in pixels from the left."""
    wide, data = image.width, image.tobytes()
    found = [i // 3 % wide for i in range(0, len(data), 3) if data[i:i + 3] == b"\x93\x9e\xa4"]
    assert len(found) > 1000, len(found)
    return sum(found) / len(found)


def in_headset(browser, work):
    room = Room(browser, EMULATE)
    page = room.page
    move = lambda name, p: page.evaluate("([n,p]) => (n === 'head' ? device : device.controllers[n]).position.set(...p)", [name, p])
    press = lambda on, button="trigger": page.evaluate("([b,v]) => device.controllers.right.updateButtonValue(b,v)", [button, int(on)])
    see = lambda state: page.evaluate("s => device.updateVisibilityState(s)", state)
    assert page.locator("#enter").is_visible() and "A headset is ready" in page.locator("#headset").inner_text()
    page.check("#record")
    page.evaluate("device.controllers.right.connected = false")
    page.click("#enter")
    room.until("() => document.querySelector('#stage').dataset.visible === 'visible'")
    room.ticks(10)
    assert page.locator("#notice").inner_text() == ""

    # Each eye has its own picture. The hooks do not move, and their fronts are 0.79 m before the eyes. So they are as
    # far apart in the two as the eyes are from each other at that distance.
    picture = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    wide = picture.width // 2
    gap = fronts(picture.crop((0, 0, wide, picture.height))) - fronts(picture.crop((wide, 0, 2 * wide, picture.height)))
    ipd, fovy = page.evaluate("[device.ipd, device.fovy]")
    want = ipd / .791 / (2 * (wide / picture.height) * (sin(fovy / 2) / cos(fovy / 2))) * wide
    assert abs(gap - want) < .02 * want, (gap, want)

    # Where the end of the rod is, seen from the controller. The recording says it.
    page.evaluate("device.controllers.right.connected = true")
    move("right", (.2, 1.2, -.3))
    room.ticks(20)
    last = lambda: tape(room.save(work / "now.fwxr"))[-1]
    off = [a - b for a, b in zip(tip(last()[1]), (.2, 1.2, -.3))]
    assert .2 < hypot(*off) < .5, off
    reach = lambda p: move("right", [a - b for a, b in zip(p, off)])

    # Take a lamp and hang it up.
    reach(drift(1, room.facts()["tick"] + 12))
    room.ticks(4)
    press(True)
    room.until("() => moorings.facts().hands[1] === 1")
    if SHOTS:
        reach((HOOKS[1][0], 1.3, -.6))
        room.ticks(6)
        page.screenshot(path=SHOTS / "headset.png")
    reach(HOOKS[1])
    room.ticks(6)
    press(False)
    room.until("() => moorings.facts().hung === 1")

    # The player opens the menu of the headset with a lamp in the hand. No time goes by, and the
    # hand that comes back at another place does not throw.
    press(True)
    room.until("() => moorings.facts().hands[1] === 1")
    for state in ("visible-blurred", "hidden"):
        see(state)
        room.until("s => document.querySelector('#stage').dataset.visible === s", state)
        page.wait_for_timeout(50)
        was = room.facts()
        page.wait_for_timeout(700)
        assert room.facts() == was, state
    reach((.3, 1.2, -.5))
    # The emulator lets go of all buttons for the menu. This player still holds.
    press(True)
    see("visible")
    room.ticks(5)
    now = room.facts()
    assert now["hands"][1] == 1 and now["skipped"] == 0 and now["tick"] < was["tick"] + 60
    assert tape(room.save(work / "now.fwxr"))[was["tick"]][2]

    # The headset is hidden for a moment, and the page gets no pictures in that time. No time goes by.
    page.evaluate("still = true")
    page.wait_for_timeout(100)
    was = room.facts()
    see("hidden")
    page.wait_for_timeout(300)
    see("visible")
    press(True)
    page.evaluate("go()")
    room.ticks(5)
    rows = tape(room.save(work / "now.fwxr"))
    assert rows[was["tick"]][2] and room.facts()["skipped"] == 0 and room.facts()["hands"][1] == now["hands"][1]

    # The controller is there, but the device only guesses where. After half a second the lamp falls.
    page.evaluate("blind = true")
    room.until("() => moorings.facts().hands[1] === -1")
    assert page.evaluate("device.controllers.right.connected") and not tape(room.save(work / "now.fwxr"))[-1][1][0]
    press(False)
    page.evaluate("blind = false")
    room.ticks(5)
    assert tape(room.save(work / "now.fwxr"))[-1][1][0]
    reach(drift(3, room.facts()["tick"] + 12))
    room.ticks(4)
    press(True)
    room.until("() => moorings.facts().hands[1] === 3")

    # A controller out of sight holds the lamp for half a second, and then it falls.
    page.evaluate("device.controllers.right.connected = false")
    room.until("() => moorings.facts().hands[1] === -1")
    page.evaluate("device.controllers.right.connected = true")
    press(False)

    # The thumbstick puts the middle of the floor below the head, with the front where it looks.
    yaw = pi / 6
    page.evaluate("y => { device.position.set(.5,1.6,.3); device.quaternion.set(0,Math.sin(y/2),0,Math.cos(y/2)) }", yaw)
    move("right", (.2, 1.2, -.3))
    room.ticks(10)
    before = tip(last()[1])
    press(True, "thumbstick")
    room.ticks(10)
    press(False, "thumbstick")
    after = tip(last()[1])
    x, z = before[0] - .5, before[2] - .3
    assert hypot(after[0] - (x * cos(yaw) - z * sin(yaw)), after[1] - before[1], after[2] - (x * sin(yaw) + z * cos(yaw))) < .004, (before, after)
    # The headset can do that too. What the page moved before does not count any more.
    was = room.facts()["tick"]
    page.evaluate("device.recenter()")
    room.ticks(10)
    rows = tape(room.save(work / "headset.fwxr"))
    assert all(abs(v) <= 4000 for r in rows for h in r[:2] for v in h[2])
    assert sum(r[2] for r in rows[was:]) == 1 and hypot(*(a - b for a, b in zip(tip(rows[-1][1]), after))) < .004, (after, rows[-1])

    # Without the headset the game goes on at the screen, and the recording too.
    page.evaluate("device.activeSession.end()")
    room.until("() => document.querySelector('#headset').textContent.startsWith('A headset is ready')")
    # A picture of the screen that the browser kept back comes now, and there is still one loop.
    page.evaluate("release()")
    room.ticks(20)
    times = page.evaluate("loops")
    assert len(times) > 10 and len(set(times)) == len(times), times
    page.click("#run")
    end = room.facts()
    room.save(work / "headset.fwxr")
    got = native(work / "headset.fwxr")
    assert got["ticks"] == end["tick"] and got["digest"] == int(end["digest"], 16), (got, end)
    # And in again.
    page.click("#run")
    page.click("#enter")
    room.ticks(150)
    # The device changes its rate, and the times of the two stay apart.
    page.evaluate("device.activeSession.updateTargetFrameRate(72)")
    room.ticks(150)
    page.evaluate("device.activeSession.end()")
    room.until("() => document.querySelector('#headset').textContent.startsWith('A headset is ready')")
    # The times of the headset stay until the next start.
    times = page.evaluate("moorings.times()")
    assert [r["rate"] for r in times["rates"]] == [72, 90] and all(r["pictures"] > 50 for r in times["rates"]), times
    room.ticks(20)
    assert page.evaluate("moorings.times()") == times and "in the headset" in page.locator("#count").inner_text()
    page.click("#restart")
    room.ticks(5)
    assert page.evaluate("moorings.times()")["pictures"] < 60
    room.close()

    # A player says no to the height of the floor. Then the game takes one, and plays.
    room = Room(browser, EMULATE + "\nconst ask = XRSession.prototype.requestReferenceSpace\nXRSession.prototype.requestReferenceSpace = function (t) { return t === 'local-floor' ? Promise.reject(new DOMException('no','NotSupportedError')) : ask.call(this,t) }")
    room.page.check("#record")
    room.page.evaluate("device.controllers.right.position.set(.2,1.2,-.3)")
    room.page.click("#enter")
    room.ticks(20)
    hand = tape(room.save(work / "low.fwxr"))[-1][1]
    assert hand[0], hand
    room.page.evaluate("device.activeSession.end()")
    room.close()
    # And the headset says no to all of it.
    room = Room(browser, EMULATE + "\nnavigator.xr.requestSession = () => Promise.reject(new DOMException('Somebody else has it.','InvalidStateError'))")
    room.page.click("#enter")
    room.until("() => document.querySelector('#notice').textContent === 'The headset did not start. Somebody else has it.'")
    room.ticks(5)
    room.close()
    print("Headset (emulated): two views, hands, a new middle, interruptions, and the way back to the screen.")
    return times


def main():
    if SHOTS:
        SHOTS.mkdir()
    with tempfile.TemporaryDirectory(prefix="framewake-xr-") as d, sync_playwright() as pw:
        work = Path(d)
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        try:
            on_screen(browser, work)
            in_parts(browser)
            if IWER:
                assert hashlib.sha256(Path(IWER).read_bytes()).hexdigest() == DIGEST, "This is not IWER 2.10.0."
                times = in_headset(browser, work)
                print("Times in the emulator, in software and not of a headset:", json.dumps(times))
        finally:
            browser.close()
    bench = json.loads(subprocess.run([ROOT / "xrreplay", "bench"], capture_output=True, check=True, timeout=120).stdout)
    print("Native, one thread:", json.dumps(bench))
    print("All of it is good." if IWER else "The screen is good. IWER is not set, so the headset was not tried.")


main()
