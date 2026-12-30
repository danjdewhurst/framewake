"""Compare the release Blood library with the same route in offline Chrome."""
import base64
import ctypes as c
import math
from pathlib import Path
import struct
import sys
import zlib

from playwright.sync_api import sync_playwright


HERE = Path(__file__).resolve().parent
TRACE, VIEWS, WORDS = 150*71, 151*32, 40000
VERTEX, FRAGMENT = ((HERE.parent/"skyview"/name).read_text() for name in ("vert.glsl", "frag.glsl"))


def encode(path):
    return base64.b64encode(path.read_bytes()).decode("ascii")


def capture(path, width, height, rgba):
    # OpenGL rows start at the bottom. Write the original RGBA samples.
    def chunk(tag, data):
        return struct.pack(">I", len(data))+tag+data+struct.pack(">I", zlib.crc32(tag+data))

    row = width*4
    pixels = b"".join(b"\0"+rgba[y*row:(y+1)*row] for y in reversed(range(height)))
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", header)
                     + chunk(b"IDAT", zlib.compress(pixels))+chunk(b"IEND", b""))


def native(root):
    lib = c.CDLL(str(root/"door.so"))
    device = c.CDLL(str(root/"device.so"))
    integer, size, floats = c.c_int32, c.c_size_t, c.POINTER(c.c_float)
    lib.door_run.argtypes = [c.c_bool, integer, integer, c.POINTER(c.c_uint32), size, floats, size]
    lib.door_run.restype = c.c_bool
    lib.door_frame.argtypes = [integer, c.c_uint32, integer, integer, floats, size]
    device.open_device.argtypes = [c.c_char_p, c.c_char_p]
    device.read_frame.argtypes = [floats, size, integer, integer, integer, c.POINTER(c.c_uint8), size]
    device.close_device.restype = None
    assert device.open_device(*(("#version 330 core\n"+s).encode() for s in (VERTEX, FRAGMENT)))
    return lib, device


def check_record(actual, expected, stride, label, tolerance=0.0):
    peak = 0
    for i, (a, b) in enumerate(zip(actual, expected, strict=True)):
        assert math.isfinite(a) and math.isfinite(b) and abs(a-b) <= tolerance, (
            label, "first mismatch", i//stride, "word", i%stride, a, b)
        peak = max(peak, abs(a-b))
    return peak


def actor_bounds(rgba, width, height, header):
    # Only the runner wears orange. The projected centre must hit the
    # runner, and the measured silhouette must fit inside the viewport.
    def orange(i):
        return rgba[i] > 100 and 2*rgba[i] > 3*max(rgba[i+1], rgba[i+2])

    assert orange(4*((height-1-int(header[25]))*width+int(header[24]))), "actor obscured"
    left, right, top, bottom = width, 0, height, 0
    for i in range(0, len(rgba), 4):
        if orange(i):
            row, x = divmod(i//4, width)
            y = height-1-row
            left, right = min(left, x), max(right, x)
            top, bottom = min(top, y), max(bottom, y)
    assert 0 < left < right < width-1 and 0 < top < bottom < height-1
    return left, right, top, bottom


def check(lib, device, page, width, height, shots, baseline):
    trace = (c.c_uint32*TRACE)()
    views = (c.c_float*VIEWS)()
    data = (c.c_float*WORDS)()
    pixels = (c.c_uint8*(4*width*height))()
    for active in (False, True):
        # A missing write must not inherit a matching value from the first run.
        c.memset(trace, 0x5a if active else 0xa5, c.sizeof(trace))
        c.memset(views, 0xff, c.sizeof(views))
        assert lib.door_run(active, width, height, trace, TRACE, views, VIEWS)
        assert not lib.blood_last_trap_code()
        remote, web = page.evaluate("args => run(args)", [active, width, height])
        if baseline is None:
            baseline = list(trace)
        check_record(trace, baseline, 71, "native spectator")
        check_record(remote, baseline, 71, "Chrome spectator")
    peak = check_record(web, views, 32, "framing", 1e-5)
    assert [i for i in range(151) if views[i*32+23]] == list(range(62, 90))
    assert views[64*32+19] < 1.87 and views[90*32+19] == c.c_float(5.2).value
    largest = 0
    drift = 0
    first = None
    for at in (0, 5, 28, 48, 56, 62, 64, 90, 110, 150, 56):
        if at == 56:
            previous = bytes(data)
            assert lib.door_frame(at, 6, width, height, data, WORDS) == 0
            assert not lib.blood_last_trap_code() and bytes(data) == previous, "removed runner"
        count = lib.door_frame(at, 5, width, height, data, WORDS)
        assert count > 0 and not lib.blood_last_trap_code()
        assert device.read_frame(data, WORDS, count, width, height, pixels, len(pixels))
        other, header, encoded = page.evaluate("args => frame(args)", [at, width, height])
        assert count == other, (at, count, other)
        assert data[:32] == views[at*32:(at+1)*32] and header == web[at*32:(at+1)*32], ("seek", at)
        pair = (bytes(pixels), base64.b64decode(encoded))
        if at == 56:
            if first is not None:
                assert pair == first, "backward seek changed the blend"
                continue
            first = pair
        bounds = []
        for host, rgba in zip(("native", "web"), pair):
            assert len(rgba) == len(pixels)
            bounds.append(actor_bounds(rgba, width, height, header))
            if shots:
                capture(shots/f"After-{host}-{width}x{height}-{at:03}.png", width, height, rgba)
        drift = max(drift, check_record(*bounds, 4, f"actor at {at}", 1))
        # Single-sample rasterizers can disagree on a subpixel triangle edge.
        a, b = pair
        changed = sum(a[i:i+3] != b[i:i+3] and any(abs(a[j]-b[j]) > 2 for j in range(i, i+3))
                      for i in range(0, len(a), 4))
        assert changed <= width*height*0.005, (at, "different pixels", changed)
        largest = max(largest, changed)
    print(f"{width}x{height} matched ticks 0..149, boundaries 0..150, 10 draws and a backward seek. "
          f"Peak framing delta {peak:g}, actor bounds drift {drift} px. "
          f"At most {largest} pixels differed by more than 2 in RGB.")
    return baseline


def main(root, shots):
    if shots:
        shots.mkdir()
    lib, device = native(root)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
            try:
                page = browser.new_page(offline=True)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                renderer = page.evaluate((HERE/"browser.js").read_text(), dict(
                    wasm=encode(root/"door.wasm"), viewer=encode(HERE.parent/"gantryart"/"viewer.mjs"),
                    vertex=VERTEX, fragment=FRAGMENT, trace=TRACE, views=VIEWS, words=WORDS))
                print(f"Offline Chrome {browser.version} WebGL 2 {renderer}")
                baseline = check(lib, device, page, 640, 360, shots, None)
                check(lib, device, page, 360, 640, shots, baseline)
                page.evaluate("finish()")
                assert not errors, errors
            finally:
                browser.close()
    finally:
        device.close_device()


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: python verify.py BUILD [NEW_CAPTURE_DIRECTORY] (assertions required)")
    main(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]) if len(sys.argv) == 3 else None)
