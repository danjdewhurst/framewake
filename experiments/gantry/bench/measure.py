"""Run the same bounded job stream against two release libraries."""
import argparse
import base64
from collections import defaultdict
import ctypes as ct
from math import ceil
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from playwright.sync_api import sync_playwright

TICKS = 1286
WORDS = (TICKS + 1) * 17
BATCH = 128


def schedule(lanes, turn):
    pairs = []
    for t in range(1, TICKS + 1):
        first = (turn + t) % 2
        pairs.append((t, first, 1-first))
    groups = {"ticks": pairs}
    if lanes == 1:
        groups["rewind"] = [(t, 2) for t in reversed(range(TICKS))]
        groups["playback"] = [(t, 2) for t in range(1, TICKS + 1)]
        groups["branch+record"] = [(t+1, 3) for t in range(0, TICKS, 60)]
    return groups


def native(path):
    lib = ct.CDLL(path.resolve())
    u, handle, ptr, size = ct.c_uint32, ct.c_uint64, ct.c_void_p, ct.c_size_t
    lib.yard_bench_counts.argtypes = [ct.c_bool, ptr, size]
    lib.yard_bench_counts.restype = ct.c_bool
    lib.yard_bench_new.argtypes = [u, ptr, size]
    lib.yard_bench_new.restype = handle
    lib.yard_bench_drop.argtypes = [handle]
    lib.yard_bench_drop.restype = None
    run = lib.yard_bench_do
    check = lib.yard_bench_check
    run.argtypes = check.argtypes = [handle, u, u]
    run.restype = check.restype = ct.c_bool
    states = (u * WORDS)()
    values = (handle * 3)()

    def read(control=False):
        if not lib.yard_bench_counts(control, values, 3):
            raise RuntimeError("counter read")
        return list(values)

    def delta(start, control=False):
        return [x-y for x, y in zip(read(control), start, strict=True)]

    def measure(lanes, groups):
        session = lib.yard_bench_new(lanes, states, WORDS)
        if not session or not check(session, 0, 0):
            raise RuntimeError("initial state")
        results = []
        for jobs in groups:
            times = []
            start = read()
            for t, *ops in jobs:
                for op in ops:
                    a = perf_counter_ns()
                    ok = run(session, op, t)
                    elapsed = perf_counter_ns() - a
                    if not ok:
                        raise RuntimeError(f"operation {op} at {t}")
                    times.append(elapsed / 1000)
                if not check(session, ops[0], t) or lib.blood_last_trap_code():
                    raise RuntimeError(f"mismatch at {t}")
            results.append((times, delta(start)))
        lib.yard_bench_drop(session)
        return base64.b64encode(states).decode(), results

    return delta(read(), True), measure


def collect(samples, lanes, group, jobs, times):
    if group != "ticks":
        if len(times) != len(jobs):
            raise ValueError(group)
        samples[group].extend(times)
        return
    for (t, first, _), a, b in zip(jobs, times[::2], times[1::2], strict=True):
        plain, recorded = (b, a) if first else (a, b)
        kind = "checkpoint" if t % 120 == 0 else "ordinary"
        if lanes == 1:
            samples[kind + " step"].append(plain)
            samples[kind + " record"].append(recorded)
        else:
            samples[kind + " batch step"].append(plain / lanes)
            samples[kind + " batch record"].append(recorded / lanes)
            samples[kind + " paired extra"].append((recorded - plain) / lanes)


def report(name, control, measure, warm, repeats, reference=None):
    if min(control) <= 0:
        raise ValueError(f"{name} positive control {control}")
    samples = defaultdict(list)
    branches = set()
    for turn in range(warm + repeats):
        for lanes in (1, BATCH):
            groups = schedule(lanes, turn)
            states, results = measure(lanes, list(groups.values()))
            if reference is None:
                reference = states
            if states != reference:
                x, y = map(base64.b64decode, (states, reference))
                offset = next(i for i, (a, b) in enumerate(zip(x, y, strict=True)) if a != b)
                raise ValueError(f"{name} state mismatch at boundary {offset // 68}")
            for (group, jobs), (times, counters) in zip(groups.items(), results, strict=True):
                if group == "branch+record":
                    branches.add(tuple(counters))
                elif any(counters):
                    raise ValueError(f"{name} {group} counters {counters}")
                if turn >= warm:
                    collect(samples, lanes, group, jobs, times)
    print(name, "0..1286 matched, allocs/bytes/copies", "control", control,
          "ticks/rewind/playback zero, 22 branches", sorted(branches))
    print(f"{'µs':32} {'n':>7}     mean      p50      p95      p99      max")
    for label, xs in samples.items():
        xs.sort()
        stats = [sum(xs) / len(xs)] + [xs[ceil(len(xs)*p/100)-1] for p in (50, 95, 99, 100)]
        print(f"{label:32} {len(xs):7}", " ".join(f"{x:8.3f}" for x in stats))
    return reference


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("native", type=Path)
    parser.add_argument("wasm", type=Path)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    warm, repeats = (1, 1) if args.quick else (2, 10)
    cpu = next(line.split(":", 1)[1].strip() for line in
               Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name"))
    print(platform.platform(), cpu, "warmup", warm, "passes", repeats, "batch", BATCH)
    reference = report("Linux", *native(args.native), warm, repeats)
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        blank = Path(tmp, "empty.html")
        blank.write_text("<!doctype html>")
        browser = p.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        page = browser.new_page(offline=True)
        page.goto(blank.as_uri())
        control = page.evaluate(Path(__file__).with_name("chrome.js").read_text(),
                                dict(wasm=base64.b64encode(args.wasm.read_bytes()).decode(), words=WORDS))

        def chrome(lanes, groups):
            return page.evaluate("args => measure(args)", dict(lanes=lanes, groups=groups))

        report("Chrome " + browser.version, control, chrome, warm, repeats, reference)
        browser.close()


if __name__ == "__main__":
    main()
