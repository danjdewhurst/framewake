"""Compare chronological Skyhook boundaries from four independent capture paths."""
import base64
import ctypes as ct
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

WIDTH = 128
WORDS = 361 * WIDTH

# The Wasm slice length is a wasm32 word count. Reopen views after memory growth.
LOAD = """encoded => {
    const module = new WebAssembly.Module(Uint8Array.fromBase64(encoded))
    if (WebAssembly.Module.imports(module).length) throw Error("unexpected import")
    const api = new WebAssembly.Instance(module).exports
    api.__wasm_call_ctors()
    window.capture = ([grace, reverse, words, size, poison]) => {
        const ptr = api.blood_alloc(size, 16) >>> 0
        if (!ptr) throw Error("allocation failed")
        const bytes = () => new Uint8Array(api.memory.buffer, ptr, size)
        bytes().fill(poison)
        const count = api.skyhook_capture(grace, reverse, ptr, words)
        const data = bytes().toBase64()
        api.blood_free(ptr, size)
        return [count, data]
    }
}"""


def native(lib, grace, reverse, words, size, poison):
    out = (ct.c_uint32 * (size // 4))()
    ct.memset(out, poison, size)
    count = lib.skyhook_capture(grace, reverse, out, words)
    if lib.blood_last_trap_code():
        raise RuntimeError("native capture trapped")
    return count, bytes(out)


def chrome(page, *args):
    count, encoded = page.evaluate("args => capture(args)", args)
    return count, base64.b64decode(encoded)


def check_boundaries(data, grace, count):
    words = memoryview(data).cast("I")
    final_status = 1 if grace == 3 else 2
    for tick in range(count):
        row = words[tick * WIDTH:(tick + 1) * WIDTH]
        terminal = final_status if tick == count - 1 else 0
        if tuple(row[0:2]) != (tick, terminal) or row[3] != int(tick != 0):
            raise ValueError(f"boundary {tick}: bad tick, status or trace flag")
        if tuple(row[89::13]) != (11, 22, 33):
            raise ValueError(f"boundary {tick}: collider order")
        if row[94] != min(tick, 240) * 300 or row[97] != (300 if tick < 240 else 0):
            raise ValueError(f"boundary {tick}: lift height or planned motion")
        trace = row[18:89]
        if not tick:
            if any(trace):
                raise ValueError("unexpected origin trace")
            continue
        previous = words[(tick - 1) * WIDTH:tick * WIDTH]
        if trace[:14] != previous[4:18] or trace[49:63] != row[4:18]:
            raise ValueError(f"boundary {tick}: disconnected controller states")
        # The incoming trace records the input at the preceding boundary.
        if trace[67] != grace or (tick == 262 and trace[48] != 1):
            raise ValueError(f"boundary {tick}: grace or walk-off")
        if tick == 266:
            accepted = int(grace == 4)
            if previous[18 + 16] or (trace[16], trace[21], trace[22]) != (1, accepted, accepted):
                raise ValueError("unexpected jump decision for input 265")
        if grace == 4 and tick >= 344 and row[2] != tick - 343:
            raise ValueError(f"boundary {tick}: wrong docking dwell")


def verify(lib, page, grace, words, expected):
    size = max(WORDS, words) * 4
    reference = None
    for host, capture, target, fill in (("native", native, lib, 0x11), ("Chrome", chrome, page, 0x33)):
        for reverse in (False, True):
            label = f"{host} grace={grace} reverse={reverse} words={words}"
            poison = fill + int(reverse)
            count, data = capture(target, grace, reverse, words, size, poison)
            if count != expected:
                raise ValueError(f"{label}: got {count} rows, expected {expected}")
            end = count * WIDTH * 4
            if data[end:] != bytes([poison]) * (size - end):
                raise ValueError(f"{label}: wrote outside returned rows")
            if reference is None:
                reference = data[:end]
                check_boundaries(reference, grace, count)
            elif data[:end] != reference:
                first = next(i for i, pair in enumerate(zip(reference, data)) if pair[0] != pair[1])
                tick, field = divmod(first // 4, WIDTH)
                raise ValueError(f"{label}: differs from native forward at boundary {tick}, word {field}")


def main(root):
    lib = ct.CDLL(root / "skyhook.so")
    lib.skyhook_capture.argtypes = [ct.c_uint32, ct.c_bool, ct.POINTER(ct.c_uint32), ct.c_uint64]
    lib.skyhook_capture.restype = ct.c_uint32
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        page = browser.new_page(offline=True)
        page.evaluate(LOAD, base64.b64encode((root / "skyhook.wasm").read_bytes()).decode("ascii"))
        for grace, words in ((9, WORDS), (3, WORDS - 1), (4, WORDS + 1)):
            verify(lib, page, grace, words, 0)
        for grace, count in ((3, 305), (4, 352)):
            verify(lib, page, grace, WORDS, count)
            print(f"Grace {grace}: native and Chrome matched forward and reverse, "
                  f"boundaries 0..{count - 1}, {WIDTH} words each")
        browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
