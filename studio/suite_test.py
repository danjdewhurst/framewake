"""Check offline suite reports in installed Chrome. Only synthetic games are used."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from playwright.sync_api import expect, sync_playwright


def compare_suite(page, root, report):
    # Use the actual module in the shipped HTML. Exercise the public buffer
    # protocol directly, independently of the Node wrapper and native CLI.
    entries = [(p.name, p.read_text()) for p in sorted((root/"cases").glob("*.fwcase"))]
    actual = page.evaluate("""async entries => {
        const wasm = Uint8Array.fromBase64(document.querySelector("#projectWasm").textContent)
        const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
        api.__wasm_call_ctors()
        const limit = 4194304, ptr = api.blood_alloc(limit, 16), encoder = new TextEncoder()
        const id = api.project_suite_new()
        for (const [name, text] of entries) {
            const bytes = encoder.encode(name + text)
            new Uint8Array(api.memory.buffer, ptr, bytes.length).set(bytes)
            if (!api.project_suite_add(id, encoder.encode(name).length, 1, ptr, bytes.length))
                throw new Error("Suite rejected a case")
        }
        const n = api.project_suite_report(id, ptr, limit)
        const text = new TextDecoder().decode(new Uint8Array(api.memory.buffer, ptr, n))
        if (!api.project_suite_close(id)) throw new Error("Cannot close the suite")
        return JSON.parse(text)
    }""", entries)
    assert actual == report


def check_layout(page):
    overflow = page.locator("#projectDesk").evaluate("""desk => [
        desk, ...desk.querySelectorAll("div, section, nav, header, p, button, table")
    ].filter(n => n.clientWidth && n.scrollWidth > n.clientWidth + 2).map(n => [n.id, n.className])""")
    assert not overflow, overflow
    expect(page.locator("#deskMismatch")).to_be_visible()


def open_file(page, control, file, touch):
    with page.expect_file_chooser() as chooser:
        page.tap(control) if touch else page.click(control)
    chooser.value.set_files(file)


def verify(page, root, wake, report, captures, width, touch):
    find = page.locator
    at = find("#deskAt")
    if width == 1440:
        compare_suite(page, root, report)
    if touch:
        page.tap("#projectMenu")
        page.tap("#menuProjects")
        open_file(page, "#deskOpen", root/"report/report.json", True)
    else:
        report_file = "report/report.json" if width == 1440 else "formatted.json"
        open_file(page, "#open", root/report_file, False)
    expect(find("#deskGames")).to_have_value("file1")
    expect(at).to_have_value("71")
    expect(find("#deskMismatch")).to_contain_text("Position X")
    expect(find("#deskMismatch")).to_contain_text("at boundary 72")
    expect(find("#deskMismatch")).to_contain_text("Expected 168 px")
    expect(find("#deskMismatch")).to_contain_text("Observed 164 px")
    expect(find("#deskCounts")).to_have_text("1 passed · 3 failed · 1 missing")
    check_layout(page)
    if touch:
        find("#deskCase").select_option(label="missed-jump.fwcase")
        expect(at).to_have_value("29")
        expect(find("#deskMismatch")).to_contain_text("Expected Jump (Courier)")
        expect(find("#deskMismatch")).to_contain_text("Observed no events")
        expect(find("#deskMismatch")).to_contain_text("Missing evidence from boundary 40")
        check_layout(page)
    item = report["cases"][int(touch)]
    tick = item["first"]["tick"]
    expect(find("#deskScrub")).to_be_focused()
    expect(find("#deskFrame")).to_be_in_viewport(ratio=0.95)
    page.keyboard.press("ArrowRight")
    expect(at).to_have_value(str(tick+1))
    page.keyboard.press("ArrowLeft")
    expect(at).to_have_value(str(tick))
    if captures and width in (1440, 390):
        name = "crossing-phone" if touch else "mote-desktop"
        page.screenshot(path=captures/f"suite-{name}-after.png")

    def activate(selector):
        if touch:
            page.tap(selector)
        else:
            find(selector).focus()
            page.keyboard.press("Enter")

    activate("#deskFailedResult")
    expect(at).to_have_value(str(tick+1))
    page.keyboard.press("Home")
    expect(at).to_have_value("0")
    activate("#deskFailedTick")
    expect(at).to_have_value(str(tick))
    if touch and find("#deskJump").is_visible():
        page.tap('#deskJump [aria-controls="deskCompare"]')
    activate("#deskExplain")
    expect(find("#deskExplanation")).to_be_visible()
    check_layout(page)
    with page.expect_download() as download:
        activate("#deskExport")
    exported = json.loads(download.value.path().read_bytes())["data"]["original"]
    file = root/(item["name"]+".fwrn")
    native = json.loads(subprocess.check_output(
        [wake, "studio", "explain", file, str(tick)], env={}, cwd=root, timeout=10))["data"]
    assert exported["explanation"] == native["explanation"]
    for key in ["rows", "events", "input", "end", "inputs", "status"]:
        assert exported["state"][key] == native["state"][key], key
    with page.expect_download() as download:
        activate("#deskDownloadOriginal")
    assert download.value.path().read_bytes() == file.read_bytes()

    # A rejected report must preserve the open project, pending input and
    # undo path. Switching between failures should resume the first session.
    activate("#deskButtons button:first-child")
    expect(find("#deskPending")).to_contain_text("Staged")
    saved = find("#deskGames").input_value()
    for path, message in [(root/"bad.json", "could not reproduce"),
                          (root/"incomplete.json", "version 1 Framewake suite report"),
                          (root/"missing/report.json", "Missing evidence"),
                          (root/"pass/report.json", "All cases passed")]:
        open_file(page, "#deskOpen", path, touch)
        expect(find("#deskNotice")).to_contain_text(message)
        expect(find("#deskGames")).to_have_value(saved)
        expect(find("#deskPending")).to_contain_text("Staged")
    find("#deskCase").select_option(label="pier.fwcase")
    expect(at).to_have_value("27")
    find("#deskCase").select_option(label=item["name"])
    expect(find("#deskGames")).to_have_value(saved)
    expect(find("#deskPending")).to_contain_text("Staged")
    activate("#deskApplyInput")
    expect(find("#deskUndo")).to_be_enabled()
    activate("#deskFailedTick")
    expect(find("#deskOriginal")).to_have_attribute("aria-pressed", "true")
    expect(at).to_have_value(str(tick))
    activate("#deskDiscard")
    expect(find("#deskPending")).to_contain_text("Staged")
    open_file(page, "#deskOpen", root/"report"/item["artifact"], touch)
    expect(find("#deskCase")).to_be_disabled()
    expect(at).to_have_value(str(tick))
    find("#deskGames").select_option("1")
    expect(find("#deskFailure")).to_be_hidden()
    expect(at).to_have_value("18")
    if width == 1440:
        open_file(page, "#deskOpen", root/"many/report.json", touch)
        expect(find("#deskCounts")).to_have_text("0 passed · 128 failed · 0 missing")
        expect(find("#deskCase option")).to_have_count(128)
        expect(at).to_have_value("1023")
        find("#deskCase").select_option("127")
        expect(find("#deskCase")).to_have_value("127")
        expect(at).to_have_value("1023")
        activate("#deskFailedResult")
        expect(at).to_have_value("1024")
        check_layout(page)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wake", type=Path, default=Path("target/wake"))
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    wake = args.wake.resolve()
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        root = Path(tmp)/"fixtures"
        subprocess.run(["node", "tools/suite_test.mjs", wake, root], check=True, timeout=90)
        report = json.loads((root/"report/report.json").read_bytes())
        (root/"formatted.json").write_text(json.dumps(report, indent=2, sort_keys=True))
        bad = json.loads((root/"report/report.json").read_bytes())
        # Internally consistent, but the observed X disagrees with this build.
        bad["cases"][0]["first"]["difference"]["Field"]["actual"]["I32"]["0"] += 1
        (root/"bad.json").write_text(json.dumps(bad))
        incomplete = json.loads((root/"pass/report.json").read_bytes())
        incomplete["cases"][0]["fields"].update(same=0, unknown=1)
        (root/"incomplete.json").write_text(json.dumps(incomplete))
        browser = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        print("Offline Chrome", browser.version, flush=True)
        for width, height, touch in [(1440, 900, False), (390, 844, True), (320, 568, True), (568, 320, True),
                                     (768, 1024, True), (1024, 768, False)]:
            page = browser.new_page(viewport={"width": width, "height": height},
                                    is_mobile=touch, has_touch=touch, offline=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
            page.set_default_timeout(4000)
            page.goto(Path("target/framewake.html").resolve().as_uri())
            try:
                verify(page, root, wake, report, args.captures, width, touch)
                assert not errors, errors
                print(width, height, "touch" if touch else "keyboard", "passed", flush=True)
            finally:
                page.close()
        browser.close()


if __name__ == "__main__":
    main()
