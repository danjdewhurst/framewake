"""Compare private release builds of scripted and editable Gantry."""
import base64
import ctypes as ct
from pathlib import Path
import platform
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from playwright.sync_api import sync_playwright

TICKS = 1286
WORDS = 17 * (TICKS + 1)
WARM, PASSES = 2, 10


def native(path):
    lib = ct.CDLL(path)
    u, handle, flag, ptr, size = ct.c_uint32, ct.c_uint64, ct.c_bool, ct.c_void_p, ct.c_size_t

    def bind(name, result, *args):
        fn = getattr(lib, "yard_stages_" + name)
        fn.restype, fn.argtypes = result, args
        return fn

    cases = bind("cases", flag)
    new = bind("new", handle, u)
    drop = bind("drop", None, handle)
    tick = bind("tick", flag, handle, flag, u)
    check = bind("check", flag, handle, u, ptr, size)
    counts = bind("counts", flag, flag, ptr, size)
    states = (u * WORDS)()
    values = (handle * 3)()

    def read(control=False):
        if not counts(control, values, 3):
            raise RuntimeError("native counters")
        return list(values)

    def measure(run, grace, end):
        session = new(run)
        if not session:
            raise RuntimeError("native setup")
        elapsed = [0, 0]
        try:
            before = read()
            for t in range(end + 1):
                if t:
                    first = (run + t) % 2
                    for op in (first, 1-first):
                        start = perf_counter_ns()
                        ok = tick(session, op, grace)
                        duration = perf_counter_ns() - start
                        elapsed[op] += duration
                        if not ok:
                            raise RuntimeError(f"native tick {t}, grace {grace}, stage {op}")
                if not check(session, t, states, WORDS) or lib.blood_last_trap_code():
                    raise RuntimeError(f"native mismatch at {t}, grace {grace}")
            return states[:17*(end+1)], [ns / 1000 for ns in elapsed], before, read()
        finally:
            drop(session)

    if not cases():
        raise RuntimeError("native fork or vent mismatch")
    return read(), read(True), measure


CHROME = """({wasm, words}) => {
    const module = new WebAssembly.Module(Uint8Array.fromBase64(wasm))
    if (WebAssembly.Module.imports(module).length) throw Error("unexpected Wasm imports")
    const api = new WebAssembly.Instance(module).exports
    api.__wasm_call_ctors()
    const out = api.blood_alloc(words * 4, 16) >>> 0
    const counts = api.blood_alloc(24, 16) >>> 0
    if (!out || !counts) throw Error("scratch reservation")
    if (!api.yard_stages_cases()) throw Error("Wasm fork or vent mismatch")
    function read(control = false) {
        if (!api.yard_stages_counts(control, counts, 3)) throw Error("Wasm counters")
        return Array.from(new BigUint64Array(api.memory.buffer, counts, 3), Number)
    }
    window.measure = ([run, grace, end]) => {
        const id = api.yard_stages_new(run)
        if (!id) throw Error("Wasm setup")
        const elapsed = [0, 0]
        const before = read()
        for (let t = 0; t <= end; t++) {
            if (t) {
                const first = (run + t) % 2
                for (const op of [first, 1-first]) {
                    const start = performance.now()
                    const ok = api.yard_stages_tick(id, op, grace)
                    const duration = performance.now() - start
                    elapsed[op] += duration
                    if (!ok) throw Error(`Wasm tick ${t}, grace ${grace}, stage ${op}`)
                }
            }
            if (!api.yard_stages_check(id, t, out, words))
                throw Error(`Wasm mismatch at ${t}, grace ${grace}`)
        }
        const after = read()
        api.yard_stages_drop(id)
        const states = Array.from(new Uint32Array(api.memory.buffer, out, 17*(end+1)))
        return [states, elapsed.map(ms => ms * 1000), before, after]
    }
    return [read(), read(true)]
}"""


def report(name, before, after, measure, reference):
    control = [b-a for a, b in zip(before, after, strict=True)]
    if min(control) <= 0:
        raise ValueError(f"{name} positive control {control}")
    totals = [0, 0]
    # Run numbers 1..4 belong to the fork and vent checks.
    routes = [(3, 91, 0, 1)] + [(4, TICKS, 31, 3)] * (WARM + PASSES)
    for turn, (grace, end, cells, status) in enumerate(routes):
        states, times, start, stop = measure(turn + 5, grace, end)
        if states[-3:] != [end, cells, status]:
            raise ValueError(f"{name} grace {grace} ended at {states[-3:]}")
        expected = reference.setdefault(grace, states)
        if states != expected:
            i = next(i for i, (x, y) in enumerate(zip(states, expected, strict=True)) if x != y)
            raise ValueError(f"{name} grace {grace} boundary {i//17} word {i%17}")
        if turn > WARM:  # Turn zero is the missed jump.
            if start != stop:
                raise ValueError(f"{name} allocs/bytes/copies changed from {start} to {stop}")
            for op in range(2):
                totals[op] += times[op]
    print(name, "matched 0..91 and 0..1286, both vents and lift fork passed")
    print("calling thread allocs/bytes/copies control", control, "measured ticks + checks zero")
    ticks = PASSES * TICKS
    print(f"mean µs/exported tick scripted {totals[0]/ticks:.3f} stage {totals[1]/ticks:.3f}")


def main():
    _, so, wasm = sys.argv
    cpu = next(line.partition(":")[2].strip() for line in
               Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name"))
    print(platform.platform(), cpu, "release grace 4 warmup", WARM, "passes", PASSES)
    reference = {}
    report("Linux", *native(so), reference)
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        blank = Path(tmp, "empty.html")
        blank.write_text("<!doctype html>")
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        page = browser.new_page(offline=True)
        page.goto(blank.as_uri())
        control = page.evaluate(CHROME, dict(wasm=base64.b64encode(Path(wasm).read_bytes()).decode(),
                                             words=WORDS))
        report("Chrome " + browser.version, *control,
               lambda *args: page.evaluate("args => measure(args)", args), reference)
        browser.close()


if __name__ == "__main__":
    main()
