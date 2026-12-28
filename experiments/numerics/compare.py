"""Compare every post-step field. No tolerance in repeatability checks."""
import ctypes as ct
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import time

import numpy as np


RUNS = 6  # warmup and five measured calls
DIRECTIONS = [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]
TYPES = {"i32": "<i4", "f32": "<f4", "f64": "<f8"}


def workloads():
    for candidate, dtype in TYPES.items():
        for kind in range(11):
            if kind < 8:
                ticks, fields = 100_000, ["x", "z"]
                if candidate == "i32":
                    fields += ["rx", "rz"]
            elif kind == 8:
                ticks, fields = 610_000, ["y", "vy"]
            elif kind == 9:
                ticks, fields = 1_200_000, ["x", "vx"]
            else:
                ticks, fields = 740_000, ["x", "vx"]
                if candidate == "i32":
                    fields += ["rx"]
            yield candidate, kind, ticks, fields, dtype
    for angle in (0, math.pi / 2, -math.pi / 2, math.pi, 0.37):
        yield "view", angle, 1, "x y z ux uy uz nx ny depth".split(), "<f8"


def require_equal(expected, actual, fields, label):
    # Compare words even for float data. +0 and -0 are different states.
    word = f"<u{expected.itemsize}"
    a, b = expected.view(word), actual.view(word)
    different = a != b
    if different.any():
        row, col = divmod(int(different.argmax()), len(fields))
        raise RuntimeError(f"{label} tick={row+1} field={fields[col]} "
                           f"expected={a[row,col]:#x} got={b[row,col]:#x}")


def counts(lib, control=False):
    data = (ct.c_uint64 * 3)()
    if not lib.numerics_counts(control, data, 3):
        raise RuntimeError("cannot read native counters")
    return tuple(data)


def native(lib, name, arg, shape, dtype):
    fn = getattr(lib, name)
    fn.argtypes = [ct.c_double if name == "numerics_view" else ct.c_int32, ct.c_void_p, ct.c_size_t]
    fn.restype = ct.c_bool
    trace = np.empty(shape, dtype=dtype)
    ptr = trace.ctypes.data
    for i in range(RUNS):
        trace.view("u1").fill(0xaa if i % 2 else 0x55)
        before = counts(lib)
        start = time.perf_counter_ns()
        ok = fn(arg, ptr, trace.size)
        elapsed = time.perf_counter_ns() - start
        if lib.blood_last_trap_code() or not ok:
            raise RuntimeError(f"native {name} rejected {arg}")
        if i and before != counts(lib):
            raise RuntimeError(f"native {name} case {arg} allocated or copied after warmup")
        yield trace, elapsed


def wasm(proc, shape, dtype):
    size = math.prod(shape) * np.dtype(dtype).itemsize
    for _ in range(RUNS):
        # Node starts the next timed export only after this process has
        # finished checking the previous one.
        proc.stdin.write(b"+")
        proc.stdin.flush()
        header = proc.stdout.read(8)
        raw = proc.stdout.read(size)
        if len(header) != 8 or len(raw) != size:
            raise RuntimeError("incomplete Wasm trace")
        yield np.frombuffer(raw, dtype=dtype).reshape(shape), int.from_bytes(header, "little")


def reference(candidate, arg, trace):
    if candidate == "view":
        s, c = math.sin(arg), math.cos(arg)
        p = np.array([1 + 0.5*c - 2*s, 0.75, -5 - 2*c - 0.5*s])
        d = -p[2]
        expected = np.r_[p, p/np.linalg.norm(p), p[:2]/d, (1-0.1/d)/(1-0.1/1000)]
        np.testing.assert_allclose(trace[0], expected, rtol=0, atol=1e-12)
        return
    # Extended precision on x86 Linux. No integration or candidate code.
    real = np.longdouble
    a, b = (trace[:, :2].astype(real) / (36000 if candidate == "i32" else 1)).T
    tick = np.arange(1, len(a)+1)
    extra = ""
    if arg < 8:
        dx, dz = DIRECTIONS[arg]
        length = tick.astype(real) / (10 * np.sqrt(real(dx*dx + dz*dz)))
        error = np.hypot(a - dx*length, b - dz*length)
        if candidate == "i32":
            speed = round(216000 / math.hypot(dx, dz))
            units, remainder = np.divmod(tick*speed, 60)
            expected = np.column_stack((units*dx, units*dz, remainder*dx, remainder*dz))
            require_equal(expected.astype("<i4"), trace, ["x", "z", "rx", "rz"], f"fixed case={arg}")
    elif arg == 8:
        phase = (tick-1) % 61 + 1
        error = abs(a - np.maximum(0, phase*(60-phase)).astype(real)/600)
        velocity = np.where(phase < 60, 30-phase, 0).astype(real)/5
        late = np.count_nonzero(a[59::61])
        if (a[60::61] != 0).any() or (a < 0).any():
            raise RuntimeError("missed jump reset or passed through floor")
        extra = f" late_landings={late} apex_m={float(a[29]):.12g}"
    else:
        half, speed = (60, 82800) if arg == 9 else (37, 82801)
        period = 2 * half
        phase = (tick-1) % period + 1
        units = np.minimum(phase, period-phase)*speed
        error = abs(a - units.astype(real)/(60*36000))
        velocity = np.where(phase <= half, speed, -speed).astype(real)/36000
        extra = f" max_return_m={float(abs(a[period-1::period]).max()):.9g}"
        if arg == 10 and candidate == "i32":
            # Division truncates towards zero. During the return trip
            # the signed remainder is nonpositive, including at the origin.
            remainder = np.where(phase <= half, units % 60, -((-units) % 60))
            expected = np.column_stack(((units-remainder)//60,
                                        np.where(phase <= half, speed, -speed), remainder))
            require_equal(expected.astype("<i4"), trace, ["x", "vx", "rx"], "fixed reversal")
    if arg >= 8:
        extra += f" max_velocity_error_m_s={float(abs(b-velocity).max()):.9g}"
        # A landing one tick late must still have the airborne velocity.
        if arg == 8:
            velocity = np.where((phase == 60) & (a > 0), -6, velocity)
        if abs(b-velocity).max() > 1e-5:
            raise RuntimeError(f"invalid velocity {candidate} case={arg}")
    print(f"drift {candidate} case={arg} max_m={float(error.max()):.9g} "
          f"tick={error.argmax()+1} final_m={float(error[-1]):.9g}{extra}")
    # Loose regression ceilings, not a proposed engine tolerance.
    movement_limit = {"i32": 0.005, "f32": 10.0, "f64": 1e-6}
    # The integer position truncates a fraction of one stored unit. Case
    # 10 checks that remainder separately and requires exact recovery.
    ceiling = movement_limit[candidate] if arg < 8 else 1e-5
    if arg == 10 and candidate == "i32":
        ceiling = 1 / 36000
    if not np.isfinite(trace).all() or error.max() > ceiling:
        raise RuntimeError(f"invalid trajectory {candidate} case={arg}")


def compare(folder, mode, proc):
    lib = ct.CDLL(str(folder / f"{mode}.so"))
    lib.numerics_counts.argtypes = [ct.c_bool, ct.c_void_p, ct.c_size_t]
    lib.numerics_counts.restype = lib.numerics_limits.restype = ct.c_bool
    before = counts(lib)
    if not lib.numerics_limits() or not all(b > a for a, b in zip(before, counts(lib, True))):
        raise RuntimeError("native bounds or positive counter control failed")
    times = {}
    for candidate, arg, ticks, fields, dtype in workloads():
        shape = (ticks, len(fields))
        key = f"{candidate}-{arg}"
        file = folder / key
        baseline = None if mode == "dev" else np.fromfile(file, dtype=dtype).reshape(shape)
        for target, runs in [("native", native(lib, "numerics_"+candidate, arg, shape, dtype)),
                             ("wasm", wasm(proc, shape, dtype))]:
            samples = []
            for i, (trace, elapsed) in enumerate(runs):
                if baseline is None:
                    baseline = trace.copy()
                    baseline.tofile(file)
                else:
                    require_equal(baseline, trace, fields, f"{mode}/{target} {key} run={i+1}")
                if i:
                    samples.append(elapsed)
            if candidate != "view":
                group = {8: "jump", 9: "platform", 10: "reversal"}.get(arg, "move")
                times.setdefault((target, candidate, group), []).append(statistics.median(samples)/ticks)
    for key, values in times.items():
        print(mode, *key, f"{statistics.mean(values):.2f} ns/tick")


def main(folder):
    if sys.byteorder != "little" or np.finfo(np.longdouble).nmant <= 52:
        raise RuntimeError("requires little endian and extended precision long double")
    cases = []
    for candidate, arg, ticks, fields, dtype in workloads():
        words = ticks * len(fields)
        cases.append(dict(name="numerics_"+candidate, arg=arg, words=words,
                          bytes=words*np.dtype(dtype).itemsize))
    for mode in ("dev", "release"):
        config = json.dumps(dict(cases=cases, runs=RUNS))
        with subprocess.Popen(["node", "wasm.mjs", folder / f"{mode}.wasm", config],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                compare(folder, mode, proc)
                proc.stdin.close()
                if proc.stdout.read(1) or proc.wait(timeout=10):
                    raise RuntimeError("unexpected Wasm output or exit")
            finally:
                if proc.poll() is None:
                    proc.kill()
    for candidate, arg, ticks, fields, dtype in workloads():
        trace = np.fromfile(folder / f"{candidate}-{arg}", dtype=dtype)
        reference(candidate, arg, trace.reshape(ticks, len(fields)))
    print(f"Exact match across both targets and modes, {RUNS} runs each, "
          "3,350,000 ticks per candidate per run plus 5 view probes.")
    print("Warmed calling thread on both targets, all modes: 0 heap allocations, 0 bytes, 0 buffer copies.")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
