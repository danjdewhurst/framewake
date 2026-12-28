"""Check Blood outputs against independent references and across build targets."""
import ctypes as ct
import json
import math
from pathlib import Path
import struct
import subprocess
import sys


def cases():
    def probe(name, *args, valid=True):
        words = {"axis": 7, "render": 12, "turn": 120000}[name]
        # Strings let JS decode non-finite values and negative zero.
        return dict(name=name, args=[str(v) for v in args], words=words, valid=valid)

    for sign in (1, -1):
        edge = sign * 50000
        for value in (0.0, 0.001, math.nextafter(1/64, 0), 1/64, math.nextafter(1/64, 1),
                      49999.998045, 49999.999, 50000 - 1/36000, 50000.0, -50000.0):
            yield probe("axis", sign * value, edge)
        for value in (math.nextafter(50000, math.inf), 60000, 1e308):
            yield probe("axis", sign * value, 0, valid=False)
            yield probe("axis", 0, sign * value, valid=False)

    for angle in (0, math.pi/2, -math.pi/2, math.pi, -math.pi, 0.37):
        yield probe("render", 5*math.sin(angle), 0.75, -5*math.cos(angle), angle)
    for p in [(-1, -0.5, -0.1), (-1, -0.5, -1000), (1, -2.5, -2), (0.2, 1, -3)]:
        yield probe("render", *p, 0)
    for p in [(-1, -0.5, 0), (-1, -0.5, -1e-10), (-1, -0.5, 1),
              (-1, -0.5, -0.09), (0, 0, -1001), (0.01, 0, -1), (-1, -1.51, -1)]:
        yield probe("render", *p, 0, valid=False)
    for bad in ("Infinity", "-Infinity", "NaN", 50001):
        yield probe("axis", bad, 0, valid=False)
        yield probe("axis", 0, bad, valid=False)
        for i in range(4):
            args = [0, 0, -2, 0]
            args[i] = bad
            yield probe("render", *args, valid=False)
        yield probe("turn", bad, valid=False)
    yield probe("turn", 0.01)


def native(path, probes):
    lib = ct.CDLL(path)
    data = bytearray()
    for case in probes:
        fn = getattr(lib, "coordinates_" + case["name"])
        args = list(map(float, case["args"]))
        fn.argtypes = [ct.c_double] * len(args) + [ct.c_void_p, ct.c_size_t]
        fn.restype = ct.c_bool
        n = case["words"]
        out = (ct.c_double * n)(*([42] * n))
        ok = fn(*args, out, n)
        if lib.blood_last_trap_code() or ok != case["valid"]:
            raise RuntimeError(f"{path.name} {case} returned {ok} or trapped")
        data.extend(bytes(out))
    return data


def wasm(path, probes):
    return subprocess.check_output(["node", "wasm.mjs", path],
                                   input=json.dumps(probes).encode(), timeout=20)


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def units(m):
    fraction, whole = math.modf(abs(m) * 36000)
    return math.copysign(whole + (fraction >= 0.5), m)


def check_axis(args, row):
    m, eye = args
    stored = units(m) / 36000
    expected = [units(m), stored, units(f32(stored)), f32((units(m)-units(eye))/36000),
                f32(f32(m)-f32(eye)), m-eye, f32(m-eye)]
    if list(row) != expected or abs(row[1]-m) > 0.5/36000 + math.ulp(m):
        raise RuntimeError(f"axis {args}: expected {expected}, got {list(row)}")
    if abs(m) == 49999.999:
        print(f"eye={eye:g} m, delta mm (fixed-relative, f32 absolute, f64, f64-relative):",
              *(f"{v*1000:.10g}" for v in row[3:]))


def check_render(args, row):
    x, y, z, angle = args
    p = complex(x, z) * complex(math.cos(angle), -math.sin(angle))
    world = [p.real + 1, y + 0.5, p.imag]
    d = -world[2]
    expected = world + [a/math.hypot(*world) for a in world]
    expected += [world[0]/d, world[1]/d, (1-0.1/d)/(1-0.1/1000), x, y, z]
    error = max(abs(a-b) for a, b in zip(expected, row, strict=True))
    if error > 2e-6:
        raise RuntimeError(f"render {args}: expected {expected}, got {list(row)}")
    return error


def check_turn(args, row):
    peaks = [0.0] * 3
    grid = complex(3, -4)
    rotation = complex(math.cos(args[0]), -math.sin(args[0]))
    sx, sz = 3.0, -4.0
    sine = f32(math.sin(f32(args[0])))
    cosine = f32(math.cos(f32(args[0])))
    for step, (xi, zi, xf, zf, x, z) in enumerate(struct.iter_unpack("<6d", row), 1):
        angle = args[0] * min(step, 20000-step)
        expected = complex(3, -4) * complex(math.cos(angle), -math.sin(angle))
        if not xi.is_integer() or not zi.is_integer() or xf != f32(xf) or zf != f32(zf):
            raise RuntimeError(f"turn step={step} did not preserve storage precision")
        # A fresh rotation from the initial point could improve the drift
        # while silently skipping the previous step's quantization.
        turned = grid * (rotation if step <= 10000 else rotation.conjugate())
        wanted = (units(turned.real), units(turned.imag))
        if (xi, zi) != wanted:
            raise RuntimeError(f"grid turn step={step} expected={wanted} actual={(xi, zi)}")
        grid = complex(*wanted) / 36000
        # This fixture uses separate binary32 products and sums. Rounding
        # just the final output of a higher-precision turn changes the path.
        s = sine if step <= 10000 else -sine
        sx, sz = (f32(f32(cosine*sx) + f32(s*sz)),
                  f32(f32(cosine*sz) - f32(s*sx)))
        if (xf, zf) != (sx, sz):
            raise RuntimeError(f"f32 turn step={step} expected={(sx, sz)} actual={(xf, zf)}")
        actual = [complex(xi, zi)/36000, complex(xf, zf), complex(x, z)]
        errors = [abs(p-expected) for p in actual]
        for i, limit in enumerate((0.01, 0.005, 1e-10)):
            if errors[i] > limit:
                raise RuntimeError(f"turn step={step} candidate={i} error={errors[i]}")
            peaks[i] = max(peaks[i], errors[i])
    for name, peak, final in zip(("i32", "f32", "f64"), peaks, errors):
        print(f"{name} turn peak={peak:.8g} m final={final:.8g} m")


def main(work):
    if sys.byteorder != "little":
        raise RuntimeError("Expected little-endian host")
    probes = list(cases())
    size = sum(8 * case["words"] for case in probes)
    baseline = None
    for mode in ("dev", "release"):
        for run, ext in ((native, "so"), (wasm, "wasm")):
            path = work / f"{mode}.{ext}"
            # Reuse the same library or Wasm instance for both passes.
            data = run(path, probes * 2)
            if len(data) != 2 * size:
                raise RuntimeError(f"{path.name}: unexpected byte count")
            if baseline is None:
                baseline = data[:size]
            for attempt, sample in enumerate((data[:size], data[size:]), 1):
                if sample == baseline:
                    continue
                offset = 0
                for case in probes:
                    end = offset + 8*case["words"]
                    for i in range(offset, end, 8):
                        if sample[i:i+8] != baseline[i:i+8]:
                            word = (i-offset)//8
                            field = f"word={word}"
                            if case["name"] == "turn":
                                field = f"step={word//6+1} field={('xi','zi','xf','zf','x','z')[word%6]}"
                            raise RuntimeError(f"{path.name} pass={attempt} {case} {field} differs")
                    offset = end
    offset = 0
    peak = 0
    for case in probes:
        end = offset + 8*case["words"]
        row = memoryview(baseline)[offset:end].cast("d")
        offset = end
        args = list(map(float, case["args"]))
        if not case["valid"]:
            if any(v != 42 for v in row):
                raise RuntimeError(f"rejected case wrote output: {case}")
        elif not all(map(math.isfinite, row)):
            raise RuntimeError(f"non-finite result: {case}")
        elif case["name"] == "axis":
            check_axis(args, row)
        elif case["name"] == "render":
            peak = max(peak, check_render(args, row))
        else:
            check_turn(args, row)
    print(f"render max absolute component error={peak:.8g}")
    print(f"{len(probes)} cases matched native dev twice on both targets and modes")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
