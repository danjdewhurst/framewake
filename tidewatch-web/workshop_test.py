"""Run with the release game, Logbook and local Chrome. All inputs are synthetic."""

import base64
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from play_test import check_turn_map, export, native


def download(page, button, target):
    with page.expect_download() as result:
        page.locator("#" + button).click()
    result.value.save_as(target)
    return target.read_bytes()


def choose(page, button, path, valid=True):
    with page.expect_file_chooser() as chooser:
        page.locator("#" + button).click()
    chooser.value.set_files(path)
    expect(page.locator("#savePack")).to_be_enabled()
    if valid:
        expect(page.locator("#notice")).not_to_have_class("error")
    else:
        expect(page.locator("#notice")).to_have_class("error")


def workshop(page):
    page.locator("#log").click()
    page.locator("#art").click()
    expect(page.locator("#workshop")).to_be_visible()


def leave(page):
    page.locator("#closeArt").click()
    expect(page.locator("#view")).to_be_focused()


def check_edit(page, root):
    # Keep an original future and a different active voyage while editing.
    for key in ["ArrowUp", "ArrowUp", "ArrowRight", "z", "Space"]:
        page.keyboard.press(key)
    voyage = root / "active.json"
    assert json.loads(export(page, "save", voyage))["orders"] == "NN."
    workshop(page)
    expect(page.locator("#sceneLabel")).to_have_text("Gull Haven · Turn 03")
    pack = root / "original.twap"
    default = download(page, "savePack", pack)
    assert default == native("pack")
    assert download(page, "savePng", root / "default.png") == native("atlas", pack)
    expect(page.locator("#undoAsset")).to_be_disabled()
    expect(page.locator("#redoAsset")).to_be_disabled()
    page.evaluate("""() => {
        window.voices = []
        const start = AudioBufferSourceNode.prototype.start
        AudioBufferSourceNode.prototype.start = function(...args) {
            window.voices.push(this.buffer.length)
            document.body.dataset.played = window.voices.join(',')
            return start.apply(this, args)
        }
    }""")
    page.locator("#listen").click()
    expect(page.locator("body")).to_have_attribute("data-played", "14400")
    bell = root / "bell.wav"
    page.locator("#effect").select_option(index=1)
    assert download(page, "saveWav", bell) == native("effect", pack, 1)
    page.locator("#effect").select_option(index=0)
    choose(page, "openWav", bell)
    expect(page.locator("#duration")).to_contain_text("200.0 ms")
    page.locator("#listen").click()
    expect(page.locator("body")).to_have_attribute("data-played", "14400,9600")
    assert download(page, "saveWav", root / "replacement.wav") == bell.read_bytes()
    sound = root / "sound.twap"
    sound.write_bytes(native("set-effect", pack, 0, bell))
    assert download(page, "savePack", root / "sound-out.twap") == sound.read_bytes()

    # A synthetic atlas replaces every sprite, including the player.
    atlas = root / "tiles.png"
    raw = page.evaluate("""() => {
        const sheet = document.createElement('canvas')
        sheet.width = sheet.height = 96
        const pen = sheet.getContext('2d')
        pen.fillStyle = '#fac13e'
        for (let x=0; x<96; x+=24) for (let y=0; y<96; y+=24) pen.fillRect(x+4,y+4,16,16)
        return sheet.toDataURL('image/png').split(',')[1]
    }""")
    atlas.write_bytes(base64.b64decode(raw))
    edited = root / "edited.twap"
    edited.write_bytes(native("set-atlas", sound, atlas))
    before = page.locator("#sample").evaluate("canvas => canvas.toDataURL()")
    choose(page, "openPng", atlas)
    after = page.locator("#sample").evaluate("canvas => canvas.toDataURL()")
    assert after != before
    assert download(page, "savePack", root / "out.twap") == edited.read_bytes()
    assert download(page, "savePng", root / "edited.png") == native("atlas", edited)
    bad = root / "broken.twap"
    bad.write_bytes(default[:-1])
    large = root / "large.wav"
    large.write_bytes(bytes(1048577))
    page.locator("#undoAsset").click()
    for button, path in [("openPack", bad), ("openWav", atlas), ("openPng", bell), ("openWav", large)]:
        choose(page, button, path, False)
        assert download(page, "savePack", root / "out.twap") == sound.read_bytes()
        expect(page.locator("#redoAsset")).to_be_enabled()
    page.locator("#redoAsset").click()
    assert page.locator("#sample").evaluate("canvas => canvas.toDataURL()") == after
    page.locator("#resetAsset").click()
    assert download(page, "savePack", root / "out.twap") == default
    choose(page, "openPack", edited)
    assert page.locator("#sample").evaluate("canvas => canvas.toDataURL()") == after

    saved = root / "copy.html"
    download(page, "exportGame", saved)
    built = root / "built.html"
    subprocess.run(["blood", "run", "webexport.main", "--", "tidewatch", built, edited], timeout=180, check=True)
    assert saved.read_bytes() == built.read_bytes()
    leave(page)
    expect(page.locator("#sound")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#count")).to_have_text("03")
    assert export(page, "image", root / "snapshot.png") == native("frame", voyage, 3, edited)
    assert export(page, "save", root / "roundtrip.json") == voyage.read_bytes()
    page.locator("#log").click()
    page.locator("#swap").click()
    expect(page.locator("#count")).to_have_text("02")
    assert json.loads(export(page, "save", root / "unmodified.json"))["orders"] == "NNE"
    page.locator("#sound").click()
    expect(page.locator("#sound")).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("ArrowRight")
    expect(page.locator("body")).to_have_attribute("data-played", "14400,9600,9600")

    page.goto(saved.as_uri())
    expect(page.locator("#count")).to_have_text("00")
    workshop(page)
    assert download(page, "savePack", root / "reopened.twap") == edited.read_bytes()
    expect(page.locator("#undoAsset")).to_be_disabled()
    assert download(page, "exportGame", root / "copy2.html") == built.read_bytes()
    leave(page)
    page.keyboard.press("ArrowUp")
    expect(page.locator("#count")).to_have_text("01")
    assert export(page, "image", root / "one.png") == native("frame", voyage, 1, edited)
    page.locator("#log").click()
    page.locator("#inspectRun").click()
    check_turn_map(page, voyage, 1, [(3, 8), (2, 1)], edited)
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")


def check_audio_failure(page, root):
    page.locator("#sound").click()
    expect(page.locator("#sound")).to_have_attribute("aria-pressed", "true")
    workshop(page)
    page.evaluate("""() => {
        const create = AudioContext.prototype.createBuffer
        AudioContext.prototype.createBuffer = () => { throw Error("No buffers") }
        window.recover = () => { AudioContext.prototype.createBuffer = create }
        const start = AudioBufferSourceNode.prototype.start
        AudioBufferSourceNode.prototype.start = function(...args) {
            document.body.dataset.played = String(this.buffer.length)
            return start.apply(this, args)
        }
    }""")
    choose(page, "openWav", root / "bell.wav")
    expect(page.locator("#duration")).to_contain_text("200.0 ms")
    expect(page.locator("#undoAsset")).to_be_enabled()
    page.locator("#undoAsset").click()
    expect(page.locator("#duration")).to_contain_text("300.0 ms")
    page.locator("#redoAsset").click()
    expect(page.locator("#duration")).to_contain_text("200.0 ms")
    assert download(page, "savePack", root / "silent.twap") == (root / "sound.twap").read_bytes()
    page.locator("#listen").click()
    expect(page.locator("#notice")).to_contain_text("Sound is unavailable")
    leave(page)
    page.keyboard.press("ArrowUp")
    expect(page.locator("#count")).to_have_text("01")
    expect(page.locator("#sound")).to_have_attribute("aria-pressed", "false")
    assert page.locator("body").get_attribute("data-played") is None
    page.evaluate("recover()")
    workshop(page)
    page.locator("#listen").click()
    expect(page.locator("body")).to_have_attribute("data-played", "9600")


def check_pending_and_history(page, root):
    workshop(page)
    output = root / "pending.twap"
    default = native("pack")
    # Keep one file read pending. Closing the dialog must cancel the edit,
    # even if it completes after a second dialog is already open.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function() {
            File.prototype.arrayBuffer = read
            return new Promise(resolve => {
                window.finishRead = async () => resolve(await read.call(this))
            })
        }
    }""")
    with page.expect_file_chooser() as chooser:
        page.locator("#openPack").click()
    chooser.value.set_files(root / "edited.twap")
    expect(page.locator("#savePack")).to_be_disabled()
    page.keyboard.press("Escape")
    expect(page.locator("#view")).to_be_focused()
    workshop(page)
    page.evaluate("async () => { await finishRead(); await new Promise(requestAnimationFrame) }")
    assert download(page, "savePack", output) == default
    expect(page.locator("#undoAsset")).to_be_disabled()

    for _ in range(7):
        choose(page, "openPack", root / "edited.twap")
        page.locator("#resetAsset").click()
    for _ in range(12):
        page.locator("#undoAsset").click()
    expect(page.locator("#undoAsset")).to_be_disabled()
    expect(page.locator("#redoAsset")).to_be_enabled()
    assert download(page, "savePack", output) == default
    choose(page, "openPack", root / "sound.twap")
    expect(page.locator("#redoAsset")).to_be_disabled()
    assert download(page, "savePack", output) == (root / "sound.twap").read_bytes()


def main():
    errors = []
    with sync_playwright() as p, TemporaryDirectory() as folder:
        browser = p.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        root = Path(folder)
        def opened(width, height, touch):
            context = browser.new_context(viewport={"width": width, "height": height},
                                          offline=True, has_touch=touch, is_mobile=touch,
                                          reduced_motion="reduce")
            page = context.new_page()
            page.set_default_timeout(5000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda req: errors.append(req.url) if req.url.startswith("http") else None)
            page.goto(Path("target/tidewatch.html").resolve().as_uri())
            expect(page.locator("main")).to_be_visible()
            return page
        page = opened(1280, 768, False)
        check_edit(page, root)
        page.context.close()
        page = opened(900, 640, False)
        check_audio_failure(page, root)
        page.context.close()
        page = opened(900, 640, False)
        check_pending_and_history(page, root)
        page.context.close()
        print("Edited sprites, playback, history, branch retention and standalone exports passed.")
        for width, height in [(280, 210), (320, 568), (390, 844), (568, 320), (640, 360),
                              (641, 500), (844, 390), (1024, 768)]:
            page = opened(width, height, True)
            page.locator("#log").tap()
            page.locator("#art").tap()
            panel = page.locator("#workshop")
            assert panel.evaluate("el => el.scrollWidth <= el.clientWidth"), (width, height)
            for key in ["openPng", "effect", "openWav", "exportGame", "resetAsset"]:
                assert page.locator("#" + key).evaluate("""el => {
                    el.scrollIntoView({block:'center'})
                    const r=el.getBoundingClientRect()
                    return el.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2))
                }"""), (width, height, key)
            page.locator("#closeArt").tap()
            page.locator("[data-order=N]").tap()
            expect(page.locator("#count")).to_have_text("01")
            page.context.close()
        assert not errors, errors
        print("Offline touch and scrolling passed in Chrome", browser.version)
        browser.close()


if __name__ == "__main__":
    main()
