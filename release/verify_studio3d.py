"""Extract and exercise a trusted local Studio 3D kit without a server."""

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

from check_kit import require, unpack_kit

PACKAGE = "framewake-studio3d-experimental-linux-x86_64"
FILES = ("studio3d.html", "NOTICES.txt", "example.fws", "example.sobs", "original.pack")


def exercise(root, files):
    notices = files["LICENSE"]
    for name in ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"):
        notices += f"\n\nBlood 0.0.25 / {name}\n\n".encode() + files["blood/" + name]
    require(files["NOTICES.txt"] == notices, "Wrong combined notices")
    require(files["example.fws"] == Path("experiments/studio3d/example.fws").read_bytes(),
            "Wrong Studio project")
    manifest = Path("experiments/assets3d/fixtures/SHA256SUMS").read_text().splitlines()
    digest = hashlib.sha256(files["original.pack"]).hexdigest()
    require(f"{digest}  original.pack" in manifest, "Wrong converted deck")

    def evidence(*args):
        result = subprocess.run(["./studio-evidence", *args], cwd=root, env={"PATH": "/nonexistent"},
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                check=True, timeout=15)
        return result.stdout.decode().splitlines()

    evidence("capture", "example.fws", "check.sobs")
    require((root / "check.sobs").read_bytes() == files["example.sobs"], "Wrong reference capture")
    report = evidence("compare", "example.sobs")
    for track in ("Original", "Trial"):
        require(f"{track} 0..369 matched all 72 words at each boundary" in report,
                f"Missing complete {track} replay")
    browser_check(root, files["example.fws"])
    for name, data in files.items():
        require((root / name).read_bytes() == data, f"Changed extracted file: {name}")


def browser_check(root, sample):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_context(offline=True).new_page()
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto((root / "studio3d.html").as_uri())
        page.wait_for_function("cursor.textContent==='Tick 350 / 369'")
        with page.expect_download() as download:
            page.click("#save")
        download.value.save_as(root / "saved.fws")
        require((root / "saved.fws").read_bytes() == sample, "Editor example differs from sample")
        page.click("#discard")
        page.locator("#upload").set_input_files(root / "example.fws")
        page.wait_for_function("!document.querySelector('main').inert && !right.hidden")
        page.locator("#changes button").nth(1).click()
        require("Jump missed" in page.inner_text("#left") and "Launched" in page.inner_text("#right"),
                "Expected the trial to launch")
        page.click("#sample")
        page.locator("#pack").set_input_files(root / "original.pack")
        page.click("#apply")
        require(page.inner_text("#cursor") == "Tick 249 / 249"
                and "120 unpaired" in page.inner_text("#notice"), "Wrong deck trial")
        require(not errors, f"Studio script errors: {errors}")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    output = parser.parse_args().output_dir
    os.environ["LC_ALL"] = "C"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        files = unpack_kit(output, root, PACKAGE, ("studio-evidence",), FILES,
                           "release/studio3d.md", "Studio")
        exercise(root, files)
    print(f"Verified {PACKAGE}.tar.gz")
