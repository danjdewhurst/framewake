"""Measure an unmodified packaged game at one input and one draw per tick."""
from math import ceil
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright


def summarize(values):
    values = sorted(values)
    return " ".join(f"{values[ceil(p * len(values)) - 1]:8.3f}" for p in (.5, .95, .99, 1))


root = Path(sys.argv[1]).resolve()
win = (root / "win.gtry").read_bytes()
assert len(win) == 1314
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True,
                                 args=["--enable-unsafe-swiftshader"])
    page = browser.new_page(offline=True, viewport={"width": 1280, "height": 720})
    page.add_init_script(path=Path(__file__).with_name("frames.js"))
    page.goto((root / "gantry.html").as_uri())
    page.wait_for_selector("#app[data-ready=true]")
    data = page.evaluate("controls => measureGantry(controls)", list(win[24:-4]))
    with page.expect_download() as pending:
        page.locator("#save").click()
    assert pending.value.path().read_bytes() == win
    print("Chrome", browser.version, data["renderer"], "1280x720 viewport, WebGL surface",
          data["width"], "x", data["height"], "timer extension", data["timer"])
    browser.close()

rows = data["rows"]
assert len(rows) == 1226
vertices = data["sceneVertices"]
assert 0 < vertices <= 65536 * len(rows) and vertices % 3 == 0
print(f"Scene stream: {vertices} vertices, {vertices * 40} bytes after warmup")
print("Chrome ms                          n      p50      p95      p99      max")
for name, sample in (("all", rows), ("ordinary", [x for x in rows if x[0] % 120]),
                     ("checkpoint", [x for x in rows if x[0] % 120 == 0])):
    for i, label in enumerate(("tick+view", "art_frame", "through submit", "through readback"), 1):
        print(f"{name:12} {label:18} {len(sample):4d}", summarize(x[i] for x in sample))
