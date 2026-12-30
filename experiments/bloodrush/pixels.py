"""Inspect the recorded Foundry camera path. Only capture needs Chrome."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
MATERIALS = ("metal", "sky", "emissive", "hazard", "yard", "panel")
STATIC = {
    1: "sky", 2: "floor", 10: "gate", 11: "plant/0", 12: "bridge/0",
    13: "wall/+z", 14: "plant/1", 15: "ladder/0", 16: "wall/-x",
    17: "plant/2", 18: "bridge/1", 19: "wall/-z", 20: "plant/3",
    21: "ladder/1", **{22+i: f"stack/{i}" for i in range(7)},
    100: "gun/pulse", 101: "gun/scatter", 102: "gun/rail",
}


def owner_name(owner):
    if owner in STATIC:
        return STATIC[owner]
    if 1000 <= owner < 2000:
        return f"drone/{owner-1000}"
    if 2000 <= owner < 3000:
        return f"sight/{owner-2000}"
    if owner >= 10000:
        drone, part = divmod(owner-10000, 64)
        for start, stop, name in ((0, 1, "core"), (1, 8, "beam"), (8, 36, "spark"),
                                  (36, 46, "fragment"), (46, 51, "smoke")):
            if start <= part < stop:
                return f"burst/{drone}/{name}/{part-start}"
    raise ValueError(f"Unknown owner {owner}")


def capture(args):
    from playwright.sync_api import sync_playwright
    from frames import unpack, summary
    raw = args.player.read_bytes()
    library, assets = unpack(raw.decode())
    if "rush_inspect" not in library:
        raise ValueError("Rebuild the player with inspection support")
    width, height = args.width, args.width*9//16
    call = {"save": "capturePixel", "check": "checkPixels", "measure": "measurePixels"}[args.command]
    errors = []
    sources = [library, (HERE/"frames.mjs").read_text(), (HERE/"pixels.mjs").read_text()]
    with sync_playwright() as playwright:
        options = ["--use-angle=swiftshader"] if args.swiftshader else []
        browser = playwright.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True, args=options)
        page = browser.new_page(offline=True)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda req: errors.append("Unexpected request "+req.url[:100]))
        page.add_script_tag(type="module", content="\n".join(sources))
        page.wait_for_function(f"typeof window.{call} === 'function'", timeout=5000)
        extra = args.boundary if args.command == "save" else getattr(args, "mode", None)
        result = page.evaluate(f"a => window.{call}(...a)", [assets, width, height, extra])
        result.update(chrome=browser.version, width=width, height=height,
                      player_sha256=hashlib.sha256(raw).hexdigest())
        browser.close()
    if errors:
        raise ValueError(str(errors))
    if args.command == "measure":
        result["mode"] = args.mode
        result["timing_ms"] = {k: summary(result[k]) for k in ("submit", "read", "owners")}
        print(result["timing_ms"])
    return result


def publish(args, result):
    # Validate the entire result before creating the destination. Write the
    # manifest last so an interrupted save cannot be opened as a complete one.
    files = {}
    if args.command != "measure":
        image = base64.b64decode(result.pop("image"), validate=True)
        w, h = result["width"], result["height"]
        size = (w, h) if args.command == "save" else (3*w+48, 3*h+144)
        if len(image) < 24 or image[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", image[16:24]) != size:
            raise ValueError("Bad frame image")
        files["frame.png" if args.command == "save" else "comparison.png"] = image
    if args.command == "save":
        result.update(format="foundry-pixel-1", history="original", boundary=args.boundary)
        if result["state"]["tick"] != args.boundary:
            raise ValueError("Wrong recorded boundary")
        for key in ("rgba", "tags"):
            plane = base64.b64decode(result.pop(key), validate=True)
            if len(plane) != 16*w*h:
                raise ValueError("Bad sample count")
            files[key+".bin"] = plane
        result["sha256"] = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    args.output.mkdir()
    for name, data in files.items():
        (args.output/name).write_bytes(data)
    (args.output/"capture.json").write_text(json.dumps(result, indent=2)+"\n")
    if "fault" in result:
        print(result["fault"])


def pick(folder, x, y):
    info = json.loads((folder/"capture.json").read_bytes())
    if not isinstance(info, dict) or info.get("format") != "foundry-pixel-1" or info.get("history") != "original":
        raise ValueError("Expected a saved Foundry frame")
    w, h, t = info["width"], info["height"], info["boundary"]
    if (any(type(n) is not int for n in (w, h, t)) or w not in (320, 640) or h != w*9//16
            or not 1 <= t <= 108 or info["state"]["tick"] != t):
        raise ValueError("Invalid frame dimensions or boundary")
    if not (0 <= x < w and 0 <= y < h):
        raise ValueError("Pixel outside frame")

    def checked(name):
        data = (folder/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != info["sha256"][name]:
            raise ValueError(f"Changed capture file {name}")
        return data

    checked("frame.png")
    tags, rgba = checked("tags.bin"), checked("rgba.bin")
    if len(tags) != 16*w*h or len(rgba) != len(tags):
        raise ValueError("Invalid sample planes")
    samples = []
    # Each output pixel covers a 2 by 2 square in bottom-up WebGL readback.
    for row in (2*(h-y)-1, 2*(h-y)-2):
        for col in (2*x, 2*x+1):
            offset = 4*(row*2*w+col)
            owner, material = divmod(int.from_bytes(tags[offset:offset+3], "little"), 8)
            if tags[offset+3] != 255 or rgba[offset+3] != 255 or material >= len(MATERIALS):
                raise ValueError("Missing or unknown sample")
            samples.append(dict(owner=owner_name(owner), material=MATERIALS[material],
                                rgb=list(rgba[offset:offset+3])))
    rgb = [(sum(s["rgb"][c] for s in samples)+2)//4 for c in range(3)]
    return dict(history="original", boundary=t, tick=t-1, x=x, y=y, rgb=rgb, samples=samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("save", "check", "measure"):
        p = commands.add_parser(name)
        p.add_argument("player", type=Path, help="trusted local bloodrush.html")
        p.add_argument("output", type=Path, help="new directory")
        p.add_argument("--width", type=int, choices=[320, 640], default=320)
        p.add_argument("--swiftshader", action="store_true", help="Use software WebGL for local captures")
        if name == "save":
            p.add_argument("--boundary", type=int, default=43)
        elif name == "measure":
            p.add_argument("mode", choices=["plain", "inspect"])
    query = commands.add_parser("pick")
    query.add_argument("folder", type=Path)
    query.add_argument("x", type=int)
    query.add_argument("y", type=int)
    args = parser.parse_args()
    try:
        if args.command == "pick":
            print(json.dumps(pick(args.folder, args.x, args.y)))
            return
        if args.output.exists() or args.output.is_symlink():
            parser.error("Choose a new output directory")
        if args.command == "save" and not 1 <= args.boundary <= 108:
            parser.error("Choose a recorded boundary from 1 to 108")
        publish(args, capture(args))
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
