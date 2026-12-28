"""Exchange edited GSCN attempts between a Linux build and offline Chrome."""
import base64
import ctypes as ct
from pathlib import Path
from struct import pack, unpack_from
import subprocess
import sys
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from zlib import crc32

from playwright.sync_api import sync_playwright

WIDTH = 987
WORDS = WIDTH * 1287
KEEP = 9


def native(path):
    lib = ct.CDLL(path)
    f = lib.yard_scene_exchange
    ptr, size = ct.c_void_p, ct.c_size_t
    f.argtypes = [ptr, size, ct.c_uint32, ptr, size, ptr, size, ptr, size]
    f.restype = ct.c_uint32
    reject = lib.yard_scene_reject
    reject.argtypes = [ptr, size, ptr, size]
    reject.restype = ct.c_bool
    change = lib.yard_scene_edit
    change.argtypes = [ptr, size, ct.c_uint32, ct.c_uint32, ct.c_bool, ptr, size, ptr, size]
    change.restype = ct.c_uint32
    scan = lib.yard_scene_scan
    scan.argtypes = [ptr, size, ct.c_bool, ptr, size]
    scan.restype = ct.c_bool
    words, costs = (ct.c_uint32 * WORDS)(), (ct.c_uint64 * 6)()

    def run(data, rule):
        saved = ct.create_string_buffer(len(data))
        n = f(data, len(data), rule, saved, len(data), words, WORDS, costs, 6)
        if lib.blood_last_trap_code() or n * WIDTH > WORDS:
            raise RuntimeError("native scene trap or bad length")
        if not n:
            return None
        return saved.raw, ct.string_at(words, n * WIDTH * 4), list(costs)

    def retained(good, bad):
        return reject(good, len(good), bad, len(bad)) and not lib.blood_last_trap_code()

    def edit(data, at, target, hold):
        report, saved = (ct.c_uint32 * 15)(), ct.create_string_buffer(68800)
        n = change(data, len(data), at, target, hold, saved, len(saved), report, 15)
        if lib.blood_last_trap_code() or n > len(saved):
            raise RuntimeError("native scene edit failed")
        return (saved.raw[:n], list(report)) if n else None

    def measure(data, sequential):
        start = perf_counter_ns()
        ok = scan(data, len(data), sequential, words, WORDS)
        elapsed = (perf_counter_ns() - start) / 1e6
        if not ok or lib.blood_last_trap_code():
            raise RuntimeError("native traversal mismatch or allocation")
        return elapsed

    return run, retained, edit, measure


CHROME = """({wasm, words, width, size}) => {
    const module = new WebAssembly.Module(Uint8Array.fromBase64(wasm))
    if (WebAssembly.Module.imports(module).length) throw Error("unexpected Wasm imports")
    const api = new WebAssembly.Instance(module).exports
    api.__wasm_call_ctors()
    const data = api.blood_alloc(size, 16) >>> 0
    const saved = api.blood_alloc(size, 16) >>> 0
    const out = api.blood_alloc(words * 4, 16) >>> 0
    const costs = api.blood_alloc(48, 16) >>> 0
    if (!data || !saved || !out || !costs) throw Error("scratch reservation")
    window.retained = ([good, bad]) => {
        const a = Uint8Array.fromBase64(good), b = Uint8Array.fromBase64(bad)
        new Uint8Array(api.memory.buffer, data, size).set(a)
        new Uint8Array(api.memory.buffer, saved, size).set(b)
        return api.yard_scene_reject(data, a.length, saved, b.length)
    }
    window.edit = ([text, at, target, hold]) => {
        const bytes = Uint8Array.fromBase64(text)
        new Uint8Array(api.memory.buffer, data, size).set(bytes)
        const n = api.yard_scene_edit(data, bytes.length, at, target, hold, saved, size, out, 15) >>> 0
        if (n > size) throw Error("Wasm scene edit failed")
        if (!n) return null
        return [new Uint8Array(api.memory.buffer, saved, n).toBase64(),
                Array.from(new Uint32Array(api.memory.buffer, out, 15))]
    }
    window.measure = ([text, sequential]) => {
        const bytes = Uint8Array.fromBase64(text)
        new Uint8Array(api.memory.buffer, data, size).set(bytes)
        const start = performance.now()
        const ok = api.yard_scene_scan(data, bytes.length, sequential, out, words)
        const elapsed = performance.now() - start
        if (!ok) throw Error("Wasm traversal mismatch or allocation")
        return elapsed
    }
    window.exchange = ([text, rule]) => {
        const bytes = Uint8Array.fromBase64(text)
        if (bytes.length > size) throw Error("unexpected file length")
        new Uint8Array(api.memory.buffer, data, size).set(bytes)
        const n = api.yard_scene_exchange(data, bytes.length, rule, saved, bytes.length,
                                          out, words, costs, 6)
        if (n < 0 || n * width > words) throw Error("bad boundary count")
        if (!n) return null
        return [new Uint8Array(api.memory.buffer, saved, bytes.length).toBase64(),
                new Uint8Array(api.memory.buffer, out, n * width * 4).toBase64(),
                Array.from(new BigUint64Array(api.memory.buffer, costs, 6), Number)]
    }
}"""


def chrome(page, path):
    page.evaluate(CHROME, dict(wasm=base64.b64encode(path.read_bytes()).decode(),
                               words=WORDS, width=WIDTH, size=68800))

    def run(data, rule):
        result = page.evaluate("args => exchange(args)", [base64.b64encode(data).decode(), rule])
        if result is None:
            return None
        saved, actual, costs = result
        return base64.b64decode(saved), base64.b64decode(actual), costs

    def retained(good, bad):
        args = [base64.b64encode(blob).decode() for blob in (good, bad)]
        return page.evaluate("args => retained(args)", args)

    def edit(data, at, target, hold):
        args = [base64.b64encode(data).decode(), at, target, hold]
        result = page.evaluate("args => edit(args)", args)
        return (base64.b64decode(result[0]), result[1]) if result else None

    def measure(data, sequential):
        args = [base64.b64encode(data).decode(), sequential]
        return page.evaluate("args => measure(args)", args)

    return run, retained, edit, measure


def scan_times(name, measure, data):
    samples = [[], []]
    for n in range(10):
        for stepping in (n % 2, 1 - n % 2):
            value = measure(data, bool(stepping))
            if n >= 2:
                samples[stepping].append(value)
    print(name, "all 1287 boundaries, 2 warmups, 8 passes, median ms, seek / step",
          *(round(median(series), 3) for series in samples))


def checked(name, run, data, rule, expected, end, status):
    result = run(data, rule)
    if result is None:
        raise RuntimeError(f"{name} failed to replay and seek")
    saved, rows, costs = result
    if saved != expected or len(rows) != (end+1)*4*WIDTH:
        raise ValueError(f"{name} changed bytes or wrong length")
    if costs[0] <= 0 or costs[1] <= 0 or any(costs[3:]):
        raise ValueError(f"{name} unexpected allocs/bytes/copies {costs}")
    if costs[1] > (1 if rule == KEEP else 2) * 256 * 1024:
        raise ValueError(f"{name} demo exceeded 256 KiB per run")

    def word(t, index):
        return unpack_from("<I", rows, 4*(t*WIDTH+index))[0]

    if (word(end, 14), word(end, 16), word(end, 17)) != (end, 31 if status == 3 else 0, status):
        raise ValueError(f"{name} wrong result")
    # Slot zero changes from the placed shuttle to an independent spawn.
    if (word(12, 92), word(13, 92), word(12, 109), word(13, 109)) != (1, 1, 0, 1) or (
            word(12, 107) == word(13, 107) or word(12, 39) != 2**32-300 or word(13, 39) != 0):
        raise ValueError(f"{name} missing held lift")
    print(name, f"0..{end}, import including any retry {costs[:3]}, seeks and forward {costs[3:]}")
    return saved, rows


def compare(left, right):
    if left == right:
        return
    byte = next(i for i, (a, b) in enumerate(zip(left, right, strict=True)) if a != b)
    raise ValueError(f"scene divergence at boundary {byte//4//WIDTH}, word {byte//4%WIDTH}")


def seal(data):
    return data + pack("<I", crc32(data))


def edits(cli, tmp, fall, trial, native_edit, web_edit):
    source = Path(tmp, "source")
    output = Path(tmp, "edited")
    gtry = subprocess.check_output([cli, "--record", "3"])

    def attempt(data, at, target, action, expected):
        source.write_bytes(data)
        checked = subprocess.run([cli, "--edit", source, str(at), action, str(target)],
                                 capture_output=True, check=False)
        a = native_edit(data, at, target, action == "hold")
        b = web_edit(data, at, target, action == "hold")
        if source.read_bytes() != data or a != b:
            raise ValueError("source changed or edit results diverged")
        if expected is None:
            if a is not None or checked.returncode != 1 or checked.stdout:
                raise ValueError("invalid edit was published")
            return None
        if not a or checked.returncode or checked.stdout != a[0] or a[1] != expected:
            raise ValueError(f"unexpected {action} at {at}, ID {target}, report {a and a[1]}")
        output.write_bytes(b[0])
        text = subprocess.check_output([cli, "--compare", source, output], text=True)
        if f"through {expected[0]}." not in text or f"first ID={target}." not in text:
            raise ValueError(text)
        return a[0]

    first = [13, 91, 79, 1]
    if attempt(gtry, 12, 1, "hold", [91, 0, 1] + 3*first) != fall:
        raise ValueError("the paused edit and demo recipe differ")
    attempt(gtry, 91, 1, "hold", None)
    attempt(fall, 12, 1, "hold", None)
    attempt(trial, 120, 16, "hold", None)
    # The cell is already collected at 120. Only the remaining contacts
    # with that cell change. Its shape remains absent through delivery.
    change = [1286, 0, 0] + [0]*4 + [121, 122, 2, 1] + [121, 1286, 1166, 16]
    removed = attempt(trial, 120, 16, "remove", change)
    attempt(removed, 120, 16, "remove", None)
    return removed


def main():
    directory = Path(sys.argv[1]).resolve()
    cli = directory / "yardcli"
    linux, native_retained, native_edit, linux_scan = native(directory / "bench.so")
    fall = subprocess.check_output([cli, "--record-scene", "12", "3"])
    if len(fall) != 1394 or fall[:4] != b"GSCN":
        raise ValueError("unexpected held-lift recipe")
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        blank = Path(tmp, "empty.html")
        blank.write_text("<!doctype html>")
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        page = browser.new_page(offline=True)
        page.goto(blank.as_uri())
        web, web_retained, web_edit, chrome_scan = chrome(page, directory / "bench.wasm")
        original, a = checked("Linux original", linux, fall, KEEP, fall, 92, 1)
        reopened, b = checked("Chrome import", web, original, KEEP, fall, 92, 1)
        compare(a, b)
        path = Path(tmp, "held.gscn")
        path.write_bytes(reopened)
        trial = subprocess.check_output([cli, "--retry", path, "4"])
        if path.read_bytes() != fall or trial != seal(fall[:20]+pack("<I", 4)+fall[24:-4]):
            raise ValueError("retry changed the source, controls or edits")
        saved, a = checked("Chrome trial", web, original, 4, trial, 1286, 3)
        other, b = checked("Linux trial", linux, reopened, 4, trial, 1286, 3)
        compare(a, b)
        compare(a, checked("Linux import", linux, saved, KEEP, trial, 1286, 3)[1])
        compare(b, checked("Chrome reopen", web, other, KEEP, trial, 1286, 3)[1])
        removed = edits(cli, tmp, fall, trial, native_edit, web_edit)
        compare(checked("Linux cell removal", linux, removed, KEEP, removed, 1286, 3)[1],
                checked("Chrome cell removal", web, removed, KEEP, removed, 1286, 3)[1])
        # Both hosts still have the validated rows for this recipe in scratch.
        scan_times("Linux", linux_scan, removed)
        scan_times("Chrome " + browser.version, chrome_scan, removed)
        # The first removal succeeds. The second cannot, despite a valid CRC.
        twice = seal(fall[:-68] + fall[-80:-68])
        for bad in (fall[:-1], twice, seal(fall[:8]+pack("<I", 2)+fall[12:-4])):
            if linux(bad, KEEP) is not None or web(bad, KEEP) is not None:
                raise ValueError("invalid scene accepted")
            if not native_retained(fall, bad) or not web_retained(fall, bad):
                raise ValueError("failed import changed a paused run or trial")
            path.write_bytes(bad)
            failed = subprocess.run([cli, "--retry", path, "4"], capture_output=True, check=False)
            if failed.returncode != 1 or failed.stdout or b"invalid GSCN" not in failed.stderr:
                raise ValueError("invalid scene published")
        print("Linux and Chrome", browser.version, "matched every scene word and rejected invalid recipes")
        browser.close()


if __name__ == "__main__":
    main()
