"""Test the self-contained Motion inspector against the native FWMR tool."""

from pathlib import Path
from struct import pack_into, unpack_from
from subprocess import run
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def examples(root, native):
    def generate(*args):
        run([native, *args], cwd=root, check=True, timeout=10, capture_output=True)
        return (root / args[-1]).read_bytes()

    fall = generate("--record", "fall.fwmr")
    trial = generate("--retry", "fall.fwmr", "grace", "1", "retry.fwmr")
    buffered = generate("--retry", "fall.fwmr", "buffer", "4294967295", "buffer.fwmr")
    size, ticks = unpack_from("<II", fall, 8)
    poses = 52 + size + ticks
    spawn = bytearray(fall[:52 + size] + fall[poses:poses + 25])
    pack_into("<I", spawn, 12, 0)
    bad = bytearray(fall)
    bad[poses + 12 * 25 + 24] ^= 4
    return fall, trial, buffered, bytes(spawn), bytes(bad)


def load(page, button, data, name="input.fwmr"):
    with page.expect_file_chooser() as event:
        page.locator("#" + button).click()
    event.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})


def check_saved(page, side, data, touch=False):
    with page.expect_download() as event:
        button = page.get_by_role("button", name=f"Save {side} as an FWMR recording")
        if touch:
            button.tap()
        else:
            button.press("Enter")
    download = event.value
    assert download.suggested_filename == f"motion-{side}.fwmr"
    assert download.path().read_bytes() == data


def check_width(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator("#view").evaluate(
        "c => c.getBoundingClientRect().right <= innerWidth && c.clientWidth > 0"
    )


def inspect(page, files):
    fall, trial, buffered, spawn, bad = files
    loc = page.locator
    expect(loc("#now")).to_have_text("12")
    expect(loc("#result")).to_have_text("Grace changes at boundary 12")
    expect(loc("#detail")).to_contain_text("9 of 21 shared poses differ")
    expect(loc("#decision tr.changed th")).to_have_text(["Support", "Jump", "Requested", "Resolved"])
    expect(loc("#cause")).to_contain_text("Grace lets")
    expect(loc("#pose tr.changed th")).to_have_text(["Grace left"])
    check_saved(page, "B", trial)
    loc("#a").press("Enter")
    expect(loc("#cause")).to_contain_text("no support")
    check_saved(page, "A", fall)
    loc("#different").click()
    expect(loc("#now")).to_have_text("13")
    expect(loc("#pose tr").first.locator("td")).to_have_text(["(34, 13)", "(34, 8)"])
    loc("#prev").click()
    loc("#next").click()
    loc("#first").click()
    expect(loc("#now")).to_have_text("12")
    loc("#cursor").press("End")
    expect(loc("#decision tr")).to_have_count(0)
    expect(loc("#next")).to_be_disabled()
    loc("#play").click()
    expect(loc("#play")).to_have_attribute("aria-label", "Pause")
    loc("#play").click()
    expect(loc("#play")).to_have_attribute("aria-label", "Play")
    loc("#jump").click()
    expect(loc("#now")).to_have_text("12")
    loc("#cursor").press("ArrowRight")
    loc("#discard").click()
    expect(loc("#now")).to_have_text("13")
    expect(loc("#b")).to_be_hidden()
    expect(loc("#tickTitle")).to_have_attribute("colspan", "2")
    expect(loc("#a")).to_be_focused()

    for invalid in ["", "-1", "1e2", "1.5", "4294967296", "10000000000"]:
        loc("#ticks").fill(invalid)
        loc("#ticks").press("Enter")
        expect(loc("#invalid")).to_be_visible()
        expect(loc("#b")).to_be_hidden()
    loc("#rule").select_option("buffer")
    loc("#ticks").fill("4294967295")
    loc("#ticks").press("Enter")
    expect(loc("#b")).to_be_visible()
    expect(loc("#ticks")).to_be_focused()
    loc("#jump").click()
    expect(loc("#cause")).to_contain_text("buffered")
    check_saved(page, "B", buffered)
    loc("#rule").select_option("grace")
    loc("#retry").click()
    expect(loc("#filename")).to_have_text("grace-1.fwmr")
    check_saved(page, "B", trial)

    for button, data, message in [
        ("open", bad, "boundary 12 in wall"),
        ("compare", bad, "boundary 12 in wall"),
        ("open", fall[:-1], "Invalid movement"),
        ("open", b"", "up to"),
        ("compare", bytes(1_132_722), "up to"),
    ]:
        load(page, button, data)
        expect(loc("#error")).to_contain_text(message)
        expect(loc("#progress")).to_be_hidden()
        expect(loc("#now")).to_have_text("12")
        expect(loc("#filename")).to_have_text("grace-1.fwmr")
    check_saved(page, "B", trial)

    # Make the file read finish after cancellation and after a replacement.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer
        File.prototype.arrayBuffer = function () {
            if (this.name !== "late.fwmr") return read.call(this)
            return new Promise(resolve => { window.finish = async () => resolve(await read.call(this)) })
        }
    }""")
    for button in ["cancel", "demo"]:
        load(page, "open", spawn, "late.fwmr")
        expect(loc("#progress")).to_be_visible()
        expect(loc("main")).to_have_attribute("inert", "")
        loc("#" + button).click()
        expect(loc("#progress")).to_be_hidden()
        page.evaluate("async () => { await window.finish(); await new Promise(requestAnimationFrame) }")
        expect(loc("#now")).to_have_text("12")
        expect(loc("#filename")).to_have_text("grace-1.fwmr")
        expect(loc("#error")).to_be_hidden()

    load(page, "open", spawn, "spawn.fwmr")
    expect(loc("#filename")).to_have_text("spawn.fwmr")
    expect(loc("#result")).to_have_text("Spawn pose verified")
    for control in ["cursor", "play", "prev", "next", "jump"]:
        expect(loc("#" + control)).to_be_disabled()
    load(page, "compare", fall)
    expect(loc("#detail")).to_contain_text("B has 20 unpaired poses")
    expect(loc("#first")).to_be_disabled()
    loc("#a").click()
    loc("#next").click()
    expect(loc("#b")).to_have_attribute("aria-pressed", "true")
    expect(loc("#sceneNote")).to_contain_text("A ended at boundary 0")
    expect(loc("#pose tr").first.locator("td").first).to_have_text("—")
    loc("#discard").click()
    expect(loc("#now")).to_have_text("0")
    load(page, "open", fall, "long-" + "x" * 170 + ".fwmr")
    expect(loc("#end")).to_have_text("20")
    load(page, "compare", spawn)
    expect(loc("#detail")).to_contain_text("A has 20 unpaired poses")
    loc("#cursor").press("End")
    expect(loc("#sceneNote")).to_contain_text("B ended at boundary 0")
    loc("summary").click()
    expect(loc("#settings")).to_be_visible()
    for font in ["16px", "32px"]:
        page.evaluate("(size) => document.documentElement.style.fontSize = size", font)
        for width in [320, 350, 411, 581, 741, 960, 961, 1024, 1211, 1440]:
            page.set_viewport_size({"width": width, "height": 720})
            check_width(page)


def touch_controls(page, files):
    loc = page.locator
    for w, h in [(320, 568), (568, 320), (390, 844), (844, 390)]:
        page.set_viewport_size({"width": w, "height": h})
        check_width(page)
        loc("#first").tap()
        loc("#next").tap()
        expect(loc("#now")).to_have_text("13")
        loc("#discard").tap()
        expect(loc("#b")).to_be_hidden()
        loc("#retry").tap()
        expect(loc("#now")).to_have_text("12")
        expect(loc("#b")).to_have_attribute("aria-pressed", "true")
        loc("#a").tap()
        loc("#jump").tap()
        expect(loc("#cause")).to_contain_text("no support")
        check_width(page)
    check_saved(page, "A", files[0], touch=True)


def from_lab(page, source, lab):
    page.goto(lab)
    loc = page.locator
    loc('[data-press="11"]').click()
    loc("#rules").click()
    loc("#buffer").click()
    loc("#inspect").click()
    recordings = []
    for side in ["A", "B"]:
        with page.expect_download() as event:
            loc("#save" + side).click()
        recordings.append(event.value.path().read_bytes())
    page.goto(source)
    expect(loc("main")).to_be_visible()
    load(page, "open", recordings[0], "ledge.fwmr")
    expect(loc("#filename")).to_have_text("ledge.fwmr")
    load(page, "compare", recordings[1], "trial.fwmr")
    expect(loc("#result")).to_have_text("Buffered press changes at boundary 12")
    expect(loc("#cause")).to_contain_text("buffered press launches")
    loc("#rule").select_option("buffer")
    loc("#retry").click()
    expect(loc("#filename")).to_have_text("buffer-1.fwmr")
    check_saved(page, "B", recordings[1])
    loc("#a").click()
    check_saved(page, "A", recordings[0])


def main():
    source = Path(sys.argv[1]).resolve().as_uri()
    native = Path(sys.argv[2]).resolve()
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        files = examples(Path(tmp), native)
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        for mobile, check in [(False, inspect), (True, touch_controls)]:
            errors = []
            page = browser.new_page(offline=True, has_touch=mobile, is_mobile=mobile)
            page.set_default_timeout(6000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
            page.goto(source)
            expect(page.locator("main")).to_be_visible()
            check(page, files)
            if not mobile and len(sys.argv) > 3:
                from_lab(page, source, Path(sys.argv[3]).resolve().as_uri())
            assert not errors, errors
            page.context.close()
        browser.close()
    print("Motion passed offline keyboard, touch, failure recovery and native recording checks.")


if __name__ == "__main__":
    main()
