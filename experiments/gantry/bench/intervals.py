"""Check and time production Gantry scene replay at four checkpoint spacings."""
import base64
import ctypes as ct
from math import ceil
from pathlib import Path
import platform
from random import Random
from statistics import mean, median
from struct import unpack_from
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from playwright.sync_api import sync_playwright

GAPS = (30, 60, 120, 240)
END, WIDTH, WARM, PASSES = 36000, 987, 2, 8
U32, U64, FLAG, PTR, SIZE = ct.c_uint32, ct.c_uint64, ct.c_bool, ct.c_void_p, ct.c_size_t


def reference(lib):
    prepare = lib.yard_interval_prepare
    prepare.argtypes = [PTR, SIZE, PTR, SIZE, PTR, SIZE]
    prepare.restype = U32
    data = ct.create_string_buffer(68800)

    def make(points):
        targets = (U32 * len(points))(*points)
        rows = (U32 * ((len(points) + 1) * WIDTH))()
        n = prepare(data, len(data), targets, len(targets), rows, len(rows))
        if not 0 < n <= len(data) or lib.blood_last_trap_code():
            raise RuntimeError("direct stage traversal failed")
        return data.raw[:n], rows

    # The workload has 256 adjacent remove/spawn pairs. Include both sides
    # of every edit and each possible checkpoint in the untimed sweep.
    tape, _ = make([END])
    if unpack_from("<III", tape, 16) != (END, 3, 512) or len(tape) != 28 + END + 256*76 + 4:
        raise ValueError("unexpected lift workload")
    rng = Random(9317)
    random_points = rng.sample(range(1, END), 512)
    points = set(range(0, END + 1, min(GAPS))).union(random_points)
    for offset in range(28 + END, len(tape) - 4, 76):
        t, remove, old, follow, spawn, new = unpack_from("<6I", tape, offset)
        if (remove, old, follow, spawn, new) != (0, 1, t, 1, 1) or t >= END:
            raise ValueError("unexpected replacement")
        points.update((t, t+1))
    ordered = sorted(points)
    tape2, rows = make(ordered)
    if tape != tape2:
        raise ValueError("nonrepeatable recipe")
    index = {t: i for i, t in enumerate(ordered)}
    return tape, rows, list(enumerate(ordered)), [(index[t], t) for t in random_points]


def native(lib, gap, tape, rows):
    def bind(name, result, *args):
        fn = getattr(lib, "yard_interval_" + name)
        fn.argtypes, fn.restype = args, result
        return fn

    start_run = bind("open", U64, U32, PTR, SIZE)
    seek = bind("seek", FLAG, U64, U32)
    check = bind("check", FLAG, U64, PTR, SIZE)
    retry = bind("retry", FLAG, U64, PTR, SIZE)
    drop = bind("drop", None, U64)
    counts = lib.yard_stages_counts
    counts.argtypes, counts.restype = [FLAG, PTR, SIZE], FLAG
    values = (U64 * 3)()

    def read(control=False):
        if not counts(control, values, 3) or lib.blood_last_trap_code():
            raise RuntimeError("native counters or trap")
        return list(values)

    def row(i):
        return ct.byref(rows, i * WIDTH * 4)

    def measure(jobs):
        before = read()
        start = perf_counter_ns()
        handle = start_run(gap, tape, len(tape))
        opened = (perf_counter_ns() - start) / 1e6
        if not handle:
            raise RuntimeError(f"native import at {gap}")
        try:
            ready = read()
            if not check(handle, row(len(rows)//WIDTH - 2), WIDTH):
                raise RuntimeError("wrong initial scene")
            times = []
            for i, t in jobs:
                start = perf_counter_ns()
                ok = seek(handle, t)
                times.append((perf_counter_ns() - start) / 1000)
                if not ok or not check(handle, row(i), WIDTH):
                    raise RuntimeError(f"native scene mismatch at {gap}/{t}")
            sought = read()
            expected = row(len(rows)//WIDTH - 1)
            start = perf_counter_ns()
            ok = retry(handle, expected, WIDTH)
            revised = (perf_counter_ns() - start) / 1e6
            after = read()
            if not ok or not check(handle, row(jobs[-1][0]), WIDTH):
                raise RuntimeError("native retry or source mismatch")
            return opened, times, revised, before, ready, sought, after
        finally:
            drop(handle)
            if lib.blood_last_trap_code():
                raise RuntimeError("native disposal trap")

    return read(), read(True), measure


def report(name, runners, verify, jobs):
    samples = {g: ([], [], []) for g in GAPS}
    costs = {g: set() for g in GAPS}
    for before, after, _ in runners.values():
        if any(b <= a for a, b in zip(before, after, strict=True)):
            raise ValueError(f"{name} allocation counters inactive")
    for turn in range(-WARM-1, PASSES):
        shift = turn % len(GAPS)
        order = GAPS[shift:] + GAPS[:shift]
        todo = verify if turn < -WARM else jobs
        for gap in order:
            load, seeks, retry, start, ready, end, done = runners[gap][2](todo)
            if len(seeks) != len(todo) or ready != end:
                raise ValueError(f"{name} {gap} incomplete or allocating seeks {ready} {end}")
            cost = tuple(b-a for x, y in ((start, ready), (end, done)) for a, b in zip(x, y, strict=True))
            if min(cost[0], cost[1], cost[3], cost[4]) <= 0:
                raise ValueError(f"{name} {gap} missing setup work")
            if turn >= 0:
                costs[gap].add(cost)
                opens, jumps, retries = samples[gap]
                opens.append(load)
                jumps.extend(seeks)
                retries.append(retry)
    print(name, "qualified boundaries", len(verify), "seeks per gap", len(jobs)*PASSES, flush=True)
    for gap, runs in samples.items():
        print(gap, "import then retry allocs/bytes/copies", sorted(costs[gap]))
        for op, values in zip(("import ms", "seek us", "retry ms"), runs, strict=True):
            values.sort()
            print(f"  {op:10} mean {mean(values):.3f} median {median(values):.3f} "
                  f"p95 {values[ceil(.95*len(values))-1]:.3f} max {values[-1]:.3f}")


def main(root):
    cpu = next(line.split(":", 1)[1].strip() for line in
               Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name"))
    print(platform.platform(), cpu, "warmups", WARM, "passes", PASSES, flush=True)
    libs = {g: ct.CDLL(root / f"{g}.so") for g in GAPS}
    tape, rows, verify, jobs = reference(libs[120])
    report("Linux", {g: native(lib, g, tape, rows) for g, lib in libs.items()}, verify, jobs)
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        blank = Path(tmp, "local.html")
        blank.write_text("<!doctype html>")
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        page = browser.new_page(offline=True)
        page.goto(blank.as_uri())
        page.evaluate(Path(__file__).with_name("intervals.js").read_text(),
                      [base64.b64encode(x).decode() for x in (tape, rows)] + [WIDTH])
        runners = {}
        for gap in GAPS:
            wasm = base64.b64encode((root / f"{gap}.wasm").read_bytes()).decode()
            pre, post = page.evaluate("args => install(...args)", [gap, wasm])
            runners[gap] = pre, post, lambda todo, g=gap: page.evaluate("args => run(...args)", [g, todo])
        report("Chrome " + browser.version, runners, verify, jobs)
        browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
