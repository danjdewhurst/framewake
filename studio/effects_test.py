"""Build all three web games first. Drive their unmodified offline pages in Chrome."""

import argparse
from base64 import b64encode
from io import BytesIO
from math import ceil, isclose
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import wave

from playwright.sync_api import sync_playwright


# Keep the device clock independent of the frame timestamp.
FRAMES = """
let ms = 0, id = 0
const frames = new Map()
performance.now = () => ms
window.requestAnimationFrame = fn => { frames.set(++id, fn); return id }
window.cancelAnimationFrame = key => frames.delete(key)
window.advance = (seconds, audio = seconds) => {
    ms += seconds * 1000
    device.currentTime += audio
    const pending = [...frames.values()]
    frames.clear()
    for (const fn of pending) fn(ms)
}
"""

# Sources remain active until stopped or until the test delivers an ended event.
CLOCK = FRAMES + """
window.sources = []
window.AudioContext = class {
    constructor() { window.device = this }
    currentTime = 10
    state = "suspended"
    buffers = 0
    resume() { this.state = "running"; this.onstatechange() }
    suspend() { this.state = "suspended"; this.onstatechange() }
    createBuffer(_, samples, rate) {
        return {id: this.buffers++, duration: samples / rate, copyToChannel() {}}
    }
    createBufferSource() {
        return {
            connect() {},
            start(at = 0, offset = 0) {
                this.at = at
                this.offset = offset
                this.now = device.currentTime
                sources.push(this)
            },
            stop() { this.stopped = true }
        }
    }
}
window.events = () => sources.map(v => [v.buffer.id, v.at, v.at - v.now, !!v.stopped])
"""


def load(browser, game):
    page = browser.new_page(offline=True, viewport={"width": 1440, "height": 900})
    page.add_init_script(CLOCK)
    page.set_default_timeout(5000)
    page.goto(Path(f"target/{game}.html").resolve().as_uri())
    button = "#soundToggle" if game == "framewake" else "#audio"
    toggle = page.locator(button)
    # Give the mute click time to win before the first resume completes.
    # Late success and late failure must both leave the button usable.
    for fail in (False, True):
        toggle.evaluate("""async (button, fail) => {
            const proto = AudioContext.prototype, resume = proto.resume
            let finish
            proto.resume = function() {
                return new Promise((ok, reject) => {
                    finish = () => fail ? reject(new Error("Cancelled")) : ok(resume.call(this))
                })
            }
            button.click()
            button.click()
            proto.resume = resume
            finish()
        }""", fail)
        assert toggle.is_enabled()
        assert toggle.get_attribute("title") == ("Turn sound on" if game == "windpost" else "Enable sound")
        assert page.evaluate("sources.length === 0")
    toggle.click()
    page.wait_for_function("window.device?.state === 'running'", polling=20)
    return page


def check(page, cues, rate=1):
    events = page.evaluate("events()")
    assert [e[0] for e in events] == [clip for tick, clip in cues], events
    for (_, at, delay, stopped), (tick, _) in zip(events, cues):
        assert 0 <= delay <= 0.15 / rate and not stopped, events
        assert isclose(at - events[0][1], (tick - cues[0][0]) / (60 * rate), abs_tol=1e-8), events


def crossing(browser):
    for hz in (15, 30, 60, 144):
        page = load(browser, "crossing")
        page.locator("#watch").click()
        page.evaluate("hz => { for (let i = 0; i < hz * 6; ++i) advance(1 / hz) }", hz)
        ticks = [30, 50, 77, 95, 121, 143, 169, 186, 210, 233, 253, 271, 300, 323]
        check(page, [(tick, i % 2) for i, tick in enumerate(ticks)] + [(341, 3)])
        page.evaluate("sources[0].onended(); window.dispatchEvent(new Event('blur'))")
        assert page.evaluate("!sources[0].stopped && sources.slice(1).every(v => v.stopped)")
        page.close()


def windpost(browser):
    page = load(browser, "windpost")
    assert page.evaluate("events()[0].slice(0, 2)") == [4, 0]  # Immediate speaker feedback
    for action in ("blur", "hide", "seek", "frame"):
        page.locator("#audio").click()
        if action == "frame":
            page.locator("#play").click()
        page.evaluate("""action => {
            sources.length = 0
            const resume = device.resume
            let finish
            device.resume = () => new Promise(ok => { finish = ok })
            document.getElementById("audio").click()
            if (action === "frame") { advance(0); advance(0.017) }
            if (action === "blur") window.dispatchEvent(new Event("blur"))
            if (action === "seek") document.getElementById("restart").click()
            if (action === "hide") {
                Object.defineProperty(document, "hidden", {value: true, configurable: true})
                document.dispatchEvent(new Event("visibilitychange"))
                delete document.hidden
            }
            device.resume = resume
            finish(device.resume())
        }""", action)
        assert page.locator("#audio").get_attribute("title") == "Turn sound off"
        if action == "frame":
            assert page.evaluate("sources.map(s => s.buffer.id)") == [4]
            page.locator("#play").click()
        else:
            assert page.evaluate("sources.length === 0"), action
    page.locator("#restart").click()
    page.locator('[data-brush="5"]').click()
    box = page.locator("#screen").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 4.5 / 27, box["y"] + box["height"] * 9.5 / 15)
    page.locator("#keysTab").click()

    def jump(tick):
        page.locator("#scrub").evaluate("""(el, tick) => {
            el.value = tick
            el.dispatchEvent(new Event("input"))
        }""", tick)
        page.locator('[data-bit="4"]').click()

    # The stamp at (4,9) is collected on boundary 4. Move the jump by one tick.
    for tick in (2, 3):
        jump(tick)
        page.locator("#restart").click()
        page.locator("#play").click()
        page.evaluate("sources.length = 0; advance(0); advance(0.067)")
        check(page, [(tick + 1, 0), (4, 1)])
        page.locator("#play").click()
        assert page.evaluate("sources.every(v => v.stopped)")
        jump(tick)
    page.locator("#original").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0); for (let i=0; i<15; ++i) advance(1/15)")
    check(page, [(60, 2)])
    page.locator("#trial").click()
    assert page.evaluate("sources[0].stopped")
    page.close()


def firefly(browser):
    page = load(browser, "firefly")
    page.locator("#watch").click()
    page.evaluate("advance(0); for (let i=0; i<300; ++i) advance(1/15)")
    ticks = [55, 145, 280, 400, 515, 625, 725, 820, 910, 995, 1075, 1145]
    check(page, [(tick, 0) for tick in ticks] + [(1200, 2)])
    page.locator("#audio").click()
    assert page.evaluate("sources.every(v => v.stopped)")
    page.locator("#watch").click()
    page.evaluate("sources.length = 0; advance(0); for (let i=0; i<15; ++i) advance(1/15)")
    assert page.evaluate("sources.length === 0")
    page.locator("#audio").click()
    page.evaluate("for (let i=0; i<22; ++i) advance(1/15)")
    check(page, [(145, 0)])
    assert page.evaluate("device.buffers === 3")
    page.close()

    # Live and replay stops cancel earlier feedback. The matching tick
    # itself stays silent. Resume must allow later effects once each.
    page = load(browser, "firefly")
    page.locator("#events").click()
    page.locator("#filter").select_option("thorn")
    page.locator("#stopOnHit").click()
    for button in ("#primary", "#watch"):
        page.locator(button).click()
        page.evaluate("sources.length = 0; advance(0); for (let i=0; i<36; ++i) advance(1/15)")
        assert page.locator("#outcome").inner_text() == "Thorn hit"
        assert page.evaluate("sources.length === 1 && sources[0].buffer.id === 0 && sources[0].stopped")
    page.locator("#filter").select_option("pickup")
    page.locator("#watch").click()
    page.evaluate("sources.length = 0; advance(0); for (let i=0; i<14; ++i) advance(1/15)")
    assert page.locator("#outcome").inner_text() == "Light caught"
    assert page.evaluate("sources.length === 0")
    page.locator("#watch").click()
    page.evaluate("advance(0); for (let i=0; i<22; ++i) advance(1/15)")
    assert page.evaluate("sources.length === 1 && sources[0].buffer.id === 1 && !sources[0].stopped")
    page.close()


def studio(browser):
    page = load(browser, "framewake")
    page.locator("#soundToggle").click()
    page.locator("#audioTab").click()
    page.locator("#firstCueDiff").click()
    assert page.evaluate("sources.length === 0")
    # Two requests during startup should play only the latest clip. An
    # explicit mute must still win over a pending Listen request.
    for mute in (True, False):
        page.locator("#cuePair button").evaluate("""async (button, mute) => {
            const resume = device.resume
            let finish
            const pending = new Promise(resolve => { finish = resolve })
            device.resume = () => pending
            button.click()
            button.click()
            if (mute) document.getElementById("soundToggle").click()
            device.resume = resume
            finish(device.resume())
            await pending
        }""", mute)
        assert page.locator("#soundToggle").get_attribute("aria-pressed") == str(not mute).lower()
        if mute:
            assert page.evaluate("sources.length === 0")
    assert page.evaluate("sources.length === 1 && sources[0].buffer.id === 0")
    assert page.locator("#tick").input_value() == "29"
    page.locator("#nextCue").click()
    assert page.evaluate("sources.length === 1 && sources[0].stopped")
    page.locator("#cuePair button").click()
    assert page.evaluate("sources.length === 2 && sources[1].buffer.id === 1")
    page.locator("#inspectTab").click()
    assert page.evaluate("sources[1].stopped")
    # A short jump lands on tick 3. A buffered press jumps again on tick 4.
    page.locator("#rule-jump_speed").fill("1")
    page.keyboard.press("Enter")
    page.locator("#inputTab").click()
    page.locator("#logTick").fill("0")
    page.keyboard.press("Enter")
    for tick in (0, 2):
        page.get_by_role("button", name=f"Jump at tick {tick}", exact=True).click()
    page.locator("#inspectTab").click()
    for rate in (1, 2, 0.5, 0.25):
        page.locator("#start").click()
        page.select_option("#speed", str(rate))
        page.locator("#play").click()
        page.evaluate("rate => { sources.length = 0; advance(0.067 / rate) }", rate)
        check(page, [(1, 0), (3, 1), (4, 0)], rate)
        page.locator("#play").click()
        assert page.evaluate("sources.every(v => v.stopped)")
    page.select_option("#speed", "1")
    # Switch speed mid-run. Cancel the old lead and start the next
    # interval at the new rate, without replaying the first jump.
    page.locator("#start").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0.017)")
    page.select_option("#speed", "2")
    assert page.evaluate("sources.shift().stopped")
    page.evaluate("advance(0.025)")
    check(page, [(3, 1), (4, 0)], 2)
    page.select_option("#speed", "1")
    # A quiet tick is already late. The landing and next jump still have
    # time to play on the original clock.
    page.locator("#start").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0.017); advance(0.050)")
    check(page, [(1, 0), (3, 1), (4, 0)])
    # Arriving 10 ms later misses the start of the landing. Play only its
    # remaining samples, leaving the next jump at its original deadline.
    page.locator("#start").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0.017); advance(0.060)")
    jump, land, again = page.evaluate("events()")
    assert isclose(land[2], 0, abs_tol=1e-8)
    assert isclose(page.evaluate("sources[1].offset"), 0.060 - 0.020 - 2/60, abs_tol=1e-8)
    assert isclose(again[1] - jump[1], 3/60, abs_tol=1e-8)
    # Skip an already finished landing. The second jump still has a tail.
    page.locator("#start").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0.017); advance(0.050, 0.180)")
    assert page.evaluate("sources.map(s => s.buffer.id)") == [0, 0]
    assert isclose(page.evaluate("sources[1].offset"), 0.110, abs_tol=1e-8)
    page.locator("#audioTab").click()
    page.locator("#prevCue").click()
    assert "Scheduled late" in page.locator("#cuePair").inner_text()
    page.locator("#prevCue").click()
    assert "Skipped late" in page.locator("#cuePair").inner_text()
    page.locator("#inspectTab").click()
    page.locator("#start").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0.017); device.suspend(); advance(0.034, 0)")
    assert page.evaluate("sources.length === 1 && sources[0].stopped")
    page.evaluate("device.resume(); sources.length = 0; advance(0.017)")
    check(page, [(4, 0)])
    page.locator("#start").click()
    assert page.evaluate("sources[0].stopped")

    # The device jumps ahead between the jump and landing. Start a new
    # interval from currentTime, with the next jump one tick after landing.
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(0.017); advance(0.05, 2)")
    assert page.evaluate("sources.shift().stopped")
    check(page, [(3, 1), (4, 0)])
    page.locator("#take").click()
    assert page.evaluate("sources.every(v => v.stopped)")
    page.locator("#discard").click()

    # Drain a second of debt on a stalled device. Only the current batch
    # can remain queued. A new live take must start with an empty clock.
    page.locator("#start").click()
    page.locator("#play").click()
    page.evaluate("sources.length = 0; advance(1); advance(0, 0)")
    assert page.evaluate("sources.length > 0 && sources.every(v => v.stopped)")
    page.locator("#start").click()
    page.locator("#take").click()
    page.keyboard.press("Space")
    page.evaluate("sources.length = 0; advance(0.067)")
    check(page, [(1, 0), (3, 1)])
    assert page.evaluate("events()[0][2] <= 0.021")
    page.locator("#discard").click()
    assert page.evaluate("sources.every(v => v.stopped)")
    page.close()


def render(browser, game, recording):
    """Run real Web Audio nodes and compare both channels with the native WAV."""
    with wave.open(BytesIO(recording)) as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (48000, 2, 2)
        frames = wav.getnframes()
        pcm = wav.readframes(frames)
        assert len(pcm) == frames * 4 and any(pcm)
    for hz in (15, 30, 60, 144):
        # The first frame with a full tick sets the clock, plus 20 ms lead.
        lead = round(48000 * ceil(hz / 60) / hz) + 960
        expected = bytes(lead * 4) + pcm + bytes(4800 * 4)
        page = browser.new_page(offline=True, viewport={"width": 1440, "height": 900})
        page.add_init_script(FRAMES + """
            window.AudioContext = class {
                constructor() {
                    window.device = this
                    this.ctx = new OfflineAudioContext(2, LENGTH, 48000)
                    this.destination = this.ctx.destination
                }
                currentTime = 0
                state = "suspended"
                resume() { this.state = "running"; this.onstatechange() }
                createBuffer(...args) { return this.ctx.createBuffer(...args) }
                createBufferSource() { return this.ctx.createBufferSource() }
            }
        """.replace("LENGTH", str(len(expected) // 4)))
        page.goto(Path(f"target/{game}.html").resolve().as_uri())
        page.locator("#audio").click()
        if game == "windpost":
            # Seeking cancels the speaker button's confirmation sound.
            page.locator("#original").click()
            page.locator("#restart").click()
        page.locator("#play" if game == "windpost" else "#watch").click()
        mismatch = page.evaluate("""async ([hz, count, expected]) => {
            advance(0)
            for (let i = 0; i < count; ++i) advance(1 / hz)
            const native = new DataView(Uint8Array.from(atob(expected), c => c.charCodeAt(0)).buffer)
            const audio = await device.ctx.startRendering()
            for (let channel = 0; channel < 2; ++channel) {
                const pcm = audio.getChannelData(channel)
                for (let i = 0; i < pcm.length; ++i) {
                    const sample = Math.max(-32768, Math.min(32767, Math.round(pcm[i] * 32768)))
                    const want = native.getInt16(4 * i + 2 * channel, true)
                    if (sample !== want) return {channel, frame: i, sample, want}
                }
            }
        }""", [hz, ceil(frames * hz / 48000) + 1, b64encode(expected).decode("ascii")])
        page.close()
        assert mismatch is None, (game, hz, mismatch)
    print(game, frames, "stereo frames matched at 15, 30, 60 and 144 Hz")


def compare_exports(browser):
    def run(program, *args):
        return subprocess.check_output(["target/" + program, *args], timeout=15)

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "recording"
        path.write_bytes(run("wake", "demo"))
        render(browser, "crossing", run("wake", "audio", path))
        path.write_bytes(run("firefly", "--demo"))
        render(browser, "firefly", run("firefly", "--audio", path))
        path.write_bytes(run("post", "generate", "42"))
        render(browser, "windpost", run("post", "audio", path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--render", action="store_true", help="compare with native WAV exports")
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        for test in (crossing, windpost, firefly, studio):
            test(browser)
            print(test.__name__, "passed in Chrome", browser.version)
        if args.render:
            compare_exports(browser)
        browser.close()
