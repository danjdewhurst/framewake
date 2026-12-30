"""Check a generated browser offline. Optional second argument is a new capture folder."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright


TOOL = Path(sys.argv[1]).resolve()
ROOT = Path(__file__).resolve().parents[1]
CAPTURES = Path(sys.argv[2]) if len(sys.argv) == 3 else None


def tool(*args):
    subprocess.run([TOOL, *args], cwd=ROOT, check=True, timeout=10, capture_output=True,
                   env={**os.environ, "PATH": "", "BLOOD_OFFLINE": "1"})


def capture(page, name):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if CAPTURES:
        page.screenshot(path=CAPTURES / f"after-{name}.png", full_page=True)


def download(page, selector, expected):
    with page.expect_download() as info:
        page.locator(selector).click()
    assert info.value.suggested_filename == expected.name
    assert info.value.path().read_bytes() == expected.read_bytes()


def browse(page, project, game):
    tool("init", game, "701" if game == "tidewatch" else "903", project)
    tool("sync", project)
    # Use a separate page to prove that downloads belong to the previewed
    # snapshot even when the author changes the active pack while it is open.
    saved = (project / "current").resolve()
    source = project / "sources"
    path = project / "snapshot.html"
    path.write_bytes((saved / "index.html").read_bytes())
    page.set_viewport_size({"width": 1140, "height": 762})
    page.goto(path.as_uri())
    expect(page).to_have_title("Framewake · Asset browser")
    expect(page.locator("#game")).to_have_text(game)
    expect(page.locator("#path")).to_have_text("sheet.png")
    expect(page.locator("#format")).to_contain_text("RGBA8")
    assert page.locator("#image").evaluate("img => img.naturalWidth") == (96 if game == "tidewatch" else 240)
    capture(page, game)
    page.locator("#native").click()
    expect(page.locator("#native")).to_have_attribute("aria-pressed", "true")
    assert page.locator("#image").evaluate("img => img.width === img.naturalWidth && img.height === img.naturalHeight")
    page.locator("#native").click()
    download(page, "#save", source / "sheet.png")
    page.get_by_role("button", name="Audio").click()
    clip = "paddle.wav" if game == "tidewatch" else "jump.wav"
    expect(page.locator("#path")).to_have_text(clip)
    expect(page.locator("#used")).to_contain_text(" · " + Path(clip).stem)
    download(page, "#save", source / clip)
    page.locator("#seek").press("End")
    expect(page.locator("#seek")).to_have_value("1000")
    assert page.locator("audio").evaluate("a => a.currentTime > 0")
    page.locator("#seek").press("Home")
    expect(page.locator("#seek")).to_have_value("0")
    page.evaluate("""() => {
        const a = document.querySelector('audio')
        a.onplaying = () => a.dataset.played = 'yes'
        a.addEventListener('ended', () => a.dataset.finished = 'yes')
    }""")
    page.locator("#play").click()
    expect(page.locator("audio")).to_have_attribute("data-played", "yes")
    expect(page.locator("audio")).to_have_attribute("data-finished", "yes")
    expect(page.locator("#play")).to_have_text("Play")
    page.locator("audio").evaluate("a => a.playbackRate = .25")
    page.locator("#play").click()
    expect(page.locator("#play")).to_have_text("Pause")
    page.locator("#play").click()
    expect(page.locator("#play")).to_have_text("Play")
    assert page.locator("audio").evaluate("a => a.paused && !a.ended")
    page.locator("#query").fill("no such file")
    expect(page.locator("#empty")).to_be_visible()
    expect(page.locator("article")).to_be_hidden()
    page.locator("#query").fill("CAPTURE" if game == "tidewatch" else "delivery")
    expect(page.locator("#count")).to_have_text("1 of 7" if game == "tidewatch" else "1 of 6")
    page.locator("#query").fill("")
    page.get_by_role("button", name="All", exact=True).click()
    capture(page, game + "-sound")
    for width in (768, 390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        page.locator("#files button").last.click()
        assert page.locator("#files").evaluate("x => x.scrollTop > 0") or width == 768
        page.locator("#files button").nth(3).click()
        page.locator("#attribution").scroll_into_view_if_needed()
        capture(page, f"{game}-{width}")
    page.locator("#open").click()
    expect(page.locator("dialog")).to_be_visible()
    expect(page.locator("#credits")).to_contain_text("MIT License")
    download(page, "#text", saved / "NOTICES.txt")
    page.keyboard.press("Escape")
    expect(page.locator("#open")).to_be_focused()
    page.locator("#open").click()
    page.get_by_role("button", name="Close").click()
    expect(page.locator("dialog")).to_be_hidden()
    tool("set", project, "2", "40")
    tool("sync", project)
    download(page, "#pack", saved / ("windpost.wpap" if game == "windpost" else "tidewatch.twap"))


def large_ids(page, project):
    spec = project / "project.json"
    data = json.loads(spec.read_bytes())
    key = (1 << 64) - 1
    data["project"] = key
    data["files"][0]["id"] = key
    data["packs"][0]["inputs"][0] = key
    text = 'A < B & </script><script>window.injected=1</script>'
    data["files"][0]["attribution"] = text
    data["packs"].append({"name": "Second pack", "inputs": data["packs"][0]["inputs"]})
    spec.write_text(json.dumps(data))
    tool("sync", project)
    active = project / "current"
    page.goto((active / "index.html").as_uri())
    expect(page.locator("#id")).to_have_text(str(key))
    expect(page.locator("#project")).to_have_text(str(key))
    expect(page.locator("#attribution")).to_have_text(text)
    expect(page.locator("#used")).to_contain_text("Second pack.wpap")
    expect(page.locator("#revision")).to_have_text(str(json.loads((active / "index.json").read_bytes())["entries"][0]["key"]["revision"]))
    assert not page.evaluate("window.injected")
    page.locator("#packs").select_option("Second pack.wpap")
    download(page, "#pack", active / "Second pack.wpap")
    page.locator("#query").fill("second pack")
    page.get_by_role("button", name="Images").click()
    expect(page.locator("#count")).to_have_text("1 of 6")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    old_revision = page.locator("#revision").inner_text()
    tool("set", project, str(key), "35")
    tool("sync", project)
    expect(page.locator("#percent")).to_have_text("100%")
    page.reload()
    expect(page.locator("#percent")).to_have_text("35%")
    expect(page.locator("#revision")).not_to_have_text(old_revision)
    expect(page.locator("#id")).to_have_text(str(key))
    new_revision = page.locator("#revision").inner_text()
    path = "a" * 78 + "/" + "b" * 80 + "/" + "c" * 76 + ".png"
    target = project / "sources" / path
    target.parent.mkdir(parents=True)
    (project / "sources" / "sheet.png").rename(target)
    tool("relink", project, str(key), path)
    tool("sync", project)
    page.reload()
    expect(page.locator("#path")).to_have_text(path)
    expect(page.locator("#revision")).to_have_text(new_revision)
    assert page.locator("#save").evaluate("a => a.clientWidth >= a.scrollWidth")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


with tempfile.TemporaryDirectory(prefix="asset-browser-") as work, sync_playwright() as p:
    if CAPTURES:
        CAPTURES.mkdir()
    browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
    page = browser.new_page(offline=True, accept_downloads=True)
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type in ("warning", "error") else None)
    page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("https:", "http:")) else None)
    for name in ("tidewatch", "windpost"):
        browse(page, Path(work) / name, name)
    large_ids(page, Path(work) / "windpost")
    assert not errors, errors
    print(f"Offline Chrome {browser.version} passed preview, playback, search, notices and downloads.")
    browser.close()
