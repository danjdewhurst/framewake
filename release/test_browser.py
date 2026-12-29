"""Check historical files in the actual offline 2D players and editors."""

from hashlib import sha256
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

from browser_flights import check_flights
from browser_workshops import check_workshops


# Check the published list itself before relying on hashes in it.
PUBLISHED = "04517d2f3f7c3da172e2b59930150c05533445886e02bfc4eaf2fe576cc30239"


def verify(directory, published):
    manifest = (directory / "SHA256SUMS").read_bytes()
    if published and sha256(manifest).hexdigest() != PUBLISHED:
        raise SystemExit("Expected the published 0.38.0 checksum list")
    listed = {}
    for line in manifest.decode("ascii").splitlines():
        digest, name = line.split("  ")
        if name in listed:
            raise SystemExit(f"Duplicate checksum for {name}")
        listed[name] = digest
    for name in ("framewake.html", "crossing.html", "tidewatch.html", "windpost.html", "firefly.html",
                 "ledges.html", "motion.html", "mote.html", "firefly-assist.json", "far-lantern.mote"):
        if sha256((directory / name).read_bytes()).hexdigest() != listed.get(name):
            raise SystemExit(f"Wrong or missing checksum for {directory / name}")


def upload(page, button, name, data):
    # Several buttons select different readers before opening the same input.
    with page.expect_file_chooser() as event:
        page.locator(button).click()
    mime = {".json": "application/json", ".png": "image/png", ".wav": "audio/wav"}
    event.value.set_files({"name": name, "buffer": data,
                           "mimeType": mime.get(Path(name).suffix, "application/octet-stream")})


def download(page, selector):
    with page.expect_download() as event:
        page.locator(selector).click()
    return event.value.path().read_bytes()


def check(old, current):
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    if old.samefile(current):
        raise SystemExit("Use separate 0.38.0 and candidate directories")
    verify(old, True)
    verify(current, False)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True)
        print("Offline Chrome", browser.version, flush=True)
        errors = []

        def load(directory, filename):
            # A new context prevents an old page from populating the new
            # player's local storage, permissions or HTTP cache.
            page = browser.new_page(offline=True, accept_downloads=True, viewport={"width": 1280, "height": 850})
            page.set_default_timeout(10000)
            page.on("pageerror", lambda e: errors.append((filename, str(e))))
            page.on("console", lambda m: errors.append((filename, m.text)) if m.type == "error" else None)
            url = (directory / filename).as_uri()
            page.on("request", lambda r: errors.append((filename, r.url))
                    if r.url != url and not r.url.startswith(("blob:", "data:")) else None)
            page.goto(url)
            return page

        for exercise in (check_flights, check_workshops):
            exercise(load, upload, download, old, current)
            for context in list(browser.contexts):
                context.close()
            assert not errors, errors
            print(exercise.__name__, "passed", flush=True)
        browser.close()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: python3 -EB release/test_browser.py DOWNLOADS_038 TRUSTED_NEW_DOWNLOADS")
    check(*(Path(arg).resolve() for arg in sys.argv[1:]))
