"""Offline release runs. Compare raw words, including checkpoints and trial."""
import base64
import ctypes as ct
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

from playwright.sync_api import sync_playwright

ROOT = Path(sys.argv[1])
WIDTH, SAVE = 363, 72
ROWS = 3600 * WIDTH
TOTAL = ROWS + 11 * SAVE + WIDTH
OPS = ("step", "record", "roundtrip")
REPEATS = 9


def native():
    lib = ct.CDLL(str(ROOT / "base.so"))
    for fn in (lib.base_run, lib.base_counts, lib.base_verify, lib.base_roundtrip):
        fn.restype = ct.c_bool
        fn.argtypes = ([ct.c_bool] if fn in (lib.base_run, lib.base_counts) else []) + [
            ct.c_void_p, ct.c_size_t]
    values = (ct.c_uint64 * 3)()

    def counts(control=False):
        if not lib.base_counts(control, values, 3):
            raise RuntimeError("counters")
        return list(values)

    if not all(a < b for a, b in zip(counts(), counts(True))):
        raise RuntimeError("counter control")
    buf = ct.create_string_buffer(TOTAL * 4)
    if not lib.base_run(True, buf, TOTAL) or not lib.base_verify(buf, TOTAL):
        raise RuntimeError("native replay")
    reference = buf.raw
    results = []
    for op in OPS * (REPEATS + 2):
        if op != "roundtrip":
            ct.memset(buf, 0xaa, len(buf))
        before = counts()
        start = perf_counter_ns()
        if op == "roundtrip":
            ok = lib.base_roundtrip(ct.byref(buf, ROWS * 4), 10 * SAVE)
        else:
            ok = lib.base_run(op == "record", buf, TOTAL)
        elapsed = perf_counter_ns() - start
        delta = [b - a for a, b in zip(before, counts())]
        if not ok or lib.blood_last_trap_code():
            raise RuntimeError(op)
        lo = (ROWS + 10 * SAVE) * 4 if op == "step" else 0
        end = (ROWS + 11 * SAVE) * 4
        if buf[lo:end] != reference[lo:end]:
            raise RuntimeError(f"native {op} mismatch")
        results.append((elapsed, delta))
    return reference, results


def chrome():
    html = ROOT / "index.html"
    html.write_text("<!doctype html><title>Offline baseline</title>")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", chromium_sandbox=True)
        print("Chrome", browser.version)
        page = browser.new_page(offline=True)
        page.goto(html.as_uri())
        trace, results = page.evaluate(Path(__file__).with_name("chrome.js").read_text(), {
            "wasm": base64.b64encode((ROOT / "base.wasm").read_bytes()).decode(),
            "rows": ROWS, "save": SAVE, "total": TOTAL, "ops": OPS * (REPEATS + 2)})
        browser.close()
        return base64.b64decode(trace), results


def report(label, results):
    measured = results[2 * len(OPS):]
    for i, op in enumerate(OPS):
        group = measured[i::len(OPS)]
        count = 10000 if op == "roundtrip" else 3600
        times = [ns / count / 1000 for ns, _ in group]
        counters = {tuple(c) for _, c in group}
        print(f"{label} {op} us/op {median(times):.3f} [{min(times):.3f}, {max(times):.3f}]",
              "batch (allocs, bytes, copies)", counters)


linux, native_results = native()
report("Linux", native_results)
wasm, chrome_results = chrome()
report("Chrome", chrome_results)
if len(wasm) != len(linux):
    raise RuntimeError("incomplete comparison")
if wasm != linux:
    for i, (x, y) in enumerate(zip(memoryview(linux).cast("I"), memoryview(wasm).cast("I"))):
        if x != y:
            raise RuntimeError(f"word {i}, row/offset {divmod(i, WIDTH)}: {x} vs {y}")
print("Matched 3600 ticks, 16800 continuation ticks per target, trial 301,",
      ROWS * 4, "trace bytes,", SAVE * 4, "bytes/checkpoint")
