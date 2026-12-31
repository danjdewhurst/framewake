"""Exercise the packaged sound check without a server or network."""
import json
from pathlib import Path
import sys
import tempfile
import wave

from playwright.sync_api import expect, sync_playwright

URL = Path("target/mix.html").resolve().as_uri()


def wav(path, channels, frames):
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(channels)
        stream.setsampwidth(2)
        stream.setframerate(48000)
        stream.writeframes(b"\x00\x20\x00\xe0" * (frames * channels // 2))


def upload(page, button, source):
    with page.expect_file_chooser() as picker:
        page.click(button)
    picker.value.set_files(source)


def layout(page):
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not page.evaluate("""() => [...document.querySelectorAll('button,input:not([hidden]),label,dd')]
        .filter(n => n.scrollWidth > n.clientWidth+2 || n.getBoundingClientRect().right > innerWidth+1)
        .map(n => n.id || n.textContent)""")


def capture(page, width, name):
    if len(sys.argv) > 1:
        page.mouse.move(0, 0)
        page.screenshot(path=Path(sys.argv[1])/f"{name}-{width}-after.png", full_page=True)


def exercise(page, width, root):
    loc = page.locator
    touch = width < 800

    def click(selector):
        loc(selector).tap() if touch else loc(selector).click()

    def slide(selector, value):
        loc(selector).evaluate("""(e, n) => {
            e.value = n
            e.dispatchEvent(new Event("input",{bubbles:true}))
        }""", value)

    page.goto(URL)
    expect(loc("main")).to_be_visible()
    expect(loc("#queued")).to_have_text("8192")
    layout(page)
    capture(page, width, "mix")
    click("#play")
    expect(loc("#transport")).to_have_text("Playing")
    expect(loc("#starts")).to_have_text("1")
    click("#play")
    expect(loc("#transport")).to_have_text("Paused")
    tick = loc("#tick").inner_text()
    page.wait_for_timeout(100)
    expect(loc("#tick")).to_have_text(tick)
    assert loc("#underruns").inner_text() == "0"
    click("#rewind")
    expect(loc("#tick")).to_have_text("0")
    loc("#position").press("ArrowRight")
    expect(loc("#tick")).to_have_text("1")
    slide("#position", 48000)
    expect(loc("#tick")).to_have_text("60")
    click("#branch")
    expect(loc("#branch")).to_have_text("Discard trial")
    click("#silent")
    click("#play")
    expect(loc("#transport")).to_have_text("Trial · Silent")
    expect(loc("#muted")).not_to_have_text("0")
    click("#play")
    expect(loc("#starts")).to_have_text("0")
    click("#branch")
    expect(loc("#transport")).to_have_text("Paused")
    after = loc("#tick").inner_text()
    assert 60 < int(after) < 135
    click("#silent")
    click("#play")
    expect(loc("#tick")).not_to_have_text(after)
    click("#play")
    expect(loc("#starts")).to_have_text("0")
    click("#rewind")
    slide("#x", 60)
    slide("#y", 128)
    expect(loc("#boat")).to_have_attribute("transform", "translate(492 271.04)")
    click("#centre")
    expect(loc("#boat")).to_have_attribute("transform", "translate(330 216)")
    loc("#musicVolume").press("ArrowLeft")
    slide("#effectsFilter", 40)
    slide("#fade", 540)
    slide("#duck", 88)
    click("#voiceMute")
    expect(loc("#voiceMute")).to_have_text("Unmute")
    layout(page)
    click("#save")
    expect(loc("#notice")).to_contain_text("Mix saved")
    with page.expect_download() as download:
        click("#download")
    saved = Path(download.value.path()).read_bytes()
    data = json.loads(saved)
    assert data["music"]["level"] == 75 and data["voice"]["mute"] is True
    assert data["effects"]["low_pass"] == 40 and data["duck"] == 88
    page.reload()
    expect(loc("#musicVolume")).to_have_value("75")
    expect(loc("#effectsFilter")).to_have_value("40")
    expect(loc("#voiceMute")).to_have_attribute("aria-pressed", "true")
    click("#reset")
    expect(loc("#musicVolume")).to_have_value("76")
    upload(page, "#open", dict(name="ferry.json", mimeType="application/json", buffer=saved))
    expect(loc("#notice")).to_contain_text("Mix opened")
    expect(loc("#musicVolume")).to_have_value("75")
    upload(page, "#open", dict(name="bad.json", mimeType="application/json", buffer=saved[:-3]))
    expect(loc("#notice")).to_contain_text("Invalid mix")
    expect(loc("#musicVolume")).to_have_value("75")
    upload(page, "#musicFile", root/"bells.wav")
    expect(loc("#musicName")).to_have_text("bells.wav")
    slide("#position", 96000)
    expect(loc("#queued")).to_have_text("8192")
    loc("#position").evaluate("""e => {
        for (const tick of [4, 6, 14]) {
            e.value = tick*800
            e.dispatchEvent(new Event("input"))
        }
    }""")
    expect(loc("#tick")).to_have_text("14")
    expect(loc("#queued")).to_have_text("8192")
    upload(page, "#voiceFile", root/"gull.wav")
    expect(loc("#voiceName")).to_have_text("gull.wav")
    upload(page, "#voiceFile", root/"bad.wav")
    expect(loc("#notice")).to_contain_text("PCM WAV")
    expect(loc("#voiceName")).to_have_text("gull.wav")
    click("#voiceMute")
    click("#play")
    expect(loc("#transport")).to_have_text("Playing")
    expect(loc("#starts")).to_have_text("1")
    if width == 1440:
        page.evaluate("window.outputDevice.close()")
        expect(loc("#silent")).to_be_checked()
        expect(loc("#transport")).to_have_text("Silent")
        expect(loc("#muted")).not_to_have_text("0")
        click("#silent")
        expect(loc("#transport")).to_have_text("Playing")
        assert page.evaluate("window.outputDevice.state") == "running"
    click("#play")
    expect(loc("#transport")).to_have_text("Paused")
    assert page.evaluate("window.readLengths.length > 2 && Math.max(...window.readLengths) <= 16384")
    click("#demo")
    expect(loc("#voiceName")).to_contain_text("Harbour radio")
    expect(loc("#tick")).to_have_text("0")
    layout(page)
    loc("#files").scroll_into_view_if_needed()
    expect(loc("#files")).to_be_in_viewport()
    expect(loc("#musicVolume")).to_have_value("75")
    if width == 390:
        loc("#buses").scroll_into_view_if_needed()
        slide("#x", -52)
        slide("#position", 12000)
        click("#branch")
        capture(page,width,"trial")


def unavailable(page):
    page.add_init_script("""(() => {
        Object.defineProperty(window, "localStorage", {get() { throw new Error("storage off") }})
        window.AudioContext = class {constructor() { throw new Error("no device") }}
    })()""")
    page.goto(URL)
    expect(page.locator("#storageInfo")).to_contain_text("storage unavailable")
    page.click("#play")
    expect(page.locator("#transport")).to_have_text("Silent")
    expect(page.locator("#tick")).not_to_have_text("0")
    page.click("#play")
    page.click("#save")
    expect(page.locator("#notice")).to_contain_text("Download")
    page.click("#rewind")
    page.locator("#position").press("End")
    expect(page.locator("#tick")).to_have_text("960")
    page.click("#play")
    expect(page.locator("#transport")).to_have_text("Silent")
    assert int(page.locator("#tick").inner_text()) < 960


with tempfile.TemporaryDirectory() as directory, sync_playwright() as driver:
    root = Path(directory)
    wav(root/"bells.wav", 2, 750000)
    wav(root/"gull.wav", 1, 4000)
    (root/"bad.wav").write_bytes(b"RIFF"*20)
    chrome = driver.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
    print("Offline Chrome", chrome.version)
    for width, height in [(1440, 960), (390, 844), (320, 568), (568, 320), (820, 800), (1024, 768), (700, 900)]:
        context = chrome.new_context(viewport=dict(width=width,height=height), offline=True,
                                     has_touch=width < 800, is_mobile=width < 800)
        errors = []
        page = context.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
        page.on("console", lambda m: errors.append(m.text) if m.type in ("warning", "error") else None)
        page.add_init_script("""(() => {
            window.AudioContext = class extends AudioContext {
                constructor(...args) { super(...args); window.outputDevice = this }
            }
            window.readLengths = []
            const read = Blob.prototype.slice
            Blob.prototype.slice = function(...args) {
                const chunk = read.apply(this,args)
                if (this.name === "bells.wav") readLengths.push(chunk.size)
                return chunk
            }
        })()""")
        if width == 700:
            unavailable(page)
        else:
            exercise(page,width,root)
        page.goto("about:blank")
        assert not errors, errors
        context.close()
        print(width,height,"passed")
    chrome.close()
