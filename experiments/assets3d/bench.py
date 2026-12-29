"""One process per workload so Linux peak RSS has the same measurement scope."""
import ctypes as c
from pathlib import Path
import resource
from statistics import median
import sys
import tempfile
from time import perf_counter_ns

from convert import build, chunks, convert
from host import WORDS, load, pack

if not __debug__:
    raise SystemExit("Benchmark requires assertions. Disable Python optimization.")

if len(sys.argv) not in (3, 4):
    raise SystemExit("Usage: bench.py DIR MODE [original|beacon]")
out, mode = Path(sys.argv[1]), sys.argv[2]
stem = sys.argv[3] if len(sys.argv) == 4 else "original"
if stem not in ("original", "beacon") or (stem == "beacon" and mode in ("blood", "cgltf")):
    raise SystemExit("The two parser probes require the original parcel deck")
path = out/(stem+".glb")
raw = path.read_bytes()
source = pack(out/(stem+".pack"))
live = (c.c_int32*WORDS)()
counts = (c.c_uint64*3)()
expected = 2070
iterations = 200
counter = None
if mode == "cgltf":
    lib = c.CDLL(str((out/"cgltf.so").resolve()))
    lib.probe_glb.argtypes = [c.c_char_p, c.c_size_t, c.c_void_p]
    def run():
        return lib.probe_glb(raw, len(raw), counts)
elif mode == "blood":
    lib = c.CDLL(str((out/"probe.so").resolve()))
    lib.probe_glb.argtypes = [c.c_char_p, c.c_size_t]
    counter = lib.probe_counts
    def run():
        return lib.probe_glb(raw, len(raw))
elif mode == "convert":
    expected = bytes(source)
    iterations = 20
    def run():
        return convert(*chunks(raw))
elif mode == "check":
    expected = build(path)
    iterations = 20
    def run():
        return build(path)
elif mode == "build":
    scratch = tempfile.TemporaryDirectory(dir=out)
    target = Path(scratch.name)/"published.pack"
    iterations = 20
    expected = None
    def run():
        build(path, target)
elif mode in ("validate", "replace"):
    lib = load(out)
    counter = lib.asset_counts
    expected = 0
    if mode == "validate":
        def run():
            return lib.asset_validate(source, len(source))
    else:
        def run():
            return lib.asset_replace(live, WORDS, source, len(source))
else:
    raise ValueError(mode)


def snapshot():
    if counter:
        counter(counts, 3)
    return list(counts)


def batch():
    start = perf_counter_ns()
    for _ in range(iterations):
        assert run() == expected
    elapsed = (perf_counter_ns()-start)/iterations/1000
    if mode == "build":
        assert target.read_bytes() == bytes(source)
    return elapsed


for _ in range(20):
    assert run() == expected
before = snapshot()
samples = [batch() for _ in range(9)]
delta = [(a-b)/(9*iterations) for a,b in zip(snapshot(),before)]
if mode == "replace":
    assert live[:len(source)] == source[:]
if mode == "build":
    scratch.cleanup()
if counter:
    assert not lib.blood_last_trap_code()
print(stem, mode, "median µs", round(median(samples), 3), "peak KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
      "allocations/bytes/copies", delta if counter else delta[:2] if mode == "cgltf" else "unknown")
