"""Transport recordings and temporary observations. All game decisions are in Blood."""
import base64
import ctypes as ct
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

import bench

HERE = Path(__file__).parent
FIELDS = ([f"{field}.{axis}" for field in ("lo", "hi", "velocity", "carry") for axis in "xyz"]
          + "grace pending rng.low rng.high lift.y input support walked jump turn".split()
          + [f"slot[{i}].{field}" for i in (1, 2) for field in ("serial", "source", "tick", "ordinal", "x")])


def encode(data):
    return base64.b64encode(data).decode("ascii")


def native(lib, source, data, size):
    buf = ct.create_string_buffer(data, len(data))
    rows = ct.create_string_buffer(size)
    ct.memset(rows, 0xaa, size)
    if not lib.r3_exchange(source, buf, len(data), rows, size // 4) or lib.blood_last_trap_code():
        raise RuntimeError("native exchange failed")
    return buf.raw, rows.raw


def chrome(page, source, data, size):
    result = page.evaluate("args => exchange(args)", dict(source=source, bytes=encode(data), size=size))
    return tuple(map(base64.b64decode, result))


def compare(a, b, ticks):
    if len(a) != len(b) or len(a) != (ticks+1) * len(FIELDS) * 4:
        raise ValueError("incomplete observation stream")
    if a != b:
        for i, (x, y) in enumerate(zip(memoryview(a).cast("I"), memoryview(b).cast("I"))):
            if x != y:
                t, f = divmod(i, len(FIELDS))
                raise ValueError(f"0..{ticks} first boundary {t} field {FIELDS[f]} {x:#x} vs {y:#x}")


def roundtrips(lib, page, root):
    recording = root / "trial.fw3r"
    for ticks in (600, 3600, 36000, 100000):
        size = (ticks+1) * len(FIELDS) * 4
        blank = bytes(ticks+140)
        linux, a = native(lib, 1, blank, size)
        recording.write_bytes(linux)
        returned, b = chrome(page, 0, recording.read_bytes(), size)
        compare(a, b, ticks)
        if returned != linux:
            raise ValueError("Chrome re-encoding differs")
        original = a
        web, a = chrome(page, 2, blank, size)
        recording.write_bytes(web)
        returned, b = native(lib, 0, recording.read_bytes(), size)
        compare(a, b, ticks)
        if returned != web or web == linux:
            raise ValueError("Linux re-encoding differs or fixtures identical")
        if ticks == 600:
            if linux != (HERE / "linux-grace3.fw3r").read_bytes() or web != (HERE / "chrome-grace4.fw3r").read_bytes():
                raise ValueError("saved fixture changed")
            if linux[136:-4] != web[136:-4]:
                raise ValueError("rule trials used different inputs")
            stride = len(FIELDS) * 4
            changed = [i for i in range(ticks + 1)
                       if original[i*stride:(i+1)*stride] != a[i*stride:(i+1)*stride]]
            if changed != list(range(6, 92)):
                raise ValueError(f"unexpected grace trial differences at {changed}")
            print("Grace trial 0..600 changed 86 boundaries (6..91) and rejoined at 92")
        print(f"Linux ↔ Chrome 0..{ticks} matched {len(FIELDS)} fields, {len(web)} bytes", flush=True)


def main(root):
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        print("Chrome", browser.version)
        page = browser.new_page(offline=True)
        for interval in (120, 30, 60, 240):
            lib = ct.CDLL(root / f"{interval}.so")
            lib.r3_exchange.argtypes = [ct.c_uint32, ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t]
            lib.r3_exchange.restype = lib.r3_contracts.restype = ct.c_bool
            if not lib.r3_contracts() or lib.blood_last_trap_code():
                raise RuntimeError("native contracts failed")
            page.evaluate((HERE / "chrome.js").read_text(), encode((root / f"{interval}.wasm").read_bytes()))
            if interval == 120:
                roundtrips(lib, page, root)
                references = [native(lib, i, bytes(36140), 36001*128)[1] for i in (1, 2)]
            bench.run(lib, page, interval, references)
        browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
