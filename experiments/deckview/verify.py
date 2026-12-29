"""Compare real exports to an independent transform and the Wasm host."""
import ctypes as c
import json
import math
from pathlib import Path
import subprocess
import sys

import oracle

if not __debug__:
    raise SystemExit("Verification requires assertions.")

WORDS = 32+768*10
POSES = [[1.1,0.56,1,16/9], [-0.9,-0.35,1,0.6], [0,0,1,1],
         [2.7,1.57,1,1/64], [-5.6,-1.57,1,64], [1.1,0.56,2,16/9]]


def library(root):
    lib = c.CDLL(str(root/"deck.so"))
    words = [c.POINTER(c.c_int32), c.c_size_t]
    floats = [c.POINTER(c.c_float), c.c_size_t]
    lib.deck_frame.argtypes = words+floats*2
    lib.deck_texture.argtypes = words+[c.POINTER(c.c_uint32), c.c_size_t]
    lib.deck_texture.restype = c.c_bool
    return lib


def verify_projection(frame, pose):
    scale = min(2,1.68*pose[3])*pose[2]
    assert abs(frame[27]-scale) < 1e-6 and frame[31] == pose[3]
    for i in range(32,len(frame),10):
        point = frame[i:i+3]+[1]
        x, y, z, w = [sum(a*b for a,b in zip(frame[row:16:4],point)) for row in range(4)]
        assert 0 < z < w
        assert max(abs(x),abs(y)) <= 0.90001*pose[2]*w


def verify(root):
    lib = library(root)
    frame, rgba = (c.c_float*WORDS)(), (c.c_uint32*1024)()
    for name in ("original","visual","trial","beacon"):
        raw = (root/f"{name}.pack").read_bytes()
        pack = (c.c_int32*(len(raw)//4)).from_buffer_copy(raw)
        assert lib.deck_texture(pack,len(pack),rgba,len(rgba)) and not lib.blood_last_trap_code()
        (root/f"{name}.rgba").write_bytes(bytes(rgba))
        for i, values in enumerate(POSES):
            pose = (c.c_float*4)(*values)
            n = lib.deck_frame(pack,len(pack),pose,4,frame,WORDS)
            assert 0 < n <= 768 and not lib.blood_last_trap_code()
            data = frame[:32+10*n]
            assert all(map(math.isfinite,data))
            oracle.check(list(pack),list(pose),data,list(rgba))
            verify_projection(data,list(pose))
            (root/f"{name}.{i}").write_bytes(bytes(frame)[:len(data)*4])
        print(name,n//3,"triangles,",len(POSES),"verified poses",flush=True)
    subprocess.run(["node",Path(__file__).with_name("wasm_test.mjs"),root,json.dumps(POSES)],check=True)


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True))
