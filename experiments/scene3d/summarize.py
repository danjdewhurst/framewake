"""Check the sample set before reporting per-operation medians."""
from statistics import median
from sys import stdin

name, *control = stdin.readline().split()
if name != "control" or len(control) != 3 or min(map(int, control)) <= 0:
    raise ValueError("Inactive calling-thread counters")
print("Positive control (allocations, bytes, buffer copies)", *control)
sizes = (100, 1000, 10000)
ops = ("world", "forest", "sparse", "sparse_force", "full", "full_force",
       "reserve", "capture", "restore", "remove", "spawn")
samples = {(n, op): {} for n in sizes for op in ops}
for line in stdin:
    size, pair, op, ns, allocs, size_bytes, copies = line.split()
    batch = samples[int(size), op]
    if int(pair) in batch:
        raise ValueError(f"Duplicate {line}")
    batch[int(pair)] = (int(ns), int(allocs), int(size_bytes), int(copies))

print("n operation median_ns allocs bytes buffer_copies")
for (n, op), batch in samples.items():
    if batch.keys() != set(range(2, 11)):
        raise ValueError(f"Incomplete batch {n} {op}")
    counters = {v[1:] for v in batch.values()}
    if len(counters) != 1:
        raise ValueError(f"Variable counters {n} {op} {counters}")
    counts = counters.pop()
    if op not in ("world", "forest", "reserve") and any(counts):
        raise ValueError(f"Unexpected hot-path allocation or copy {n} {op} {counts}")
    print(n, op, median(v[0] for v in batch.values()), *counts)
