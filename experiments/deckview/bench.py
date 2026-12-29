"""Time resident native submissions with the same packs and poses as the checks."""
import ctypes as c
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

from verify import library, POSES, WORDS


def measure(operation, args, expected, output, reference):
    def batch(count):
        start = perf_counter_ns()
        for _ in range(count):
            assert operation(*args) == expected
        elapsed = perf_counter_ns()-start
        assert bytes(output)[:len(reference)] == reference
        return elapsed/count/1000
    batch(32)
    return median(batch(500) for _ in range(9))


root = Path(sys.argv[1]).resolve(strict=True)
lib = library(root)
frame, rgba = (c.c_float*WORDS)(), (c.c_uint32*1024)()
pose = (c.c_float*4)(*POSES[0])
for name in ("original","beacon"):
    raw = (root/f"{name}.pack").read_bytes()
    pack = (c.c_int32*(len(raw)//4)).from_buffer_copy(raw)
    reference = (root/f"{name}.0").read_bytes()
    count = (len(reference)//4-32)//10
    render = measure(lib.deck_frame,(pack,len(pack),pose,4,frame,WORDS),count,frame,reference)
    upload = measure(lib.deck_texture,(pack,len(pack),rgba,1024),True,rgba,(root/f"{name}.rgba").read_bytes())
    assert lib.blood_last_trap_code() == 0
    print(f"{name} vertices {count}, frame {render:.2f} us, texels {upload:.2f} us")
