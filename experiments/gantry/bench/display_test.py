"""Exercise the offline page and its real animation clock on software WebGL."""
import json
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

from display_report import summarize


def exercise(page, folder):
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: requests.append(req.url) if req.url.startswith("http") else None)
    page.set_default_timeout(15000)
    page.goto((folder / "display.html").as_uri())
    page.wait_for_selector("#probe[data-state=ready]")
    button = page.locator("#run")
    link = page.locator("#saveReport")

    def start():
        button.click()
        page.wait_for_function("Number(document.getElementById('frameCount').textContent) > 2")

    def stopped(reason):
        page.wait_for_selector("#probe[data-state=error]")
        assert reason in page.locator("#status").text_content()
        assert link.is_hidden() and not link.get_attribute("href")

    start()
    button.click()
    stopped("cancelled")
    start()
    page.set_viewport_size({"width": 852, "height": 648})
    stopped("changed size")
    # A move to a second monitor can preserve both CSS dimensions.
    start()
    css = page.locator("#surface").bounding_box()
    page.evaluate("""() => {
        Object.defineProperty(window, 'devicePixelRatio', {value:2, configurable:true})
    }""")
    stopped("pixel density")
    assert page.locator("#surface").bounding_box() == css
    page.reload()
    page.wait_for_selector("#probe[data-state=ready]")
    start()
    page.wait_for_selector("#probe:not([data-state=running])", timeout=105000)
    assert page.locator("#probe").get_attribute("data-state") == "complete", page.locator("#status").inner_text()
    assert page.locator("#verified").text_content() == "1286 / 1286"
    with page.expect_download() as download:
        link.click()
    dest = folder / "web.json"
    download.value.save_as(dest)
    report = json.loads(dest.read_text())
    assert report["host"] == "web" and report["width"] == 852
    assert int(page.locator("#frameCount").text_content()) == len(report["frames"])
    assert all(f[4] is None for f in report["frames"][60:]) == (page.locator("#gpuCost").inner_text() == "Unknown")
    summarize(report)
    start()
    button.click()
    stopped("cancelled")
    assert not errors and not requests, (errors, requests)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True,
                                     args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(offline=True, viewport={"width": 840, "height": 648})
        exercise(page, Path(sys.argv[1]).resolve())
        browser.close()
