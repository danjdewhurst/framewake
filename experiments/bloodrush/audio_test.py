"""Run python -E -B audio_test.py /absolute/path/to/bloodrush.html offline."""
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright


# The game resumes its context on tap. Only the test drives offline rendering.
# Keep the production graph, including all connections and disconnections.
CLOCK = """
let now = 0, frames = []
performance.now = () => now
window.requestAnimationFrame = callback => frames.push(callback)
window.AudioContext = function () {
    const audio = new OfflineAudioContext(2, 864 * 800, 48000)
    window.mix = audio
    window.continueMix = audio.resume.bind(audio)
    audio.resume = async () => {}
    return audio
}
window.frame = () => {
    // Round up to a whole microsecond so exact boundaries survive conversion
    // to the game's integer nanosecond clock.
    now = Math.ceil(mix.currentTime * 1e6) / 1000
    for (const callback of frames.splice(0)) callback(now)
}
"""

IDLE = """
window.renderIdle = async function () {
    // Suspend at the first 128-sample render quantum on or after each tick.
    // Rendering the whole graph only after death would erase earlier sounds.
    const suspend = tick => mix.suspend(Math.ceil(tick*800/128)*128/48000)
    const stops = Array.from({length:409}, (_, i) => suspend(i+1))
    // Leave the full impact tail before the replay. The offset is an
    // integral number of render quanta, so the same clock rounding applies.
    const restart = 432
    const replay = Array.from({length:410}, (_, i) => suspend(restart+i))
    const result = mix.startRendering()
    const visible = id => document.getElementById(id).checkVisibility()
    const events = []
    let locked = false, hp = "100"
    for (const [index, stop] of stops.entries()) {
        await stop
        const tick = index + 1
        // Pause after a delayed first frame. Only eight of 21 ticks have
        // run. Resume must keep the 13 owed ticks and the fractional tick.
        if (tick < 21) {
            await continueMix()
            continue
        }
        frame()
        if (tick === 21) {
            document.querySelector("#pause").click()
            if (!document.querySelector("#context").textContent.includes("tick 8 /")) {
                throw Error("Test did not retain debt")
            }
            document.querySelector("#resume").click()
            frame()
            frame()
        }
        // Rotate in place for the first two locks. Return to centre for the rest.
        for (const [start,end,code] of [[30,74,"ArrowRight"],[81,169,"ArrowLeft"],[180,224,"ArrowRight"]]) {
            if (tick === start || tick === end) {
                window.dispatchEvent(new KeyboardEvent(tick === start ? "keydown" : "keyup", {code}))
            }
        }
        if (document.body.dataset.mode === "end") {
            events.push([tick, document.querySelector("#heading").textContent])
        } else {
            if (!visible("hp")) throw Error("Missing HP at " + tick)
            const next = document.querySelector("#hp").textContent
            if (visible("lock") && !locked) events.push([tick, "lock"])
            if (next !== hp) events.push([tick, next + " HP"])
            locked = visible("lock")
            hp = next
        }
        await continueMix()
    }
    for (const [index, stop] of replay.entries()) {
        await stop
        frame()
        if (!index) document.querySelector("#watch").click()
        if (!document.querySelector("#boundary").textContent.startsWith("Tick "+index+" /")) {
            throw Error("Wrong replay tick at "+index)
        }
        await continueMix()
    }
    const rendered = await result
    const samples = rendered.getChannelData(0)
    const other = rendered.getChannelData(1)
    for (const channel of [samples,other]) {
        // Different context start times can leave tiny interpolation residuals
        // at zero crossings. Require agreement well below one PCM16 step.
        const mismatch = channel.subarray(0,restart*800)
            .findIndex((v,i)=>!(Math.abs(v-channel[restart*800+i])<=1e-8))
        if (mismatch !== -1) throw Error("Replay audio differs at frame "+mismatch)
    }
    const balance = events.map(([tick]) => {
        const peak = ch => ch.subarray(tick*800,(tick+1)*800).reduce((v,x)=>Math.max(v,Math.abs(x)),0)
        return Math.sign(peak(samples)-peak(other))
    })
    const onsets = start => events.map(([tick]) => {
        tick += start
        // Look one tick either side. Allow the quantum delay and clip attack.
        const offset = samples.subarray((tick-1)*800, (tick+1)*800)
            .findIndex(value => Math.abs(value) > 0.001)
        return offset < 0 ? null : offset - 800
    })
    return {events, balance, onsets:onsets(0), replay:onsets(restart)}
}
"""


def check(page):
    page.locator("body[data-mode=title]").wait_for(state="attached")
    page.locator("#start").tap()
    assert page.locator("#lane").text_content() == "Original"
    assert page.locator("#hp").text_content() == "100"
    result = page.evaluate("""() => Promise.race([
        renderIdle(),
        new Promise((_, reject) => setTimeout(() => reject(Error("Mix timed out")), 120000))
    ])""")
    expected = []
    for hit, label in zip((121, 217, 313, 409), ("75 HP", "50 HP", "25 HP", "Signal lost")):
        expected.extend([[hit - 42, "lock"], [hit, label]])
    assert result["events"] == expected, result
    assert page.locator("#boundary").text_content() == "Tick 409 / 409 · 0 HP"
    assert page.locator("#review").text_content() == "Replay"
    page.locator("#back").tap()
    assert page.locator("#heading").is_visible()
    assert page.locator("#context").text_content() == "Original / tick 409 / 0 pts"
    # The end panel hides the HUD. Read the recorded victim state at death.
    page.locator("#rewind").tap()
    assert page.locator("#boundary").text_content() == "Tick 409 / 409 · 0 HP"
    return result


def check_audio(result):
    assert len(result["onsets"]) == len(result["events"]) == 8
    for (tick, label), delay in zip(result["events"], result["onsets"]):
        print(f"{tick} {label}: {delay} samples" if delay is not None else f"{tick} {label}: silent")
    assert all(delay is not None and 0 <= delay < 256 for delay in result["onsets"]), result
    assert result["onsets"] == result["replay"], result
    assert result["balance"] == [1, 0, -1, 0, 0, 0, 0, 0], result
    print("Matched both channels within 1e-8 through 432 ticks, including left, right and centre warnings")


if not __debug__:
    raise SystemExit("Assertions must be enabled")
url = Path(sys.argv[1]).as_uri()
with sync_playwright() as playwright:
    options = ["--use-angle=swiftshader"] if "--swiftshader" in sys.argv[2:] else []
    browser = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True, args=options)
    page = browser.new_page(offline=True, has_touch=True, reduced_motion="no-preference",
                            viewport={"width": 390, "height": 844})
    page.set_default_timeout(10000)
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: requests.append(request.url))
    page.add_init_script(CLOCK + IDLE)
    page.goto(url)
    print("Chrome", browser.version)
    result = check(page)
    assert not errors, errors
    assert requests == [url], requests
    browser.close()
    check_audio(result)
