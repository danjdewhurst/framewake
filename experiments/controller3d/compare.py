"""Offline trace comparison and timing. Simulation and fixture decisions live in Blood."""
import ctypes as ct
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import time


def vectors(*names):
    return [f"{name}.{axis}" for name in names for axis in "xyz"]


STATE = vectors("lo", "hi", "velocity", "carry") + ["grace", "pending"]
MOTION = (vectors("motion.lo", "motion.hi", "resolved")
          + [f"contact.{axis}.{side}" for axis in "xyz" for side in ("low", "high")]
          + [f"trigger[{i}]" for i in range(4)])
FIELDS = ([f"before.{name}" for name in STATE]
          + ["input.x", "input.z", "input.jump", "support.id"] + vectors("support.delta")
          + ["eligible", "jump"] + vectors("acceleration", "requested") + MOTION
          + ["walked_off"] + [f"next.{name}" for name in STATE]
          + [f"rules.{name}" for name in "speed acceleration jump_speed gravity grace buffer layer mask".split()])
STRESS = 18
TICKS = 100_000
SIZE = TICKS * len(FIELDS) * 4


def compare(expected, actual, fields, label):
    if len(actual) != len(expected):
        raise RuntimeError(f"{label} expected {len(expected)} bytes, received {len(actual)}")
    if actual != expected:
        pairs = zip(memoryview(expected).cast("I"), memoryview(actual).cast("I"))
        for i, (a, b) in enumerate(pairs):
            if a != b:
                t, field = divmod(i, len(fields))
                raise RuntimeError(f"{label} tick={t+1} field={fields[field]} expected={a:#x} got={b:#x}")


def test_comparison():
    for name in ("next.carry.z", "trigger[3]", "support.id", "rules.grace"):
        data = bytearray(3 * len(FIELDS) * 4)
        baseline = bytes(data)
        data[4 * (len(FIELDS) + FIELDS.index(name))] = 1
        data[4 * (len(FIELDS) * 2 - 1)] = 2
        try:
            compare(baseline, data, FIELDS, "injected")
        except RuntimeError as error:
            if f"tick=2 field={name} " in str(error):
                continue
            raise
        raise RuntimeError("missed transient difference")


def native(path, requests):
    lib = ct.CDLL(path)
    out = ct.create_string_buffer(SIZE)
    buf = [ct.c_void_p, ct.c_size_t]
    lib.gantry_trace.argtypes = [ct.c_int32, ct.c_uint32, ct.c_bool, *buf]
    lib.gantry_bench.argtypes = [ct.c_bool, *buf, *buf]
    lib.gantry_counts.argtypes = [ct.c_bool, *buf]
    for fn in (lib.gantry_trace, lib.gantry_bench, lib.gantry_counts, lib.gantry_limits):
        fn.restype = ct.c_bool

    def counts(control=False):
        dest = (ct.c_uint64 * 3)()
        ok = lib.gantry_counts(control, dest, 3)
        if lib.blood_last_trap_code() or not ok:
            raise RuntimeError("cannot read counters")
        return tuple(dest)

    initial = counts()
    if not all(a < b for a, b in zip(initial, counts(True))):
        raise RuntimeError("native positive counter control failed")
    if not lib.gantry_limits() or lib.blood_last_trap_code():
        raise RuntimeError("native rejection check failed")

    def call(args, words, fill):
        if words * 4 > SIZE:
            raise RuntimeError("invalid output length")
        ct.memset(out, fill, words * 4)
        if len(args) == 1:
            fn = lib.gantry_bench
            args = (*args, requests, len(requests) // 4)
        else:
            fn = lib.gantry_trace
        before = counts()
        start = time.perf_counter_ns()
        ok = fn(*args, out, words)
        elapsed = time.perf_counter_ns() - start
        if lib.blood_last_trap_code() or not ok or before != counts():
            raise RuntimeError(f"native {args[:1]} failed, allocated or copied")
        return out[:words*4], elapsed

    return call


def wasm(proc):
    def call(args, words, fill):
        line = json.dumps(dict(args=args, words=words, fill=fill)) + "\n"
        proc.stdin.write(line.encode())
        proc.stdin.flush()
        header = proc.stdout.read(8)
        if len(header) != 8:
            raise RuntimeError(f"missing Wasm response for {args}")
        return proc.stdout.read(words*4), int.from_bytes(header, "little")
    return call


def columns(data, name, width):
    stride = 4 * len(FIELDS)
    first = 4 * FIELDS.index(name)
    return b"".join(data[i:i+4*width] for i in range(first, len(data), stride))


def verify(label, call, baseline, motion):
    for kind, expected in enumerate(baseline):
        for hz in (0, 30, 60, 144):
            for reverse in (False, True):
                args = kind, hz, reverse
                trace, _ = call(args, len(expected)//4, 0xaa if reverse else 0x55)
                compare(expected, trace, FIELDS, f"{label} case={kind} hz={hz} reverse={reverse}")
    samples = {False: [], True: []}
    for i in range(7):
        for controller in ((True, False) if i % 2 else (False, True)):
            result, ns = call((controller,), TICKS * len(MOTION), 0xaa if i % 2 else 0x55)
            compare(motion, result, MOTION, f"{label} controller={controller} run={i}")
            if i:
                samples[controller].append(ns / TICKS)
    for controller, times in samples.items():
        name = "controller" if controller else "solver"
        print(f"{label} {name} median {median(times):.2f} ns/tick "
              f"[{min(times):.2f}, {max(times):.2f}]", flush=True)


def verify_jump(miss, jump):
    for name in ("input.x", "input.z", "input.jump"):
        if columns(miss, name, 1) != columns(jump, name, 1):
            raise RuntimeError(f"lift inputs differ in {name}")
    for name, tick in (("rules.grace", 1), ("next.grace", 6), ("jump", 10), ("next.lo.y", 10)):
        a = memoryview(columns(miss, name, 1)).cast("I")
        b = memoryview(columns(jump, name, 1)).cast("I")
        first = next((i for i, (x, y) in enumerate(zip(a, b), 1) if x != y), None)
        if first != tick:
            raise RuntimeError(f"lift {name} expected first change on tick {tick}, got {first}")


def main(work):
    if sys.byteorder != "little":
        raise RuntimeError("expected a little-endian host")
    test_comparison()
    first = native(work / "dev.so", b"")
    baseline = []
    for kind in range(20):
        ticks = {14: 2, STRESS: TICKS}.get(kind, 120)
        data, _ = first((kind, 0, False), ticks * len(FIELDS), 0)
        baseline.append(data)
    verify_jump(baseline[9], baseline[10])
    requests = columns(baseline[STRESS], "requested.x", 3)
    motion = columns(baseline[STRESS], "motion.lo.x", len(MOTION))
    path = work / "requests.bin"
    path.write_bytes(requests)
    for mode in ("dev", "release"):
        verify(f"Linux {mode}", native(work / f"{mode}.so", requests), baseline, motion)
        cmd = ["node", "wasm.mjs", work / f"{mode}.wasm", str(SIZE), path]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            verify(f"Wasm {mode}", wasm(proc), baseline, motion)
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Wasm runner failed")
    print(f"Matched all {len(FIELDS)} fields for {sum(map(len, baseline)) // (4*len(FIELDS))} ticks "
          "per schedule, order and build. All counter deltas zero.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
