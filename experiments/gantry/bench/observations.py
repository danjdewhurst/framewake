"""Cross-check the private historical observation API on Linux and offline Chrome."""

import base64
import ctypes as ct
from pathlib import Path
from statistics import median
from struct import unpack_from
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from playwright.sync_api import sync_playwright
from changed_build import check as check_revisions


# Scratch for the two concrete captures in this test. A length error is a failure.
CAPACITY = 16 << 20


def native(path):
    lib = ct.CDLL(path)
    f = lib.yard_scene_observations
    f.argtypes = [ct.c_void_p, ct.c_size_t] * 5
    f.restype = ct.c_uint32
    out = ct.create_string_buffer(CAPACITY)
    report, cost = (ct.c_uint32 * 27)(), (ct.c_uint64 * 6)()

    def run(data, prior=b""):
        start = perf_counter_ns()
        n = f(data, len(data), prior, len(prior), out, CAPACITY, report, 27, cost, 6)
        elapsed = (perf_counter_ns() - start) / 1e6
        if lib.blood_last_trap_code() or n > CAPACITY:
            raise RuntimeError("native observation failure")
        return out[:n], list(report), list(cost), elapsed

    return run


CHROME = """({binary, capacity}) => {
    const module = new WebAssembly.Module(Uint8Array.fromBase64(binary))
    if (WebAssembly.Module.imports(module).length) throw Error("unexpected Wasm imports")
    const api = new WebAssembly.Instance(module).exports
    api.__wasm_call_ctors()
    const data = api.blood_alloc(68800, 16) >>> 0
    const prior = api.blood_alloc(capacity, 16) >>> 0
    const out = api.blood_alloc(capacity, 16) >>> 0
    const report = api.blood_alloc(108, 16) >>> 0
    const cost = api.blood_alloc(48, 16) >>> 0
    if (!data || !prior || !out || !report || !cost) throw Error("scratch reservation")
    window.capture = ([input, original]) => {
        const a = Uint8Array.fromBase64(input), b = Uint8Array.fromBase64(original)
        new Uint8Array(api.memory.buffer, data, 68800).set(a)
        new Uint8Array(api.memory.buffer, prior, capacity).set(b)
        const start = performance.now()
        const n = api.yard_scene_observations(data, a.length, prior, b.length, out, capacity,
                                             report, 27, cost, 6) >>> 0
        const elapsed = performance.now() - start
        if (n > capacity) throw Error("Wasm observation failure")
        return [new Uint8Array(api.memory.buffer, out, n).toBase64(),
                Array.from(new Uint32Array(api.memory.buffer, report, 27)),
                Array.from(new BigUint64Array(api.memory.buffer, cost, 6), Number), elapsed]
    }
}"""


def encode(data):
    return base64.b64encode(data).decode()


def chrome(path, page):
    page.evaluate(CHROME, dict(binary=encode(path.read_bytes()), capacity=CAPACITY))

    def run(data, prior=b""):
        values = page.evaluate("args => capture(args)", [encode(data), encode(prior)])
        return base64.b64decode(values[0]), *values[1:]

    return run


def check(cli, tmp, linux, web):
    matched = [1286] + [0] * 26
    trial = subprocess.check_output([cli, "--record-scene", "12", "4"], timeout=15)
    held = subprocess.check_output([cli, "--record-scene", "12", "3"], timeout=15)
    source = tmp / "trial.gscn"
    source.write_bytes(trial)
    expected = subprocess.check_output([cli, "--observe", source], timeout=15)
    # The CLI, native library and browser must agree on every byte, even
    # though each host creates its own stage and recording identities.
    original, equal, *_ = linux(trial)
    assert original == expected and equal == matched
    copy, equal, *_ = web(trial, original)
    assert copy == expected and equal == matched
    recorded, equal, *_ = web(held)
    assert equal == [92] + [0] * 26
    for run in (linux, web):
        data, report, *_ = run(trial, recorded)
        assert data == expected and report == [
            92, 0, 1194, 33, 92, 60, 1, 1, 92, 92, 1, 0, 0, 0, 0,
            12, 3, 3, 4, 68, 3, 3, 4, 0, 0, 0, 0,
        ], report
        # Reusing the same memory for a match must clear earlier detail.
        assert run(trial, original)[1] == matched
        assert not run(held, original[:-1])[0]
    # The long fixture replaces the same live shuttle 256 times.
    reference = b""
    for label, run in [("Linux", linux), ("Chrome", web)]:
        times = []
        for i in range(4):
            data, report, cost, ms = run(b"", reference)
            assert data[:4] == b"GOBS" and unpack_from("<I", data, 12)[0] == 36000
            assert unpack_from("<I", data, 16 + 24)[0] == 512
            assert report == [36000] + [0] * 26
            assert cost[2] == cost[5] == 0, cost
            if not reference:
                reference = data
            assert data == reference
            if i:
                times.append(ms)
        print(label, "36001 boundaries, bytes", len(reference), "capture/compare allocs, bytes, copies",
              cost, "median import + capture + compare + copy ms", round(median(times), 2))
    regenerated, report, *_ = linux(b"", data)
    assert regenerated == reference and report == [36000] + [0] * 26
    capture = tmp / "maximum.gobs"
    capture.write_bytes(reference)
    scene = subprocess.check_output([cli, "--replay-observations", capture], timeout=30)
    assert scene == reference[16:16 + unpack_from("<I", reference, 8)[0]]
    source.write_bytes(scene)
    live = subprocess.check_output([cli, "--trace", source, "0", "36000"], timeout=30)
    stored = subprocess.check_output([cli, "--trace-observations", capture, "0", "36000"], timeout=30)
    assert live == stored and stored.count(b"\n") == 36002


if __name__ == "__main__":
    directory = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as tmp, sync_playwright() as tool:
        blank = Path(tmp, "blank.html")
        blank.write_text("<!doctype html>")
        browser = tool.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        page = browser.new_page(offline=True)
        page.goto(blank.as_uri())
        web = chrome(directory / "bench.wasm", page)
        check(directory / "yardcli", Path(tmp), native(directory / "bench.so"), web)
        other = browser.new_page(offline=True)
        other.goto(blank.as_uri())
        revised = chrome(directory / "bench-next.wasm", other)
        check_revisions(directory, Path(tmp), web, revised, "win.gtry", "--record", "4")
        check_revisions(directory, Path(tmp), web, revised, "delivered.gscn", "--record-scene", "12", "4")
        print("GTRY and GSCN matched across original and revised Linux and Wasm builds")
        print("Linux and offline Chrome", browser.version, "matched historical observations")
        browser.close()
