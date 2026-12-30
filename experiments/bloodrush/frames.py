"""Capture a trusted Blood Rush build offline. Requires Playwright and Chrome."""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import statistics
import struct

HERE = Path(__file__).resolve().parent


def unpack(html):
    # Keep the real bridge, renderer, shaders and Wasm. Only replace UI startup.
    _, sep, rest = html.partition('<script type="module">')
    code, end, tail = rest.partition('</script>')
    library, boot, args = code.rpartition("\nstartRush(")
    suffix = ").catch(showFailure)\n"
    if not (sep and end and boot and args.endswith(suffix)) or "<script" in tail:
        raise ValueError("Expected a packed Blood Rush player")
    return library, json.loads(args[:-len(suffix)])


def summary(values):
    valid = sorted(v for v in values if v is not None)
    if not valid:
        return {"count": 0}
    if any(v < 0 or not math.isfinite(v) for v in valid):
        raise ValueError("Invalid timing")
    return {"count": len(valid), "median": statistics.median(valid),
            "p99": valid[math.ceil(0.99*len(valid))-1], "max": valid[-1]}


STILLS = [1, 2, 43, 44, 52, 53, 108]
TICKS = list(range(1, 109))


def renderer_kind(device):
    software = ("swiftshader", "llvmpipe", "softpipe", "microsoft basic render driver", "warp")
    return "software" if any(x in device.lower() for x in software) else "unverified"


def driver(device, gpu):
    # Do not assign a system driver to a masked or ambiguous WebGL context.
    devices = gpu.get("devices", [])
    if not device or device == "unknown" or len(devices) != 1:
        return None
    entry = devices[0]
    renderer = gpu.get("auxAttributes", {}).get("glRenderer")
    version = entry.get("driverVersion")
    if not renderer or renderer != entry.get("deviceString") or not version:
        return None
    # Chrome can append the driver version to the last field of ANGLE's name.
    if renderer != device and not (device.startswith("ANGLE (") and device.endswith(")")
                                   and renderer == device[:-1]+"-"+version+")"):
        return None
    return {"vendor": entry.get("driverVendor") or None, "version": version}


def measurements(run, measure, *, legacy=False):
    frames = TICKS if measure else STILLS
    states = [state["tick"] for state in run["states"]]
    if (run["frames"] != frames or states != TICKS or
            any(type(t) is not int for t in run["frames"] + states)):
        raise ValueError("Wrong draw schedule or replay boundaries")
    if len(run["cameras"]) != 2*len(TICKS) or any(
            len(row) != 32 or not all(type(v) in (float, int) and math.isfinite(v) for v in row)
            for row in run["cameras"]):
        raise ValueError("Incomplete camera data")
    stats = {}
    for name in ("submit", "wait", "gpu"):
        values = run[name]
        if len(values) != len(frames) or any(
                type(v) not in (float, int) and not (v is None and name == "gpu") for v in values):
            raise ValueError("Missing or invalid "+name+" measurements")
        stats[name] = summary(values)
    if legacy:
        return stats
    queries = run["queries"]
    issued = queries["issued"]
    if (type(queries["available"]) is not bool or type(issued) is not int
            or not stats["gpu"]["count"] <= issued <= len(frames)
            or (issued and not queries["available"])):
        raise ValueError("Inconsistent timer query counts")
    return stats


def capture(player, width, measure, check_light, swiftshader=False, coated=False):
    from playwright.sync_api import Error, sync_playwright

    raw = player.read_bytes()
    library, assets = unpack(raw.decode())
    timer = (HERE.parent/"gantry/bench/display_timer.mjs").read_text()
    test = (HERE/"frames.mjs").read_text()
    if coated:
        if "#ifdef RUSH_COATED" not in assets["frag"]:
            raise ValueError("Rebuild the player with coated lighting")
        test += "\nwindow.coatedLighting = coatedLighting"
    if check_light:
        test += "\n" + (HERE/"shadow_test.mjs").read_text()
    height = width * 9 // 16
    errors = []
    with sync_playwright() as playwright:
        options = ["--use-angle=swiftshader"] if swiftshader else []
        browser = playwright.chromium.launch(channel="chrome", headless=True,
                                             chromium_sandbox=True, args=options)
        page = browser.new_page(offline=True, viewport={"width": width, "height": height})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: errors.append("Unexpected request "+request.url[:100]))
        page.set_content(f'<canvas width="{width}" height="{height}"></canvas>')
        page.add_script_tag(type="module", content="\n".join([library, timer, test]))
        page.wait_for_function("typeof window.captureFrames === 'function'", timeout=5000)
        if coated:
            assets["frag"] = page.evaluate("frag => window.coatedLighting({frag}).frag", assets["frag"])
        result = page.evaluate("args => window.captureFrames(...args)", [assets, measure])
        result["lighting"] = "coated" if coated else "standard"
        if check_light:
            result["receivers"] = page.evaluate("a => window.checkSearchlight(a)", assets)
        device = result["device"]
        if swiftshader and "swiftshader" not in device.lower():
            raise ValueError("Could not confirm SwiftShader in the WebGL renderer")
        result["renderer_kind"] = renderer_kind(device)
        try:
            gpu = browser.new_browser_cdp_session().send("SystemInfo.getInfo").get("gpu", {})
            result["driver"] = driver(device, gpu)
        except Error:
            result["driver"] = None
        result["player_sha256"] = hashlib.sha256(raw).hexdigest()
        result.update(chrome=browser.version, width=width, height=height, warmup=14)
        browser.close()
    if errors:
        raise RuntimeError(errors)
    return result


def compare(run, reference):
    for field in ("chrome", "device", "width", "height", "warmup", "frames"):
        if run[field] != reference[field]:
            raise ValueError(f"Cannot compare different {field}")
    if "driver" in reference and run["driver"] != reference["driver"]:
        raise ValueError("Cannot compare different drivers")
    for tick, (current, previous) in enumerate(zip(run["states"], reference["states"], strict=True), 1):
        if current != previous:
            raise ValueError(f"State changed at tick {tick}")
    for index, (current, previous) in enumerate(zip(run["cameras"], reference["cameras"], strict=True)):
        if current != previous:
            layer = "gun" if index % 2 else "world"
            raise ValueError(f"Changed {layer} camera header at boundary {index // 2 + 1}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("player", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--width", type=int, default=640, choices=[640, 1280])
    parser.add_argument("--coated", action="store_true", help="use coated armour and jet lights")
    parser.add_argument("--measure", action="store_true", help="measure all 108 draws in order")
    parser.add_argument("--swiftshader", action="store_true", help="request Chrome's software renderer")
    parser.add_argument("--baseline", action="store_true", help="expect the original unmapped player")
    parser.add_argument("--check-light", action="store_true", help="probe shadow receivers before and after a kill")
    parser.add_argument("--against", type=Path, help="check device, draw schedule and states against a run.json")
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Choose a new output directory")
    run = capture(args.player, args.width, args.measure, args.check_light, args.swiftshader, args.coated)
    run["timing_ms"] = measurements(run, args.measure)
    if (run["materials"] is None) != args.baseline:
        raise ValueError("Expected the unmapped player only with --baseline")
    if args.against:
        reference = json.loads(args.against.read_bytes())
        legacy = "driver" not in reference and "queries" not in reference
        if not legacy and "driver" not in reference:
            raise ValueError("Missing driver field")
        measurements(reference, args.measure, legacy=legacy)
        if legacy or reference["driver"] is None:
            print("Unknown reference driver. Driver identity could not be verified.")
        compare(run, reference)
    images = run.pop("captures")
    if sorted(map(int, images)) != STILLS:
        raise ValueError("Missing reference frames")
    args.output.mkdir()
    for tick, data in images.items():
        png = base64.b64decode(data, validate=True)
        if png[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", png[16:24]) != (run["width"], run["height"]):
            raise ValueError("Invalid capture")
        (args.output/f"{int(tick):03}.png").write_bytes(png)
    (args.output/"run.json").write_text(json.dumps(run, indent=2)+"\n")
    print(run["chrome"], run["device"], run["renderer_kind"], "driver", run["driver"])
    print(len(run["frames"]), "draws, timer queries", run["queries"], "timings (ms)", run["timing_ms"])
    if args.against:
        print("Matched", len(run["states"]), "states,", len(run["cameras"]), "camera headers and",
              len(run["frames"]), "draws")
    if run["materials"]:
        print("Material probes", run["materials"])
    if args.check_light:
        print("Searchlight probes", run["receivers"])


if __name__ == "__main__":
    main()
