"""Same requests and reference rows on both targets. Times in microseconds."""
import base64
import ctypes as ct
from pathlib import Path
from statistics import median
from time import perf_counter_ns

LABELS = ("step", "capture", "restore", "prefix", "near", "arbitrary", "worst", "switch", "revise")
BUDGET_US = {0: 16670, 4: 50000, 5: 100000, 6: 100000, 7: 16670}
WARMUP = 3
SAMPLES = 17


def requests():
    # Amortize Chrome's 0.1 ms clock granularity. Keep single calls separate
    # for budget checks and odd swap/seek counts for a distinct final row.
    for i in range(WARMUP + SAMPLES):
        for op, (target, repeats) in enumerate((
                (4106, 4096), (10, 16384), (10, 16384), (35999, 32),
                (18000 + i * 17 % 61 - 30, 257), ((i * 7919 + i*i*37 + 1234) % 36001, 257),
                (35999, 257), (10, 65537), (36000, 1))):
            yield op, target, repeats
            if op in BUDGET_US:
                yield op, 11 if op == 0 else target, 1


def native(lib, interval, jobs):
    u, handle, ptr, size = ct.c_uint32, ct.c_uint64, ct.c_void_p, ct.c_size_t
    lib.r3_counts.argtypes = [ct.c_bool, ptr, size]
    lib.r3_new.argtypes = [u, ptr, size]
    lib.r3_new.restype = handle
    lib.r3_drop.argtypes = [handle]
    lib.r3_drop.restype = None
    lib.r3_prepare.argtypes = [handle, u, u]
    lib.r3_measure.argtypes = [handle, u, u, u]
    lib.r3_result.argtypes = [handle, u, ptr, size]
    for fn in (lib.r3_counts, lib.r3_prepare, lib.r3_measure, lib.r3_result):
        fn.restype = ct.c_bool
    values = (ct.c_uint64 * 3)()
    row = ct.create_string_buffer(128)

    def counts(control=False):
        if not lib.r3_counts(control, values, 3):
            raise RuntimeError("counters")
        return list(values)

    if not all(a < b for a, b in zip(counts(), counts(True))):
        raise RuntimeError("counter control")
    session = lib.r3_new(interval, values, 3)
    if not session:
        raise RuntimeError("reservation")
    memory = list(values)
    results = []
    for op, target, repeats in jobs:
        if not lib.r3_prepare(session, op, target):
            raise RuntimeError("prepare")
        start = counts()
        t = perf_counter_ns()
        ok = lib.r3_measure(session, op, target, repeats)
        elapsed = perf_counter_ns() - t
        delta = [b-a for a, b in zip(start, counts())]
        if not ok or not lib.r3_result(session, op, row, 32) or lib.blood_last_trap_code():
            raise RuntimeError(LABELS[op])
        results.append((elapsed, delta, base64.b64encode(row.raw)))
    lib.r3_drop(session)
    return memory, results


def report(platform, interval, jobs, output, references):
    memory, results = output
    samples = [[] for _ in LABELS]
    singles = {i: [] for i in BUDGET_US}
    rebuild = set()
    for (op, target, repeats), (elapsed, counters, row) in zip(jobs, results, strict=True):
        ref = references[op in (7, 8)]
        if base64.b64decode(row) != ref[target*128:(target+1)*128]:
            raise ValueError(f"{platform} {interval} {LABELS[op]} mismatch at {target}")
        if op == 8:
            if not counters[0] or not counters[1] or counters[2]:
                raise ValueError(f"{platform} {interval} revise counters {counters}")
            rebuild.add(tuple(counters))
        elif any(counters):
            raise ValueError(f"{platform} {interval} {LABELS[op]} counters {counters}")
        if repeats == 1 and op in singles:
            singles[op].append(elapsed / 1000)
        else:
            samples[op].append(elapsed / repeats / 1000)
    values = [x[WARMUP:] for x in samples]
    if any(len(x) != SAMPLES for x in values):
        raise ValueError("sample count")
    print(platform, interval, "two runs", memory, "revise", sorted(rebuild), flush=True)
    print("µs median/max", " ".join(f"{k}={median(x):.3f}/{max(x):.3f}"
                                    for k, x in zip(LABELS, values)), flush=True)
    missed = [LABELS[i] for i, x in singles.items() if max(x[WARMUP:]) > BUDGET_US[i]]
    print("µs single max", " ".join(f"{LABELS[i]}={max(x[WARMUP:]):.3f}"
                                   for i, x in singles.items()), "missed budgets", missed, flush=True)


def run(lib, page, interval, references):
    jobs = list(requests())
    report("Linux", interval, jobs, native(lib, interval, jobs), references)
    script = Path(__file__).with_name("bench.js").read_text()
    output = page.evaluate(script, dict(interval=interval, requests=jobs))
    report("Chrome", interval, jobs, output, references)
