"""Compare release probes on the same recorded selections, without a server."""

import base64
import json
import os
from pathlib import Path
import statistics
import struct
import subprocess
import sys
import zlib

from playwright.sync_api import sync_playwright


WIDTH, HEIGHT = 640, 360
IMAGES = ("yard-reference", "yard-after", "sky-before", "sky-reference", "sky-after")
FIELDS = ("game tick candidate x y z vertices first count indices scene_bytes grid_bytes "
          "build_ns frame_ns allocs heap_bytes copies").split()


def check(condition, problem):
    if not condition:
        raise ValueError(problem)


def png(path, pixels):
    """Encode the GL bottom-up RGBA8 read without changing any channel."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    stride = 4 * WIDTH
    raw = b"".join(b"\0" + pixels[i:i+stride] for i in range((HEIGHT-1)*stride, -1, -stride))
    header = struct.pack(">2I5B", WIDTH, HEIGHT, 8, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def linux(build, out):
    env = {**os.environ, "SDL_VIDEODRIVER": "offscreen", "LIBGL_ALWAYS_SOFTWARE": "1", "LP_NUM_THREADS": "2"}
    env.pop("DISPLAY", None)
    run = subprocess.run([build / "meshes"], cwd=out, env=env, capture_output=True, text=True, timeout=90)
    check(run.returncode == 0, run.stderr)
    renderer = next(line[9:] for line in run.stderr.splitlines() if line.startswith("Renderer "))
    images = {}
    for name in IMAGES:
        path = out / (name + ".rgba")
        images[name] = path.read_bytes()
        path.unlink()
    return renderer, [json.loads(line) for line in run.stdout.splitlines()], images


def missing_indices(browser, url):
    """Keep the first candidate index array untouched. Reference data must not hide the error."""
    page = browser.new_page(offline=True)
    page.add_init_script("""
        const instantiate = WebAssembly.instantiate.bind(WebAssembly)
        WebAssembly.instantiate = async bytes => {
            const {instance:{exports:api}} = await instantiate(bytes)
            function mesh_frame(...args) {
                const indices = new Uint32Array(api.memory.buffer,args[6],args[7])
                const before = indices.slice()
                const count = api.mesh_frame(...args)
                const span = new Uint32Array(api.memory.buffer,args[8],3)
                if (args[1] && span[2]) indices.set(before)
                return count
            }
            return {instance:{exports:{...api,mesh_frame}}}
        }
        const live = new Set()
        window.liveCount = () => live.size
        const gl = WebGL2RenderingContext.prototype
        for (const kind of ["Program","VertexArray","Buffer","Shader"]) {
            const create = gl["create"+kind], destroy = gl["delete"+kind]
            gl["create"+kind] = function(...args) {
                const obj = create.apply(this,args)
                live.add(obj)
                return obj
            }
            gl["delete"+kind] = function(obj) {
                destroy.call(this,obj)
                live.delete(obj)
            }
        }
    """)
    page.goto(url)
    reason = page.evaluate("window.proof.then(() => 'accepted', e => e.message)")
    check(reason == "packed indices at 260", ("missed initial index copy", reason))
    check(page.evaluate("liveCount()") == 0, "GL resources left after failure")
    page.close()


def web(build, out):
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True,
                                         args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(offline=True)
        requests, errors = [], []
        page.on("request", lambda req: requests.append(req.url))
        page.on("pageerror", lambda err: errors.append(str(err)))
        url = (build / "meshes.html").as_uri()
        page.goto(url)
        result = page.evaluate("window.proof")
        check(page.locator("tbody tr").count() == 4, "missing results")
        for width, height in ((1440, 900), (390, 844), (320, 640)):
            page.set_viewport_size({"width": width, "height": height})
            page.locator("footer").scroll_into_view_if_needed()
            check(page.evaluate("""document.documentElement.scrollWidth <= innerWidth &&
                  document.querySelector("footer").getBoundingClientRect().bottom <= innerHeight+1"""),
                  f"unreachable results at {width} pixels")
            page.evaluate("scrollTo(0,0)")
            page.screenshot(path=out / f"page-{width}.png", full_page=True)
        check(requests == [url] and not errors, (requests, errors))
        renderer = f"Chrome {browser.version} {result['renderer']}"
        missing_indices(browser, url)
        browser.close()
    images = {k: base64.b64decode(v, validate=True) for k, v in result["images"].items()}
    return renderer, result["samples"], images


def inspect(target, run, out):
    renderer, samples, images = run
    print(target, renderer)
    check(set(images) == set(IMAGES), "missing capture")
    for name, pixels in images.items():
        check(len(pixels) == WIDTH*HEIGHT*4 and len(set(pixels[::4])) > 40, "blank frame")
        png(out / f"{target}-{name}.png", pixels)
    check(images["sky-after"] != images["sky-before"], "invisible grid")
    for game in ("yard", "sky"):
        check(images[game+"-reference"] == images[game+"-after"], "changed image")
    rows = [dict(zip(FIELDS, sample, strict=True)) for sample in samples]
    check(len(rows) == 112, "incomplete comparison")
    report = {"renderer": renderer, "samples": rows, "medians": {}}
    for game, (name, start) in enumerate((("Gantry", 24), ("Skyhook", 260))):
        for mode in (0, 1):
            group = [s for s in rows if s["game"] == game and s["candidate"] == mode]
            check([s["tick"] for s in group] == list(range(start, start+28)), "missing selection")
            check(len({s["x"] for s in group}) > 10, "stationary recording")
            for i, s in enumerate(group):
                check(s["vertices"] > 0 and s["scene_bytes"] == 40*s["vertices"], "short draw")
                check(s["grid_bytes"] == 52*s["count"] + 4*s["indices"], "grid byte count")
                if not game:
                    check(s["grid_bytes"] == 0, "unexpected grid")
                elif not mode or i == 0:
                    check((s["first"], s["count"], s["indices"]) == (0, 2401, 13824), "full grid")
                else:
                    check(0 < s["count"] < 2401 and s["indices"] == 0, "partial grid")
            warmed = group[4:]
            for k in ("allocs", "heap_bytes", "copies"):
                check(all(s[k] == 0 for s in warmed), f"{name} {k} after warmup")
            values = {k: statistics.median(s[k] for s in warmed)
                      for k in ("scene_bytes", "grid_bytes", "build_ns", "frame_ns")}
            label = name + (" candidate" if mode else " reference")
            report["medians"][label] = values
            print(f"  {label:<20} {values['scene_bytes']:6.0f} + {values['grid_bytes']:6.0f} B"
                  f"  build {values['build_ns']/1e6:.3f} ms  through read {values['frame_ns']/1e6:.3f} ms")
    return report


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: verify.py BUILD_DIRECTORY NEW_RESULTS_DIRECTORY")
    build, out = (Path(p).resolve() for p in sys.argv[1:])
    out.mkdir()
    native = linux(build, out)
    browser = web(build, out)
    report = {"linux": inspect("linux", native, out), "web": inspect("web", browser, out)}
    for a, b in zip(native[1], browser[1], strict=True):
        check(a[:12] == b[:12], f"host disagreement at boundary {a[1]}")
    report["mean_rgb_error"] = {}
    for name in ("yard-after", "sky-after"):
        a, b = native[2][name], browser[2][name]
        error = sum(abs(x-y) for k in range(3) for x, y in zip(a[k::4], b[k::4])) / (3*WIDTH*HEIGHT)
        check(error < 2, f"{name} differs between devices by {error:.4f} levels per channel")
        report["mean_rgb_error"][name] = error
        print(f"{name} mean absolute RGB error {error:.4f} on 0..255")
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Matched 56 pairs per host, including warmup. No warmed Blood allocations or buffer copies.")


if __name__ == "__main__":
    main()
