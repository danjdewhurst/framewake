"""Save exposure brackets of a trusted offline Blood Rush player."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct

from playwright.sync_api import sync_playwright

from frames import HERE, summary, unpack


def code(linear):
    # Independent scalar reference, including the linear toe of sRGB.
    if linear > 0.48:
        linear = 1 - 0.52**2/(linear+0.04)
    srgb = 12.92*linear if linear <= 0.0031308 else 1.055*linear**(1/2.4) - 0.055
    return round(srgb*255)


def check_patches(patches):
    if [row["exposure"] for row in patches] != [0.5, 1, 2]:
        raise ValueError("Missing exposure bracket")
    for row in patches:
        values = row["values"]
        pixels = row["rgba"]
        if len(values) != 12 or values[0] != 0 or values[-1] != 64 or len(pixels) != 48:
            raise ValueError("Incomplete light ramp")
        for i, value in enumerate(values):
            for channel in range(3):
                expected = code(value*row["exposure"]/(1 << channel))
                if abs(pixels[i*4+channel]-expected) > 1:
                    raise ValueError(f"Wrong output at patch {value} channel {channel}")


def capture(args):
    data = args.player.read_bytes()
    library, assets = unpack(data.decode())
    lighting = HERE.parent/"material3d"
    tone = (lighting/"tonemap.glsl").read_text()
    target = (lighting/"hdr.mjs").read_text()
    sources = [library, "\n".join(line for line in target.splitlines() if not line.startswith("import ")),
               (HERE/"frames.mjs").read_text(), (HERE/"exposure.mjs").read_text()]
    width, height = args.width, args.width*9//16
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        page = browser.new_page(offline=True, viewport={"width": width, "height": height})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda req: errors.append("Unexpected request "+req.url[:100]))
        page.set_content(f'<canvas width="{width}" height="{height}"></canvas>')
        page.add_script_tag(type="module", content="\n".join(sources))
        page.wait_for_function("typeof window.exposeFrames === 'function'", timeout=5000)
        result = page.evaluate("args => window.exposeFrames(...args)",
                               [assets, tone, args.measure, args.standard])
        result.update(chrome=browser.version, player_sha256=hashlib.sha256(data).hexdigest(),
                      width=width, height=height, warmup=14)
        browser.close()
    if errors:
        raise ValueError(str(errors))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("player", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--width", type=int, choices=[640, 1280], default=640)
    parser.add_argument("--measure", action="store_true", help="time all 108 draws")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--standard", action="store_true", help="use ordinary 8-bit output")
    mode.add_argument("--require-hdr", action="store_true", help="fail if float output is unavailable")
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Choose a new output directory")
    report = capture(args)
    if report["hdr"]:
        check_patches(report["patches"])
    elif args.require_hdr:
        parser.error("No floating-point colour target")
    images = report.pop("captures")
    ready = {}
    for t in [1, 2, 43, 44, 52, 53, 108]:
        for exposure in ([0.5, 1, 2] if report["hdr"] else [1]):
            png = base64.b64decode(images[f"{t}-{exposure}"], validate=True)
            if png[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", png[16:24]) != (report["width"], report["height"]):
                raise ValueError("Invalid captured image")
            ready[f"{t:03}-{exposure}.png"] = png
    report["timing_ms"] = {key: summary(report[key]) for key in ("submit", "wait")}
    args.output.mkdir()
    for name, png in ready.items():
        (args.output/name).write_bytes(png)
    (args.output/"run.json").write_text(json.dumps(report, indent=2)+"\n")
    print("Float" if report["hdr"] else "Standard", report["device"], report["timing_ms"])
    print("Linear peaks and bright channels", report["limits"])


if __name__ == "__main__":
    main()
